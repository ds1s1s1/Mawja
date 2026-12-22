"""Offline unit tests for the TP-Link NX600 / EX controller and app guards."""

import json
import threading
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from ds1_router_lock import app as app_mod
from ds1_router_lock.routers import tplink as tp


class FakeActItem:
    GET = 'go'
    GO = 'go'
    SET = 'so'
    GL = 'gl'
    GS = 'gs'
    CGI = 'cgi'

    def __init__(self, op, oid, stack='0,0,0,0,0,0', pstack='0,0,0,0,0,0', attrs=None):
        self.type = op
        self.oid = oid
        self.stack = stack
        self.pstack = pstack
        self.attrs = list(attrs) if attrs is not None else []


class FakeEXRouter:
    """Minimal mock of TPLinkEXClient exposing ActItem, req_act, authorize, logout, SMS."""

    ActItem = FakeActItem

    def __init__(self, url, password, username='admin', verify_ssl=False, timeout=12, handler=None):
        self.url = url
        self.password = password
        self.username = username
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self.authorized = 0
        self.logged_out = 0
        self.calls = []
        self.sent_sms = []
        self.inbox = []
        self.ewan_called = False
        self._handler = handler

    def authorize(self):
        self.authorized += 1

    def logout(self):
        self.logged_out += 1

    def set_ewan_connect(self, state):
        self.ewan_called = True
        raise AssertionError('set_ewan_connect must never be called for cellular reattach')

    def req_act(self, acts):
        self.calls.extend(acts)
        if self._handler:
            return self._handler(acts)
        return '{"errorcode":0,"data":{}}', [{}]

    def get_sms(self):
        return list(self.inbox)

    def send_sms(self, phone, text):
        self.sent_sms.append((phone, text))


class TPLinkHelpersTests(unittest.TestCase):
    def test_normalize_act_values_shapes(self):
        d1 = {'band': '3'}
        d2 = {'band': '78'}
        self.assertEqual(tp.normalize_act_values([d1]), [d1])
        self.assertEqual(tp.normalize_act_values([[d1, d2]]), [d1, d2])
        self.assertEqual(tp.normalize_act_values([None]), [])
        self.assertEqual(tp.normalize_act_values({0: d1}), [d1])
        self.assertEqual(tp.normalize_act_values([{0: d1}]), [d1])
        self.assertEqual(tp.normalize_act_values(None), [])

    def test_safe_ex_json_attr_quoting_and_escaping(self):
        attr = tp.format_ex_attr('selectedBand', 'B1;B3;N78')
        self.assertEqual(attr, '"selectedBand":"B1;B3;N78"')
        # Quotes and backslashes must remain valid JSON inside {"..."}
        tricky = tp.format_ex_attr('textContent', 'hi "user" \\ line\n2')
        parsed = json.loads('{' + tricky + '}')
        self.assertEqual(parsed, {'textContent': 'hi "user" \\ line\n2'})
        attrs = tp.format_ex_attrs({'antennaType': '1', 'profileAction': '0'})
        self.assertEqual(attrs, ['"antennaType":"1"', '"profileAction":"0"'])
        self.assertTrue(all(':' in a for a in attrs))

    def test_project_safe_diag_allowlist_redacts_sensitive_fields(self):
        raw = {
            'band': '3',
            'RSRP': '-88',
            'simStatus': '5',
            'cid': '12345678',
            'imei': '359999999999999',
            'imsi': '420010000000000',
            'iccid': '8996600000000000000',
            'Passwd': 'secret',
            'TokenID': 'tok123',
            'from': '+966500000000',
            'content': 'OTP 9999',
        }
        safe = tp.project_safe_diag(raw)
        self.assertEqual(safe, {'band': '3', 'RSRP': '-88', 'simStatus': '5'})

    def test_strict_act_item_cls_fails_without_module_scan(self):
        bare_router = SimpleNamespace()
        with self.assertRaises(tp.TPLinkActError):
            tp.TPLinkController._get_real_act_item_cls(bare_router)

    def test_harden_router_encryption_survives_0xa0_in_cbc_and_gcm(self):
        from base64 import b64encode
        from Crypto.Util.Padding import pad
        from tplinkrouterc6u.common.encryption import EncryptionWrapperMR, EncryptionWrapperMRGCM

        # Replicate >2KB decrypted payload containing byte 0xa0 at offset ~2041 (NX600 live capture symptom)
        raw_json = ('{"errorcode":0,"data":{"ispName":"STC' + (' ' * 2000) + 'X' + '","band":"3"}}').encode('utf-8')
        raw_bytes = raw_json.replace(b'X', b'\xa0')
        self.assertGreater(raw_bytes.index(b'\xa0'), 2000)

        # 1. AES-CBC (EncryptionWrapperMR used by TPLinkEXClient)
        cbc = EncryptionWrapperMR()
        enc_cbc = b64encode(cbc._make_aes_cipher().encrypt(pad(raw_bytes, 16, 'pkcs7'))).decode('utf-8')
        with self.assertRaises(UnicodeDecodeError):
            cbc.aes_decrypt(enc_cbc)

        fake_router_cbc = SimpleNamespace(_encryption=cbc)
        tp._harden_router_encryption(fake_router_cbc)
        decoded_cbc = json.loads(cbc.aes_decrypt(enc_cbc))
        self.assertEqual(decoded_cbc['data']['band'], '3')

        # 2. AES-GCM (EncryptionWrapperMRGCM)
        gcm = EncryptionWrapperMRGCM()
        ct, tag = gcm._make_aes_cipher().encrypt_and_digest(raw_bytes)
        enc_gcm = b64encode(ct).decode() + b64encode(tag).decode()
        with self.assertRaises(UnicodeDecodeError):
            gcm.aes_decrypt(enc_gcm)

        fake_router_gcm = SimpleNamespace(_encryption=gcm)
        tp._harden_router_encryption(fake_router_gcm)
        decoded_gcm = json.loads(gcm.aes_decrypt(enc_gcm))
        self.assertEqual(decoded_gcm['data']['band'], '3')


