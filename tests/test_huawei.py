"""Offline unit tests for routers/huawei.py using sanitized H155-383 fixtures."""

import ast
import logging
import pathlib
import unittest
from types import SimpleNamespace
from unittest import mock

from ds1_router_lock import app as app_mod
from ds1_router_lock.routers import huawei as hw
from ds1_router_lock.signal_utils import hex_to_band_numbers, parse_db_num


class FakeHiLinkError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class FakeCookieJar:
    def __init__(self):
        self.cookies = {}

    def set(self, k, v):
        self.cookies[k] = v


class FakeConnection:
    """Minimal mock of huawei_lte_api.Connection."""

    def __init__(self, url, username=None, password=None, timeout=10,
                 get_handler=None, post_handler=None, has_user_session=True):
        self.url = url
        self.username = username
        self.password = password
        self.timeout = timeout
        self.user_session = object() if (has_user_session and (username or password)) else None
        self.closed = False
        self.get_calls = []
        self.post_calls = []
        self.requests_session = SimpleNamespace(cookies=FakeCookieJar())
        self.request_verification_tokens = ['tok_one', 'tok_two']
        self._get_handler = get_handler
        self._post_handler = post_handler

    def get(self, endpoint):
        self.get_calls.append(endpoint)
        if self._get_handler:
            return self._get_handler(endpoint)
        if endpoint == 'user/state-login':
            return {'State': '0', 'userlevel': '2', 'password_type': '4'}
        return {}

    def post_set(self, endpoint, data):
        self.post_calls.append((endpoint, dict(data)))
        if self._post_handler:
            return self._post_handler(endpoint, data)
        return 'OK'

    def close(self):
        self.closed = True


class FakeClient:
    """Minimal mock of huawei_lte_api.Client wrapping FakeConnection."""

    def __init__(self, conn, *, signal_fn=None, sms_list_fn=None, send_sms_fn=None,
                 pin_status_fn=None, pin_simlock_fn=None, pin_operate_fn=None,
                 pin_save_fn=None):
        self._conn = conn
        self.logout_called = False
        self.user = SimpleNamespace(logout=self._logout)
        self.device = SimpleNamespace(signal=signal_fn or (lambda: conn.get('device/signal')))
        self.sms = SimpleNamespace(
            get_sms_list=sms_list_fn or (lambda *a, **kw: conn.get('sms/sms-list')),
            send_sms=send_sms_fn or (lambda phones, msg: conn.post_set('sms/send-sms', {'Phones': phones})),
        )
        self.pin = SimpleNamespace(
            status=pin_status_fn or (lambda: conn.get('pin/status')),
            simlock=pin_simlock_fn or (lambda: conn.get('pin/simlock')),
            operate=pin_operate_fn or (lambda op, **kw: conn.post_set('pin/operate', {'OperateType': op})),
            save_pin=pin_save_fn or (lambda: conn.get('pin/save-pin')),
        )

    def _logout(self):
        self.logout_called = True


# Sanitized H155-383 fixtures from h155_383_api_report.md (§3.1, §3.8, §6.1)
H155_SIGNAL_ROUND1 = {
    'pci': '119',
    'cell_id': 'REDACTED_CID',
    'tac': 'REDACTED_TAC',
    'enodeb_id': 'REDACTED_ENB',
    'band': '20MHz@9310(B28) + 100MHz@640704(N77) + 80MHz@462270(N40)',
    'bandInfo': 'B28',
    'rsrp': '-89dBm',
    'rsrq': '-11.5dB',
    'rssi': '-55dBm',
    'sinr': '-2dB',
    'mode': '7',
    'earfcn': 'DL:9310 UL:27310',
    'dlbandwidth': '20MHz',
    'ulbandwidth': '20MHz',
    'transmode': 'TM[4]',
    'cqi0': '5',
    'dl_mcs': 'mcsDownCarrier1Code0:0 mcsDownCarrier1Code1:0',
    'ul_mcs': 'mcsUpCarrier1:16',
    'nrearfcn': '640704',
    'nrrsrp': '-87dBm',
    'nrrsrq': '-10.0dB',
    'nrsinr': '21dB',
    'nrulbandwidth': '100MHz',
    'nrdlbandwidth': '100MHz',
    'nrrank': '2',
    'nrcqi0': '8',
    'nrdlmcs': 'NRmcsDownCarrier1Code0:12 NRmcsDownCarrier1Code1:NA',
    'nrulmcs': 'NRmcsUpCarrier1:10',
    'scc_pci': '364',
}

