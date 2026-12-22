"""The whole Huawei path against a fake H138-380 over HTTP, with the real huawei-lte-api doing the talking."""

import unittest

from ds1_router_lock.constants import (
    EXTRA_4G_BANDS, EXTRA_5G_BANDS, INDIVIDUAL_4G_BANDS, INDIVIDUAL_5G_BANDS, ROUTER_MODELS,
)
from ds1_router_lock.routers.huawei import HuaweiAuthError, HuaweiController, HuaweiError, HuaweiUnsupportedError
from ds1_router_lock.services.watchdogs import check_band_guard_drift
from tests.fake_huawei import H138_LTE, H138_NR, PASSWORD, FakeHuawei

MODEL = ROUTER_MODELS['Huawei H138-380 (CPE Pro 3 5G)']


class H138Tests(unittest.TestCase):
    def start(self, firmware, password=PASSWORD):
        router = FakeHuawei(firmware)
        self.addCleanup(router.close)
        ctrl = HuaweiController(router.address, password, model_type=MODEL['type'], auto_hex=MODEL['auto_hex'])
        self.addCleanup(ctrl.close)
        if password == PASSWORD:
            ctrl.connect()
        return router, ctrl

    def test_every_band_of_the_radio_can_be_ticked(self):
        self.assertLessEqual(set(H138_LTE), {*INDIVIDUAL_4G_BANDS.values(), *EXTRA_4G_BANDS})
        self.assertLessEqual(set(H138_NR), {*INDIVIDUAL_5G_BANDS.values(), *EXTRA_5G_BANDS})

    def test_wrong_password_is_tried_once(self):
        router, ctrl = self.start('classic', 'wrong')
        with self.assertRaises(HuaweiAuthError):
            ctrl.connect()
        self.assertEqual((router.logins, router.failed_logins), (0, 1))

    def test_everything_but_locks(self):
        for firmware in ('classic', 'webui4', 'masked'):
            with self.subTest(firmware):
                router, ctrl = self.start(firmware)
                sig = ctrl.get_signal()
                self.assertEqual((sig['lte_pcell']['band'], sig['lte_pcell']['arfcn'], sig['pci']), (3, '1650', '142'))
                self.assertEqual((sig['nr_pcell']['rsrp'], sig['nr_pcell']['arfcn']), ('-88dBm', '636666'))
                self.assertTrue(sig['ca']['is_endc'])
                self.assertEqual(ctrl.get_operator()['plmn'], '42001')
                self.assertEqual(ctrl.get_devices(), [
                    {'name': 'Phone', 'ip': '192.168.8.20', 'mac': 'AA:BB:CC:00:11:22', 'link': 'wifi'}])
                self.assertEqual(ctrl.get_sms_list()[0]['content'], 'Balance 20 SAR')
                ctrl.send_sms('900', 'رصيد')
                self.assertEqual(router.other['sms/send-sms']['Content'], 'رصيد')
                ctrl.delete_sms('40001')
                self.assertEqual(ctrl.get_sms_list(), [])
                self.assertEqual(ctrl.send_ussd('*166#', poll_interval=0), 'Your balance is 20 SAR')
                self.assertEqual(ctrl.set_antenna_mode('external')['antenna_type'], 1)
                self.assertEqual(ctrl.get_antenna_mode(), 'external')
                self.assertTrue(all(r['ok'] for r in ctrl.set_dmz_upnp('192.168.8.20').values()))
                self.assertEqual(str(ctrl.get_pin_status()['SimState']), '257')
                self.assertTrue(ctrl.reattach_wan(poll_interval=0.01)['ok'])
                ctrl.reboot()
                self.assertEqual(router.other['device/control'], {'Control': '1'})
                self.assertEqual(router.logins, 1)

    def test_4g_lock_mode_and_automatic(self):
        for firmware in ('classic', 'webui4', 'masked'):
            with self.subTest(firmware):
                router, ctrl = self.start(firmware)
                auto = {'lte_hex': 'AUTO', 'mode': '00', 'nr_bands': []}
                self.assertEqual(ctrl.get_band_lock(), auto)
                ctrl.apply_band('5')
                self.assertEqual(router._serving()[0], {1, 3})
                self.assertEqual(ctrl.get_band_lock(), {**auto, 'lte_hex': '5'})
                self.assertFalse(check_band_guard_drift('huawei', ctrl, '5', []))
                self.assertTrue(check_band_guard_drift('huawei', ctrl, '4', []))
                ctrl.apply_band('4', '03')
                self.assertEqual(router._serving(), ({3}, set()))
                self.assertEqual(ctrl.get_band_lock(), {'lte_hex': '4', 'mode': '03', 'nr_bands': []})
                ctrl.apply_band('AUTO')
                self.assertEqual(router._serving()[0], set(H138_LTE))
                self.assertEqual(ctrl.get_band_lock(), auto)

    def test_5g_lock_where_the_firmware_has_one(self):
        for firmware in ('webui4', 'masked'):
            with self.subTest(firmware):
                router, ctrl = self.start(firmware)
                ctrl.apply_band('5', '00', [77, 78])
                self.assertFalse(ctrl.nr_skipped)
                self.assertEqual(router._serving(), ({1, 3}, {77, 78}))
                self.assertEqual(ctrl.get_band_lock(), {'lte_hex': '5', 'mode': '00', 'nr_bands': [77, 78]})
                self.assertFalse(check_band_guard_drift('huawei', ctrl, '5', [77, 78]))
                ctrl.apply_band('4')  # no 5G ticked opens the 5G half
                self.assertEqual(router._serving(), ({3}, set(H138_NR)))
                ctrl.apply_band('AUTO', '00', [78])
                self.assertEqual(router._serving(), (set(H138_LTE), {78}))
                ctrl.apply_band('AUTO')
                self.assertEqual(router._serving(), (set(H138_LTE), set(H138_NR)))

    def test_5g_lock_is_never_faked(self):
        router, ctrl = self.start('classic')
        ctrl.apply_band('4', '00', [78])
        self.assertTrue(ctrl.nr_skipped)
        self.assertEqual(router._serving(), ({3}, set(H138_NR)))
        with self.assertRaises(HuaweiUnsupportedError):
            ctrl.apply_band('AUTO', '00', [78])

    def test_refused_5g_lock_puts_the_4g_bands_back(self):
        router, ctrl = self.start('masked')
        ctrl.apply_band('5')
        with self.assertRaises(HuaweiError):
            ctrl.apply_band('4', '00', [66])  # not a band of this radio
        self.assertEqual(router._serving(), ({1, 3}, set(H138_NR)))

    def test_cell_lock(self):
        router, ctrl = self.start('webui4')
        ctrl.apply_band('5', '00', [78])
        ctrl.apply_cell_lock('142', '1650')
        self.assertEqual(router._entries(router.lock['lte_info']), [{'band': '3', 'freq': '1650', 'pci': '142'}])
        self.assertEqual(router._serving(), ({3}, {78}))  # the 5G half is left as it was
        self.assertFalse(check_band_guard_drift('huawei', ctrl, '5', [78]))
        ctrl.apply_cell_lock('364', '636666')
        self.assertEqual(router._entries(router.lock['nr_info']), [{'band': '78', 'freq': '636666', 'pci': '364'}])
        with self.assertRaises(HuaweiError):
            ctrl.apply_cell_lock('1', '700000')  # no cell on that 5G frequency
        ctrl.apply_cell_lock('', '', enable=False)
        self.assertEqual({s['lock_mode'] for s in router.lock.values()}, {'0'})

        _router, ctrl = self.start('classic')
        with self.assertRaises(HuaweiUnsupportedError):
            ctrl.apply_cell_lock('142', '1650')
        self.assertTrue(ctrl.cell_lock_blocked())

    def test_the_nsa_choice_survives_a_lock(self):
        router, ctrl = self.start('masked')
        router.net_mode['networkOption'] = '0'
        ctrl.apply_band('4')
        ctrl.apply_band('AUTO')
        self.assertEqual(router.net_mode['networkOption'], '0')
        ctrl.apply_band('AUTO', '08')
        self.assertEqual(router.net_mode['networkOption'], '1')
        ctrl.apply_band('AUTO')
        self.assertEqual(router.net_mode['networkOption'], '2')


if __name__ == '__main__':
    unittest.main()
