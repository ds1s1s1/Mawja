"""TP-Link 4G/5G routers (Archer NX600 / EX series) via tplinkrouterc6u."""

from base64 import b64decode
import http.client
import json
import re
import socket
import threading
import time

try:
    import requests as _requests
except ImportError:
    _requests = None

try:
    import urllib3 as _urllib3
except ImportError:
    _urllib3 = None

from ..i18n import tr
from ..signal_utils import hex_to_band_numbers
from . import not_this_router, toggle_mobile_data

try:
    import tplinkrouterc6u
    TPLINK_AVAILABLE = True
except ImportError:
    tplinkrouterc6u = None
    TPLINK_AVAILABLE = False

LTE_STACK = '1,0,0,0,0,0'
PSTACK = '0,0,0,0,0,0'
LIST_STACK = '0,0,0,0,0,0'

SENTINEL_MISSING = 268435455  # 0x0FFFFFFF reported by firmware when an integer field is absent

CANONICAL_NETWORK_MODES = (
    '5G/4G',
    '5G Preferred',
    '5G Only',
    '4G Preferred',
    '4G Only',
    '3G Only',
)

APP_CODE_TO_NETWORK_MODE = {
    '00': '5G/4G',
    '03': '4G Only',
    '08': '5G Only',
}

NETWORK_TYPE_MAP = {
    0: 'No Service',
    1: 'GSM',
    2: 'WCDMA',
    3: '4G LTE',
    4: 'TD-SCDMA',
    5: 'CDMA 1x',
    6: 'CDMA 1x Ev-Do',
    7: '4G+ LTE',
    8: '5G NR',
}

# Verified NX600 simStatusArray_str values (0..7 only)
NX600_SIM_STATUS_MAP = {
    '0': 'No SIM card detected or SIM card error.',
    '1': 'No SIM card detected.',
    '2': 'SIM card error.',
    '3': 'SIM card prepared.',
    '4': 'SIM locked.',
    '5': 'SIM unlocked. Authentication succeeded.',
    '6': 'PIN locked.',
    '7': 'SIM card is locked permanently.',
}

CREDENTIAL_ERROR_CODES = ('71233', '71235')

ACT_ERROR_CODES = {
    '71017': 'HTTP_ERR_CGI_INVALID_ANSI',
    '71233': 'ERR_HTTP_ERR_USER_PWD_NOT_CORRECT',
    '71234': 'HTTP_ERR_USER_BAD_REQUEST',
    '71235': 'ERR_HTTP_ERR_USER_PWD_NOT_ALLOWED',
    '9003': 'CMM_INVALID_ARGUMENTS',
    '9005': 'CMM_INVALID_PARAM_NAME',
    '9006': 'CMM_INVALID_PARAM_TYPE',
    '9007': 'CMM_INVALID_PARAM_VALUE',
    '9802': 'CMM_INVALID_CONFIG_FILE',
    '9804': 'CMM_OBJECT_NOT_SUPPORTED',
    '9805': 'CMM_INSTANCE_NOT_FOUND',
    '9812': 'CMM_REACH_MAX_INSTANCE_NUM',
}

CONNECTED_LINK_STATES = ('2', '4')
DISCONNECTED_LINK_STATES = ('0', '1', '3')

# Verified NX600 DEV2_LTE_BAND_SEARCH scan enums (advanceLte.htm)
BAND_SEARCH_ACTIONS = {
    '4g': '3',  # START_4G
    '5g': '4',  # START_5G
}

BAND_SEARCH_STATUS = {
    '0': 'IDLE',
    '1': 'SEARCHING',
    '2': 'SUCC',
    '3': 'FAIL',
    '4': 'CANCELLING',
}

BAND_SEARCH_FAIL_CODES = {
    '0': 'No error',
    '1': 'Searching timeout',
    '2': 'Command request failed',
    '3': 'Command response failed',
    '4': 'No valid result',
    '5': 'Internal error',
}

# Explicit allowlist for one-time diagnostic logging (never logs credentials,
# tokens, cookies, IMEI/IMSI/ICCID/MSISDN, cell IDs, or SMS sender/content).
SAFE_DIAG_FIELDS = frozenset({
    '__stack', 'enable', 'connectStatus', 'networkType', 'roamingStatus', 'simStatus',
    'smsUnreadCount', 'sigLevel', 'rfInfoRsrp', 'rfInfoRsrq', 'rfInfoSnr',
    'totalStatistics', 'curRxSpeed', 'curTxSpeed',
    'cellConnectionStatus', 'band', 'ARFCN', 'PCI', 'RSRP', 'RSRQ', 'SNR',
    'SSRSRP', 'SSRSRQ', 'SSSINR', 'TAC', 'downBandWidth', 'upBandWidth',
    'downFreq', 'upFreq', 'signalStrength',
    'RI', 'PMI', 'CQI', 'downMCS', 'upMCS', 'numRbs', 'tbSize',
    'downlinkModType', 'uplinkModType', 'txPowerPUCCH',
    'selectedMode', 'selectedBand', 'supportModeList', 'status', 'failCode',
    'networkPreferredModeSelected', 'networkPreferredModeOptionList',
    'antennaType', 'dataSwitchStatusBackup', 'dataSwitch',
    'modelName', 'hardwareVersion', 'softwareVersion', 'LTE_SoftwareVersion', 'X_TP_ProductID',
    'X_TP_FullconeNATEnabled', 'fullconeNATEnabled', 'maxMTUSize', 'connIPv6Enabled', 'connStatusV4',
    'channel', 'operatingChannelBandwidth', 'autoChannelEnable', 'transmitPower',
    'MUMIMOEnable', 'OFDMAEnable', 'TWTEnable', 'BSSColorEnable', 'X_TP_TxBFEnable',
    'upTotalBW',
})

_EMPTY_STRS = ('', '--', 'None', 'none', 'null')


class TPLinkError(Exception):
    """Base error for TP-Link controller operations."""


class TPLinkAuthError(TPLinkError):
    """Credential or authentication rejection; must not trigger broad retries."""


class TPLinkSessionExpiredError(TPLinkError):
    """Session expired or unauthenticated response (HTTP 401/403 or login HTML)."""


class TPLinkActError(TPLinkError):
    """Non-zero act errorcode/ret or missing expected data from req_act."""

    def __init__(self, message, code=None, oid=''):
        super().__init__(message)
        self.code = str(code) if code is not None else None
        self.oid = oid


def _load_ex_clients():
    """Prefer TPLinkEXClient (AES-CBC, verified on NX600) before GCM variants."""
    if tplinkrouterc6u is None:
        return []
    names = ('TPLinkEXClient', 'TPLinkEXClientGCM', 'TPLinkEXClientGCMOAEP')
    return [(name, getattr(tplinkrouterc6u, name)) for name in names if hasattr(tplinkrouterc6u, name)]


EX_CLIENTS = _load_ex_clients()


def format_ex_attr(key, value):
    """Serialize a key/value pair as a safe EX JSON object member."""
    return f'{json.dumps(str(key))}:{json.dumps(str(value))}'


def format_ex_attrs(pairs):
    """Serialize a dict or sequence of (key, value) pairs into EX req_act attrs."""
    items = pairs.items() if isinstance(pairs, dict) else pairs
    return [format_ex_attr(k, v) for k, v in items]


def normalize_act_values(values):
    """Unwrap EX req_act slots across [dict], [[dict, dict]], [None], and {0: dict}."""
    if not values:
        return []
    if isinstance(values, dict):
        if all(str(k).isdigit() for k in values.keys()) and any(isinstance(v, dict) for v in values.values()):
            return [v for v in values.values() if isinstance(v, dict)]
        return [values]
    if isinstance(values, (list, tuple)):
        out = []
        for item in values:
            if item is None:
                continue
            if isinstance(item, dict):
                out.extend(normalize_act_values(item))
            elif isinstance(item, (list, tuple)):
                out.extend(normalize_act_values(item))
        return out
    return []


def project_safe_diag(data):
    """Return only allowlisted non-sensitive diagnostic fields from a dict."""
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k in SAFE_DIAG_FIELDS}