H155_SECCELL_ROUND1 = {
    'lteseccell_list': '',
    'nrseccell_list': (
        '640704,N77,100MHz,364,-87dBm,-10dB,-64dBm,21dB;'
        '462270,N40,80MHz,364,-99dBm,-11dB,-70dBm,7dB;'
    ),
}

H155_SECCELL_ROUND2 = {
    'lteseccell_list': '',
    'nrseccell_list': '640704,N77,100MHz,364,-87dBm,-10dB,-64dBm,20dB;',
}

H155_NBRCELL_ROUND1 = {
    'nbrcell_ltelist': (
        '9310,B28,245,-89dBm,-11dB,-58dBm,--;'
        '9310,B28,120,-95dBm,-13dB,-64dBm,--;'
    ),
    'nbrcell_nrlist': '',
}

H155_STATUS_ROUND1 = {
    'ConnectionStatus': '901',
    'CurrentNetworkType': '19',
    'CurrentNetworkTypeEx': '101',
    'ServiceStatus': '2',
    'SimStatus': '1',
    'EndcStatus': '1',
    'endcRestrictedStatus': '0',
    'SignalIconNr': '5',
}

H155_NET_MODE = {
    'NetworkMode': '00',
    'NetworkBand': '0',
    'LTEBand': '7A0080800D5',
    'networkOption': '0',
    'LTEBandOption': '0',
}


