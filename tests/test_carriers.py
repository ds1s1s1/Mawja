import unittest

from ds1_router_lock.carriers import lookup_carrier, normalize_plmn


class CarrierLookupTests(unittest.TestCase):
    def test_normalize_plmn(self):
        self.assertEqual(normalize_plmn('234-15'), '23415')
        self.assertEqual(normalize_plmn(' 310 260 '), '310260')
        self.assertEqual(normalize_plmn(None), '')
        self.assertEqual(normalize_plmn(''), '')

    def test_exact_matches_global(self):
        vodafone_uk = lookup_carrier('23415')
        self.assertIsNotNone(vodafone_uk)
        self.assertEqual(vodafone_uk['carrier'], 'Vodafone UK')
        self.assertEqual(vodafone_uk['country'], 'GB')
        self.assertTrue(vodafone_uk['exact'])
        self.assertIn(78, vodafone_uk['suggested_5g'])

        tmo = lookup_carrier('310-260')
        self.assertEqual(tmo['carrier'], 'T-Mobile US')
        self.assertEqual(tmo['region'], 'NA')
        self.assertIn(71, tmo['suggested_5g'])

        stc = lookup_carrier('42001')
        self.assertEqual(stc['carrier'], 'STC')
        self.assertEqual(stc['region'], 'ME')

    def test_mcc_fallback_for_unknown_mvno(self):
        mvno = lookup_carrier('23499')
        self.assertIsNotNone(mvno)
        self.assertFalse(mvno['exact'])
        self.assertEqual(mvno['country'], 'GB')
        self.assertEqual(mvno['suggested_4g'], [1, 3, 7, 20])

    def test_unknown_and_invalid_return_none(self):
        self.assertIsNone(lookup_carrier(None))
        self.assertIsNone(lookup_carrier(''))
        self.assertIsNone(lookup_carrier('12'))
        self.assertIsNone(lookup_carrier('99999'))

    def test_returns_copies_not_shared_lists(self):
        a = lookup_carrier('26201')
        a['suggested_4g'].append(99)
        b = lookup_carrier('26201')
        self.assertNotIn(99, b['suggested_4g'])


if __name__ == '__main__':
    unittest.main()