class TPLinkAuthAndSessionTests(unittest.TestCase):
    def test_71233_aborts_immediately_without_retry_storm(self):
        attempts = []

        class RejectingEX:
            ActItem = FakeActItem

            def __init__(self, url, password, username='user', verify_ssl=False, timeout=12):
                attempts.append((self.__class__.__name__, url, username))

            def authorize(self):
                raise RuntimeError('TplinkRouter - EX - Login failed (code 71233)')

        class SecondEX(RejectingEX):
            pass

        logs = []
        ctrl = tp.TPLinkController('10.0.0.5', 'wrongpwd', log_callback=logs.append, logout_cooldown=0)
        with mock.patch.object(tp, 'EX_CLIENTS', [('TPLinkEXClient', RejectingEX), ('TPLinkEXClientGCM', SecondEX)]):
            with self.assertRaises(tp.TPLinkAuthError):
                ctrl.get_signal()

        # Capped at ('user', 'admin') once each on the first EX client over HTTPS — no GCM/HTTP/fallback-IP storm
        self.assertEqual(attempts, [
            ('RejectingEX', 'https://10.0.0.5', 'user'),
            ('RejectingEX', 'https://10.0.0.5', 'admin'),
        ])

    def test_default_username_user_succeeds_first_and_admin_fallback_works(self):
        # Case 1: NX600 password-only WebUI expects 'user' -> succeeds on attempt 1
        seen_nx600 = []

        def make_user_only(url, password, username='user', verify_ssl=False, timeout=12):
            seen_nx600.append(username)
            if username != 'user':
                raise AssertionError('Should succeed on first try with user')
            r = FakeEXRouter(url, password, username=username, handler=lambda acts: (
                ('{"errorcode":0}', [{'networkType': '8', 'simStatus': '5'}])
                if acts[0].oid == 'DEV2_LTE_LINK_CFG' else ('{"errorcode":0}', [[]])
            ))
            return r

        ctrl1 = tp.TPLinkController('192.168.1.1', 'pw', logout_cooldown=0)
        with mock.patch.object(tp, 'EX_CLIENTS', [('TPLinkEXClient', make_user_only)]):
            sig = ctrl1.get_signal()
        self.assertEqual(seen_nx600, ['user'])
        self.assertEqual(sig['sim_status_code'], '5')

        # Case 2: Router expecting 'admin' rejects 'user' with 71233 -> falls back once to 'admin'
        seen_admin = []

        def make_admin_only(url, password, username='user', verify_ssl=False, timeout=12):
            seen_admin.append(username)
            if username == 'user':
                r = FakeEXRouter(url, password, username=username)
                r.authorize = lambda: (_ for _ in ()).throw(RuntimeError(
                    'TplinkRouter - EX - Login failed, wrong user or password. Try to pass user instead of admin in username'
                ))
                return r
            return FakeEXRouter(url, password, username=username, handler=lambda acts: (
                ('{"errorcode":0}', [{'networkType': '3', 'simStatus': '5'}])
                if acts[0].oid == 'DEV2_LTE_LINK_CFG' else ('{"errorcode":0}', [[]])
            ))

        ctrl2 = tp.TPLinkController('192.168.1.1', 'pw', logout_cooldown=0)
        with mock.patch.object(tp, 'EX_CLIENTS', [('TPLinkEXClient', make_admin_only)]):
            sig2 = ctrl2.get_signal()
        self.assertEqual(seen_admin, ['user', 'admin'])
        self.assertEqual(sig2['sim_status_code'], '5')

    def test_session_reused_across_calls_and_reauths_once_on_401(self):
        created = []

        def make_router(url, password, username='admin', verify_ssl=False, timeout=12):
            state = {'expired_once': len(created) == 0}

            def handler(acts):
                act = acts[0]
                if state['expired_once'] and len(r.calls) > 5:
                    state['expired_once'] = False
                    return '<!DOCTYPE html><html><body>login.htm</body></html>', [None]
                if act.oid == 'DEV2_LTE_LINK_CFG':
                    return '{"errorcode":0}', [{'networkType': '3', 'simStatus': '5', 'connectStatus': '2'}]
                if act.oid == 'DEV2_LTE_SERVING_CELL_INFO':
                    return '{"errorcode":0}', [[{'networkType': '3', 'cellConnectionStatus': '1', 'band': '3',
                                                 'ARFCN': '1650', 'PCI': '142', 'RSRP': '-85', 'RSRQ': '-9', 'SNR': '150'}]]
                return '{"errorcode":0}', [{}]

            r = FakeEXRouter(url, password, username=username, handler=handler)
            created.append(r)
            return r

        ctrl = tp.TPLinkController('192.168.1.50', 'pw', logout_cooldown=0)
        with mock.patch.object(tp, 'EX_CLIENTS', [('TPLinkEXClient', make_router)]):
            sig1 = ctrl.get_signal()
            self.assertEqual(len(created), 1)
            self.assertEqual(created[0].authorized, 1)
            self.assertEqual(created[0].logged_out, 0)
            self.assertEqual(sig1['rsrp_4g'], '-85dBm')

            # Second call hits HTML login expiry -> drops old session, logs in once more, succeeds
            sig2 = ctrl.get_signal()
            self.assertEqual(len(created), 2)
            self.assertEqual(created[0].logged_out, 1)
            self.assertEqual(created[1].authorized, 1)
            self.assertEqual(sig2['rsrp_4g'], '-85dBm')

            ctrl.close()
            self.assertEqual(created[1].logged_out, 1)


