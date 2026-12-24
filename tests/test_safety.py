"""The app must not leave the house without internet, or the router locked out, when something fails half way."""

import time
import traceback
import unittest
from unittest import mock

import requests

from ds1_router_lock import bridge
from ds1_router_lock.routers import huawei as hw
from ds1_router_lock.routers import tplink as tp
from ds1_router_lock.routers import zte
from tests.test_huawei import FakeClient, FakeConnection, FakeHiLinkError
from tests.test_tplink import FakeActItem, FakeEXRouter
from tests.test_zte import FakeRouter as FakeZTE, PASSWORD


class ReattachTests(unittest.TestCase):
    """Mobile data goes off and on again. Whatever fails in between, it has to end up on."""

    def setUp(self):
        sleep = mock.patch.object(time, 'sleep')
        sleep.start()
        self.addCleanup(sleep.stop)

    def huawei(self, fail_on):
        self.data = []
        left = {'n': fail_on}

        def post(endpoint, data):
            if data['dataswitch'] == '1' and left['n']:
                left['n'] -= 1
                raise requests.ReadTimeout('timed out')
            self.data.append(data['dataswitch'])
            return 'OK'

        def get(endpoint):
            return {'State': '0'} if endpoint == 'user/state-login' else {'ConnectionStatus': '901' if self.data[-1:] != ['0'] else '902'}

        return hw.HuaweiController('192.168.8.1', 'pw', client_factory=FakeClient, connection_factory=lambda u, **kw: FakeConnection(
            u, get_handler=get, post_handler=post, **kw))

    def test_huawei_switches_data_back_on_after_a_timeout(self):
        client = self.huawei(fail_on=2)
        client.reattach_wan(poll_interval=0)
        self.assertEqual(self.data, ['0', '1'])

    def test_a_router_that_never_takes_the_on_command_is_reported(self):
        client = self.huawei(fail_on=99)
        with self.assertRaises(hw.HuaweiError):
            client.reattach_wan(poll_interval=0)

    def test_tplink_switches_data_back_on_when_the_status_read_times_out(self):
        writes = []

        def handler(acts):
            act = acts[0]
            if act.type == FakeActItem.SET:
                writes.append('1' if '"dataSwitchStatusBackup":"1"' in act.attrs else '0')
            elif act.oid == 'DEV2_LTE_LINK_CFG':
                if writes[-1:] == ['0']:
                    raise requests.ReadTimeout('timed out')
                return '{"errorcode":0}', [{'connectStatus': '4'}]
            return '{"errorcode":0}', [{}]

        router = FakeEXRouter('https://192.168.1.1', 'pw', handler=handler)
        client = tp.TPLinkController('192.168.1.1', 'pw')
        with mock.patch.object(client, '_open_authorized_router', return_value=router):
            self.assertTrue(client.reattach_wan(poll_interval=0))
        self.assertEqual(writes, ['0', '1'])

    def test_zte_switches_data_back_on_after_a_timeout(self):
        router = FakeZTE()
        self.addCleanup(router.close)
        client = zte.ZTEController(router.address, PASSWORD)
        real, failures = client._post, [requests.ReadTimeout('timed out')]

        def post(fields, *args):
            if fields['goformId'] == 'CONNECT_NETWORK' and failures:
                raise failures.pop()
            return real(fields, *args)

        client._post = post
        client.reattach_wan()
        self.assertEqual([w['goformId'] for w in router.writes], ['DISCONNECT_NETWORK', 'CONNECT_NETWORK'])


class LockoutTests(unittest.TestCase):
    def setUp(self):
        sleep = mock.patch.object(time, 'sleep')
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_polling_does_not_repeat_a_refused_huawei_login(self):
        # The password was changed on the router's page while the app was connected
        logins = []

        def connect(url, **kw):
            logins.append(url)
            if len(logins) > 1:
                raise FakeHiLinkError('108006: wrong password', 108006)

            def get(endpoint):
                if endpoint == 'user/state-login':
                    return {'State': '0'}
                raise FakeHiLinkError('125002: session expired', 125002)

            return FakeConnection(url, get_handler=get, **kw)

        client = hw.HuaweiController('192.168.8.1', 'pw', client_factory=FakeClient, connection_factory=connect)
        client.connect()
        with self.assertRaises(hw.HuaweiAuthError):
            client.wait_for_attach(timeout=0.2, poll_interval=0)
        depths = []
        for _ in range(5):
            try:  # assertRaises would clear the traceback
                client.get_signal()
            except hw.HuaweiAuthError as e:
                depths.append(len(traceback.extract_tb(e.__traceback__)))
        self.assertEqual(depths, depths[:1] * 5, 'the kept error must not grow while polling')
        self.assertEqual(len(logins), 2, 'one login to connect and one refused one, never more')

    def test_a_locked_tplink_router_is_not_asked_again_under_another_name(self):
        for code, names in (('71235', ['user']), ('71233', ['user', 'admin'])):
            with self.subTest(code=code):
                asked = []

                class Client:
                    def __init__(self, _url, _password, username, **_kw):
                        self.username = username

                    def authorize(self):
                        asked.append(self.username)
                        raise RuntimeError(f'Login failed, code {code}')

                client = tp.TPLinkController('192.168.1.1', 'pw')
                with mock.patch.object(client, '_ex_clients', return_value=[('A', Client), ('B', Client)]), \
                        mock.patch.object(tp, '_harden_router_encryption'), self.assertRaises(tp.TPLinkAuthError):
                    client.get_signal()
                self.assertEqual(asked, names)


class ZTELockTests(unittest.TestCase):
    def test_a_4g_only_lock_removes_an_earlier_5g_lock(self):
        router = FakeZTE(fields={'nr5g_nsa_band_lock': '78'})
        self.addCleanup(router.close)
        with mock.patch.object(zte.time, 'sleep'):
            zte.ZTEController(router.address, PASSWORD).apply_band('5', '00', [])
        sent = [w['nr5g_band_mask'] for w in router.writes if w['goformId'] == 'WAN_PERFORM_NR5G_BAND_LOCK']
        self.assertEqual(sent, [','.join(str(b) for b in zte.ALL_NR_BANDS)])

    def test_without_an_earlier_5g_lock_nothing_is_sent_for_5g(self):
        router = FakeZTE(fields={'nr5g_nsa_band_lock': ''}, reject=('WAN_PERFORM_NR5G_BAND_LOCK', 'SET_NR5G_BAND_LOCK'))
        self.addCleanup(router.close)
        with mock.patch.object(zte.time, 'sleep'):
            zte.ZTEController(router.address, PASSWORD).apply_band('5', '00', [])
        self.assertEqual(router.writes[-1]['goformId'], 'BAND_SELECT')


class ZTESimTests(unittest.TestCase):
    def test_the_sim_state_comes_from_the_modem(self):
        for raw, state in (('modem_init_complete', 'ready'), ('modem_waitpin', 'pin'), ('modem_waitpuk', 'puk'),
                           ('modem_sim_undetected', 'missing'), ('modem_undetected', 'missing'), ('?', 'unknown')):
            with self.subTest(raw=raw):
                self.assertEqual(bridge._interpret_sim_state(raw)[0], state)


if __name__ == '__main__':
    unittest.main()
