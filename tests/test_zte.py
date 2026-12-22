"""ZTE backend against a small fake router on localhost that checks logins and the AD token."""

import hashlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlparse

from ds1_router_lock.routers import zte

PASSWORD = 'secret-pw'
LD = 'abcdef0123'


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest().upper()


class FakeRouter:
    """Answers like the goform API: blank fields when logged out, 'failure' on a bad AD."""

    def __init__(self, version='BD_MC801A_V1', fields=None, reject=()):
        self.version = version
        self.fields = {'lte_rsrp': '-91', 'lte_snr': '14.5', 'lte_rsrq': '-10', 'Z5g_rsrp': '-88',
                       'Z5g_SINR': '21', 'lte_ca_pcell_band': '3', 'nr5g_action_band': 'n78',
                       'lte_band_lock': '0x5', 'nr5g_nsa_band_lock': '78', **(fields or {})}
        self.reject = set(reject)
        self.logged_in = False
        self.logins = 0
        self.rd = 0
        self.writes = []
        router = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def _reply(self, data):
                body = json.dumps(data).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                self._reply(router.read(query))

            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length'])).decode()
                form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
                self._reply({'result': router.write(form)})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.address = f'127.0.0.1:{self.server.server_address[1]}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def read(self, query):
        out = {}
        for name in query['cmd'].split(','):
            if name == 'LD':
                out[name] = LD
            elif name == 'wa_inner_version':
                out[name] = self.version
            elif name == 'cr_version':
                out[name] = 'CR9'
            elif name == 'RD':
                self.rd += 1
                out[name] = f'rd{self.rd}'
            elif name == 'loginfo':
                out[name] = 'ok' if self.logged_in else ''
            elif name == 'sms_data_total':
                return {'messages': self.fields.get('messages', [])}
            else:
                out[name] = self.fields.get(name, '') if self.logged_in else ''
        return out

    def expected_ad(self):
        if 'MC888' in self.version or 'MC889' in self.version:
            return sha(sha(self.version + 'CR9') + f'rd{self.rd}')
        md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
        return md5(md5(self.version + 'CR9') + f'rd{self.rd}')

    def write(self, form):
        if form['goformId'] == 'LOGIN':
            self.logins += 1
            if form['password'] == sha(sha(PASSWORD) + LD.upper()):
                self.logged_in = True
                return '0'
            return '3'
        if not self.logged_in or form.get('AD') != self.expected_ad() or form['goformId'] in self.reject:
            return 'failure'
        self.writes.append(form)
        return 'success'