class TPLinkSignalAndCellsTests(unittest.TestCase):
    def _controller_with_handler(self, handler):
        logs = []
        router = FakeEXRouter('https://192.168.1.1', 'pw', handler=handler)
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', log_callback=logs.append, logout_cooldown=0)
        ctrl._router = router
        return ctrl, router, logs

    def test_signal_5g_classification_ca_scells_scaling_sentinels_and_sim(self):
        cells_payload = [
            # Primary 4G LTE+ cell (networkType=7 MUST be 4G, not 5G)
            {
                'networkType': '7',
                'cellConnectionStatus': '1',
                'band': '3',
                'cid': '991122',
                'ARFCN': '1650',
                'downFreq': '1840',
                'PCI': '101',
                'RSRP': '-89',
                'RSRQ': '-10',
                'SNR': '165',  # /10 -> 16.5dB
            },
            # Secondary 4G CA SCell (cellConnectionStatus=2 MUST be retained)
            {
                'networkType': '3',
                'cellConnectionStatus': '2',
                'band': '1',
                'ARFCN': '100',
                'PCI': '102',
                'RSRP': '-93',
                'RSRQ': '-11',
                'SNR': '120',
            },
            # TD-SCDMA (networkType=4 MUST NOT be classified as 5G)
            {
                'networkType': '4',
                'cellConnectionStatus': '1',
                'band': '34',
                'ARFCN': '268435455',  # sentinel -> filtered
                'PCI': '268435455',
                'RSRP': '268435455',
                'RSRQ': '268435455',
                'SNR': '268435455',
            },
            # 5G NR cell (networkType=8 -> SSRSRP/SSRSRQ/SSSINR, separate NR PCI/ARFCN)
            {
                'networkType': '8',
                'cellConnectionStatus': '2',
                'band': '78',
                'ARFCN': '636000',
                'downFreq': '3540',
                'PCI': '512',
                'SSRSRP': '-82',
                'SSRSRQ': '-8',
                'SSSINR': '210',  # /10 -> 21dB
            },
        ]

        def handler(acts):
            act = acts[0]
            self.assertEqual(act.attrs, [])
            if act.oid == 'DEV2_LTE_LINK_CFG':
                self.assertEqual(act.stack, tp.LTE_STACK)
                return '{"errorcode":0}', [{'networkType': '8', 'simStatus': '5', 'connectStatus': '2'}]
            if act.oid == 'DEV2_XTP_LTE_INTF_CFG':
                return '{"errorcode":0}', [{'curRxSpeed': '1200', 'curTxSpeed': '300'}]
            if act.oid == 'DEV2_LTE_NET_STATUS':
                return '{"errorcode":0}', [{'rfInfoRsrp': '-99', 'rfInfoRsrq': '-12', 'rfInfoSnr': '90'}]
            if act.oid == 'DEV2_LTE_PROF_STAT':
                return '{"errorcode":0}', [{'ispName': 'TestISP'}]
            if act.oid == 'DEV2_LTE_SERVING_CELL_INFO':
                self.assertEqual(act.type, FakeActItem.GL)
                self.assertEqual(act.stack, tp.LIST_STACK)
                return '{"errorcode":0}', [cells_payload]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        sig = ctrl.get_signal()

        self.assertEqual(sig['rsrp_4g'], '-89dBm')
        self.assertEqual(sig['rsrq_4g'], '-10dB')
        self.assertEqual(sig['sinr_4g'], '16.5dB')
        self.assertEqual(sig['rsrp_5g'], '-82dBm')
        self.assertEqual(sig['rsrq_5g'], '-8dB')
        self.assertEqual(sig['sinr_5g'], '21dB')
        self.assertEqual(sig['pci'], '101')
        self.assertEqual(sig['earfcn'], '1650')
        self.assertEqual(sig['nr_pci'], '512')
        self.assertEqual(sig['nr_arfcn'], '636000')
        self.assertEqual(sig['sim_status_code'], '5')
        self.assertEqual(sig['sim_status'], 'SIM unlocked. Authentication succeeded.')
        # B3 primary + B1 CA SCell + B34 (nt=4 not 5G) + n78 (nt=8 5G)
        self.assertIn('B3', sig['band'])
        self.assertIn('B1', sig['band'])
        self.assertIn('n78', sig['band'])
        self.assertNotIn('n34', sig['band'])
        self.assertNotIn('n3', sig['band'])

        connected = ctrl.get_connected_cells()
        self.assertEqual(len(connected), 4)
        self.assertEqual([c['cell_connection_status'] for c in connected], ['1', '2', '1', '2'])

    def test_no_lte_to_5g_rsrp_copy_and_sentinel_filtering(self):
        def handler(acts):
            act = acts[0]
            if act.oid == 'DEV2_LTE_LINK_CFG':
                return '{"errorcode":0}', [{'networkType': '8', 'simStatus': '6', 'connectStatus': '2'}]
            if act.oid == 'DEV2_LTE_NET_STATUS':
                return '{"errorcode":0}', [{'rfInfoRsrp': '-91', 'rfInfoRsrq': '-11', 'rfInfoSnr': '268435455'}]
            if act.oid == 'DEV2_LTE_SERVING_CELL_INFO':
                return '{"errorcode":0}', [[{
                    'networkType': '3',
                    'cellConnectionStatus': '1',
                    'band': '3',
                    'ARFCN': '268435455',
                    'downFreq': '1840',  # must NOT leak into earfcn
                    'PCI': '268435455',
                    'RSRP': '-91',
                    'RSRQ': '268435455',
                    'SNR': '268435455',
                }]]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        sig = ctrl.get_signal()

        self.assertEqual(sig['rsrp_4g'], '-91dBm')
        self.assertEqual(sig['rsrp_5g'], '--')  # never copied from LTE
        self.assertEqual(sig['sinr_4g'], '--')
        self.assertEqual(sig['earfcn'], '--')  # downFreq MHz never substituted
        self.assertEqual(sig['pci'], '--')
        self.assertEqual(sig['sim_status_code'], '6')
        self.assertEqual(sig['sim_status'], 'PIN locked.')


class TPLinkWriteOperationsTests(unittest.TestCase):
    def _controller_with_handler(self, handler):
        logs = []
        router = FakeEXRouter('https://192.168.1.1', 'pw', handler=handler)
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', log_callback=logs.append, logout_cooldown=0)
        ctrl._router = router
        return ctrl, router, logs

    def test_apply_band_auto_omits_selected_band_and_verifies_readback(self):
        state = {'selectedMode': '2', 'selectedBand': 'B3', 'networkPreferredModeSelected': '4G Only'}

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_WAN_CFG':
                data = json.loads('{' + ','.join(act.attrs) + '}')
                state.update(data)
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_BAND_SEARCH':
                data = json.loads('{' + ','.join(act.attrs) + '}')
                self.assertEqual(data, {'selectedMode': '1'})
                self.assertNotIn('selectedBand', data)
                state.update(data)
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.GET and act.oid == 'DEV2_LTE_BAND_SEARCH':
                self.assertEqual(act.attrs, [])
                return '{"errorcode":0}', [dict(state)]
            if act.type == FakeActItem.GET and act.oid == 'DEV2_LTE_WAN_CFG':
                self.assertEqual(act.attrs, [])
                return '{"errorcode":0}', [dict(state)]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        self.assertTrue(ctrl.apply_band('AUTO', mode='5G Preferred'))
        self.assertEqual(ctrl.locked_summary, 'Auto All Bands')
        self.assertEqual(state['networkPreferredModeSelected'], '5G Preferred')

    def test_apply_band_manual_and_nsa_warning_and_9805_error(self):
        state = {'selectedMode': '1', 'selectedBand': '', 'networkPreferredModeSelected': '5G/4G'}
        fail_band_write = {'fail': False}

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_WAN_CFG':
                state.update(json.loads('{' + ','.join(act.attrs) + '}'))
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_BAND_SEARCH':
                if fail_band_write['fail']:
                    return '{"errorcode":9805}', [None]
                state.update(json.loads('{' + ','.join(act.attrs) + '}'))
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.GET and act.oid in ('DEV2_LTE_BAND_SEARCH', 'DEV2_LTE_WAN_CFG'):
                return '{"errorcode":0}', [dict(state)]
            return '{"errorcode":0}', [{}]

        ctrl, _, logs = self._controller_with_handler(handler)
        # Manual 4G+5G
        ctrl.apply_band('5', mode='00', nr_bands_list=[78])
        self.assertEqual(state['selectedMode'], '2')
        self.assertEqual(state['selectedBand'], 'B1;B3;N78')
        self.assertEqual(ctrl.locked_summary, 'B1 + B3 + N78')

        # NSA warning when 5G-only selected under 5G/4G
        logs.clear()
        ctrl.apply_band('AUTO', mode='5G/4G', nr_bands_list=[77])
        self.assertEqual(state['selectedBand'], 'N77')
        self.assertTrue(any('4G anchor' in m for m in logs))

        # 9805 must raise TPLinkActError and NOT overwrite locked_summary
        prev_summary = ctrl.locked_summary
        fail_band_write['fail'] = True
        with self.assertRaises(tp.TPLinkActError) as ctx:
            ctrl.apply_band('4', mode='4G Only')
        self.assertEqual(ctx.exception.code, '9805')
        self.assertEqual(ctrl.locked_summary, prev_summary)

    def test_get_band_search_info_reads_full_objects_and_mode_options(self):
        def handler(acts):
            act = acts[0]
            self.assertEqual(act.attrs, [])
            if act.oid == 'DEV2_LTE_BAND_SEARCH':
                return '{"errorcode":0}', [{
                    'selectedMode': '2',
                    'selectedBand': 'B3;N78',
                    'bandList': 'B1,STC,42001,1;B3,STC,42001,1;B40,Mobily,42003,0;N78,STC,42001,1',
                }]
            if act.oid == 'DEV2_LTE_WAN_CFG':
                return '{"errorcode":0}', [{
                    'networkPreferredModeSelected': '5G Preferred',
                    'networkPreferredModeOptionList': '5G/4G,5G Preferred,5G Only,4G Preferred,4G Only,3G Only',
                }]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        info = ctrl.get_band_search_info()
        self.assertEqual(info['current_isp_4g'], ['1', '3'])
        self.assertEqual(info['all_4g'], ['1', '3', '40'])
        self.assertEqual(info['current_isp_5g'], ['78'])
        self.assertEqual(info['sel_4g'], ['3'])
        self.assertEqual(info['sel_5g'], ['78'])
        self.assertEqual(info['network_mode'], '5G Preferred')
        self.assertEqual(len(info['network_mode_options']), 6)

    def test_set_antenna_mode_internal_external_and_rejects_auto(self):
        state = {'antennaType': '0'}

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_WAN_CFG':
                data = json.loads('{' + ','.join(act.attrs) + '}')
                self.assertEqual(data['profileAction'], '0')
                state['antennaType'] = data['antennaType']
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.GET and act.oid == 'DEV2_LTE_WAN_CFG':
                return '{"errorcode":0}', [dict(state)]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        self.assertTrue(ctrl.set_antenna_mode('1'))
        self.assertEqual(state['antennaType'], '1')
        self.assertTrue(ctrl.set_antenna_mode('0'))
        self.assertEqual(state['antennaType'], '0')
        with self.assertRaises(ValueError):
            ctrl.set_antenna_mode('2')  # Auto not supported
        with self.assertRaises(ValueError):
            ctrl.set_antenna_mode('auto')

    def test_reattach_wan_uses_data_switch_status_backup_and_polls(self):
        link_states = iter(['2', '0', '1', '2'])
        writes = []

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_WAN_CFG':
                writes.append(json.loads('{' + ','.join(act.attrs) + '}'))
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.GET and act.oid == 'DEV2_LTE_LINK_CFG':
                return '{"errorcode":0}', [{'connectStatus': next(link_states, '2')}]
            return '{"errorcode":0}', [{}]

        ctrl, router, _ = self._controller_with_handler(handler)
        ok = ctrl.reattach_wan(drop_timeout=1.0, reconnect_timeout=1.0, poll_interval=0)
        self.assertTrue(ok)
        self.assertFalse(router.ewan_called)
        self.assertEqual(writes, [
            {'dataSwitchStatusBackup': '0', 'profileAction': '0'},
            {'dataSwitchStatusBackup': '1', 'profileAction': '0'},
        ])

    def test_sms_uses_ex_methods_and_rejects_crlf(self):
        ctrl, router, _ = self._controller_with_handler(None)
        router.inbox = [SimpleNamespace(id=4, sender='900', content='Balance OK', unread=True,
                                        received_at=datetime(2026, 1, 1, 12, 0))]
        msgs = ctrl.get_sms_list()
        self.assertEqual(msgs, [{'id': '4', 'phone': '900', 'date': '2026-01-01 12:00:00', 'content': 'Balance OK',
                                 'unread': True}])
        router.delete_sms = lambda sms: router.inbox.remove(sms)
        ctrl.delete_sms('4')
        self.assertEqual(router.inbox, [])
        with self.assertRaises(tp.TPLinkError):
            ctrl.delete_sms('4')
        self.assertTrue(ctrl.send_sms('900', '2220'))
        self.assertEqual(router.sent_sms, [('900', '2220')])
        with self.assertRaises(ValueError):
            ctrl.send_sms('900\r\nBAD', 'hi')

    def test_devices_skip_the_inactive_ones(self):
        from tplinkrouterc6u.common.package_enum import Connection
        ctrl, router, _ = self._controller_with_handler(None)
        device = lambda kind, name, active: SimpleNamespace(
            type=kind, hostname=name, ipaddr='192.168.1.9', macaddr='AA', active=active)
        router.get_status = lambda: SimpleNamespace(devices=[
            device(Connection.HOST_5G, 'phone', True), device(Connection.WIRED, 'pc', True),
            device(Connection.HOST_2G, 'gone', False)])
        self.assertEqual([(d['name'], d['link'], d['band']) for d in ctrl.get_devices()],
                         [('phone', 'wifi', '5 GHz'), ('pc', 'lan', '')])


