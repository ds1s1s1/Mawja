import os
import sys
import tempfile
import unittest
from unittest import mock

from ds1_router_lock import storage


@unittest.skipUnless(sys.platform == 'win32', 'DPAPI is Windows only')
class StorageTests(unittest.TestCase):
    def test_encrypt_round_trip(self):
        secret = 'router-pässword-123'
        encrypted = storage.encrypt(secret)
        self.assertTrue(encrypted.startswith('dpapi:'))
        self.assertNotIn(secret, encrypted)
        self.assertEqual(storage.decrypt(encrypted), secret)

    def test_unknown_values_decrypt_to_empty(self):
        self.assertEqual(storage.decrypt(''), '')
        self.assertEqual(storage.decrypt('ENC:abc'), '')
        self.assertEqual(storage.decrypt('dpapi:not-base64!'), '')

    def test_profiles_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            profiles_file = os.path.join(tmp, 'profiles.json')
            with mock.patch.object(storage, 'PROFILES_FILE', profiles_file), \
                    mock.patch.object(storage, 'OLD_PROFILES_FILE', os.path.join(tmp, 'missing.json')):
                storage.save_profiles({'Home': {'model': 'ZTE MC888 / MC888 Pro (5G)', 'ip': '192.168.0.1',
                                                'password': 'secret', 'sim_pin': '1234', 'auto_pin': True}})
                with open(profiles_file, encoding='utf-8') as f:
                    self.assertNotIn('secret', f.read())
                loaded = storage.load_profiles()
        self.assertEqual(loaded['Home']['password'], 'secret')
        self.assertEqual(loaded['Home']['sim_pin'], '1234')
        self.assertTrue(loaded['Home']['auto_pin'])


if __name__ == '__main__':
    unittest.main()
