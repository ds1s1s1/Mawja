"""Huawei / Brovi 4G/5G HiLink router controller (zero Tkinter imports).

Built around huawei-lte-api 3.0.0's UserSession (SCRAM-SHA256 login, queued
two-token CSRF rotation, and clean user/logout on close), with per-session
capability caching for permission-gated (100003) and unsupported (-1/100002)
endpoints.
"""

import logging
import re
import threading
import time
from xml.parsers.expat import ExpatError

from ..cells import lte_frequency
from ..constants import EXTRA_5G_BANDS, INDIVIDUAL_5G_BANDS
from ..i18n import tr
from ..signal_utils import band_mask, hex_to_band_numbers, parse_db_num
from . import not_this_router, toggle_mobile_data

try:
    from huawei_lte_api.Client import Client
    from huawei_lte_api.Connection import Connection
    from huawei_lte_api.enums.device import AntennaTypeEnum
    from huawei_lte_api.enums.sms import BoxTypeEnum
    from huawei_lte_api import exceptions as huawei_exc
    HUAWEI_AVAILABLE = True
except ImportError:
    Client = None
    Connection = None
    AntennaTypeEnum = None
    BoxTypeEnum = None
    huawei_exc = None
    HUAWEI_AVAILABLE = False

# Error code classifications verified against H155-383 captures and huawei-lte-api 3.0.0.
# CRITICAL: 100003 is permission-gated on healthy sessions and is NOT in SESSION_EXPIRED_CODES.
SESSION_EXPIRED_CODES = frozenset({'125002', '125003'})
CREDENTIAL_ERROR_CODES = frozenset({'108001', '108002', '108006', '108007', '115002'})
PERMISSION_DENIED_CODES = frozenset({'100003'})
UNSUPPORTED_CODES = frozenset({'-1', '100002'})
REQUEST_FORMAT_CODES = frozenset({'100005'})

# Matches huawei_lte_api.enums.device.AntennaTypeEnum (no MIX value exists).
HUAWEI_ANTENNA_MAP = {
    '0': 0,
    'internal': 0,
    'integrated': 0,
    '1': 1,
    'external': 1,
    'external_1_2': 1,
    '2': 2,
    'external_1': 2,
    '3': 3,
    'auto': 3,
}

HUAWEI_ANTENNA_LABELS = {
    0: 'Internal',
    1: 'External 1&2',
    2: 'External 1',
    3: 'Auto',
}

# Explicit allowlist for diagnostic snapshots (excludes credentials, tokens, cookies,
# IMEI/IMSI/ICCID/Serial, MACs, WAN IPs, cell_id/tac/enodeb_id, and SMS content).
SAFE_DIAG_FIELDS = frozenset({
    'bandInfo', 'band', 'pci', 'earfcn', 'rsrp', 'rsrq', 'rssi', 'sinr', 'mode',
    'ulbandwidth', 'dlbandwidth', 'txpower', 'transmode', 'cqi0', 'cqi1',
    'ul_mcs', 'dl_mcs', 'qci', 'rrc_status',
    'nrearfcn', 'nrrsrp', 'nrrsrq', 'nrsinr', 'nrulbandwidth', 'nrdlbandwidth',
    'nrtxpower', 'nrulmcs', 'nrdlmcs', 'nrbler', 'nrrank', 'nrcqi0', 'nrcqi1', 'scc_pci',
    'ConnectionStatus', 'CurrentNetworkType', 'CurrentNetworkTypeEx', 'ServiceStatus',
    'SimStatus', 'EndcStatus', 'endcRestrictedStatus', 'SignalIcon', 'SignalIconNr',
    'NetworkMode', 'NetworkBand', 'LTEBand', 'networkOption', 'LTEBandOption',
    'net_mode_enable', 'select_band_switch', 'lteband_switch', 'lock_freq_switch',
    'antenna_select_switch', 'reconnect_switch',
})

_MISSING_MARKERS = frozenset({'', '--', 'NA', 'N/A', 'None', 'none', 'null', '268435455'})
_HUAWEI_KNOWN_CODES = (
    '100002', '100003', '100005', '100010', '103028',
    '108001', '108002', '108003', '108006', '108007', '115002',
    '125002', '125003', '-1',
)


class HuaweiError(Exception):
    """Base error for Huawei/Brovi HiLink operations."""

    def __init__(self, message, code=None, endpoint=''):
        super().__init__(message)
        self.code = str(code) if code is not None else None
        self.endpoint = endpoint


class HuaweiAuthError(HuaweiError):
    """Terminal credential or lockout rejection (108001/108002/108006/108007)."""


class HuaweiPermissionError(HuaweiError):
    """Endpoint is permission-gated (100003) on an authenticated session (Class E)."""


class HuaweiUnsupportedError(HuaweiError):
    """Endpoint/feature is present-but-unsupported (-1 / 100002 / flag=0, Class F/B)."""


class HuaweiSessionExpiredError(HuaweiError):
    """Session or CSRF token invalid (125002/125003 or state-login logged out)."""


class HuaweiRequestFormatError(HuaweiError):
    """Endpoint rejected request method/format (100005)."""


def ensure_safe_huawei_logging():
    """Keep huawei_lte_api loggers at >= INFO so Connection.__init__ never logs credentials."""
    for name in ('huawei_lte_api', 'huawei_lte_api.Connection', 'huawei_lte_api.Session'):
        logger = logging.getLogger(name)
        if logger.level == logging.NOTSET or logger.level < logging.INFO:
            logger.setLevel(logging.INFO)


ensure_safe_huawei_logging()


def project_safe_diag(data):
    """Return only allowlisted non-sensitive diagnostic fields from a dict."""
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k in SAFE_DIAG_FIELDS}


def extract_huawei_error_code(err):
    """Extract HiLink error code string from a huawei-lte-api exception or text."""
    code = getattr(err, 'code', None)
    if code is not None:
        return str(code).strip()
    text = str(err)
    # Match structured code markers first (e.g., "100003: ..." or "<code>-1</code>")
    m = re.search(r'(?:<code>|\bcode\s*[:=]\s*|^|\s)(-1|1\d{5})\b', text)
    if m:
        return m.group(1)
    for known in _HUAWEI_KNOWN_CODES:
        if known != '-1' and known in text:
            return known
    return None


def _clean_val(value):
    if value is None:
        return None
    s = str(value).strip()
    return None if s in _MISSING_MARKERS else s


def _parse_bw_mhz(value):
    s = _clean_val(value)
    if not s:
        return None
    m = re.search(r'(\d+(?:\.\d+)?)', s)
    if not m:
        return None
    num = float(m.group(1))
    # Some firmwares report kHz (e.g. 20000) instead of '20MHz'
    if 'khz' in s.lower() or ('mhz' not in s.lower() and num >= 1000):
        num = round(num / 1000.0, 1)
    return int(num) if num.is_integer() else round(num, 1)


def _parse_earfcn_dl(value):
    """Extract DL channel from 'DL:9310 UL:27310' or bare '9310'."""
    s = _clean_val(value)
    if not s:
        return None
    m = re.search(r'DL\s*:\s*(\d+)', s, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r'(\d+)', s)
    return m.group(1) if m else s


def decode_lte_band_mask(lte_hex):
    """Decode an LTE band mask into explicit band names.

    7A0080800D5 is decoded explicitly as its 12 LTE bands
    (B1/3/5/7/8/20/28/38/40/41/42/43) rather than mislabeled as Auto.
    """
    if lte_hex is None:
        return 'Auto All Bands'
    clean = str(lte_hex).strip().upper().replace('0X', '')
    if clean in ('', 'AUTO', '7FFFFFFFFFFFFFFF'):
        return 'Auto All Bands'
    bands = hex_to_band_numbers(clean)
    if bands:
        return ' + '.join(f'B{b}' for b in bands)
    return clean


def _lock_entries(side):
    """The bands or cells in one half of a net/lock-freq answer, as [{'band': 78, ...}]."""
    entries = ((side or {}).get('freq_infos') or {}).get('freq_info') or []
    entries = entries if isinstance(entries, list) else [entries]
    return [{k: int(re.sub(r'\D', '', str(v)) or 0) for k, v in e.items()} for e in entries if isinstance(e, dict)]