class AppHonestGuardsTests(unittest.TestCase):
    def _stub_app(self):
        stub = app_mod.RouterLockApp.__new__(app_mod.RouterLockApp)
        stub.active_engine = 'tplink'
        stub.api_lock = threading.Lock()
        stub.connection = None
        stub.client = None
        stub.zte_client = None
        stub.tplink_client = mock.MagicMock()
        stub.locked_hex_target = '5'
        stub.locked_mode_target = '03'
        stub.locked_nr_list = [78]
        stub.logs = []
        stub.log = stub.logs.append
        stub.antenna_names = {'Auto  —  Automatic': '2', 'External  —  External antenna': '1'}
        stub.ant_combo = mock.MagicMock()
        stub.auto_pin_switch = mock.MagicMock()
        stub.auto_pin_active = False
        return stub

    def test_tplink_cell_lock_dmz_and_pin_are_honestly_guarded(self):
        stub = self._stub_app()
        stub.apply_sector_lock(enable=True)
        self.assertTrue(any('INCLUDE_LTE_CELL_LOCK=0' in m for m in stub.logs))

        stub.logs.clear()
        stub.apply_gaming_nat(enable=True)
        self.assertTrue(any('DMZ and UPnP' in m for m in stub.logs))

        stub.logs.clear()
        stub.enter_sim_pin()
        self.assertTrue(any('PIN/PUK' in m for m in stub.logs))

        stub.logs.clear()
        stub.enter_sim_puk()
        self.assertTrue(any('PIN/PUK' in m for m in stub.logs))

        stub.logs.clear()
        stub._save_pin_to_router('1234')
        self.assertTrue(any('PIN/PUK' in m for m in stub.logs))

        stub.logs.clear()
        stub.auto_pin_switch.get.return_value = 1
        stub.toggle_auto_pin()
        stub.auto_pin_switch.deselect.assert_called_once()
        self.assertFalse(stub.auto_pin_active)

    def test_tplink_antenna_auto_rejected_and_sim_status_interpreted(self):
        stub = self._stub_app()
        stub.ant_combo.get.return_value = 'Auto  —  Automatic'
        stub.apply_antenna_mode()
        stub.tplink_client.set_antenna_mode.assert_not_called()
        self.assertTrue(any('Internal or External' in m for m in stub.logs))

        stub.tplink_client.get_signal.return_value = {'sim_status_code': '5', 'sim_status': 'SIM unlocked. Authentication succeeded.'}
        code, pin_t, puk_t = stub._read_sim_state()
        self.assertEqual((code, pin_t, puk_t), ('5', '?', '?'))
        self.assertEqual(stub._interpret_sim_state('5')[0], 'ready')
        self.assertEqual(stub._interpret_sim_state('6')[0], 'pin')
        self.assertEqual(stub._interpret_sim_state('7')[0], 'puk')
        self.assertEqual(stub._interpret_sim_state('1')[0], 'missing')

    def test_close_active_sessions_logs_out_and_resets_lock_state(self):
        stub = self._stub_app()
        tp_mock = stub.tplink_client
        stub._close_active_sessions()
        tp_mock.close.assert_called_once()
        self.assertIsNone(stub.tplink_client)
        self.assertEqual(stub.locked_hex_target, 'AUTO')
        self.assertEqual(stub.locked_mode_target, '00')
        self.assertEqual(stub.locked_nr_list, [])

    def test_native_band_scan_guarded_for_non_tplink(self):
        stub = self._stub_app()
        stub.active_engine = 'huawei'
        stub.is_running_task = False
        stub.run_native_band_scan('4g')
        self.assertTrue(any('TP-Link NX600' in m for m in stub.logs))


