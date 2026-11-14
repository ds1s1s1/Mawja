"""ZTE 5G routers (MC801A, MC888, MC889, MU5001) through the goform web API."""

import base64
import hashlib
import time

import requests

from ..i18n import tr


class ZTEController:
    def __init__(self, ip, password):
        self.ip = ip
        self.password = password
        self.base_url = f'http://{ip}'
        self.get_url = f'{self.base_url}/goform/goform_get_cmd_process'
        self.set_url = f'{self.base_url}/goform/goform_set_cmd_process'
        self.session = requests.Session()
        self.headers = {
            'Referer': f'http://{ip}/index.html',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
            'X-Requested-With': 'XMLHttpRequest',
        }

    @staticmethod
    def _stamp():
        return str(int(time.time() * 1000))

    def _post(self, data, timeout=5):
        return self.session.post(self.set_url, data={'isTest': 'false', **data}, headers=self.headers, timeout=timeout)

    def _try_login(self):
        try:
            self.login()
        except Exception:
            pass

    def login(self):
        # Newer firmware hashes the password with a one-time LD value,
        # older firmware takes it base64 encoded.
        try:
            r = self.session.get(self.get_url, params={'isTest': 'false', 'cmd': 'LD', '_': self._stamp()},
                                 headers=self.headers, timeout=5)
            ld = r.json().get('LD', '')
        except Exception:
            ld = ''

        if ld:
            first = hashlib.sha256(self.password.encode()).hexdigest().upper()
            hashed = hashlib.sha256((first + ld).encode()).hexdigest().upper()
            if '"result":"0"' in self._post({'goformId': 'LOGIN', 'password': hashed}).text:
                return True

        encoded = base64.b64encode(self.password.encode()).decode()
        if '"result":"0"' in self._post({'goformId': 'LOGIN', 'password': encoded}).text:
            return True
        raise Exception(tr('ZTE login failed. Check the password.'))

    def get_signal(self):
        cmds = (
            'network_type,lte_ca_pcell_band,lte_ca_scell_band,lte_multi_ca_scell_info,'
            'cell_id,lte_pci,lte_earfcn,lte_rsrp,lte_rsrq,lte_sinr,'
            'Z5g_rsrp,Z5g_sinr,nr5g_action_band,nr5g_pci,nr5g_action_channel,wan_lte_ca'
        )
        r = self.session.get(self.get_url, params={'isTest': 'false', 'multi_data': '1', 'cmd': cmds, '_': self._stamp()},
                             headers=self.headers, timeout=5)
        data = r.json()

        pcell = str(data.get('lte_ca_pcell_band', '')).replace('B', '').replace('b', '').strip()
        scell = data.get('lte_ca_scell_band', '')
        multi_ca = data.get('lte_multi_ca_scell_info', '')
        nr_band = data.get('nr5g_action_band', '')

        bands = f'B{pcell}' if pcell else 'Auto'
        if scell:
            bands += f' + {scell}'
        elif multi_ca:
            bands += f' + CA({multi_ca})'
        if nr_band:
            bands += f' + 5G({nr_band})'

        return {
            'band': bands,
            'primary_b': pcell,
            'mode': data.get('network_type', '5G/4G'),
            'cell_id': str(data.get('cell_id', '--')),
            'pci': str(data.get('lte_pci') or data.get('nr5g_pci') or '--'),
            'earfcn': str(data.get('lte_earfcn') or data.get('nr5g_action_channel') or '--'),
            'locked_hex': 'ZTE Mask',
            'rsrp_4g': f"{data.get('lte_rsrp', '--')}dBm",
            'rsrq_4g': f"{data.get('lte_rsrq', '--')}dB",
            'sinr_4g': f"{data.get('lte_sinr', '--')}dB",
            'rsrp_5g': f"{data.get('Z5g_rsrp', '--')}dBm",
            'sinr_5g': f"{data.get('Z5g_sinr', '--')}dB",
        }

    def apply_band(self, lte_hex, mode='00', nr_bands_list=None):
        self._try_login()
        clean_hex = str(lte_hex).replace('0x', '').replace('0X', '').strip()
        mask = '0xA3E2AB0908DF' if clean_hex.upper() == 'AUTO' else f'0x{clean_hex}'
        bearer = 'WL_AND_5G' if mode == '00' else ('Only_LTE' if mode == '03' else 'Only_5G')

        self._post({'goformId': 'SET_BEARER_PREFERENCE', 'BearerPreference': bearer})
        time.sleep(0.5)
        payload = {'goformId': 'WAN_PERFORM_LTE_BAND_LOCK', 'lte_band_lock': mask}
        res = self._post(payload)
        if 'success' not in res.text.lower() and '"result":"0"' not in res.text:
            payload['goformId'] = 'SET_LTE_BAND_LOCK'
            self._post(payload)

        if nr_bands_list:
            nr_str = ','.join(str(b) for b in nr_bands_list)
            for cmd in ('WAN_PERFORM_NR5G_BAND_LOCK', 'SET_NR5G_BAND_LOCK'):
                self._post({'goformId': cmd, 'nr5g_band_mask': nr_str}, timeout=4)

    def lock_sector_pci(self, pci, earfcn, enable=True):
        self._try_login()
        # The command name differs between firmwares, so send all of them
        for cmd in ('WAN_PERFORM_CELL_LOCK', 'SET_CELL_LOCK', 'LTE_LOCK_CELL_SET'):
            if enable:
                data = {'goformId': cmd, 'cell_lock_enable': '1', 'lte_pci_lock': str(pci),
                        'lte_earfcn_lock': str(earfcn), 'pci': str(pci), 'earfcn': str(earfcn)}
            else:
                data = {'goformId': cmd, 'cell_lock_enable': '0', 'lte_pci_lock': '0', 'lte_earfcn_lock': '0'}
            self._post(data, timeout=4)

    def reattach_wan(self):
        self._try_login()
        try:
            self._post({'goformId': 'DISCONNECT_NETWORK', 'notCallback': 'true'}, timeout=4)
            time.sleep(1.2)
            self._post({'goformId': 'CONNECT_NETWORK', 'notCallback': 'true'}, timeout=4)
        except Exception:
            pass

    def set_antenna_mode(self, mode_val):
        self._try_login()
        for cmd in ('SET_ANTENNA_MODE', 'WAN_SET_ANTENNA_MODE'):
            try:
                self._post({'goformId': cmd, 'antenna_mode': str(mode_val)}, timeout=4)
            except Exception:
                pass

    def set_dmz_upnp(self, pc_ip, enable=True):
        self._try_login()
        flag = '1' if enable else '0'
        self._post({'goformId': 'DMZ_SETTING', 'dmz_enabled': flag, 'dmz_ip': pc_ip}, timeout=4)
        self._post({'goformId': 'UPNP_SETTING', 'upnp_setting_option': flag}, timeout=4)

    def get_sms_list(self):
        self._try_login()
        messages = []
        try:
            r = self.session.get(
                self.get_url,
                params={'isTest': 'false', 'cmd': 'sms_data_total', 'page': '0', 'data_per_page': '15',
                        'mem_store': '1', 'tags': '10', 'order_by': 'order by id desc', '_': self._stamp()},
                headers=self.headers, timeout=5,
            )
            for m in r.json().get('messages', []):
                content = m.get('content', '')
                try:
                    content = bytes.fromhex(content).decode('utf-16-be', errors='ignore')
                except ValueError:
                    pass
                messages.append({'phone': m.get('number', 'Unknown'), 'date': m.get('date', ''), 'content': content})
        except Exception:
            pass
        return messages

    def reboot(self):
        self._post({'goformId': 'REBOOT_DEVICE'})

    def get_pin_status(self):
        self._try_login()
        try:
            r = self.session.get(
                self.get_url,
                params={'isTest': 'false', 'cmd': 'pin_status,pinnumber,puknumber,modem_main_state',
                        'multi_data': '1', '_': self._stamp()},
                headers=self.headers, timeout=5,
            )
            return r.json()
        except Exception:
            return {}

    def enter_pin(self, pin):
        self._try_login()
        res = self._post({'goformId': 'ENTER_PIN', 'PinNumber': str(pin)})
        return '"result":"success"' in res.text.lower() or '"result":"0"' in res.text

    def enter_puk(self, puk, new_pin):
        self._try_login()
        res = self._post({'goformId': 'ENTER_PUK', 'PUKNumber': str(puk), 'PinNumber': str(new_pin)})
        return '"result":"success"' in res.text.lower() or '"result":"0"' in res.text

    def set_pin_autosave(self, pin, enable=True):
        self._try_login()
        self._post({'goformId': 'SET_PIN_SAVE', 'PinNumber': str(pin), 'pin_save_flag': '1' if enable else '0'})
