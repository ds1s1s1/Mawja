"""ZTE 5G routers (MC801A, MC888, MC889, MU5001) through the goform web API."""

import base64
import hashlib
import re
import threading
import time

import requests

from ..i18n import tr
from ..signal_utils import hex_to_band_numbers
from . import toggle_mobile_data

ALL_LTE_BANDS = '0xA3E2AB0908DF'
ALL_NR_BANDS = (1, 2, 3, 5, 7, 8, 20, 28, 38, 40, 41, 50, 51, 66, 70, 71, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84)

SIGNAL_FIELDS = (
    'network_type,network_provider,rmcc,rmnc,mdm_mcc,mdm_mnc,'
    'lte_ca_pcell_band,lte_ca_pcell_bandwidth,lte_ca_scell_band,lte_ca_scell_bandwidth,lte_multi_ca_scell_info,'
    'cell_id,lte_pci,wan_active_channel,lte_earfcn,lte_rsrp,lte_rsrq,lte_snr,lte_sinr,'
    'Z5g_rsrp,Z5g_rsrq,Z5g_SINR,Z5g_sinr,nr5g_action_band,nr5g_pci,nr5g_action_channel,'
    'realtime_rx_thrpt,realtime_tx_thrpt,monthly_rx_bytes,monthly_tx_bytes'
)
BEARER_BY_MODE = {'00': 'WL_AND_5G', '03': 'Only_LTE', '08': 'Only_5G'}


class ZTEError(Exception):
    pass


class ZTEAuthError(ZTEError):
    """The router refused the password. Trying again only burns login attempts."""


def _first(data, *names):
    for name in names:
        value = str(data.get(name) or '').strip()
        if value and value not in ('--', 'null'):
            return value
    return ''


