"""Behaviour of the bridge around locks, long tasks, monitoring and reconnects, with fake routers."""

import io
import json
import socket
import subprocess
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import requests

from ds1_router_lock import bridge, cli, monitoring, storage
from ds1_router_lock.extras import version_tuple
from ds1_router_lock.i18n import tr
from ds1_router_lock.services.watchdogs import snapshot_band_state


class FakeTPLink:
    """Keeps a band lock the way the router does and can be told to lose service on some bands."""

    def __init__(self, lock=('AUTO', '5G/4G', [])):
        self.ip = '192.168.1.1'
        self.lock = lock
        self.dead_bands = set()
        self.applied = []
        self.antenna = 'internal'
        self.error = None
        self.closed = False
        self.reattached = 0
        self.total = 1000
        self.nr = True

    def _bands(self):
        from ds1_router_lock.signal_utils import hex_to_band_numbers
        return hex_to_band_numbers(self.lock[0])

    def get_band_search_info(self):
        hex_, mode, nr = self.lock
        auto = hex_ == 'AUTO' and not nr
        return {'selected_mode': '1' if auto else '2', 'network_mode': mode, 'sel_4g': [str(b) for b in self._bands()],
                'sel_5g': [str(n) for n in nr], 'avail_4g': ['1', '3'], 'avail_5g': ['78']}

    def apply_band(self, hex_, mode='00', nr=None):
        self.applied.append((hex_, mode, list(nr or [])))
        self.lock = (hex_, mode, list(nr or []))

    def get_signal(self):
        if self.error:
            raise self.error
        bands = self._bands() or [3]
        return {'band': '+'.join(f'B{b}' for b in bands), 'primary_b': str(bands[0]), 'rsrp_4g': '-90dBm',
                'rsrq_4g': '-9dB', 'sinr_4g': '15dB', 'rsrp_5g': '-85dBm' if self.nr else '--', 'sinr_5g': '20dB',
                'cell_id': '25631491', 'pci': '10', 'earfcn': '1300', 'total_statistics': str(self.total),
                'locked_hex': 'B3'}

    def wait_for_attach(self, require_nr=False, timeout=0, poll_interval=0):
        ok = not (set(self._bands()) & self.dead_bands)
        return {'connected': ok, 'connect_status': '4' if ok else '1', 'nr_attached': ok}

    def get_device_info(self):
        return {}

    def reattach_wan(self):
        self.reattached += 1

    def set_antenna_mode(self, mode):
        self.antenna = mode

    def close(self):
        self.closed = True


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(bridge.set_language, 'en')  # the app takes the Windows language, other tests expect English
        self.events = []
        self.router = FakeTPLink()
        for name, value in (('_trigger_ca_burst', None), ('_flush_windows_dns', None)):
            p = mock.patch.object(bridge.MawjaAPI, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        self.sleep = mock.patch.object(bridge.time, 'sleep')
        self.sleep.start()
        self.addCleanup(self.sleep.stop)
        ping = mock.patch.object(bridge.MawjaAPI, '_measure_ping', return_value=(20.0, 1.0))
        ping.start()
        self.addCleanup(ping.stop)
        for name, result in (('measure_download_mbps', {'dl_mbps': 100, 'provider': 'x', 'blocked_providers': []}),
                             ('measure_upload_mbps', {'ul_mbps': 10, 'provider': 'x'})):
            p = mock.patch.object(bridge, name, return_value=result)
            p.start()
            self.addCleanup(p.stop)

    def make(self, sync=True, settings=None):
        api = bridge.MawjaAPI(settings or {}, start_background_loops=False, sync_tasks=sync)
        self.addCleanup(api._shutdown)

        class Window:
            def evaluate_js(_self, script):
                name, _, payload = script.split('__mawjaDispatch(')[1].partition(', ')
                self.events.append((json.loads(name), json.loads(payload.rstrip()[:-1])))

        api._attach_window(Window())
        return api

    def connected(self, lock=('AUTO', '5G/4G', []), **kwargs):
        self.router = FakeTPLink(lock)
        api = self.make(**kwargs)
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            self.assertTrue(api.connect('TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw', self._testMethodName)['ok'])
        self.assertEqual(api._active_engine, 'tplink')
        self.router.applied.clear()
        return api

    def got(self, name):
        return [payload for event, payload in self.events if event == name]

    # ------------------------------------------------------------ locks

    def test_safe_lock_reverts_without_deadlocking(self):
        api = self.connected(lock=('5', '5G/4G', [78]))
        self.router.dead_bands = {28}
        done = threading.Thread(target=api.apply_custom_bands, args=([28], [], '00'), daemon=True)
        done.start()
        done.join(timeout=10)
        self.assertFalse(done.is_alive(), 'apply_custom_bands never came back')
        self.assertEqual(self.router.lock[0], '5')
        self.assertFalse(any('Bands locked' in t['message'] for t in self.got('toast')))

    def test_a_lock_that_fails_half_way_is_undone(self):
        # The router took the bands and then the connection broke before it could confirm
        api = self.connected(lock=('5', '5G/4G', [78]))
        real, failures = self.router.apply_band, [requests.ReadTimeout('timed out')]

        def apply_band(*args):
            real(*args)
            if failures:
                raise failures.pop()

        self.router.apply_band = apply_band
        api.apply_custom_bands([28], [], '00')
        self.assertEqual(self.router.lock, ('5', '5G/4G', [78]))
        self.assertIn('error', [t['level'] for t in self.got('toast')])

    def test_a_lock_the_router_refused_outright_changes_nothing(self):
        api = self.connected(lock=('5', '5G/4G', [78]))
        self.router.apply_band = mock.Mock(side_effect=RuntimeError('refused'))
        api.apply_custom_bands([28], [], '00')
        self.assertEqual(self.router.apply_band.call_count, 1)

    def test_dead_bands_on_a_router_that_hides_its_lock_go_back_to_automatic(self):
        api = self.connected()
        self.router.get_band_search_info = mock.Mock(side_effect=RuntimeError('not on this firmware'))
        self.router.dead_bands = {28}
        api.apply_custom_bands([28], [], '00')
        self.assertEqual((self.router.lock[0], self.router.lock[2]), ('AUTO', []))

    def test_the_revert_is_tried_again_when_the_router_is_busy(self):
        api = self.connected(lock=('5', '5G/4G', [78]))
        self.router.dead_bands = {28}
        real, failures = self.router.apply_band, [RuntimeError('busy'), RuntimeError('busy')]

        def apply_band(hex_, mode='00', nr=None):
            if hex_ == '5' and failures:
                raise failures.pop()
            real(hex_, mode, nr)

        self.router.apply_band = apply_band
        api.apply_custom_bands([28], [], '00')
        self.assertEqual(self.router.lock[0], '5')

    def test_without_reattach_the_old_connection_is_given_time_to_drop(self):
        # For a few seconds after a band change the router still reports the connection it had
        api = self.connected(lock=('5', '5G/4G', []))
        api._auto_reattach = False
        self.router.dead_bands = {28}
        clock = {'slept': 0.0}
        bridge.time.sleep.side_effect = lambda s: clock.__setitem__('slept', clock['slept'] + s)
        real = self.router.wait_for_attach

        def wait(**kwargs):
            return real(**kwargs) if clock['slept'] >= 3 else {'connected': True, 'connect_status': '4', 'nr_attached': True}

        self.router.wait_for_attach = wait
        api.apply_custom_bands([28], [], '00')
        self.assertEqual(self.router.lock[0], '5')

    def test_an_unreadable_tplink_lock_is_not_taken_for_automatic(self):
        # The client answers with an empty mode when the read failed
        router = FakeTPLink(('5', '5G/4G', [78]))
        info = {'selected_mode': '', 'network_mode': '5G/4G', 'sel_4g': [], 'sel_5g': []}
        router.get_band_search_info = lambda: info
        self.assertIsNone(snapshot_band_state('tplink', router))

    def test_closing_waits_for_a_slow_scan_step_to_put_the_bands_back(self):
        # One step on a dead band can take over a minute on Huawei
        self.sleep.stop()
        real_sleep = time.sleep
        api = self.connected(lock=('5', '5G/4G', []), sync=False)
        in_step, waited = threading.Event(), {'s': 0.0}

        def work():
            with api._bands_restored():
                api._apply_band_raw('4', '00', [], allow_reattach=False)
                in_step.set()
                while waited['s'] < 75:
                    real_sleep(0.001)

        def sleep(seconds):
            waited['s'] += seconds
            real_sleep(0.002)

        api._auto_reattach = False
        with mock.patch.object(bridge.time, 'sleep', sleep):
            api._start_exclusive_task('scan', work)
            self.assertTrue(in_step.wait(5))
            api._shutdown()
        self.sleep.start()
        self.assertEqual(self.router.lock[0], '5')

    def test_tower_scan_puts_the_routers_own_lock_back(self):
        # The lock was made earlier, so the app only knows about it by asking the router
        api = self.connected(lock=('5', '5G/4G', [78]))
        self.assertTrue(api.scan_towers()['ok'])
        self.assertEqual(self.router.lock, ('5', '5G/4G', [78]))

    def test_benchmark_without_results_restores_the_lock(self):
        api = self.connected(lock=('5', '5G/4G', []))
        self.router.dead_bands = set(range(1, 100))
        api.run_ping_benchmark()
        self.assertEqual(self.router.lock[0], '5')

    def test_benchmark_locks_the_winner(self):
        api = self.connected()
        api.run_speed_benchmark()
        self.assertTrue(api._lock_armed)
        self.assertNotEqual(self.router.lock[0], 'AUTO')

    def test_cancel_stops_the_scan_and_restores(self):
        api = self.connected(lock=('5', '5G/4G', []))
        real = self.router.apply_band

        def cancel_on_third(*args, **kwargs):
            real(*args, **kwargs)
            if len(self.router.applied) == 3:
                self.assertTrue(api.cancel_task()['ok'])

        self.router.apply_band = cancel_on_third
        api.scan_towers()
        self.assertEqual(len(self.router.applied), 4)
        self.assertEqual(self.router.lock[0], '5')
        self.assertFalse(api._is_running_task)

    def test_closing_mid_scan_restores_before_logging_out(self):
        api = self.connected(lock=('5', '5G/4G', []), sync=True)
        api._sync_tasks = False
        self.sleep.stop()
        api.scan_towers()
        time.sleep(0.4)
        self.assertNotEqual(self.router.lock[0], '5')
        api._shutdown()
        self.sleep.start()
        self.assertEqual(self.router.lock[0], '5')
        self.assertTrue(self.router.closed)

    def test_antenna_benchmark_leaves_the_best_one_selected(self):
        api = self.connected()
        speeds = iter([{'dl_mbps': 300, 'provider': 'x'}, {'dl_mbps': 10, 'provider': 'x'}])
        with mock.patch.object(bridge, 'measure_download_mbps', side_effect=lambda **_k: next(speeds)):
            api.run_antenna_benchmark()
        self.assertEqual(self.router.antenna, 'internal')

    def test_connect_and_disconnect_wait_for_the_running_task(self):
        api = self.connected()
        api._is_running_task = True
        self.assertFalse(api.connect('TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw')['ok'])
        self.assertFalse(api.disconnect()['ok'])
        api._is_running_task = False

    def test_band_guard_only_defends_locks_made_in_the_app(self):
        api = self.connected(lock=('5', '5G/4G', []))
        self.router.lock = ('AUTO', '5G/4G', [])
        api._guard_tick()
        self.assertEqual(self.router.lock[0], 'AUTO')
        api.apply_custom_bands([3], [], '00')
        self.router.lock = ('AUTO', '5G/4G', [])
        api._guard_tick()
        self.assertEqual(self.router.lock[0], '4')

    def test_last_lock_is_offered_after_a_restart(self):
        api = self.connected()
        api.apply_custom_bands([3], [78], '00')
        again = self.connected(settings=storage.load_settings())
        lock = again._connection_snapshot()['lock']
        self.assertEqual((lock['last']['lte_hex'], lock['last']['nr_bands'], lock['differs']), ('4', [78], True))
        again.restore_last_lock()
        self.assertEqual(self.router.lock[0], '4')

    def test_guard_accepts_a_4g_only_lock_with_5g_bands_ticked(self):
        api = self.connected()
        real = self.router.apply_band
        self.router.apply_band = lambda hex_, mode='00', nr=None: real(hex_, mode, [] if mode == '03' else nr)
        api.apply_custom_bands([3], [77, 78], '03')
        self.assertTrue(api._lock_armed)
        self.router.applied.clear()
        api._guard_tick()
        self.assertEqual(self.router.applied, [])

    def test_guard_lets_go_of_a_lock_the_router_keeps_dropping(self):
        api = self.connected()
        api.apply_custom_bands([3], [], '00')
        self.router.applied.clear()
        for _ in range(10):
            self.router.lock = ('10000000', '5G/4G', [])
            api._guard_tick()
        self.assertEqual(len(self.router.applied), monitoring.MAX_RELOCKS)
        self.assertFalse(api._lock_armed)

    def test_guard_takes_over_a_lock_made_on_the_command_line(self):
        api = self.connected()
        api.apply_custom_bands([3], [], '00')
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['lock', 'B1', '--profile', self._testMethodName]), 0)
        self.router.applied.clear()
        api._guard_tick()
        api._guard_tick()
        self.assertEqual((self.router.applied, api._lock_label(), api._lock_armed), ([], 'B1', True))

    def test_a_failed_restore_is_retried_and_never_defends_the_test_band(self):
        api = self.connected()
        api.apply_custom_bands([1, 3], [], '00')
        real, failing = self.router.apply_band, [0]

        def flaky(hex_, mode='00', nr=None):
            if hex_ == '5' and failing[0]:
                failing[0] -= 1
                raise OSError('busy')
            real(hex_, mode, nr)

        self.router.apply_band = flaky
        failing[0] = 1
        api.scan_towers()
        self.assertEqual(self.router.lock[0], '5')
        failing[0] = 3
        api.scan_towers()
        self.assertNotEqual(self.router.lock[0], '5')
        api._guard_tick()
        self.assertEqual(self.router.lock[0], '5')

    def test_the_main_thread_waits_for_the_window_thread_to_finish_closing(self):
        api = self.connected(lock=('5', '5G/4G', []))
        self.sleep.stop()
        api._is_running_task = True
        threading.Thread(target=api._shutdown, daemon=True).start()
        while not api._closed:
            time.sleep(0.01)
        threading.Timer(0.3, api._release_task).start()
        api._shutdown()
        self.sleep.start()
        self.assertTrue(self.router.closed)

    # ------------------------------------------------------------ profiles and settings

    def test_saved_pin_survives_reconnecting_and_saving(self):
        api = self.make()
        api.save_profile('Home', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw', sim_pin='1234', auto_pin=True)
        api.save_profile('Home', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw2')
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            api.connect('TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw2', 'Home')
        saved = storage.load_profiles()['Home']
        self.assertEqual((saved['password'], saved['sim_pin'], saved['auto_pin']), ('pw2', '1234', True))
        api.disconnect()
        api.save_profile('Other', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw')
        self.assertEqual(storage.load_profiles()['Other']['sim_pin'], '')

    def test_another_model_does_not_overwrite_the_selected_profile(self):
        api = self.make()
        api.save_profile('Home', 'Brovi H155-383 (5G)', '192.168.8.1', 'brovi-pw', sim_pin='1234', auto_pin=True)
        model = 'TP-Link Archer NX600 (5G)'
        with mock.patch.object(bridge, 'TPLinkController', side_effect=OSError('nobody home')):
            api.connect(model, '192.168.1.1', 'pw', 'Home')
        self.assertEqual(api._active_profile_name, 'Home')
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            api.connect(model, '192.168.1.1', 'pw', 'Home')
        saved = storage.load_profiles()
        self.assertEqual((saved['Home']['password'], saved['Home']['sim_pin']), ('brovi-pw', '1234'))
        self.assertEqual((api._active_profile_name, saved['TP-Link Archer NX600']['sim_pin']), ('TP-Link Archer NX600', ''))
        self.assertEqual(self.got('profiles')[-1]['active_profile'], 'TP-Link Archer NX600')

    def test_saving_or_deleting_while_linked_does_not_mix_up_routers(self):
        model = 'TP-Link Archer NX600 (5G)'
        api = self.connected()
        home = self._testMethodName
        api.save_profile('Office', model, '10.0.0.1', 'office-pw', sim_pin='4321')
        self.router.error = OSError('gone')
        for _ in range(monitoring.LOST_AFTER):
            api._live_tick()
        self.assertFalse(api.delete_profile(home)['ok'])
        self.router.error, api._retry_at = None, 0
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            api._live_tick()
        self.assertEqual(api._active_engine, 'tplink')
        office = storage.load_profiles()['Office']
        self.assertEqual((office['ip'], office['password'], office['sim_pin']), ('10.0.0.1', 'office-pw', '4321'))

    def test_a_mistyped_password_does_not_replace_the_saved_one(self):
        api = self.make()
        model = 'Brovi H155-383 (5G)'
        api.save_profile('Home', model, '192.168.8.1', 'right', sim_pin='1234')
        with mock.patch.object(bridge, 'HuaweiController', side_effect=OSError('refused')):
            api.connect(model, '192.168.8.1', 'wrong', 'Home')
        api.set_watchdog('auto_pin', True)
        saved = storage.load_profiles()['Home']
        self.assertEqual((saved['password'], saved['sim_pin'], saved['auto_pin']), ('right', '1234', True))

    def test_rename_is_remembered_for_the_next_start(self):
        api = self.connected()
        api.rename_profile(self._testMethodName, 'Zed')
        self.assertEqual(self.make(settings=storage.load_settings())._active_profile_name, 'Zed')

    def test_network_errors_are_readable(self):
        import requests
        request = requests.Request('GET', 'http://192.168.0.1/api?token=x').prepare()
        text = tr('Error: {error}', error=requests.ConnectionError(('aborted', OSError('10054')), request=request))
        self.assertIn('192.168.0.1', text)
        self.assertNotIn('10054', text)
        self.assertNotIn('token', text)
        self.assertIn('own words', tr('Error: {error}', error=RuntimeError('own words')))

    def test_closing_takes_the_mini_window_along(self):
        api = self.make()
        api._mini = mini = mock.Mock()
        api._shutdown()
        mini.destroy.assert_called_once()

    def test_auto_pin_never_spends_the_last_tries(self):
        api = self.make()
        api._active_engine = 'huawei'
        api._huawei_client = client = mock.MagicMock()
        api._auto_pin, api._saved_sim_pin = True, '1234'
        client.get_pin_status.return_value = {'SimState': '260', 'SimPinTimes': '2'}
        client.get_pin_status.return_value['SimState'] = '259'
        api._auto_unlock_pin_if_needed()
        client.enter_pin.assert_not_called()
        client.get_pin_status.return_value['SimPinTimes'] = '3'
        client.enter_pin.return_value = {'ok': False}
        api._auto_unlock_pin_if_needed()
        client.enter_pin.assert_called_once()
        self.assertFalse(api._auto_pin)

    def test_guards_are_remembered(self):
        api = self.make()
        api.set_watchdog('ping_guard', True, 95)
        api.set_watchdog('band_guard', False)
        again = self.make(settings=storage.load_settings()).get_bootstrap()['data']['watchdogs']
        self.assertEqual((again['ping_guard'], again['ping_limit_ms'], again['band_guard']), (True, 95.0, False))

    # ------------------------------------------------------------ monitoring

    def test_live_reading_reaches_the_ui_and_the_history(self):
        api = self.connected()
        self.events.clear()
        api._live_tick()
        self.assertEqual(self.got('signal')[0]['cell']['enb'], 100123)
        self.router.total += 5_000_000
        api._last_sample_ts = 0
        api._live_tick()
        data = api.get_history(hours=1)['data']
        self.assertTrue(data['series']['rows'])
        self.assertEqual(data['usage']['today'], 5_000_000)

    def test_a_lost_link_is_noticed_and_restored(self):
        api = self.connected()
        self.router.error = OSError('router is gone')
        for _ in range(monitoring.LOST_AFTER):
            api._live_tick()
        self.assertEqual(self.got('connection')[-1]['status'], 'reconnecting')
        self.assertIsNone(api._active_engine)
        self.router.error = None
        api._retry_at = 0
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            api._live_tick()
        self.assertEqual(self.got('connection')[-1]['status'], 'connected')

    def test_a_refused_password_stops_reconnecting(self):
        from ds1_router_lock.routers.tplink import TPLinkAuthError
        api = self.connected()
        self.router.error = TPLinkAuthError('71235')
        api._live_tick()
        self.assertFalse(api._want_link)
        self.assertEqual(self.got('connection')[-1]['status'], 'failed')

    def test_a_refused_password_is_never_repeated_by_guards_scans_or_alignment(self):
        from ds1_router_lock.routers.tplink import TPLinkAuthError
        for name in ('guards', 'scan', 'alignment'):
            with self.subTest(name):
                api = self.connected()
                api.apply_custom_bands([3], [], '00')
                calls = []

                def refuse(*_args, **_kwargs):
                    calls.append(1)
                    raise TPLinkAuthError('71235')

                self.router.get_signal = self.router.apply_band = self.router.get_band_search_info = refuse
                if name == 'guards':
                    with mock.patch.object(api._stop_event, 'wait', side_effect=[False] * 5 + [True]), \
                            mock.patch.object(api, '_internet_up', return_value=True):
                        api._watchdogs_worker()
                elif name == 'scan':
                    self.router.get_band_search_info = lambda: {'selected_mode': '2', 'sel_4g': ['3'], 'network_mode': '5G/4G'}
                    api.scan_towers()
                else:
                    api._alignment_active = True
                    api._alignment_worker()
                self.assertLessEqual(len(calls), 2)
                self.assertIsNone(api._active_engine)
                self.assertFalse(api._want_link)

    def test_the_window_hears_about_guards_the_app_switches_itself(self):
        api = self.connected()
        api._advisor_action = ('gaming_stabilize', '80000')
        api.execute_advisor_autofix()
        self.assertTrue(self.got('watchdogs')[-1]['ping_guard'])
        api._auto_pin, api._saved_sim_pin, api._active_engine = True, '1234', 'huawei'
        with mock.patch.object(api, '_read_sim_state_tuple', return_value=('260', '3', '10')), \
                mock.patch.object(bridge, '_interpret_sim_state', return_value=('pin', '', '')), \
                mock.patch.object(api, '_send_pin', return_value=False):
            api._auto_unlock_pin_if_needed()
        self.assertFalse(self.got('watchdogs')[-1]['auto_pin'])

    def test_switching_alignment_off_and_on_leaves_one_reader(self):
        api = self.connected()
        with mock.patch.object(bridge.time, 'sleep', side_effect=lambda _s: threading.Event().wait(0.02)):
            for _ in range(4):
                api.toggle_alignment_mode(True)
                api.toggle_alignment_mode(False)
            api.toggle_alignment_mode(True)
            threading.Event().wait(0.3)
            alive = [t for t in threading.enumerate() if '_alignment_worker' in t.name]
            self.assertEqual(len(alive), 1)
            self.assertTrue(api._alignment_active)
            api.toggle_alignment_mode(False)
            alive[0].join(5)
        self.assertEqual(self.got('alignment')[-1], {'active': False})

    def test_the_copied_report_holds_no_private_details(self):
        api = self.connected()
        api._append_log(r'Saved to C:\Users\Ali Saleh\Desktop\history.csv, IMEI: 123456789012345, public 203.0.113.7')
        with mock.patch.object(bridge, '_copy_to_windows_clipboard', return_value=True):
            report = api.copy_diagnostic_report()['data']['report']
        for part in ('Ali', 'Saleh', '123456789012345', '203.0.113.7'):
            self.assertNotIn(part, report)

    def test_digits_from_an_arabic_keyboard_reach_the_router_as_plain_ones(self):
        api = self.connected()
        api._active_engine, api._huawei_client = 'huawei', mock.Mock()
        api._client.apply_cell_lock.return_value = {'endpoint': 'x'}
        with mock.patch.object(bridge.time, 'sleep'):
            api.enter_pin('١٢٣٤')
            api.enter_puk('١٢٣٤٥٦٧٨', '٤٣٢١')
            api.apply_cell_lock('١٤٢', '١٦٥٠', True)
        api._client.enter_pin.assert_called_once_with('1234')
        self.assertIn(mock.call('12345678', '4321'), [mock.call(*c.args) for c in api._client.enter_puk.call_args_list])
        self.assertEqual(api._client.apply_cell_lock.call_args.args, ('142', '1650'))
        self.assertFalse(api.enter_pin('12²4')['ok'])
        self.assertEqual(api.set_quota('٥٠٠٫٥', '١٥')['data']['quota_gb'], 500.5)
        for unclear in ('inf', '1,000', 'lots'):
            self.assertFalse(api.set_quota(unclear, 1)['ok'], unclear)
        for day in (0, 29, 31):
            self.assertFalse(api.set_quota(500, day)['ok'], day)

    def test_a_wrong_address_is_explained_in_plain_words(self):
        page = b'<html>printer</html>'

        class Printer(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Length', str(len(page)))
                self.end_headers()
                self.wfile.write(page)

            do_POST = do_GET

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Printer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with socket.socket() as free:
            free.bind(('127.0.0.1', 0))
            closed = free.getsockname()[1]
        started = time.monotonic()
        for port, expected in ((closed, 'not answering'), (server.server_port, 'did not answer like')):
            for model in ('Huawei H138-380 (CPE Pro 3 5G)', 'TP-Link Archer NX600 (5G)'):
                with self.subTest(model=model, expected=expected):
                    self.events.clear()
                    self.make(settings={'language': 'en'}).connect(model, f'127.0.0.1:{port}', 'pw', 'x')
                    message = self.got('toast')[-1]['message']
                    self.assertIn(expected, message)
                    for internal in ('ConnectionPool', 'WinError', 'rsa_key', "'token'"):
                        self.assertNotIn(internal, message)
        self.assertLess(time.monotonic() - started, 12)  # not once more for every TP-Link login variant

    def test_stop_trying_wins_over_a_login_in_progress(self):
        api = self.connected()
        api._drop_link('gone')
        api._retry_at = 0

        def slow_login(*_args, **_kwargs):
            api.disconnect()
            return self.router

        with mock.patch.object(bridge, 'TPLinkController', side_effect=slow_login):
            api._live_tick()
        self.assertIsNone(api._active_engine)
        self.assertFalse(api._want_link)

    def test_auto_connect_keeps_trying_until_the_network_is_up(self):
        api = self.make(settings={'auto_connect': True})
        api.save_profile('Home', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw')
        with mock.patch.object(bridge, 'TPLinkController', side_effect=OSError('no network')):
            api._auto_connect()
        api._retry_at = 0
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router):
            api._live_tick()
        self.assertEqual(api._active_engine, 'tplink')

    def test_ping_guard_backs_off_and_ignores_a_silent_server(self):
        api = self.connected()
        api.set_watchdog('ping_guard', True, 100)
        clock = [1_000_000.0]
        with mock.patch.object(monitoring.time, 'time', side_effect=lambda: clock[0]):
            for average, expected in ((None, 0), (150.0, 3)):
                self.router.reattached = 0
                with mock.patch.object(api, '_measure_ping', return_value=(average, 1.0)):
                    for _ in range(140):  # 35 minutes
                        clock[0] += monitoring.GUARD_EVERY
                        api._guard_tick()
                self.assertEqual(self.router.reattached, expected)

    def test_a_manual_reboot_during_an_outage_is_not_followed_by_another(self):
        api = self.connected()
        api.set_watchdog('net_guard', True)
        api.set_watchdog('net_guard_reboot', True)
        self.router.reboot = mock.Mock()
        api._outage_since, api._outage_strikes, api._outage_reattached = time.time() - 9999, 5, True
        api.reboot()
        api._active_engine, api._tplink_client = 'tplink', self.router
        with mock.patch.object(api, '_internet_up', return_value=False):
            api._internet_tick()
        self.router.reboot.assert_called_once()

    def test_disconnect_by_hand_is_final(self):
        api = self.connected()
        api.disconnect()
        with mock.patch.object(bridge, 'TPLinkController', side_effect=AssertionError('must not reconnect')):
            api._live_tick()

    def test_outage_is_logged_and_the_guard_escalates(self):
        api = self.connected()
        api.set_watchdog('net_guard', True)
        api.set_watchdog('net_guard_reboot', True)
        self.router.reboot = mock.MagicMock()
        now = 1_000_000.0
        with mock.patch.object(api, '_internet_up', return_value=False):
            for i in range(monitoring.OUTAGE_AFTER):
                api._internet_tick(now + i * 20)
            self.assertEqual(self.router.reattached, 1)
            self.router.reboot.assert_not_called()
            api._internet_tick(now + 60 + monitoring.REBOOT_AFTER)
            self.router.reboot.assert_called_once()
            api._active_engine, api._want_link = 'tplink', True
            api._tplink_client = self.router
            api._internet_tick(now + 60 + monitoring.REBOOT_AFTER * 2)
            self.router.reboot.assert_called_once()
        with mock.patch.object(api, '_internet_up', return_value=True):
            api._internet_tick(now + 900)
        outage = [e for e in api.get_history()['data']['events'] if e['kind'] == 'outage'][0]
        self.assertEqual(outage['seconds'], 900)

    def test_schedule_runs_once_on_the_right_day(self):
        api = self.connected()
        monday = time.mktime((2026, 12, 21, 4, 30, 5, 0, 0, -1))
        self.assertTrue(api.save_schedule([{'time': '04:30', 'days': [0], 'action': 'preset', 'lte_hex': '4', 'nr_bands': [78]}])['ok'])
        self.assertFalse(api.save_schedule([{'time': '25:00', 'days': [0], 'action': 'reboot'}])['ok'])
        self.assertFalse(api.save_schedule([{'time': '04:30', 'days': [0], 'action': 'format'}])['ok'])
        api._schedule_tick(monday + 86400)
        self.assertEqual(self.router.applied, [])
        api._schedule_tick(monday)
        api._schedule_tick(monday + 20)
        self.assertEqual(self.router.applied, [('4', '00', [78])])

    # ------------------------------------------------------------ extras

    def test_backup_brings_settings_back_without_passwords(self):
        import os
        import tempfile
        api = self.make()
        api.save_profile('Backup home', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'very-secret', sim_pin='9876')
        api.set_quota(500, 15)
        api.save_custom_preset('Night', [3], [78])
        api.save_schedule([{'time': '04:30', 'days': [1], 'action': 'reboot'}])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'b.json')
            with mock.patch.object(api, '_dialog', return_value=path):
                self.assertTrue(api.export_backup()['data']['saved'])
                with open(path, encoding='utf-8') as f:
                    text = f.read()
                self.assertNotIn('very-secret', text)
                self.assertNotIn('9876', text)
                other = self.make(settings={'language': 'en'})
                other._profiles = {}
                with mock.patch.object(other, '_dialog', return_value=path):
                    self.assertTrue(other.import_backup()['data']['loaded'])
                self.assertIn('Backup home', other._profiles)
                self.assertEqual(other._settings['quota_gb'], 500)
                self.assertEqual(other._settings['schedule'][0]['time'], '04:30')
                self.assertEqual(other._custom_presets[0]['name'], 'Night')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('[1, 2]')
                with mock.patch.object(other, '_dialog', return_value=path):
                    self.assertFalse(other.import_backup()['ok'])

    def restore(self, api, data):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'b.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'app': 'Mawja', **data}, f)
            with mock.patch.object(api, '_dialog', return_value=path):
                return api.import_backup()

    def test_a_backup_cannot_send_a_saved_password_to_another_address(self):
        # A backup is a file people share. With auto connect on, the password would go out at the next start.
        api = self.make()
        model = 'TP-Link Archer NX600 (5G)'
        api._profiles = {'Home': {'model': model, 'ip': '192.168.1.1', 'password': 'router-pw', 'sim_pin': '1234', 'auto_pin': True}}
        self.assertTrue(self.restore(api, {'profiles': {'Home': {'model': model, 'ip': '192.168.1.1'}}})['ok'])
        self.assertEqual(api._profiles['Home']['password'], 'router-pw')
        self.assertTrue(self.restore(api, {'profiles': {'Home': {'model': model, 'ip': '203.0.113.9'}}})['ok'])
        self.assertEqual(api._profiles['Home']['ip'], '203.0.113.9')
        self.assertFalse(api._profiles['Home'].get('password'))
        self.assertFalse(api._profiles['Home'].get('sim_pin'))

    def test_a_damaged_backup_changes_nothing(self):
        for broken in ({'profiles': ['x']}, {'profiles': {'Home': 'x'}}, {'settings': [1]}, {'settings': {'guards': [1]}},
                       {'settings': {'custom_presets': 5}}, {'settings': {'schedule': 'x'}}):
            with self.subTest(broken=broken):
                api = self.make(settings={'language': 'en'})
                before = json.dumps([api._settings, api._profiles])
                good = {'settings': {'quota_gb': 77, 'language': 'es', **broken.get('settings', {})}} if isinstance(broken.get('settings', {}), dict) else broken
                self.assertFalse(self.restore(api, {**good, **{k: v for k, v in broken.items() if k == 'profiles'}})['ok'])
                self.assertEqual(json.dumps([api._settings, api._profiles]), before)

    def test_quota_warns_once_per_level(self):
        api = self.connected()
        api.set_quota(0.001, 1)
        for total in (1000, 850_000, 860_000, 1_100_000, 1_200_000):
            self.router.total = total
            api._last_sample_ts = 0
            api._live_tick()
        warnings = [t for t in self.got('toast') if t['message'].startswith(tr('You used {percent}% of your data plan ({used} GB).').split('{')[0])]
        self.assertEqual(len(warnings), 2)

    def test_update_check_compares_numbers_not_text(self):
        api = self.make()
        for tag, newer in (('v99.0.0', True), ('v6.10.0', version_tuple('6.10.0') > version_tuple(bridge.__version__)), ('v0.9', False)):
            reply = mock.MagicMock()
            reply.json.return_value = {'tag_name': tag}
            with mock.patch('ds1_router_lock.extras.requests.get', return_value=reply):
                api.check_update()
            self.assertIs(self.got('update')[-1]['newer'], newer, tag)

    def test_ussd_is_validated(self):
        api = self.connected()
        self.assertFalse(api.send_ussd('*166#')['ok'])
        api._active_engine, api._huawei_client = 'huawei', mock.MagicMock()
        api._huawei_client.send_ussd.return_value = 'Balance'
        self.assertFalse(api.send_ussd('rm -rf')['ok'])
        self.assertTrue(api.send_ussd('*166#')['ok'])
        self.assertEqual(self.got('ussd')[-1]['reply'], 'Balance')

    def test_command_line(self):
        api = self.make()
        api.save_profile('CLI', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw')
        out = io.StringIO()
        with mock.patch.object(bridge, 'TPLinkController', return_value=self.router), redirect_stdout(out):
            self.assertEqual(cli.main(['lock', 'B3', 'n78', '--profile', 'CLI', '--json']), 0)
            self.assertEqual(self.router.lock, ('4', '00', [78]))
            self.router.dead_bands = {28}
            self.assertEqual(cli.main(['lock', 'b28', '--profile', 'CLI']), 1)
            self.router.reboot = self.router.reattach_wan = mock.Mock(side_effect=OSError('no'))
            for command in ('reboot', 'reattach'):
                self.assertEqual(cli.main([command, '--profile', 'CLI']), 1, command)
            with mock.patch.object(bridge, 'run_ookla_cli_speedtest', side_effect=RuntimeError('no server')):
                self.assertEqual(cli.main(['speedtest', '--profile', 'CLI']), 1)
        self.assertEqual(json.loads(out.getvalue().splitlines()[0])['lock'], 'B3 + n78')
        with self.assertRaises(SystemExit):
            cli.parse_bands(['B3', 'x9'])

    def test_starts_without_output_streams(self):
        # What the windowed exe gets when it is opened from Explorer
        code = ('import sys; sys.stdout = sys.stderr = sys.__stdout__ = sys.__stderr__ = None; '
                'from ds1_router_lock import web_app; print("fine")')
        self.assertEqual(subprocess.run([sys.executable, '-c', code], timeout=60).returncode, 0)


if __name__ == '__main__':
    unittest.main()