def _locked_bands(side):
    return sorted({e['band'] for e in _lock_entries(side) if e.get('band')}) if (side or {}).get('lock_mode') == '3' else []


def parse_nr_seccell_list(raw_text):
    """Parse H155 device/seccellinfo nrseccell_list records.

    Observed positional format:
      <nr-arfcn>,<N-band>,<bandwidth>,<pci>,<ss-rsrp>,<ss-rsrq>,<rssi-like>,<ss-sinr>;
    Preserves the raw record string alongside parsed fields.
    """
    raw_str = _clean_val(raw_text)
    if not raw_str:
        return []
    entries = []
    for record in raw_str.split(';'):
        rec = record.strip()
        if not rec:
            continue
        parts = [p.strip() for p in rec.split(',')]
        arfcn = _clean_val(parts[0]) if len(parts) > 0 else None
        band_tok = _clean_val(parts[1]) if len(parts) > 1 else None
        bw_raw = _clean_val(parts[2]) if len(parts) > 2 else None
        pci = _clean_val(parts[3]) if len(parts) > 3 else None
        rsrp = _clean_val(parts[4]) if len(parts) > 4 else None
        rsrq = _clean_val(parts[5]) if len(parts) > 5 else None
        rssi = _clean_val(parts[6]) if len(parts) > 6 else None
        sinr = _clean_val(parts[7]) if len(parts) > 7 else None

        band_num = re.sub(r'\D', '', band_tok or '')
        band_label = f'n{band_num}' if band_num else (band_tok or '')
        entries.append({
            'nt': 8,
            'is_5g': True,
            'band': int(band_num) if band_num.isdigit() else (band_tok or ''),
            'band_label': band_label,
            'arfcn': arfcn,
            'pci': pci,
            'dl_bw_mhz': _parse_bw_mhz(bw_raw),
            'bandwidth_raw': bw_raw,
            'rsrp': rsrp,
            'rsrq': rsrq,
            'rssi': rssi,
            'sinr': sinr,
            'raw': rec,
        })
    return entries


def parse_lte_seccell_list(raw_text):
    """Parse device/seccellinfo lteseccell_list if populated (empty on H155-383)."""
    raw_str = _clean_val(raw_text)
    if not raw_str:
        return []
    entries = []
    for record in raw_str.split(';'):
        rec = record.strip()
        if not rec:
            continue
        parts = [p.strip() for p in rec.split(',')]
        arfcn = _clean_val(parts[0]) if len(parts) > 0 else None
        band_tok = _clean_val(parts[1]) if len(parts) > 1 else None
        bw_raw = _clean_val(parts[2]) if len(parts) > 2 else None
        pci = _clean_val(parts[3]) if len(parts) > 3 else None
        rsrp = _clean_val(parts[4]) if len(parts) > 4 else None
        rsrq = _clean_val(parts[5]) if len(parts) > 5 else None
        rssi = _clean_val(parts[6]) if len(parts) > 6 else None
        sinr = _clean_val(parts[7]) if len(parts) > 7 else None

        band_num = re.sub(r'\D', '', band_tok or '')
        band_label = f'B{band_num}' if band_num else (band_tok or '')
        entries.append({
            'nt': 7,
            'is_5g': False,
            'cell_connection_status': '2',
            'band': int(band_num) if band_num.isdigit() else (band_tok or ''),
            'band_label': band_label,
            'arfcn': arfcn,
            'pci': pci,
            'dl_bw_mhz': _parse_bw_mhz(bw_raw),
            'bandwidth_raw': bw_raw,
            'rsrp': rsrp,
            'rsrq': rsrq,
            'rssi': rssi,
            'sinr': sinr,
            'raw': rec,
        })
    return entries


def parse_neighbor_cell_list(raw_text, *, is_nr=False):
    """Parse device/nbrcellinfo positional records while preserving raw strings.

    Observed LTE neighbor shape: <earfcn>,<band>,<pci>,<rsrp>,<rsrq>,<rssi>,<sinr>;
    """
    raw_str = _clean_val(raw_text)
    if not raw_str:
        return []
    entries = []
    for record in raw_str.split(';'):
        rec = record.strip()
        if not rec:
            continue
        parts = [p.strip() for p in rec.split(',')]
        entries.append({
            'rat': '5G' if is_nr else '4G',
            'arfcn': _clean_val(parts[0]) if len(parts) > 0 else None,
            'band': _clean_val(parts[1]) if len(parts) > 1 else None,
            'pci': _clean_val(parts[2]) if len(parts) > 2 else None,
            'rsrp': _clean_val(parts[3]) if len(parts) > 3 else None,
            'rsrq': _clean_val(parts[4]) if len(parts) > 4 else None,
            'rssi': _clean_val(parts[5]) if len(parts) > 5 else None,
            'sinr': _clean_val(parts[6]) if len(parts) > 6 else None,
            'raw': rec,
        })
    return entries


def _parse_lte_primary_band(sig):
    """Read LTE primary band from bandInfo first; never strip 'B' from composite band strings."""
    band_info = _clean_val(sig.get('bandInfo'))
    if band_info:
        m = re.search(r'B?(\d+)', band_info, re.IGNORECASE)
        if m:
            return m.group(1)
    raw_band = _clean_val(sig.get('band'))
    if raw_band:
        # Composite form e.g. '20MHz@9310(B28) + 100MHz@640704(N77)'
        m = re.search(r'\(B(\d+)\)', raw_band, re.IGNORECASE)
        if m:
            return m.group(1)
        # Older Huawei firmwares return simple '3' or 'B3'
        if '@' not in raw_band and '+' not in raw_band:
            m = re.fullmatch(r'B?(\d+)', raw_band, re.IGNORECASE)
            if m:
                return m.group(1)
    return ''