class HuaweiSessionAndErrorTests(unittest.TestCase):
    def test_huawei_module_has_zero_tkinter_imports(self):
        path = pathlib.Path(__file__).resolve().parent.parent / 'ds1_router_lock' / 'routers' / 'huawei.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split('.')[0])
        self.assertNotIn('tkinter', imported)
        self.assertNotIn('customtkinter', imported)

    def test_user_session_connect_close_and_logger_guard(self):
        # Set huawei_lte_api logger to DEBUG beforehand; connect() must raise it to >= INFO
        lib_logger = logging.getLogger('huawei_lte_api')
        lib_logger.setLevel(logging.DEBUG)

        created_conns = []

        def conn_factory(url, username=None, password=None, timeout=10):
            c = FakeConnection(url, username=username, password=password, timeout=timeout)
            created_conns.append(c)
            return c

        ctrl = hw.HuaweiController(
            '192.168.8.1', 'secret',
            connection_factory=conn_factory,
            client_factory=FakeClient,
        )
        self.assertTrue(ctrl.connect())
        self.assertGreaterEqual(lib_logger.level, logging.INFO)
        self.assertEqual(len(created_conns), 1)
        self.assertEqual(created_conns[0].username, 'admin')
        self.assertEqual(created_conns[0].password, 'secret')
        self.assertIsNotNone(created_conns[0].user_session)
        # Queued two-token CSRF rotation must remain untouched
        self.assertEqual(created_conns[0].request_verification_tokens, ['tok_one', 'tok_two'])

        ctrl.close()
        self.assertTrue(created_conns[0].closed)
        self.assertIsNone(ctrl.connection)

    def test_legacy_sestok_cookie_shim_preserves_token_queue(self):
        def get_handler(ep):
            if ep == 'webserver/SesTokInfo':
                return {'SesInfo': 'SessionID=abc123', 'TokInfo': 'should_not_clobber'}
            if ep == 'user/state-login':
                return {'State': '0'}
            return {}

        created = []
        ctrl = hw.HuaweiController(
            '192.168.8.1', 'secret',
            allow_legacy_sestok_cookie=True,
            connection_factory=lambda u, **kw: created.append(FakeConnection(u, get_handler=get_handler, **kw)) or created[-1],
            client_factory=FakeClient,
        )
        ctrl.connect()
        self.assertEqual(created[0].requests_session.cookies.cookies.get('SessionID'), 'abc123')
        self.assertEqual(created[0].request_verification_tokens, ['tok_one', 'tok_two'])

    def test_100003_caches_permission_gated_without_relogin(self):
        connect_count = [0]
        endpoint_hits = [0]

        def get_handler(ep):
            if ep == 'user/state-login':
                return {'State': '0'}
            if ep == 'net/m-net-mode':
                endpoint_hits[0] += 1
                raise FakeHiLinkError('100003: No rights', 100003)
            return {}

        def conn_factory(url, **kw):
            connect_count[0] += 1
            return FakeConnection(url, get_handler=get_handler, **kw)

        ctrl = hw.HuaweiController('192.168.8.1', 'pw', connection_factory=conn_factory, client_factory=FakeClient)
        ctrl.connect()
        self.assertEqual(connect_count[0], 1)

        with self.assertRaises(hw.HuaweiPermissionError) as ctx:
            ctrl._call('net/m-net-mode', lambda c, _: c.get('net/m-net-mode'))
        self.assertEqual(ctx.exception.code, '100003')
        self.assertEqual(connect_count[0], 1)  # NO re-login on 100003
        self.assertEqual(ctrl.get_capability('net/m-net-mode'), 'E')

        # Second call hits capability cache directly — zero network requests
        with self.assertRaises(hw.HuaweiPermissionError):
            ctrl._call('net/m-net-mode', lambda c, _: c.get('net/m-net-mode'))
        self.assertEqual(endpoint_hits[0], 1)

    def test_125002_triggers_bounded_reauth_and_108006_aborts_immediately(self):
        connect_count = [0]
        fail_first = [True]

        def get_handler(ep):
            if ep == 'user/state-login':
                return {'State': '0'}
            if ep == 'net/net-mode':
                if fail_first[0]:
                    fail_first[0] = False
                    raise FakeHiLinkError('125002: CSRF error', 125002)
                return dict(H155_NET_MODE)
            return {}

        def conn_factory(url, **kw):
            connect_count[0] += 1
            return FakeConnection(url, get_handler=get_handler, **kw)

        ctrl = hw.HuaweiController('192.168.8.1', 'pw', connection_factory=conn_factory, client_factory=FakeClient)
        ctrl.connect()
        mode = ctrl.get_net_mode()
        self.assertEqual(mode['LTEBand'], '7A0080800D5')
        self.assertEqual(connect_count[0], 2)  # initial + 1 bounded re-auth

        # 108006 / 108007 must abort immediately on connect with HuaweiAuthError
        for code in (108006, 108007):
            attempts = [0]

            def bad_conn(url, **kw):
                attempts[0] += 1
                raise FakeHiLinkError(f'{code}: credential error', code)

            c2 = hw.HuaweiController('192.168.8.1', 'bad', connection_factory=bad_conn, client_factory=FakeClient)
            with self.assertRaises(hw.HuaweiAuthError) as ctx:
                c2.connect()
            self.assertEqual(ctx.exception.code, str(code))
            self.assertEqual(attempts[0], 1)