class ZTEController:
    def __init__(self, ip, password, log_callback=None):
        self.ip = ip
        self.password = password
        self.log_cb = log_callback
        self.base_url = f'http://{ip}'
        self.get_url = f'{self.base_url}/goform/goform_get_cmd_process'
        self.set_url = f'{self.base_url}/goform/goform_set_cmd_process'
        self.session = requests.Session()
        self.headers = {
            'Referer': f'http://{ip}/index.html',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
            'X-Requested-With': 'XMLHttpRequest',
        }
        self._lock = threading.RLock()

    # ---------------------------------------------------------------- transport

    def _get(self, cmd, timeout=5, **extra):
        params = {'isTest': 'false', 'cmd': cmd, '_': str(int(time.time() * 1000)), **extra}
        if ',' in cmd:
            params['multi_data'] = '1'
        data = self.session.get(self.get_url, params=params, headers=self.headers, timeout=timeout).json()
        return data if isinstance(data, dict) else {}

    def _post(self, fields, timeout=5):
        """Send one command and return the router's result word."""
        r = self.session.post(self.set_url, data={'isTest': 'false', **fields}, headers=self.headers, timeout=timeout)
        try:
            return str(r.json().get('result', '')).lower()
        except (ValueError, AttributeError):
            return ''

    def _token(self):
        """AD value the firmware wants on every write. It is built from a one-time RD, so never reuse it."""
        info = self._get('wa_inner_version,cr_version,RD')
        version = str(info.get('wa_inner_version') or '')
        if 'MC888' in version or 'MC889' in version:
            digest = lambda text: hashlib.sha256(text.encode()).hexdigest().upper()
        else:
            digest = lambda text: hashlib.md5(text.encode()).hexdigest()
        return digest(digest(version + str(info.get('cr_version') or '')) + str(info.get('RD') or ''))

    def login(self):
        with self._lock:
            # Newer firmware hashes the password with a one-time LD value,
            # older firmware takes it base64 encoded.
            try:
                ld = str(self._get('LD').get('LD') or '').upper()
            except ValueError:
                ld = ''
            if ld:
                first = hashlib.sha256(self.password.encode()).hexdigest().upper()
                secret = hashlib.sha256((first + ld).encode()).hexdigest().upper()
            else:
                secret = base64.b64encode(self.password.encode()).decode()
            if self._post({'goformId': 'LOGIN', 'password': secret}) == '0':
                return True
            raise ZTEAuthError(tr('ZTE login failed. Check the password.'))

    def _ensure_login(self):
        # shortcut: firmware that does not know "loginfo" logs in before every write, cache it if that turns out slow
        if str(self._get('loginfo').get('loginfo') or '').lower() != 'ok':
            self.login()

    def _write(self, *goform_ids, timeout=8, **fields):
        """Run the first command name this firmware accepts. Names differ between models."""
        with self._lock:
            self._ensure_login()
            for goform_id in goform_ids:
                if self._post({'goformId': goform_id, **fields, 'AD': self._token()}, timeout) in ('success', '0'):
                    return goform_id
        raise ZTEError(tr('The ZTE router refused the command ({command}).', command=goform_ids[0]))

    def _read(self, cmd, probe, **extra):
        """Read fields, logging in again when the ones in probe come back blank."""
        with self._lock:
            data = self._get(cmd, **extra)
            if not _first(data, *probe):
                self._ensure_login()
                data = self._get(cmd, **extra)
            return data

    # ---------------------------------------------------------------- signal

    def get_signal(self):
        data = self._read(SIGNAL_FIELDS, ('lte_rsrp', 'Z5g_rsrp', 'lte_ca_pcell_band'))

        def unit(suffix, *names):
            value = _first(data, *names)
            return f'{value}{suffix}' if value else '--'

        def carrier(prefix, band, bandwidth=''):
            number = re.findall(r'\d+', band)
            width = re.match(r'\d+', bandwidth.strip())
            return {'band_label': f'{prefix}{number[-1]}', 'dl_bw_mhz': int(width[0]) if width else None} if number else None

        pcell = carrier('B', _first(data, 'lte_ca_pcell_band'), _first(data, 'lte_ca_pcell_bandwidth'))
        nr_pcell = carrier('n', _first(data, 'nr5g_action_band'))
        # One record per extra carrier: index, PCI, ?, band, EARFCN, bandwidth;
        records = [r.split(',') for r in _first(data, 'lte_multi_ca_scell_info').split(';')]
        scells = [carrier('B', r[3], r[5]) for r in records if len(r) >= 6]
        if not scells:
            scells = [carrier('B', _first(data, 'lte_ca_scell_band'), _first(data, 'lte_ca_scell_bandwidth'))]
        scells = [c for c in scells if c]
        labels = [c['band_label'] for c in (pcell, *scells, nr_pcell) if c]

        total = sum(int(data[k]) for k in ('monthly_rx_bytes', 'monthly_tx_bytes') if str(data.get(k) or '').isdigit())
        mcc = _first(data, 'rmcc', 'mdm_mcc')
        mnc = _first(data, 'rmnc', 'mdm_mnc')
        try:
            # Reported in hex, while the cell lock and every other router use decimal
            pci = str(int(_first(data, 'lte_pci', 'nr5g_pci'), 16))
        except ValueError:
            pci = '--'
        return {
            'band': ' + '.join(labels) or 'Auto',
            'primary_b': pcell['band_label'][1:] if pcell else '',
            'lte_pcell': pcell,
            'lte_scells': scells,
            'nr_pcell': nr_pcell,
            'mode': _first(data, 'network_type') or '5G/4G',
            'is_endc': _first(data, 'network_type') == 'ENDC',
            'cell_id': _first(data, 'cell_id') or '--',
            'pci': pci,
            'earfcn': _first(data, 'lte_earfcn', 'wan_active_channel', 'nr5g_action_channel') or '--',
            'rsrp_4g': unit('dBm', 'lte_rsrp'),
            'rsrq_4g': unit('dB', 'lte_rsrq'),
            'sinr_4g': unit('dB', 'lte_snr', 'lte_sinr'),
            'rsrp_5g': unit('dBm', 'Z5g_rsrp'),
            'rsrq_5g': unit('dB', 'Z5g_rsrq'),
            'sinr_5g': unit('dB', 'Z5g_SINR', 'Z5g_sinr'),
            'rx_speed': _first(data, 'realtime_rx_thrpt') or None,
            'tx_speed': _first(data, 'realtime_tx_thrpt') or None,
            'total_statistics': total or None,
            'isp_name': _first(data, 'network_provider'),
            'plmn': mcc + mnc,
        }

    # ---------------------------------------------------------------- bands and cells

    def get_band_lock(self):
        """Current lock, or None when this firmware does not report it."""
        data = self._read('lte_band_lock,nr5g_nsa_band_lock,nr5g_sa_band_lock,BearerPreference', ('lte_band_lock',))
        raw = _first(data, 'lte_band_lock')
        try:
            mask = int(raw, 16)
        except ValueError:
            return None
        nr = _first(data, 'nr5g_nsa_band_lock', 'nr5g_sa_band_lock').replace('+', ',')
        nr_bands = sorted({int(b) for b in nr.split(',') if b.strip().isdigit()})
        bearer = _first(data, 'BearerPreference')
        return {
            'lte_hex': 'AUTO' if mask in (0, int(ALL_LTE_BANDS, 16)) else f'{mask:X}',
            'mode': next((m for m, name in BEARER_BY_MODE.items() if name == bearer), '00'),
            # A long list is the firmware's "everything allowed", not a lock
            'nr_bands': nr_bands if len(nr_bands) <= 8 else [],
        }

    def apply_band(self, lte_hex, mode='00', nr_bands_list=None):
        clean_hex = str(lte_hex).upper().replace('0X', '').strip()
        is_auto = clean_hex == 'AUTO'
        mask = ALL_LTE_BANDS if is_auto else f'0x{clean_hex}'
        if not is_auto and not hex_to_band_numbers(clean_hex):
            raise ZTEError(tr('Unknown preset. Pick one from the list.'))
        with self._lock:
            self._write('SET_BEARER_PREFERENCE', BearerPreference=BEARER_BY_MODE.get(str(mode), 'WL_AND_5G'))
            time.sleep(0.5)
            self._write('BAND_SELECT', 'WAN_PERFORM_LTE_BAND_LOCK', 'SET_LTE_BAND_LOCK',
                        is_gw_band='0', gw_band_mask='0', is_lte_band='1', lte_band_mask=mask, lte_band_lock=mask)
            nr_bands = sorted(int(b) for b in nr_bands_list or ())
            # No 5G bands also has to clear an earlier 5G lock
            if not nr_bands and (is_auto or (self.get_band_lock() or {}).get('nr_bands')):
                nr_bands = ALL_NR_BANDS
            if nr_bands:
                self._write('WAN_PERFORM_NR5G_BAND_LOCK', 'SET_NR5G_BAND_LOCK',
                            nr5g_band_mask=','.join(str(b) for b in nr_bands))

    def lock_sector_pci(self, pci, earfcn, enable=True):
        pci, earfcn = (str(pci), str(earfcn)) if enable else ('0', '0')
        self._write('LTE_LOCK_CELL_SET', 'WAN_PERFORM_CELL_LOCK', 'SET_CELL_LOCK',
                    cell_lock_enable='1' if enable else '0', lte_pci_lock=pci, lte_earfcn_lock=earfcn)

    def reattach_wan(self):
        with self._lock:
            toggle_mobile_data(
                lambda value: self._write('CONNECT_NETWORK' if value == '1' else 'DISCONNECT_NETWORK', notCallback='true'),
                lambda: time.sleep(1.2), ZTEAuthError)

    def wait_for_attach(self, *, require_nr=False, timeout=15.0, poll_interval=1.0):
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            data = self._read('ppp_status,Z5g_rsrp', ('ppp_status',))
            state = _first(data, 'ppp_status').lower()
            # An empty state means this firmware does not report it, which is not proof of a failed lock
            connected = not state or (state.endswith('connected') and 'dis' not in state)
            nr_attached = bool(_first(data, 'Z5g_rsrp'))
            if (connected and (not require_nr or nr_attached)) or time.monotonic() >= deadline:
                return {'connected': connected, 'connect_status': state, 'nr_attached': nr_attached}
            time.sleep(poll_interval)

    def set_antenna_mode(self, mode_val):
        self._write('SET_ANTENNA_MODE', 'WAN_SET_ANTENNA_MODE', antenna_mode=str(mode_val))

    def set_dmz_upnp(self, pc_ip, enable=True):
        flag = '1' if enable else '0'
        with self._lock:
            self._write('DMZ_SETTING', dmz_enabled=flag, dmz_ip=pc_ip)
            self._write('UPNP_SETTING', upnp_setting_option=flag)

    def reboot(self):
        with self._lock:
            self._ensure_login()
            try:
                self._post({'goformId': 'REBOOT_DEVICE', 'AD': self._token()})
            except requests.RequestException:
                pass  # it can drop the connection before answering

    def get_devices(self):
        data = self._read('station_list,lan_station_list', ('station_list', 'lan_station_list'))
        rows = []
        for key, link in (('station_list', 'wifi'), ('lan_station_list', 'lan')):
            for item in data.get(key) or []:
                if isinstance(item, dict):
                    rows.append({'name': _first(item, 'hostname', 'host_name'), 'ip': _first(item, 'ip_addr'),
                                 'mac': _first(item, 'mac_addr'), 'link': link})
        return rows

    # ---------------------------------------------------------------- SMS

    def get_sms_list(self):
        with self._lock:
            self._ensure_login()
            data = self._get('sms_data_total', page='0', data_per_page='50', mem_store='1', tags='10',
                             order_by='order by id desc')
        messages = []
        for m in data.get('messages') or []:
            content = str(m.get('content') or '')
            try:
                content = bytes.fromhex(content).decode('utf-16-be', errors='ignore')
            except ValueError:
                pass
            date = str(m.get('date') or '')
            parts = date.split(',')
            if len(parts) >= 6:
                date = '20{}-{}-{} {}:{}:{}'.format(*parts[:6])
            messages.append({'id': str(m.get('id') or ''), 'phone': m.get('number') or 'Unknown', 'date': date,
                             'content': content, 'unread': str(m.get('tag')) == '1'})
        return messages

    def send_sms(self, phone, content):
        offset = -time.timezone // 3600
        self._write(
            'SEND_SMS', timeout=20, notCallback='true', Number=str(phone),
            sms_time=time.strftime('%y;%m;%d;%H;%M;%S;') + f'{offset:+d}',
            MessageBody=str(content).encode('utf-16-be').hex().upper(), ID='-1',
            encode_type='GSM7_default' if str(content).isascii() else 'UNICODE',
        )

    def delete_sms(self, sms_id):
        self._write('DELETE_SMS', msg_id=f'{sms_id};', notCallback='true')

    # ---------------------------------------------------------------- SIM PIN

    def get_pin_status(self):
        return self._read('pin_status,pinnumber,puknumber,modem_main_state', ('modem_main_state', 'pin_status'))

    def _pin_write(self, goform_id, **fields):
        # A refused PIN must come back as False, never be retried
        with self._lock:
            self._ensure_login()
            return self._post({'goformId': goform_id, **fields, 'AD': self._token()}) in ('success', '0')

    def enter_pin(self, pin):
        return self._pin_write('ENTER_PIN', PinNumber=str(pin))

    def enter_puk(self, puk, new_pin):
        return self._pin_write('ENTER_PUK', PUKNumber=str(puk), PinNumber=str(new_pin))

    def set_pin_autosave(self, pin, enable=True):
        return self._pin_write('SET_PIN_SAVE', PinNumber=str(pin), pin_save_flag='1' if enable else '0')
