"""Signal samples, events, speed tests and data usage in one SQLite file under %APPDATA%\\Mawja."""

import csv
import os
import sqlite3
import threading
import time

from .. import storage

KEEP_DAYS = 30
SAMPLE_FIELDS = ('rsrp4', 'rsrq4', 'sinr4', 'rsrp5', 'sinr5', 'ping', 'rx', 'tx')

_SCHEMA = '''
CREATE TABLE IF NOT EXISTS samples (
    ts INTEGER, profile TEXT, rsrp4 REAL, rsrq4 REAL, sinr4 REAL, rsrp5 REAL, sinr5 REAL,
    ping REAL, rx REAL, tx REAL, band TEXT, cell TEXT, pci TEXT);
CREATE INDEX IF NOT EXISTS samples_ts ON samples (profile, ts);
CREATE TABLE IF NOT EXISTS events (ts INTEGER, profile TEXT, kind TEXT, detail TEXT, seconds INTEGER);
CREATE INDEX IF NOT EXISTS events_ts ON events (profile, ts);
CREATE TABLE IF NOT EXISTS speedtests (
    ts INTEGER, profile TEXT, dl REAL, ul REAL, ping REAL, jitter REAL, loaded REAL, band TEXT, provider TEXT);
CREATE TABLE IF NOT EXISTS usage (day TEXT, profile TEXT, bytes INTEGER, PRIMARY KEY (day, profile));
CREATE TABLE IF NOT EXISTS counters (profile TEXT PRIMARY KEY, bytes INTEGER, ts INTEGER);
'''


def _per_day(start, end, amount):
    """Spread traffic evenly over the days it covers. The app may have been closed for some of them."""
    start = min(start, end)
    left, at = amount, start
    while True:
        date = time.localtime(at)
        midnight = int(time.mktime((date.tm_year, date.tm_mon, date.tm_mday + 1, 0, 0, 0, 0, 0, -1)))
        day = time.strftime('%Y-%m-%d', date)
        if midnight > end:
            yield day, left
            return
        part = amount * (midnight - at) // (end - start)
        yield day, part
        left, at = left - part, midnight