class TPLinkProTelemetryAndNativeScanTests(unittest.TestCase):
    def _controller_with_handler(self, handler):
        logs = []
        router = FakeEXRouter('https://192.168.1.1', 'pw', handler=handler)
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', log_callback=logs.append, logout_cooldown=0)
        ctrl._router = router
        return ctrl, router, logs

    def test_endc_detection_per_carrier_conversions_sentinels_and_throughput(self):
        cells_payload = [
            # LTE Primary (nt=7, status=1)
            {
                'networkType': '7',
                'cellConnectionStatus': '1',
                'band': '3',
                'ARFCN': '1650',
                'PCI': '110',
                'RSRP': '-86',
                'RSRQ': '-9',
                'SNR': '180',
                'downBandWidth': '20000',
                'upBandWidth': '20000',
                'txPowerPUCCH': '145',
                'tbSize': '1250',
                'RI': '4',
                'PMI': '7',
                'CQI': '13',
                'downMCS': '24',
                'upMCS': '18',
                'numRbs': '100',
                'downlinkModType': '256QAM',
                'uplinkModType': '64QAM',
                'signalStrength': '4',
                'TAC': '4100',
            },
            # LTE Secondary CA SCell (nt=3, status=2) with 268435455 sentinels
            {
                'networkType': '3',
                'cellConnectionStatus': '2',
                'band': '1',
                'ARFCN': '100',
                'PCI': '111',
                'RSRP': '-92',
                'RSRQ': '-11',
                'SNR': '125',
                'downBandWidth': '15000',
                'upBandWidth': '268435455',
                'txPowerPUCCH': '268435455',
                'tbSize': '268435455',
                'RI': '268435455',
                'CQI': '268435455',
                'downMCS': '268435455',
                'downlinkModType': '268435455',
            },
            # NR Primary (nt=8, status=1) -> coexists with LTE primary => EN-DC
            {
                'networkType': '8',
                'cellConnectionStatus': '1',
                'band': '78',
                'ARFCN': '636000',
                'PCI': '512',
                'SSRSRP': '-81',
                'SSRSRQ': '-8',
                'SSSINR': '225',
                'downBandWidth': '100000',
                'upBandWidth': '50000',
                'txPowerPUCCH': '110',
                'tbSize': '4000',
                'RI': '4',
                'CQI': '14',
                'downMCS': '26',
                'downlinkModType': '256QAM',
            },
            # NR Secondary (nt=8, status=2)
            {
                'networkType': '8',
                'cellConnectionStatus': '2',
                'band': '77',
                'ARFCN': '650000',
                'PCI': '513',
                'SSRSRP': '-85',
                'SSRSRQ': '-9',
                'SSSINR': '190',
                'downBandWidth': '40000',
            },
        ]

        def handler(acts):
            act = acts[0]
            if act.oid == 'DEV2_LTE_LINK_CFG':
                return '{"errorcode":0}', [{'networkType': '8', 'simStatus': '5', 'connectStatus': '2'}]
            if act.oid == 'DEV2_XTP_LTE_INTF_CFG':
                return '{"errorcode":0}', [{'curRxSpeed': '5242880', 'curTxSpeed': '1048576', 'totalStatistics': '987654321'}]
            if act.oid == 'DEV2_LTE_SERVING_CELL_INFO':
                return '{"errorcode":0}', [cells_payload]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        sig = ctrl.get_signal()

        self.assertTrue(sig['is_endc'])
        self.assertTrue(sig['ca']['is_endc'])
        self.assertEqual(sig['lte_pcell']['band_label'], 'B3')
        self.assertEqual(sig['lte_pcell']['dl_bw_mhz'], 20)
        self.assertEqual(sig['lte_pcell']['ul_bw_mhz'], 20)
        self.assertEqual(sig['lte_pcell']['tx_power_pucch_dbm'], 14.5)
        self.assertEqual(sig['lte_pcell']['tb_size_bits'], 10000)
        self.assertEqual(sig['lte_pcell']['ri'], '4')
        self.assertEqual(sig['lte_pcell']['pmi'], '7')
        self.assertEqual(sig['lte_pcell']['cqi'], '13')
        self.assertEqual(sig['lte_pcell']['down_mcs'], '24')
        self.assertEqual(sig['lte_pcell']['up_mcs'], '18')
        self.assertEqual(sig['lte_pcell']['num_rbs'], '100')
        self.assertEqual(sig['lte_pcell']['downlink_mod'], '256QAM')
        self.assertEqual(sig['lte_pcell']['uplink_mod'], '64QAM')
        self.assertEqual(sig['lte_pcell']['signal_strength_pct'], 100)

        # Sentinel filtering on LTE SCell
        self.assertEqual(len(sig['lte_scells']), 1)
        sc = sig['lte_scells'][0]
        self.assertEqual(sc['dl_bw_mhz'], 15)
        self.assertIsNone(sc['ul_bw_mhz'])
        self.assertIsNone(sc['tx_power_pucch_dbm'])
        self.assertIsNone(sc['tb_size_bits'])
        self.assertIsNone(sc['ri'])
        self.assertIsNone(sc['cqi'])
        self.assertIsNone(sc['down_mcs'])
        self.assertIsNone(sc['downlink_mod'])

        # NR primary + NR secondary
        self.assertEqual(sig['nr_pcell']['dl_bw_mhz'], 100)
        self.assertEqual(sig['nr_pcell']['ul_bw_mhz'], 50)
        self.assertEqual(sig['nr_pcell']['tx_power_pucch_dbm'], 11)
        self.assertEqual(sig['nr_pcell']['tb_size_bits'], 32000)
        self.assertEqual(len(sig['nr_scells']), 1)
        self.assertEqual(sig['nr_scells'][0]['band_label'], 'n77')

        # Throughput / usage from DEV2_XTP_LTE_INTF_CFG
        self.assertEqual(sig['rx_speed'], '5242880')
        self.assertEqual(sig['tx_speed'], '1048576')
        self.assertEqual(sig['total_statistics'], '987654321')

        # Compact UI summary formatting (EN-DC + BW + RI/CQI/mod + Rx/Tx)
        unified = app_mod.RouterLockApp._unify_signal(sig, sig['locked_hex'])
        rf_text = app_mod.RouterLockApp._format_rf_detail(unified)
        self.assertIn('[EN-DC]', rf_text)
        self.assertIn('B3(20MHz)+B1(15MHz)', rf_text)
        self.assertIn('n78(100MHz)+n77(40MHz)', rf_text)
        self.assertIn('RI:4', rf_text)
        self.assertIn('CQI:13', rf_text)
        self.assertIn('256QAM', rf_text)
        self.assertIn('Rx/Tx: 5.2 MB/s / 1.0 MB/s', rf_text)
        # Non-TP-Link minimal signal dict yields empty RF detail bar
        self.assertEqual(app_mod.RouterLockApp._format_rf_detail({'band_disp': 'B3'}), '')

    def test_scan_native_bands_4g_5g_success_and_band_list_parsing(self):
        for target, expected_action, raw_band_list in (
            ('4g', '3', 'B1,STC,42001,1;B3,STC,42001,1;B40,Mobily,42003,0'),
            ('5g', '4', 'N78N,STC,42001,1;N77,Zain,42004,0'),
        ):
            polls = iter([
                {'status': '0', 'failCode': '0', 'bandList': ''},  # IDLE
                {'status': '1', 'failCode': '0', 'bandList': ''},  # SEARCHING
                {'status': '2', 'failCode': '0', 'bandList': raw_band_list},  # SUCC
            ])
            actions_sent = []
            progress_events = []

            def handler(acts):
                act = acts[0]
                self.assertEqual(act.oid, 'DEV2_LTE_BAND_SEARCH')
                self.assertEqual(act.stack, tp.LTE_STACK)
                if act.type == FakeActItem.SET:
                    actions_sent.append(json.loads('{' + ','.join(act.attrs) + '}'))
                    return '{"errorcode":0}', [None]
                self.assertEqual(act.attrs, [])
                return '{"errorcode":0}', [next(polls)]

            ctrl, _, _ = self._controller_with_handler(handler)
            res = ctrl.scan_native_bands(
                target=target, poll_interval=0, initial_delay=0, max_attempts=10,
                on_progress=lambda a, m, s: progress_events.append((a, s)),
            )
            self.assertEqual(actions_sent, [{'action': expected_action}])
            self.assertEqual(progress_events, [(1, 'IDLE'), (2, 'SEARCHING'), (3, 'SUCC')])
            self.assertEqual(res['status'], 'SUCC')
            if target == '4g':
                self.assertEqual([b['band'] for b in res['bands']], ['B1', 'B3', 'B40'])
                self.assertEqual([b['band'] for b in res['current_isp_bands']], ['B1', 'B3'])
                self.assertFalse(res['bands'][2]['current_isp'])
            else:
                # Preserves raw NR token ('N78N') without stripping suffix
                self.assertEqual([b['band'] for b in res['bands']], ['N78N', 'N77'])
                self.assertEqual([b['band'] for b in res['current_isp_bands']], ['N78N'])

    def test_scan_native_bands_fail_codes_1_to_5(self):
        for code, expected_text in (
            ('1', 'Searching timeout'),
            ('2', 'Command request failed'),
            ('3', 'Command response failed'),
            ('4', 'No valid result'),
            ('5', 'Internal error'),
        ):
            def handler(acts):
                if acts[0].type == FakeActItem.SET:
                    return '{"errorcode":0}', [None]
                return '{"errorcode":0}', [{'status': '3', 'failCode': code, 'bandList': ''}]

            ctrl, _, _ = self._controller_with_handler(handler)
            with self.assertRaises(tp.TPLinkActError) as ctx:
                ctrl.scan_native_bands(target='4g', poll_interval=0, initial_delay=0, max_attempts=5)
            self.assertEqual(ctx.exception.code, code)
            self.assertIn(expected_text, str(ctx.exception))

    def test_scan_native_bands_cancelling_treated_as_nonterminal_timeout(self):
        def handler(acts):
            if acts[0].type == FakeActItem.SET:
                return '{"errorcode":0}', [None]
            return '{"errorcode":0}', [{'status': '4', 'failCode': '0', 'bandList': ''}]  # CANCELLING

        ctrl, _, _ = self._controller_with_handler(handler)
        with self.assertRaises(tp.TPLinkActError) as ctx:
            ctrl.scan_native_bands(target='5g', poll_interval=0, initial_delay=0, max_attempts=3)
        self.assertEqual(ctx.exception.code, 'SCAN_TIMEOUT')
        self.assertIn('CANCELLING', str(ctx.exception))