class HuaweiTelemetryAndBandTests(unittest.TestCase):
    def _make_controller(self, get_map, post_handler=None, switches=None):
        def get_handler(ep):
            if ep == 'user/state-login':
                return {'State': '0'}
            if ep == 'net/net-feature-switch' and switches is not None:
                return dict(switches)
            val = get_map.get(ep)
            if callable(val):
                return val(ep)
            if isinstance(val, Exception):
                raise val
            return dict(val) if isinstance(val, dict) else {}

        conns = []
        ctrl = hw.HuaweiController(
            '192.168.8.1', 'pw',
            model_type='brovi_new',
            auto_hex='7a0080800d5',
            connection_factory=lambda u, **kw: conns.append(
                FakeConnection(u, get_handler=get_handler, post_handler=post_handler, **kw)
            ) or conns[-1],
            client_factory=FakeClient,
        )
        ctrl.connect()
        return ctrl, conns[-1]

    def test_h155_multi_round_ca_endc_and_neighbors(self):
        seccell_ref = {'data': H155_SECCELL_ROUND1}
        ctrl, _ = self._make_controller({
            'device/signal': H155_SIGNAL_ROUND1,
            'device/seccellinfo': lambda _ep: dict(seccell_ref['data']),
            'device/nbrcellinfo': H155_NBRCELL_ROUND1,
            'monitoring/status': H155_STATUS_ROUND1,
        })

        # Round 1: B28 anchor + n77 (100MHz) + n40 (80MHz), empty LTE SCells
        sig1 = ctrl.get_signal()
        self.assertEqual(sig1['primary_b'], '28')
        self.assertEqual(sig1['band'], 'B28 + n77 + n40')
        self.assertEqual(sig1['earfcn'], '9310')
        self.assertEqual(sig1['pci'], '119')
        self.assertEqual(sig1['rsrq_4g'], '-11.5dB')
        self.assertEqual(parse_db_num(sig1['rsrq_4g']), -11.5)
        self.assertEqual(sig1['rsrp_5g'], '-87dBm')
        self.assertEqual(sig1['rsrq_5g'], '-10dB')
        self.assertEqual(sig1['sinr_5g'], '21dB')
        self.assertEqual(sig1['nrrank'], '2')
        self.assertEqual(sig1['nrcqi0'], '8')
        self.assertEqual(sig1['transmode'], 'TM[4]')
        self.assertEqual(sig1['endc_status'], '1')
        self.assertTrue(sig1['is_endc'])
        self.assertFalse(sig1['lte_ca_reported'])
        self.assertEqual(sig1['lte_scells'], [])
        self.assertEqual(sig1['nr_pcell']['band_label'], 'n77')
        self.assertEqual(sig1['nr_pcell']['dl_bw_mhz'], 100)
        self.assertEqual(len(sig1['nr_scells']), 1)
        # n40 retains its own weaker RSRP/SINR (never inherits n77)
        self.assertEqual(sig1['nr_scells'][0]['band_label'], 'n40')
        self.assertEqual(sig1['nr_scells'][0]['rsrp'], '-99dBm')
        self.assertEqual(sig1['nr_scells'][0]['sinr'], '7dB')
        self.assertEqual(sig1['nr_scells'][0]['dl_bw_mhz'], 80)
        self.assertEqual(len(sig1['neighbors']['lte']), 2)
        self.assertEqual(sig1['neighbors']['lte'][0]['pci'], '245')

        # UI RF detail formatter renders Huawei EN-DC cleanly
        unified = app_mod.RouterLockApp._unify_signal(sig1, 'B28')
        rf_bar = app_mod.RouterLockApp._format_rf_detail(unified)
        self.assertIn('[EN-DC]', rf_bar)
        self.assertIn('LTE: B28(20MHz)', rf_bar)
        self.assertIn('NR: n77(100MHz)+n40(80MHz)', rf_bar)
        self.assertIn('TM[4]', rf_bar)
        self.assertIn('NR-RI:2', rf_bar)

        # Round 2: intermittent n40 detached -> only n77 remains
        seccell_ref['data'] = H155_SECCELL_ROUND2
        sig2 = ctrl.get_signal()
        self.assertEqual(sig2['band'], 'B28 + n77')
        self.assertEqual(sig2['nr_scells'], [])
        self.assertTrue(sig2['is_endc'])

    def test_7a0080800d5_12_band_decode_no_fallback_and_nrband_guard(self):
        state = dict(H155_NET_MODE)

        def post_handler(ep, data):
            if ep == 'net/net-mode':
                state.update(data)
                return 'OK'
            raise AssertionError(f'Unexpected fallback POST to {ep}')

        ctrl, conn = self._make_controller({
            'net/net-mode': lambda _ep: dict(state),
            'net/m-net-mode': FakeHiLinkError('100003: No rights', 100003),
            'net/net-mode-ex': FakeHiLinkError('100003: No rights', 100003),
        }, post_handler=post_handler)

        res = ctrl.get_net_mode()
        self.assertEqual(res['LTEBand'], '7A0080800D5')
        self.assertEqual(
            hw.decode_lte_band_mask('7A0080800D5'),
            'B1 + B3 + B5 + B7 + B8 + B20 + B28 + B38 + B40 + B41 + B42 + B43',
        )
        self.assertNotIn('net/m-net-mode', conn.get_calls)
        self.assertNotIn('net/net-mode-ex', conn.get_calls)

        # 5G-only NR lock when NRBand is absent must fail honestly
        with self.assertRaises(hw.HuaweiUnsupportedError) as ctx:
            ctrl.apply_band('AUTO', '00', nr_bands_list=[77, 78])
        self.assertEqual(ctx.exception.code, 'NRBAND_ABSENT')

        # LTE write succeeds via net/net-mode only (no m-net-mode fallback, no speculative NRBand)
        ctrl.apply_band('8000005', '00')
        self.assertEqual(conn.post_calls, [('net/net-mode', {
            'NetworkMode': '00', 'NetworkBand': '0', 'LTEBand': '8000005', 'networkOption': '0',
        })])
        self.assertEqual(ctrl.locked_summary, 'B1 + B3 + B28')

    def test_post_net_mode_minus_1_does_not_poison_get_or_subsequent_apply_band(self):
        state = dict(H155_NET_MODE)
        logs = []

        def get_handler(ep):
            if ep == 'user/state-login':
                return {'State': '0'}
            if ep == 'net/net-feature-switch':
                return {'net_mode_enable': '0', 'lteband_switch': '0', 'imei': 'SECRET_IMEI'}
            if ep == 'net/net-mode':
                return dict(state)
            return {}

        def post_handler(ep, data):
            if ep == 'net/net-mode':
                if data.get('LTEBand') == '8000080005':
                    raise FakeHiLinkError('-1: unsupported', -1)
                state.update(data)
                return 'OK'
            raise AssertionError(f'Unexpected POST to {ep}')

        ctrl = hw.HuaweiController(
            '192.168.8.1', 'pw',
            model_type='brovi_new',
            auto_hex='7a0080800d5',
            log_callback=logs.append,
            connection_factory=lambda u, **kw: FakeConnection(
                u, get_handler=get_handler, post_handler=post_handler, **kw
            ),
            client_factory=FakeClient,
        )
        ctrl.connect()

        with self.assertRaises(hw.HuaweiUnsupportedError) as ctx:
            ctrl.apply_band('8000080005', '00', nr_bands_list=[40, 77])
        self.assertEqual(ctx.exception.code, '-1')

        # GET net/net-mode capability must stay healthy ('A'), never poisoned to 'F'
        self.assertEqual(ctrl.get_capability('net/net-mode'), 'A')

        # Safe allowlisted diagnostic line logged without sensitive fields
        diag_text = '\n'.join(logs)
        self.assertIn('net_mode_enable', diag_text)
        self.assertIn('8000080005', diag_text)
        self.assertNotIn('SECRET_IMEI', diag_text)

        # Follow-up read and valid mask write succeed immediately
        self.assertEqual(ctrl.get_net_mode()['LTEBand'], '7A0080800D5')
        ctrl.apply_band('5', '00')
        self.assertEqual(ctrl.locked_summary, 'B1 + B3')


