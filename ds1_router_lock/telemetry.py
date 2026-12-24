"""Strictly opt-in, privacy-safe crash & diagnostic telemetry client.

Allowlist-only schema with zero free-text user input and a final defense-in-depth
regex redaction pass before any outbound HTTPS POST.
"""

import hashlib
import os
import platform
import re
import threading
import time
import traceback

import requests

from .constants import TELEMETRY_ENDPOINT_URL

SCHEMA_VERSION = 1

VALID_ROUTER_FAMILIES = frozenset({'tplink', 'huawei', 'zte', 'unknown'})

ALLOWED_PAYLOAD_KEYS = frozenset({
    'schema_version',
    'app_version',
    'os_version',
    'python_version',
    'router_family',
    'router_model',
    'error_code',
    'exception_type',
    'sanitized_traceback',
    'capability_summary',
    'fingerprint',
})

ALLOWED_CAPABILITY_KEYS = frozenset({
    'engine',
    'is_endc',
    'has_4g',
    'has_5g',
    'lte_cell_count',
    'nr_cell_count',
    'mode',
    'language',
    'manual_report',
})

_MAX_TB_CHARS = 4000
_MAX_FIELD_CHARS = 160
_DEFAULT_COOLDOWN_SEC = 3600
_DEFAULT_TIMEOUT_SEC = 5

# Path normalization patterns (strip local usernames and repo roots)
_PKG_PATH_RE = re.compile(
    r'(?:[A-Za-z]:[\\/]|/)[^"\'\r\n]*?[\\/](ds1_router_lock[\\/][^\s"\']+)',
    re.IGNORECASE,
)
# User names may hold spaces, and an exception text shows each backslash twice
_WIN_USER_PATH_RE = re.compile(r'[A-Za-z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/)[^\\/:*?"<>|\r\n]+', re.IGNORECASE)
_UNIX_USER_PATH_RE = re.compile(r'/(?:Users|home)/[^/\s"\']+', re.IGNORECASE)
_ABS_FILE_LINE_RE = re.compile(r'File "([^"]+)"')
_FRAME_RE = re.compile(r'File "([^"]+)", line \d+, in ([^\r\n]+)')

# Defense-in-depth redaction patterns
_REDACTION_PATTERNS = (
    # Bearer / Basic auth tokens first so `Authorization: Bearer <jwt>` never leaks the token
    (re.compile(r'(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._\-~+/]+=*'), r'\1 [REDACTED]'),
    # Credentials, auth headers, cookies, CSRF / session tokens
    (re.compile(
        r'(?i)\b(password|passwd|pwd|secret|token|apikey|api_key|authorization|'
        r'cookie|set-cookie|sesinfo|sessionid|__requestverificationtoken\w*|jsessionid)\b'
        r'(\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|[^\s,;&}\]]+)',
    ), r'\1\2[REDACTED]'),
    # SIM / hardware / cell / SMS identifiers
    (re.compile(
        r'(?i)\b(imei|imsi|iccid|serial_?no|serial_?number|serial|msisdn|'
        r'cell_?id|cid|enodeb_?id|enodeb|tac|lac|plmn|phone|sender|sms_?content|sms_?body|sms)\b'
        r'(\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|[^\s,;&}\]]+)',
    ), r'\1\2[REDACTED]'),
    (re.compile(r'\bCell:\s*\S+'), 'Cell: [REDACTED]'),
    # MAC addresses
    (re.compile(r'\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b'), '[REDACTED_MAC]'),
    # IPv4 addresses
    (re.compile(r'\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b'), '[REDACTED_IP]'),
    # IPv6 addresses (full 8-group or compressed with ::; avoids HH:MM:SS timestamps)
    (re.compile(
        r'(?<![:\w])(?:'
        r'(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}'
        r'|(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4})*)?'
        r'|:(?::[0-9A-Fa-f]{1,4}){1,7}'
        r')(?![:\w])',
    ), '[REDACTED_IPV6]'),
    # Standalone ICCID (18-20 digits) / IMEI / IMSI (14-16 digits)
    (re.compile(r'\b\d{14,20}\b'), '[REDACTED_ID]'),
    # International or long phone numbers (+966..., +1-555-..., 05xxxxxxxx)
    (re.compile(r'(?<!\w)\+\d[\d\-\s().]{7,18}\d(?!\w)'), '[REDACTED_PHONE]'),
    (re.compile(r'\b0\d{9,11}\b'), '[REDACTED_PHONE]'),
    # OS user home directories
    (_WIN_USER_PATH_RE, r'<WIN_USER>'),
    (_UNIX_USER_PATH_RE, '<UNIX_USER>'),
)


