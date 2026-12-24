"""Saved router profiles and app settings.

Everything lives in %APPDATA%\\Mawja (with automatic read-fallback migration from
%APPDATA%\\DS1 Router Lock so existing profiles and DPAPI credentials carry over
seamlessly). Router passwords and SIM PINs are encrypted with Windows DPAPI, so
only the same Windows user on the same PC can read them back.
"""

import base64
import ctypes
import json
import os
import shutil
import threading
from ctypes import wintypes

_APPDATA_ROOT = os.environ.get('APPDATA') or os.path.expanduser('~')
DATA_DIR = os.path.join(_APPDATA_ROOT, 'Mawja')
PROFILES_FILE = os.path.join(DATA_DIR, 'profiles.json')
SETTINGS_FILE = os.path.join(DATA_DIR, 'settings.json')

# Seamless migration from pre-6.1 "DS1 Router Lock" folder (same Windows DPAPI key)
LEGACY_DATA_DIR = os.path.join(_APPDATA_ROOT, 'DS1 Router Lock')
LEGACY_PROFILES_FILE = os.path.join(LEGACY_DATA_DIR, 'profiles.json')
LEGACY_SETTINGS_FILE = os.path.join(LEGACY_DATA_DIR, 'settings.json')

# Versions before 6.0 kept profiles here
OLD_PROFILES_FILE = os.path.join(os.path.expanduser('~'), '.router_opt_profiles_v52.json')

DEFAULT_PROFILES = {
    'TP-Link NX600': {'model': 'TP-Link Archer NX600 (5G)', 'ip': '192.168.1.1', 'password': ''},
    'Brovi 5G': {'model': 'Brovi H155-383 (5G)', 'ip': '192.168.8.1', 'password': ''},
}

_write_lock = threading.Lock()

_PREFIX = 'dpapi:'
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, encrypt):
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    crypt32 = ctypes.windll.crypt32
    func = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not func(ctypes.byref(blob_in), None, None, None, None,
                _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)):
        raise OSError('DPAPI call failed')
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def encrypt(text):
    if not text:
        return ''
    try:
        return _PREFIX + base64.b64encode(_dpapi(text.encode('utf-8'), True)).decode('ascii')
    except (OSError, AttributeError):
        return ''


def decrypt(value):
    if not value or not str(value).startswith(_PREFIX):
        return ''
    try:
        return _dpapi(base64.b64decode(value[len(_PREFIX):]), False).decode('utf-8')
    except (OSError, ValueError, AttributeError):
        return ''


def _read_json(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f, parse_constant=lambda _name: None)  # Infinity and NaN would break the window
    except (OSError, ValueError):
        return None


def _write_json(path, data):
    """Write to a side file and swap it in, so a crash or power cut never leaves half a file."""
    side = f'{path}.tmp'
    try:
        with _write_lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(side, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            if _read_json(path) is not None:
                shutil.copy2(path, f'{path}.bak')
            os.replace(side, path)
        return True
    except OSError:
        return False


def _read_with_backup(path):
    data = _read_json(path)
    return data if data is not None else _read_json(f'{path}.bak')


def _load_old_profiles():
    """Carry over model and IP from the pre-6.0 file. Its saved passwords used
    a different scheme and have to be typed in again."""
    data = _read_json(OLD_PROFILES_FILE)
    if not isinstance(data, dict):
        return None
    return {
        name: {'model': p.get('model', ''), 'ip': p.get('ip', ''), 'auto_pin': bool(p.get('auto_pin', False))}
        for name, p in data.items() if isinstance(p, dict)
    }


def load_profiles():
    data = _read_with_backup(PROFILES_FILE)
    if data is None:
        data = _read_json(LEGACY_PROFILES_FILE)
    if data is None:
        data = _load_old_profiles()

    profiles = {}
    if isinstance(data, dict):
        for name, p in data.items():
            if not isinstance(p, dict):
                continue
            profiles[name] = {
                'model': str(p.get('model') or ''),
                'ip': str(p.get('ip') or ''),
                'password': decrypt(p.get('password', '')),
                'sim_pin': decrypt(p.get('sim_pin', '')),
                'auto_pin': bool(p.get('auto_pin', False)),
            }
    return profiles or {name: dict(p) for name, p in DEFAULT_PROFILES.items()}


def save_profiles(profiles):
    data = {}
    for name, p in list(profiles.items()):
        data[name] = {
            'model': p.get('model', ''),
            'ip': p.get('ip', ''),
            'password': encrypt(p.get('password', '')),
            'sim_pin': encrypt(p.get('sim_pin', '')),
            'auto_pin': bool(p.get('auto_pin', False)),
        }
    return _write_json(PROFILES_FILE, data)


def _has(item, **types):
    return isinstance(item, dict) and all(isinstance(item.get(name), kind) for name, kind in types.items())


def _clean_settings(data):
    """Leave out entries of the wrong shape: a damaged or hand-edited file must not stop the app from starting."""
    lock = {'lte_hex': str, 'mode': str, 'nr_bands': list}
    keep = {
        'language': lambda v: v if isinstance(v, str) else None,
        'last_profile': lambda v: v if isinstance(v, str) else None,
        'last_locks': lambda v: {k: x for k, x in v.items() if _has(x, **lock)} if isinstance(v, dict) else None,
        'guards': lambda v: {k: x for k, x in v.items() if isinstance(x, (int, float, str))} if isinstance(v, dict) else None,
        'schedule': lambda v: [x for x in v if _has(x, id=str, time=str, days=list, action=str, **lock)] if isinstance(v, list) else None,
        'quota_gb': lambda v: v if isinstance(v, (int, float)) else None,
        'quota_day': lambda v: v if isinstance(v, int) else None,
    }
    cleaned = {name: keep[name](value) if name in keep else value for name, value in data.items()}
    return {name: value for name, value in cleaned.items() if value is not None}


def load_settings():
    data = _read_with_backup(SETTINGS_FILE)
    if data is None:
        data = _read_json(LEGACY_SETTINGS_FILE)
    return _clean_settings(data) if isinstance(data, dict) else {}


def save_settings(settings):
    return _write_json(SETTINGS_FILE, dict(settings))  # other threads may add a key while this writes