class LiveNX600RegressionFixesTests(unittest.TestCase):
    def test_with_session_recovers_from_remote_disconnected_without_logout(self):
        import http.client
        import requests

        first_router = FakeEXRouter('https://192.168.1.1', 'pw')
        first_router.req = mock.MagicMock()
        second_router = FakeEXRouter('https://192.168.1.1', 'pw')

        logs = []
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', log_callback=logs.append, logout_cooldown=0)
        ctrl._router = first_router
        reopen_calls = []

        def fake_open():
            reopen_calls.append(1)
            return second_router

        ctrl._open_authorized_router = fake_open

        attempts = []

        def op(router):
            attempts.append(router)
            if router is first_router:
                raise requests.exceptions.ConnectionError(
                    'Connection aborted.',
                    http.client.RemoteDisconnected('Remote end closed connection without response'),
                )
            return 'recovered-ok'

        result = ctrl._with_session(op)
        self.assertEqual(result, 'recovered-ok')
        self.assertEqual(len(reopen_calls), 1)
        self.assertEqual(attempts, [first_router, second_router])
        # Dead socket must be discarded without calling logout()
        self.assertEqual(first_router.logged_out, 0)
        first_router.req.close.assert_called_once()
        self.assertIs(ctrl._router, second_router)

    def test_parse_serving_cells_filters_empty_stubs_and_format_rf_detail_filters_0mhz_scells(self):
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', logout_cooldown=0)
        raw_cells = [
            # Empty stubs that NX600 firmware emits
            {'networkType': '-1', 'cellConnectionStatus': '1', 'band': '3', 'RSRP': '-90'},
            {'networkType': '3', 'cellConnectionStatus': '0', 'band': '3', 'RSRP': '-90'},
            {'networkType': '8', 'cellConnectionStatus': '2', 'band': '0', 'SSRSRP': '-85'},
            {'networkType': '3', 'cellConnectionStatus': '1', 'band': '', 'RSRP': '-90'},
            # Valid LTE PCELL + NR PCELL + inactive 0MHz NR SCell stub
            {
                'networkType': '7', 'cellConnectionStatus': '1', 'band': '3',
                'RSRP': '-88', 'RSRQ': '-10', 'SNR': '150', 'downBandWidth': '20000',
            },
            {
                'networkType': '8', 'cellConnectionStatus': '1', 'band': '77',
                'SSRSRP': '-80', 'SSRSRQ': '-8', 'SSSINR': '200', 'downBandWidth': '100000',
            },
            {
                'networkType': '8', 'cellConnectionStatus': '2', 'band': '77',
                'SSRSRP': '-80', 'SSRSRQ': '-8', 'SSSINR': '200', 'downBandWidth': '0',
            },
        ]
        parsed = ctrl._parse_serving_cells(raw_cells)
        # 4 empty stubs dropped; 3 remaining (LTE B3, NR n77 100MHz, NR n77 0MHz stub)
        self.assertEqual(len(parsed), 3)
        self.assertEqual([c['band_label'] for c in parsed], ['B3', 'n77', 'n77'])

        # _format_rf_detail must drop the 0MHz SCell stub and format human-readable throughput
        rf_text = app_mod.RouterLockApp._format_rf_detail({
            'is_endc': True,
            'lte_pcell': parsed[0],
            'lte_scells': [],
            'nr_pcell': parsed[1],
            'nr_scells': [parsed[2]],
            'rx_speed': '26638345',
            'tx_speed': '525789',
        })
        self.assertIn('[EN-DC]', rf_text)
        self.assertIn('LTE: B3(20MHz)', rf_text)
        self.assertIn('NR: n77(100MHz)', rf_text)
        self.assertNotIn('(0MHz)', rf_text)
        self.assertNotIn('n77(100MHz)+n77', rf_text)
        self.assertIn('Rx/Tx: 26.6 MB/s / 525.8 KB/s', rf_text)

    def test_format_throughput_units(self):
        self.assertEqual(app_mod.format_throughput(26638345), '26.6 MB/s')
        self.assertEqual(app_mod.format_throughput('525789'), '525.8 KB/s')
        self.assertEqual(app_mod.format_throughput('1502'), '1.5 KB/s')
        self.assertEqual(app_mod.format_throughput('1847'), '1.8 KB/s')
        self.assertEqual(app_mod.format_throughput('512'), '512 B/s')
        self.assertEqual(app_mod.format_throughput(0), '0 B/s')
        self.assertEqual(app_mod.format_throughput(None), '0 B/s')

    def test_worker_task_logs_error_and_resets_is_running_task(self):
        import requests

        stub = app_mod.RouterLockApp.__new__(app_mod.RouterLockApp)
        stub.active_engine = 'tplink'
        stub.is_running_task = False
        stub.chk_4g_vars = {3: mock.MagicMock(get=mock.MagicMock(return_value=1))}
        stub.chk_5g_vars = {}
        stub.mode_names = {'00': '00'}
        stub.mode_combo = mock.MagicMock(get=mock.MagicMock(return_value='00'))
        stub.logs = []
        stub.log = stub.logs.append
        stub.telemetry = None
        stub.apply_band_raw = mock.MagicMock(side_effect=requests.exceptions.ConnectionError('socket dropped'))

        # Run the spawned worker thread synchronously by patching Thread
        created_threads = []
        orig_thread = threading.Thread

        class SyncThread:
            def __init__(self, target=None, daemon=None):
                self._target = target
                created_threads.append(self)

            def start(self):
                self._target()

        with mock.patch.object(app_mod.threading, 'Thread', SyncThread):
            stub.lock_custom_checkboxes()

        self.assertEqual(len(created_threads), 1)
        self.assertFalse(stub.is_running_task)
        self.assertTrue(any('socket dropped' in m for m in stub.logs))
        self.assertIsNot(orig_thread, SyncThread)