def redact_sensitive_text(text):
    """Final defense-in-depth regex pass removing secrets, PII, IPs, MACs, IDs, and usernames."""
    if text is None:
        return ''
    out = str(text)
    for pattern, repl in _REDACTION_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def _normalize_path(raw_path):
    """Strip local root/username from a traceback file path, keeping relative ds1_router_lock/..."""
    m = _PKG_PATH_RE.search(raw_path)
    if m:
        return m.group(1).replace('\\', '/')
    norm = raw_path.replace('\\', '/')
    norm = _WIN_USER_PATH_RE.sub('<WIN_USER>', raw_path).replace('\\', '/')
    norm = _UNIX_USER_PATH_RE.sub('<UNIX_USER>', norm)
    # Collapse arbitrary external absolute paths to <ext>/<basename>
    if re.match(r'^(?:[A-Za-z]:/|<WIN_USER>/|<UNIX_USER>/|/)', norm):
        base = norm.rsplit('/', 1)[-1]
        if base:
            return f'<ext>/{base}'
    return norm


def sanitize_traceback(tb_text, max_chars=_MAX_TB_CHARS):
    """Normalize local file paths and redact sensitive data from a Python traceback."""
    if not tb_text:
        return ''
    text = str(tb_text)
    # First rewrite embedded package paths anywhere in the traceback
    text = _PKG_PATH_RE.sub(lambda m: m.group(1).replace('\\', '/'), text)
    # Normalize any remaining quoted File "..." paths
    text = _ABS_FILE_LINE_RE.sub(lambda m: f'File "{_normalize_path(m.group(1))}"', text)
    text = redact_sensitive_text(text)
    if len(text) > max_chars:
        text = text[-max_chars:]
    return text


def extract_top_frame(sanitized_tb):
    """Extract the most relevant frame (preferring ds1_router_lock/) as '<file>:<func>'."""
    if not sanitized_tb:
        return 'unknown'
    frames = _FRAME_RE.findall(str(sanitized_tb))
    if not frames:
        return 'unknown'
    pkg_frames = [f for f in frames if f[0].startswith('ds1_router_lock/')]
    file_path, func_name = (pkg_frames[-1] if pkg_frames else frames[-1])
    return f'{file_path}:{func_name.strip()}'


def compute_fingerprint(router_family, exception_type, error_code, top_frame):
    """Stable 16-hex-char SHA-256 fingerprint for issue deduplication."""
    raw = f'{router_family}|{exception_type}|{error_code}|{top_frame}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]


def _sanitize_capability_summary(raw_caps):
    """Filter capability_summary strictly to ALLOWED_CAPABILITY_KEYS with safe primitive values."""
    if not isinstance(raw_caps, dict):
        return {}
    clean = {}
    for key, val in raw_caps.items():
        if key not in ALLOWED_CAPABILITY_KEYS:
            continue
        if isinstance(val, bool):
            clean[key] = val
        elif isinstance(val, int):
            clean[key] = val
        elif isinstance(val, str):
            clean[key] = redact_sensitive_text(val.strip())[:64]
    return clean


def _normalize_family(router_family):
    fam = str(router_family or 'unknown').strip().lower()
    if fam in VALID_ROUTER_FAMILIES:
        return fam
    if 'brovi' in fam or 'huawei' in fam:
        return 'huawei'
    if 'tplink' in fam or 'tp-link' in fam:
        return 'tplink'
    if 'zte' in fam:
        return 'zte'
    return 'unknown'


