import json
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

    def test_a_half_written_file_falls_back_to_the_previous_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'settings.json')
            with mock.patch.object(storage, 'SETTINGS_FILE', path):
                storage.save_settings({'language': 'ar'})
                storage.save_settings({'language': 'es'})
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('{"language": "e')
                self.assertEqual(storage.load_settings(), {'language': 'ar'})
                # Saving again must not replace the good backup with the damaged file
                storage.save_settings({'language': 'en'})
                self.assertEqual(storage._read_json(path + '.bak'), {'language': 'ar'})

    def test_seamless_migration_from_legacy_ds1_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy_profiles = os.path.join(tmp, 'DS1 Router Lock', 'profiles.json')
            legacy_settings = os.path.join(tmp, 'DS1 Router Lock', 'settings.json')
            new_profiles = os.path.join(tmp, 'Mawja', 'profiles.json')
            new_settings = os.path.join(tmp, 'Mawja', 'settings.json')

            # Seed legacy DS1 Router Lock folder using real DPAPI encryption
            with mock.patch.object(storage, 'PROFILES_FILE', legacy_profiles), \
                    mock.patch.object(storage, 'SETTINGS_FILE', legacy_settings):
                storage.save_profiles({'NX600': {'model': 'TP-Link Archer NX600 (5G)', 'ip': '192.168.1.1',
                                                 'password': 'migrated-pwd', 'sim_pin': '4321', 'auto_pin': False}})
                storage.save_settings({'language': 'ar', 'telemetry_enabled': True})

            # Read via Mawja paths when Mawja folder does not exist yet
            with mock.patch.object(storage, 'PROFILES_FILE', new_profiles), \
                    mock.patch.object(storage, 'SETTINGS_FILE', new_settings), \
                    mock.patch.object(storage, 'LEGACY_PROFILES_FILE', legacy_profiles), \
                    mock.patch.object(storage, 'LEGACY_SETTINGS_FILE', legacy_settings), \
                    mock.patch.object(storage, 'OLD_PROFILES_FILE', os.path.join(tmp, 'missing.json')):
                loaded_p = storage.load_profiles()
                loaded_s = storage.load_settings()

        self.assertEqual(loaded_p['NX600']['password'], 'migrated-pwd')
        self.assertEqual(loaded_p['NX600']['sim_pin'], '4321')
        self.assertEqual(loaded_s.get('language'), 'ar')
        self.assertTrue(loaded_s.get('telemetry_enabled'))

    def test_a_damaged_settings_file_keeps_its_good_parts(self):
        lock = {'lte_hex': '80000', 'mode': '00', 'nr_bands': []}
        rule = {'id': 'a', 'time': '08:00', 'days': [0], 'action': 'lock', **lock}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'settings.json')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('{"language": 5, "quota_gb": NaN, "quota_day": "x", "guards": [1], "tray": true,'
                        f' "last_locks": {{"A": 5, "B": {json.dumps(lock)}}},'
                        f' "schedule": [{{"id": 1}}, "x", {json.dumps(rule)}]}}')
            with mock.patch.object(storage, 'SETTINGS_FILE', path):
                loaded = storage.load_settings()
        self.assertEqual(loaded, {'tray': True, 'last_locks': {'B': lock}, 'schedule': [rule]})


if __name__ == '__main__':
    unittest.main()