class HuaweiController:
    """Thread-safe Huawei / Brovi HiLink controller with capability caching."""

    def __init__(self, ip, password, *, username='admin', model_type='brovi_new',
                 auto_hex='7fffffffffffffff', log_callback=None, timeout=10,
                 allow_legacy_sestok_cookie=False, connection_factory=None, client_factory=None):
        self.ip = ip.strip().replace('http://', '').replace('https://', '').strip('/')
        self.password = password.strip()
        self.username = (username or 'admin').strip()
        self.model_type = model_type
        self.auto_hex = (auto_hex or '7fffffffffffffff').strip()
        self.log_cb = log_callback
        self.timeout = timeout
        self.allow_legacy_sestok_cookie = bool(allow_legacy_sestok_cookie)
        self._connection_factory = connection_factory or Connection
        self._client_factory = client_factory or Client

        self._lock = threading.Lock()
        self.connection = None
        self.client = None
        self._login_refused = None  # polling goes on after an error, and each refused login counts towards a lockout
        self._capability_cache = {}  # endpoint -> 'A' | 'E' (100003) | 'F' (-1 / 100002)
        self._feature_switches = {}
        self._last_net_mode = {}
        self._lte_supported = None  # mask from net/net-mode-list, 0 when the router does not say
        self._nr_sent = []  # last 5G lock, for firmwares that take one but do not let it be read
        self.cell_locked = False
        self.nr_skipped = False
        self.locked_summary = 'Auto All Bands'

    def _log(self, msg):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def get_capability(self, endpoint):
        return self._capability_cache.get(endpoint)

    def _inject_legacy_sestok_cookie_only(self):
        """Optional isolated SesInfo cookie shim; never mutates request_verification_tokens."""
        if not self.allow_legacy_sestok_cookie or self.connection is None:
            return
        try:
            ses_tok = self.connection.get('webserver/SesTokInfo')
            if not isinstance(ses_tok, dict):
                return
            ses_info = ses_tok.get('SesInfo', '')
            if ses_info:
                for part in str(ses_info).split(';'):
                    if '=' in part:
                        key, value = part.split('=', 1)
                        self.connection.requests_session.cookies.set(key.strip(), value.strip())
                    elif part.strip():
                        self.connection.requests_session.cookies.set('SessionID', part.strip())
        except Exception as e:
            self._log(f'[Huawei] legacy SesInfo cookie shim skipped ({type(e).__name__})')

    def _close_unlocked(self):
        conn = self.connection
        cli = self.client
        self.connection = None
        self.client = None
        if conn is not None:
            try:
                # If a custom connection had no UserSession, try explicit logout before close
                if getattr(conn, 'user_session', None) is None and cli is not None:
                    try:
                        cli.user.logout()
                    except Exception:
                        pass
                conn.close()
            except Exception:
                pass

    def close(self):
        """Log out cleanly via UserSession.close() and release connection/caches."""
        with self._lock:
            self._close_unlocked()
            self._capability_cache.clear()
            self._feature_switches.clear()
            self._lte_supported = None

    def _connect_unlocked(self):
        if not HUAWEI_AVAILABLE and self._connection_factory is None:
            raise HuaweiError('huawei-lte-api is not installed.')
        if self._login_refused:
            raise self._login_refused.with_traceback(None)  # reused, so its traceback must not grow with every poll
        ensure_safe_huawei_logging()
        self._close_unlocked()
        url = f'http://{self.ip}/'
        try:
            # Pass username/password directly so UserSession owns SCRAM login & user/logout
            self.connection = self._connection_factory(
                url, username=self.username, password=self.password, timeout=self.timeout
            )
            self.client = self._client_factory(self.connection)
            self._inject_legacy_sestok_cookie_only()
        except Exception as e:
            self._close_unlocked()
            code = extract_huawei_error_code(e)
            if code in CREDENTIAL_ERROR_CODES or (
                huawei_exc and isinstance(e, (
                    huawei_exc.LoginErrorInvalidCredentialsException,
                    huawei_exc.LoginErrorUsernamePasswordOverrunException,
                ))
            ):
                self._login_refused = HuaweiAuthError(
                    f'Huawei login rejected (code {code or "auth"}): check password/account lockout.',
                    code=code, endpoint='user/login',
                )
                raise self._login_refused from e
            if isinstance(e, (KeyError, ExpatError)):
                raise HuaweiError(not_this_router('Huawei')) from e
            raise HuaweiError(f'Huawei connection failed: {e}', code=code, endpoint='user/login') from e

    def connect(self):
        """Open an authenticated UserSession, verify state-login, and load safe capability flags."""
        with self._lock:
            self._login_refused = None
            self._connect_unlocked()
            # Verify authenticated session via state-login or signal read
            try:
                st = self.connection.get('user/state-login')
                if isinstance(st, dict) and str(st.get('State', '0')).strip() not in ('0', ''):
                    self._close_unlocked()
                    raise HuaweiAuthError('Router session is not authenticated (State != 0).',
                                          code='NOT_LOGGED_IN', endpoint='user/state-login')
            except HuaweiError:
                raise
            except Exception as e:
                code = extract_huawei_error_code(e)
                if code in CREDENTIAL_ERROR_CODES:
                    self._close_unlocked()
                    raise HuaweiAuthError(f'Login verification failed (code {code}).',
                                          code=code, endpoint='user/state-login') from e
            # Best-effort capability flags read (never blocks connect)
            try:
                switches = self.connection.get('net/net-feature-switch')
                if isinstance(switches, dict):
                    self._feature_switches = switches
                    self._capability_cache['net/net-feature-switch'] = 'A'
            except Exception as e:
                code = extract_huawei_error_code(e)
                if code in PERMISSION_DENIED_CODES:
                    self._capability_cache['net/net-feature-switch'] = 'E'
                elif code in UNSUPPORTED_CODES:
                    self._capability_cache['net/net-feature-switch'] = 'F'
            return True

    def is_authenticated(self):
        with self._lock:
            if self.connection is None:
                return False
            return self._is_state_logged_in_unlocked()

    def _is_state_logged_in_unlocked(self):
        try:
            st = self.connection.get('user/state-login')
            if isinstance(st, dict):
                return str(st.get('State', '')).strip() == '0'
        except Exception:
            return False
        return False

    def _classify_and_handle_error_unlocked(self, endpoint, exc, *, cache_key=None, cache_unsupported=True):
        key = cache_key or endpoint
        code = extract_huawei_error_code(exc)
        if code in CREDENTIAL_ERROR_CODES:
            raise HuaweiAuthError(
                f'{endpoint} authentication error (code {code}); stopped retrying.',
                code=code, endpoint=endpoint,
            ) from exc
        if code in UNSUPPORTED_CODES or (
            huawei_exc and isinstance(exc, huawei_exc.ResponseErrorNotSupportedException)
        ):
            if cache_unsupported:
                self._capability_cache[key] = 'F'
            raise HuaweiUnsupportedError(
                f'{endpoint} is unsupported on this firmware (code {code or "unsupported"}).',
                code=code or '-1', endpoint=endpoint,
            ) from exc
        if code in REQUEST_FORMAT_CODES or (
            huawei_exc and isinstance(exc, huawei_exc.RequestFormatException)
        ):
            raise HuaweiRequestFormatError(
                f'{endpoint} rejected request format/method (code 100005).',
                code='100005', endpoint=endpoint,
            ) from exc
        if code in SESSION_EXPIRED_CODES or (
            huawei_exc and isinstance(exc, (
                huawei_exc.ResponseErrorLoginCsrfException,
                huawei_exc.ResponseErrorWrongSessionToken,
            ))
        ):
            raise HuaweiSessionExpiredError(
                f'{endpoint} session/token error (code {code}).',
                code=code, endpoint=endpoint,
            ) from exc
        if code in PERMISSION_DENIED_CODES or (
            huawei_exc and isinstance(exc, huawei_exc.ResponseErrorLoginRequiredException)
        ):
            # CRITICAL: 100003 on H155-383 usually means permission-gated on a healthy session.
            # Check state-login before assuming session expiry!
            if self._is_state_logged_in_unlocked():
                self._capability_cache[key] = 'E'
                raise HuaweiPermissionError(
                    f'{endpoint} is permission-gated on this account/firmware (code 100003).',
                    code='100003', endpoint=endpoint,
                ) from exc
            raise HuaweiSessionExpiredError(
                f'{endpoint} returned 100003 while session is logged out.',
                code='100003', endpoint=endpoint,
            ) from exc
        raise HuaweiError(f'{endpoint} failed: {exc}', code=code, endpoint=endpoint) from exc

    def _call(self, endpoint, func, *, allow_cached_skip=True, max_reauth=1,
              cache_key=None, cache_unsupported=True):
        """Execute func(conn, client) with capability caching and bounded session retry."""
        key = cache_key or endpoint
        with self._lock:
            if allow_cached_skip:
                cap = self._capability_cache.get(key)
                if cap == 'E':
                    raise HuaweiPermissionError(
                        f'{endpoint} is permission-gated (cached 100003).',
                        code='100003', endpoint=endpoint,
                    )
                if cap == 'F':
                    raise HuaweiUnsupportedError(
                        f'{endpoint} is unsupported on this firmware (cached -1/100002).',
                        code='-1', endpoint=endpoint,
                    )

            if self.connection is None:
                self._connect_unlocked()

            for attempt in range(max_reauth + 1):
                try:
                    result = func(self.connection, self.client)
                    self._capability_cache[key] = 'A'
                    return result
                except HuaweiError:
                    raise
                except Exception as exc:
                    try:
                        self._classify_and_handle_error_unlocked(
                            endpoint, exc, cache_key=key, cache_unsupported=cache_unsupported
                        )
                    except HuaweiSessionExpiredError:
                        if attempt >= max_reauth:
                            raise
                        self._connect_unlocked()

    def _get_optional(self, endpoint):
        """Read an optional telemetry endpoint; returns {} on cached/new E or F without retrying."""
        try:
            res = self._call(endpoint, lambda conn, _cli: conn.get(endpoint) or {})
            return res if isinstance(res, dict) else {}
        except HuaweiAuthError:
            raise
        except (HuaweiPermissionError, HuaweiUnsupportedError, HuaweiRequestFormatError):
            return {}
        except HuaweiError as e:
            self._log(f'[Huawei] optional {endpoint} skipped: {e}')
            return {}

    # ------------------------------------------------------------------ RF / CA / EN-DC telemetry

    def get_neighbor_cells(self):
        """Read device/nbrcellinfo and return parsed + raw LTE/NR neighbor lists."""
        nbr = self._get_optional('device/nbrcellinfo')
        raw_lte = nbr.get('nbrcell_ltelist') or ''
        raw_nr = nbr.get('nbrcell_nrlist') or ''
        return {
            'lte': parse_neighbor_cell_list(raw_lte, is_nr=False),
            'nr': parse_neighbor_cell_list(raw_nr, is_nr=True),
            'raw_lte': str(raw_lte),
            'raw_nr': str(raw_nr),
        }

    def get_signal(self):
        """Read device/signal, device/seccellinfo, device/nbrcellinfo, and monitoring/status."""
        sig = self._call('device/signal', lambda _conn, cli: cli.device.signal() or {})
        if not isinstance(sig, dict):
            sig = {}
        seccell = self._get_optional('device/seccellinfo')
        nbr = self._get_optional('device/nbrcellinfo')
        status = self._get_optional('monitoring/status')

        primary_b = _parse_lte_primary_band(sig)
        lte_rsrp = _clean_val(sig.get('rsrp')) or '--'
        lte_rsrq = _clean_val(sig.get('rsrq')) or '--'
        lte_sinr = _clean_val(sig.get('sinr')) or '--'
        lte_rssi = _clean_val(sig.get('rssi')) or '--'
        lte_pci = _clean_val(sig.get('pci')) or '--'
        lte_earfcn_raw = _clean_val(sig.get('earfcn')) or _clean_val(sig.get('dlfrequency')) or '--'
        lte_earfcn = _parse_earfcn_dl(lte_earfcn_raw) or '--'
        cell_id = _clean_val(sig.get('cell_id')) or '--'

        lte_dl_bw = _parse_bw_mhz(sig.get('dlbandwidth'))
        lte_ul_bw = _parse_bw_mhz(sig.get('ulbandwidth'))

        lte_pcell = None
        if primary_b or lte_rsrp != '--':
            lte_pcell = {
                'nt': 7,
                'is_5g': False,
                'cell_connection_status': '1',
                'band': int(primary_b) if primary_b.isdigit() else primary_b,
                'band_label': f'B{primary_b}' if primary_b else '',
                'rsrp': None if lte_rsrp == '--' else lte_rsrp,
                'rsrq': None if lte_rsrq == '--' else lte_rsrq,
                'sinr': None if lte_sinr == '--' else lte_sinr,
                'rssi': None if lte_rssi == '--' else lte_rssi,
                'pci': None if lte_pci == '--' else lte_pci,
                'arfcn': None if lte_earfcn == '--' else lte_earfcn,
                'earfcn_raw': None if lte_earfcn_raw == '--' else lte_earfcn_raw,
                'dl_bw_mhz': lte_dl_bw,
                'ul_bw_mhz': lte_ul_bw,
                'cqi': _clean_val(sig.get('cqi0')),
                'down_mcs': _clean_val(sig.get('dl_mcs')),
                'up_mcs': _clean_val(sig.get('ul_mcs')),
                'transmode': _clean_val(sig.get('transmode')),
                'txpower': _clean_val(sig.get('txpower')),
            }

        # Empty lteseccell_list = "LTE CA not reported" (never fabricate LTE SCells)
        lte_scells = parse_lte_seccell_list(seccell.get('lteseccell_list'))

        # NR carriers from nrseccell_list (handles intermittent n40 + n77 cleanly)
        nr_list = parse_nr_seccell_list(seccell.get('nrseccell_list'))
        top_nr_rsrp = _clean_val(sig.get('nrrsrp')) or '--'
        top_nr_rsrq = _clean_val(sig.get('nrrsrq')) or '--'
        top_nr_sinr = _clean_val(sig.get('nrsinr')) or '--'
        top_nr_arfcn = _parse_earfcn_dl(sig.get('nrearfcn')) or '--'
        top_nr_pci = _clean_val(sig.get('scc_pci')) or '--'
        top_nr_rank = _clean_val(sig.get('nrrank'))
        top_nr_cqi0 = _clean_val(sig.get('nrcqi0'))
        top_nr_dl_bw = _parse_bw_mhz(sig.get('nrdlbandwidth'))
        top_nr_ul_bw = _parse_bw_mhz(sig.get('nrulbandwidth'))
        top_nr_dl_mcs = _clean_val(sig.get('nrdlmcs'))
        top_nr_ul_mcs = _clean_val(sig.get('nrulmcs'))

        nr_pcell = None
        nr_scells = []
        if nr_list:
            # Prefer carrier matching top-level nrearfcn as NR primary; never inherit n77 metrics onto n40
            p_idx = 0
            if top_nr_arfcn != '--':
                for idx, entry in enumerate(nr_list):
                    if entry.get('arfcn') == top_nr_arfcn:
                        p_idx = idx
                        break
            for idx, entry in enumerate(nr_list):
                item = dict(entry)
                if idx == p_idx:
                    item['cell_connection_status'] = '1'
                    item['ri'] = top_nr_rank
                    item['cqi'] = top_nr_cqi0
                    item['down_mcs'] = top_nr_dl_mcs
                    item['up_mcs'] = top_nr_ul_mcs
                    if item.get('dl_bw_mhz') is None:
                        item['dl_bw_mhz'] = top_nr_dl_bw
                    item['ul_bw_mhz'] = top_nr_ul_bw
                    nr_pcell = item
                else:
                    item['cell_connection_status'] = '2'
                    nr_scells.append(item)
        elif top_nr_rsrp != '--' or top_nr_arfcn != '--':
            nr_pcell = {
                'nt': 8,
                'is_5g': True,
                'cell_connection_status': '1',
                'band': '',
                'band_label': '5G NR',
                'arfcn': None if top_nr_arfcn == '--' else top_nr_arfcn,
                'pci': None if top_nr_pci == '--' else top_nr_pci,
                'dl_bw_mhz': top_nr_dl_bw,
                'ul_bw_mhz': top_nr_ul_bw,
                'rsrp': None if top_nr_rsrp == '--' else top_nr_rsrp,
                'rsrq': None if top_nr_rsrq == '--' else top_nr_rsrq,
                'sinr': None if top_nr_sinr == '--' else top_nr_sinr,
                'ri': top_nr_rank,
                'cqi': top_nr_cqi0,
                'down_mcs': top_nr_dl_mcs,
                'up_mcs': top_nr_ul_mcs,
            }

        endc_status = str(status.get('EndcStatus', '')).strip()
        is_endc = (endc_status == '1') or bool(lte_pcell and nr_pcell)

        # Clean combined band display (never stripping 'B' from composite band strings)
        band_tokens = []
        if primary_b:
            band_tokens.append(f'B{primary_b}')
        for sc in lte_scells:
            if sc['band_label'] and sc['band_label'] not in band_tokens:
                band_tokens.append(sc['band_label'])
        for nr in ([nr_pcell] if nr_pcell else []) + nr_scells:
            if nr['band_label'] and nr['band_label'] not in band_tokens:
                band_tokens.append(nr['band_label'])
        band_disp = ' + '.join(band_tokens) if band_tokens else 'Auto'

        rsrp_5g = (nr_pcell.get('rsrp') if nr_pcell else None) or top_nr_rsrp
        rsrq_5g = (nr_pcell.get('rsrq') if nr_pcell else None) or top_nr_rsrq
        sinr_5g = (nr_pcell.get('sinr') if nr_pcell else None) or top_nr_sinr
        nr_pci = (nr_pcell.get('pci') if nr_pcell else None) or top_nr_pci
        nr_arfcn = (nr_pcell.get('arfcn') if nr_pcell else None) or top_nr_arfcn

        neighbors = {
            'lte': parse_neighbor_cell_list(nbr.get('nbrcell_ltelist'), is_nr=False),
            'nr': parse_neighbor_cell_list(nbr.get('nbrcell_nrlist'), is_nr=True),
            'raw_lte': str(nbr.get('nbrcell_ltelist') or ''),
            'raw_nr': str(nbr.get('nbrcell_nrlist') or ''),
        }

        return {
            'band': band_disp,
            'band_raw': _clean_val(sig.get('band')) or '',
            'band_info': _clean_val(sig.get('bandInfo')) or '',
            'primary_b': primary_b,
            'mode': str(status.get('CurrentNetworkTypeEx') or sig.get('mode') or '5G/4G'),
            'cell_id': cell_id,
            'pci': lte_pci,
            'earfcn': lte_earfcn,
            'lte_pci': lte_pci,
            'lte_earfcn': lte_earfcn,
            'lte_earfcn_raw': lte_earfcn_raw,
            'nr_pci': nr_pci,
            'nr_arfcn': nr_arfcn,
            'locked_hex': self.locked_summary,
            'rsrp_4g': lte_rsrp,
            'rsrq_4g': lte_rsrq,
            'sinr_4g': lte_sinr,
            'rssi_4g': lte_rssi,
            'rsrp_5g': rsrp_5g,
            'rsrq_5g': rsrq_5g,
            'sinr_5g': sinr_5g,
            'nrrank': top_nr_rank,
            'nrcqi0': top_nr_cqi0,
            'nrulbandwidth': _clean_val(sig.get('nrulbandwidth')),
            'nrdlbandwidth': _clean_val(sig.get('nrdlbandwidth')),
            'nrdlmcs': top_nr_dl_mcs,
            'nrulmcs': top_nr_ul_mcs,
            'transmode': _clean_val(sig.get('transmode')),
            'endc_status': endc_status,
            'current_network_type_ex': str(status.get('CurrentNetworkTypeEx', '')).strip(),
            'connection_status': str(status.get('ConnectionStatus', '')).strip(),
            'lte_ca_reported': bool(lte_scells),
            'is_endc': is_endc,
            'lte_pcell': lte_pcell,
            'lte_scells': lte_scells,
            'nr_pcell': nr_pcell,
            'nr_scells': nr_scells,
            'ca': {
                'is_endc': is_endc,
                'lte_pcell': lte_pcell,
                'lte_scells': lte_scells,
                'nr_pcell': nr_pcell,
                'nr_scells': nr_scells,
            },
            'neighbors': neighbors,
            **self.get_traffic(),
        }

    def get_traffic(self):
        """Live rates (bytes/s) and the router's lifetime byte counter."""
        data = self._get_optional('monitoring/traffic-statistics')
        down, up = str(data.get('TotalDownload', '')), str(data.get('TotalUpload', ''))
        return {
            'rx_speed': _clean_val(data.get('CurrentDownloadRate')),
            'tx_speed': _clean_val(data.get('CurrentUploadRate')),
            'total_statistics': int(down) + int(up) if down.isdigit() and up.isdigit() else None,
        }

    def get_operator(self):
        plmn = self._get_optional('net/current-plmn')
        return {'plmn': _clean_val(plmn.get('Numeric')) or '',
                'name': _clean_val(plmn.get('FullName')) or _clean_val(plmn.get('ShortName')) or ''}

    def get_devices(self):
        """Devices the router lists as connected right now."""
        error = None
        for endpoint, read in (
            ('lan/HostInfo', lambda _conn, cli: cli.lan.host_info()),
            ('wlan/host-list', lambda _conn, cli: cli.wlan.host_list()),
            # The newest one is a JSON list, which huawei-lte-api 3.0.0 cannot take
            ('system/HostInfo', lambda conn, _cli: conn.requests_session.get(
                f'{conn.url}api/system/HostInfo', timeout=conn.timeout).json()),
        ):
            try:
                data = self._call(endpoint, read) or {}
                break
            except (HuaweiUnsupportedError, HuaweiPermissionError) as e:
                error = e
        else:
            raise error
        hosts = data if isinstance(data, list) else (data.get('Hosts') or {}).get('Host') or []
        rows = []
        for h in hosts:
            h = {k.lower(): v for k, v in h.items()}
            if str(h.get('active', '1')) not in ('1', 'True'):
                continue
            wired = 'ethernet' in str(h.get('interfacetype', '')).lower() or 'lan' == str(h.get('interfacetype', '')).lower()
            rows.append({'name': str(h.get('actualname') or h.get('hostname') or ''),
                         'ip': str(h.get('ipaddress') or '').split(';')[0],
                         'mac': str(h.get('macaddress') or ''), 'link': 'lan' if wired else 'wifi'})
        return rows

    def send_ussd(self, code, timeout=25.0, poll_interval=1.5):
        """Send a USSD code and wait for the network's reply."""
        self._call('ussd/send', lambda _conn, cli: cli.ussd.send(str(code)), allow_cached_skip=False)
        deadline = time.monotonic() + timeout
        while True:
            try:
                reply = self._call('ussd/get', lambda _conn, cli: cli.ussd.get() or {},
                                   allow_cached_skip=False, cache_unsupported=False)
                text = _clean_val((reply or {}).get('content'))
                if text:
                    return text
            except (HuaweiAuthError, HuaweiPermissionError):
                raise
            except HuaweiError:
                pass  # the router answers with an error code until the network replies
            if time.monotonic() >= deadline:
                raise HuaweiError(tr('The network did not reply to {code}.', code=code), endpoint='ussd/get')
            time.sleep(poll_interval)

    # ------------------------------------------------------------------ Network mode & band lock

    def get_net_mode(self):
        """Read net/net-mode only; never fall back to permission-gated m-net-mode/net-mode-ex on 100003."""
        res = self._call('net/net-mode', lambda conn, _cli: conn.get('net/net-mode') or {})
        if not isinstance(res, dict) or ('LTEBand' not in res and 'NetworkMode' not in res):
            raise HuaweiError('net/net-mode returned an empty or unexpected payload.', endpoint='net/net-mode')
        self._last_net_mode = dict(res)
        if 'LTEBand' in res:
            self.locked_summary = decode_lte_band_mask(res.get('LTEBand'))
        return res

    def get_band_lock(self):
        """Current lock in the same shape every backend uses."""
        net = self.get_net_mode()
        locks = {} if 'NRBand' in net else self._read_lock_freq()
        self.cell_locked = any((side or {}).get('lock_mode') in ('1', '2') for side in locks.values())
        lte_bands = _locked_bands(locks.get('lte_info'))
        lte_hex = f'{band_mask(lte_bands):X}' if lte_bands else str(net.get('LTEBand') or '').strip().upper().replace('0X', '')
        return {
            'lte_hex': 'AUTO' if self._is_all_lte(lte_hex) else lte_hex,
            'mode': str(net.get('NetworkMode') or '00').strip() or '00',
            'nr_bands': (self._nr_lock(net) if 'NRBand' in net
                         else _locked_bands(locks['nr_info']) if locks.get('nr_info') else list(self._nr_sent)),
        }

    def _supported_lte_mask(self):
        """Every LTE band the router says it has, or 0."""
        if self._lte_supported is None:
            entries = (self._get_optional('net/net-mode-list').get('LTEBandList') or {}).get('LTEBand') or []
            mask = 0
            for entry in entries if isinstance(entries, list) else [entries]:
                try:
                    value = int(str(entry.get('Value')), 16)
                except (AttributeError, ValueError):
                    continue
                if value.bit_count() <= 40:  # wider is the "All bands" entry, not what the radio has
                    mask |= value
            self._lte_supported = mask
        return self._lte_supported

    def _is_all_lte(self, lte_hex):
        try:
            value = int(lte_hex, 16)
        except ValueError:
            return True
        if value in (int(self.auto_hex, 16), 0x7FFFFFFFFFFFFFFF):
            return True
        supported = self._supported_lte_mask()
        return bool(supported) and value & supported == supported

    # net/lock-freq is how the newer web UI locks 5G bands and cells, one half for 4G and one for 5G.
    # lock_mode: 0 open, 1 frequency, 2 cell, 3 bands.

    def _read_lock_freq(self):
        """The halves this firmware offers, {} when it has none. A half that cannot be read is None."""
        try:
            res = self._call('net/lock-freq', lambda conn, _cli: conn.get('net/lock-freq') or {}, cache_key='GET:net/lock-freq')
        except HuaweiPermissionError:
            # The H168-383 refuses the read and takes the write
            offered = str(self._feature_switches.get('lock_freq_switch') or '0').strip() != '0'
            return {'lte_info': None, 'nr_info': None} if offered else {}
        except (HuaweiUnsupportedError, HuaweiRequestFormatError):
            return {}
        return {k: res[k] for k in ('lte_info', 'nr_info') if isinstance(res, dict) and isinstance(res.get(k), dict)}

    def _write_lock_freq(self, changes, locks, mode='00'):
        """changes: {'nr_info': [{'band': 78}]}, with 'freq' and 'pci' for a cell and [] to open that half."""
        unused = {'03': 'nr_info', '08': 'lte_info'}.get(str(mode))
        error = None
        # The H155 web UI lists the bands (77,78) in all_bands and the H168 one sends a hex mask
        for as_mask in (False, True):
            payload = {}
            for side in ('lte_info', 'nr_info'):
                if side in changes:
                    entries = changes[side]
                    bands = [e['band'] for e in entries]
                    payload[side] = {
                        'lock_mode': '0' if not entries else '2' if 'pci' in entries[0] else '3',
                        'freq_infos': {'freq_info': entries} if entries else '',
                        'all_bands': f'{band_mask(bands):x}' if bands and as_mask else ','.join(map(str, bands)),
                    }
                elif locks.get(side) and side != unused:
                    payload[side] = locks[side]
            try:
                self._call('net/lock-freq', lambda conn, _cli, p=payload: conn.post_set('net/lock-freq', p),
                           allow_cached_skip=False, cache_key='POST:net/lock-freq', cache_unsupported=False)
            except (HuaweiAuthError, HuaweiPermissionError):
                raise
            except HuaweiError as e:
                error = e
                continue
            now = self._read_lock_freq()
            wrong = [side for side, entries in changes.items() if now.get(side) and (
                str(now[side].get('lock_mode') or '0') != payload[side]['lock_mode']
                or entries and sorted(tuple(e.get(k) or 0 for k in ('band', 'freq', 'pci')) for e in _lock_entries(now[side]))
                != sorted(tuple(e.get(k) or 0 for k in ('band', 'freq', 'pci')) for e in entries))]
            if not wrong:
                return
            error = HuaweiError('The router did not keep the new lock (net/lock-freq).',
                                code='READBACK_MISMATCH', endpoint='net/lock-freq')
        raise error

    @staticmethod
    def _nr_lock(net):
        """5G bands the router is limited to. A long list is the firmware's "everything allowed", not a lock."""
        bands = hex_to_band_numbers(str(net.get('NRBand') or '').strip())
        return bands if len(bands) <= 8 else []

    @staticmethod
    def _mode_option(net, mode, is_auto=False):
        """Newer firmwares answer -1 to a net-mode write without the option field that belongs to its mode."""
        if mode == '03':
            return {'LTEBandOption': '0'} if 'LTEBandOption' in net else {}
        if 'networkOption' not in net:
            return {}
        if mode == '08':
            return {'networkOption': '1'}
        # 0 NSA, 1 SA only, 2 both. Keep the user's choice, unless "5G SA only" is what is being left.
        current = str(net['networkOption'] or '2')
        leaving_sa = is_auto or str(net.get('NetworkMode')) == '08'
        return {'networkOption': '2' if current == '1' and leaving_sa else current}

    def _post_net_mode(self, payload):
        self._call('net/net-mode', lambda conn, _cli: conn.post_set('net/net-mode', payload),
                   allow_cached_skip=False, cache_key='POST:net/net-mode', cache_unsupported=False)

    def apply_band(self, lte_hex, mode='00', nr_bands_list=None):
        """Lock LTE bands, 5G bands and network mode with whichever of the two endpoints this firmware uses.

        An empty 5G list opens an earlier 5G lock. nr_skipped tells whether 5G bands were asked for in vain.
        """
        mode = str(mode)
        curr_net = self.get_net_mode()
        nr_list = [int(x) for x in (nr_bands_list or [])]
        has_nr_field = 'NRBand' in curr_net
        locks = {} if has_nr_field else self._read_lock_freq()

        # Never silently fake a 5G lock: older firmwares have no way to set one
        self.nr_skipped = bool(nr_list) and not has_nr_field and 'nr_info' not in locks
        if self.nr_skipped:
            if str(lte_hex).strip().upper() == 'AUTO':
                raise HuaweiUnsupportedError(
                    '5G NR band lock is not supported on this firmware (no NRBand in net/net-mode, no net/lock-freq).',
                    code='NRBAND_ABSENT', endpoint='net/net-mode',
                )
            self._log('[Huawei] Warning: this firmware has no 5G band lock; 5G NR band selection was not sent.')
            nr_list = []

        net_band_orig = curr_net.get('NetworkBand')
        if net_band_orig in (None, ''):
            net_band_orig = '0' if self.model_type == 'brovi_new' else '3fffffff'

        is_auto = str(lte_hex).strip().upper() == 'AUTO'
        if is_auto:
            lte_upper = self.auto_hex.replace('0x', '').replace('0X', '').strip().upper()
        else:
            lte_upper = str(lte_hex).replace('0x', '').replace('0X', '').strip().upper()

        payload = {
            'NetworkMode': mode,
            'NetworkBand': str(net_band_orig),
            'LTEBand': lte_upper,
        }
        lock_changes = {}
        if has_nr_field:
            # The firmware's own "everything" value is not documented, so name every band the app knows,
            # and leave the field alone when it is not a lock.
            open_nr = [*INDIVIDUAL_5G_BANDS.values(), *EXTRA_5G_BANDS] if self._nr_lock(curr_net) else []
            mask = band_mask(nr_list or open_nr)
            if mask:
                payload['NRBand'] = f'{mask:X}'
        elif nr_list:
            lock_changes['nr_info'] = [{'band': b} for b in nr_list]
        elif _locked_bands(locks.get('nr_info')) or ('nr_info' in locks and self._nr_sent):
            lock_changes['nr_info'] = []

        option = self._mode_option(curr_net, mode, is_auto)
        attempts = [{**payload, **option}]
        if option:
            attempts.append(payload)
        if is_auto and self._supported_lte_mask():
            attempts.append({**payload, 'LTEBand': f'{self._supported_lte_mask():X}', **option})
        lte_by_net_mode = True
        for i, attempt in enumerate(attempts):
            try:
                self._post_net_mode(attempt)
                break
            except HuaweiError as exc:
                refused = isinstance(exc, HuaweiUnsupportedError)
                if refused and i + 1 < len(attempts):
                    continue
                if refused and 'lte_info' in locks:
                    # The 4.x web UI only sets the mode here and locks 4G bands through net/lock-freq too
                    lte_by_net_mode = False
                    break
                self._log(
                    f'[Huawei] net/net-mode write rejected ({exc.code or type(exc).__name__}): '
                    f'switches={project_safe_diag(self._feature_switches)} current={project_safe_diag(curr_net)} '
                    f'sent={project_safe_diag(attempt)}'
                )
                if refused and exc.code == '-1':
                    raise HuaweiUnsupportedError(
                        'POST net/net-mode rejected (code -1): firmware may disable manual band writes '
                        'or reject one of the selected bands/mode.',
                        code='-1', endpoint='net/net-mode',
                    ) from exc
                raise

        lte_bands = [] if is_auto else hex_to_band_numbers(lte_upper)
        if not lte_by_net_mode:
            if str(self.get_net_mode().get('NetworkMode', '')).strip() != mode:
                self._post_net_mode({'NetworkMode': mode, **option})
            if lte_bands or _locked_bands(locks['lte_info']) or locks['lte_info'] is None:
                lock_changes['lte_info'] = [{'band': b} for b in lte_bands]
        elif _locked_bands(locks.get('lte_info')):
            lock_changes['lte_info'] = []  # a band lock left there would narrow the one just set

        if lock_changes:
            try:
                self._write_lock_freq(lock_changes, locks, mode)
            except HuaweiAuthError:
                raise
            except HuaweiError:
                # Half a lock is worse than none
                if lte_by_net_mode:
                    old_mode = str(curr_net.get('NetworkMode') or '00')
                    old = {k: curr_net[k] for k in ('NetworkMode', 'NetworkBand', 'LTEBand') if curr_net.get(k)}
                    try:
                        self._post_net_mode({**old, **self._mode_option(curr_net, old_mode)})
                    except HuaweiError as e:
                        self._log(f'[Huawei] could not put the previous 4G bands back: {e}')
                raise
        if not has_nr_field:
            self._nr_sent = nr_list if locks.get('nr_info', {}) is None else []

        # Follow-up readback verification (compare hex numerically, not string equality)
        check = self.get_net_mode()
        actual_lte = str(check.get('LTEBand', '')).strip().upper().replace('0X', '')
        actual_mode = str(check.get('NetworkMode', '')).strip()
        if lte_by_net_mode:
            try:
                lte_matches = int(actual_lte, 16) == int(lte_upper, 16)
            except ValueError:
                lte_matches = actual_lte == lte_upper
            if is_auto and not lte_matches:
                # Some firmwares answer with just the bands they have. Four or fewer unchanged ones are the old lock.
                unchanged = actual_lte == str(curr_net.get('LTEBand', '')).strip().upper().replace('0X', '')
                lte_matches = not unchanged or len(hex_to_band_numbers(actual_lte)) > 4
        else:
            lte_matches = True  # _write_lock_freq has checked it
        if not lte_matches or (actual_mode and actual_mode != mode):
            raise HuaweiError(
                f'net/net-mode readback mismatch: got NetworkMode={actual_mode!r}, LTEBand={actual_lte!r} '
                f'(expected mode={mode!r}, LTEBand={lte_upper!r})',
                code='READBACK_MISMATCH', endpoint='net/net-mode',
            )

        self.locked_summary = decode_lte_band_mask(actual_lte if lte_by_net_mode else 'AUTO' if is_auto else lte_upper)
        return check

    # ------------------------------------------------------------------ Cell lock (honest guards)

    CELL_LOCK_ENDPOINTS = ('net/lock-freq', 'ntwk/celllock', 'net/cell-lock')

    def cell_lock_blocked(self):
        """Error code when every cell lock endpoint has already been refused, else ''."""
        states = [self.get_capability(e) for e in self.CELL_LOCK_ENDPOINTS]
        if not all(s in ('E', 'F') for s in states):
            return ''
        return '100003' if 'E' in states else '-1'

    def _serving_nr_band(self, arfcn):
        """A 5G frequency can belong to several bands (n77 and n78), so take the band of the cell the router sees on it."""
        sig = self.get_signal()
        for cell in (sig['nr_pcell'], *sig['nr_scells'], *self.get_neighbor_cells()['nr']):
            band = re.sub(r'\D', '', str((cell or {}).get('band') or ''))
            if band and str(cell.get('arfcn')) == str(arfcn):
                return int(band)
        raise HuaweiError(tr('The router does not see a cell on frequency {earfcn} now.', earfcn=arfcn), endpoint='net/lock-freq')

    def apply_cell_lock(self, pci, earfcn, enable=True):
        """Attempt cell lock only if not cached permission-gated (100003) or unsupported (-1)."""
        locks = self._read_lock_freq()
        if locks:
            if enable:
                lte = lte_frequency(earfcn)
                band = lte[0] if lte else self._serving_nr_band(earfcn)
                side = 'lte_info' if lte else 'nr_info'
                if side not in locks:
                    raise HuaweiUnsupportedError(f'net/lock-freq has no {side} on this firmware.', code='-1', endpoint='net/lock-freq')
                changes = {side: [{'band': band, 'freq': int(earfcn), 'pci': int(pci)}]}
            else:
                changes = {side: [] for side, now in locks.items() if now is None or now.get('lock_mode') in ('1', '2')}
            if changes:
                self._write_lock_freq(changes, locks, self.get_net_mode().get('NetworkMode'))
            return {'ok': True, 'endpoint': 'net/lock-freq'}

        flag = '1' if enable else '0'
        pci_val = str(pci) if enable else '0'
        earfcn_val = str(earfcn) if enable else '0'

        attempts = (
            ('net/lock-freq', {'FreqLock': flag, 'Earfcn': earfcn_val, 'Pci': pci_val}),
            ('ntwk/celllock', {'enable': flag, 'pci': pci_val, 'earfcn': earfcn_val, 'cellRAT': '7'}),
            ('net/cell-lock', {'pci': pci_val, 'earfcn': earfcn_val, 'enable': flag}),
        )

        permission_errors = []
        unsupported_errors = []
        other_errors = []

        for endpoint, payload in attempts:
            try:
                self._call(endpoint, lambda conn, _cli, ep=endpoint, p=payload: conn.post_set(ep, p))
                return {'ok': True, 'endpoint': endpoint}
            except HuaweiAuthError:
                raise
            except HuaweiPermissionError as e:
                permission_errors.append(f'{endpoint} (100003)')
            except HuaweiUnsupportedError as e:
                unsupported_errors.append(f'{endpoint} ({e.code})')
            except HuaweiError as e:
                other_errors.append(f'{endpoint} ({e})')

        if permission_errors and not other_errors:
            raise HuaweiPermissionError(
                'Cell lock is permission-gated on this account/firmware (100003): '
                + ', '.join(permission_errors),
                code='100003', endpoint='net/lock-freq',
            )
        if unsupported_errors and not other_errors:
            raise HuaweiUnsupportedError(
                'Cell lock is unsupported on this firmware (-1/100002): '
                + ', '.join(unsupported_errors),
                code='-1', endpoint='net/lock-freq',
            )
        details = ', '.join(permission_errors + unsupported_errors + other_errors)
        raise HuaweiError(f'Cell lock failed across all endpoints: {details}', endpoint='net/lock-freq')

    # ------------------------------------------------------------------ Antenna (AntennaTypeEnum)

    def get_antenna_mode(self):
        """Selected antenna, or None when the firmware does not say."""
        value = str(self._get_optional('device/antenna_set_type').get('antennasettype', '')).strip()
        return {'0': 'internal', '1': 'external', '2': 'external_1', '3': 'auto'}.get(value)

    def set_antenna_mode(self, mode):
        """Set Huawei antenna mode using verified AntennaTypeEnum (0/1/2/3; rejects MIX)."""
        key = str(mode).strip().lower()
        if key == 'mix':
            raise ValueError('MIX antenna mode does not exist in Huawei AntennaTypeEnum (use Internal, External, or Auto).')
        if key not in HUAWEI_ANTENNA_MAP:
            raise ValueError(f'Unsupported Huawei antenna mode: {mode!r} (valid: Internal=0, External 1&2=1, External 1=2, Auto=3)')

        if str(self._feature_switches.get('antenna_select_switch', '')).strip() == '0':
            raise HuaweiUnsupportedError(
                'Antenna selection is disabled on this firmware (antenna_select_switch=0).',
                code='ANTENNA_SWITCH_OFF', endpoint='device/antenna_set_type',
            )

        enum_val = HUAWEI_ANTENNA_MAP[key]
        # Try client antenna_settings/antenna_set_type without swallowing errors into fake success
        errors = []
        for endpoint, payload in (
            ('device/antenna_set_type', {'antennasettype': str(enum_val)}),
            ('device/antenna_type', {'antennatype': str(enum_val)}),
        ):
            try:
                self._call(endpoint, lambda conn, _cli, ep=endpoint, p=payload: conn.post_set(ep, p))
                return {'ok': True, 'endpoint': endpoint, 'antenna_type': enum_val,
                        'label': HUAWEI_ANTENNA_LABELS[enum_val]}
            except HuaweiAuthError:
                raise
            except (HuaweiPermissionError, HuaweiUnsupportedError, HuaweiError) as e:
                errors.append(e)

        # Propagate the most specific failure honestly
        if all(isinstance(e, HuaweiPermissionError) for e in errors):
            raise errors[0]
        if all(isinstance(e, HuaweiUnsupportedError) for e in errors):
            raise errors[0]
        raise HuaweiError(
            'Antenna write failed: ' + '; '.join(str(e) for e in errors),
            code=errors[0].code if errors else None,
            endpoint='device/antenna_set_type',
        )

    # ------------------------------------------------------------------ WAN reattach (mobile-dataswitch only)

    def reattach_wan(self, *, drop_timeout=10.0, reconnect_timeout=30.0, poll_interval=1.0):
        """Toggle dialup/mobile-dataswitch (0 -> poll drop -> 1 -> poll reconnect).

        Never uses unverified dialup/dial Action=0 fallback.
        """
        def switch(value):
            self._call('dialup/mobile-dataswitch',
                       lambda conn, _cli: conn.post_set('dialup/mobile-dataswitch', {'dataswitch': value}),
                       allow_cached_skip=False)

        def wait_for_drop():
            drop_deadline = time.monotonic() + max(0.0, float(drop_timeout))
            while time.monotonic() < drop_deadline:
                st = self._get_optional('monitoring/status')
                csps = self._get_optional('net/csps_state')
                conn_st = str(st.get('ConnectionStatus', '')).strip()
                ps_st = str(csps.get('psstate', '')).strip()
                if (conn_st and conn_st != '901') or ps_st == '0':
                    break
                if poll_interval > 0:
                    time.sleep(poll_interval)

        toggle_mobile_data(switch, wait_for_drop, HuaweiAuthError)

        reconn_deadline = time.monotonic() + max(0.0, float(reconnect_timeout))
        last_conn = ''
        last_cs = ''
        last_ps = ''
        while True:
            st = self._get_optional('monitoring/status')
            csps = self._get_optional('net/csps_state')
            last_conn = str(st.get('ConnectionStatus', '')).strip()
            last_cs = str(csps.get('csstate', '')).strip()
            last_ps = str(csps.get('psstate', '')).strip()
            if last_conn == '901' and (not last_ps or last_ps == '1'):
                return {'ok': True, 'connection_status': last_conn, 'csstate': last_cs, 'psstate': last_ps}
            if time.monotonic() >= reconn_deadline:
                return {'ok': False, 'connection_status': last_conn, 'csstate': last_cs, 'psstate': last_ps}
            if poll_interval > 0:
                time.sleep(poll_interval)

    def wait_for_attach(self, *, require_nr=False, timeout=15.0, poll_interval=1.0):
        """Poll monitoring/status until mobile data is up (ConnectionStatus 901)."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            state = str(self._get_optional('monitoring/status').get('ConnectionStatus', '')).strip()
            nr_attached = False
            if state == '901' and require_nr:
                sig = self._get_optional('device/signal')
                nr_attached = _clean_val(sig.get('nrrsrp')) is not None
            if (state == '901' and (not require_nr or nr_attached)) or time.monotonic() >= deadline:
                return {'connected': state == '901', 'connect_status': state, 'nr_attached': nr_attached}
            time.sleep(poll_interval)

    # ------------------------------------------------------------------ DMZ / UPnP (per-endpoint honest results)

    def set_dmz_upnp(self, pc_ip, enable=True):
        """Write security/dmz and security/upnp independently and report per-endpoint results."""
        status_int = 1 if enable else 0
        results = {}

        for key, endpoint, payload in (
            ('dmz', 'security/dmz', {'DmzStatus': status_int, 'DmzIPAddress': str(pc_ip).strip()}),
            ('upnp', 'security/upnp', {'UpnpStatus': status_int}),
        ):
            try:
                self._call(endpoint, lambda conn, _cli, ep=endpoint, p=payload: conn.post_set(ep, p))
                readback = self._get_optional(endpoint)
                results[key] = {'ok': True, 'error': None, 'readback': readback}
            except HuaweiAuthError:
                raise
            except Exception as e:
                results[key] = {'ok': False, 'error': str(e), 'code': getattr(e, 'code', None)}

        return results

    # ------------------------------------------------------------------ SIM / PIN / PUK (with readback)

    def get_pin_status(self):
        return self._call('pin/status', lambda _conn, cli: cli.pin.status() or {})

    def get_simlock_status(self):
        return self._call('pin/simlock', lambda _conn, cli: cli.pin.simlock() or {})

    def enter_pin(self, pin):
        resp = self._call('pin/operate', lambda _conn, cli: cli.pin.operate('0', current_pin=str(pin)),
                          allow_cached_skip=False)
        status = self.get_pin_status()
        sim_state = str(status.get('SimState', '')).strip()
        verified = sim_state in ('257', '258')
        return {'ok': verified, 'response': resp, 'status': status, 'sim_state': sim_state}

    def enter_puk(self, puk, new_pin):
        resp = self._call(
            'pin/operate',
            lambda _conn, cli: cli.pin.operate('4', new_pin=str(new_pin), puk_code=str(puk)),
            allow_cached_skip=False,
        )
        status = self.get_pin_status()
        sim_state = str(status.get('SimState', '')).strip()
        verified = sim_state in ('257', '258')
        return {'ok': verified, 'response': resp, 'status': status, 'sim_state': sim_state}

    def save_pin(self):
        """Ask the router to save the verified PIN; errors propagate honestly."""
        return self._call('pin/save-pin', lambda _conn, cli: cli.pin.save_pin(), allow_cached_skip=False)

    # ------------------------------------------------------------------ SMS

    def get_sms_count(self):
        return self._call('sms/sms-count', lambda conn, _cli: conn.get('sms/sms-count') or {})

    def get_sms_list(self, page=1, read_count=50):
        """Read the inbox. Firmware without sms/sms-list still gives the last message of each contact."""
        try:
            data = self._call(
                'sms/sms-list',
                lambda _conn, cli: cli.sms.get_sms_list(page, BoxTypeEnum.LOCAL_INBOX, read_count) or {},
            )
        except (HuaweiRequestFormatError, HuaweiSessionExpiredError, HuaweiPermissionError) as e:
            try:
                data = self._call('sms/sms-list-contact',
                                  lambda _conn, cli: cli.sms.sms_list_contact(page, read_count) or {})
            except (HuaweiError, AttributeError):
                raise HuaweiError(
                    f'This firmware rejected sms/sms-list (code {e.code}); '
                    'WebUI uses uncaptured sms-list-phone / sms-list-contact endpoints.',
                    code=e.code, endpoint='sms/sms-list',
                ) from e

        node = data.get('Messages') or data.get('messages') or {} if isinstance(data, dict) else {}
        raw = (node.get('Message') or node.get('message') or []) if isinstance(node, dict) else []
        if isinstance(raw, dict):
            raw = [raw]
        messages = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            m = {str(k).lower(): v for k, v in item.items()}
            messages.append({
                'id': str(m.get('index') or ''),
                'phone': str(m.get('phone') or ''),
                'date': str(m.get('date') or ''),
                'content': str(m.get('content') or ''),
                'unread': str(m.get('smstat')) == '0',
            })
        return messages

    def delete_sms(self, sms_id):
        return self._call('sms/delete-sms', lambda _conn, cli: cli.sms.delete_sms(int(sms_id)), allow_cached_skip=False)

    def mark_sms_read(self, sms_id):
        return self._call('sms/set-read', lambda _conn, cli: cli.sms.set_read(int(sms_id)), allow_cached_skip=False)

    def send_sms(self, phone, content):
        return self._call(
            'sms/send-sms',
            lambda _conn, cli: cli.sms.send_sms([str(phone)], str(content)),
            allow_cached_skip=False,
        )

    def reboot(self):
        try:
            return self._call(
                'device/control',
                lambda conn, _cli: conn.post_set('device/control', {'Control': 1}),
                allow_cached_skip=False,
            )
        finally:
            self.close()
