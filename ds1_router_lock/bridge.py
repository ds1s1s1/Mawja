"""Zero-Tkinter JSON bridge exposing Mawja router backends to pywebview (WebView2)."""

import contextlib
import ctypes
import json
import math
import os
import socket
import subprocess
import sys
import threading
import time
import types
import webbrowser

import requests

try:
    import winsound
except ImportError:
    winsound = None

from . import __version__
from .cells import describe_cell
from .constants import (
    ANTENNA_MODES, APP_NAME, BAND_PRESET_NR_BANDS, BAND_PRESETS, COLOR_DANGER, COLOR_SUCCESS,
    COLOR_TEXT_MUTED, COLOR_WARN, DNS_PRESETS, EXTRA_4G_BANDS, EXTRA_5G_BANDS,
    INDIVIDUAL_4G_BANDS, INDIVIDUAL_5G_BANDS,
    ISSUES_URL, NETWORK_MODES, PING_SERVERS, RADAR_SCAN_BANDS, REPO_URL, ROUTER_MODELS,
)
from .extras import ExtrasMixin
from .i18n import LANGUAGES, error_text, get_language, set_language, system_language, tr, tr_noop
from .locales import TRANSLATIONS
from .monitoring import AUTH_ERRORS, LIVE_INTERVALS, MonitoringMixin
from .routers.huawei import HuaweiController, decode_lte_band_mask
from .routers.tplink import TPLinkController
from .routers.zte import ZTEController
from .services.benchmarks import (
    compute_composite_score, measure_download_mbps, measure_upload_mbps,
    run_dns_benchmark, run_ipv4_vs_ipv6_check, run_ookla_cli_speedtest,
)
from .services.diagnostics import (
    detect_stun_nat, probe_path_mtu, read_ssh_hardware_health,
)
from .services.ping import LoadedPing, ping_stats
from .services.watchdogs import snapshot_band_state, verify_or_revert_band_lock
from .services.windows_net import apply_windows_dns as win_apply_windows_dns, system_exe
from .signal_utils import band_mask, describe_tower, local_ip_towards, parse_db_num, plain_digits
from .storage import load_profiles, load_settings, save_profiles, save_settings
from .telemetry import (
    TelemetryClient, build_telemetry_payload, format_exception_traceback, redact_sensitive_text,
)

MAX_LOG_LINES = 500
GUARD_DEFAULTS = {
    'auto_reattach': True, 'safe_lock': True, 'ca_keepalive': True, 'band_guard': True, 'ping_guard': False,
    'guard_5g': False, 'net_guard': False, 'net_guard_reboot': False, 'alignment_sound': True,
}


class TaskCancelled(BaseException):
    """Raised inside a running task when the user stops it.

    BaseException, so the "skip this band and go on" handlers inside the scans let it through.
    """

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
    71: ('600', 'low'), 12: ('700', 'low'), 13: ('700', 'low'), 17: ('700', 'low'), 18: ('850', 'low'),
    19: ('850', 'low'), 26: ('850', 'low'), 32: ('1500', 'mid'), 2: ('1900', 'mid'), 25: ('1900', 'mid'),
    39: ('1900', 'mid'), 4: ('1700', 'mid'), 66: ('1700', 'mid'), 34: ('2000', 'mid'), 42: ('3500', 'high'),
    43: ('3700', 'high'),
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
    71: ('600', 'low'), 12: ('700', 'low'), 20: ('800', 'low'), 5: ('850', 'low'), 8: ('900', 'low'),
    75: ('1500', 'mid'), 66: ('1700', 'mid'), 2: ('1900', 'mid'), 25: ('1900', 'mid'), 7: ('2600', 'high'),
    79: ('4700', '5g'),
}

GAMING_PING_MATRIX = (
    ('Cloudflare Anycast', '1.1.1.1', 'Global'),
    ('Google DNS (Anycast)', '8.8.8.8', 'Global'),
    ('Quad9 (Anycast)', '9.9.9.9', 'Global'),
    ('OpenDNS (Anycast)', '208.67.222.222', 'Global'),
    ('Valve Europe', '155.133.248.34', 'EU'),
    ('Cloudflare Secondary', '1.0.0.1', 'Global'),
)


def _band_items(prefix, common, extra, meta):
    common = set(common)
    return [{'label': f'{prefix}{n}', 'num': n, 'freq_mhz': meta[n][0], 'tier': meta[n][1], 'extra': n not in common}
            for n in sorted({*common, *extra}, key=lambda n: (int(meta[n][0]), n))]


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


def _shown(value):
    return '--' if value is None else value


def _ok(data=None):
    return {'ok': True, 'data': data, 'error': None}


def _err(message):
    return {'ok': False, 'data': None, 'error': str(message)}