def _clean_numeric(value):
    """Return float for valid telemetry numbers, or None for missing / 268435455 sentinel."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in _EMPTY_STRS:
        return None
    s = re.sub(r'(?:dBm|dB)$', '', s, flags=re.IGNORECASE).strip()
    if not s:
        return None
    try:
        num = float(s)
    except ValueError:
        return None
    if int(num) == SENTINEL_MISSING and num == int(num):
        return None
    return num


def _clean_int_str(value):
    """Return stringified integer if present and not the 268435455 sentinel, else None."""
    num = _clean_numeric(value)
    if num is None:
        return None
    return str(int(num)) if num.is_integer() else str(num)


def _format_dbm(value):
    num = _clean_numeric(value)
    if num is None:
        return None
    val = int(num) if num.is_integer() else round(num, 1)
    return f'{val}dBm'


def _format_db(value):
    num = _clean_numeric(value)
    if num is None:
        return None
    val = int(num) if num.is_integer() else round(num, 1)
    return f'{val}dB'


def _format_scaled_sinr(value):
    """NX600 reports LTE SNR and NR SSSINR in tenths of a dB (divide by 10)."""
    num = _clean_numeric(value)
    if num is None:
        return None
    scaled = round(num / 10.0, 1)
    val = int(scaled) if scaled.is_integer() else scaled
    return f'{val}dB'


def _scale_div(value, divisor):
    """Divide valid telemetry numeric field by divisor, filtering 268435455 sentinel."""
    num = _clean_numeric(value)
    if num is None:
        return None
    scaled = round(num / divisor, 1)
    return int(scaled) if scaled.is_integer() else scaled


def _scale_mul(value, factor):
    """Multiply valid telemetry numeric field by factor, filtering 268435455 sentinel."""
    num = _clean_numeric(value)
    if num is None:
        return None
    scaled = num * factor
    return int(scaled) if float(scaled).is_integer() else round(scaled, 1)


def _clean_str(value):
    """Return non-empty raw string if not a missing/sentinel marker, else None."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in _EMPTY_STRS or s == str(SENTINEL_MISSING):
        return None
    return s


def parse_band_list(raw_band_list):
    """Parse DEV2_LTE_BAND_SEARCH.bandList ('band,operator,PLMN,currentFlag;...').

    Preserves raw band tokens and exposes current_isp separately without treating
    currentFlag as a generic allowed bit.
    """
    entries = []
    for item in str(raw_band_list or '').split(';'):
        item = item.strip()
        if not item:
            continue
        fields = [f.strip() for f in item.split(',')]
        band = fields[0] if fields else ''
        if not band:
            continue
        upper = band.upper()
        rat = '5G' if upper.startswith('N') else ('4G' if upper.startswith('B') else '')
        entries.append({
            'band': band,
            'rat': rat,
            'operator': fields[1] if len(fields) >= 2 else '',
            'plmn': fields[2] if len(fields) >= 3 else '',
            'current_isp': len(fields) >= 4 and fields[3] == '1',
        })
    return entries


def _is_credential_error(err):
    text = str(err)
    low = text.lower()
    if any(code in text for code in CREDENTIAL_ERROR_CODES):
        return True
    return ('wrong user or password' in low
            or 'user_pwd_not_correct' in low
            or 'user_pwd_not_allowed' in low)


def _is_session_expired_raw(raw):
    if raw is None or isinstance(raw, dict):
        return False
    low = str(raw).lower()
    return ('<!doctype html' in low or '<html' in low or 'login.htm' in low)


def _is_session_expired_error(err):
    text = str(err)
    low = text.lower()
    if _is_session_expired_raw(text):
        return True
    if any(tok in low for tok in ('http 401', 'http 403', 'status 401', 'status 403', 'code 401', 'code 403')):
        return True
    return bool(re.search(r'\b(401|403)\b', text)) and ('http' in low or 'unauth' in low or 'forbid' in low or 'response' in low)


def _connection_drop_types():
    types = [http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError]
    if _requests is not None:
        types.append(_requests.exceptions.ConnectionError)
    if _urllib3 is not None:
        types.append(_urllib3.exceptions.ProtocolError)
    return tuple(types)


_CONNECTION_DROP_TYPES = _connection_drop_types()
_CONNECTION_DROP_MARKERS = (
    'remotedisconnected',
    'remote end closed connection',
    'connection aborted',
    'connection reset by peer',
    'broken pipe',
)


def _read_timeout_types():
    types = [TimeoutError, socket.timeout]
    if _requests is not None:
        types.append(_requests.exceptions.ReadTimeout)
    if _urllib3 is not None:
        types.append(_urllib3.exceptions.ReadTimeoutError)
    return tuple(types)


_READ_TIMEOUT_TYPES = _read_timeout_types()


def _is_read_timeout(err):
    """Detect transient HTTPS read timeouts (e.g. during NX200/NX600 band scans)."""
    seen = set()
    queue = [err]
    while queue:
        cur = queue.pop(0)
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        if isinstance(cur, _READ_TIMEOUT_TYPES):
            return True
        if 'read timed out' in str(cur).lower() or 'readtimeout' in type(cur).__name__.lower():
            return True
        queue.append(getattr(cur, '__cause__', None))
        queue.append(getattr(cur, '__context__', None))
    return False


def _is_connection_drop_error(err):
    """Detect idle keep-alive socket drops (e.g., RemoteDisconnected after ~5 min)."""
    if _is_read_timeout(err):
        return False
    seen = set()
    queue = [err]
    while queue:
        cur = queue.pop(0)
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        if isinstance(cur, _CONNECTION_DROP_TYPES):
            return True
        low = str(cur).lower()
        if any(m in low for m in _CONNECTION_DROP_MARKERS):
            return True
        if isinstance(cur, BaseException):
            if cur.__cause__ is not None:
                queue.append(cur.__cause__)
            if cur.__context__ is not None:
                queue.append(cur.__context__)
            for arg in getattr(cur, 'args', ()):
                if isinstance(arg, BaseException):
                    queue.append(arg)
    return False


def _extract_raw_errorcode(raw):
    """Extract non-zero errorcode/ret from an EX req_act raw response."""
    if raw is None or raw == '':
        return None
    parsed = None
    if isinstance(raw, dict):
        parsed = raw
    elif isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith('{'):
            try:
                parsed = json.loads(stripped)
            except ValueError:
                parsed = None
    if isinstance(parsed, dict):
        for key in ('errorcode', 'errorCode', 'ret', 'errCode'):
            val = parsed.get(key)
            if val is not None and str(val).strip() not in ('', '0'):
                return str(val).strip()
        return None
    m = re.search(r'"?(?:errorcode|ret)"?\s*[:=]\s*"?(-?\d+)"?', str(raw), re.IGNORECASE)
    if m and m.group(1) != '0':
        return m.group(1)
    return None


def _resolve_network_mode(mode):
    s = str(mode).strip()
    if s in CANONICAL_NETWORK_MODES:
        return s
    if s in APP_CODE_TO_NETWORK_MODE:
        return APP_CODE_TO_NETWORK_MODE[s]
    raise ValueError(f'Unsupported TP-Link network mode: {mode!r}')


def _harden_router_encryption(router):
    """Wrap tplinkrouterc6u's AES decryption to tolerate non-UTF-8 firmware bytes (e.g. 0xa0).

    EncryptionWrapperMR/MRGCM.aes_decrypt() in tplinkrouterc6u 5.45.0 uses strict
    UTF-8 decoding, unlike EncryptionWrapper.aes_decrypt() (which uses errors='ignore').
    """
    enc = getattr(router, '_encryption', None)
    if enc is None or getattr(enc, '_ds1_utf8_hardened', False):
        return
    orig_decrypt = getattr(enc, 'aes_decrypt', None)
    if not callable(orig_decrypt):
        return

    def _safe_aes_decrypt(data):
        try:
            return orig_decrypt(data)
        except UnicodeDecodeError:
            make_cipher = getattr(enc, '_make_aes_cipher', None)
            if not callable(make_cipher):
                raise
            if getattr(enc, 'AES_IV_LEN', 16) == 12:
                tag = b64decode(data[-24:])
                raw = b64decode(data[:-24])
                plaintext = make_cipher().decrypt_and_verify(raw, tag)
            else:
                from Crypto.Util.Padding import unpad
                raw = b64decode(data)
                decrypted = make_cipher().decrypt(raw)
                try:
                    plaintext = unpad(decrypted, 16, 'pkcs7')
                except ValueError:
                    plaintext = decrypted.rstrip(b'\x00')
            return plaintext.decode('utf-8', errors='ignore')

    enc.aes_decrypt = _safe_aes_decrypt
    enc._ds1_utf8_hardened = True