class HuaweiControlsAndHonestGuardsTests(unittest.TestCase):
    def _make_controller(self, get_map, post_handler=None, switches=None, sms_list_fn=None):
        def get_handler(ep):
            if ep == 'user/state-login':
                return {'State': '0'}
            if ep == 'net/net-feature-switch' and switches is not None:
                return dict(switches)
            val = get_map.get(ep)
            if callable(val):
                return val(ep)
            if isinstance(val, Exception):
                raise val
            return dict(val) if isinstance(val, dict) else {}

        conns = []
        ctrl = hw.HuaweiController(
            '192.168.8.1', 'pw',
            connection_factory=lambda u, **kw: conns.append(
                FakeConnection(u, get_handler=get_handler, post_handler=post_handler, **kw)
            ) or conns[-1],
            client_factory=lambda conn: FakeClient(conn, sms_list_fn=sms_list_fn),
        )
        ctrl.connect()
        return ctrl, conns[-1]

    def test_antenna_enum_rejects_mix_checks_switch_and_maps_auto_to_3(self):
        # MIX must always be rejected
        ctrl_off, _ = self._make_controller({}, switches={'antenna_select_switch': '0'})
        with self.assertRaises(ValueError):
            ctrl_off.set_antenna_mode('mix')
        with self.assertRaises(hw.HuaweiUnsupportedError):
            ctrl_off.set_antenna_mode('auto')

        # When switch is enabled, Auto -> 3, External -> 1, Internal -> 0 (AntennaTypeEnum)
        ctrl_on, conn = self._make_controller({}, switches={'antenna_select_switch': '1'})
        res = ctrl_on.set_antenna_mode('auto')
        self.assertEqual(res['antenna_type'], 3)
        self.assertEqual(conn.post_calls[-1], ('device/antenna_set_type', {'antennasettype': '3'}))

    def test_cell_lock_100003_and_minus_1_guards(self):
        def post_100003(ep, _data):
            raise FakeHiLinkError('100003: permission denied', 100003)

        ctrl, _ = self._make_controller({}, post_handler=post_100003)
        with self.assertRaises(hw.HuaweiPermissionError) as ctx:
            ctrl.apply_cell_lock('119', '9310', enable=True)
        self.assertEqual(ctx.exception.code, '100003')
        self.assertNotIn('cell_lock_support_enable', str(ctx.exception))

        def post_minus1(ep, _data):
            raise FakeHiLinkError('-1: unsupported', -1)

        ctrl2, _ = self._make_controller({}, post_handler=post_minus1)
        with self.assertRaises(hw.HuaweiUnsupportedError) as ctx2:
            ctrl2.apply_cell_lock('119', '9310', enable=True)
        self.assertEqual(ctx2.exception.code, '-1')

    def test_reattach_wan_uses_mobile_dataswitch_only_and_polls(self):
        conn_states = iter(['902', '901'])
        ps_states = iter(['0', '1'])

        ctrl, conn = self._make_controller({
            'monitoring/status': lambda _ep: {'ConnectionStatus': next(conn_states, '901')},
            'net/csps_state': lambda _ep: {'csstate': '1', 'psstate': next(ps_states, '1')},
        })
        res = ctrl.reattach_wan(drop_timeout=1.0, reconnect_timeout=1.0, poll_interval=0)
        self.assertTrue(res['ok'])
        self.assertEqual(conn.post_calls, [
            ('dialup/mobile-dataswitch', {'dataswitch': '0'}),
            ('dialup/mobile-dataswitch', {'dataswitch': '1'}),
        ])

    def test_dmz_upnp_reports_partial_failure_honestly(self):
        def post_handler(ep, data):
            if ep == 'security/upnp':
                raise FakeHiLinkError('100003: no rights', 100003)
            return 'OK'

        ctrl, _ = self._make_controller({'security/dmz': {'DmzStatus': '1'}}, post_handler=post_handler)
        res = ctrl.set_dmz_upnp('192.168.8.100', enable=True)
        self.assertTrue(res['dmz']['ok'])
        self.assertFalse(res['upnp']['ok'])
        self.assertEqual(res['upnp']['code'], '100003')

    def test_sms_messages_none_and_100005_125003_honest_errors(self):
        # Messages=None must return [] cleanly (no AttributeError)
        ctrl_empty, _ = self._make_controller({}, sms_list_fn=lambda *a, **kw: {'Messages': None})
        self.assertEqual(ctrl_empty.get_sms_list(), [])

        # 100005 / 125003 must raise clear HuaweiError noting sms-list-phone/contact gap
        for err_code in (100005, 125003):
            def fail_sms(*_a, _c=err_code, **_kw):
                raise FakeHiLinkError(f'{_c}: sms-list error', _c)

            ctrl_err, _ = self._make_controller({}, sms_list_fn=fail_sms)
            with self.assertRaises(hw.HuaweiError) as ctx:
                ctrl_err.get_sms_list()
            self.assertEqual(ctx.exception.code, str(err_code))
            self.assertIn('sms-list-phone', str(ctx.exception))

    def test_pin_readback_verification_and_save_pin_error_propagation(self):
        pin_state = {'SimState': '259'}

        def post_pin(ep, data):
            if ep == 'pin/operate':
                pin_state['SimState'] = '257'  # SIM ready
                return 'OK'
            return 'OK'

        ctrl, _ = self._make_controller({
            'pin/status': lambda _ep: dict(pin_state),
            'pin/save-pin': FakeHiLinkError('-1: unsupported', -1),
        }, post_handler=post_pin)

        res = ctrl.enter_pin('1234')
        self.assertTrue(res['ok'])
        self.assertEqual(res['sim_state'], '257')

        with self.assertRaises(hw.HuaweiUnsupportedError):
            ctrl.save_pin()

    def test_project_safe_diag_redacts_identifiers_and_secrets(self):
        raw = {
            'bandInfo': 'B28',
            'rsrp': '-89dBm',
            'EndcStatus': '1',
            'cell_id': '123456',
            'tac': '4100',
            'enodeb_id': '9999',
            'imei': '359999999999999',
            'imsi': '420010000000000',
            'iccid': '8996600000000000000',
            'SerialNumber': 'SN12345',
            'WifiMac': 'AA:BB:CC:DD:EE:FF',
            'WanIPAddress': '203.0.113.10',
            'Password': 'secret',
            'Content': 'private sms',
        }
        self.assertEqual(hw.project_safe_diag(raw), {
            'bandInfo': 'B28', 'rsrp': '-89dBm', 'EndcStatus': '1',
        })


