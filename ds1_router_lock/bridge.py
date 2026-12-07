"""Zero-Tkinter JSON bridge exposing Mawja router backends to pywebview (WebView2)."""

import codecs
import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import requests
import speedtest

try:
    import winsound
except ImportError:
    winsound = None

from . import __version__
from .constants import (
    ANTENNA_MODES, APP_NAME, BAND_PRESETS, COLOR_DANGER, COLOR_SUCCESS, COLOR_TEXT_MUTED,
    COLOR_WARN, DNS_PRESETS, INDIVIDUAL_4G_BANDS, INDIVIDUAL_5G_BANDS, ISSUES_URL, NETWORK_MODES,
    PING_SERVERS, RADAR_SCAN_BANDS, REPO_URL, ROUTER_MODELS,
)
from .i18n import LANGUAGES, get_language, set_language, system_language, tr, tr_noop
from .locales import TRANSLATIONS
from .routers.huawei import HuaweiController, decode_lte_band_mask
from .routers.tplink import TPLinkController
from .routers.zte import ZTEController
from .signal_utils import band_mask, describe_tower, local_ip_towards, parse_db_num
from .storage import load_profiles, load_settings, save_profiles, save_settings
from .telemetry import TelemetryClient, build_telemetry_payload, format_exception_traceback

MAX_LOG_LINES = 500
PING_TIME_RE = re.compile(
    r'(?:time|tiempo|temps|zeit|tempo|tijd|czas|süre|время|الوقت)\s*[=<]\s*(\d+)',
    re.IGNORECASE,
)

# Real carrier frequency metadata (MHz + spectrum tier) for band chip grids
LTE_BAND_META = {
    28: ('700', 'low'),
    20: ('800', 'low'),
    5: ('850', 'low'),
    8: ('900', 'low'),
    3: ('1800', 'mid'),
    1: ('2100', 'mid'),
    40: ('2300', 'high'),
    41: ('2500', 'high'),
    7: ('2600', 'high'),
    38: ('2600', 'high'),
}

NR_BAND_META = {
    28: ('700', 'low'),
    3: ('1800', 'mid'),
    1: ('2100', 'mid'),
    40: ('2300', 'high'),
    41: ('2500', 'high'),
    38: ('2600', 'high'),
    77: ('3500', '5g'),
    78: ('3500', '5g'),
}

GAMING_PING_MATRIX = (
    ('Cloudflare ME (Riyadh/Doha)', '1.1.1.1', 'ME'),
    ('AWS Bahrain (me-south-1)', '15.185.32.254', 'ME'),
    ('AWS UAE (me-central-1)', '3.28.0.1', 'ME'),
    ('Google DNS (Anycast)', '8.8.8.8', 'Global'),
    ('Valve Frankfurt (EU)', '155.133.226.71', 'EU'),
    ('Cloudflare Secondary', '1.0.0.1', 'Global'),
)