class TPLinkV620FeaturesTests(unittest.TestCase):
    def _controller_with_handler(self, handler):
        logs = []
        router = FakeEXRouter('https://192.168.1.1', 'pw', handler=handler)
        ctrl = tp.TPLinkController('192.168.1.1', 'pw', log_callback=logs.append, logout_cooldown=0)
        ctrl._router = router
        return ctrl, router, logs

    def test_9804_error_code_mapped_and_raised(self):
        self.assertEqual(tp.ACT_ERROR_CODES['9804'], 'CMM_OBJECT_NOT_SUPPORTED')

        def handler(acts):
            return '{"errorcode":9804}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        with self.assertRaises(tp.TPLinkActError) as ctx:
            ctrl._with_session(
                lambda r: ctrl._exec_act(r, FakeActItem.GET, 'DEV2_UNKNOWN_OBJ', tp.PSTACK, [], require_data=True)
            )
        self.assertEqual(ctx.exception.code, '9804')
        self.assertIn('CMM_OBJECT_NOT_SUPPORTED', str(ctx.exception))

    def test_get_device_info_reads_pstack_and_omits_sensitive_fields(self):
        def handler(acts):
            act = acts[0]
            self.assertEqual(act.oid, 'DEV2_DEV_INFO')
            self.assertEqual(act.stack, tp.PSTACK)
            return '{"errorcode":0}', [{
                'modelName': 'Archer NX200',
                'hardwareVersion': 'Archer NX200 v2.0 00000000',
                'softwareVersion': '1.3.0 3.0.0 v60e0.0',
                'LTE_SoftwareVersion': '01.002.03',
                'X_TP_ProductID': '0x001234',
                'serialNumber': 'SECRET_SERIAL_123',
                'macAddress': 'AA:BB:CC:DD:EE:FF',
            }]

        ctrl, _, logs = self._controller_with_handler(handler)
        info = ctrl.get_device_info()
        self.assertEqual(info['model_name'], 'Archer NX200')
        self.assertEqual(info['hardware_version'], 'Archer NX200 v2.0 00000000')
        self.assertEqual(info['software_version'], '1.3.0 3.0.0 v60e0.0')
        self.assertEqual(info['lte_software_version'], '01.002.03')
        self.assertEqual(info['product_id'], '0x001234')
        self.assertNotIn('serialNumber', info)
        self.assertNotIn('macAddress', info)
        self.assertFalse(any('SECRET_SERIAL_123' in line for line in logs))
        self.assertFalse(any('AA:BB:CC:DD:EE:FF' in line for line in logs))

    def test_reattach_wan_fw130_connect_status_4_and_1(self):
        # FW 1.3.0: connectStatus='4' is connected, '1' is disconnected (must not be treated as connected)
        link_states = iter(['4', '1', '1', '4'])
        writes = []

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET and act.oid == 'DEV2_LTE_WAN_CFG':
                writes.append(json.loads('{' + ','.join(act.attrs) + '}'))
                return '{"errorcode":0}', [None]
            if act.type == FakeActItem.GET and act.oid == 'DEV2_LTE_LINK_CFG':
                return '{"errorcode":0}', [{'connectStatus': next(link_states, '4')}]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        ok = ctrl.reattach_wan(drop_timeout=1.0, reconnect_timeout=1.0, poll_interval=0)
        self.assertTrue(ok)
        self.assertEqual(writes, [
            {'dataSwitchStatusBackup': '0', 'profileAction': '0'},
            {'dataSwitchStatusBackup': '1', 'profileAction': '0'},
        ])

        # If router stays stuck at '1' (disconnected), reattach_wan must return False
        def stuck_handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET:
                return '{"errorcode":0}', [None]
            if act.oid == 'DEV2_LTE_LINK_CFG':
                return '{"errorcode":0}', [{'connectStatus': '1'}]
            return '{"errorcode":0}', [{}]

        ctrl2, _, _ = self._controller_with_handler(stuck_handler)
        self.assertFalse(ctrl2.reattach_wan(drop_timeout=0.0, reconnect_timeout=0.0, poll_interval=0))

    def test_wait_for_attach_require_nr(self):
        polls = iter([
            ('1', []),
            ('4', [{'networkType': '7', 'cellConnectionStatus': '1', 'band': '3', 'PCI': '110', 'RSRP': '-88'}]),
            ('4', [
                {'networkType': '7', 'cellConnectionStatus': '1', 'band': '3', 'PCI': '110', 'RSRP': '-88'},
                {'networkType': '8', 'cellConnectionStatus': '1', 'band': '77', 'PCI': '512', 'SSRSRP': '-80'},
            ]),
        ])
        current = [None]

        def handler(acts):
            act = acts[0]
            if act.oid == 'DEV2_LTE_LINK_CFG':
                current[0] = next(polls)
                return '{"errorcode":0}', [{'connectStatus': current[0][0]}]
            if act.oid == 'DEV2_LTE_SERVING_CELL_INFO':
                return '{"errorcode":0}', [current[0][1]]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        res = ctrl.wait_for_attach(require_nr=True, timeout=5.0, poll_interval=0)
        self.assertTrue(res['connected'])
        self.assertEqual(res['connect_status'], '4')
        self.assertTrue(res['nr_attached'])

    def test_scan_native_bands_survives_read_timeout_and_restores_socket_timeout(self):
        import requests

        polls = iter([
            requests.exceptions.ReadTimeout('read timed out'),
            {'status': '2', 'failCode': '0', 'bandList': 'N77,STC,42001,1;N78,STC,42001,1'},
        ])

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET:
                return '{"errorcode":0}', [None]
            nxt = next(polls)
            if isinstance(nxt, Exception):
                raise nxt
            return '{"errorcode":0}', [nxt]

        ctrl, router, _ = self._controller_with_handler(handler)
        router.timeout = 12.0
        router.req = SimpleNamespace(timeout=12.0)

        res = ctrl.scan_native_bands(target='5g', poll_interval=0, initial_delay=0, max_attempts=5, request_timeout=28.0)
        self.assertEqual(res['status'], 'SUCC')
        self.assertEqual([b['band'] for b in res['bands']], ['N77', 'N78'])
        # Session must remain intact and original socket timeouts must be restored in finally
        self.assertIs(ctrl._router, router)
        self.assertEqual(router.timeout, 12.0)
        self.assertEqual(router.req.timeout, 12.0)

    def test_fullcone_nat_read_write_and_readback(self):
        state = {'nat': '0', 'wan': '0'}

        def handler(acts):
            act = acts[0]
            if act.oid == 'DEV2_NAT_INTFSET':
                if act.type == FakeActItem.SET:
                    state['nat'] = json.loads('{' + ','.join(act.attrs) + '}')['X_TP_FullconeNATEnabled']
                    return '{"errorcode":0}', [None]
                return '{"errorcode":0}', [[{'__stack': '1,0,0,0,0,0', 'interface': 'WAN_LTE', 'X_TP_FullconeNATEnabled': state['nat']}]]
            if act.oid == 'DEV2_ADT_WAN':
                if act.type == FakeActItem.SET:
                    state['wan'] = json.loads('{' + ','.join(act.attrs) + '}')['fullconeNATEnabled']
                    return '{"errorcode":0}', [None]
                return '{"errorcode":0}', [[{'__stack': '1,0,0,0,0,0', 'connStatusV4': 'Connected', 'fullconeNATEnabled': state['wan']}]]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        before = ctrl.get_fullcone_nat()
        self.assertTrue(before['supported'])
        self.assertFalse(before['enabled'])

        res = ctrl.set_fullcone_nat(True)
        self.assertTrue(res['enabled'])
        self.assertEqual(state, {'nat': '1', 'wan': '1'})

    def test_iqos_status_and_full_attribute_disable(self):
        iqos_obj = {
            '__stack': '0,0,0,0,0,0',
            'enable': '1',
            'upBand': '100000',
            'downBand': '500000',
            'ruleList': '',
            'highPrior': '60',
            'midPrior': '30',
            'lowPrior': '10',
            'upTotalBW': '100000',
        }
        sent_payloads = []

        def handler(acts):
            act = acts[0]
            self.assertEqual(act.oid, 'DEV2_IQOS')
            self.assertEqual(act.stack, tp.PSTACK)
            if act.type == FakeActItem.SET:
                data = json.loads('{' + ','.join(act.attrs) + '}')
                sent_payloads.append(data)
                iqos_obj.update(data)
                return '{"errorcode":0}', [None]
            return '{"errorcode":0}', [dict(iqos_obj)]

        ctrl, _, _ = self._controller_with_handler(handler)
        st = ctrl.get_iqos_status()
        self.assertTrue(st['supported'])
        self.assertTrue(st['enabled'])

        out = ctrl.disable_iqos()
        self.assertFalse(out['enabled'])
        self.assertEqual(len(sent_payloads), 1)
        sent = sent_payloads[0]
        for key in ('enable', 'upBand', 'downBand', 'ruleList', 'highPrior', 'midPrior', 'lowPrior'):
            self.assertIn(key, sent)
        self.assertNotIn('__stack', sent)
        self.assertEqual(sent['enable'], '0')

    def test_wifi_5ghz_health_masks_mac_flags_weak_and_updates_settings(self):
        radio_5g = {
            '__stack': '2,0,0,0,0,0',
            'operatingFrequencyBand': '5GHz',
            'channel': '44',
            'autoChannelEnable': '0',
            'operatingChannelBandwidth': '80MHz',
            'transmitPower': '100',
        }
        ap_5g = {
            '__stack': '2,1,0,0,0,0',
            'OFDMAEnable': '0',
            'MUMIMOEnable': '1',
            'TWTEnable': '0',
            'BSSColorEnable': '1',
            'X_TP_TxBFEnable': '1',
        }
        assocs = [
            {
                'X_TP_HostName': 'Quest3S',
                'MACAddress': 'AA:BB:CC:DD:EE:FF',
                'signalStrength': '-77',
                'lastDataDownlinkRate': '144000',
                'lastDataUplinkRate': '1000',
            },
            {
                'X_TP_HostName': 'Desktop',
                'MACAddress': '11:22:33:44:55:66',
                'signalStrength': '-54',
                'lastDataDownlinkRate': '1201000',
                'lastDataUplinkRate': '960000',
            },
        ]

        def handler(acts):
            act = acts[0]
            if act.oid == 'DEV2_WIFI_RADIO':
                if act.type == FakeActItem.SET:
                    radio_5g.update(json.loads('{' + ','.join(act.attrs) + '}'))
                    return '{"errorcode":0}', [None]
                return '{"errorcode":0}', [[dict(radio_5g)]]
            if act.oid == 'DEV2_WIFI_AP':
                if act.type == FakeActItem.SET:
                    ap_5g.update(json.loads('{' + ','.join(act.attrs) + '}'))
                    return '{"errorcode":0}', [None]
                return '{"errorcode":0}', [[dict(ap_5g)]]
            if act.oid == 'DEV2_WIFI_ASSOC_DEV':
                return '{"errorcode":0}', [assocs]
            return '{"errorcode":0}', [{}]

        ctrl, _, _ = self._controller_with_handler(handler)
        health = ctrl.get_wifi_5ghz_health()
        self.assertTrue(health['supported'])
        self.assertEqual(health['weak_count'], 1)
        self.assertEqual(health['clients'][0]['mac_masked'], 'AA:BB:**:**:EE:FF')
        self.assertTrue(health['clients'][0]['weak_signal'])
        self.assertFalse(health['clients'][1]['weak_signal'])
        self.assertEqual(health['clients'][1]['dl_phy_mbps'], 1201.0)

        updated = ctrl.set_wifi_5ghz_settings(ofdma=True, bandwidth='80MHz', channel='44')
        self.assertTrue(updated['ofdma'])
        self.assertEqual(updated['bandwidth'], '80MHz')
        self.assertEqual(updated['channel'], '44')


if __name__ == '__main__':
    unittest.main()
