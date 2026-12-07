import unittest

from ds1_router_lock.signal_utils import band_mask, describe_tower, hex_to_band_numbers, parse_db_num


class SignalUtilsTests(unittest.TestCase):
    def test_parse_db_num(self):
        self.assertEqual(parse_db_num('-97dBm'), -97)
        self.assertEqual(parse_db_num('-11.5dB'), -11.5)
        self.assertEqual(parse_db_num('-10.0dB'), -10)
        self.assertEqual(parse_db_num('12dB'), 12)
        self.assertEqual(parse_db_num('--'), -999)
        self.assertEqual(parse_db_num(None), -999)

    def test_band_mask_round_trip(self):
        self.assertEqual(band_mask([1, 3]), 0x5)
        self.assertEqual(f'{band_mask(["1", "3", "28"]):X}', '8000005')
        self.assertEqual(hex_to_band_numbers('8008000005'), [1, 3, 28, 40])
        self.assertEqual(hex_to_band_numbers('7A0080800D5'), [1, 3, 5, 7, 8, 20, 28, 38, 40, 41, 42, 43])

    def test_auto_masks_have_no_bands(self):
        for mask in ('AUTO', '7FFFFFFFFFFFFFFF', '0xA3E2AB0908DF', '', None):
            self.assertEqual(hex_to_band_numbers(mask), [])

    def test_describe_tower_levels(self):
        self.assertEqual(describe_tower(-80, -8, 20)[3], 'low')
        self.assertEqual(describe_tower(-95, -12, 8)[3], 'medium')
        self.assertEqual(describe_tower(-110, -16, 1)[3], 'high')
        self.assertIsNone(describe_tower(-140, -999, -999)[3])


if __name__ == '__main__':
    unittest.main()