def _is_windows_admin():
    """Return True when the process holds Administrator privileges on Windows."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def grade_bufferbloat(delta_ms):
    """Classify loaded ping inflation into A+ / A / B / C / D letter grades."""
    d = max(0.0, float(delta_ms))
    if d <= 5.0:
        return 'A+', 'low', tr('excellent, stays stable under load')
    if d <= 20.0:
        return 'A', 'low', tr('excellent, stays stable under load')
    if d <= 45.0:
        return 'B', 'medium', tr('average under load')
    if d <= 80.0:
        return 'C', 'medium', tr('average under load')
    return 'D', 'high', tr('poor, ping rises a lot under load')


def _console_encoding():
    """ping.exe writes in the OEM code page on Windows, not UTF-8."""
    try:
        name = f'cp{ctypes.windll.kernel32.GetOEMCP()}'
        codecs.lookup(name)
        return name
    except (AttributeError, LookupError, OSError):
        return 'utf-8'


CONSOLE_ENCODING = _console_encoding()


def format_throughput(bps):
    """Format raw bytes/sec (curRxSpeed/curTxSpeed) into human-readable units."""
    if bps is None or bps == '':
        return '0 B/s'
    try:
        val = float(str(bps).strip())
    except ValueError:
        return '0 B/s'
    if val < 0:
        val = 0.0
    if val >= 1_000_000:
        return f'{val / 1_000_000:.1f} MB/s'
    if val >= 1_000:
        return f'{val / 1_000:.1f} KB/s'
    return f'{int(round(val))} B/s'


def format_rf_detail(s):
    """Compact CA / EN-DC + RF + throughput summary (excludes inactive 0MHz SCell stubs)."""
    lte_scells = [c for c in (s.get('lte_scells') or []) if c.get('dl_bw_mhz') != 0]
    nr_scells = [c for c in (s.get('nr_scells') or []) if c.get('dl_bw_mhz') != 0]
    lte_cells = ([s['lte_pcell']] if s.get('lte_pcell') else []) + lte_scells
    nr_cells = ([s['nr_pcell']] if s.get('nr_pcell') else []) + nr_scells
    parts = []
    if s.get('is_endc'):
        parts.append('[EN-DC]')
    elif len(lte_cells) + len(nr_cells) >= 2:
        parts.append('[CA]')

    def _carrier_str(cells):
        out = []
        for c in cells:
            lbl = c.get('band_label') or ''
            bw = c.get('dl_bw_mhz')
            if lbl and bw is not None and bw != 0:
                out.append(f'{lbl}({bw}MHz)')
            elif lbl:
                out.append(lbl)
            elif bw is not None and bw != 0:
                out.append(f'{bw}MHz')
        return '+'.join(out)

    lte_desc = _carrier_str(lte_cells)
    if lte_desc:
        parts.append(f'LTE: {lte_desc}')
    nr_desc = _carrier_str(nr_cells)
    if nr_desc:
        parts.append(f'NR: {nr_desc}')

    primary = s.get('lte_pcell') or s.get('nr_pcell') or (
        lte_cells[0] if lte_cells else (nr_cells[0] if nr_cells else None)
    )
    if primary:
        rf_bits = []
        if primary.get('ri') is not None:
            rf_bits.append(f"RI:{primary['ri']}")
        if primary.get('cqi') is not None:
            rf_bits.append(f"CQI:{primary['cqi']}")
        if primary.get('downlink_mod'):
            rf_bits.append(str(primary['downlink_mod']))
        if primary.get('transmode'):
            rf_bits.append(str(primary['transmode']))
        if primary.get('down_mcs') is not None:
            rf_bits.append(f"MCS:{primary['down_mcs']}")
        if primary.get('tx_power_pucch_dbm') is not None:
            rf_bits.append(f"PUCCH:{primary['tx_power_pucch_dbm']}dBm")
        nr_primary = s.get('nr_pcell')
        if nr_primary and nr_primary is not primary:
            if nr_primary.get('ri') is not None:
                rf_bits.append(f"NR-RI:{nr_primary['ri']}")
            if nr_primary.get('cqi') is not None:
                rf_bits.append(f"NR-CQI:{nr_primary['cqi']}")
        if rf_bits:
            parts.append(' '.join(rf_bits))

    rx, tx = s.get('rx_speed'), s.get('tx_speed')
    if rx is not None or tx is not None:
        parts.append(f'Rx/Tx: {format_throughput(rx)} / {format_throughput(tx)}')

    return '  |  '.join(parts)


def _ok(data=None):
    return {'ok': True, 'data': data, 'error': None}


def _err(message):
    return {'ok': False, 'data': None, 'error': str(message)}


def _copy_to_windows_clipboard(text):
    """Best-effort clipboard write without Tkinter."""
    try:
        subprocess.run(
            ['clip'],
            input=text.encode('utf-16-le'),
            check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            timeout=3,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _interpret_sim_state(raw):
    """Turn a Huawei/NX600/ZTE SIM state code into (state, label, color)."""
    s = str(raw).strip()
    huawei = {
        '255': ('missing', tr('No SIM card'), COLOR_DANGER),
        '256': ('checking', tr('Checking...'), COLOR_WARN),
        '257': ('ready', tr('SIM ready ✓'), COLOR_SUCCESS),
        '258': ('ready', tr('PIN disabled (ready)'), COLOR_SUCCESS),
        '259': ('pin', tr('PIN required'), COLOR_WARN),
        '260': ('puk', tr('PUK required'), COLOR_DANGER),
        '261': ('pin', tr('PIN2 required'), COLOR_WARN),
        '262': ('puk', tr('PUK2 required'), COLOR_DANGER),
    }
    if s in huawei:
        return huawei[s]
    nx600 = {
        '0': ('missing', tr('No SIM card'), COLOR_DANGER),
        '1': ('missing', tr('No SIM card'), COLOR_DANGER),
        '2': ('unknown', tr('SIM card error'), COLOR_DANGER),
        '3': ('ready', tr('SIM ready ✓'), COLOR_SUCCESS),
        '4': ('pin', tr('SIM locked'), COLOR_WARN),
        '5': ('ready', tr('SIM ready ✓'), COLOR_SUCCESS),
        '6': ('pin', tr('PIN required'), COLOR_WARN),
        '7': ('puk', tr('SIM permanently locked'), COLOR_DANGER),
    }
    if s in nx600:
        return nx600[s]
    low = s.lower()
    if 'permanently' in low:
        return 'puk', tr('SIM permanently locked'), COLOR_DANGER
    if 'no sim' in low:
        return 'missing', tr('No SIM card'), COLOR_DANGER
    if 'sim card error' in low:
        return 'unknown', tr('SIM card error'), COLOR_DANGER
    if 'puk' in low:
        return 'puk', tr('PUK required'), COLOR_DANGER
    if any(k in low for k in ('ready', 'pass', 'normal', 'prepared', 'unlocked')):
        return 'ready', tr('SIM ready ✓'), COLOR_SUCCESS
    if 'disabled' in low:
        return 'ready', tr('PIN disabled (ready)'), COLOR_SUCCESS
    if 'pin' in low or 'sim locked' in low:
        return 'pin', tr('PIN required' if 'pin' in low else 'SIM locked'), COLOR_WARN
    return 'unknown', tr('SIM status: {state}', state=s), COLOR_TEXT_MUTED


def _evaluate_link_quality(rsrp_4g_str, sinr_4g_str, rsrp_5g_str='--', is_connected=False):
    r4 = parse_db_num(rsrp_4g_str)
    s4 = parse_db_num(sinr_4g_str)
    best_rsrp = max(r4, parse_db_num(rsrp_5g_str))
    if best_rsrp <= -140:
        if is_connected:
            return tr('Connected to the modem'), COLOR_SUCCESS, 'good'
        return tr('Not connected'), COLOR_TEXT_MUTED, 'idle'
    if best_rsrp >= -92 and (s4 >= 10 or s4 == -999):
        return tr('Excellent for gaming and downloads'), COLOR_SUCCESS, 'excellent'
    if best_rsrp >= -105 and (s4 >= 3 or s4 == -999):
        return tr('Good for browsing and streaming'), COLOR_WARN, 'good'
    return tr('Weak signal, high interference'), COLOR_DANGER, 'weak'


class MawjaAPI:
    """pywebview JS API surface wrapping TPLinkController, HuaweiController, and ZTEController."""

    def __init__(self, settings=None, *, start_background_loops=True, sync_tasks=False):
        self._settings = dict(settings) if isinstance(settings, dict) else load_settings()
        lang = (os.environ.get('DS1_LANG') or self._settings.get('language') or system_language()).lower()
        set_language(lang)
        self._profiles = load_profiles()

        self._window = None
        self._window_lock = threading.Lock()
        self._closed = False
        self._sync_tasks = bool(sync_tasks)

        self._api_lock = threading.Lock()
        self._task_lock = threading.Lock()
        self._is_running_task = False
        self._busy_label = ''

        self._tplink_client = None
        self._huawei_client = None
        self._zte_client = None
        self._active_engine = None  # 'tplink' | 'huawei' | 'zte' | None
        self._active_model = None
        self._active_ip = '192.168.1.1'
        self._active_profile_name = next(iter(self._profiles.keys()), 'TP-Link NX600')
        self._saved_pwd = ''
        self._saved_sim_pin = ''

        self._locked_hex_target = 'AUTO'
        self._locked_mode_target = '00'
        self._locked_nr_list = []

        # Guard / watchdog flags
        self._auto_reattach = True
        self._ca_keepalive = True
        self._band_guard = True
        self._ping_guard = False
        self._guard_5g = False
        self._auto_pin = False
        self._ping_limit_ms = 130.0
        self._ping_server_label = next(iter(PING_SERVERS.keys()))

        # Antenna alignment state
        self._alignment_active = False
        self._alignment_sound = True
        self._peak_rsrp = -140
        self._peak_sinr = -30
        self._base_rsrp = None
        self._base_sinr = None

        # User-saved custom band presets persisted in settings.json
        raw_custom = self._settings.get('custom_presets')
        self._custom_presets = [dict(p) for p in raw_custom if isinstance(p, dict) and p.get('name')] if isinstance(raw_custom, list) else []

        # Smart assistant last recommendation
        self._advisor_action = None

        # Cached signal & capped activity logs
        self._last_signal = None
        self._logs = []
        self._logs_lock = threading.Lock()
        self._log_seq = 0

        # Opt-in telemetry (strict default False)
        self._telemetry_enabled = bool(self._settings.get('telemetry_enabled', False))
        self._telemetry = TelemetryClient(enabled=self._telemetry_enabled)

        self._append_log(tr('Ready ({version}). Pick your router model, type its password and press Connect.', version=__version__))
        self._append_log(tr('Note: Mawja has only been tested on Saudi networks. Band presets and results may differ with other carriers.'))

        if start_background_loops:
            threading.Thread(target=self._ca_keepalive_worker, daemon=True).start()
            threading.Thread(target=self._watchdogs_worker, daemon=True).start()

    # ------------------------------------------------------------------ lifecycle & events

    def _attach_window(self, window):
        with self._window_lock:
            self._window = window

    def _emit(self, event_name, payload):
        """Push a JSON event to the React frontend safely; never raises if closed."""
        if self._closed:
            return
        with self._window_lock:
            win = self._window
        if win is None:
            return
        try:
            ev_js = json.dumps(str(event_name), ensure_ascii=False)
            data_js = json.dumps(payload, ensure_ascii=False, default=str)
            win.evaluate_js(f'window.__mawjaDispatch && window.__mawjaDispatch({ev_js}, {data_js})')
        except Exception:
            pass

    def _toast(self, message, level='info'):
        self._emit('toast', {'message': str(message), 'level': level, 'ts': time.strftime('%H:%M:%S')})

    def _append_log(self, text):
        entry = None
        with self._logs_lock:
            self._log_seq += 1
            entry = {'id': self._log_seq, 'ts': time.strftime('%H:%M:%S'), 'text': str(text)}
            self._logs.append(entry)
            if len(self._logs) > MAX_LOG_LINES:
                del self._logs[:len(self._logs) - MAX_LOG_LINES]
        self._emit('log', entry)

    def _set_task_busy(self, active, label='', progress=None):
        with self._task_lock:
            self._is_running_task = bool(active)
            self._busy_label = str(label) if active else ''
        self._emit('task_status', {
            'busy': bool(active),
            'label': str(label) if active else '',
            'progress': progress,
        })

    def _spawn(self, target):
        if self._sync_tasks:
            target()
            return
        threading.Thread(target=target, daemon=True).start()

    def _start_exclusive_task(self, label, fn):
        with self._task_lock:
            if self._is_running_task:
                return _err(tr('Connect to the router first and wait for any running task to finish.'))
            self._is_running_task = True
            self._busy_label = str(label)
        self._emit('task_status', {'busy': True, 'label': str(label), 'progress': None})

        def _runner():
            try:
                fn()
            except Exception as e:
                self._append_log(tr('Error: {error}', error=e))
                self._toast(str(e), level='error')
                self._report_exception(e)
            finally:
                self._set_task_busy(False, '')

        self._spawn(_runner)
        return _ok({'started': True, 'label': str(label)})

    def _install_exception_hooks(self):
        prev_sys = sys.excepthook
        prev_thread = getattr(threading, 'excepthook', None)

        def _sys_hook(exc_type, exc_value, exc_tb):
            self._auto_report_exc_info(exc_type, exc_value, exc_tb)
            if prev_sys:
                prev_sys(exc_type, exc_value, exc_tb)

        def _thread_hook(args):
            self._auto_report_exc_info(args.exc_type, args.exc_value, args.exc_traceback)
            if prev_thread:
                prev_thread(args)

        sys.excepthook = _sys_hook
        if hasattr(threading, 'excepthook'):
            threading.excepthook = _thread_hook

    def _build_telemetry_payload(self, *, exception_type, error_code='', traceback_text='', manual_report=False):
        snap = self._last_signal or {}
        lte_count = (1 if snap.get('lte_pcell') else 0) + len(snap.get('lte_scells') or [])
        nr_count = (1 if snap.get('nr_pcell') else 0) + len(snap.get('nr_scells') or [])
        caps = {
            'engine': str(self._active_engine or 'none'),
            'is_endc': bool(snap.get('is_endc', False)),
            'has_4g': lte_count > 0 or parse_db_num(snap.get('rsrp_str', '--')) > -140,
            'has_5g': nr_count > 0 or parse_db_num(snap.get('rsrp_5g', '--')) > -140,
            'lte_cell_count': lte_count,
            'nr_cell_count': nr_count,
            'mode': str(self._locked_mode_target or '00'),
            'language': get_language(),
            'manual_report': bool(manual_report),
        }
        return build_telemetry_payload(
            app_version=__version__,
            router_family=self._active_engine or 'unknown',
            router_model=self._active_model or '',
            error_code=str(error_code or ''),
            exception_type=str(exception_type or 'UnknownError'),
            traceback_text=traceback_text,
            capability_summary=caps,
        )

    def _auto_report_exc_info(self, exc_type, exc_value, exc_tb):
        if not self._telemetry.enabled:
            return
        try:
            err_code = getattr(exc_value, 'code', '') or ''
            tb_text = format_exception_traceback(exc_type, exc_value, exc_tb)
            payload = self._build_telemetry_payload(
                exception_type=getattr(exc_type, '__name__', str(exc_type)),
                error_code=str(err_code),
                traceback_text=tb_text,
                manual_report=False,
            )
            self._telemetry.send_report(payload, manual=False)
        except Exception:
            pass

    def _report_exception(self, err):
        self._auto_report_exc_info(type(err), err, err.__traceback__)

    def _close_active_sessions(self):
        with self._api_lock:
            if self._tplink_client is not None:
                try:
                    self._tplink_client.close()
                except Exception:
                    pass
                self._tplink_client = None
            if self._huawei_client is not None:
                try:
                    self._huawei_client.close()
                except Exception:
                    pass
                self._huawei_client = None
            self._zte_client = None
        self._locked_hex_target = 'AUTO'
        self._locked_mode_target = '00'
        self._locked_nr_list = []

    def _shutdown(self):
        """Called when the WebView window closes."""
        self._closed = True
        self._alignment_active = False
        self._active_engine = None
        with self._window_lock:
            self._window = None
        self._close_active_sessions()

    def _connection_snapshot(self, status='disconnected'):
        if self._active_engine:
            status = 'connected'
        return {
            'connected': bool(self._active_engine),
            'status': status,
            'engine': self._active_engine,
            'model': self._active_model,
            'ip': self._active_ip,
            'capabilities': self._engine_capabilities(self._active_engine),
        }

    def _engine_capabilities(self, engine):
        """Honest capability matrix per router family (reflects live Huawei capability cache)."""
        if engine == 'tplink':
            return {
                'cell_lock': False,
                'cell_lock_code': 'INCLUDE_LTE_CELL_LOCK=0',
                'cell_lock_reason': tr('Cell lock is disabled on TP-Link NX600 firmware (INCLUDE_LTE_CELL_LOCK=0) and is not supported.'),
                'dmz_upnp': False,
                'dmz_upnp_reason': tr('DMZ and UPnP writes are not supported on TP-Link yet (unverified firmware schema).'),
                'sim_pin_write': False,
                'sim_pin_reason': tr('SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).'),
                'native_band_scan': True,
                'ca_test': True,
                'antenna_modes': ['internal', 'external'],
                'sms_send': True,
                'neighbors': False,
            }
        if engine == 'huawei':
            hw = self._huawei_client
            cell_lock_cap = hw.get_capability('device/cell_lock') if hw is not None and hasattr(hw, 'get_capability') else None
            cell_gated = cell_lock_cap in ('permission_gated', 'unsupported')
            return {
                'cell_lock': not cell_gated,
                'cell_lock_code': '100003' if cell_gated else '',
                'cell_lock_reason': (
                    'Huawei/Brovi firmware blocked cell lock with error 100003 (permission gated on this firmware).'
                    if cell_gated else ''
                ),
                'dmz_upnp': True,
                'dmz_upnp_reason': '',
                'sim_pin_write': True,
                'sim_pin_reason': '',
                'native_band_scan': False,
                'ca_test': False,
                'antenna_modes': ['auto', 'internal', 'external'],
                'sms_send': True,
                'neighbors': True,
            }
        if engine == 'zte':
            return {
                'cell_lock': True,
                'cell_lock_code': '',
                'cell_lock_reason': '',
                'dmz_upnp': True,
                'dmz_upnp_reason': '',
                'sim_pin_write': True,
                'sim_pin_reason': '',
                'native_band_scan': False,
                'ca_test': False,
                'antenna_modes': ['auto', 'internal', 'external', 'mix'],
                'sms_send': False,
                'neighbors': False,
            }
        return {
            'cell_lock': False,
            'cell_lock_code': '',
            'cell_lock_reason': '',
            'dmz_upnp': False,
            'dmz_upnp_reason': '',
            'sim_pin_write': False,
            'sim_pin_reason': '',
            'native_band_scan': False,
            'ca_test': False,
            'antenna_modes': ['auto', 'internal', 'external', 'mix'],
            'sms_send': False,
            'neighbors': False,
        }

    # ------------------------------------------------------------------ bootstrap & settings

    def get_bootstrap(self):
        """Return complete initial state for React bootstrap (100% JSON-serializable)."""
        lang = get_language()
        with self._logs_lock:
            logs_copy = list(self._logs)
        return _ok({
            'app_name': APP_NAME,
            'version': __version__,
            'repo_url': REPO_URL,
            'issues_url': ISSUES_URL,
            'language': lang,
            'dir': 'rtl' if lang == 'ar' else 'ltr',
            'languages': dict(LANGUAGES),
            'translations': {
                'en': {},
                'ar': dict(TRANSLATIONS.get('ar', {})),
                'es': dict(TRANSLATIONS.get('es', {})),
            },
            'models': {name: dict(cfg) for name, cfg in ROUTER_MODELS.items()},
            'presets': [{'bands': b, 'mask': m, 'desc': d} for b, m, d in BAND_PRESETS],
            'custom_presets': [dict(p) for p in self._custom_presets],
            'bands_4g': [
                {
                    'label': f'B{num}',
                    'full_label': lbl,
                    'num': num,
                    'freq_mhz': LTE_BAND_META.get(num, ('', 'mid'))[0],
                    'tier': LTE_BAND_META.get(num, ('', 'mid'))[1],
                }
                for lbl, num in sorted(
                    INDIVIDUAL_4G_BANDS.items(),
                    key=lambda kv: int(LTE_BAND_META.get(kv[1], ('9999', 'mid'))[0] or 9999),
                )
            ],
            'bands_5g': [
                {
                    'label': f'n{num}',
                    'full_label': lbl,
                    'num': num,
                    'freq_mhz': NR_BAND_META.get(num, ('', '5g'))[0],
                    'tier': NR_BAND_META.get(num, ('', '5g'))[1],
                }
                for lbl, num in sorted(
                    INDIVIDUAL_5G_BANDS.items(),
                    key=lambda kv: int(NR_BAND_META.get(kv[1], ('9999', '5g'))[0] or 9999),
                )
            ],
            'network_modes': [{'code': code, 'desc': desc} for code, desc in NETWORK_MODES],
            'antenna_modes': [{'name': name, 'key': key, 'desc': desc} for name, key, desc in ANTENNA_MODES],
            'dns_presets': [{'dns1': d1, 'dns2': d2, 'desc': desc} for d1, d2, desc in DNS_PRESETS],
            'ping_servers': [{'label': lbl, 'ip': ip} for lbl, ip in PING_SERVERS.items()],
            'ping_matrix_servers': [{'label': lbl, 'ip': ip, 'region': reg} for lbl, ip, reg in GAMING_PING_MATRIX],
            'is_admin': _is_windows_admin(),
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
            'settings': {
                **self._settings,
                'language': lang,
                'telemetry_enabled': self._telemetry_enabled,
            },
            'telemetry_endpoint_configured': bool(self._telemetry.resolve_endpoint()),
            'local_ip': local_ip_towards(self._active_ip),
            'connection': self._connection_snapshot(),
            'signal': self._last_signal,
            'task': {'busy': self._is_running_task, 'label': self._busy_label, 'progress': None},
            'watchdogs': {
                'auto_reattach': self._auto_reattach,
                'ca_keepalive': self._ca_keepalive,
                'band_guard': self._band_guard,
                'ping_guard': self._ping_guard,
                'guard_5g': self._guard_5g,
                'auto_pin': self._auto_pin,
                'ping_limit_ms': self._ping_limit_ms,
                'ping_server_label': self._ping_server_label,
                'alignment_active': self._alignment_active,
                'alignment_sound': self._alignment_sound,
            },
            'logs': logs_copy,
        })

    def save_profile(self, name, model, ip, password, sim_pin='', auto_pin=False):
        clean_name = str(name or '').strip()
        if not clean_name:
            return _err(tr('Name for this router profile:'))
        clean_ip = str(ip or '').strip().replace('http://', '').replace('https://', '').strip('/')
        self._profiles[clean_name] = {
            'model': str(model or '').strip(),
            'ip': clean_ip or '192.168.1.1',
            'password': str(password or '').strip(),
            'sim_pin': str(sim_pin if sim_pin != '' else self._saved_sim_pin).strip(),
            'auto_pin': bool(auto_pin),
        }
        self._active_profile_name = clean_name
        save_profiles(self._profiles)
        self._append_log(tr('Profile saved: {name}', name=clean_name))
        return _ok({
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
        })

    def delete_profile(self, name):
        clean_name = str(name or '').strip()
        if clean_name not in self._profiles or len(self._profiles) <= 1:
            return _err('Cannot delete the only remaining profile.')
        del self._profiles[clean_name]
        save_profiles(self._profiles)
        self._active_profile_name = next(iter(self._profiles.keys()))
        return _ok({
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
        })

    def rename_profile(self, old_name, new_name):
        """Rename a saved profile without losing DPAPI-encrypted password or SIM PIN."""
        src = str(old_name or '').strip()
        dst = str(new_name or '').strip()
        if not src or src not in self._profiles:
            return _err('Profile not found.')
        if not dst:
            return _err(tr('Name for this router profile:'))
        if dst == src:
            return _ok({
                'profiles': {k: dict(v) for k, v in self._profiles.items()},
                'active_profile': self._active_profile_name,
            })
        if dst in self._profiles:
            return _err(f'Profile "{dst}" already exists.')
        rebuilt = {}
        for k, v in self._profiles.items():
            rebuilt[dst if k == src else k] = v
        self._profiles = rebuilt
        if self._active_profile_name == src:
            self._active_profile_name = dst
        save_profiles(self._profiles)
        self._append_log(tr('Profile saved: {name}', name=dst))
        return _ok({
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
        })

    def save_custom_preset(self, name, bands_4g=None, bands_5g=None, mode='00'):
        """Persist a custom 4G/5G band combination inside settings.json."""
        clean_name = str(name or '').strip()[:48]
        if not clean_name:
            return _err('Preset name is required.')
        b4 = sorted({int(x) for x in (bands_4g or []) if str(x).isdigit()})
        b5 = sorted({int(x) for x in (bands_5g or []) if str(x).isdigit()})
        if not b4 and not b5:
            return _err(tr('Tick at least one band first.'))
        entry = {
            'name': clean_name,
            'bands_4g': b4,
            'bands_5g': b5,
            'mode': str(mode or '00').strip(),
            'summary': ' + '.join([*(f'B{b}' for b in b4), *(f'n{n}' for n in b5)]),
        }
        self._custom_presets = [p for p in self._custom_presets if p.get('name') != clean_name]
        self._custom_presets.append(entry)
        self._settings['custom_presets'] = self._custom_presets
        save_settings(self._settings)
        return _ok({'custom_presets': [dict(p) for p in self._custom_presets]})

    def delete_custom_preset(self, name):
        clean_name = str(name or '').strip()
        self._custom_presets = [p for p in self._custom_presets if p.get('name') != clean_name]
        self._settings['custom_presets'] = self._custom_presets
        save_settings(self._settings)
        return _ok({'custom_presets': [dict(p) for p in self._custom_presets]})

    def set_language(self, lang):
        """Switch UI language instantly without restarting the app."""
        code = str(lang or 'en').strip().lower()
        if code not in LANGUAGES:
            code = 'en'
        set_language(code)
        self._settings['language'] = code
        save_settings(self._settings)
        # Refresh capability reasons in the newly chosen language if connected
        if self._active_engine:
            self._emit('connection', self._connection_snapshot())
        return _ok({'language': code, 'dir': 'rtl' if code == 'ar' else 'ltr'})

    def set_telemetry_enabled(self, enabled):
        flag = bool(enabled)
        self._telemetry_enabled = flag
        self._telemetry.set_enabled(flag)
        self._settings['telemetry_enabled'] = flag
        save_settings(self._settings)
        msg = (
            tr('Anonymous crash reporting enabled (opt-in).')
            if flag else tr('Anonymous crash reporting disabled.')
        )
        self._append_log(msg)
        return _ok({'telemetry_enabled': flag})

    def send_diagnostic_report(self):
        payload = self._build_telemetry_payload(
            exception_type='ManualDiagnosticReport',
            error_code='',
            traceback_text='',
            manual_report=True,
        )
        fp = payload.get('fingerprint', '')
        if not self._telemetry.resolve_endpoint():
            msg = tr('Telemetry endpoint is not configured yet. Use "Copy diagnostics" or set DS1_TELEMETRY_URL.')
            self._append_log(msg)
            self._toast(msg, level='warn')
            return _ok({'sent': False, 'reason': 'endpoint_not_configured', 'fingerprint': fp})

        self._append_log(tr('Sending diagnostic report...'))

        def _done(ok, status):
            if ok:
                msg = tr('Diagnostic report sent (fingerprint: {fp}).', fp=fp)
                self._append_log(msg)
                self._toast(msg, level='success')
            else:
                msg = tr('Could not send the diagnostic report ({status}).', status=status)
                self._append_log(msg)
                self._toast(msg, level='error')

        self._telemetry.send_report(payload, manual=True, on_done=_done, async_send=not self._sync_tasks)
        return _ok({'sent': True, 'fingerprint': fp})

    def copy_diagnostic_report(self, open_issues=False):
        with self._logs_lock:
            recent = '\n'.join(f"[{e['ts']}] {e['text']}" for e in self._logs[-25:]) or 'No logs.'
        sig = self._last_signal or {}
        report = (
            f'=== {APP_NAME} {__version__} diagnostic report ===\n'
            f"Time       : {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Model      : {self._active_model or '--'}\n"
            f'Language   : {get_language()}\n'
            f"Bands      : {sig.get('band_disp', '--')}\n"
            f"4G Signal  : RSRP {sig.get('rsrp_str', '--')} | SINR {sig.get('sinr_str', '--')} | RSRQ {sig.get('rsrq_str', '--')}\n"
            f"5G Signal  : RSRP {sig.get('rsrp_5g', '--')} | SINR {sig.get('sinr_5g', '--')}\n"
            f"Sector     : Cell: (hidden) | PCI: {sig.get('pci', '--')} | EARFCN: {sig.get('earfcn', '--')}\n"
            f"Congestion : {sig.get('distance', '--')} — {sig.get('congestion', '--')}\n"
            '-----------------------------------------------\n'
            f'{recent}\n'
        )
        copied = _copy_to_windows_clipboard(report)
        self._append_log(tr("Diagnostics copied. Paste them into the issue page that just opened, and remove anything you don't want to share."))
        if open_issues:
            try:
                webbrowser.open(ISSUES_URL)
            except Exception:
                pass
        return _ok({'report': report, 'copied': copied})

    def open_external_url(self, url):
        target = str(url or '').strip()
        if not target.startswith(REPO_URL):
            return _err('Blocked external URL outside project repository.')
        try:
            webbrowser.open(target)
            return _ok({'opened': True})
        except Exception as e:
            return _err(str(e))

    def clear_logs(self):
        with self._logs_lock:
            self._logs.clear()
        return _ok({'cleared': True})

    # ------------------------------------------------------------------ connection

    def connect(self, model, ip, password, profile_name=None):
        clean_ip = str(ip or '').strip().replace('http://', '').replace('https://', '').strip('/')
        clean_pwd = str(password or '').strip()
        model_name = str(model or '').strip()
        profile = ROUTER_MODELS.get(model_name)
        if not profile:
            msg = tr('Unknown model. Pick one from the list.')
            self._append_log(msg)
            return _err(msg)
        if not clean_pwd:
            msg = tr('The password field is empty. Type the password or press "Paste" first.')
            self._append_log(msg)
            return _err(msg)

        if profile_name:
            self._active_profile_name = str(profile_name).strip()
        self._active_model = model_name
        self._active_ip = clean_ip or profile['default_ip']
        self._saved_pwd = clean_pwd
        self._append_log(tr('Connecting to {model} ({ip})...', model=model_name, ip=self._active_ip))
        self._emit('connection', {**self._connection_snapshot('connecting'), 'status': 'connecting'})

        def _task():
            try:
                self._active_engine = None
                self._close_active_sessions()

                if profile['type'] == 'tplink':
                    self._tplink_client = TPLinkController(self._active_ip, self._saved_pwd, log_callback=self._append_log)
                    with self._api_lock:
                        first = self._tplink_client.get_signal()
                    self._active_engine = 'tplink'
                    if self._tplink_client.ip != self._active_ip:
                        self._active_ip = self._tplink_client.ip
                    self._autosave_profile()
                    self._append_log(tr('Connected to {model}.', model=model_name))
                    self._emit('connection', self._connection_snapshot('connected'))
                    unified = self._build_unified_signal(first, first.get('locked_hex'))
                    self._last_signal = unified
                    self._emit('signal', unified)
                    self._toast(tr('Connected'), level='success')
                    return

                if profile['type'] == 'zte':
                    self._zte_client = ZTEController(self._active_ip, self._saved_pwd)
                    self._zte_client.login()
                    self._active_engine = 'zte'
                else:
                    self._huawei_client = HuaweiController(
                        self._active_ip,
                        self._saved_pwd,
                        model_type=profile['type'],
                        auto_hex=profile.get('auto_hex', '7fffffffffffffff'),
                        log_callback=self._append_log,
                    )
                    with self._api_lock:
                        self._huawei_client.connect()
                        try:
                            self._huawei_client.get_net_mode()
                        except Exception:
                            pass
                    self._active_engine = 'huawei'

                self._autosave_profile()
                self._append_log(tr('Connected. Settings saved to the profile.'))
                self._emit('connection', self._connection_snapshot('connected'))
                self._auto_unlock_pin_if_needed()
                unified = self._read_unified_signal()
                self._last_signal = unified
                self._emit('signal', unified)
                self._toast(tr('Connected'), level='success')
            except Exception as e:
                self._active_engine = None
                self._close_active_sessions()
                self._append_log(tr('Connection error: {error}', error=e))
                self._emit('connection', self._connection_snapshot('failed'))
                self._toast(str(e), level='error')
                self._report_exception(e)

        self._spawn(_task)
        return _ok({'connecting': True})

    def _autosave_profile(self):
        name = self._active_profile_name or 'TP-Link NX600'
        self._profiles[name] = {
            'model': self._active_model or '',
            'ip': self._active_ip,
            'password': self._saved_pwd,
            'sim_pin': self._saved_sim_pin,
            'auto_pin': self._auto_pin,
        }
        save_profiles(self._profiles)
        self._emit('profiles', {
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': name,
        })

    def disconnect(self):
        self._alignment_active = False
        self._active_engine = None
        self._close_active_sessions()
        self._last_signal = None
        self._emit('connection', self._connection_snapshot('disconnected'))
        self._emit('signal', None)
        return _ok({'connected': False})

    def reboot(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _task():
            try:
                if self._active_engine == 'tplink':
                    with self._api_lock:
                        self._tplink_client.reboot()
                elif self._active_engine == 'zte':
                    self._zte_client.reboot()
                else:
                    with self._api_lock:
                        self._huawei_client.reboot()
                self._append_log(tr('Reboot command sent.'))
                self._toast(tr('Reboot command sent.'), level='warn')
            except Exception as e:
                self._append_log(tr('Error: {error}', error=e))
                self._toast(str(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    # ------------------------------------------------------------------ signal

    def _decode_locked_hex(self, hex_str):
        base = decode_lte_band_mask(hex_str)
        if self._locked_nr_list:
            nr_part = '+'.join(f'n{n}' for n in self._locked_nr_list)
            return f'Auto 4G + {nr_part}' if base == 'Auto All Bands' else f'{base} + {nr_part}'
        return base

    def _build_unified_signal(self, raw, locked_summary):
        s = raw or {}
        rsrp_str = str(s.get('rsrp_4g') or '--')
        rsrq_str = str(s.get('rsrq_4g') or '--')
        sinr_str = str(s.get('sinr_4g') or '--')
        rsrp_5g = str(s.get('rsrp_5g') or '--')
        sinr_5g = str(s.get('sinr_5g') or '--')
        rsrq_5g = str(s.get('rsrq_5g') or '--')

        r4 = parse_db_num(rsrp_str)
        rq4 = parse_db_num(rsrq_str)
        sn4 = parse_db_num(sinr_str)
        r5 = parse_db_num(rsrp_5g)
        sn5 = parse_db_num(sinr_5g)
        nr_active = r5 > -140

        distance, congestion, cong_color, cong_level = describe_tower(
            r4 if r4 > -140 else r5, rq4, sn4, connected=True
        )
        quality, quality_color, quality_grade = _evaluate_link_quality(
            rsrp_str, sinr_str, rsrp_5g, is_connected=True
        )

        locked = str(locked_summary or self._decode_locked_hex(self._locked_hex_target) or 'Auto All Bands')
        band_disp = str(s.get('band') or '--')
        if '+' in locked and 'Auto' not in locked and band_disp == 'Auto':
            band_disp = f'[{locked}]'
        if nr_active and '5G' not in band_disp and 'n' not in band_disp:
            band_disp += ' + 5G NR'

        lte_scells = [c for c in (s.get('lte_scells') or []) if c.get('dl_bw_mhz') != 0]
        nr_scells = [c for c in (s.get('nr_scells') or []) if c.get('dl_bw_mhz') != 0]
        lte_pcell = s.get('lte_pcell')
        nr_pcell = s.get('nr_pcell')
        is_endc = bool(s.get('is_endc', False))

        if is_endc:
            tech_badge = '5G EN-DC'
        elif nr_active or nr_pcell or nr_scells:
            tech_badge = '5G NR'
        elif (1 if lte_pcell else 0) + len(lte_scells) >= 2:
            tech_badge = '4G+ CA'
        elif r4 > -140:
            tech_badge = '4G LTE'
        else:
            tech_badge = ''

        rx_raw = s.get('rx_speed')
        tx_raw = s.get('tx_speed')
        unified = {
            'ts': time.strftime('%H:%M:%S'),
            'primary_b': str(s.get('primary_b') or '').replace('B', '').strip(),
            'band_disp': band_disp,
            'locked_summary': locked,
            'rsrp_str': rsrp_str,
            'rsrq_str': rsrq_str,
            'sinr_str': sinr_str,
            'rsrp_4g_num': r4 if r4 > -140 else None,
            'rsrq_4g_num': rq4 if rq4 > -100 else None,
            'sinr_4g_num': sn4 if sn4 > -50 else None,
            'rsrp_5g': rsrp_5g if nr_active else '--',
            'rsrq_5g': rsrq_5g if nr_active else '--',
            'sinr_5g': sinr_5g if nr_active else '--',
            'rsrp_5g_num': r5 if r5 > -140 else None,
            'sinr_5g_num': sn5 if sn5 > -50 else None,
            'nr_active': nr_active,
            'rsrp_4g_norm': round(max(0.0, min(1.0, (r4 + 125) / 60.0)), 3) if r4 > -140 else 0.0,
            'sinr_4g_norm': round(max(0.0, min(1.0, (sn4 + 5) / 35.0)), 3) if sn4 > -50 else 0.0,
            'rsrp_5g_norm': round(max(0.0, min(1.0, (r5 + 125) / 60.0)), 3) if r5 > -140 else 0.0,
            'sinr_5g_norm': round(max(0.0, min(1.0, (sn5 + 5) / 35.0)), 3) if sn5 > -50 else 0.0,
            'cell_id': str(s.get('cell_id') or '--'),
            'pci': str(s.get('pci') or '--'),
            'earfcn': str(s.get('earfcn') or '--'),
            'distance': distance,
            'congestion': congestion,
            'congestion_color': cong_color,
            'congestion_level': cong_level or 'idle',
            'quality': quality,
            'quality_color': quality_color,
            'quality_grade': quality_grade,
            'is_endc': is_endc,
            'tech_badge': tech_badge,
            'lte_pcell': lte_pcell,
            'lte_scells': lte_scells,
            'nr_pcell': nr_pcell,
            'nr_scells': nr_scells,
            'rx_speed': rx_raw,
            'tx_speed': tx_raw,
            'rx_formatted': format_throughput(rx_raw) if rx_raw is not None else None,
            'tx_formatted': format_throughput(tx_raw) if tx_raw is not None else None,
            'total_statistics': s.get('total_statistics'),
            'neighbors': s.get('neighbors') or {'lte': [], 'nr': []},
        }
        unified['rf_detail'] = format_rf_detail(unified) if self._active_engine in ('tplink', 'huawei') else ''
        return unified

    def _read_unified_signal(self):
        if self._active_engine == 'tplink':
            with self._api_lock:
                raw = self._tplink_client.get_signal()
            return self._build_unified_signal(raw, raw.get('locked_hex'))
        if self._active_engine == 'zte':
            raw = self._zte_client.get_signal()
            return self._build_unified_signal(raw, self._decode_locked_hex(self._locked_hex_target))
        with self._api_lock:
            raw = self._huawei_client.get_signal()
        locked = raw.get('locked_hex') or self._decode_locked_hex(self._locked_hex_target)
        return self._build_unified_signal(raw, locked)

    def refresh_signal(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        result_box = {}

        def _task():
            try:
                sig = self._read_unified_signal()
                self._last_signal = sig
                result_box['sig'] = sig
                self._emit('signal', sig)
            except Exception as e:
                result_box['err'] = str(e)
                self._append_log(tr('Could not read the signal: {error}', error=e))

        self._spawn(_task)
        if self._sync_tasks:
            if 'err' in result_box:
                return _err(result_box['err'])
            return _ok(result_box.get('sig'))
        return _ok({'refreshing': True})

    # ------------------------------------------------------------------ network / band locking

    def _flush_windows_dns(self):
        try:
            subprocess.run(
                ['ipconfig', '/flushdns'],
                capture_output=True, text=True, encoding=CONSOLE_ENCODING, errors='ignore',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def _trigger_ca_burst(self):
        try:
            for _ in range(3):
                requests.get('http://cp.cloudflare.com/generate_204', timeout=1.2)
        except requests.RequestException:
            pass

    def _perform_wan_reattach(self, silent=False):
        if not self._active_engine:
            return
        if not silent:
            self._append_log(tr('Reconnecting to the tower to refresh the route...'))
        try:
            if self._active_engine == 'tplink':
                with self._api_lock:
                    self._tplink_client.reattach_wan()
            elif self._active_engine == 'zte':
                self._zte_client.reattach_wan()
            else:
                with self._api_lock:
                    res = self._huawei_client.reattach_wan()
                if not res.get('ok') and not silent:
                    self._append_log(tr('WAN reattach did not report a connected state before timeout.'))
        except Exception as e:
            if not silent:
                self._append_log(tr('Error: {error}', error=e))

    def _apply_band_raw(self, lte_hex, mode='00', nr_bands_list=None, silent=False, allow_reattach=True):
        self._locked_hex_target = lte_hex
        self._locked_mode_target = mode
        self._locked_nr_list = list(nr_bands_list or [])

        if self._active_engine == 'tplink':
            with self._api_lock:
                self._tplink_client.apply_band(lte_hex, mode, self._locked_nr_list)
        elif self._active_engine == 'zte':
            self._zte_client.apply_band(lte_hex, mode, self._locked_nr_list)
        else:
            with self._api_lock:
                self._huawei_client.apply_band(lte_hex, mode, self._locked_nr_list)

        if allow_reattach and self._auto_reattach:
            time.sleep(1.0)
            self._perform_wan_reattach(silent=silent)
            self._flush_windows_dns()

    def reattach_wan(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _work():
            self._perform_wan_reattach(silent=False)
            self._flush_windows_dns()
            time.sleep(2.5)
            self._trigger_ca_burst()
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)
            msg = tr('Reconnected to the tower and flushed the DNS cache.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Reconnecting...'), _work)

    def apply_band_preset(self, lte_hex, mode='00'):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        mask = str(lte_hex or '').strip()
        if not mask:
            return _err(tr('Unknown preset. Pick one from the list.'))
        mode_code = str(mode or '00').strip()

        def _work():
            self._append_log(tr('Applying the preset...'))
            self._apply_band_raw(mask, mode_code, silent=False, allow_reattach=True)
            time.sleep(2.2)
            self._trigger_ca_burst()
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)
            msg = tr('Preset locked and CA refreshed.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Locking bands...'), _work)

    def apply_custom_bands(self, bands_4g=None, bands_5g=None, mode='00'):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        sel_4g = sorted({int(b) for b in (bands_4g or []) if str(b).isdigit()})
        sel_5g = sorted({int(n) for n in (bands_5g or []) if str(n).isdigit()})
        if not sel_4g and not sel_5g:
            msg = tr('Tick at least one band first.')
            self._append_log(msg)
            return _err(msg)

        lte_hex = f'{band_mask(sel_4g):X}' if sel_4g else 'AUTO'
        mode_code = str(mode or '00').strip()
        names_4g = '+'.join(f'B{b}' for b in sel_4g) if sel_4g else 'Auto'
        names_5g = '+'.join(f'n{n}' for n in sel_5g) if sel_5g else 'Auto'

        def _work():
            self._append_log(tr('Locking bands: 4G [{bands_4g}] | 5G [{bands_5g}]...',
                                bands_4g=names_4g, bands_5g=names_5g))
            self._apply_band_raw(lte_hex, mode_code, sel_5g, silent=False, allow_reattach=True)
            time.sleep(2.2)
            self._trigger_ca_burst()
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)
            msg = tr('Bands locked and CA refreshed.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Locking bands...'), _work)

    def run_native_band_scan(self, target='4g'):
        if self._active_engine != 'tplink':
            msg = tr('Native router band scan is only supported on TP-Link NX600 routers.')
            self._append_log(msg)
            return _err(msg)
        tgt = '5g' if str(target).lower() == '5g' else '4g'
        label = tgt.upper()

        def _work():
            self._append_log(tr('Starting native {target} band scan on the router...', target=label))

            def _progress(attempt, total, status):
                pct = round(attempt / max(1, total), 2)
                self._emit('task_status', {
                    'busy': True,
                    'label': f'{label}: {status} ({attempt}/{total})',
                    'progress': pct,
                })

            try:
                res = self._tplink_client.scan_native_bands(target=tgt, on_progress=_progress)
            except Exception as e:
                err_msg = tr('Native band scan failed: {error}', error=e)
                self._append_log(err_msg)
                self._emit('native_scan', {'target': tgt, 'bands': [], 'error': err_msg})
                self._toast(err_msg, level='error')
                return

            bands = res.get('bands', [])
            if bands:
                tokens = []
                for entry in bands:
                    tok = entry['band'] + (f" ({tr('current ISP')})" if entry.get('current_isp') else '')
                    tokens.append(tok)
                    op = f" | {entry['operator']} ({entry['plmn']})" if entry.get('operator') or entry.get('plmn') else ''
                    self._append_log(f"   {entry['band']}{op}")
                summary = tr('Native {target} band scan found {count} band(s): {bands}',
                             target=label, count=len(bands), bands=', '.join(tokens))
                self._append_log(summary)
                self._toast(summary, level='success')
            else:
                summary = tr('Native {target} band scan returned no bands.', target=label)
                self._append_log(summary)
                self._toast(summary, level='warn')
            self._emit('native_scan', {'target': tgt, 'bands': bands, 'summary': summary, 'error': None})

        return self._start_exclusive_task(tr('Scanning {target} bands...', target=label), _work)

    def run_ca_test(self):
        if self._active_engine != 'tplink':
            msg = tr('The CA test only works with TP-Link routers for now.')
            self._append_log(msg)
            return _err(msg)

        def _work():
            self._append_log(tr('Starting the CA test: reading the bands your carrier offers...'))
            with self._api_lock:
                info = self._tplink_client.get_band_search_info()
            avail_4g = info.get('avail_4g') or info.get('sel_4g') or []
            sel_5g = info.get('sel_5g') or ['77']
            if not avail_4g:
                self._append_log(tr('Could not find any available 4G bands. Try again.'))
                return
            self._append_log(tr('Available 4G bands: {bands_4g} | 5G: {bands_5g}',
                                bands_4g=', '.join('B' + b for b in avail_4g),
                                bands_5g=', '.join('n' + n for n in sel_5g)))
            scored = []
            nr_ints = [int(n) for n in sel_5g if str(n).isdigit()]
            for b in avail_4g:
                if not str(b).isdigit():
                    continue
                self._append_log(tr('   Testing B{band}...', band=b))
                self._apply_band_raw(f'{band_mask([b]):X}', '00', nr_ints, silent=True, allow_reattach=True)
                time.sleep(5)
                best_r = -999
                for _ in range(3):
                    with self._api_lock:
                        cells = self._tplink_client.get_connected_cells()
                    for c in cells:
                        if c['nt'] in (3, 7):
                            val = parse_db_num(c.get('rsrp'))
                            if val > best_r:
                                best_r = val
                    if best_r > -999:
                        break
                    time.sleep(1.5)
                if best_r > -999:
                    scored.append((best_r, b))
                    self._append_log(f'      B{b} -> RSRP {best_r}dBm')

            if not scored:
                self._append_log(tr('None of the 4G bands returned a signal.'))
                return
            scored.sort(reverse=True)
            best4 = [band for _, band in scored[:2]]
            combo_name = '+'.join('B' + b for b in best4) + ' + ' + '+'.join('n' + n for n in sel_5g)
            self._append_log(tr('Locking the best combination: {bands} and measuring CA...', bands=combo_name))
            self._apply_band_raw(f'{band_mask(best4):X}', '00', nr_ints, silent=False, allow_reattach=True)
            time.sleep(6)
            self._trigger_ca_burst()
            time.sleep(2)
            with self._api_lock:
                cells = self._tplink_client.get_connected_cells()
            n4 = sum(1 for c in cells if c['nt'] in (3, 7))
            n5 = sum(1 for c in cells if c['nt'] == 8)
            ca4 = tr('available ✓') if n4 >= 2 else tr('not available (the tower gives a single 4G carrier)')
            endc = tr('available ✓') if n5 >= 1 else tr('not available right now')
            summary = tr('4G dual CA: {ca4}  |  4G+5G: {endc}', ca4=ca4, endc=endc)
            self._append_log(tr('Result: active 4G cells={n4}, active 5G cells={n5}', n4=n4, n5=n5))
            self._append_log(summary)
            self._append_log(tr('Locked to: {bands}', bands=combo_name))
            self._emit('ca_test', {'summary': summary, 'combo': combo_name, 'n4': n4, 'n5': n5})
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)

        return self._start_exclusive_task(tr('Testing CA...'), _work)

    # ------------------------------------------------------------------ tower scan & cell lock

    def scan_neighbors(self):
        """Instant zero-disruption neighbor cell read via Huawei device/nbrcellinfo."""
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine != 'huawei' or self._huawei_client is None:
            return _err('Instant neighbor scan (device/nbrcellinfo) is supported on Huawei/Brovi routers only.')

        box = {}

        def _task():
            try:
                with self._api_lock:
                    nbr = self._huawei_client.get_neighbor_cells() or {'lte': [], 'nr': []}
                data = {'lte': list(nbr.get('lte') or []), 'nr': list(nbr.get('nr') or [])}
                if self._last_signal is not None:
                    self._last_signal['neighbors'] = data
                box['data'] = data
                self._emit('neighbors', data)
            except Exception as e:
                box['err'] = str(e)
                self._append_log(tr('Error: {error}', error=e))

        self._spawn(_task)
        if self._sync_tasks:
            return _err(box['err']) if 'err' in box else _ok(box.get('data'))
        return _ok({'started': True})

    def _measure_ping_stats(self, host, count=4):
        """Return (avg_ms, jitter_ms, loss_pct) for a target IP."""
        pings = []
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        for _ in range(count):
            try:
                res = subprocess.run(
                    ['ping', '-n', '1', '-w', '1000', host],
                    startupinfo=startupinfo, capture_output=True, text=True,
                    encoding=CONSOLE_ENCODING, errors='ignore', timeout=2,
                )
                match = PING_TIME_RE.search((res.stdout or '') + '\n' + (res.stderr or ''))
                if match:
                    pings.append(int(match.group(1)))
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(0.08)
        loss_pct = round(((count - len(pings)) / max(1, count)) * 100)
        if not pings:
            return None, None, 100
        avg = round(sum(pings) / len(pings), 1)
        if len(pings) < 2:
            return avg, 0.0, loss_pct
        jitter = round(sum(abs(pings[i] - pings[i - 1]) for i in range(1, len(pings))) / (len(pings) - 1), 1)
        return avg, jitter, loss_pct

    def run_ping_matrix(self):
        """Measure latency & jitter across Middle East and EU gaming servers in parallel."""
        box = {}

        def _task():
            results = [None] * len(GAMING_PING_MATRIX)

            def _probe(idx, label, ip, region):
                avg, jit, loss = self._measure_ping_stats(ip, count=3)
                results[idx] = {
                    'label': label,
                    'ip': ip,
                    'region': region,
                    'avg_ms': avg,
                    'jitter_ms': jit,
                    'loss_pct': loss,
                }

            threads = []
            for idx, (label, ip, region) in enumerate(GAMING_PING_MATRIX):
                if self._sync_tasks:
                    _probe(idx, label, ip, region)
                else:
                    th = threading.Thread(target=_probe, args=(idx, label, ip, region), daemon=True)
                    th.start()
                    threads.append(th)
            for th in threads:
                th.join(timeout=8.0)

            rows = [r for r in results if r is not None]
            rows.sort(key=lambda r: r['avg_ms'] if r['avg_ms'] is not None else 9999)
            box['rows'] = rows
            self._emit('ping_matrix', {'rows': rows, 'ts': time.strftime('%H:%M:%S')})

        self._spawn(_task)
        if self._sync_tasks:
            return _ok({'rows': box.get('rows', [])})
        return _ok({'started': True})

    def _measure_ping(self, host, count=4):
        pings = []
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        for _ in range(count):
            try:
                res = subprocess.run(
                    ['ping', '-n', '1', '-w', '1000', host],
                    startupinfo=startupinfo, capture_output=True, text=True,
                    encoding=CONSOLE_ENCODING, errors='ignore', timeout=2,
                )
                match = PING_TIME_RE.search((res.stdout or '') + '\n' + (res.stderr or ''))
                if match:
                    pings.append(int(match.group(1)))
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(0.12)
        if not pings:
            return 999.0, 999.0
        avg = round(sum(pings) / len(pings), 1)
        if len(pings) < 2:
            return avg, 0.0
        jitter = round(sum(abs(pings[i] - pings[i - 1]) for i in range(1, len(pings))) / (len(pings) - 1), 1)
        return avg, jitter

    def scan_towers(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _work():
            saved_hex = self._locked_hex_target
            saved_mode = self._locked_mode_target
            saved_nr = list(self._locked_nr_list)
            self._append_log(tr('Starting the tower scan (distance and congestion per band)...'))
            found = []
            total = len(RADAR_SCAN_BANDS)
            for idx, (band_label, band_number, band_hex) in enumerate(RADAR_SCAN_BANDS, 1):
                self._emit('task_status', {
                    'busy': True,
                    'label': tr('Testing {band}...', band=band_label),
                    'progress': round(idx / total, 2),
                })
                try:
                    self._append_log(tr('Testing {band}...', band=band_label))
                    self._apply_band_raw(band_hex, '00', silent=True, allow_reattach=False)
                    best = None
                    for _ in range(4):
                        time.sleep(1.5)
                        try:
                            s = self._read_unified_signal()
                            if parse_db_num(s['rsrp_str']) > -140 or parse_db_num(s['rsrp_5g']) > -140:
                                best = s
                                break
                        except Exception:
                            pass
                    ping_ms, _ = self._measure_ping('1.1.1.1', count=2)
                    if not best:
                        self._append_log(tr('   [--] No signal on {band}', band=band_label))
                        continue
                    r4 = parse_db_num(best['rsrp_str'])
                    rq4 = parse_db_num(best['rsrq_str'])
                    sn4 = parse_db_num(best['sinr_str'])
                    r5 = parse_db_num(best['rsrp_5g'])
                    rsrp = r4 if r4 > -140 else (r5 if r5 > -140 else -999)
                    if rsrp <= -140:
                        continue
                    dist, cong, _, level = describe_tower(rsrp, rq4, sn4, connected=True)
                    penalty = {'high': 15, 'medium': 5}.get(level, 0)
                    score = round(rsrp + (sn4 if sn4 > -90 else 0) * 1.2 - penalty, 1)
                    row = {
                        'band': band_label,
                        'b_num': band_number,
                        'score': score,
                        'rsrp': best['rsrp_str'],
                        'rsrq': best['rsrq_str'],
                        'sinr': best['sinr_str'],
                        'pci': best['pci'],
                        'earfcn': best['earfcn'],
                        'ping_ms': ping_ms if ping_ms < 900 else None,
                        'distance': dist,
                        'congestion': cong,
                        'level': level or 'low',
                    }
                    found.append(row)
                    self._emit('tower_scan', {'rows': sorted(found, key=lambda x: x['score'], reverse=True), 'done': False})
                except Exception:
                    pass

            found.sort(key=lambda x: x['score'], reverse=True)
            summary = ''
            if found:
                best_names = ' + '.join(f"B{t['b_num']}" for t in found[:3])
                summary = tr('Best bands: {bands} (best PCI: {pci})', bands=best_names, pci=found[0]['pci'])
                self._append_log(tr('Result: {summary}', summary=summary))
            else:
                summary = tr('No band responded.')
                self._append_log(summary)
            self._emit('tower_scan', {'rows': found, 'summary': summary, 'done': True})

            self._apply_band_raw(saved_hex, saved_mode, saved_nr, silent=True, allow_reattach=True)
            time.sleep(2.5)
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)

        return self._start_exclusive_task(tr('Scanning towers...'), _work)

    def apply_cell_lock(self, pci='', earfcn='', enable=True):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('Cell lock is disabled on TP-Link NX600 firmware (INCLUDE_LTE_CELL_LOCK=0) and is not supported.')
            self._append_log(msg)
            return _err(msg)
        p_str = str(pci or '').strip()
        e_str = str(earfcn or '').strip()
        if enable and (not p_str or not e_str):
            msg = tr('Enter the PCI and EARFCN first, or press "Use current cell".')
            self._append_log(msg)
            return _err(msg)

        def _task():
            try:
                if self._active_engine == 'zte':
                    self._zte_client.lock_sector_pci(p_str, e_str, enable=bool(enable))
                    msg = tr('Cell lock settings sent to the ZTE router.')
                else:
                    with self._api_lock:
                        res = self._huawei_client.apply_cell_lock(p_str, e_str, enable=bool(enable))
                    msg = tr('Cell lock command sent through {endpoint}.', endpoint=res['endpoint'])
                self._append_log(msg)
                self._toast(msg, level='success')
                time.sleep(2)
                sig = self._read_unified_signal()
                self._last_signal = sig
                self._emit('signal', sig)
            except Exception as e:
                err_msg = tr('Cell lock error: {error}', error=e)
                self._append_log(err_msg)
                self._toast(err_msg, level='error')

        self._spawn(_task)
        return _ok({'started': True})

    # ------------------------------------------------------------------ speed & optimizer

    def _measure_download_mbps(self, duration_sec=8.0, emit_live=True):
        stop_evt = threading.Event()
        start_time = time.time()
        warmup_end = start_time + 1.5
        end_time = start_time + duration_sec
        bytes_after = [0]
        all_bytes = [0]
        lock = threading.Lock()
        url = 'https://speed.cloudflare.com/__down?bytes=100000000'

        def _worker():
            sess = requests.Session()
            while not stop_evt.is_set() and time.time() < end_time:
                try:
                    with sess.get(url, stream=True, timeout=4) as r:
                        for chunk in r.iter_content(chunk_size=65536):
                            now = time.time()
                            if stop_evt.is_set() or now >= end_time:
                                break
                            if chunk:
                                with lock:
                                    all_bytes[0] += len(chunk)
                                    if now >= warmup_end:
                                        bytes_after[0] += len(chunk)
                except Exception:
                    break

        for _ in range(12):
            threading.Thread(target=_worker, daemon=True).start()

        while time.time() < end_time and not self._closed:
            time.sleep(0.25)
            now = time.time()
            elapsed = max(0.1, now - start_time)
            if emit_live:
                mbps = round(
                    (bytes_after[0] * 8) / (max(0.2, now - warmup_end) * 1_000_000), 1
                ) if now > warmup_end else round((all_bytes[0] * 8) / (elapsed * 1_000_000), 1)
                self._emit('speed', {
                    'mbps': mbps,
                    'progress': round(min(1.0, elapsed / duration_sec), 3),
                    'done': False,
                })

        stop_evt.set()
        final_mbps = round((bytes_after[0] * 8) / (max(1.0, time.time() - warmup_end) * 1_000_000), 2)
        if final_mbps < 0.5:
            try:
                st = speedtest.Speedtest(secure=True)
                st.get_best_server()
                final_mbps = round(st.download(threads=16) / 1_000_000, 2)
            except Exception:
                pass
        return final_mbps

    def run_speedtest(self, server_label=None):
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Running an 8-second multi-stream speed test...'))
            idle_p, idle_j = self._measure_ping(target_ip, count=4)
            self._emit('speed', {'mbps': 0.0, 'progress': 0.05, 'idle_ping': idle_p, 'jitter': idle_j, 'done': False})
            mbps = self._measure_download_mbps(duration_sec=8.0, emit_live=True)
            self._emit('speed', {'mbps': mbps, 'progress': 1.0, 'idle_ping': idle_p, 'jitter': idle_j, 'done': True})
            self._append_log(tr('Speed test result: {mbps} Mbps | Ping: {ping} ms', mbps=mbps, ping=idle_p))

        return self._start_exclusive_task(tr('Running speed test...'), _work)

    def run_bufferbloat(self, server_label=None):
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Testing ping under load...'))
            idle_p, idle_j = self._measure_ping(target_ip, count=4)
            load_pings = []
            stop_ping = threading.Event()

            def _sampler():
                while not stop_ping.is_set() and not self._closed:
                    p, _ = self._measure_ping(target_ip, count=1)
                    if p < 900:
                        load_pings.append(p)

            threading.Thread(target=_sampler, daemon=True).start()
            dl_mbps = self._measure_download_mbps(duration_sec=6.5, emit_live=True)
            stop_ping.set()

            loaded_p = round(sum(load_pings) / len(load_pings), 1) if load_pings else idle_p
            delta = round(max(0.0, loaded_p - idle_p), 1)
            letter, level, grade_text = grade_bufferbloat(delta)

            self._emit('speed', {
                'mbps': dl_mbps,
                'progress': 1.0,
                'idle_ping': idle_p,
                'jitter': idle_j,
                'loaded_ping': loaded_p,
                'delta_ms': delta,
                'grade': grade_text,
                'grade_letter': letter,
                'grade_level': level,
                'done': True,
            })
            self._append_log(tr('Load test result: {mbps} Mbps | Idle: {idle}ms | Load: {loaded}ms — {grade}',
                                mbps=dl_mbps, idle=idle_p, loaded=loaded_p, grade=grade_text))

        return self._start_exclusive_task(tr('Testing bufferbloat...'), _work)

    def run_ping_benchmark(self, server_label=None):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Searching for the most stable band for gaming...'))
            presets = [(b, m) for b, m, _ in BAND_PRESETS if m != 'AUTO']
            results = []
            for idx, (bands, mask) in enumerate(presets, 1):
                self._emit('task_status', {'busy': True, 'label': tr('Testing {band}...', band=bands),
                                           'progress': round(idx / len(presets), 2)})
                self._append_log(tr('Testing {band}...', band=bands))
                try:
                    self._apply_band_raw(mask, '00', silent=True, allow_reattach=True)
                    time.sleep(4.5)
                    avg_p, jitter = self._measure_ping(target_ip, count=5)
                    self._append_log(f'   --> Ping: {avg_p} ms | Jitter: {jitter} ms')
                    score = round(avg_p + jitter * 1.5, 1)
                    results.append((score, avg_p, jitter, bands, mask))
                    ranked = [
                        {'bands': b, 'mask': m, 'ping_ms': p, 'jitter_ms': j, 'mbps': None, 'score': sc}
                        for sc, p, j, b, m in sorted(results, key=lambda r: r[0])
                    ]
                    self._emit('benchmark', {'kind': 'ping', 'rows': ranked, 'done': False})
                except Exception:
                    pass
            if results:
                results.sort(key=lambda r: r[0])
                ranked = [
                    {'bands': b, 'mask': m, 'ping_ms': p, 'jitter_ms': j, 'mbps': None, 'score': sc}
                    for sc, p, j, b, m in results
                ]
                self._emit('benchmark', {'kind': 'ping', 'rows': ranked, 'done': True})
                _, best_ping, _, best_bands, best_mask = results[0]
                msg = tr('Locked the best gaming band: {band} (ping {ping}ms)', band=best_bands, ping=best_ping)
                self._append_log(msg)
                self._apply_band_raw(best_mask, '00', silent=False, allow_reattach=True)
                time.sleep(3)
                sig = self._read_unified_signal()
                self._last_signal = sig
                self._emit('signal', sig)
                self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Benchmarking ping...'), _work)

    def run_speed_benchmark(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _work():
            self._append_log(tr('Searching for the fastest band for downloads...'))
            presets = [(b, m) for b, m, _ in BAND_PRESETS if m != 'AUTO']
            results = []
            for idx, (bands, mask) in enumerate(presets, 1):
                self._emit('task_status', {'busy': True, 'label': tr('Testing speed on {band}...', band=bands),
                                           'progress': round(idx / len(presets), 2)})
                self._append_log(tr('Testing speed on {band}...', band=bands))
                try:
                    self._apply_band_raw(mask, '00', silent=True, allow_reattach=True)
                    time.sleep(4.5)
                    mbps = self._measure_download_mbps(duration_sec=6.5, emit_live=True)
                    self._append_log(f'   --> Speed: {mbps} Mbps')
                    results.append((mbps, bands, mask))
                    ranked = [
                        {'bands': b, 'mask': m, 'ping_ms': None, 'jitter_ms': None, 'mbps': sp, 'score': sp}
                        for sp, b, m in sorted(results, key=lambda r: r[0], reverse=True)
                    ]
                    self._emit('benchmark', {'kind': 'speed', 'rows': ranked, 'done': False})
                except Exception:
                    pass
            if results:
                results.sort(key=lambda r: r[0], reverse=True)
                ranked = [
                    {'bands': b, 'mask': m, 'ping_ms': None, 'jitter_ms': None, 'mbps': sp, 'score': sp}
                    for sp, b, m in results
                ]
                self._emit('benchmark', {'kind': 'speed', 'rows': ranked, 'done': True})
                best_mbps, best_bands, best_mask = results[0]
                msg = tr('Locked the fastest band: {band} ({mbps} Mbps)', band=best_bands, mbps=best_mbps)
                self._append_log(msg)
                self._apply_band_raw(best_mask, '00', silent=False, allow_reattach=True)
                time.sleep(3)
                sig = self._read_unified_signal()
                self._last_signal = sig
                self._emit('signal', sig)
                self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Benchmarking speed...'), _work)

    def start_gateway_hunter(self, target_ms=45, server_label=None):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        try:
            goal = float(target_ms)
        except (TypeError, ValueError):
            goal = 45.0
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Gateway hunter: looking for a route with the target ping...'))
            attempts = 6
            for attempt in range(1, attempts + 1):
                avg_p, jitter = self._measure_ping(target_ip, count=4)
                self._append_log(tr('   Attempt {n}/{total}, ping: {ping}ms | jitter: {jitter}ms',
                                    n=attempt, total=attempts, ping=avg_p, jitter=jitter))
                if avg_p <= goal:
                    msg = tr('Found a good gateway, ping: {ping}ms', ping=avg_p)
                    self._append_log(msg)
                    self._toast(msg, level='success')
                    break
                if attempt < attempts:
                    self._perform_wan_reattach(silent=True)
                    self._flush_windows_dns()
                    time.sleep(4.5)
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)

        return self._start_exclusive_task(tr('Hunting gateway...'), _work)

    # ------------------------------------------------------------------ guards & antenna

    def set_watchdog(self, name, enabled, value=None):
        key = str(name or '').strip()
        flag = bool(enabled)
        if key == 'ca_keepalive':
            self._ca_keepalive = flag
        elif key == 'auto_reattach':
            self._auto_reattach = flag
        elif key == 'band_guard':
            self._band_guard = flag
        elif key == 'guard_5g':
            self._guard_5g = flag
        elif key == 'ping_guard':
            self._ping_guard = flag
            if value is not None:
                try:
                    self._ping_limit_ms = max(20.0, float(value))
                except (TypeError, ValueError):
                    pass
        elif key == 'ping_limit_ms' and value is not None:
            try:
                self._ping_limit_ms = max(20.0, float(value))
            except (TypeError, ValueError):
                pass
        elif key == 'ping_server_label' and value in PING_SERVERS:
            self._ping_server_label = str(value)
        elif key == 'alignment_sound':
            self._alignment_sound = flag
        elif key == 'auto_pin':
            if self._active_engine == 'tplink' and flag:
                msg = tr('SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).')
                self._append_log(msg)
                return _err(msg)
            self._auto_pin = flag
            self._append_log(
                tr('Auto unlock on. The saved PIN will be entered every time you connect.')
                if flag else tr('Auto unlock off.')
            )
            if flag and self._active_model:
                self._autosave_profile()
        else:
            return _err(f'Unknown watchdog: {key}')
        return _ok({'name': key, 'enabled': flag, 'ping_limit_ms': self._ping_limit_ms})

    def set_antenna_mode(self, mode):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        ant_key = str(mode or 'auto').strip().lower()
        if self._active_engine == 'tplink' and ant_key not in ('0', '1', 'internal', 'external'):
            msg = tr('TP-Link NX600 only supports Internal or External antenna modes (Auto/MIX is not supported).')
            self._append_log(msg)
            return _err(msg)

        def _task():
            try:
                if self._active_engine == 'tplink':
                    with self._api_lock:
                        self._tplink_client.set_antenna_mode(ant_key)
                elif self._active_engine == 'zte':
                    zte_code = {'internal': '0', 'external': '1', 'auto': '2', 'mix': '3'}.get(ant_key, ant_key)
                    self._zte_client.set_antenna_mode(zte_code)
                else:
                    with self._api_lock:
                        self._huawei_client.set_antenna_mode(ant_key)
                msg = tr('Antenna setting sent to the router.')
                self._append_log(msg)
                self._toast(msg, level='success')
            except Exception as e:
                err_msg = tr('Could not set the antenna: {error}', error=e)
                self._append_log(err_msg)
                self._toast(err_msg, level='error')

        self._spawn(_task)
        return _ok({'started': True, 'mode': ant_key})

    def toggle_alignment_mode(self, enable=None, sound=None):
        if sound is not None:
            self._alignment_sound = bool(sound)
        want = (not self._alignment_active) if enable is None else bool(enable)
        if want and not self._active_engine:
            return _err(tr('Connect to the router first.'))
        self._alignment_active = want
        if want:
            self._peak_rsrp = -140
            self._peak_sinr = -30
            self._base_rsrp = None
            self._base_sinr = None
            threading.Thread(target=self._alignment_worker, daemon=True).start()
        return _ok({'active': self._alignment_active, 'sound': self._alignment_sound})

    def _alignment_worker(self):
        while self._alignment_active and self._active_engine and not self._closed:
            try:
                s = self._read_unified_signal()
                r4 = parse_db_num(s['rsrp_str'])
                s4 = parse_db_num(s['sinr_str'])
                if r4 > -140:
                    if self._base_rsrp is None:
                        self._base_rsrp = r4
                    if r4 > self._peak_rsrp:
                        self._peak_rsrp = r4
                if s4 > -50:
                    if self._base_sinr is None:
                        self._base_sinr = s4
                    if s4 > self._peak_sinr:
                        self._peak_sinr = s4
                norm_r = round(max(0.0, min(1.0, (r4 + 125) / 60.0)), 3) if r4 > -140 else 0.0
                norm_s = round(max(0.0, min(1.0, (s4 + 5) / 35.0)), 3) if s4 > -50 else 0.0
                peak_r_norm = round(max(0.0, min(1.0, (self._peak_rsrp + 125) / 60.0)), 3) if self._peak_rsrp > -140 else 0.0
                peak_s_norm = round(max(0.0, min(1.0, (self._peak_sinr + 5) / 35.0)), 3) if self._peak_sinr > -30 else 0.0
                self._emit('alignment', {
                    'active': True,
                    'rsrp_str': s['rsrp_str'],
                    'sinr_str': s['sinr_str'],
                    'baseline_rsrp': self._base_rsrp,
                    'baseline_sinr': self._base_sinr,
                    'delta_rsrp': round(r4 - self._base_rsrp, 1) if (r4 > -140 and self._base_rsrp is not None) else None,
                    'delta_sinr': round(s4 - self._base_sinr, 1) if (s4 > -50 and self._base_sinr is not None) else None,
                    'peak_rsrp': self._peak_rsrp if self._peak_rsrp > -140 else None,
                    'peak_sinr': self._peak_sinr if self._peak_sinr > -30 else None,
                    'norm_rsrp': norm_r,
                    'norm_sinr': norm_s,
                    'peak_rsrp_norm': peak_r_norm,
                    'peak_sinr_norm': peak_s_norm,
                })
                if self._alignment_sound and winsound and r4 > -135:
                    freq = max(300, min(2400, int(400 + norm_r * 700 + norm_s * 700)))
                    winsound.Beep(freq, 110)
            except Exception:
                pass
            time.sleep(1.0)
        self._emit('alignment', {'active': False})

    def _ca_keepalive_worker(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        except OSError:
            return
        payload = b'\x00' * 64
        try:
            while not self._closed:
                if self._ca_keepalive and self._active_engine:
                    try:
                        for _ in range(3):
                            sock.sendto(payload, ('1.1.1.1', 53))
                    except OSError:
                        pass
                time.sleep(1.5)
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def _watchdogs_worker(self):
        high_ping_strikes = 0
        while not self._closed:
            time.sleep(15)
            if self._closed or not self._active_engine or self._is_running_task or self._alignment_active:
                continue
            try:
                if self._ping_guard:
                    target_ip = PING_SERVERS.get(self._ping_server_label, '1.1.1.1')
                    p, _ = self._measure_ping(target_ip, count=2)
                    if p > self._ping_limit_ms:
                        high_ping_strikes += 1
                        if high_ping_strikes >= 2:
                            self._append_log(tr('Ping guard: ping is high, reconnecting...'))
                            self._perform_wan_reattach(silent=True)
                            self._flush_windows_dns()
                            high_ping_strikes = 0
                            time.sleep(4)
                            self.refresh_signal()
                    else:
                        high_ping_strikes = 0

                if self._guard_5g:
                    s = self._read_unified_signal()
                    if parse_db_num(s['rsrp_5g']) <= -140:
                        self._trigger_ca_burst()
                        time.sleep(2)
                        self.refresh_signal()

                if (self._band_guard and self._locked_hex_target != 'AUTO'
                        and self._active_engine == 'huawei' and self._huawei_client is not None):
                    with self._api_lock:
                        net = self._huawei_client.get_net_mode()
                    curr_hex = str(net.get('LTEBand', '')).strip().upper().replace('0X', '')
                    target_hex = str(self._locked_hex_target).strip().upper().replace('0X', '')
                    try:
                        differs = bool(curr_hex) and int(curr_hex, 16) != int(target_hex, 16)
                    except ValueError:
                        differs = bool(curr_hex) and curr_hex != target_hex
                    if differs:
                        self._apply_band_raw(self._locked_hex_target, self._locked_mode_target,
                                             self._locked_nr_list, silent=True, allow_reattach=True)
            except Exception:
                pass

    # ------------------------------------------------------------------ gaming, DNS, SIM, SMS

    def apply_gaming_nat(self, pc_ip='', enable=True):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('DMZ and UPnP writes are not supported on TP-Link yet (unverified firmware schema).')
            self._append_log(msg)
            return _err(msg)
        ip_str = str(pc_ip or local_ip_towards(self._active_ip)).strip()

        def _task():
            try:
                if self._active_engine == 'zte':
                    self._zte_client.set_dmz_upnp(ip_str, enable=bool(enable))
                    msg = tr('Gaming port settings updated on the router.')
                else:
                    with self._api_lock:
                        res = self._huawei_client.set_dmz_upnp(ip_str, enable=bool(enable))
                    dmz_ok, upnp_ok = res['dmz']['ok'], res['upnp']['ok']
                    if dmz_ok and upnp_ok:
                        msg = tr('Gaming port settings updated on the router.')
                    else:
                        msg = tr('Gaming port result — DMZ: {dmz} | UPnP: {upnp}',
                                 dmz='OK' if dmz_ok else res['dmz']['error'],
                                 upnp='OK' if upnp_ok else res['upnp']['error'])
                self._append_log(msg)
                self._toast(msg, level='info')
            except Exception as e:
                self._append_log(tr('Error: {error}', error=e))
                self._toast(str(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def apply_windows_dns(self, dns1=None, dns2=None):
        def _task():
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            applied = False
            for adapter in ('Wi-Fi', 'Ethernet', 'إيثرنت', 'واي فاي'):
                try:
                    if dns1:
                        res = subprocess.run(['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'static', str(dns1)],
                                             capture_output=True, creationflags=flags, timeout=3)
                        if dns2:
                            subprocess.run(['netsh', 'interface', 'ip', 'add', 'dns', f'name={adapter}', str(dns2), 'index=2'],
                                           capture_output=True, creationflags=flags, timeout=3)
                    else:
                        res = subprocess.run(['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'dhcp'],
                                             capture_output=True, creationflags=flags, timeout=3)
                    applied = applied or res.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    pass
            for cmd in (
                ['ipconfig', '/flushdns'],
                ['netsh', 'int', 'tcp', 'set', 'global', 'autotuninglevel=normal'],
                ['netsh', 'int', 'tcp', 'set', 'global', 'timestamps=disabled'],
            ):
                try:
                    subprocess.run(cmd, capture_output=True, creationflags=flags, timeout=3)
                except (OSError, subprocess.SubprocessError):
                    pass
            if applied:
                msg = tr('DNS and network settings applied.')
                self._append_log(msg)
                self._toast(msg, level='success')
            else:
                msg = tr("Windows didn't accept the DNS change. Run the app as administrator, or set the DNS in your network adapter settings.")
                self._append_log(msg)
                self._toast(msg, level='warn')

        self._spawn(_task)
        return _ok({'started': True})

    def _read_sim_state_tuple(self):
        try:
            if self._active_engine == 'huawei':
                with self._api_lock:
                    st = self._huawei_client.get_pin_status() or {}
                return str(st.get('SimState', '')), st.get('SimPinTimes', '?'), st.get('SimPukTimes', '?')
            if self._active_engine == 'zte':
                st = self._zte_client.get_pin_status() or {}
                return str(st.get('pin_status', '')), st.get('pinnumber', '?'), st.get('puknumber', '?')
            if self._active_engine == 'tplink':
                with self._api_lock:
                    s = self._tplink_client.get_signal()
                return str(s.get('sim_status_code') or s.get('sim_status', '')), '?', '?'
        except Exception as e:
            self._append_log(tr('Could not read the SIM status: {error}', error=e))
        return None

    def _auto_unlock_pin_if_needed(self):
        if not self._auto_pin or not self._saved_sim_pin or self._active_engine == 'tplink':
            return
        info = self._read_sim_state_tuple()
        if not info or _interpret_sim_state(info[0])[0] != 'pin':
            return
        self._append_log(tr('The SIM is locked. Unlocking it with the saved PIN...'))
        try:
            if self._active_engine == 'huawei':
                with self._api_lock:
                    self._huawei_client.enter_pin(self._saved_sim_pin)
            elif self._active_engine == 'zte':
                self._zte_client.enter_pin(self._saved_sim_pin)
        except Exception as e:
            self._append_log(tr('Auto unlock failed: {error}', error=e))

    def refresh_sim_status(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _task():
            info = self._read_sim_state_tuple()
            payload = {'state': 'unknown', 'label': '--', 'color': COLOR_TEXT_MUTED,
                       'pin_tries': '?', 'puk_tries': '?', 'simlock': None}
            if info:
                raw, pin_t, puk_t = info
                state, label, color = _interpret_sim_state(raw)
                full = tr('{status}  |  PIN tries left: {pin}, PUK: {puk}', status=label, pin=pin_t, puk=puk_t)
                payload.update({'state': state, 'label': label, 'full': full, 'color': color,
                                'pin_tries': str(pin_t), 'puk_tries': str(puk_t)})
                self._append_log(tr('SIM status: {state}', state=full))
            if self._active_engine == 'huawei':
                try:
                    with self._api_lock:
                        sl = self._huawei_client.get_simlock_status() or {}
                    locked = str(sl.get('simlockenable', sl.get('Simlockenable', '?'))) in ('1', 'true', 'True')
                    tries = str(sl.get('timesremain', sl.get('Timesremain', '?')))
                    status_txt = (
                        tr('Network lock: on (the modem is locked to one carrier) ✗')
                        if locked else tr('Network lock: off (the modem works with any carrier) ✓')
                    )
                    payload['simlock'] = {'locked': locked, 'tries': tries, 'text': status_txt}
                    self._append_log(tr('{status} | Unlock attempts left: {tries}', status=status_txt, tries=tries))
                except Exception as e:
                    self._append_log(tr('Could not read the network lock: {error}', error=e))
            self._emit('sim_status', payload)

        self._spawn(_task)
        return _ok({'started': True})

    def enter_pin(self, pin):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).')
            self._append_log(msg)
            return _err(msg)
        code = str(pin or '').strip()
        if not code.isdigit() or not 4 <= len(code) <= 8:
            return _err(tr('Enter a valid PIN (4 to 8 digits).'))

        def _task():
            try:
                if self._active_engine == 'huawei':
                    with self._api_lock:
                        ok = bool((self._huawei_client.enter_pin(code) or {}).get('ok'))
                else:
                    ok = bool(self._zte_client.enter_pin(code))
                if ok:
                    self._saved_sim_pin = code
                    self._append_log(tr('PIN accepted. Updating the status...'))
                    if self._auto_pin:
                        try:
                            if self._active_engine == 'huawei':
                                with self._api_lock:
                                    self._huawei_client.save_pin()
                            else:
                                self._zte_client.set_pin_autosave(code, enable=True)
                            self._autosave_profile()
                        except Exception as e:
                            self._append_log(tr('Could not save the PIN in the router: {error}', error=e))
                else:
                    self._append_log(tr('PIN rejected. Check the code and how many tries are left.'))
                time.sleep(2)
                self.refresh_sim_status()
                self.refresh_signal()
            except Exception as e:
                self._append_log(tr('PIN error: {error}', error=e))
                self._toast(str(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def enter_puk(self, puk, new_pin):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).')
            self._append_log(msg)
            return _err(msg)
        puk_s = str(puk or '').strip()
        pin_s = str(new_pin or '').strip()
        if not puk_s.isdigit() or len(puk_s) != 8:
            return _err(tr('The PUK must be 8 digits.'))
        if not pin_s.isdigit() or not 4 <= len(pin_s) <= 8:
            return _err(tr('Enter a valid new PIN (4 to 8 digits).'))

        def _task():
            try:
                if self._active_engine == 'huawei':
                    with self._api_lock:
                        ok = bool((self._huawei_client.enter_puk(puk_s, pin_s) or {}).get('ok'))
                else:
                    ok = bool(self._zte_client.enter_puk(puk_s, pin_s))
                if ok:
                    self._saved_sim_pin = pin_s
                    self._append_log(tr('SIM unlocked with the PUK and the new PIN is set.'))
                else:
                    self._append_log(tr('PUK rejected. Careful: tries are limited and the SIM can be blocked for good.'))
                time.sleep(2)
                self.refresh_sim_status()
                self.refresh_signal()
            except Exception as e:
                self._append_log(tr('PUK error: {error}', error=e))
                self._toast(str(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def fetch_sms(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _task():
            try:
                if self._active_engine == 'tplink':
                    with self._api_lock:
                        msgs = self._tplink_client.get_sms_list()
                elif self._active_engine == 'zte':
                    msgs = self._zte_client.get_sms_list()
                else:
                    with self._api_lock:
                        msgs = self._huawei_client.get_sms_list(1, box_type=1, read_count=15)
                self._emit('sms_list', {'messages': list(msgs or [])})
            except Exception as e:
                err_msg = tr('Could not read messages: {error}', error=e)
                self._append_log(err_msg)
                self._toast(err_msg, level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def send_sms(self, phone, body):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        to_str = str(phone or '').strip()
        msg_str = str(body or '').strip()
        if not to_str or not msg_str:
            return _err('Phone and message are required.')
        if self._active_engine == 'zte':
            return _err('SMS sending is not implemented for ZTE routers.')

        def _task():
            try:
                if self._active_engine == 'tplink':
                    with self._api_lock:
                        self._tplink_client.send_sms(to_str, msg_str)
                else:
                    with self._api_lock:
                        self._huawei_client.send_sms(to_str, msg_str)
                self._append_log(tr('Message sent.'))
                self._toast(tr('Message sent.'), level='success')
                time.sleep(2)
                self.fetch_sms()
            except Exception as e:
                err_msg = tr('Could not send the message: {error}', error=e)
                self._append_log(err_msg)
                self._toast(err_msg, level='error')

        self._spawn(_task)
        return _ok({'started': True})

    # ------------------------------------------------------------------ smart assistant

    def run_smart_assistant(self, mode_type='auto_diagnose'):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _task():
            try:
                s = self._read_unified_signal()
                self._last_signal = s
                self._emit('signal', s)
                r4 = parse_db_num(s['rsrp_str'])
                rq4 = parse_db_num(s['rsrq_str'])
                sn4 = parse_db_num(s['sinr_str'])
                ping_ms, jitter_ms = self._measure_ping('1.1.1.1', count=4)
                distance, congestion, _, _ = describe_tower(r4, rq4, sn4, connected=True)
                lines = [
                    tr('Tower check: {distance} — {congestion}', distance=distance, congestion=congestion),
                    f"RSRP: {s['rsrp_str']} | SINR: {s['sinr_str']} | RSRQ: {s['rsrq_str']} | Ping: {ping_ms}ms",
                    '─' * 48,
                ]
                if mode_type == 'slow_speed' or (rq4 != -999 and rq4 <= -13) or (sn4 != -999 and sn4 <= 3):
                    lines.append(tr("Diagnosis: the cell you're on is crowded, which is why speed is low even though the signal is strong."))
                    lines.append(tr('Suggested fix: switch to the high-speed 3-band preset and reconnect to the tower.'))
                    self._advisor_action = ('lock_preset', '8000000005')
                elif mode_type == 'high_ping' or ping_ms > 75 or jitter_ms > 12:
                    lines.append(tr('Diagnosis: ping or jitter is high, either because of the current gateway route or because the router hops between bands while you play.'))
                    lines.append(tr('Suggested fix: lock the stable 2-band gaming preset, turn on the ping guard and get a new gateway.'))
                    self._advisor_action = ('gaming_stabilize', '5')
                elif r4 != -999 and r4 < -102:
                    lines.append(tr('Diagnosis: the signal is weak, because the tower is far away or something around the router is blocking it.'))
                    lines.append(tr('Suggested fix: use the long-range preset and the antenna meter to find the best spot for the router.'))
                    self._advisor_action = ('lock_preset', '8000005')
                else:
                    lines.append(tr('Diagnosis: your signal and line quality are excellent.'))
                    lines.append(tr('Suggested fix: use the all-round 3-band preset and refresh the session to get the most speed.'))
                    self._advisor_action = ('lock_preset', '8000005')

                lines.append('')
                lines.append(tr('Press "Apply the suggested fix" above to apply these settings now.'))
                self._emit('assistant', {'text': '\n'.join(lines), 'has_action': True})
            except Exception as e:
                self._emit('assistant', {'text': tr('The check could not finish: {error}', error=e), 'has_action': False})

        self._spawn(_task)
        return _ok({'started': True})

    def execute_advisor_autofix(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if not self._advisor_action:
            return self.run_smart_assistant('auto_diagnose')
        action, hex_target = self._advisor_action

        def _work():
            self._append_log(tr('Applying the suggested settings...'))
            self._apply_band_raw(hex_target, '00', silent=False, allow_reattach=True)
            if action == 'gaming_stabilize':
                self._ping_guard = True
            time.sleep(2.5)
            self._trigger_ca_burst()
            sig = self._read_unified_signal()
            self._last_signal = sig
            self._emit('signal', sig)
            msg = tr('Suggested fix applied and the connection refreshed.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Applying fix...'), _work)
