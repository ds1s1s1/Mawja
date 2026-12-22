"""Offline unit tests for pywebview JSON bridge (MawjaAPI) and web_app asset resolution."""

import ast
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from ds1_router_lock import bridge, storage, web_app
from ds1_router_lock.routers.huawei import HuaweiController


class MawjaBridgeTests(unittest.TestCase):
    def _make_api(self, settings=None):
        events = []
        api = bridge.MawjaAPI(settings or {}, start_background_loops=False, sync_tasks=True)

        class FakeWindow:
            def evaluate_js(self, script):
                events.append(script)

        api._attach_window(FakeWindow())
        return api, events

    def test_bridge_and_web_app_have_zero_tkinter_or_ctk_imports(self):
        pkg_dir = pathlib.Path(__file__).resolve().parent.parent / 'ds1_router_lock'
        for name in ('bridge.py', 'web_app.py'):
            tree = ast.parse((pkg_dir / name).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith(('tkinter', 'customtkinter')),
                            f'{name} must not import {alias.name}',
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        node.module.startswith(('tkinter', 'customtkinter')),
                        f'{name} must not import from {node.module}',
                    )

    def test_bootstrap_is_json_serializable_and_complete(self):
        api, _ = self._make_api({'language': 'en', 'telemetry_enabled': False})
        res = api.get_bootstrap()
        self.assertTrue(res['ok'])
        self.assertIsNone(res['error'])
        # Must round-trip cleanly through json.dumps with no custom serializer
        encoded = json.dumps(res)
        decoded = json.loads(encoded)
        data = decoded['data']
        self.assertEqual(data['app_name'], 'Mawja')
        self.assertEqual(data['version'], '7.0.0')
        self.assertIn('TP-Link Archer NX200 v2.0 (5G)', data['models'])
        self.assertEqual(data['language'], 'en')
        self.assertEqual(data['dir'], 'ltr')
        self.assertFalse(data['settings']['telemetry_enabled'])
        self.assertIn('TP-Link Archer NX600 (5G)', data['models'])
        self.assertIn('ar', data['translations'])
        self.assertIn('es', data['translations'])
        self.assertGreater(len(data['presets']), 5)
        self.assertGreater(len(data['bands_4g']), 5)
        self.assertGreater(len(data['bands_5g']), 5)
        self.assertIsInstance(data['is_admin'], bool)
        self.assertIn('freq_mhz', data['bands_4g'][0])
        self.assertIn('tier', data['bands_4g'][0])
        self.assertGreaterEqual(len(data['ping_matrix_servers']), 5)

    def test_profile_and_settings_round_trip_plus_live_language_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p_file = os.path.join(tmp, 'profiles.json')
            s_file = os.path.join(tmp, 'settings.json')
            missing = os.path.join(tmp, 'missing.json')
            with mock.patch.object(storage, 'PROFILES_FILE', p_file), \
                    mock.patch.object(storage, 'SETTINGS_FILE', s_file), \
                    mock.patch.object(storage, 'LEGACY_PROFILES_FILE', missing), \
                    mock.patch.object(storage, 'LEGACY_SETTINGS_FILE', missing), \
                    mock.patch.object(storage, 'OLD_PROFILES_FILE', missing):
                api, _ = self._make_api({})
                saved = api.save_profile('Lab NX600', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw-123')
                self.assertTrue(saved['ok'])
                self.assertIn('Lab NX600', saved['data']['profiles'])

                # Instant live RTL switch without restart
                lang_res = api.set_language('ar')
                self.assertTrue(lang_res['ok'])
                self.assertEqual(lang_res['data'], {'language': 'ar', 'dir': 'rtl'})

                # Telemetry toggle persists
                tel_res = api.set_telemetry_enabled(True)
                self.assertTrue(tel_res['ok'])
                self.assertTrue(tel_res['data']['telemetry_enabled'])

                # Reload from disk
                loaded_settings = storage.load_settings()
                self.assertEqual(loaded_settings['language'], 'ar')
                self.assertTrue(loaded_settings['telemetry_enabled'])

                # Delete added profile cleanly
                del_res = api.delete_profile('Lab NX600')
                self.assertTrue(del_res['ok'])
                self.assertNotIn('Lab NX600', del_res['data']['profiles'])

                # Restore English language state for sibling tests
                api.set_language('en')

    def test_mocked_tplink_connect_signal_and_honest_guards(self):
        sample_sig = {
            'band': 'B3 + n77',
            'primary_b': '3',
            'rsrp_4g': '-86dBm',
            'rsrq_4g': '-9dB',
            'sinr_4g': '18dB',
            'rsrp_5g': '-80dBm',
            'sinr_5g': '22dB',
            'cell_id': '123456',
            'pci': '142',
            'earfcn': '1650',
            'locked_hex': 'B3 + N77',
            'is_endc': True,
            'lte_pcell': {'band_label': 'B3', 'dl_bw_mhz': 20, 'ri': '4', 'cqi': '13', 'downlink_mod': '256QAM'},
            'lte_scells': [],
            'nr_pcell': {'band_label': 'n77', 'dl_bw_mhz': 100, 'ri': '4', 'cqi': '14'},
            'nr_scells': [{'band_label': 'n77', 'dl_bw_mhz': 0}],  # inactive 0MHz stub must be filtered
            'rx_speed': '26638345',
            'tx_speed': '525789',
        }
        fake_ctrl = mock.MagicMock()
        fake_ctrl.ip = '192.168.1.1'
        fake_ctrl.get_signal.return_value = sample_sig

        with tempfile.TemporaryDirectory() as tmp:
            p_file = os.path.join(tmp, 'profiles.json')
            with mock.patch.object(storage, 'PROFILES_FILE', p_file), \
                    mock.patch.object(bridge, 'TPLinkController', return_value=fake_ctrl):
                api, events = self._make_api({})
                conn = api.connect('TP-Link Archer NX600 (5G)', '192.168.1.1', 'secret-pw')
                self.assertTrue(conn['ok'])
                self.assertEqual(api._active_engine, 'tplink')

                ref = api.refresh_signal()
                self.assertTrue(ref['ok'])
                sig = ref['data']
                # JSON-serializable, 0MHz SCell filtered, human-readable throughput
                json.dumps(sig)
                self.assertTrue(sig['is_endc'])
                self.assertEqual(sig['tech_badge'], '5G EN-DC')
                self.assertEqual(sig['nr_scells'], [])
                self.assertEqual(sig['rx_formatted'], '26.6 MB/s')
                self.assertEqual(sig['tx_formatted'], '525.8 KB/s')
                self.assertIn('[EN-DC]', sig['rf_detail'])
                self.assertNotIn('(0MHz)', sig['rf_detail'])

                # Verify honest NX600 guards stay enforced
                self.assertFalse(api.apply_cell_lock('142', '1650', True)['ok'])
                self.assertFalse(api.apply_gaming_nat('192.168.1.10', True)['ok'])
                self.assertFalse(api.enter_pin('1234')['ok'])
                self.assertFalse(api.enter_puk('12345678', '1234')['ok'])
                self.assertFalse(api.set_antenna_mode('auto')['ok'])

                # Verify diagnostic report redacts cell ID
                rep = api.copy_diagnostic_report(open_issues=False)
                self.assertTrue(rep['ok'])
                self.assertNotIn('123456', rep['data']['report'])
                self.assertIn('Cell: (hidden)', rep['data']['report'])

                # Verify events dispatched and disconnect closes controller cleanly
                self.assertTrue(any('__mawjaDispatch("signal"' in ev for ev in events))
                api.disconnect()
                fake_ctrl.close.assert_called_once()
                self.assertIsNone(api._active_engine)

    def test_emit_after_shutdown_is_safe_noop(self):
        api, events = self._make_api({})
        api._shutdown()
        count_before = len(events)
        api._emit('log', {'text': 'ignored'})
        self.assertEqual(len(events), count_before)

    def test_open_external_url_blocks_untrusted_origins(self):
        api, _ = self._make_api({})
        res = api.open_external_url('https://evil.example/phish')
        self.assertFalse(res['ok'])

    def test_resolve_web_index_supports_source_and_meipass(self):
        p = web_app.resolve_web_index()
        self.assertEqual(p.name, 'index.html')
        self.assertIn('web_dist', str(p))

    def test_grade_bufferbloat_boundaries(self):
        self.assertEqual(bridge.grade_bufferbloat(-2)[0], 'A+')
        self.assertEqual(bridge.grade_bufferbloat(5)[0], 'A+')
        self.assertEqual(bridge.grade_bufferbloat(5.1)[0], 'A')
        self.assertEqual(bridge.grade_bufferbloat(20)[0], 'A')
        self.assertEqual(bridge.grade_bufferbloat(30)[0], 'B')
        self.assertEqual(bridge.grade_bufferbloat(45)[0], 'B')
        self.assertEqual(bridge.grade_bufferbloat(60)[0], 'C')
        self.assertEqual(bridge.grade_bufferbloat(80)[0], 'C')
        self.assertEqual(bridge.grade_bufferbloat(81)[0], 'D')

    def test_rename_profile_and_custom_presets_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p_file = os.path.join(tmp, 'profiles.json')
            s_file = os.path.join(tmp, 'settings.json')
            missing = os.path.join(tmp, 'missing.json')
            with mock.patch.object(storage, 'PROFILES_FILE', p_file), \
                    mock.patch.object(storage, 'SETTINGS_FILE', s_file), \
                    mock.patch.object(storage, 'LEGACY_PROFILES_FILE', missing), \
                    mock.patch.object(storage, 'LEGACY_SETTINGS_FILE', missing), \
                    mock.patch.object(storage, 'OLD_PROFILES_FILE', missing):
                api, _ = self._make_api({})
                api.save_profile('Home', 'TP-Link Archer NX600 (5G)', '192.168.1.1', 'pw-1')
                api.save_profile('Office', 'Huawei 5G CPE (generic)', '192.168.8.1', 'pw-2')
                api._active_profile_name = 'Home'

                # Reject missing / duplicate names
                self.assertFalse(api.rename_profile('Ghost', 'X')['ok'])
                self.assertFalse(api.rename_profile('Home', 'Office')['ok'])
                self.assertTrue(api.rename_profile('Home', 'Home')['ok'])

                # Rename keeps active selection & credentials intact
                renamed = api.rename_profile('Home', 'Riyadh NX600')
                self.assertTrue(renamed['ok'])
                self.assertEqual(renamed['data']['active_profile'], 'Riyadh NX600')
                self.assertIn('Riyadh NX600', renamed['data']['profiles'])
                self.assertNotIn('Home', renamed['data']['profiles'])
                self.assertEqual(renamed['data']['profiles']['Riyadh NX600']['password'], 'pw-1')

                # Custom presets validation, save, overwrite, persist, delete
                self.assertFalse(api.save_custom_preset('', [3], [77])['ok'])
                self.assertFalse(api.save_custom_preset('Empty', [], [])['ok'])
                sv = api.save_custom_preset('STC 5G+', [3, 1], [77, 40], '00')
                self.assertTrue(sv['ok'])
                self.assertEqual(sv['data']['custom_presets'][0]['summary'], 'B1 + B3 + n40 + n77')
                self.assertEqual(len(storage.load_settings().get('custom_presets', [])), 1)

                dl = api.delete_custom_preset('STC 5G+')
                self.assertTrue(dl['ok'])
                self.assertEqual(dl['data']['custom_presets'], [])
                self.assertEqual(storage.load_settings().get('custom_presets', []), [])

    def test_scan_neighbors_guards_and_huawei_dispatch(self):
        api, events = self._make_api({})
        self.assertFalse(api.scan_neighbors()['ok'])

        api._active_engine = 'tplink'
        self.assertFalse(api.scan_neighbors()['ok'])

        fake_hw = mock.MagicMock()
        fake_hw.get_neighbor_cells.return_value = {
            'lte': [{'band': 'B3', 'pci': '144', 'earfcn': '1650', 'rsrp': '-91dBm'}],
            'nr': [{'band': 'n77', 'pci': '310', 'arfcn': '643296', 'rsrp': '-84dBm'}],
        }
        api._active_engine = 'huawei'
        api._huawei_client = fake_hw
        api._last_signal = {}
        res = api.scan_neighbors()
        self.assertTrue(res['ok'])
        self.assertEqual(len(res['data']['lte']), 1)
        self.assertEqual(len(res['data']['nr']), 1)
        self.assertTrue(any('__mawjaDispatch("neighbors"' in ev for ev in events))

    def test_run_ping_matrix_emits_rows_and_huawei_100003_capability(self):
        api, events = self._make_api({})
        with mock.patch.object(api, '_measure_ping_stats', return_value=(19.5, 1.4, 0)):
            res = api.run_ping_matrix()
        self.assertTrue(res['ok'])
        self.assertEqual(len(res['data']['rows']), len(bridge.GAMING_PING_MATRIX))
        self.assertEqual(res['data']['rows'][0]['avg_ms'], 19.5)
        self.assertTrue(any('__mawjaDispatch("ping_matrix"' in ev for ev in events))

        # Dynamic Huawei 100003 capability gating + set_language connection refresh
        real_hw = HuaweiController('192.168.8.1', 'pw')
        for endpoint in real_hw.CELL_LOCK_ENDPOINTS:
            real_hw._capability_cache[endpoint] = 'E'  # what a 100003 answer leaves behind
        api._huawei_client = real_hw
        caps_gated = api._engine_capabilities('huawei')
        self.assertFalse(caps_gated['cell_lock'])
        self.assertEqual(caps_gated['cell_lock_code'], '100003')
        self.assertIn('100003', caps_gated['cell_lock_reason'])

        real_hw._capability_cache.clear()
        caps_ok = api._engine_capabilities('huawei')
        self.assertTrue(caps_ok['cell_lock'])
        self.assertEqual(caps_ok['cell_lock_code'], '')

        api._active_engine = 'huawei'
        api._last_signal = None
        with tempfile.TemporaryDirectory() as tmp:
            s_file = os.path.join(tmp, 'settings.json')
            with mock.patch.object(storage, 'SETTINGS_FILE', s_file):
                events.clear()
                api.set_language('ar')
                self.assertTrue(any('__mawjaDispatch("connection"' in ev for ev in events))
                api.set_language('en')

    def test_apply_band_preset_preserves_nr_bands_on_tplink(self):
        api, _ = self._make_api({})
        fake_tp = mock.MagicMock()
        fake_tp.get_band_search_info.return_value = {'sel_5g': ['77', '78'], 'avail_5g': ['77']}
        fake_tp.wait_for_attach.return_value = {'connected': True, 'connect_status': '4', 'nr_attached': True}
        fake_tp.get_signal.return_value = {'band': 'B3 + n77 + n78', 'primary_b': '3', 'rsrp_4g': '-85dBm', 'rsrp_5g': '-79dBm'}
        api._active_engine = 'tplink'
        api._tplink_client = fake_tp

        with mock.patch.object(bridge.time, 'sleep', return_value=None), \
                mock.patch.object(api, '_trigger_ca_burst', return_value=None), \
                mock.patch.object(api, '_flush_windows_dns', return_value=None):
            res = api.apply_band_preset('4', '00', preset_label='B3 + n77 + n78')
            self.assertTrue(res['ok'])
            fake_tp.apply_band.assert_called_with('4', '00', [77, 78])

            # Generic LTE preset under 5G/4G must also preserve active NR bands, never []
            fake_tp.apply_band.reset_mock()
            res2 = api.apply_band_preset('5', '00')
            self.assertTrue(res2['ok'])
            args2 = fake_tp.apply_band.call_args[0]
            self.assertEqual(args2[0], '5')
            self.assertTrue(len(args2[2]) >= 1)

    def test_iqos_advisor_warning_and_pro_ssh_gate(self):
        api, events = self._make_api({})
        fake_tp = mock.MagicMock()
        fake_tp.get_signal.return_value = {'band': 'B3 + n77', 'primary_b': '3', 'rsrp_4g': '-85dBm', 'sinr_4g': '18dB', 'rsrq_4g': '-8dB'}
        fake_tp.get_iqos_status.return_value = {'supported': True, 'enabled': True}
        api._active_engine = 'tplink'
        api._tplink_client = fake_tp

        with mock.patch.object(api, '_measure_ping', return_value=(22.0, 2.0)):
            api.run_smart_assistant('auto_diagnose')
        self.assertEqual(api._advisor_action, ('disable_iqos', ''))
        self.assertTrue(any('DEV2_IQOS' in ev for ev in events))

        # Pro SSH health must remain gated until user opts in
        api._pro_ssh_enabled = False
        self.assertFalse(api.run_ssh_hardware_health('192.168.1.1')['ok'])

    def test_uninitialized_read_signal_and_disconnect_clears_advisor_action(self):
        api, _ = self._make_api({})
        with self.assertRaises(RuntimeError):
            api._read_unified_signal()

        api._active_engine = 'tplink'
        api._tplink_client = mock.MagicMock()
        api._advisor_action = ('disable_iqos', '')
        res = api.disconnect()
        self.assertTrue(res['ok'])
        self.assertIsNone(api._advisor_action)
        self.assertIsNone(api._active_engine)


if __name__ == '__main__':
    unittest.main()