class ZTETests(unittest.TestCase):
    def connect(self, password=PASSWORD, **kwargs):
        self.router = FakeRouter(**kwargs)
        self.addCleanup(self.router.close)
        sleep = mock.patch.object(zte.time, 'sleep')
        sleep.start()
        self.addCleanup(sleep.stop)
        return zte.ZTEController(self.router.address, password)

    def test_wrong_password_is_tried_once(self):
        # Retrying a rejected password counts towards the router's lockout
        client = self.connect(password='nope')
        with self.assertRaises(zte.ZTEAuthError):
            client.login()
        self.assertEqual(self.router.logins, 1)

    def test_writes_carry_a_valid_token_on_both_hash_families(self):
        for version in ('BD_MC801A_V1', 'BD_MC888_V2', 'BD_MC889_V2'):
            with self.subTest(version=version):
                client = self.connect(version=version)
                client.apply_band('8000005', '00', [78, 41])
                sent = {w['goformId']: w for w in self.router.writes}
                self.assertEqual(sent['BAND_SELECT']['lte_band_mask'], '0x8000005')
                self.assertEqual(sent['WAN_PERFORM_NR5G_BAND_LOCK']['nr5g_band_mask'], '41,78')
                self.assertEqual(sent['SET_BEARER_PREFERENCE']['BearerPreference'], 'WL_AND_5G')

    def test_a_refused_band_lock_is_reported(self):
        client = self.connect(reject=('BAND_SELECT', 'WAN_PERFORM_LTE_BAND_LOCK', 'SET_LTE_BAND_LOCK'))
        with self.assertRaises(zte.ZTEError):
            client.apply_band('5')

    def test_auto_opens_all_4g_and_5g_bands(self):
        client = self.connect()
        client.apply_band('AUTO')
        sent = {w['goformId']: w for w in self.router.writes}
        self.assertEqual(sent['BAND_SELECT']['lte_band_mask'], zte.ALL_LTE_BANDS)
        self.assertIn('78', sent['WAN_PERFORM_NR5G_BAND_LOCK']['nr5g_band_mask'].split(','))

    def test_signal_uses_the_real_field_names_and_survives_a_dropped_login(self):
        client = self.connect()
        client.login()
        self.router.logged_in = False
        sig = client.get_signal()
        self.assertEqual((sig['rsrp_4g'], sig['sinr_4g'], sig['sinr_5g']), ('-91dBm', '14.5dB', '21dB'))
        self.assertEqual(sig['band'], 'B3 + n78')
        self.assertFalse(sig['is_endc'])
        self.assertTrue(self.connect(fields={'network_type': 'ENDC'}).get_signal()['is_endc'])

    def test_carriers_and_hex_cell_numbers(self):
        sig = self.connect(fields={
            'lte_pci': '8e', 'lte_ca_pcell_bandwidth': '20.0',
            'lte_multi_ca_scell_info': '1,220,1,1,100,15.0;2,88,1,28,9410,10.0;',
        }).get_signal()
        self.assertEqual(sig['pci'], '142')
        self.assertEqual(sig['band'], 'B3 + B1 + B28 + n78')
        self.assertEqual([c['dl_bw_mhz'] for c in (sig['lte_pcell'], *sig['lte_scells'])], [20, 15, 10])

    def test_missing_values_do_not_become_a_bare_unit(self):
        client = self.connect(fields={'Z5g_rsrp': '', 'nr5g_action_band': ''})
        self.assertEqual(client.get_signal()['rsrp_5g'], '--')

    def test_lock_state_is_read_back(self):
        client = self.connect()
        self.assertEqual(client.get_band_lock(), {'lte_hex': '5', 'mode': '00', 'nr_bands': [78]})
        everything = self.connect(fields={'lte_band_lock': zte.ALL_LTE_BANDS.lower(), 'nr5g_nsa_band_lock': ''})
        self.assertEqual(everything.get_band_lock()['lte_hex'], 'AUTO')
        unknown = self.connect(fields={'lte_band_lock': '', 'nr5g_nsa_band_lock': ''})
        self.assertIsNone(unknown.get_band_lock())

    def test_attach_check(self):
        for state, connected in (('ppp_connected', True), ('ipv4_ipv6_connected', True), ('ppp_disconnected', False), ('', True)):
            with self.subTest(state=state):
                client = self.connect(fields={'ppp_status': state})
                self.assertIs(client.wait_for_attach(timeout=0)['connected'], connected)

    def test_sms_round_trip(self):
        arabic = 'رصيدك 50'
        client = self.connect(fields={'messages': [
            {'id': '7', 'number': '900', 'content': arabic.encode('utf-16-be').hex(), 'date': '26,12,22,10,05,00,+12', 'tag': '1'}]})
        self.assertEqual(client.get_sms_list(), [
            {'id': '7', 'phone': '900', 'date': '2026-12-22 10:05:00', 'content': arabic, 'unread': True}])
        client.send_sms('0500000000', arabic)
        client.delete_sms('7')
        sent = {w['goformId']: w for w in self.router.writes}
        self.assertEqual(bytes.fromhex(sent['SEND_SMS']['MessageBody']).decode('utf-16-be'), arabic)
        self.assertEqual(sent['SEND_SMS']['encode_type'], 'UNICODE')
        self.assertEqual(sent['DELETE_SMS']['msg_id'], '7;')


if __name__ == '__main__':
    unittest.main()