class History:
    def __init__(self, path=None):
        self.path = path or os.path.join(storage.DATA_DIR, 'history.db')
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            self._db = self._open()
        except sqlite3.OperationalError:
            raise  # full disk or locked: nothing is wrong with the file itself
        except sqlite3.DatabaseError:
            # A damaged file must not stop the app. Keep it aside in case it can be repaired.
            os.replace(self.path, f'{self.path}.broken-{int(time.time())}')
            self._db = self._open()

    def _open(self):
        db = sqlite3.connect(self.path, check_same_thread=False)
        try:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(_SCHEMA)
            cutoff = int(time.time()) - KEEP_DAYS * 86400
            db.execute('DELETE FROM samples WHERE ts < ?', (cutoff,))
            db.execute('DELETE FROM events WHERE ts < ?', (cutoff,))
            db.commit()
        except sqlite3.DatabaseError:
            db.close()
            raise
        return db

    def close(self):
        with self._lock:
            self._db.close()

    def _write(self, sql, values):
        with self._lock:
            self._db.execute(sql, values)
            self._db.commit()

    def _rows(self, sql, values=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, values)]

    # ---------------------------------------------------------------- writing

    def add_sample(self, profile, sig, ping=None, ts=None):
        self._write('INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (
            int(ts or time.time()), profile, sig.get('rsrp_4g_num'), sig.get('rsrq_4g_num'), sig.get('sinr_4g_num'),
            sig.get('rsrp_5g_num'), sig.get('sinr_5g_num'), ping, sig.get('rx_speed'), sig.get('tx_speed'),
            sig.get('band_disp'), sig.get('cell_id'), sig.get('pci')))

    def add_event(self, profile, kind, detail='', seconds=None, ts=None):
        self._write('INSERT INTO events VALUES (?,?,?,?,?)', (int(ts or time.time()), profile, kind, detail, seconds))

    def add_speedtest(self, profile, dl, ul, ping, jitter=None, loaded=None, band='', provider='', ts=None):
        self._write('INSERT INTO speedtests VALUES (?,?,?,?,?,?,?,?,?)',
                    (int(ts or time.time()), profile, dl, ul, ping, jitter, loaded, band, provider))

    def add_counter(self, profile, total_bytes, now=None):
        """Feed the router's lifetime byte counter. Returns the bytes added since the last time."""
        now = int(now or time.time())
        with self._lock:
            row = self._db.execute('SELECT bytes, ts FROM counters WHERE profile = ?', (profile,)).fetchone()
            # A smaller number means the router reset its counter, so all of it is new
            added = 0 if row is None else (total_bytes - row['bytes'] if total_bytes >= row['bytes'] else total_bytes)
            self._db.execute('INSERT OR REPLACE INTO counters VALUES (?,?,?)', (profile, total_bytes, now))
            for day, part in _per_day(row['ts'], now, added) if added else ():
                self._db.execute('INSERT INTO usage VALUES (?,?,?) ON CONFLICT (day, profile) '
                                 'DO UPDATE SET bytes = bytes + excluded.bytes', (day, profile, part))
            self._db.commit()
        return added

    # ---------------------------------------------------------------- reading

    def series(self, profile, hours=24, points=240, now=None):
        """Averages in equal time slots. Slots with no data are missing, so the chart can show the gap."""
        now = int(now or time.time())
        since = now - int(hours * 3600)
        step = max(1, int(hours * 3600 / points))
        averages = ', '.join(f'ROUND(AVG({f}), 1) AS {f}' for f in SAMPLE_FIELDS)
        rows = self._rows(f'SELECT ts / {step} * {step} AS t, {averages}, MIN(rsrp4) AS rsrp4_min, '
                          'MAX(rsrp4) AS rsrp4_max FROM samples WHERE profile = ? AND ts > ? AND ts <= ? '
                          'GROUP BY t ORDER BY t', (profile, since, now))
        return {'from': since, 'to': now, 'step': step, 'rows': rows}

    def by_hour(self, profile, days=7):
        """Average signal, ping and rate for each hour of the day, local time."""
        return self._rows(
            "SELECT CAST(strftime('%H', ts, 'unixepoch', 'localtime') AS INTEGER) AS hour, ROUND(AVG(rsrp4), 1) AS rsrp4, "
            'ROUND(AVG(sinr4), 1) AS sinr4, ROUND(AVG(rsrq4), 1) AS rsrq4, ROUND(AVG(ping), 1) AS ping, COUNT(*) AS n '
            'FROM samples WHERE profile = ? AND ts > ? GROUP BY hour ORDER BY hour',
            (profile, int(time.time()) - days * 86400))

    def cells(self, profile, days=7):
        """Every cell and band seen, with how much of the time was spent on it."""
        rows = self._rows(
            'SELECT cell, pci, band, COUNT(*) AS n, ROUND(AVG(rsrp4), 1) AS rsrp4, ROUND(AVG(sinr4), 1) AS sinr4, '
            'ROUND(AVG(rsrp5), 1) AS rsrp5, ROUND(AVG(ping), 1) AS ping, MAX(ts) AS last FROM samples '
            'WHERE profile = ? AND ts > ? GROUP BY cell, pci, band ORDER BY n DESC LIMIT 20',
            (profile, int(time.time()) - days * 86400))
        total = sum(r['n'] for r in rows) or 1
        for r in rows:
            r['share'] = round(r['n'] / total * 100, 1)
        return rows

    def events(self, profile, limit=100):
        return self._rows('SELECT * FROM events WHERE profile = ? ORDER BY ts DESC, rowid DESC LIMIT ?', (profile, limit))

    def speedtests(self, profile, limit=50):
        return self._rows('SELECT * FROM speedtests WHERE profile = ? ORDER BY ts DESC, rowid DESC LIMIT ?', (profile, limit))

    def usage(self, profile, since_day):
        return self._rows('SELECT day, bytes FROM usage WHERE profile = ? AND day >= ? ORDER BY day', (profile, since_day))

    def export_csv(self, profile, path):
        rows = self._rows('SELECT * FROM samples WHERE profile = ? ORDER BY ts', (profile,))
        # utf-8-sig so Excel shows Arabic profile names correctly
        with open(path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['time', 'rsrp_4g', 'rsrq_4g', 'sinr_4g', 'rsrp_5g', 'sinr_5g', 'ping_ms',
                             'download_Bps', 'upload_Bps', 'band', 'cell', 'pci'])
            for r in rows:
                writer.writerow([time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r['ts'])),
                                 *(r[k] for k in ('rsrp4', 'rsrq4', 'sinr4', 'rsrp5', 'sinr5', 'ping', 'rx', 'tx',
                                                  'band', 'cell', 'pci'))])
        return len(rows)

    def clear(self, profile):
        with self._lock:
            for table in ('samples', 'events', 'speedtests', 'usage'):
                self._db.execute(f'DELETE FROM {table} WHERE profile = ?', (profile,))
            self._db.commit()

    def rename_profile(self, old, new):
        with self._lock:
            for table in ('samples', 'events', 'speedtests', 'usage', 'counters'):
                self._db.execute(f'UPDATE OR REPLACE {table} SET profile = ? WHERE profile = ?', (new, old))
            self._db.commit()
