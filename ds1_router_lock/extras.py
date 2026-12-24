"""Smaller features that sit next to the locks: devices, USSD, messages, backup, updates and the
desktop integration (tray, startup, notifications, mini window). Mixed into MawjaAPI."""

import json
import os
import re
import webbrowser

import requests

from . import __version__, desktop
from .constants import APP_NAME, REPO_URL, ROUTER_MODELS
from .i18n import error_text, tr
from .monitoring import _done, _failed

DESKTOP_OPTIONS = ('notify', 'tray', 'close_to_tray', 'start_with_windows', 'auto_connect', 'check_updates')
DESKTOP_DEFAULTS = {'notify': True, 'tray': True, 'check_updates': True}
# What a backup may bring back. Everything else in the file is ignored.
BACKUP_SETTINGS = ('language', 'custom_presets', 'guards', 'schedule', 'live_interval', 'quota_gb', 'quota_day',
                   *(o for o in DESKTOP_OPTIONS if o != 'start_with_windows'))


def version_tuple(text):
    return tuple(int(n) for n in re.findall(r'\d+', str(text))[:3])


class ExtrasMixin:
    # ---------------------------------------------------------------- router extras

    def _router_job(self, event, work, failure):
        """Run one router call in the background and push its result as an event."""
        if not self._active_engine:
            return _failed(tr('Connect to the router first.'))

        def _task():
            try:
                with self._api_lock:
                    payload = work(self._client)
                self._emit(event, payload)
            except Exception as e:
                message = failure(e)
                self._append_log(message)
                self._emit(event, {'error': message})

        self._spawn(_task)
        return _done({'started': True})

    def list_devices(self):
        return self._router_job('devices', lambda c: {'rows': c.get_devices()},
                                lambda e: tr('Could not read the connected devices: {error}', error=e))

    def send_ussd(self, code):
        text = str(code or '').strip()
        if self._active_engine and self._active_engine != 'huawei':
            return _failed(tr('USSD codes only work on Huawei and Brovi routers.'))
        if not re.fullmatch(r'[*#0-9]{2,40}', text):
            return _failed(tr('Enter a USSD code such as *166#.'))
        return self._router_job('ussd', lambda c: {'code': text, 'reply': c.send_ussd(text)},
                                lambda e: tr('The USSD code failed: {error}', error=e))

    def delete_sms(self, sms_id):
        return self._sms_change('delete_sms', sms_id)

    def mark_sms_read(self, sms_id):
        return self._sms_change('mark_sms_read', sms_id)

    def _sms_change(self, method, sms_id):
        if not str(sms_id or '').strip():
            return _failed(tr('That message is no longer on the router.'))

        def work(client):
            if hasattr(client, method):
                getattr(client, method)(sms_id)
            return {'messages': client.get_sms_list()}

        return self._router_job('sms_list', work, lambda e: tr('Could not change the message: {error}', error=e))

    def open_cell_map(self):
        """CellMapper at the current network, so the tower can be found by its eNodeB number."""
        plmn = str((self._last_signal or {}).get('plmn') or '')
        query = f'?MCC={plmn[:3]}&MNC={int(plmn[3:])}&type=LTE' if re.fullmatch(r'\d{5,6}', plmn) else ''
        webbrowser.open('https://www.cellmapper.net/map' + query)
        return _done({'opened': True})

    # ---------------------------------------------------------------- backup

    def _dialog(self, kind, **kwargs):
        with self._window_lock:
            window = self._window
        if window is None:
            return None
        picked = window.create_file_dialog(kind, **kwargs)
        return (picked if isinstance(picked, str) else picked[0]) if picked else None

    def _ask_save_path(self, name, file_type):
        import webview
        return self._dialog(webview.FileDialog.SAVE, save_filename=name, file_types=(file_type,))

    def export_backup(self):
        path = self._ask_save_path('mawja-backup.json', 'JSON (*.json)')
        if not path:
            return _done({'saved': False})
        data = {
            'app': APP_NAME, 'version': __version__,
            'settings': {k: self._settings[k] for k in BACKUP_SETTINGS if k in self._settings},
            # Passwords and PINs stay out: they are encrypted for this Windows user and the file may be shared
            'profiles': {n: {'model': p.get('model', ''), 'ip': p.get('ip', '')} for n, p in self._profiles.items()},
        }
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError as e:
            return _failed(tr('Could not write the file: {error}', error=e))
        return _done({'saved': True, 'path': path})

    def import_backup(self):
        import webview
        path = self._dialog(webview.FileDialog.OPEN, file_types=('JSON (*.json)',))
        if not path:
            return _done({'loaded': False})
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict) or data.get('app') != APP_NAME:
                raise ValueError
            self._apply_backup(data)
        except (OSError, ValueError, TypeError, AttributeError):
            return _failed(tr('This is not a Mawja backup file.'))
        return _done({'loaded': True})

    def _apply_backup(self, data):
        incoming = dict(data.get('settings') or {})
        profiles = data.get('profiles') or {}
        # Checked first, so that a damaged file changes nothing
        if not (isinstance(profiles, dict) and all(isinstance(p, dict) for p in profiles.values())
                and isinstance(incoming.get('guards') or {}, dict) and isinstance(incoming.get('custom_presets') or [], list)):
            raise ValueError
        if 'schedule' in incoming:
            schedule = self.save_schedule(incoming.pop('schedule'))
            if not schedule['ok']:
                raise ValueError(schedule['error'])
        presets = [p for p in incoming.pop('custom_presets', None) or [] if isinstance(p, dict)]
        for p in presets:
            self.save_custom_preset(p.get('name'), p.get('bands_4g'), p.get('bands_5g'), p.get('mode', '00'))
        for name, on in (incoming.pop('guards', None) or {}).items():
            self.set_watchdog(name, bool(on) if isinstance(on, bool) else True, None if isinstance(on, bool) else on)
        if 'quota_gb' in incoming:
            self.set_quota(incoming.pop('quota_gb'), incoming.pop('quota_day', 1))
        if 'live_interval' in incoming:
            self.set_live_interval(incoming.pop('live_interval'))
        if 'language' in incoming:
            self.set_language(incoming.pop('language'))
        for name in DESKTOP_OPTIONS:
            if name in incoming and name != 'start_with_windows':
                self.set_desktop_option(name, incoming[name])
        for name, p in profiles.items():
            if p.get('model') in ROUTER_MODELS:
                kept, address = self._profiles.get(name, {}), str(p.get('ip') or '')
                # Someone else may have made the file: a saved password must not follow it to another address
                if (kept.get('model'), kept.get('ip')) != (p['model'], address):
                    kept = {}
                self._profiles[name] = {**kept, 'model': p['model'], 'ip': address}
        self._save_profiles()

    # ---------------------------------------------------------------- updates

    def check_update(self):
        def _task():
            try:
                r = requests.get(REPO_URL.replace('github.com', 'api.github.com/repos') + '/releases/latest',
                                 headers={'User-Agent': APP_NAME, 'Accept': 'application/vnd.github+json'}, timeout=8)
                r.raise_for_status()
                latest = str(r.json().get('tag_name') or '')
            except (requests.RequestException, ValueError) as e:
                self._emit('update', {'error': error_text(e)})
                return
            self._emit('update', {'latest': latest.lstrip('v'), 'newer': version_tuple(latest) > version_tuple(__version__),
                                  'url': f'{REPO_URL}/releases/latest'})

        self._spawn(_task)
        return _done({'started': True})

    # ---------------------------------------------------------------- desktop

    def _desktop_options(self):
        return {name: bool(self._settings.get(name, DESKTOP_DEFAULTS.get(name, False))) for name in DESKTOP_OPTIONS}

    def set_desktop_option(self, name, enabled):
        if name not in DESKTOP_OPTIONS:
            return _failed(f'Unknown option: {name}')
        if name == 'start_with_windows' and not desktop.set_autostart(bool(enabled)):
            return _failed(tr('Windows did not allow changing the startup list.'))
        self._save_setting(name, bool(enabled))
        if name in ('tray', 'close_to_tray') and self._tray:
            options = self._desktop_options()
            self._tray.set_visible(options['tray'] or options['close_to_tray'])
        return _done(self._desktop_options())

    def _auto_connect(self):
        """Runs once when the window is up."""
        profile = self._profiles.get(self._active_profile_name) or {}
        if self._desktop_options()['auto_connect'] and profile.get('password'):
            # Right after Windows starts the network may not be up yet
            self._connect(profile['model'], profile['ip'], profile['password'], self._active_profile_name, keep_trying=True)

    def _notify(self, message, level='info'):
        """Log and toast. Goes to the notification area as well when the window is out of sight."""
        self._append_log(message)
        self._toast(message, level=level)
        if self._tray and self._window_hidden and self._desktop_options()['notify']:
            self._tray.balloon(APP_NAME, message)

    def open_mini_window(self):
        """Small always-on-top window with the live numbers."""
        import webview
        with self._window_lock:
            main, mini = self._window, self._mini
        if mini is not None:
            mini.destroy()
            return _done({'open': False})
        if main is None:
            return _failed(tr('The mini window needs the main window.'))
        url = str(main.get_current_url() or '').split('#')[0]
        mini = webview.create_window(f'{APP_NAME} mini', url=f'{url}#mini', js_api=self, width=300, height=190,
                                     min_size=(240, 150), on_top=True, background_color='#060A12')
        mini.events.closed += self._mini_closed
        with self._window_lock:
            self._mini = mini
        return _done({'open': True})

    def _mini_closed(self):
        with self._window_lock:
            self._mini = None

    def open_data_folder(self):
        from .storage import DATA_DIR
        os.makedirs(DATA_DIR, exist_ok=True)
        os.startfile(DATA_DIR)
        return _done({'opened': True})
