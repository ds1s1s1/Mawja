import csv
import os
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from ds1_router_lock import cells
from ds1_router_lock.services.history import KEEP_DAYS, History

SIG = {'rsrp_4g_num': -90, 'rsrq_4g_num': -10, 'sinr_4g_num': 12, 'rsrp_5g_num': -85, 'sinr_5g_num': 20,
       'rx_speed': '1000', 'tx_speed': '10', 'band_disp': 'B3 + n78', 'cell_id': '1234567', 'pci': '10'}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, 'history.db')
        self.db = self.open()

    def open(self):
        db = History(self.path)
        self.addCleanup(db.close)
        return db

    def test_series_averages_slots_and_keeps_gaps(self):
        now = int(time.time()) // 3600 * 3600
        for offset, rsrp in ((3000, -100), (2990, -90), (60, -80)):
            self.db.add_sample('Home', {**SIG, 'rsrp_4g_num': rsrp}, ts=now - offset)
        self.db.add_sample('Other', SIG, ts=now - 60)
        rows = self.db.series('Home', hours=1, points=60, now=now)['rows']
        self.assertEqual([r['rsrp4'] for r in rows], [-95.0, -80.0])
        self.assertEqual((rows[0]['rsrp4_min'], rows[0]['rsrp4_max']), (-100.0, -90.0))

    def test_usage_counts_only_what_was_added_and_survives_a_counter_reset(self):
        noon = time.mktime((2026, 12, 22, 12, 0, 0, 0, 0, -1))
        added = [self.db.add_counter('Home', total, noon) for total in (5000, 5600, 5600, 100, 150)]
        self.assertEqual(added, [0, 600, 0, 100, 50])
        self.assertEqual(self.db.usage('Home', '2026-12-01'), [{'day': '2026-12-22', 'bytes': 750}])

    def test_usage_while_the_app_was_closed_is_spread_over_the_days(self):
        start = time.mktime((2026, 11, 29, 12, 0, 0, 0, 0, -1))
        self.db.add_counter('Home', 1000, start)
        self.db.add_counter('Home', 5000, start + 2 * 86400)
        self.assertEqual(self.db.usage('Home', '2026-11-01'), [
            {'day': '2026-11-29', 'bytes': 1000}, {'day': '2026-11-30', 'bytes': 2000}, {'day': '2026-12-01', 'bytes': 1000}])

    def test_old_samples_are_dropped_on_open(self):
        self.db.add_sample('Home', SIG, ts=time.time() - (KEEP_DAYS + 1) * 86400)
        self.db.add_sample('Home', SIG)
        self.db.close()
        self.assertEqual(self.open().cells('Home', days=KEEP_DAYS + 5)[0]['n'], 1)

    def test_a_damaged_file_is_set_aside(self):
        self.db.close()
        for name in os.listdir(self.tmp.name):
            os.remove(os.path.join(self.tmp.name, name))
        with open(self.path, 'wb') as f:
            f.write(b'not a database' * 100)
        db = self.open()
        db.add_event('Home', 'outage', seconds=5)
        self.assertEqual(db.events('Home')[0]['seconds'], 5)
        self.assertTrue(any('.broken-' in n for n in os.listdir(self.tmp.name)))

    def test_a_full_disk_does_not_set_a_good_history_aside(self):
        self.db.add_event('Home', 'outage', seconds=5)
        self.db.close()
        with mock.patch.object(History, '_open', side_effect=sqlite3.OperationalError('database or disk is full')):
            with self.assertRaises(sqlite3.OperationalError):
                History(self.path)
        self.assertEqual(self.open().events('Home')[0]['seconds'], 5)

    def test_cells_share_export_and_rename(self):
        for _ in range(3):
            self.db.add_sample('Home', SIG)
        self.db.add_sample('Home', {**SIG, 'pci': '99'})
        self.db.rename_profile('Home', 'البيت')
        self.assertEqual([c['share'] for c in self.db.cells('البيت')], [75.0, 25.0])
        out = os.path.join(self.tmp.name, 'out.csv')
        self.assertEqual(self.db.export_csv('البيت', out), 4)
        with open(out, encoding='utf-8-sig', newline='') as f:
            self.assertEqual(len(list(csv.reader(f))), 5)


class CellTests(unittest.TestCase):
    def test_frequencies(self):
        self.assertEqual(cells.lte_frequency('1300'), (3, 1815.0))
        self.assertEqual(cells.lte_frequency(9310), (28, 768.0))
        self.assertIsNone(cells.lte_frequency('--'))
        self.assertEqual(cells.nr_frequency('640704'), 3610.56)
        self.assertEqual(cells.nr_frequency(462270), 2311.35)

    def test_cell_identity(self):
        self.assertEqual(cells.split_lte_cell(str(100123 * 256 + 3)), {'enb': 100123, 'sector': 3})
        self.assertIsNone(cells.split_lte_cell('--'))
        self.assertIsNone(cells.split_lte_cell('REDACTED'))

    def test_describe_cell_leaves_unknowns_out(self):
        self.assertEqual(cells.describe_cell({'cell_id': '--', 'earfcn': '--'}), {})
        self.assertEqual(cells.describe_cell({'plmn': '42001', 'earfcn': '1300'}), {'lte_mhz': 1815.0, 'operator': 'STC'})


if __name__ == '__main__':
    unittest.main()