class RealLibraryCallTests(unittest.TestCase):
    """Drive the real huawei-lte-api classes, so a wrong argument type fails here and not on a router."""

    def _controller(self, replies):
        from huawei_lte_api.api.Lan import Lan
        from huawei_lte_api.api.Sms import Sms
        from huawei_lte_api.api.Ussd import Ussd
        sent = []

        class Session(FakeConnection):
            def get(self, endpoint, **_options):  # huawei-lte-api 3.1+ also passes params and prefix
                reply = replies.get(endpoint, {})
                if isinstance(reply, Exception):
                    raise reply
                return reply

            def post_get(self, endpoint, data=None):
                sent.append((endpoint, data))
                return self.get(endpoint)

            def post_set(self, endpoint, data=None):
                sent.append((endpoint, data))
                return 'OK'

        def client(conn):
            return SimpleNamespace(sms=Sms(conn), ussd=Ussd(conn), lan=Lan(conn))

        ctrl = hw.HuaweiController('192.168.8.1', 'pw', connection_factory=Session, client_factory=client)
        return ctrl, sent

    def test_sms_read_delete_and_mark_read(self):
        message = {'Index': '40001', 'Phone': '900', 'Date': '2026-12-22 10:00:00', 'Content': 'hi', 'Smstat': '0'}
        ctrl, sent = self._controller({'sms/sms-list': {'Messages': {'Message': message}}})
        self.assertEqual(ctrl.get_sms_list(), [
            {'id': '40001', 'phone': '900', 'date': '2026-12-22 10:00:00', 'content': 'hi', 'unread': True}])
        ctrl.delete_sms('40001')
        ctrl.mark_sms_read('40001')
        self.assertEqual(sent[1:], [('sms/delete-sms', {'Index': 40001}), ('sms/set-read', {'Index': 40001})])

    def test_sms_falls_back_to_the_contact_list(self):
        thread = {'Index': '7', 'Phone': '900', 'Date': 'd', 'Content': 'last', 'Smstat': '1'}
        ctrl, _ = self._controller({
            'sms/sms-list': FakeHiLinkError('100005: format', '100005'),
            'sms/sms-list-contact': {'messages': {'message': [thread]}},
        })
        self.assertEqual([m['content'] for m in ctrl.get_sms_list()], ['last'])

    def test_devices_ussd_and_traffic(self):
        ctrl, _ = self._controller({
            'lan/HostInfo': {'Hosts': {'Host': [
                {'HostName': 'PC', 'IpAddress': '192.168.8.10', 'MacAddress': 'AA', 'Active': '1', 'InterfaceType': 'Ethernet'},
                {'HostName': 'old', 'IpAddress': '192.168.8.11', 'MacAddress': 'BB', 'Active': '0'}]}},
            'ussd/get': {'content': 'Balance 5 SAR'},
            'monitoring/traffic-statistics': {'CurrentDownloadRate': '1500', 'CurrentUploadRate': '20',
                                              'TotalDownload': '1000', 'TotalUpload': '24'},
        })
        self.assertEqual(ctrl.get_devices(), [{'name': 'PC', 'ip': '192.168.8.10', 'mac': 'AA', 'link': 'lan'}])
        self.assertEqual(ctrl.send_ussd('*166#', poll_interval=0), 'Balance 5 SAR')
        self.assertEqual(ctrl.get_traffic(), {'rx_speed': '1500', 'tx_speed': '20', 'total_statistics': 1024})

    def test_lock_state_treats_the_model_mask_as_auto(self):
        ctrl, _ = self._controller({'net/net-mode': {'NetworkMode': '00', 'LTEBand': '7A0080800D5'}})
        ctrl.auto_hex = '7a0080800d5'
        self.assertEqual(ctrl.get_band_lock(), {'lte_hex': 'AUTO', 'mode': '00', 'nr_bands': []})
        ctrl, _ = self._controller({'net/net-mode': {'NetworkMode': '03', 'LTEBand': '5', 'NRBand': '20000000000000000000'}})
        self.assertEqual(ctrl.get_band_lock(), {'lte_hex': '5', 'mode': '03', 'nr_bands': [78]})

    def test_auto_opens_a_5g_lock_and_accepts_a_narrower_answer(self):
        locked = {'NetworkMode': '00', 'LTEBand': '4', 'NRBand': '20000000000000000000'}
        opened = {'NetworkMode': '00', 'LTEBand': '80800D5', 'NRBand': '7'}
        replies = {'net/net-mode': locked}
        ctrl, sent = self._controller(replies)
        write = ctrl._call

        def call(endpoint, fn, **kwargs):
            result = write(endpoint, fn, **kwargs)
            if kwargs.get('cache_key', '').startswith('POST'):
                replies['net/net-mode'] = opened
            return result

        with mock.patch.object(ctrl, '_call', side_effect=call):
            ctrl.apply_band('AUTO')
        self.assertTrue({77, 78, 41} <= set(hex_to_band_numbers(sent[0][1]['NRBand'])))

        ctrl, _ = self._controller({'net/net-mode': locked})  # answers OK but keeps the lock
        with self.assertRaises(hw.HuaweiError):
            ctrl.apply_band('AUTO')

        wide = {'NetworkMode': '00', 'LTEBand': '7FFFFFFFFFFFFFFF', 'NRBand': '7FFFFFFFFFFFFFFF'}
        ctrl, sent = self._controller({'net/net-mode': wide})
        ctrl.apply_band('AUTO')
        self.assertNotIn('NRBand', sent[0][1])


if __name__ == '__main__':
    unittest.main()