class TPLinkController:
    def __init__(self, ip, password, log_callback=None, *,
                 username='user', allow_ip_fallback=False,
                 logout_cooldown=0.45, verify_ssl=False, timeout=12):
        self.ip = ip.strip().replace('http://', '').replace('https://', '').strip('/')
        self.password = password.strip()
        self.username = username.strip() or 'user'
        self.allow_ip_fallback = bool(allow_ip_fallback)
        self.logout_cooldown = max(0.0, float(logout_cooldown))
        self.verify_ssl = bool(verify_ssl)
        self.timeout = timeout
        self.host_url = f'https://{self.ip}'
        self.locked_summary = 'Auto All Bands'
        self.device_info = {}
        self.log_cb = log_callback
        self._session_lock = threading.RLock()
        self._last_logout_ts = 0.0
        self._first_dump_logged = False
        # Reused authorized router client and cached (cls, scheme, username, ip)
        self._router = None
        self._winning_client = None

    def _log(self, msg):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _ex_clients(self):
        return EX_CLIENTS if EX_CLIENTS else _load_ex_clients()

    def _candidate_usernames(self):
        alt = 'user' if self.username == 'admin' else 'admin'
        return (self.username, alt) if self.username in ('admin', 'user') else (self.username,)

    def _apply_logout_cooldown(self):
        if self.logout_cooldown <= 0 or self._last_logout_ts <= 0:
            return
        elapsed = time.time() - self._last_logout_ts
        if elapsed < self.logout_cooldown:
            time.sleep(self.logout_cooldown - elapsed)

    def _open_authorized_router(self):
        if not TPLINK_AVAILABLE and not self._ex_clients():
            raise TPLinkError(tr('The TP-Link library is not installed. Run: py -m pip install tplinkrouterc6u'))

        self._apply_logout_cooldown()

        if self._winning_client:
            cls, scheme, uname, cand_ip = self._winning_client
            url = f'{scheme}://{cand_ip}'
            try:
                router = cls(url, self.password, username=uname, verify_ssl=self.verify_ssl, timeout=self.timeout)
                _harden_router_encryption(router)
                router.authorize()
                return router
            except Exception as e:
                if _is_credential_error(e):
                    self._log(tr('TP-Link authentication rejected ({error}). Stopped retrying to avoid admin lockout.', error=e))
                    raise TPLinkAuthError(tr('Could not log in to the TP-Link router ({url}): {error}',
                                             url=url, error=e)) from e
                self._winning_client = None

        ips_to_try = [self.ip]
        if self.allow_ip_fallback:
            for fallback_ip in ('192.168.1.1', '192.168.0.1'):
                if fallback_ip not in ips_to_try:
                    ips_to_try.append(fallback_ip)

        clients = self._ex_clients()
        usernames = self._candidate_usernames()
        last_err = None

        for candidate_ip in ips_to_try:
            for scheme in ('https', 'http'):
                url = f'{scheme}://{candidate_ip}'
                for label, cls in clients:
                    cred_err = None
                    for uname in usernames:
                        try:
                            router = cls(url, self.password, username=uname,
                                         verify_ssl=self.verify_ssl, timeout=self.timeout)
                            _harden_router_encryption(router)
                            router.authorize()
                            self._winning_client = (cls, scheme, uname, candidate_ip)
                            self.ip = candidate_ip
                            self.host_url = url
                            self._log(tr('Connected to the TP-Link router via {client} ({url}, user={user})',
                                         client=label, url=url, user=uname))
                            return router
                        except Exception as e:
                            last_err = e
                            if _is_credential_error(e):
                                cred_err = e
                                if '71235' in str(e):
                                    break
                                continue
                            break
                    if cred_err is not None:
                        self._log(tr('TP-Link authentication rejected ({error}). Stopped retrying to avoid admin lockout.',
                                     error=cred_err))
                        raise TPLinkAuthError(
                            tr('Could not log in to the TP-Link router ({url}): {error}',
                               url=url, error=cred_err)
                        ) from cred_err
                    if 'rsa_key' in str(last_err) and 'ConnectionPool(' in str(last_err):
                        break  # nothing answered the first request, which is the same for every client

        if 'rsa_key' in str(last_err) and 'ConnectionPool(' not in str(last_err):
            raise TPLinkError(not_this_router('TP-Link')) from last_err  # it has no login keys to give
        raise TPLinkError(tr('Could not log in to the TP-Link router ({url}): {error}',
                             url=self.host_url, error=last_err))

    def _ensure_session(self):
        if self._router is None:
            self._router = self._open_authorized_router()
        return self._router

    def _drop_session(self):
        router = self._router
        self._router = None
        if router is not None:
            try:
                router.logout()
            except Exception as e:
                self._log(f'[TP-Link] logout note: {e}')
            self._last_logout_ts = time.time()

    def _discard_session(self):
        """Drop a dead/disconnected client without calling logout() on a broken socket."""
        router = self._router
        self._router = None
        if router is not None:
            req = getattr(router, 'req', None)
            if req is not None and hasattr(req, 'close'):
                try:
                    req.close()
                except Exception:
                    pass

    def close(self):
        """Log out and close the reused router session."""
        with self._session_lock:
            self._drop_session()

    def _with_session(self, func):
        """Run func(router) under _session_lock, re-authenticating once on expiry or dropped socket."""
        with self._session_lock:
            router = self._ensure_session()
            try:
                return func(router)
            except TPLinkSessionExpiredError:
                self._drop_session()
                router = self._ensure_session()
                return func(router)
            except TPLinkError:
                raise
            except Exception as e:
                if _is_credential_error(e):
                    raise TPLinkAuthError(str(e)) from e
                if _is_connection_drop_error(e):
                    self._log('[TP-Link] Idle session disconnected; re-authenticating once...')
                    self._discard_session()
                    router = self._ensure_session()
                    return func(router)
                if _is_session_expired_error(e):
                    self._drop_session()
                    router = self._ensure_session()
                    return func(router)
                raise

    @staticmethod
    def _get_real_act_item_cls(router):
        act_cls = getattr(router, 'ActItem', None) or getattr(type(router), 'ActItem', None)
        if act_cls is None:
            raise TPLinkActError(tr('Band lock is not available: this client has no req_act/ActItem.'), code='NO_ACTITEM')
        return act_cls

    @staticmethod
    def _normalize_act_values(values):
        return normalize_act_values(values)

    def _exec_act(self, router, op, oid, stack=LTE_STACK, attrs=None, *, require_data=True):
        """Execute a single EX ActItem, inspect errorcode/ret, and verify data slot."""
        act_cls = self._get_real_act_item_cls(router)
        if not hasattr(router, 'req_act'):
            raise TPLinkActError(tr('Band lock is not available: this client has no req_act/ActItem.'),
                                 code='NO_REQ_ACT', oid=oid)
        attr_list = list(attrs) if attrs is not None else []
        try:
            raw_response, slots = router.req_act([act_cls(op, oid, stack, PSTACK, attr_list)])
        except Exception as e:
            if _is_credential_error(e):
                raise TPLinkAuthError(str(e)) from e
            if _is_session_expired_error(e):
                raise TPLinkSessionExpiredError(str(e)) from e
            raise

        if _is_session_expired_raw(raw_response):
            raise TPLinkSessionExpiredError(f'Session expired during {oid}')

        err_code = _extract_raw_errorcode(raw_response)
        if err_code is not None:
            if err_code in CREDENTIAL_ERROR_CODES:
                raise TPLinkAuthError(f'{oid} rejected credentials (code {err_code})')
            label = ACT_ERROR_CODES.get(err_code, 'UNKNOWN_ERROR')
            raise TPLinkActError(f'{oid} returned errorcode {err_code} ({label})', code=err_code, oid=oid)

        items = normalize_act_values(slots)
        if require_data and not items:
            raise TPLinkActError(f'{oid} returned no usable data slot', code='NO_DATA', oid=oid)
        return raw_response, items

    def _read_optional_full(self, router, op, oid, stack):
        """Read a full object (attrs=[]); propagate auth/session errors, log act errors."""
        try:
            _, items = self._exec_act(router, op, oid, stack, [], require_data=True)
            return items
        except (TPLinkAuthError, TPLinkSessionExpiredError):
            raise
        except TPLinkActError as e:
            self._log(f'[TP-Link] {oid} read error: {e}')
            return []

    def _parse_serving_cells(self, raw_cells):
        """Parse DEV2_LTE_SERVING_CELL_INFO entries retaining primary (1) and CA SCells (2)."""
        parsed = []
        for cell in raw_cells:
            if not isinstance(cell, dict):
                continue
            conn_st = str(cell.get('cellConnectionStatus', '')).strip()
            if conn_st == '0':
                continue

            nt_raw = cell.get('networkType')
            try:
                nt_int = int(str(nt_raw).strip()) if nt_raw not in (None, '') else None
            except ValueError:
                nt_int = None
            if nt_int == -1:
                continue

            b_raw = str(cell.get('band') or '').strip()
            if b_raw in ('0', ''):
                continue
            # Verified NX600 enum: 8 = 5G NR; 3 = LTE; 7 = LTE+ (4G+); 4 = TD-SCDMA.
            is_5g = (nt_int == 8) or b_raw.lower().startswith('n')

            band_num = re.sub(r'\D', '', b_raw) if b_raw not in ('0', '--', 'None', '255', '') else ''
            if not band_num:
                continue
            arfcn = _clean_int_str(cell.get('ARFCN'))
            pci = _clean_int_str(cell.get('PCI'))
            cid = _clean_int_str(cell.get('cid'))
            down_freq = _clean_int_str(cell.get('downFreq'))

            if is_5g:
                rsrp = _format_dbm(cell.get('SSRSRP'))
                rsrq = _format_db(cell.get('SSRSRQ'))
                sinr = _format_scaled_sinr(cell.get('SSSINR'))
            else:
                rsrp = _format_dbm(cell.get('RSRP'))
                rsrq = _format_db(cell.get('RSRQ'))
                sinr = _format_scaled_sinr(cell.get('SNR'))

            parsed.append({
                'nt': nt_int,
                'is_5g': is_5g,
                'cell_connection_status': conn_st or '1',
                'band': int(band_num) if band_num.isdigit() else band_num,
                'band_label': (f'n{band_num}' if is_5g else f'B{band_num}') if band_num else '',
                'rsrp': rsrp,
                'rsrq': rsrq,
                'sinr': sinr,
                'pci': pci,
                'arfcn': arfcn,
                'down_freq_mhz': down_freq,
                'up_freq_mhz': _clean_int_str(cell.get('upFreq')),
                'dl_bw_mhz': _scale_div(cell.get('downBandWidth'), 1000.0),
                'ul_bw_mhz': _scale_div(cell.get('upBandWidth'), 1000.0),
                'tx_power_pucch_dbm': _scale_div(cell.get('txPowerPUCCH'), 10.0),
                'tb_size_bits': _scale_mul(cell.get('tbSize'), 8),
                'ri': _clean_int_str(cell.get('RI')),
                'pmi': _clean_int_str(cell.get('PMI')),
                'cqi': _clean_int_str(cell.get('CQI')),
                'down_mcs': _clean_int_str(cell.get('downMCS')),
                'up_mcs': _clean_int_str(cell.get('upMCS')),
                'num_rbs': _clean_int_str(cell.get('numRbs')),
                'downlink_mod': _clean_str(cell.get('downlinkModType')),
                'uplink_mod': _clean_str(cell.get('uplinkModType')),
                'signal_strength_pct': _scale_mul(cell.get('signalStrength'), 25),
                'tac': _clean_int_str(cell.get('TAC')),
                'cid': cid,
            })
        return parsed

    def get_signal(self):
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            link_list = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_LINK_CFG', LTE_STACK)
            intf_list = self._read_optional_full(router, act_cls.GET, 'DEV2_XTP_LTE_INTF_CFG', LTE_STACK)
            net_list = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_NET_STATUS', LTE_STACK)
            prof_list = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_PROF_STAT', LTE_STACK)
            raw_cells = self._read_optional_full(router, act_cls.GL, 'DEV2_LTE_SERVING_CELL_INFO', LIST_STACK)

            link = link_list[0] if link_list else {}
            intf = intf_list[0] if intf_list else {}
            net = net_list[0] if net_list else {}
            prof = prof_list[0] if prof_list else {}

            if not self._first_dump_logged:
                self._first_dump_logged = True
                for tag, lst in (
                    ('DEV2_LTE_LINK_CFG', link_list),
                    ('DEV2_XTP_LTE_INTF_CFG', intf_list),
                    ('DEV2_LTE_NET_STATUS', net_list),
                    ('DEV2_LTE_SERVING_CELL_INFO', raw_cells),
                ):
                    if lst:
                        self._log(f'[NX600 Diag] {tag} ({len(lst)}): {project_safe_diag(lst[0])}')

            cells = self._parse_serving_cells(raw_cells)

            active_4g_bands = []
            active_5g_bands = []
            primary_b_num = ''
            cell_id = '--'
            lte_pci = '--'
            lte_earfcn = '--'
            nr_pci = '--'
            nr_arfcn = '--'
            rsrp_4g = rsrq_4g = sinr_4g = '--'
            rsrp_5g = rsrq_5g = sinr_5g = '--'

            for c in cells:
                if c['is_5g']:
                    if c['band_label'] and c['band_label'] not in active_5g_bands:
                        active_5g_bands.append(c['band_label'])
                    if c['rsrp'] and rsrp_5g == '--':
                        rsrp_5g = c['rsrp']
                    if c['rsrq'] and rsrq_5g == '--':
                        rsrq_5g = c['rsrq']
                    if c['sinr'] and sinr_5g == '--':
                        sinr_5g = c['sinr']
                    if c['pci'] and nr_pci == '--':
                        nr_pci = c['pci']
                    if c['arfcn'] and nr_arfcn == '--':
                        nr_arfcn = c['arfcn']
                    if c['cid'] and cell_id == '--':
                        cell_id = c['cid']
                else:
                    if c['band_label'] and c['band_label'] not in active_4g_bands:
                        active_4g_bands.append(c['band_label'])
                        if not primary_b_num and c['band'] != '':
                            primary_b_num = str(c['band'])
                    if c['rsrp'] and rsrp_4g == '--':
                        rsrp_4g = c['rsrp']
                    if c['rsrq'] and rsrq_4g == '--':
                        rsrq_4g = c['rsrq']
                    if c['sinr'] and sinr_4g == '--':
                        sinr_4g = c['sinr']
                    if c['pci'] and lte_pci == '--':
                        lte_pci = c['pci']
                    if c['arfcn'] and lte_earfcn == '--':
                        lte_earfcn = c['arfcn']
                    if c['cid'] and cell_id == '--':
                        cell_id = c['cid']

            # DEV2_LTE_NET_STATUS fallback for 4G LTE only (never synthesize 5G NR from LTE)
            if rsrp_4g == '--':
                rsrp_4g = _format_dbm(net.get('rfInfoRsrp')) or '--'
            if rsrq_4g == '--':
                rsrq_4g = _format_db(net.get('rfInfoRsrq')) or '--'
            if sinr_4g == '--':
                sinr_4g = _format_scaled_sinr(net.get('rfInfoSnr')) or '--'

            nt_val = link.get('networkType')
            try:
                nt_int = int(str(nt_val).strip()) if nt_val not in (None, '') else None
            except ValueError:
                nt_int = None
            mode_str = NETWORK_TYPE_MAP.get(nt_int, '5G/4G')

            sim_code = str(link.get('simStatus', '')).strip()
            sim_status = NX600_SIM_STATUS_MAP.get(sim_code, '')

            band_parts = active_4g_bands + active_5g_bands
            band_str = ' + '.join(band_parts) if band_parts else 'Auto'

            lte_pcells = [c for c in cells if c['nt'] in (3, 7) and c['cell_connection_status'] == '1']
            lte_scells = [c for c in cells if c['nt'] in (3, 7) and c['cell_connection_status'] == '2']
            nr_pcells = [c for c in cells if c['nt'] == 8 and c['cell_connection_status'] == '1']
            nr_scells = [c for c in cells if c['nt'] == 8 and c['cell_connection_status'] == '2']
            lte_pcell = lte_pcells[0] if lte_pcells else None
            nr_pcell = nr_pcells[0] if nr_pcells else None
            # NX600 status.htm /* NSA_ENDC */: simultaneous LTE primary (3/7) + NR primary (8)
            is_endc = bool(lte_pcell and nr_pcell)
            total_statistics = _clean_int_str(intf.get('totalStatistics'))

            return {
                'band': band_str,
                'primary_b': primary_b_num,
                'mode': mode_str,
                'cell_id': cell_id,
                'pci': lte_pci,
                'earfcn': lte_earfcn,
                'lte_pci': lte_pci,
                'lte_earfcn': lte_earfcn,
                'nr_pci': nr_pci,
                'nr_arfcn': nr_arfcn,
                'locked_hex': self.locked_summary,
                'rsrp_4g': rsrp_4g,
                'rsrq_4g': rsrq_4g,
                'sinr_4g': sinr_4g,
                'rsrp_5g': rsrp_5g,
                'rsrq_5g': rsrq_5g,
                'sinr_5g': sinr_5g,
                'sim_status_code': sim_code,
                'sim_status': sim_status,
                'connect_status': str(link.get('connectStatus', '')).strip(),
                'rx_speed': _clean_int_str(intf.get('curRxSpeed')),
                'tx_speed': _clean_int_str(intf.get('curTxSpeed')),
                'total_statistics': total_statistics,
                'isp_name': str(prof.get('ispName', '')).strip(),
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
                'cells': cells,
            }

        return self._with_session(_op)

    def get_connected_cells(self):
        """Return all active serving cells (primary '1' and CA SCells '2') from DEV2_LTE_SERVING_CELL_INFO."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            raw_cells = self._read_optional_full(router, act_cls.GL, 'DEV2_LTE_SERVING_CELL_INFO', LIST_STACK)
            out = []
            for c in self._parse_serving_cells(raw_cells):
                if c['cell_connection_status'] in ('1', '2'):
                    out.append({
                        'nt': c['nt'],
                        'cell_connection_status': c['cell_connection_status'],
                        'band': c['band'],
                        'rsrp': c['rsrp'],
                        'rsrq': c['rsrq'],
                        'sinr': c['sinr'],
                        'pci': c['pci'],
                        'arfcn': c['arfcn'],
                    })
            return out

        return self._with_session(_op)

    def get_band_search_info(self):
        """Full-object reads of DEV2_LTE_BAND_SEARCH and DEV2_LTE_WAN_CFG at LTE_STACK."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            all_4g, all_5g = [], []
            current_isp_4g, current_isp_5g = [], []
            sel_4g, sel_5g = [], []
            selected_mode = ''
            network_mode = ''
            network_mode_options = []

            try:
                _, bs_items = self._exec_act(router, act_cls.GET, 'DEV2_LTE_BAND_SEARCH', LTE_STACK, [],
                                             require_data=True)
                obj = bs_items[0]
                selected_mode = str(obj.get('selectedMode', '')).strip()
                # bandList entries: "band,operator,PLMN,currentIspFlag"
                for item in str(obj.get('bandList', '')).split(';'):
                    fields = [f.strip() for f in item.split(',')]
                    if not fields or not fields[0]:
                        continue
                    band_tok = fields[0].upper()
                    is_current_isp = len(fields) >= 4 and fields[-1] == '1'
                    if band_tok.startswith('B'):
                        bn = band_tok[1:]
                        if bn and bn not in all_4g:
                            all_4g.append(bn)
                        if bn and is_current_isp and bn not in current_isp_4g:
                            current_isp_4g.append(bn)
                    elif band_tok.startswith('N'):
                        bn = band_tok[1:]
                        if bn and bn not in all_5g:
                            all_5g.append(bn)
                        if bn and is_current_isp and bn not in current_isp_5g:
                            current_isp_5g.append(bn)

                for part in str(obj.get('selectedBand', '')).split(';'):
                    p = part.strip().upper()
                    if p.startswith('B') and p[1:] not in sel_4g:
                        sel_4g.append(p[1:])
                    elif p.startswith('N') and p[1:] not in sel_5g:
                        sel_5g.append(p[1:])
            except (TPLinkAuthError, TPLinkSessionExpiredError):
                raise
            except Exception as e:
                self._log(tr('Could not read the available bands: {error}', error=e))

            try:
                _, wan_items = self._exec_act(router, act_cls.GET, 'DEV2_LTE_WAN_CFG', LTE_STACK, [],
                                              require_data=True)
                wan = wan_items[0]
                network_mode = str(wan.get('networkPreferredModeSelected', '')).strip()
                opt_raw = str(wan.get('networkPreferredModeOptionList', '')).strip()
                if opt_raw:
                    network_mode_options = [m.strip() for m in opt_raw.split(',') if m.strip()]
            except (TPLinkAuthError, TPLinkSessionExpiredError):
                raise
            except Exception as e:
                self._log(f'[TP-Link] DEV2_LTE_WAN_CFG read error: {e}')

            return {
                'avail_4g': current_isp_4g or all_4g,
                'avail_5g': current_isp_5g or all_5g,
                'current_isp_4g': current_isp_4g,
                'current_isp_5g': current_isp_5g,
                'all_4g': all_4g,
                'all_5g': all_5g,
                'sel_4g': sel_4g,
                'sel_5g': sel_5g,
                'selected_mode': selected_mode,
                'network_mode': network_mode,
                'network_mode_options': network_mode_options,
            }

        return self._with_session(_op)

    def scan_native_bands(self, target='4g', poll_interval=2.0, initial_delay=0.5,
                          max_attempts=90, on_progress=None, request_timeout=28.0):
        """User-initiated native router band scan on DEV2_LTE_BAND_SEARCH (action=3/4).

        Must only be invoked on explicit user action (never during passive polling).
        """
        target_key = str(target).strip().lower()
        if target_key not in BAND_SEARCH_ACTIONS:
            raise ValueError(f'Unsupported native band scan target: {target!r} (expected "4g" or "5g")')
        action_code = BAND_SEARCH_ACTIONS[target_key]
        attempts_limit = max(1, int(max_attempts))

        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            orig_timeout = getattr(router, 'timeout', None)
            req_obj = getattr(router, 'req', None)
            orig_req_timeout = getattr(req_obj, 'timeout', None) if req_obj is not None else None
            scan_timeout = max(float(request_timeout), float(orig_timeout or 12))
            if hasattr(router, 'timeout'):
                router.timeout = scan_timeout
            if req_obj is not None and hasattr(req_obj, 'timeout'):
                req_obj.timeout = scan_timeout

            try:
                try:
                    self._exec_act(
                        router, act_cls.SET, 'DEV2_LTE_BAND_SEARCH', LTE_STACK,
                        format_ex_attrs({'action': action_code}),
                        require_data=False,
                    )
                except Exception as exc:
                    if not _is_read_timeout(exc):
                        raise
                    self._log(f'[TP-Link] Native {target_key.upper()} scan start timed out; continuing to poll...')

                if initial_delay > 0:
                    time.sleep(initial_delay)

                last_status = 'IDLE'
                for attempt in range(1, attempts_limit + 1):
                    try:
                        _, items = self._exec_act(
                            router, act_cls.GET, 'DEV2_LTE_BAND_SEARCH', LTE_STACK, [],
                            require_data=True,
                        )
                    except Exception as exc:
                        if _is_read_timeout(exc):
                            last_status = 'TIMEOUT_RETRY'
                            if on_progress:
                                try:
                                    on_progress(attempt, attempts_limit, last_status)
                                except Exception:
                                    pass
                            if attempt >= attempts_limit:
                                raise TPLinkActError(
                                    f'Native band scan timed out after {attempts_limit} attempts (last status={last_status})',
                                    code='SCAN_TIMEOUT', oid='DEV2_LTE_BAND_SEARCH',
                                ) from exc
                            if poll_interval > 0:
                                time.sleep(poll_interval)
                            continue
                        raise

                    obj = items[0]
                    status_code = str(obj.get('status', '0')).strip()
                    status_name = BAND_SEARCH_STATUS.get(status_code, status_code)
                    last_status = status_name

                    if on_progress:
                        try:
                            on_progress(attempt, attempts_limit, status_name)
                        except Exception:
                            pass

                    if status_code == '2':  # SUCC
                        raw_list = str(obj.get('bandList', ''))
                        entries = parse_band_list(raw_list)
                        return {
                            'target': target_key,
                            'status': 'SUCC',
                            'bands': entries,
                            'current_isp_bands': [e for e in entries if e['current_isp']],
                            'raw_band_list': raw_list,
                        }

                    if status_code == '3':  # FAIL
                        fail_code = str(obj.get('failCode', '0')).strip()
                        reason = BAND_SEARCH_FAIL_CODES.get(fail_code, f'Unknown error ({fail_code})')
                        raise TPLinkActError(
                            f'Native band scan failed (failCode={fail_code}: {reason})',
                            code=fail_code, oid='DEV2_LTE_BAND_SEARCH',
                        )

                    # IDLE (0), SEARCHING (1), CANCELLING (4), or unknown: treat as nonterminal with timeout
                    if attempt >= attempts_limit:
                        raise TPLinkActError(
                            f'Native band scan timed out after {attempts_limit} attempts (last status={last_status})',
                            code='SCAN_TIMEOUT', oid='DEV2_LTE_BAND_SEARCH',
                        )
                    if poll_interval > 0:
                        time.sleep(poll_interval)

                raise TPLinkActError(
                    f'Native band scan timed out after {attempts_limit} attempts (last status={last_status})',
                    code='SCAN_TIMEOUT', oid='DEV2_LTE_BAND_SEARCH',
                )
            finally:
                if orig_timeout is not None and hasattr(router, 'timeout'):
                    router.timeout = orig_timeout
                if req_obj is not None and orig_req_timeout is not None and hasattr(req_obj, 'timeout'):
                    req_obj.timeout = orig_req_timeout

        return self._with_session(_op)

    def apply_band(self, lte_hex, mode='00', nr_bands_list=None):
        """Lock bands and network mode on NX600 via DEV2_LTE_WAN_CFG + DEV2_LTE_BAND_SEARCH."""
        net_mode = _resolve_network_mode(mode)
        bands_4g = hex_to_band_numbers(lte_hex)
        bands_5g = [int(x) for x in (nr_bands_list or [])]
        is_auto = str(lte_hex).upper() == 'AUTO' and not bands_5g

        # Mode-specific selection rules from NX600 advanceLte.htm
        if net_mode == '4G Only':
            if not is_auto and not bands_4g:
                raise ValueError('4G Only manual mode requires at least one 4G LTE band.')
            parts = [f'B{b}' for b in bands_4g]
        elif net_mode == '4G Preferred':
            parts = [f'B{b}' for b in bands_4g]
        elif net_mode == '5G Only':
            parts = [f'N{n}' for n in bands_5g]
        elif net_mode == '3G Only':
            parts = []
        else:
            # 5G/4G or 5G Preferred: warn when NR-only removes all 4G LTE anchors (NSA risk)
            if not is_auto and bands_5g and not bands_4g:
                self._log(tr('Warning: locking 5G bands without a 4G anchor in {mode} mode may break 5G NSA service.',
                             mode=net_mode))
            parts = [f'B{b}' for b in bands_4g] + [f'N{n}' for n in bands_5g]

        selected_band = ';'.join(parts)

        def _op(router):
            act_cls = self._get_real_act_item_cls(router)

            self._exec_act(
                router, act_cls.SET, 'DEV2_LTE_WAN_CFG', LTE_STACK,
                format_ex_attrs({'networkPreferredModeSelected': net_mode}),
                require_data=False,
            )

            # 3G Only does not write DEV2_LTE_BAND_SEARCH per NX600 UI save handler
            if net_mode != '3G Only':
                if is_auto or not selected_band:
                    bs_attrs = format_ex_attrs({'selectedMode': '1'})
                    expected_mode = '1'
                else:
                    bs_attrs = format_ex_attrs({'selectedMode': '2', 'selectedBand': selected_band})
                    expected_mode = '2'
                try:
                    self._exec_act(router, act_cls.SET, 'DEV2_LTE_BAND_SEARCH', LTE_STACK, bs_attrs,
                                   require_data=False)
                except Exception as e:
                    self._log(tr('Band lock through DEV2_LTE_BAND_SEARCH failed: {error}', error=e))
                    raise

                # Follow-up readback verification
                _, bs_check = self._exec_act(router, act_cls.GET, 'DEV2_LTE_BAND_SEARCH', LTE_STACK, [],
                                             require_data=True)
                actual_mode = str(bs_check[0].get('selectedMode', '')).strip()
                actual_band = str(bs_check[0].get('selectedBand', '')).strip().upper()
                if actual_mode != expected_mode:
                    raise TPLinkActError(
                        f'DEV2_LTE_BAND_SEARCH readback mismatch: selectedMode={actual_mode!r}, expected {expected_mode!r}',
                        code='READBACK_MISMATCH', oid='DEV2_LTE_BAND_SEARCH',
                    )
                if expected_mode == '2' and actual_band != selected_band.upper():
                    raise TPLinkActError(
                        f'DEV2_LTE_BAND_SEARCH readback mismatch: selectedBand={actual_band!r}, expected {selected_band!r}',
                        code='READBACK_MISMATCH', oid='DEV2_LTE_BAND_SEARCH',
                    )

            _, wan_check = self._exec_act(router, act_cls.GET, 'DEV2_LTE_WAN_CFG', LTE_STACK, [],
                                          require_data=True)
            actual_net_mode = str(wan_check[0].get('networkPreferredModeSelected', '')).strip()
            if actual_net_mode and actual_net_mode != net_mode:
                raise TPLinkActError(
                    f'DEV2_LTE_WAN_CFG readback mismatch: networkPreferredModeSelected={actual_net_mode!r}, expected {net_mode!r}',
                    code='READBACK_MISMATCH', oid='DEV2_LTE_WAN_CFG',
                )

            if is_auto or not selected_band:
                self.locked_summary = 'Auto All Bands'
            else:
                self.locked_summary = ' + '.join(parts)
            self._log(tr('Band lock applied, mode: {mode} | bands: [{bands}]',
                         mode=net_mode, bands=selected_band or tr('auto')))
            return True

        return self._with_session(_op)

    def get_antenna_mode(self):
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            rows = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_WAN_CFG', LTE_STACK)
            return {'0': 'internal', '1': 'external'}.get(str(rows[0].get('antennaType', '')).strip()) if rows else None

        return self._with_session(_op)

    def set_antenna_mode(self, mode):
        """Set Internal ('0') or External ('1') antenna on NX600 via DEV2_LTE_WAN_CFG."""
        raw = str(mode).strip().lower()
        mapping = {'0': '0', 'internal': '0', '1': '1', 'external': '1'}
        if raw not in mapping:
            raise ValueError(tr('TP-Link NX600 only supports Internal or External antenna modes (Auto/MIX is not supported).'))
        target = mapping[raw]

        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            self._exec_act(
                router, act_cls.SET, 'DEV2_LTE_WAN_CFG', LTE_STACK,
                format_ex_attrs({'antennaType': target, 'profileAction': '0'}),
                require_data=False,
            )
            _, wan_check = self._exec_act(router, act_cls.GET, 'DEV2_LTE_WAN_CFG', LTE_STACK, [],
                                          require_data=True)
            actual = str(wan_check[0].get('antennaType', '')).strip()
            if actual != target:
                raise TPLinkActError(
                    f'DEV2_LTE_WAN_CFG readback mismatch: antennaType={actual!r}, expected {target!r}',
                    code='READBACK_MISMATCH', oid='DEV2_LTE_WAN_CFG',
                )
            label = 'External' if target == '1' else 'Internal'
            self._log(tr('Antenna mode applied ({mode}).', mode=label))
            return True

        return self._with_session(_op)

    def reattach_wan(self, *, drop_timeout=10.0, reconnect_timeout=30.0, poll_interval=1.0):
        """Toggle mobile data via DEV2_LTE_WAN_CFG.dataSwitchStatusBackup and poll DEV2_LTE_LINK_CFG."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            initial_links = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_LINK_CFG', LTE_STACK)
            initial_status = str(initial_links[0].get('connectStatus', '')).strip() if initial_links else ''
            # NX200 FW 1.3.0 reports connectStatus='4' for connected data and '1' for disconnected; '2' on older builds.
            connected_states = (initial_status,) if initial_status in CONNECTED_LINK_STATES else CONNECTED_LINK_STATES

            def switch(value):
                self._exec_act(
                    router, act_cls.SET, 'DEV2_LTE_WAN_CFG', LTE_STACK,
                    format_ex_attrs({'dataSwitchStatusBackup': value, 'profileAction': '0'}),
                    require_data=False,
                )

            def wait_for_drop():
                drop_deadline = time.monotonic() + max(0.0, float(drop_timeout))
                while time.monotonic() < drop_deadline:
                    links = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_LINK_CFG', LTE_STACK)
                    st = str(links[0].get('connectStatus', '')).strip() if links else ''
                    if st in DISCONNECTED_LINK_STATES:
                        break
                    if poll_interval > 0:
                        time.sleep(poll_interval)

            toggle_mobile_data(switch, wait_for_drop, (TPLinkAuthError, TPLinkSessionExpiredError))

            reconn_deadline = time.monotonic() + max(0.0, float(reconnect_timeout))
            while True:
                links = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_LINK_CFG', LTE_STACK)
                st = str(links[0].get('connectStatus', '')).strip() if links else ''
                if st in connected_states:
                    return True
                if time.monotonic() >= reconn_deadline:
                    self._log(tr('WAN reattach did not report a connected state before timeout.'))
                    return False
                if poll_interval > 0:
                    time.sleep(poll_interval)

        return self._with_session(_op)

    def wait_for_attach(self, *, require_nr=False, timeout=15.0, poll_interval=1.0):
        """Poll DEV2_LTE_LINK_CFG (connectStatus in 2/4) and optionally NR attachment."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            start = time.monotonic()
            deadline = start + max(0.0, float(timeout))
            last_status = ''
            nr_attached = False
            while True:
                links = self._read_optional_full(router, act_cls.GET, 'DEV2_LTE_LINK_CFG', LTE_STACK)
                last_status = str(links[0].get('connectStatus', '')).strip() if links else ''
                is_conn = last_status in CONNECTED_LINK_STATES
                nr_attached = False
                if is_conn and require_nr:
                    raw_cells = self._read_optional_full(router, act_cls.GL, 'DEV2_LTE_SERVING_CELL_INFO', LIST_STACK)
                    cells = self._parse_serving_cells(raw_cells)
                    nr_attached = any(c.get('nt') == 8 and (c.get('pci') or c.get('rsrp')) for c in cells)
                if is_conn and (not require_nr or nr_attached):
                    return {
                        'connected': True,
                        'connect_status': last_status,
                        'nr_attached': nr_attached,
                        'elapsed': round(time.monotonic() - start, 2),
                    }
                if time.monotonic() >= deadline:
                    return {
                        'connected': is_conn,
                        'connect_status': last_status,
                        'nr_attached': nr_attached,
                        'elapsed': round(time.monotonic() - start, 2),
                    }
                if poll_interval > 0:
                    time.sleep(poll_interval)

        return self._with_session(_op)

    def get_device_info(self):
        """Read hardware/firmware identity from DEV2_DEV_INFO (PSTACK 0,0,0,0,0,0)."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            items = self._read_optional_full(router, act_cls.GET, 'DEV2_DEV_INFO', PSTACK)
            raw = items[0] if items and isinstance(items[0], dict) else {}
            info = {
                'model_name': str(raw.get('modelName', '') or '').strip(),
                'hardware_version': str(raw.get('hardwareVersion', '') or '').strip(),
                'software_version': str(raw.get('softwareVersion', '') or '').strip(),
                'lte_software_version': str(raw.get('LTE_SoftwareVersion', '') or '').strip(),
                'product_id': str(raw.get('X_TP_ProductID', '') or '').strip(),
            }
            self.device_info = info
            if info.get('model_name') or info.get('software_version'):
                self._log(f'[NX600 Diag] DEV2_DEV_INFO: {project_safe_diag(raw)}')
            return info

        return self._with_session(_op)

    def get_fullcone_nat(self):
        """Read Full-Cone NAT status from DEV2_NAT_INTFSET and DEV2_ADT_WAN."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            nat_items = self._read_optional_full(router, act_cls.GL, 'DEV2_NAT_INTFSET', LIST_STACK)
            wan_items = self._read_optional_full(router, act_cls.GL, 'DEV2_ADT_WAN', LIST_STACK)

            nat_entry = None
            for row in nat_items:
                if isinstance(row, dict) and 'X_TP_FullconeNATEnabled' in row:
                    nat_entry = row
                    if 'wan' in str(row.get('interface', '')).lower() or 'lte' in str(row.get('name', '')).lower():
                        break

            wan_entry = None
            for row in wan_items:
                if isinstance(row, dict) and 'fullconeNATEnabled' in row:
                    wan_entry = row
                    if str(row.get('connStatusV4', '')).lower() == 'connected' or 'lte' in str(row.get('accessMode', '')).lower():
                        break

            nat_val = str((nat_entry or {}).get('X_TP_FullconeNATEnabled', '')).strip()
            wan_val = str((wan_entry or {}).get('fullconeNATEnabled', '')).strip()
            enabled = (nat_val == '1') or (wan_val == '1')
            supported = (nat_entry is not None) or (wan_entry is not None)
            return {
                'supported': supported,
                'enabled': enabled,
                'nat_intf_enabled': nat_val == '1' if nat_entry is not None else None,
                'wan_enabled': wan_val == '1' if wan_entry is not None else None,
                'nat_stack': str((nat_entry or {}).get('__stack', '') or LIST_STACK),
                'wan_stack': str((wan_entry or {}).get('__stack', '') or LIST_STACK),
            }

        return self._with_session(_op)

    def set_fullcone_nat(self, enable=True):
        """Toggle Full-Cone NAT on DEV2_NAT_INTFSET / DEV2_ADT_WAN with readback."""
        target = '1' if enable else '0'

        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            nat_items = self._read_optional_full(router, act_cls.GL, 'DEV2_NAT_INTFSET', LIST_STACK)
            wan_items = self._read_optional_full(router, act_cls.GL, 'DEV2_ADT_WAN', LIST_STACK)

            nat_entry = next((r for r in nat_items if isinstance(r, dict) and 'X_TP_FullconeNATEnabled' in r), None)
            wan_entry = next((r for r in wan_items if isinstance(r, dict) and 'fullconeNATEnabled' in r), None)
            if nat_entry is None and wan_entry is None:
                raise TPLinkActError(
                    'Full-Cone NAT attributes are absent on this TP-Link firmware.',
                    code='9804', oid='DEV2_NAT_INTFSET',
                )

            if nat_entry is not None:
                nat_stack = str(nat_entry.get('__stack') or LIST_STACK)
                self._exec_act(
                    router, act_cls.SET, 'DEV2_NAT_INTFSET', nat_stack,
                    format_ex_attrs({'X_TP_FullconeNATEnabled': target}),
                    require_data=False,
                )
            if wan_entry is not None:
                wan_stack = str(wan_entry.get('__stack') or LIST_STACK)
                self._exec_act(
                    router, act_cls.SET, 'DEV2_ADT_WAN', wan_stack,
                    format_ex_attrs({'fullconeNATEnabled': target}),
                    require_data=False,
                )

            # Follow-up readback verification
            if nat_entry is not None:
                check_nat = self._read_optional_full(router, act_cls.GL, 'DEV2_NAT_INTFSET', LIST_STACK)
                matched = next((r for r in check_nat if isinstance(r, dict) and 'X_TP_FullconeNATEnabled' in r), {})
                if str(matched.get('X_TP_FullconeNATEnabled', '')).strip() != target:
                    raise TPLinkActError('DEV2_NAT_INTFSET Full-Cone NAT readback mismatch',
                                         code='READBACK_MISMATCH', oid='DEV2_NAT_INTFSET')
            if wan_entry is not None:
                check_wan = self._read_optional_full(router, act_cls.GL, 'DEV2_ADT_WAN', LIST_STACK)
                matched_w = next((r for r in check_wan if isinstance(r, dict) and 'fullconeNATEnabled' in r), {})
                if str(matched_w.get('fullconeNATEnabled', '')).strip() != target:
                    raise TPLinkActError('DEV2_ADT_WAN Full-Cone NAT readback mismatch',
                                         code='READBACK_MISMATCH', oid='DEV2_ADT_WAN')
            return {'enabled': bool(enable)}

        return self._with_session(_op)

    def get_iqos_status(self):
        """Read DEV2_IQOS at PSTACK (0,0,0,0,0,0)."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            items = self._read_optional_full(router, act_cls.GET, 'DEV2_IQOS', PSTACK)
            raw = items[0] if items and isinstance(items[0], dict) else {}
            if not raw:
                return {'supported': False, 'enabled': False, 'raw': {}}
            return {
                'supported': True,
                'enabled': str(raw.get('enable', '0')).strip() == '1',
                'up_total_bw': _clean_int_str(raw.get('upTotalBW')) or '',
                'raw': project_safe_diag(raw),
            }

        return self._with_session(_op)

    def disable_iqos(self):
        """Disable DEV2_IQOS (enable='0') via full-attribute SET + readback check."""
        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            _, items = self._exec_act(router, act_cls.GET, 'DEV2_IQOS', PSTACK, [], require_data=True)
            cur = dict(items[0])
            writable = {}
            for k, v in cur.items():
                if k.startswith('__') or k in ('stack', 'pstack'):
                    continue
                writable[k] = '0' if k == 'enable' else ('' if v is None else str(v))
            writable['enable'] = '0'
            self._exec_act(router, act_cls.SET, 'DEV2_IQOS', PSTACK, format_ex_attrs(writable), require_data=False)

            _, check = self._exec_act(router, act_cls.GET, 'DEV2_IQOS', PSTACK, [], require_data=True)
            if str(check[0].get('enable', '')).strip() != '0':
                raise TPLinkActError('DEV2_IQOS disable readback mismatch',
                                     code='READBACK_MISMATCH', oid='DEV2_IQOS')
            self._log('[TP-Link] DEV2_IQOS disabled (enable=0) for full upload & HWNAT throughput.')
            return {'enabled': False}

        return self._with_session(_op)

    @staticmethod
    def _mask_mac(mac):
        s = str(mac or '').strip().upper()
        parts = s.split(':') if ':' in s else (s.split('-') if '-' in s else [])
        if len(parts) == 6:
            return f'{parts[0]}:{parts[1]}:**:**:{parts[4]}:{parts[5]}'
        return '**' if s else ''

    def _read_wifi_5ghz_health(self, router):
        """Internal helper reading 5 GHz radio, AP flags, and clients on an already-locked session."""
        act_cls = self._get_real_act_item_cls(router)
        radios = self._read_optional_full(router, act_cls.GL, 'DEV2_WIFI_RADIO', LIST_STACK)
        aps = self._read_optional_full(router, act_cls.GL, 'DEV2_WIFI_AP', LIST_STACK)
        assocs = self._read_optional_full(router, act_cls.GL, 'DEV2_WIFI_ASSOC_DEV', LIST_STACK)

        radio_5g = None
        for r in radios:
            if not isinstance(r, dict):
                continue
            band_f = str(r.get('operatingFrequencyBand', '')).lower()
            ch = _clean_numeric(r.get('channel'))
            if '5g' in band_f or (ch is not None and ch >= 36):
                radio_5g = r
                break
        if radio_5g is None and radios:
            radio_5g = radios[-1] if isinstance(radios[-1], dict) else {}
        if radio_5g is None:
            return {'supported': False, 'clients': [], 'weak_count': 0}

        radio_stack = str(radio_5g.get('__stack') or LIST_STACK)
        radio_prefix = ','.join(radio_stack.split(',')[:2])
        ap_5g = None
        for a in aps:
            if not isinstance(a, dict):
                continue
            st = str(a.get('__stack') or '')
            if radio_prefix and st.startswith(radio_prefix):
                ap_5g = a
                break
        if ap_5g is None:
            ap_5g = next((a for a in aps if isinstance(a, dict) and 'OFDMAEnable' in a), aps[0] if aps else {})

        clients = []
        for dev in assocs:
            if not isinstance(dev, dict):
                continue
            rssi_num = _clean_numeric(dev.get('signalStrength') if dev.get('signalStrength') is not None else dev.get('RSSI'))
            rssi_dbm = int(round(rssi_num)) if rssi_num is not None else None
            dl_phy = _clean_numeric(dev.get('lastDataDownlinkRate') or dev.get('X_TP_DownlinkRate'))
            ul_phy = _clean_numeric(dev.get('lastDataUplinkRate') or dev.get('X_TP_UplinkRate'))
            # Firmware often reports Kbps (e.g. 1201000) or Mbps (e.g. 866)
            dl_mbps = round(dl_phy / 1000.0, 1) if (dl_phy is not None and dl_phy > 10000) else (round(dl_phy, 1) if dl_phy is not None else None)
            ul_mbps = round(ul_phy / 1000.0, 1) if (ul_phy is not None and ul_phy > 10000) else (round(ul_phy, 1) if ul_phy is not None else None)
            clients.append({
                'hostname': str(dev.get('X_TP_HostName') or dev.get('hostName') or dev.get('deviceName') or 'Wi-Fi Client').strip(),
                'mac_masked': self._mask_mac(dev.get('MACAddress')),
                'rssi_dbm': rssi_dbm,
                'dl_phy_mbps': dl_mbps,
                'ul_phy_mbps': ul_mbps,
                'weak_signal': rssi_dbm is not None and rssi_dbm < -70,
            })

        weak_count = sum(1 for c in clients if c['weak_signal'])
        return {
            'supported': True,
            'radio_stack': radio_stack,
            'ap_stack': str((ap_5g or {}).get('__stack') or LIST_STACK),
            'channel': _clean_int_str(radio_5g.get('channel')) or 'Auto',
            'auto_channel': str(radio_5g.get('autoChannelEnable', '1')).strip() == '1',
            'bandwidth': str(radio_5g.get('operatingChannelBandwidth', 'Auto') or 'Auto').strip(),
            'tx_power': str(radio_5g.get('transmitPower', '') or '').strip(),
            'mu_mimo': str((ap_5g or {}).get('MUMIMOEnable', '0')).strip() == '1',
            'ofdma': str((ap_5g or {}).get('OFDMAEnable', '0')).strip() == '1',
            'twt': str((ap_5g or {}).get('TWTEnable', '0')).strip() == '1',
            'bss_color': str((ap_5g or {}).get('BSSColorEnable', '0')).strip() == '1',
            'txbf': str((ap_5g or {}).get('X_TP_TxBFEnable', '0')).strip() == '1',
            'clients': clients,
            'weak_count': weak_count,
        }

    def get_wifi_5ghz_health(self):
        """Read 5 GHz Wi-Fi radio, AP flags (OFDMA/MU-MIMO/TWT), and associated client RSSI/PHY."""
        return self._with_session(self._read_wifi_5ghz_health)

    def set_wifi_5ghz_settings(self, *, ofdma=None, bandwidth=None, channel=None):
        """Safely update 5 GHz OFDMA, channel width (80/160/Auto), or channel with readback."""
        valid_bw = ('Auto', '20MHz', '40MHz', '80MHz', '160MHz')
        if bandwidth is not None and bandwidth not in valid_bw:
            raise ValueError(f'Invalid 5 GHz bandwidth: {bandwidth!r}')

        def _op(router):
            act_cls = self._get_real_act_item_cls(router)
            radios = self._read_optional_full(router, act_cls.GL, 'DEV2_WIFI_RADIO', LIST_STACK)
            aps = self._read_optional_full(router, act_cls.GL, 'DEV2_WIFI_AP', LIST_STACK)
            radio_5g = next(
                (r for r in radios if isinstance(r, dict) and ('5g' in str(r.get('operatingFrequencyBand', '')).lower()
                 or (_clean_numeric(r.get('channel')) or 0) >= 36)),
                radios[-1] if radios else None,
            )
            if not radio_5g:
                raise TPLinkActError('5 GHz radio object not found', code='9805', oid='DEV2_WIFI_RADIO')
            radio_stack = str(radio_5g.get('__stack') or LIST_STACK)
            radio_prefix = ','.join(radio_stack.split(',')[:2])
            ap_5g = next(
                (a for a in aps if isinstance(a, dict) and str(a.get('__stack') or '').startswith(radio_prefix)),
                next((a for a in aps if isinstance(a, dict) and 'OFDMAEnable' in a), None),
            )

            radio_updates = {}
            if bandwidth is not None:
                radio_updates['operatingChannelBandwidth'] = str(bandwidth)
            if channel is not None:
                ch_str = str(channel).strip()
                if ch_str.lower() == 'auto':
                    radio_updates['autoChannelEnable'] = '1'
                elif ch_str.isdigit() and 36 <= int(ch_str) <= 177:
                    radio_updates['autoChannelEnable'] = '0'
                    radio_updates['channel'] = ch_str
                else:
                    raise ValueError(f'Invalid 5 GHz channel: {channel!r}')

            if radio_updates:
                self._exec_act(
                    router, act_cls.SET, 'DEV2_WIFI_RADIO', radio_stack,
                    format_ex_attrs(radio_updates), require_data=False,
                )

            if ofdma is not None and ap_5g is not None:
                ap_stack = str(ap_5g.get('__stack') or LIST_STACK)
                self._exec_act(
                    router, act_cls.SET, 'DEV2_WIFI_AP', ap_stack,
                    format_ex_attrs({'OFDMAEnable': '1' if ofdma else '0'}), require_data=False,
                )

            return self._read_wifi_5ghz_health(router)

        return self._with_session(_op)

    def get_sms_list(self):
        def _op(router):
            if not hasattr(router, 'get_sms'):
                raise TPLinkError('SMS read is not supported by this TP-Link client.')
            messages = []
            for m in router.get_sms() or []:
                messages.append({
                    'id': str(getattr(m, 'id', '')),
                    'phone': getattr(m, 'sender', 'Unknown'),
                    'date': str(getattr(m, 'received_at', '')),
                    'content': getattr(m, 'content', getattr(m, 'message', '')),
                    'unread': bool(getattr(m, 'unread', False)),
                })
            return messages

        return self._with_session(_op)

    def _sms_op(self, method, sms_id):
        def _op(router):
            if not hasattr(router, method):
                raise TPLinkError('SMS changes are not supported by this TP-Link client.')
            sms = next((m for m in router.get_sms() or [] if str(m.id) == str(sms_id)), None)
            if sms is None:
                raise TPLinkError(tr('That message is no longer on the router.'))
            getattr(router, method)(sms)
            return True

        return self._with_session(_op)

    def delete_sms(self, sms_id):
        return self._sms_op('delete_sms', sms_id)

    def mark_sms_read(self, sms_id):
        return self._sms_op('set_sms_read', sms_id)

    def get_devices(self):
        """Devices the router lists as connected right now."""
        def _op(router):
            rows = []
            for d in router.get_status().devices:
                if not d.active:
                    continue
                kind = str(getattr(d.type, 'value', d.type))
                wired = 'wired' in kind.lower()
                band = '' if wired else next((b for b in ('2', '5', '6') if f'{b}g' in kind.lower()), '')
                rows.append({'name': d.hostname or '', 'ip': d.ipaddr, 'mac': d.macaddr,
                             'link': 'lan' if wired else 'wifi',
                             'band': {'2': '2.4 GHz', '5': '5 GHz', '6': '6 GHz'}.get(band, '')})
            return rows

        return self._with_session(_op)

    def send_sms(self, phone, content):
        if '\r' in str(phone) or '\n' in str(phone):
            raise ValueError('SMS destination must not contain CR/LF characters.')

        def _op(router):
            if not hasattr(router, 'send_sms'):
                raise TPLinkError('SMS send is not supported by this TP-Link client.')
            router.send_sms(str(phone), str(content))
            return True

        return self._with_session(_op)

    def reboot(self):
        def _op(router):
            router.reboot()
            return True

        try:
            return self._with_session(_op)
        finally:
            self.close()