def _copy_to_windows_clipboard(text):
    """Best-effort clipboard write without Tkinter."""
    try:
        subprocess.run(
            [system_exe('clip')],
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
    zte = {
        'modem_init_complete': ('ready', tr('SIM ready ✓'), COLOR_SUCCESS),
        'modem_undetected': ('missing', tr('No SIM card'), COLOR_DANGER),
        'modem_sim_undetected': ('missing', tr('No SIM card'), COLOR_DANGER),
        'modem_sim_destroy': ('unknown', tr('SIM card error'), COLOR_DANGER),
    }
    if s in zte:
        return zte[s]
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


class MawjaAPI(MonitoringMixin, ExtrasMixin):
    """pywebview JS API surface wrapping TPLinkController, HuaweiController, and ZTEController."""

    def __init__(self, settings=None, *, start_background_loops=True, sync_tasks=False):
        self._settings = dict(settings) if isinstance(settings, dict) else load_settings()
        lang = (os.environ.get('DS1_LANG') or self._settings.get('language') or system_language()).lower()
        set_language(lang)
        self._profiles = load_profiles()

        self._window = None
        self._mini = None
        self._tray = None
        self._tray_labels = None
        self._exiting = False
        self._window_hidden = False
        self._window_lock = threading.Lock()
        self._closed = False
        self._shutdown_done = threading.Event()
        self._stop_event = threading.Event()
        self._sync_tasks = bool(sync_tasks)

        # Reentrant: Safe-Lock holds it while it waits and takes it again to put the old lock back
        self._api_lock = threading.RLock()
        self._settings_lock = threading.Lock()
        self._task_lock = threading.Lock()
        self._is_running_task = False
        self._busy_label = ''
        self._cancel = threading.Event()
        self._connecting = False
        self._link_epoch = 0  # goes up when the user connects or disconnects, so an older login gives up
        self._failures = 0  # error messages shown so far, for the command line

        self._tplink_client = None
        self._huawei_client = None
        self._zte_client = None
        self._active_engine = None  # 'tplink' | 'huawei' | 'zte' | None
        self._active_model = None
        self._active_ip = '192.168.1.1'
        last = self._settings.get('last_profile')
        self._active_profile_name = last if last in self._profiles else next(iter(self._profiles), 'TP-Link NX600')
        self._saved_pwd = ''
        self._saved_sim_pin = ''

        self._locked_hex_target = 'AUTO'
        self._locked_mode_target = '00'
        self._locked_nr_list = []
        self._operator = {}
        self._lock_armed = False  # True only for a lock made here, so the band guard never fights the router's own page
        self._device_info = {}

        # Guard / watchdog flags
        guards = self._settings.get('guards')
        guards = guards if isinstance(guards, dict) else {}
        for name, default in GUARD_DEFAULTS.items():
            setattr(self, f'_{name}', bool(guards.get(name, default)))
        self._auto_pin = False
        limit = guards.get('ping_limit_ms')
        self._ping_limit_ms = float(limit) if isinstance(limit, (int, float)) else 130.0
        label = guards.get('ping_server_label')
        self._ping_server_label = label if label in PING_SERVERS else next(iter(PING_SERVERS))
        self._pro_ssh_enabled = bool(self._settings.get('pro_ssh_enabled', False))

        # Antenna alignment state
        self._alignment_active = False
        self._alignment_run = None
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

        self._init_monitoring()

        self._append_log(tr('Ready ({version}). Pick your router model, type its password and press Connect.', version=__version__))
        self._append_log(tr('Note: Manual band lock and tower scan work on any band your router supports. Included presets cover EU/UK, North America, Asia and Middle East carriers.'))

        if start_background_loops:
            threading.Thread(target=self._ca_keepalive_worker, daemon=True).start()
            threading.Thread(target=self._watchdogs_worker, daemon=True).start()
            threading.Thread(target=self._live_worker, daemon=True).start()

    # ------------------------------------------------------------------ lifecycle & events

    def _attach_window(self, window):
        with self._window_lock:
            self._window = window

    def _emit(self, event_name, payload):
        """Push a JSON event to the React frontend safely; never raises if closed."""
        if self._closed:
            return
        with self._window_lock:
            windows = [w for w in (self._window, self._mini) if w is not None]
        if not windows:
            return
        ev_js = json.dumps(str(event_name), ensure_ascii=False)
        data_js = json.dumps(payload, ensure_ascii=False, default=str)
        for win in windows:
            try:
                win.evaluate_js(f'window.__mawjaDispatch && window.__mawjaDispatch({ev_js}, {data_js})')
            except Exception:
                pass

    def _toast(self, message, level='info'):
        self._failures += level == 'error'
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

    def _progress(self, label, fraction=None):
        self._emit('task_status', {'busy': True, 'label': str(label), 'progress': fraction})

    def _claim_task(self, label):
        with self._task_lock:
            if self._is_running_task:
                return False
            self._is_running_task = True
            self._busy_label = str(label)
            self._cancel.clear()
        self._progress(label)
        return True

    def _release_task(self):
        with self._task_lock:
            self._is_running_task = False
            self._busy_label = ''
        self._emit('task_status', {'busy': False, 'label': '', 'progress': None})

    def _run_claimed(self, fn):
        try:
            fn()
        except TaskCancelled:
            self._append_log(tr('Stopped.'))
            self._toast(tr('Stopped.'), level='warn')
        except AUTH_ERRORS as e:
            self._login_refused(e)
        except Exception as e:
            self._append_log(tr('Error: {error}', error=e))
            self._toast(error_text(e), level='error')
            self._report_exception(e)
        finally:
            self._release_task()

    def _with_task(self, label, fn):
        """Run fn here and now as the running task. Does nothing when another one is running."""
        if self._claim_task(label):
            self._run_claimed(fn)

    def _stopping(self):
        return self._closed or self._cancel.is_set()

    def _check_cancel(self):
        if self._stopping():
            raise TaskCancelled

    def _pause(self, seconds):
        for _ in range(max(1, math.ceil(seconds / 0.25))):
            self._check_cancel()
            time.sleep(min(0.25, seconds))

    def cancel_task(self):
        """Stop the running scan or test. Whatever it was testing is undone first."""
        with self._task_lock:
            if not self._is_running_task:
                return _err(tr('Nothing is running.'))
            self._cancel.set()
        self._progress(tr('Stopping...'))
        return _ok({'stopping': True})

    def _spawn(self, target):
        if self._sync_tasks:
            target()
            return
        threading.Thread(target=target, daemon=True).start()

    def _start_exclusive_task(self, label, fn):
        if not self._claim_task(label):
            return _err(tr('Connect to the router first and wait for any running task to finish.'))
        self._spawn(lambda: self._run_claimed(fn))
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

    @property
    def _client(self):
        return {'tplink': self._tplink_client, 'huawei': self._huawei_client, 'zte': self._zte_client}.get(self._active_engine)

    def _close_active_sessions(self):
        with self._api_lock:
            clients = (self._tplink_client, self._huawei_client)
            self._tplink_client = self._huawei_client = self._zte_client = None
            for client in clients:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
        self._locked_hex_target = 'AUTO'
        self._locked_mode_target = '00'
        self._locked_nr_list = []
        self._lock_armed = False
        self._device_info = {}

    def _shutdown(self):
        """Called when the window closes for good, from the window's thread and from the main one.
        The process ends with the main one, so the second caller waits for the first."""
        with self._window_lock:
            already, self._closed = self._closed, True
            mini, self._mini, self._window = self._mini, None, None
        if already:
            self._shutdown_done.wait(150)
            return
        try:
            self._close_everything(mini)
        finally:
            self._shutdown_done.set()

    def _close_everything(self, mini):
        if mini is not None:
            mini.destroy()  # the process lives as long as any window does
        self._cancel.set()
        self._stop_event.set()
        self._alignment_active = False
        self._want_link = False
        # A scan that is still running has to put the bands back before the session goes away.
        # One step on a dead band can take over a minute, and Safe-Lock may have to undo it.
        for _ in range(480):
            if not self._is_running_task:
                break
            time.sleep(0.25)
        self._active_engine = None
        self._close_active_sessions()
        if self._tray:
            self._tray.close()
        if self._history:
            self._history.close()

    def _save_settings(self):
        with self._settings_lock:
            save_settings(self._settings)

    def _emit_watchdogs(self):
        self._emit('watchdogs', {**self._guard_state(), 'auto_pin': self._auto_pin})

    def _save_setting(self, name, value):
        self._settings[name] = value
        self._save_settings()

    def _save_profiles(self):
        save_profiles(self._profiles)
        self._emit('profiles', {
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
        })

    def _connection_snapshot(self, status='disconnected'):
        if self._active_engine:
            status = 'connected'
        return {
            'connected': bool(self._active_engine),
            'status': status,
            'engine': self._active_engine,
            'model': self._active_model,
            'ip': self._active_ip,
            'device_info': dict(self._device_info),
            'capabilities': self._engine_capabilities(self._active_engine),
            'lock': self._lock_snapshot(),
        }

    # ------------------------------------------------------------------ lock state

    def _lock_label(self, lte_hex=None, nr_bands=None):
        lte_hex = self._locked_hex_target if lte_hex is None else lte_hex
        nr_bands = self._locked_nr_list if nr_bands is None else nr_bands
        base = decode_lte_band_mask(lte_hex)
        base = tr('All bands') if base == 'Auto All Bands' else base
        return ' + '.join([base, *(f'n{n}' for n in nr_bands)])

    def _lock_snapshot(self):
        last = (self._settings.get('last_locks') or {}).get(self._active_profile_name)
        return {
            'label': self._lock_label(),
            'is_auto': str(self._locked_hex_target).upper() == 'AUTO' and not self._locked_nr_list,
            'armed': self._lock_armed,
            'last': {**last, 'label': self._lock_label(last['lte_hex'], last['nr_bands'])} if last else None,
            'differs': bool(last) and not self._same_lock(last),
        }

    def _same_lock(self, lock):
        def number(text):
            try:
                return int(str(text), 16)
            except ValueError:
                return 0

        return (number(lock['lte_hex']) == number(self._locked_hex_target)
                and sorted(lock['nr_bands']) == sorted(self._locked_nr_list))

    def _sync_lock_from_router(self):
        """Learn the lock the router is on, so scans can put it back and the UI can show it."""
        with self._api_lock:
            lock = snapshot_band_state(self._active_engine, self._client)
        if lock:
            self._locked_hex_target, self._locked_mode_target = lock['lte_hex'], lock['mode']
            self._locked_nr_list = list(lock['nr_bands'])
        last = (self._settings.get('last_locks') or {}).get(self._active_profile_name)
        self._lock_armed = bool(lock and last) and self._same_lock(last)

    def _commit_lock(self):
        """The lock now on the router is the one the user wants. Remember it and let the band guard defend it."""
        is_auto = str(self._locked_hex_target).upper() == 'AUTO' and not self._locked_nr_list
        self._lock_armed = not is_auto
        self._guard_relocks = 0
        locks = dict(self._settings.get('last_locks') or {})
        if is_auto:
            locks.pop(self._active_profile_name, None)
        else:
            locks[self._active_profile_name] = {
                'lte_hex': self._locked_hex_target, 'mode': self._locked_mode_target, 'nr_bands': list(self._locked_nr_list)}
        self._save_setting('last_locks', locks)
        self._emit('connection', self._connection_snapshot())

    @contextlib.contextmanager
    def _bands_restored(self):
        """Put the router back on its lock when the block ends, fails or is stopped, unless it sets keep.value."""
        self._sync_lock_from_router()
        before = (self._locked_hex_target, self._locked_mode_target, list(self._locked_nr_list))
        armed = self._lock_armed
        keep = types.SimpleNamespace(value=False)
        try:
            yield keep
        finally:
            if not keep.value and self._active_engine:
                self._append_log(tr('Putting the previous bands back...'))
                # Set first: if the writes fail, the band guard must defend these and not the last test bands
                self._locked_hex_target, self._locked_mode_target, self._locked_nr_list = before
                self._lock_armed = armed
                self._put_bands_back(*before)

    def _put_bands_back(self, lte_hex, mode, nr_bands):
        for attempt in range(3):
            try:
                self._apply_band_raw(lte_hex, mode, nr_bands, silent=True, allow_reattach=not self._closed)
                return
            except AUTH_ERRORS:
                raise
            except Exception as e:
                error = e  # often just busy right after a band change
                time.sleep(2)
        raise RuntimeError(tr('Could not put the previous bands back: {error}', error=error))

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
                'fullcone_nat': True,
                'wifi_5ghz': True,
                'iqos_check': True,
                'ssh_pro_health': True,
                'band_guard': True,
            }
        if engine == 'huawei':
            hw = self._huawei_client
            cell_code = hw.cell_lock_blocked() if hw is not None else ''
            cell_gated = bool(cell_code)
            return {
                'cell_lock': not cell_gated,
                'cell_lock_code': cell_code,
                'cell_lock_reason': (
                    tr('This firmware refused cell lock (error {code}).', code=cell_code) if cell_gated else ''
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
                'band_guard': True,
                'ussd': True,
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
                'sms_send': True,
                'neighbors': False,
                'band_guard': True,
                'cell_lock_warning': tr('On some ZTE firmware a cell lock can only be removed with a factory reset.'),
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
            'presets': [
                {'bands': b, 'mask': m, 'desc': d, 'nr_bands': list(BAND_PRESET_NR_BANDS.get(b, []))}
                for b, m, d in BAND_PRESETS
            ],
            'custom_presets': [dict(p) for p in self._custom_presets],
            'bands_4g': _band_items('B', INDIVIDUAL_4G_BANDS.values(), EXTRA_4G_BANDS, LTE_BAND_META),
            'bands_5g': _band_items('n', INDIVIDUAL_5G_BANDS.values(), EXTRA_5G_BANDS, NR_BAND_META),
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
                'pro_ssh_enabled': self._pro_ssh_enabled,
            },
            'telemetry_endpoint_configured': bool(self._telemetry.resolve_endpoint()),
            'local_ip': local_ip_towards(self._active_ip),
            'connection': self._connection_snapshot(),
            'signal': self._last_signal,
            'task': {'busy': self._is_running_task, 'label': self._busy_label, 'progress': None},
            'watchdogs': {
                **self._guard_state(),
                'auto_pin': self._auto_pin,
                'alignment_active': self._alignment_active,
            },
            'live_intervals': list(LIVE_INTERVALS),
            'live_interval': self._live_interval,
            'schedule': list(self._settings.get('schedule') or []),
            'desktop': self._desktop_options(),
            'logs': logs_copy,
        })

    def save_profile(self, name, model, ip, password, sim_pin=None, auto_pin=None):
        clean_name = str(name or '').strip()
        if not clean_name:
            return _err(tr('Name for this router profile:'))
        clean_ip = plain_digits(ip).replace('http://', '').replace('https://', '').strip('/')
        # Fields the form does not send keep what this profile already had
        kept = self._profiles.get(clean_name, {})
        self._profiles[clean_name] = {
            'model': str(model or '').strip(),
            'ip': clean_ip or '192.168.1.1',
            'password': str(password or '').strip(),
            'sim_pin': str(kept.get('sim_pin', '') if sim_pin is None else sim_pin).strip(),
            'auto_pin': bool(kept.get('auto_pin', False) if auto_pin is None else auto_pin),
        }
        # While linked, the active profile is the one this router's data goes to. Saving another router must not change it.
        linked = self._active_engine or self._want_link
        if not linked or (self._active_model, self._active_ip) == (str(model or '').strip(), clean_ip):
            self._active_profile_name = clean_name
        self._save_profiles()
        self._append_log(tr('Profile saved: {name}', name=clean_name))
        return _ok({
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': clean_name,
        })

    def delete_profile(self, name):
        clean_name = str(name or '').strip()
        if clean_name not in self._profiles or len(self._profiles) <= 1:
            return _err(tr('The only profile left cannot be deleted.'))
        if (self._active_engine or self._want_link) and clean_name == self._active_profile_name:
            return _err(tr('Disconnect before deleting the profile in use.'))
        del self._profiles[clean_name]
        if self._active_profile_name == clean_name:
            self._active_profile_name = next(iter(self._profiles))
        save_profiles(self._profiles)
        return _ok({
            'profiles': {k: dict(v) for k, v in self._profiles.items()},
            'active_profile': self._active_profile_name,
        })

    def rename_profile(self, old_name, new_name):
        """Rename a saved profile without losing DPAPI-encrypted password or SIM PIN."""
        src = str(old_name or '').strip()
        dst = str(new_name or '').strip()
        if not src or src not in self._profiles:
            return _err(tr('Profile not found.'))
        if not dst:
            return _err(tr('Name for this router profile:'))
        if dst == src:
            return _ok({
                'profiles': {k: dict(v) for k, v in self._profiles.items()},
                'active_profile': self._active_profile_name,
            })
        if dst in self._profiles:
            return _err(tr('A profile named {name} already exists.', name=dst))
        rebuilt = {}
        for k, v in self._profiles.items():
            rebuilt[dst if k == src else k] = v
        self._profiles = rebuilt
        self._db.rename_profile(src, dst)
        locks = dict(self._settings.get('last_locks') or {})
        if src in locks:
            locks[dst] = locks.pop(src)
            self._save_setting('last_locks', locks)
        if self._settings.get('last_profile') == src:
            self._save_setting('last_profile', dst)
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
            return _err(tr('Type a name for the preset.'))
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
        self._save_settings()
        return _ok({'custom_presets': [dict(p) for p in self._custom_presets]})

    def delete_custom_preset(self, name):
        clean_name = str(name or '').strip()
        self._custom_presets = [p for p in self._custom_presets if p.get('name') != clean_name]
        self._settings['custom_presets'] = self._custom_presets
        self._save_settings()
        return _ok({'custom_presets': [dict(p) for p in self._custom_presets]})

    def set_language(self, lang):
        """Switch UI language instantly without restarting the app."""
        code = str(lang or 'en').strip().lower()
        if code not in LANGUAGES:
            code = 'en'
        set_language(code)
        self._settings['language'] = code
        self._save_settings()
        # Refresh capability reasons in the newly chosen language if connected
        if self._active_engine:
            self._emit('connection', self._connection_snapshot())
        if self._tray and self._tray_labels:
            self._tray.set_labels(self._tray_labels())
        return _ok({'language': code, 'dir': 'rtl' if code == 'ar' else 'ltr'})

    def set_telemetry_enabled(self, enabled):
        flag = bool(enabled)
        self._telemetry_enabled = flag
        self._telemetry.set_enabled(flag)
        self._settings['telemetry_enabled'] = flag
        self._save_settings()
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
        dev_line = ''
        if self._device_info.get('model_name') or self._device_info.get('software_version'):
            dev_line = (
                f"Device     : {self._device_info.get('model_name', '--')} "
                f"(HW {self._device_info.get('hardware_version', '--')} | "
                f"FW {self._device_info.get('software_version', '--')})\n"
            )
        report = (
            f'=== {APP_NAME} {__version__} diagnostic report ===\n'
            f"Time       : {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Model      : {self._active_model or '--'}\n"
            f'{dev_line}'
            f'Language   : {get_language()}\n'
            f"Bands      : {sig.get('band_disp', '--')}\n"
            f"4G Signal  : RSRP {sig.get('rsrp_str', '--')} | SINR {sig.get('sinr_str', '--')} | RSRQ {sig.get('rsrq_str', '--')}\n"
            f"5G Signal  : RSRP {sig.get('rsrp_5g', '--')} | SINR {sig.get('sinr_5g', '--')}\n"
            f"Sector     : Cell: (hidden) | PCI: {sig.get('pci', '--')} | EARFCN: {sig.get('earfcn', '--')}\n"
            f"Congestion : {sig.get('distance', '--')} — {sig.get('congestion', '--')}\n"
            '-----------------------------------------------\n'
            f'{redact_sensitive_text(recent)}\n'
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
        if target != REPO_URL and not target.startswith(REPO_URL + '/'):
            return _err(tr('Only links to this project can be opened.'))
        try:
            webbrowser.open(target)
            return _ok({'opened': True})
        except Exception as e:
            return _err(error_text(e))

    def clear_logs(self):
        with self._logs_lock:
            self._logs.clear()
        return _ok({'cleared': True})

    # ------------------------------------------------------------------ connection

    def connect(self, model, ip, password, profile_name=None):
        return self._connect(model, ip, password, profile_name)

    def _connect(self, model, ip, password, profile_name=None, keep_trying=False):
        clean_ip = plain_digits(ip).replace('http://', '').replace('https://', '').strip('/')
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
        with self._task_lock:
            if self._is_running_task or self._connecting:
                return _err(tr('Stop the running task first.'))
            self._connecting = True
            self._link_epoch += 1
        epoch = self._link_epoch

        previous_name = self._active_profile_name
        self._active_profile_name = self._profile_for(str(profile_name or '').strip() or previous_name, model_name)
        self._active_model = model_name
        self._active_ip = clean_ip or profile['default_ip']
        self._saved_pwd = clean_pwd
        self._append_log(tr('Connecting to {model} ({ip})...', model=model_name, ip=self._active_ip))
        self._emit('connection', {**self._connection_snapshot('connecting'), 'status': 'connecting'})

        saved = self._profiles.get(self._active_profile_name, {})
        self._saved_sim_pin = saved.get('sim_pin', '')
        self._auto_pin = bool(saved.get('auto_pin', False))
        self._emit_watchdogs()
        self._last_seen = {}
        self._nr_seen = False

        def _task():
            try:
                self._active_engine = None
                if self._open_router():
                    self._toast(tr('Connected'), level='success')
            except Exception as e:
                if epoch != self._link_epoch:
                    return  # the user pressed Disconnect, which closed the session under this login
                if keep_trying and not isinstance(e, AUTH_ERRORS):
                    self._drop_link(tr('Connection error: {error}', error=e))
                    return
                self._want_link = False
                self._active_engine = None
                self._close_active_sessions()
                self._append_log(tr('Connection error: {error}', error=e))
                self._emit('connection', self._connection_snapshot('failed'))
                self._toast(error_text(e), level='error')
                self._report_exception(e)
            finally:
                if self._active_profile_name not in self._profiles:
                    self._active_profile_name = previous_name
                self._connecting = False

        self._spawn(_task)
        return _ok({'connecting': True})

    def _open_router(self):
        """Log in to the router picked in connect() and show its first reading. Also used to reconnect.
        False when the user disconnected or closed the app meanwhile."""
        epoch = self._link_epoch
        profile = ROUTER_MODELS[self._active_model]
        self._close_active_sessions()
        if profile['type'] == 'tplink':
            client = self._tplink_client = TPLinkController(self._active_ip, self._saved_pwd, log_callback=self._append_log)
            with self._api_lock:
                first = client.get_signal()
                try:
                    self._device_info = client.get_device_info() or {}
                except Exception:
                    self._device_info = {}
            self._active_ip = client.ip
        elif profile['type'] == 'zte':
            client = self._zte_client = ZTEController(self._active_ip, self._saved_pwd, log_callback=self._append_log)
            client.login()
            first = client.get_signal()
        else:
            client = self._huawei_client = HuaweiController(
                self._active_ip,
                self._saved_pwd,
                model_type=profile['type'],
                auto_hex=profile.get('auto_hex', '7fffffffffffffff'),
                log_callback=self._append_log,
            )
            with self._api_lock:
                client.connect()
                first = client.get_signal()
        if self._closed or epoch != self._link_epoch:
            self._close_active_sessions()
            return False
        self._active_engine = {'tplink': 'tplink', 'zte': 'zte'}.get(profile['type'], 'huawei')
        self._want_link = True
        self._retry_count = self._live_failures = 0
        self._operator = {}
        if self._active_engine == 'huawei':
            try:
                self._operator = client.get_operator()
            except Exception:
                pass  # only a label

        self._autosave_profile()
        if self._settings.get('last_profile') != self._active_profile_name:
            self._save_setting('last_profile', self._active_profile_name)
        self._sync_lock_from_router()
        self._append_log(tr('Connected to {model}.', model=self._active_model))
        self._emit('connection', self._connection_snapshot('connected'))
        self._auto_unlock_pin_if_needed()
        self._publish_signal(self._build_unified_signal(first, first.get('locked_hex')))
        return True

    def _profile_for(self, name, model):
        """The profile to save this router in. Another model gets its own, so it cannot overwrite a saved password or PIN."""
        base = model.split(' (')[0]
        number = 1
        while self._profiles.get(name, {}).get('model', model) not in ('', model):
            name = base if number == 1 else f'{base} {number}'
            number += 1
        return name

    def _autosave_profile(self):
        self._profiles[self._active_profile_name or 'TP-Link NX600'] = {
            'model': self._active_model or '',
            'ip': self._active_ip,
            'password': self._saved_pwd,
            'sim_pin': self._saved_sim_pin,
            'auto_pin': self._auto_pin,
        }
        self._save_profiles()

    def _save_pin_settings(self, **fields):
        """Only these fields. The rest of a failed login attempt must not reach the saved profile."""
        profile = self._profiles.get(self._active_profile_name)
        if profile is not None:
            profile.update(fields)
            self._save_profiles()

    def disconnect(self):
        if self._is_running_task:
            return _err(tr('Stop the running task first.'))
        self._want_link = False
        self._link_epoch += 1
        self._alignment_active = False
        self._advisor_action = None
        self._active_engine = None
        self._close_active_sessions()
        self._last_signal = None
        self._emit('assistant', {'text': '', 'has_action': False})
        self._emit('connection', self._connection_snapshot('disconnected'))
        self._emit('signal', None)
        return _ok({'connected': False})

    def reboot(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        if self._is_running_task:
            return _err(tr('Stop the running task first.'))
        self._spawn(self._reboot_now)
        return _ok({'started': True})

    def _reboot_now(self):
        self._last_guard_reboot = time.time()  # the internet guard must not add a second one
        try:
            with self._api_lock:
                self._client.reboot()
        except Exception as e:
            self._append_log(tr('Error: {error}', error=e))
            self._toast(error_text(e), level='error')
            return
        self._toast(tr('Reboot command sent.'), level='warn')
        # It needs about a minute to answer again
        self._drop_link(tr('Reboot command sent.'), delay=45)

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
            'plmn': str(s.get('plmn') or self._operator.get('plmn') or ''),
        }
        unified['cell'] = describe_cell({**unified, 'isp_name': s.get('isp_name') or self._operator.get('name')})
        unified['rf_detail'] = format_rf_detail(unified) if self._active_engine in ('tplink', 'huawei') else ''
        return unified

    def _read_unified_signal(self):
        if not self._active_engine:
            raise RuntimeError(tr('Connect to the router first.'))
        client = self._client
        if client is None:
            raise RuntimeError(tr('Connect to the router first.'))
        with self._api_lock:
            raw = client.get_signal()
        return self._build_unified_signal(raw, raw.get('locked_hex') or self._decode_locked_hex(self._locked_hex_target))

    def _refresh_now(self):
        sig = self._read_unified_signal()
        self._publish_signal(sig)
        return sig

    def refresh_signal(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        result_box = {}

        def _task():
            try:
                result_box['sig'] = self._refresh_now()
            except Exception as e:
                result_box['err'] = error_text(e)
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
                [system_exe('ipconfig'), '/flushdns'], capture_output=True,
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
        """True when the router took the command."""
        if not self._active_engine:
            return False
        if not silent:
            self._append_log(tr('Reconnecting to the tower to refresh the route...'))
        try:
            with self._api_lock:
                res = self._client.reattach_wan()
            if isinstance(res, dict) and not res.get('ok') and not silent:
                self._append_log(tr('WAN reattach did not report a connected state before timeout.'))
            return True
        except AUTH_ERRORS:
            raise
        except Exception as e:
            if not silent:
                self._append_log(tr('Error: {error}', error=e))
            return False

    def _resolve_nr_bands_for_preset(self, lte_hex, mode='00', explicit_nr=None, preset_label=''):
        """Ensure 4G+5G presets/benchmarks never silently wipe 5G NR bands on TP-Link."""
        if explicit_nr is not None:
            return [int(x) for x in explicit_nr if str(x).isdigit()]
        if preset_label and preset_label in BAND_PRESET_NR_BANDS:
            return list(BAND_PRESET_NR_BANDS[preset_label])
        if self._active_engine != 'tplink':
            return []
        mode_s = str(mode or '00').strip()
        if mode_s in ('03', '4G Only', '4G Preferred', '3G Only'):
            return []
        if str(lte_hex or '').strip().upper() == 'AUTO':
            return []
        if self._locked_nr_list:
            return list(self._locked_nr_list)
        if self._tplink_client is not None:
            try:
                with self._api_lock:
                    info = self._tplink_client.get_band_search_info() or {}
                sel5 = [int(x) for x in (info.get('sel_5g') or []) if str(x).isdigit()]
                if sel5:
                    return sel5
                avail5 = [int(x) for x in (info.get('avail_5g') or []) if str(x).isdigit()]
                if avail5:
                    return avail5
            except Exception:
                pass
        return [77, 78]

    def _apply_band_raw(self, lte_hex, mode='00', nr_bands_list=None, silent=False, allow_reattach=True):
        nr_bands = list(nr_bands_list or [])
        # The router drops bands its network mode cannot use. Drop them here too, or the band guard sees a difference forever.
        if str(mode) in ('03', '4G Only', '4G Preferred', '3G Only'):
            nr_bands = []
        elif str(mode) in ('08', '5G Only') and nr_bands:
            lte_hex = 'AUTO'
        with self._api_lock:
            self._client.apply_band(lte_hex, mode, nr_bands)
            if nr_bands and self._active_engine == 'huawei' and self._client.nr_skipped:
                nr_bands = []
                msg = tr('This router cannot lock 5G bands. Only the 4G bands were locked.')
                self._append_log(msg)
                if not silent:
                    self._toast(msg, level='warn')
        self._locked_hex_target = lte_hex
        self._locked_mode_target = mode
        self._locked_nr_list = nr_bands

        if allow_reattach and self._auto_reattach:
            time.sleep(1.0)
            self._perform_wan_reattach(silent=silent)
            self._flush_windows_dns()

    def _apply_band_with_safe_lock(self, lte_hex, mode='00', nr_bands_list=None, *, silent=False,
                                   allow_reattach=True, timeout=15.0):
        """Apply band lock and auto-revert via Safe-Lock if cellular/5G attach fails."""
        def _read():
            with self._api_lock:
                return snapshot_band_state(self._active_engine, self._client)

        before = _read()
        # Some firmwares do not report their lock. Then it is the last one set here, or automatic.
        snap = before or {'lte_hex': self._locked_hex_target, 'mode': self._locked_mode_target, 'nr_bands': list(self._locked_nr_list)}
        try:
            self._apply_band_raw(lte_hex, mode, nr_bands_list, silent=silent, allow_reattach=allow_reattach)
        except AUTH_ERRORS:
            raise
        except Exception:
            # Half of the change may be on the router
            if before is None or _read() != before:
                self._append_log(tr('Putting the previous bands back...'))
                self._put_bands_back(snap['lte_hex'], snap['mode'], snap['nr_bands'])
            raise

        if not self._safe_lock:
            return {'ok': True, 'reverted': False, 'reason': ''}
        if not (allow_reattach and self._auto_reattach):
            time.sleep(3)  # until then the router can still report the connection it had before

        # Only TP-Link reports 5G reliably without traffic, so the others are judged by the data connection
        require_nr = self._active_engine == 'tplink' and bool(self._locked_nr_list) and str(mode or '00').strip() in ('00', '08', '5G/4G', '5G Preferred', '5G Only')

        def _revert_fn(rev_hex, rev_mode, rev_nr):
            self._put_bands_back(rev_hex, rev_mode, rev_nr)

        with self._api_lock:
            verdict = verify_or_revert_band_lock(
                self._active_engine, self._client, snap,
                require_nr=require_nr, timeout=timeout, poll_interval=1.0, apply_fn=_revert_fn,
            )
        if not verdict['ok']:
            warn = (tr('Safe-Lock: no service on these bands, so the previous ones are back ({reason}).', reason=verdict['reason'])
                    if verdict['reverted'] else
                    tr('Safe-Lock: no service on these bands and the old ones could not be restored ({reason}).', reason=verdict['reason']))
            self._append_log(warn)
            if not silent:
                self._toast(warn, level='warn')
        return verdict

    def reattach_wan(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _work():
            if not self._perform_wan_reattach(silent=False):
                self._toast(tr('The router did not reconnect. See the log.'), level='error')
                return
            self._flush_windows_dns()
            self._pause(2.5)
            self._trigger_ca_burst()
            self._refresh_now()
            msg = tr('Reconnected to the tower and flushed the DNS cache.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Reconnecting...'), _work)

    def apply_band_preset(self, lte_hex, mode='00', nr_bands=None, preset_label=''):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        mask = str(lte_hex or '').strip()
        if not mask:
            return _err(tr('Unknown preset. Pick one from the list.'))
        mode_code = str(mode or '00').strip()
        resolved_nr = self._resolve_nr_bands_for_preset(mask, mode_code, explicit_nr=nr_bands, preset_label=preset_label)

        def _work():
            self._append_log(tr('Applying the preset...'))
            verdict = self._apply_band_with_safe_lock(mask, mode_code, resolved_nr, silent=False, allow_reattach=True)
            if verdict.get('ok', True):
                self._commit_lock()
            self._pause(2.2)
            self._trigger_ca_burst()
            self._refresh_now()
            if verdict.get('ok', True):
                msg = tr('Preset locked and CA refreshed.')
                self._append_log(msg)
                self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Locking bands...'), _work)

    def reset_bands(self):
        """Back to automatic: every band, 4G and 5G."""
        return self.apply_band_preset('AUTO', '00', nr_bands=[], preset_label='Auto')

    def restore_last_lock(self):
        last = self._lock_snapshot()['last']
        if not last:
            return _err(tr('No earlier lock is saved for this profile.'))
        return self.apply_band_preset(last['lte_hex'], last['mode'], nr_bands=last['nr_bands'])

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
            verdict = self._apply_band_with_safe_lock(lte_hex, mode_code, sel_5g, silent=False, allow_reattach=True)
            if verdict.get('ok', True):
                self._commit_lock()
            self._pause(2.2)
            self._trigger_ca_burst()
            self._refresh_now()
            if verdict.get('ok', True):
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
            current_isp = [b for b in bands if b.get('current_isp')]
            other_isp = [b for b in bands if not b.get('current_isp')]
            self._emit('operator_radar', {'target': tgt, 'current_isp': current_isp, 'other_carriers': other_isp})

        return self._start_exclusive_task(tr('Scanning {target} bands...', target=label), _work)

    # ------------------------------------------------------------------ band tests

    def _try_bands(self, lte_hex, nr_bands, timeout=12.0):
        """Switch to these bands for a test. False when there is no service on them."""
        self._check_cancel()
        self._apply_band_raw(lte_hex, '00', nr_bands, silent=True)
        require_nr = self._active_engine == 'tplink' and bool(nr_bands)
        with self._api_lock:
            state = self._client.wait_for_attach(require_nr=require_nr, timeout=timeout, poll_interval=1.0)
        self._check_cancel()
        return bool(state['connected'] and (not require_nr or state['nr_attached']))

    def _lock_winner(self, keep, lte_hex, nr_bands):
        """Lock the best result of a test for good. The old lock comes back if it has no service."""
        verdict = self._apply_band_with_safe_lock(lte_hex, '00', nr_bands)
        if verdict['ok']:
            keep.value = True
            self._commit_lock()
        return verdict['ok']

    def run_ca_test(self):
        if self._active_engine != 'tplink':
            msg = tr('The CA test only works with TP-Link routers for now.')
            self._append_log(msg)
            return _err(msg)

        def _work():
            self._append_log(tr('Starting the CA test: reading the bands your carrier offers...'))
            with self._api_lock:
                info = self._tplink_client.get_band_search_info()
            avail_4g = [str(b) for b in info.get('avail_4g') or info.get('sel_4g') or [] if str(b).isdigit()]
            sel_5g = info.get('sel_5g') or ['77', '78']
            if not avail_4g:
                self._append_log(tr('Could not find any available 4G bands. Try again.'))
                return
            self._append_log(tr('Available 4G bands: {bands_4g} | 5G: {bands_5g}',
                                bands_4g=', '.join('B' + b for b in avail_4g),
                                bands_5g=', '.join('n' + n for n in sel_5g)))
            nr_ints = [int(n) for n in sel_5g if str(n).isdigit()]
            with self._bands_restored() as keep:
                scored = []
                for idx, b in enumerate(avail_4g, 1):
                    self._append_log(tr('   Testing B{band}...', band=b))
                    self._progress(tr('Testing {band}...', band=f'B{b}'), round(idx / len(avail_4g), 2))
                    self._try_bands(f'{band_mask([b]):X}', nr_ints, timeout=10.0)
                    best_r = -999
                    for _ in range(3):
                        with self._api_lock:
                            cells = self._tplink_client.get_connected_cells()
                        best_r = max([best_r, *(parse_db_num(c.get('rsrp')) for c in cells if c['nt'] in (3, 7))])
                        if best_r > -999:
                            break
                        self._pause(1.2)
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
                if not self._lock_winner(keep, f'{band_mask(best4):X}', nr_ints):
                    return

                # The modem needs 6-7 s under load to wake 5G and refresh its counters, so read at the end of a 9 s load
                stop_load = threading.Event()
                load = threading.Thread(target=lambda: measure_download_mbps(
                    duration_sec=9.0, stop_check=lambda: self._stopping() or stop_load.is_set()), daemon=True)
                load.start()
                try:
                    self._pause(9.0)
                    sig = self._read_unified_signal()
                finally:
                    stop_load.set()
                    load.join(timeout=1.5)

                n4 = (1 if sig.get('lte_pcell') else 0) + len(sig.get('lte_scells') or [])
                n5 = (1 if sig.get('nr_pcell') else 0) + len(sig.get('nr_scells') or [])
                ca4 = tr('available ✓') if n4 >= 2 else tr('not available (the tower gives a single 4G carrier)')
                endc = tr('available ✓') if n5 >= 1 else tr('not available right now')
                summary = tr('4G dual CA: {ca4}  |  4G+5G: {endc}', ca4=ca4, endc=endc)
                self._append_log(tr('Result: active 4G cells={n4}, active 5G cells={n5}', n4=n4, n5=n5))
                if sig.get('rf_detail'):
                    self._append_log(sig['rf_detail'])
                self._append_log(summary)
                self._append_log(tr('Locked to: {bands}', bands=combo_name))
                self._emit('ca_test', {'summary': summary, 'combo': combo_name, 'n4': n4, 'n5': n5})
                self._publish_signal(sig)

        return self._start_exclusive_task(tr('Testing CA...'), _work)

    @staticmethod
    def _band_numbers(rows, letter):
        return sorted({int(r['band'][1:]) for r in rows if r['band'][:1].upper() == letter and r['band'][1:].isdigit()})

    @staticmethod
    def _optimizer_combos(bands_4g, bands_5g):
        """Sensible 4G anchors to try with the carrier's 5G bands, without repeats."""
        wanted = ([3], [1, 3], [1, 3, 40], [3, 28], bands_4g[:4])
        combos = []
        for combo in wanted:
            if combo and set(combo) <= set(bands_4g) and sorted(combo) not in combos:
                combos.append(sorted(combo))
        return [(combo, list(bands_5g)) for combo in combos]

    def run_smart_band_optimizer(self, profile='balanced'):
        """Scan 4G and 5G on the router, then measure the useful combinations and lock the best."""
        if self._active_engine != 'tplink' or self._tplink_client is None:
            return _err(tr('Native router band scan is only supported on TP-Link NX600 routers.'))

        def _work():
            self._append_log(tr('Smart optimizer: scanning the 4G and 5G bands...'))
            with self._bands_restored() as keep:
                scans = []
                for target in ('4g', '5g'):
                    self._check_cancel()
                    scans.append(self._tplink_client.scan_native_bands(target=target).get('bands') or [])
                rows_4g, rows_5g = scans
                own = [b for b in rows_4g + rows_5g if b.get('current_isp')]
                self._emit('operator_radar', {
                    'target': '4g+5g', 'current_isp': own,
                    'other_carriers': [b for b in rows_4g + rows_5g if not b.get('current_isp')],
                })
                combos = self._optimizer_combos(self._band_numbers(own, 'B') or [1, 3, 28],
                                                self._band_numbers(own, 'N') or [77, 78])
                rows = []
                for idx, (l4, l5) in enumerate(combos, 1):
                    label = ' + '.join([*(f'B{b}' for b in l4), *(f'n{n}' for n in l5)])
                    mask = f'{band_mask(l4):X}'
                    self._progress(f'{label} ({idx}/{len(combos)})', round(idx / len(combos), 2))
                    try:
                        if not self._try_bands(mask, l5):
                            self._append_log(tr('   [--] No signal on {band}', band=label))
                            continue
                        idle_p, idle_j = self._measure_ping('1.1.1.1', count=3)
                        dl = measure_download_mbps(duration_sec=5.5, stop_check=self._stopping)
                        ul = measure_upload_mbps(duration_sec=3.0, stop_check=self._stopping)
                    except AUTH_ERRORS:
                        raise
                    except Exception as exc:
                        self._append_log(tr('   Skipped {band}: {error}', band=label, error=exc))
                        continue
                    self._check_cancel()
                    rows.append({
                        'bands': label, 'mask': mask, 'nr_bands': l5, 'ping_ms': idle_p, 'jitter_ms': idle_j,
                        'mbps': dl['dl_mbps'], 'ul_mbps': ul['ul_mbps'], 'provider': dl['provider'],
                        'score': compute_composite_score(dl['dl_mbps'], ul['ul_mbps'], idle_p, idle_j, 0.0, profile=profile),
                    })
                    rows.sort(key=lambda r: r['score'], reverse=True)
                    self._emit('benchmark', {'kind': 'smart', 'rows': list(rows), 'done': False})
                self._finish_benchmark('smart', rows, keep, lambda best: tr(
                    'Smart optimizer locked {bands} ({down} / {up} Mbps)',
                    bands=best['bands'], down=best['mbps'], up=best['ul_mbps']))

        return self._start_exclusive_task(tr('Smart optimizer...'), _work)

    def _finish_benchmark(self, kind, rows, keep, describe):
        """Show the ranking and lock the first row."""
        self._emit('benchmark', {'kind': kind, 'rows': list(rows), 'done': True})
        if not rows:
            msg = tr('No band responded.')
            self._append_log(msg)
            self._toast(msg, level='warn')
            return
        best = rows[0]
        if self._lock_winner(keep, best['mask'], best['nr_bands']):
            msg = describe(best)
            self._append_log(msg)
            self._toast(msg, level='success')
        self._pause(2.5)
        self._refresh_now()

    # ------------------------------------------------------------------ tower scan & cell lock

    def scan_neighbors(self):
        """Instant zero-disruption neighbor cell read via Huawei device/nbrcellinfo."""
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine != 'huawei' or self._huawei_client is None:
            return _err(tr('The neighbour scan only works on Huawei and Brovi routers.'))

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
                box['err'] = error_text(e)
                self._append_log(tr('Error: {error}', error=e))

        self._spawn(_task)
        if self._sync_tasks:
            return _err(box['err']) if 'err' in box else _ok(box.get('data'))
        return _ok({'started': True})

    def _measure_ping_stats(self, host, count=4):
        """Return (avg_ms, jitter_ms, loss_pct) for a target IP."""
        return ping_stats(host, count)

    def _measure_ping(self, host, count=4):
        """Return (avg_ms, jitter_ms), both None when nothing came back."""
        return ping_stats(host, count)[:2]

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

    def scan_towers(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _work():
            self._append_log(tr('Starting the tower scan (distance and congestion per band)...'))
            found = []
            total = len(RADAR_SCAN_BANDS)
            with self._bands_restored():
                for idx, (band_label, band_number, band_hex) in enumerate(RADAR_SCAN_BANDS, 1):
                    self._check_cancel()
                    self._progress(tr('Testing {band}...', band=band_label), round(idx / total, 2))
                    self._append_log(tr('Testing {band}...', band=band_label))
                    try:
                        row = self._scan_one_band(band_label, band_number, band_hex)
                    except AUTH_ERRORS:
                        raise
                    except Exception as e:
                        self._append_log(tr('   Skipped {band}: {error}', band=band_label, error=e))
                        continue
                    if row is None:
                        self._append_log(tr('   [--] No signal on {band}', band=band_label))
                        continue
                    found.append(row)
                    found.sort(key=lambda x: x['score'], reverse=True)
                    self._emit('tower_scan', {'rows': list(found), 'done': False})

            if found:
                best_names = ' + '.join(f"B{t['b_num']}" for t in found[:3])
                summary = tr('Best bands: {bands} (best PCI: {pci})', bands=best_names, pci=found[0]['pci'])
                self._append_log(tr('Result: {summary}', summary=summary))
            else:
                summary = tr('No band responded.')
                self._append_log(summary)
            self._emit('tower_scan', {'rows': found, 'summary': summary, 'done': True})
            self._pause(2.5)
            self._refresh_now()

        return self._start_exclusive_task(tr('Scanning towers...'), _work)

    def _scan_one_band(self, band_label, band_number, band_hex):
        self._apply_band_raw(band_hex, '00', silent=True, allow_reattach=False)
        best = None
        for _ in range(4):
            self._pause(1.5)
            try:
                s = self._read_unified_signal()
            except AUTH_ERRORS:
                raise
            except Exception:
                continue  # the router is busy while it changes bands
            # Until it lets go of the old band the reading belongs to that one
            if parse_db_num(s['rsrp_str']) > -140 and s['primary_b'] in ('', band_number):
                best = s
                break
        if best is None:
            return None
        ping_ms, _ = self._measure_ping('1.1.1.1', count=2)
        rsrp = parse_db_num(best['rsrp_str'])
        rsrq = parse_db_num(best['rsrq_str'])
        sinr = parse_db_num(best['sinr_str'])
        dist, cong, _, level = describe_tower(rsrp, rsrq, sinr, connected=True)
        penalty = {'high': 15, 'medium': 5}.get(level, 0)
        return {
            'band': band_label,
            'b_num': band_number,
            'score': round(rsrp + (sinr if sinr > -90 else 0) * 1.2 - penalty, 1),
            'rsrp': best['rsrp_str'],
            'rsrq': best['rsrq_str'],
            'sinr': best['sinr_str'],
            'pci': best['pci'],
            'earfcn': best['earfcn'],
            'ping_ms': ping_ms,
            'distance': dist,
            'congestion': cong,
            'level': level or 'low',
        }

    def apply_cell_lock(self, pci='', earfcn='', enable=True):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('Cell lock is disabled on TP-Link NX600 firmware (INCLUDE_LTE_CELL_LOCK=0) and is not supported.')
            self._append_log(msg)
            return _err(msg)
        p_str = plain_digits(pci)
        e_str = plain_digits(earfcn)
        if enable and not (p_str.isdecimal() and e_str.isdecimal()):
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
                self._refresh_now()
            except Exception as e:
                err_msg = tr('Cell lock error: {error}', error=e)
                self._append_log(err_msg)
                self._toast(err_msg, level='error')
                # The refusal may have taught us that this firmware does not allow it at all
                self._emit('connection', self._connection_snapshot())

        self._spawn(_task)
        return _ok({'started': True})

    # ------------------------------------------------------------------ speed & optimizer

    def _measure_download_mbps(self, duration_sec=8.0):
        res = measure_download_mbps(
            duration_sec=duration_sec,
            on_progress=lambda mbps, prog: self._emit('speed', {'mbps': mbps, 'progress': prog, 'done': False}),
            stop_check=self._stopping,
        )
        if res.get('blocked_providers'):
            self._append_log(tr('These test servers refused: {names}. Used {used}.',
                                names=', '.join(res['blocked_providers']), used=res['provider']))
        self._check_cancel()
        return res['dl_mbps'], res['provider']

    def _measure_upload_mbps(self, duration_sec=3.5):
        res = measure_upload_mbps(
            duration_sec=duration_sec,
            on_progress=lambda mbps, prog: self._emit('speed', {'ul_mbps': mbps, 'phase': 'upload', 'progress': prog, 'done': False}),
            stop_check=self._stopping,
        )
        self._check_cancel()
        return res['ul_mbps']

    def _keep_speedtest(self, result):
        """Show a finished speed test and add it to the history."""
        self._emit('speed', {**result, 'progress': 1.0, 'done': True})
        self._db.add_speedtest(self._active_profile_name, result['mbps'], result['ul_mbps'], result.get('idle_ping'),
                               result.get('jitter'), result.get('loaded_ping'),
                               (self._last_signal or {}).get('band_disp', ''), result.get('provider', ''))

    def run_speedtest(self, server_label=None):
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Running an 8-second multi-stream speed test...'))
            idle_p, idle_j = self._measure_ping(target_ip, count=4)
            self._emit('speed', {'mbps': 0.0, 'progress': 0.05, 'idle_ping': idle_p, 'jitter': idle_j, 'done': False})

            ookla = run_ookla_cli_speedtest()
            self._check_cancel()
            if ookla:
                self._keep_speedtest({
                    'mbps': ookla['dl_mbps'], 'ul_mbps': ookla['ul_mbps'], 'idle_ping': ookla['idle_ping'],
                    'jitter': ookla['jitter'], 'loaded_ping': ookla['loaded_dl_ping'],
                    'loaded_ul_ping': ookla['loaded_ul_ping'], 'loss_pct': ookla['loss_pct'],
                    'provider': ookla['provider'],
                })
                self._append_log(f"Ookla: DL {ookla['dl_mbps']} Mbps | UL {ookla['ul_mbps']} Mbps | "
                                 f"Ping {ookla['idle_ping']}ms | Loss {ookla['loss_pct']}%")
                return

            with LoadedPing(target_ip) as down_ping:
                mbps, provider = self._measure_download_mbps(duration_sec=8.0)
            with LoadedPing(target_ip) as up_ping:
                ul_mbps = self._measure_upload_mbps()
            self._keep_speedtest({
                'mbps': mbps, 'ul_mbps': ul_mbps, 'idle_ping': idle_p, 'jitter': idle_j,
                'loaded_ping': down_ping.average, 'loaded_ul_ping': up_ping.average, 'provider': provider,
            })
            self._append_log(tr('Speed test result: {mbps} Mbps | Ping: {ping} ms', mbps=mbps, ping=_shown(idle_p))
                             + f' | UL: {ul_mbps} Mbps ({provider})')

        return self._start_exclusive_task(tr('Running speed test...'), _work)

    def run_bufferbloat(self, server_label=None):
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _work():
            self._append_log(tr('Testing ping under load...'))
            idle_p, idle_j = self._measure_ping(target_ip, count=6)
            if idle_p is None:
                raise RuntimeError(tr('The ping server did not answer. Pick another one.'))
            with LoadedPing(target_ip) as down_ping:
                dl_mbps, provider = self._measure_download_mbps(duration_sec=6.5)
            with LoadedPing(target_ip) as up_ping:
                ul_mbps = self._measure_upload_mbps()

            loaded_p = max(p for p in (down_ping.average, up_ping.average, idle_p) if p is not None)
            delta = round(max(0.0, loaded_p - idle_p), 1)
            letter, level, grade_text = grade_bufferbloat(delta)
            self._keep_speedtest({
                'mbps': dl_mbps, 'ul_mbps': ul_mbps, 'idle_ping': idle_p, 'jitter': idle_j,
                'loaded_ping': down_ping.average, 'loaded_ul_ping': up_ping.average, 'delta_ms': delta,
                'grade': grade_text, 'grade_letter': letter, 'grade_level': level, 'provider': provider,
            })
            self._append_log(tr('Load test result: {mbps} Mbps | Idle: {idle}ms | Load: {loaded}ms — {grade}',
                                mbps=dl_mbps, idle=idle_p, loaded=loaded_p, grade=grade_text))

        return self._start_exclusive_task(tr('Testing bufferbloat...'), _work)

    def _benchmark_presets(self, kind, measure, start_text, step_text, describe, best_first):
        """Try every preset, measure it, and lock the winner. measure() returns the row fields, or None to skip."""
        def _work():
            self._append_log(start_text)
            presets = [(b, m) for b, m, _ in BAND_PRESETS if m != 'AUTO']
            rows = []
            with self._bands_restored() as keep:
                for idx, (bands, mask) in enumerate(presets, 1):
                    label = tr(step_text, band=bands)
                    self._progress(label, round(idx / len(presets), 2))
                    self._append_log(label)
                    try:
                        nr_list = self._resolve_nr_bands_for_preset(mask, '00', preset_label=bands)
                        fields = measure() if self._try_bands(mask, nr_list) else None
                    except AUTH_ERRORS:
                        raise
                    except Exception as e:
                        self._append_log(tr('   Skipped {band}: {error}', band=bands, error=e))
                        continue
                    if fields is None:
                        self._append_log(tr('   [--] No signal on {band}', band=bands))
                        continue
                    rows.append({'bands': bands, 'mask': mask, 'nr_bands': nr_list, 'ping_ms': None, 'jitter_ms': None,
                                 'mbps': None, 'ul_mbps': None, **fields})
                    rows.sort(key=lambda r: r['score'], reverse=best_first)
                    self._emit('benchmark', {'kind': kind, 'rows': list(rows), 'done': False})
                self._finish_benchmark(kind, rows, keep, describe)

        return _work

    def run_ping_benchmark(self, server_label=None):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _measure():
            avg_p, jitter = self._measure_ping(target_ip, count=5)
            if avg_p is None:
                return None
            self._append_log(f'   --> Ping: {avg_p} ms | Jitter: {jitter} ms')
            return {'ping_ms': avg_p, 'jitter_ms': jitter, 'score': round(avg_p + jitter * 1.5, 1)}

        return self._start_exclusive_task(tr('Benchmarking ping...'), self._benchmark_presets(
            'ping', _measure, tr('Searching for the most stable band for gaming...'), tr_noop('Testing {band}...'),
            lambda best: tr('Locked the best gaming band: {band} (ping {ping}ms)', band=best['bands'], ping=best['ping_ms']),
            best_first=False))

    def run_speed_benchmark(self, profile='balanced', server_label=None):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        target_ip = PING_SERVERS.get(server_label or self._ping_server_label, '1.1.1.1')

        def _measure():
            with LoadedPing(target_ip) as loaded:
                mbps, provider = self._measure_download_mbps(duration_sec=6.0)
            ul_mbps = self._measure_upload_mbps()
            if not mbps and not ul_mbps:
                return None
            score = compute_composite_score(mbps, ul_mbps, loaded.average, profile=profile)
            self._append_log(f'   --> DL: {mbps} Mbps | UL: {ul_mbps} Mbps | Ping: {_shown(loaded.average)}ms | {score} ({provider})')
            return {'ping_ms': loaded.average, 'mbps': mbps, 'ul_mbps': ul_mbps, 'provider': provider, 'score': score}

        return self._start_exclusive_task(tr('Benchmarking speed...'), self._benchmark_presets(
            'speed', _measure, tr('Searching for the fastest band for downloads...'), tr_noop('Testing speed on {band}...'),
            lambda best: tr('Locked the fastest band: {band} ({mbps} Mbps)', band=best['bands'], mbps=best['mbps']),
            best_first=True))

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
                self._check_cancel()
                avg_p, jitter = self._measure_ping(target_ip, count=4)
                self._progress(tr('Hunting gateway...'), round(attempt / attempts, 2))
                self._append_log(tr('   Attempt {n}/{total}, ping: {ping}ms | jitter: {jitter}ms',
                                    n=attempt, total=attempts, ping=_shown(avg_p), jitter=_shown(jitter)))
                if avg_p is not None and avg_p <= goal:
                    msg = tr('Found a good gateway, ping: {ping}ms', ping=avg_p)
                    self._append_log(msg)
                    self._toast(msg, level='success')
                    break
                if attempt < attempts:
                    self._perform_wan_reattach(silent=True)
                    self._flush_windows_dns()
                    self._pause(4.5)
            else:
                msg = tr('No route reached {goal} ms after {total} tries.', goal=round(goal), total=attempts)
                self._append_log(msg)
                self._toast(msg, level='warn')
            self._refresh_now()

        return self._start_exclusive_task(tr('Hunting gateway...'), _work)

    # ------------------------------------------------------------------ guards & antenna

    def _guard_state(self):
        return {**{name: getattr(self, f'_{name}') for name in GUARD_DEFAULTS},
                'ping_limit_ms': self._ping_limit_ms, 'ping_server_label': self._ping_server_label}

    def set_watchdog(self, name, enabled, value=None):
        key = str(name or '').strip()
        flag = bool(enabled)
        if key in ('ping_guard', 'ping_limit_ms') and value is not None:
            try:
                self._ping_limit_ms = min(10_000.0, max(20.0, float(value)))
            except (TypeError, ValueError):
                return _err(tr('Enter the ping limit in milliseconds.'))
        if key in GUARD_DEFAULTS:
            setattr(self, f'_{key}', flag)
        elif key == 'ping_server_label' and value in PING_SERVERS:
            self._ping_server_label = str(value)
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
            if self._active_model:
                self._save_pin_settings(auto_pin=flag)
        elif key != 'ping_limit_ms':
            return _err(f'Unknown watchdog: {key}')
        self._save_setting('guards', self._guard_state())
        self._emit_watchdogs()
        return _ok({'name': key, 'enabled': flag, 'ping_limit_ms': self._ping_limit_ms})

    def _apply_antenna(self, key):
        if self._active_engine == 'zte':
            key = {'internal': '0', 'external': '1', 'auto': '2', 'mix': '3'}.get(key, key)
        with self._api_lock:
            self._client.set_antenna_mode(key)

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
                self._apply_antenna(ant_key)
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
            self._alignment_run = run = object()
            self._peak_rsrp = -140
            self._peak_sinr = -30
            self._base_rsrp = None
            self._base_sinr = None
            threading.Thread(target=self._alignment_worker, args=(run,), daemon=True).start()
        return _ok({'active': self._alignment_active, 'sound': self._alignment_sound})

    def _alignment_worker(self, run=None):
        while self._alignment_run is run and self._alignment_active and self._active_engine and not self._closed:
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
            except AUTH_ERRORS as e:
                self._login_refused(e)
            except Exception:
                pass
            time.sleep(1.0)
        if self._alignment_run is not run:
            return  # switched off and on again: a newer reader has taken over
        self._alignment_active = False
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
                self._toast(error_text(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def apply_windows_dns(self, dns1=None, dns2=None):
        def _task():
            applied = win_apply_windows_dns(dns1, dns2, self._active_ip)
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

    # ------------------------------------------------------------------ P1/P2 Pro features

    def run_antenna_benchmark(self, profile='balanced'):
        """Symmetric A/B antenna benchmark (DL + UL + Loaded Ping + 5G RSRP/SINR)."""
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        modes = ['internal', 'external'] if self._active_engine == 'tplink' else ['auto', 'internal', 'external']

        def _work():
            self._append_log(tr('Comparing the antennas...'))
            rows = []
            before = self._current_antenna()
            chosen = before
            try:
                for idx, m in enumerate(modes, 1):
                    self._check_cancel()
                    self._progress(f'{m} ({idx}/{len(modes)})', round(idx / len(modes), 2))
                    try:
                        self._apply_antenna(m)
                        self._pause(3.5)
                        sig = self._read_unified_signal()
                        idle_p, idle_j = self._measure_ping('1.1.1.1', count=3)
                        dl = measure_download_mbps(duration_sec=5.5, stop_check=self._stopping)['dl_mbps']
                        ul = measure_upload_mbps(duration_sec=3.5, stop_check=self._stopping)['ul_mbps']
                    except AUTH_ERRORS:
                        raise
                    except Exception as exc:
                        self._append_log(tr('   Skipped {band}: {error}', band=m, error=exc))
                        continue
                    self._check_cancel()
                    rows.append({
                        'mode': m, 'dl_mbps': dl, 'ul_mbps': ul, 'ping_ms': idle_p,
                        'rsrp_5g': sig.get('rsrp_5g', '--'), 'sinr_5g': sig.get('sinr_5g', '--'),
                        'score': compute_composite_score(dl, ul, idle_p, idle_j, 0.0, profile=profile),
                    })
                    rows.sort(key=lambda r: r['score'], reverse=True)
                    self._emit('antenna_bench', {'rows': list(rows), 'done': False})
                if rows:
                    chosen = rows[0]['mode']
            finally:
                if chosen:
                    self._apply_antenna(chosen)
            self._emit('antenna_bench', {'rows': rows, 'done': True})
            if rows:
                best = rows[0]
                self._toast(tr('Best antenna: {mode} ({down} / {up} Mbps). It is selected now.',
                               mode=best['mode'], down=best['dl_mbps'], up=best['ul_mbps']), level='success')

        return self._start_exclusive_task(tr('Comparing the antennas...'), _work)

    def _current_antenna(self):
        """Antenna in use, or None when the router does not say."""
        try:
            with self._api_lock:
                return self._client.get_antenna_mode()
        except Exception:
            return None

    def detect_nat_cgnat(self):
        """Run pure-UDP multi-server STUN probe to detect Symmetric ISP CGNAT vs Cone NAT."""
        def _task():
            res = detect_stun_nat()
            self._emit('nat_cgnat', res)
            self._append_log(f"[STUN NAT] {res.get('nat_type')} | IP: {res.get('public_ip_masked')} | Ports: {res.get('ports')}")

        self._spawn(_task)
        return _ok({'started': True})

    def get_fullcone_nat(self):
        if self._active_engine != 'tplink' or self._tplink_client is None:
            return _err(tr('Only TP-Link NX200 and NX600 routers have this setting.'))
        try:
            with self._api_lock:
                data = self._tplink_client.get_fullcone_nat()
            return _ok(data)
        except Exception as e:
            return _err(error_text(e))

    def set_fullcone_nat(self, enable=True):
        if self._active_engine != 'tplink' or self._tplink_client is None:
            return _err(tr('Only TP-Link NX200 and NX600 routers have this setting.'))
        try:
            with self._api_lock:
                data = self._tplink_client.set_fullcone_nat(bool(enable))
            msg = tr('Full-Cone NAT is on.') if data.get('enabled') else tr('Full-Cone NAT is off.')
            self._append_log(msg)
            self._toast(msg, level='success')
            return _ok(data)
        except Exception as e:
            self._append_log(tr('Error: {error}', error=e))
            return _err(error_text(e))

    def run_dns_benchmark(self):
        def _task():
            rows = run_dns_benchmark(router_ip=self._active_ip or '192.168.1.1')
            self._emit('dns_bench', {'rows': rows})
            if rows and rows[0].get('avg_ms') is not None:
                self._append_log(f"[DNS Bench] Fastest: {rows[0]['name']} ({rows[0]['ip']}) -> {rows[0]['avg_ms']}ms")

        self._spawn(_task)
        return _ok({'started': True})

    def run_ipv4_vs_ipv6(self):
        def _work():
            res = run_ipv4_vs_ipv6_check()
            self._emit('ipv4_ipv6', res)
            self._append_log(
                f"[IPv4 vs IPv6] Colo={res['colo']} | v4={res['ipv4_mbps']}Mbps ({res['ipv4_ping_ms']}ms) | "
                f"v6={res['ipv6_mbps']}Mbps ({res['ipv6_ping_ms']}ms)"
            )

        return self._start_exclusive_task(tr('Comparing IPv4 and IPv6...'), _work)

    def run_mtu_probe(self, host='1.1.1.1'):
        def _task():
            res = probe_path_mtu(host=host)
            self._emit('mtu_probe', res)
            self._append_log(f"[MTU Probe] Effective Path MTU to {res['host']}: {res['mtu'] or 'Unknown'}")

        self._spawn(_task)
        return _ok({'started': True})

    def get_wifi_5ghz_health(self):
        if self._active_engine != 'tplink' or self._tplink_client is None:
            return _err(tr('Only TP-Link NX200 and NX600 routers have this setting.'))

        def _task():
            try:
                with self._api_lock:
                    data = self._tplink_client.get_wifi_5ghz_health()
                self._emit('wifi_5ghz', data)
            except Exception as e:
                self._append_log(tr('Error: {error}', error=e))

        self._spawn(_task)
        return _ok({'started': True})

    def set_wifi_5ghz_settings(self, ofdma=None, bandwidth=None, channel=None):
        if self._active_engine != 'tplink' or self._tplink_client is None:
            return _err(tr('Only TP-Link NX200 and NX600 routers have this setting.'))

        def _task():
            try:
                with self._api_lock:
                    data = self._tplink_client.set_wifi_5ghz_settings(ofdma=ofdma, bandwidth=bandwidth, channel=channel)
                self._emit('wifi_5ghz', data)
                self._toast(tr('5 GHz Wi-Fi settings saved.'), level='success')
            except Exception as e:
                self._append_log(tr('Error: {error}', error=e))
                self._toast(error_text(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def set_pro_ssh_enabled(self, enabled):
        flag = bool(enabled)
        self._pro_ssh_enabled = flag
        self._settings['pro_ssh_enabled'] = flag
        self._save_settings()
        return _ok({'pro_ssh_enabled': flag})

    def run_ssh_hardware_health(self, host='', username='admin', password='', port=22):
        if not self._pro_ssh_enabled:
            return _err(tr('Turn on Pro mode (read-only SSH) first.'))
        target_host = str(host or self._active_ip or '').strip()

        def _task():
            try:
                data = read_ssh_hardware_health(target_host, username=username, password=password, port=port)
                self._emit('ssh_health', data)
                self._append_log(f"[SSH Health] MaxTemp={data.get('max_c')}°C | CPU={data.get('cpu_pct')}% | {data.get('verdict')}")
            except Exception as e:
                self._emit('ssh_health', {'error': error_text(e)})
                self._append_log(f'[SSH Health] {e}')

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
                # pin_status only says whether a PIN is set, modem_main_state whether the SIM waits for one
                return str(st.get('modem_main_state') or '?'), st.get('pinnumber', '?'), st.get('puknumber', '?')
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
        # A third wrong PIN blocks the SIM, so only the first of the three tries is ever used here
        if not str(info[1]).isdigit() or int(info[1]) < 3:
            self._append_log(tr('The SIM is locked, but fewer than 3 PIN tries are left. Enter it yourself.'))
            return
        self._append_log(tr('The SIM is locked. Unlocking it with the saved PIN...'))
        try:
            if self._send_pin(self._saved_sim_pin):
                self._append_log(tr('PIN accepted. Updating the status...'))
                return
            reason = tr('PIN rejected. Check the code and how many tries are left.')
        except Exception as e:
            reason = error_text(e)
        # Do not spend another try on the next reconnect
        self._auto_pin = False
        self._save_pin_settings(auto_pin=False)
        self._emit_watchdogs()
        self._notify(tr('Auto unlock failed: {error}', error=reason), 'error')

    def _send_pin(self, code):
        with self._api_lock:
            result = self._client.enter_pin(code)
        return bool(result.get('ok') if isinstance(result, dict) else result)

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
        code = plain_digits(pin)
        if not code.isdecimal() or not 4 <= len(code) <= 8:
            return _err(tr('Enter a valid PIN (4 to 8 digits).'))

        def _task():
            try:
                if self._send_pin(code):
                    self._saved_sim_pin = code
                    self._append_log(tr('PIN accepted. Updating the status...'))
                    if self._auto_pin:
                        try:
                            if self._active_engine == 'huawei':
                                with self._api_lock:
                                    self._huawei_client.save_pin()
                            else:
                                self._zte_client.set_pin_autosave(code, enable=True)
                            self._save_pin_settings(sim_pin=code)
                        except Exception as e:
                            self._append_log(tr('Could not save the PIN in the router: {error}', error=e))
                else:
                    self._append_log(tr('PIN rejected. Check the code and how many tries are left.'))
                time.sleep(2)
                self.refresh_sim_status()
                self.refresh_signal()
            except Exception as e:
                self._append_log(tr('PIN error: {error}', error=e))
                self._toast(error_text(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def enter_puk(self, puk, new_pin):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))
        if self._active_engine == 'tplink':
            msg = tr('SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).')
            self._append_log(msg)
            return _err(msg)
        puk_s = plain_digits(puk)
        pin_s = plain_digits(new_pin)
        if not puk_s.isdecimal() or len(puk_s) != 8:
            return _err(tr('The PUK must be 8 digits.'))
        if not pin_s.isdecimal() or not 4 <= len(pin_s) <= 8:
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
                    self._save_pin_settings(sim_pin=pin_s)
                    self._append_log(tr('SIM unlocked with the PUK and the new PIN is set.'))
                else:
                    self._append_log(tr('PUK rejected. Careful: tries are limited and the SIM can be blocked for good.'))
                time.sleep(2)
                self.refresh_sim_status()
                self.refresh_signal()
            except Exception as e:
                self._append_log(tr('PUK error: {error}', error=e))
                self._toast(error_text(e), level='error')

        self._spawn(_task)
        return _ok({'started': True})

    def fetch_sms(self):
        if not self._active_engine:
            return _err(tr('Connect to the router first.'))

        def _task():
            try:
                with self._api_lock:
                    msgs = self._client.get_sms_list()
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
        to_str = plain_digits(phone)
        msg_str = str(body or '').strip()
        if not to_str or not msg_str:
            return _err(tr('Type a phone number and a message.'))

        def _task():
            try:
                with self._api_lock:
                    self._client.send_sms(to_str, msg_str)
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
                s = self._refresh_now()
                r4 = parse_db_num(s['rsrp_str'])
                rq4 = parse_db_num(s['rsrq_str'])
                sn4 = parse_db_num(s['sinr_str'])
                ping_ms, jitter_ms = self._measure_ping('1.1.1.1', count=4)
                distance, congestion, _, _ = describe_tower(r4, rq4, sn4, connected=True)
                lines = [
                    tr('Tower check: {distance} — {congestion}', distance=distance, congestion=congestion),
                    f"RSRP: {s['rsrp_str']} | SINR: {s['sinr_str']} | RSRQ: {s['rsrq_str']} | Ping: {_shown(ping_ms)}ms",
                    '─' * 48,
                ]
                iqos_active = False
                if self._active_engine == 'tplink' and self._tplink_client is not None:
                    try:
                        with self._api_lock:
                            iqos_info = self._tplink_client.get_iqos_status() or {}
                        iqos_active = bool(iqos_info.get('enabled'))
                    except Exception:
                        iqos_active = False

                if iqos_active:
                    lines.append(tr("Diagnosis: the router's own QoS (DEV2_IQOS) is on. It limits the upload and raises the ping under load."))
                    lines.append(tr('Suggested fix: turn that QoS off.'))
                    self._advisor_action = ('disable_iqos', '')
                elif mode_type == 'slow_speed' or (rq4 != -999 and rq4 <= -13) or (sn4 != -999 and sn4 <= 3):
                    lines.append(tr("Diagnosis: the cell you're on is crowded, which is why speed is low even though the signal is strong."))
                    lines.append(tr('Suggested fix: switch to the high-speed 3-band preset and reconnect to the tower.'))
                    self._advisor_action = ('lock_preset', '8000000005')
                elif mode_type == 'high_ping' or ping_ms is None or ping_ms > 75 or jitter_ms > 12:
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
            if action == 'disable_iqos' and self._active_engine == 'tplink' and self._tplink_client is not None:
                with self._api_lock:
                    self._tplink_client.disable_iqos()
            else:
                nr_list = self._resolve_nr_bands_for_preset(hex_target, '00')
                if self._apply_band_with_safe_lock(hex_target, '00', nr_list)['ok']:
                    self._commit_lock()
                if action == 'gaming_stabilize':
                    self.set_watchdog('ping_guard', True)
            self._pause(2.5)
            self._trigger_ca_burst()
            self._refresh_now()
            msg = tr('Suggested fix applied and the connection refreshed.')
            self._append_log(msg)
            self._toast(msg, level='success')

        return self._start_exclusive_task(tr('Applying fix...'), _work)