def build_telemetry_payload(
    *,
    app_version,
    router_family='unknown',
    router_model='',
    error_code='',
    exception_type='',
    traceback_text='',
    capability_summary=None,
):
    """Build a strictly allowlisted, redacted telemetry payload dict."""
    fam = _normalize_family(router_family)
    exc_type = redact_sensitive_text(str(exception_type or 'UnknownError').strip())[:_MAX_FIELD_CHARS]
    err_code = redact_sensitive_text(str(error_code or '').strip())[:64]
    model = redact_sensitive_text(str(router_model or '').strip())[:_MAX_FIELD_CHARS]
    sanitized_tb = sanitize_traceback(traceback_text)
    top_frame = extract_top_frame(sanitized_tb)
    fp = compute_fingerprint(fam, exc_type, err_code, top_frame)

    os_ver = redact_sensitive_text(f'{platform.system()} {platform.release()} ({platform.machine()})')[:_MAX_FIELD_CHARS]
    py_ver = redact_sensitive_text(platform.python_version())[:32]
    app_ver = redact_sensitive_text(str(app_version or '').strip())[:32]

    return {
        'schema_version': SCHEMA_VERSION,
        'app_version': app_ver,
        'os_version': os_ver,
        'python_version': py_ver,
        'router_family': fam,
        'router_model': model,
        'error_code': err_code,
        'exception_type': exc_type,
        'sanitized_traceback': sanitized_tb,
        'capability_summary': _sanitize_capability_summary(capability_summary),
        'fingerprint': fp,
    }


def format_exception_traceback(exc_type, exc_value, exc_tb):
    """Format an exception tuple into a sanitized traceback string."""
    raw = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
    return sanitize_traceback(raw)


class TelemetryClient:
    """Opt-in HTTPS telemetry sender with in-session deduplication and graceful degradation."""

    def __init__(
        self,
        *,
        enabled=False,
        endpoint_url=None,
        cooldown_sec=_DEFAULT_COOLDOWN_SEC,
        timeout=_DEFAULT_TIMEOUT_SEC,
        post_func=None,
        clock=None,
    ):
        self._enabled = bool(enabled)
        self._explicit_endpoint = endpoint_url
        self._cooldown_sec = max(0, int(cooldown_sec))
        self._timeout = timeout
        self._post_func = post_func or requests.post
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._sent_fingerprints = {}

    @property
    def enabled(self):
        return self._enabled

    def set_enabled(self, flag):
        self._enabled = bool(flag)

    def resolve_endpoint(self):
        if self._explicit_endpoint is not None:
            return str(self._explicit_endpoint).strip()
        return (os.environ.get('DS1_TELEMETRY_URL') or TELEMETRY_ENDPOINT_URL or '').strip()

    def _filter_payload(self, payload):
        if not isinstance(payload, dict):
            return None
        clean = {k: v for k, v in payload.items() if k in ALLOWED_PAYLOAD_KEYS}
        if 'capability_summary' in clean:
            clean['capability_summary'] = _sanitize_capability_summary(clean['capability_summary'])
        for k, v in list(clean.items()):
            if isinstance(v, str):
                clean[k] = redact_sensitive_text(v)
        return clean

    def send_report(self, payload, *, manual=False, on_done=None, async_send=True):
        """Send an allowlisted telemetry payload.

        - Auto reports require self.enabled == True and obey per-fingerprint cooldown.
        - Manual reports work when invoked by the user, bypassing the auto cooldown.
        - Empty endpoint is a clean no-op.
        """
        if not manual and not self._enabled:
            if on_done:
                on_done(False, 'disabled')
            return False

        endpoint = self.resolve_endpoint()
        if not endpoint:
            if on_done:
                on_done(False, 'endpoint_not_configured')
            return False

        clean = self._filter_payload(payload)
        if not clean or not clean.get('fingerprint'):
            if on_done:
                on_done(False, 'invalid_payload')
            return False

        fp = str(clean['fingerprint'])
        now = self._clock()
        if not manual:
            with self._lock:
                last_ts = self._sent_fingerprints.get(fp)
                if last_ts is not None and (now - last_ts) < self._cooldown_sec:
                    if on_done:
                        on_done(False, 'rate_limited')
                    return False
                self._sent_fingerprints[fp] = now

        headers = {
            'Content-Type': 'application/json',
            'User-Agent': f"Mawja/{clean.get('app_version', 'unknown')}",
        }

        def _dispatch():
            ok = False
            detail = ''
            try:
                resp = self._post_func(endpoint, json=clean, headers=headers, timeout=self._timeout)
                status = getattr(resp, 'status_code', 0)
                ok = 200 <= int(status) < 300
                detail = f'HTTP {status}'
            except Exception as e:
                ok = False
                detail = type(e).__name__
            if on_done:
                try:
                    on_done(ok, detail)
                except Exception:
                    pass
            return ok

        if async_send:
            threading.Thread(target=_dispatch, daemon=True).start()
            return True
        return _dispatch()
