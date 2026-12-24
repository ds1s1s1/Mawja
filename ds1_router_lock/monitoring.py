"""Everything that keeps running while the app is open: live readings, history, reconnecting,
the internet outage guard, the data quota and the schedule. Mixed into MawjaAPI."""

import calendar
import time
import uuid

from .constants import PING_SERVERS
from .i18n import tr
from .routers.huawei import HuaweiAuthError
from .routers.tplink import TPLinkAuthError
from .routers.zte import ZTEAuthError
from .services.history import History
from .services.ping import ping_once
from .services.watchdogs import check_band_guard_drift
from .storage import load_settings

AUTH_ERRORS = (HuaweiAuthError, TPLinkAuthError, ZTEAuthError)

LIVE_INTERVALS = (0, 2, 5, 10, 30, 60)
SAMPLE_EVERY = 30        # seconds between rows in the history
LOST_AFTER = 3           # failed readings in a row before the link counts as lost
RETRY_DELAYS = (5, 10, 20, 40, 60)
GUARD_EVERY = 15
OUTAGE_AFTER = 3         # failed internet checks in a row, one per guard round
REBOOT_AFTER = 180       # seconds without internet before the guard may reboot the router
REBOOT_GAP = 3600        # and never more often than this
REATTACH_GAP = 600       # between reconnects by the ping or 5G guard, doubled each time it did not help
MAX_RELOCKS = 3          # locks in a row that did not stick before the band guard lets go
SCHEDULE_ACTIONS = ('reboot', 'reattach', 'preset', 'auto', 'speedtest')
GB = 1_000_000_000


class MonitoringMixin:
    def _init_monitoring(self):
        self._history = None
        interval = self._settings.get('live_interval', 5)
        self._live_interval = interval if interval in LIVE_INTERVALS else 5
        self._live_failures = 0
        self._want_link = False
        self._retry_at = 0.0
        self._retry_count = 0
        self._last_sample_ts = 0.0
        self._last_seen = {}
        self._last_ping = None

        self._outage_strikes = 0
        self._outage_since = None
        self._outage_reattached = False
        self._last_guard_reboot = 0.0

        self._ping_strikes = 0
        self._nr_seen = False
        self._nr_misses = 0
        self._guard_reattaches = {}  # guard: (tries in a row, time of the last one)
        self._guard_relocks = 0
        self._last_guard_error = ''

        self._schedule_done = {}

    @property
    def _db(self):
        if self._history is None:
            self._history = History()
        return self._history

    # ---------------------------------------------------------------- live readings

    def _live_worker(self):
        while not self._closed:
            try:
                wait = self._live_tick()
            except Exception as e:
                self._report_exception(e)
                wait = 5
            self._stop_event.wait(wait)

    def _live_tick(self):
        """One round. Returns the seconds to wait before the next one."""
        if self._want_link and not self._active_engine and not self._connecting:
            if time.time() >= self._retry_at:
                self._try_reconnect()
            return 1.0
        if not self._active_engine or not self._live_interval or self._is_running_task or self._alignment_active:
            return 1.0
        try:
            sig = self._read_unified_signal()
        except AUTH_ERRORS as e:
            self._login_refused(e)
            return 1.0
        except Exception as e:
            self._live_failures += 1
            if self._live_failures >= LOST_AFTER:
                self._drop_link(tr('Lost the router. {error} Reconnecting...', error=e))
            return self._live_interval
        self._live_failures = 0
        self._publish_signal(sig)
        return self._live_interval

    def _publish_signal(self, sig):
        if not self._active_engine:
            return  # disconnected while the reading was on its way
        self._last_signal = sig
        self._emit('signal', sig)
        if self._tray:
            self._tray.set_text(f"Mawja  {sig.get('band_disp')}  {sig.get('rsrp_str')}")
        try:
            self._record(sig)
        except Exception as e:
            self._report_exception(e)

    def _record(self, sig):
        now = time.time()
        profile = self._active_profile_name
        if sig.get('nr_active'):
            self._nr_seen = True
        seen = {'cell': (sig.get('cell_id'), sig.get('pci')), 'band': sig.get('band_disp'), 'nr': bool(sig.get('nr_active'))}
        before, self._last_seen = self._last_seen, seen
        if before:
            if before['cell'] != seen['cell'] and '--' not in seen['cell']:
                self._db.add_event(profile, 'cell', f"PCI {before['cell'][1]} → {seen['cell'][1]}")
            if before['band'] != seen['band']:
                self._db.add_event(profile, 'band', f"{before['band']} → {seen['band']}")
            if before['nr'] != seen['nr']:
                self._db.add_event(profile, 'nr_back' if seen['nr'] else 'nr_lost')
        if now - self._last_sample_ts < SAMPLE_EVERY:
            return
        self._last_sample_ts = now
        self._db.add_sample(profile, sig, ping=self._last_ping)
        total = str(sig.get('total_statistics') or '')
        if total.isdigit() and self._db.add_counter(profile, int(total)):
            self._check_quota()

    def set_live_interval(self, seconds):
        try:
            value = int(seconds)
        except (TypeError, ValueError):
            value = -1
        if value not in LIVE_INTERVALS:
            return _failed(tr('Unknown refresh interval.'))
        self._live_interval = value
        self._save_setting('live_interval', value)
        return _done({'live_interval': value})

    # ---------------------------------------------------------------- losing and finding the router

    def _drop_link(self, message, retry=True, delay=0):
        self._active_engine = None
        self._close_active_sessions()
        self._live_failures = 0
        self._want_link = retry
        self._retry_count = 0
        self._retry_at = time.time() + (delay or RETRY_DELAYS[0])
        self._emit('connection', self._connection_snapshot('reconnecting' if retry else 'failed'))
        if retry:
            self._append_log(message)
        else:
            self._notify(message, 'error')

    def _login_refused(self, error):
        """Never repeat a refused password: the router locks the account after a few."""
        self._drop_link(tr('Connection error: {error}', error=error), retry=False)

    def _try_reconnect(self):
        self._connecting = True
        try:
            if self._open_router():
                self._append_log(tr('Back online with the router.'))
        except AUTH_ERRORS as e:
            self._login_refused(e)
        except Exception:
            self._active_engine = None
            self._close_active_sessions()
            self._retry_count += 1
            self._retry_at = time.time() + RETRY_DELAYS[min(self._retry_count, len(RETRY_DELAYS) - 1)]
        finally:
            self._connecting = False

    # ---------------------------------------------------------------- guards

    def _watchdogs_worker(self):
        while not self._stop_event.wait(GUARD_EVERY):
            for tick in (self._internet_tick, self._guard_tick, self._schedule_tick):
                try:
                    tick()
                except AUTH_ERRORS as e:
                    self._login_refused(e)
                except Exception as e:
                    text = str(e)
                    if text != self._last_guard_error:
                        self._last_guard_error = text
                        self._append_log(tr('Guard error: {error}', error=e))

    def _internet_up(self):
        for host in ('1.1.1.1', '8.8.8.8'):
            rtt = ping_once(host, timeout_ms=1500)
            if rtt is not None:
                self._last_ping = rtt
                return True
        self._last_ping = None
        return False

    def _internet_tick(self, now=None):
        now = time.time() if now is None else now
        if not self._active_engine or self._is_running_task or self._live_failures:
            return
        if self._internet_up():
            if self._outage_since is not None:
                seconds = int(now - self._outage_since)
                self._db.add_event(self._active_profile_name, 'outage', seconds=seconds, ts=self._outage_since)
                self._notify(tr('The internet is back after {seconds} seconds.', seconds=seconds), 'success')
            self._outage_strikes, self._outage_since, self._outage_reattached = 0, None, False
            return

        self._outage_strikes += 1
        if self._outage_strikes == 1:
            self._first_strike = now
        if self._outage_strikes < OUTAGE_AFTER:
            return
        if self._outage_since is None:
            self._outage_since = self._first_strike
            self._notify(tr('The router is connected but the internet is down.'), 'error')
        if not self._net_guard:
            return
        if not self._outage_reattached:
            self._outage_reattached = True
            self._append_log(tr('Internet guard: reconnecting to the tower...'))
            self._with_task(tr('Reconnecting...'), lambda: self._perform_wan_reattach(silent=True))
        elif (self._net_guard_reboot and now - self._outage_since >= REBOOT_AFTER
              and now - self._last_guard_reboot >= REBOOT_GAP):
            self._notify(tr('Internet guard: still no internet, restarting the router.'), 'warn')
            self._reboot_now()

    def _guard_reattach(self, guard, message):
        """Reconnect to the tower, waiting twice as long each time while it does not help."""
        tries, last = self._guard_reattaches.get(guard, (0, 0.0))
        if tries and time.time() - last < REATTACH_GAP * 2 ** min(tries - 1, 4):
            return
        self._guard_reattaches[guard] = (tries + 1, time.time())
        self._append_log(message)
        self._with_task(tr('Reconnecting...'), lambda: self._perform_wan_reattach(silent=True))

    def _guard_happy(self, guard):
        if guard in self._guard_reattaches:
            self._guard_reattaches[guard] = (1, self._guard_reattaches[guard][1])

    def _adopt_saved_lock(self):
        """True when the command line changed the lock meanwhile. That one counts now, so do not fight it."""
        name = self._active_profile_name
        saved = load_settings().get('last_locks') or {}
        if saved.get(name) == (self._settings.get('last_locks') or {}).get(name):
            return False
        self._settings['last_locks'] = saved
        self._sync_lock_from_router()
        self._emit('connection', self._connection_snapshot())
        return True

    def _guard_tick(self):
        if not self._active_engine or self._is_running_task or self._alignment_active or self._outage_since:
            return
        if self._ping_guard:
            target_ip = PING_SERVERS.get(self._ping_server_label, '1.1.1.1')
            average, _ = self._measure_ping(target_ip, count=3)
            # No answer at all says nothing about the line: the server may be blocked, and outages have their own guard
            if average is None or average <= self._ping_limit_ms:
                self._ping_strikes = 0
                if average is not None:
                    self._guard_happy('ping')
            else:
                self._ping_strikes += 1
            if self._ping_strikes >= 2:
                self._ping_strikes = 0
                self._guard_reattach('ping', tr('Ping guard: ping is high, reconnecting...'))

        if self._guard_5g and self._nr_seen:
            sig = self._read_unified_signal()
            if sig['nr_active']:
                self._nr_misses = 0
                self._guard_happy('nr')
            else:
                self._nr_misses += 1
                self._trigger_ca_burst()
                if self._nr_misses >= 4:
                    self._guard_reattach('nr', tr('5G guard: 5G did not come back, reconnecting...'))

        if self._band_guard and self._lock_armed:
            with self._api_lock:
                differs = check_band_guard_drift(
                    self._active_engine, self._client, self._locked_hex_target, self._locked_nr_list)
            if not differs:
                self._guard_relocks = 0
            elif self._adopt_saved_lock():
                pass
            elif self._guard_relocks >= MAX_RELOCKS:
                self._lock_armed = False
                self._notify(tr('Band guard: the router keeps leaving your lock, so the guard stopped. Lock again to restart it.'), 'warn')
            else:
                self._guard_relocks += 1
                self._notify(tr('Band guard: the router left your lock, putting it back.'), 'warn')
                self._db.add_event(self._active_profile_name, 'guard', self._lock_label())
                self._with_task(tr('Locking bands...'), lambda: self._apply_band_raw(
                    self._locked_hex_target, self._locked_mode_target, self._locked_nr_list, silent=True))

    # ---------------------------------------------------------------- history for the UI

    def _month_start(self, today=None):
        """First day of the current billing month."""
        today = today or time.localtime()
        first = max(1, min(28, int(self._settings.get('quota_day', 1) or 1)))
        year, month = today.tm_year, today.tm_mon
        if today.tm_mday < first:
            year, month = (year, month - 1) if month > 1 else (year - 1, 12)
        return f'{year:04d}-{month:02d}-{first:02d}'

    def _usage_summary(self):
        start = self._month_start()
        days = self._db.usage(self._active_profile_name, start)
        today = time.strftime('%Y-%m-%d')
        year, month, first = (int(x) for x in start.split('-'))
        return {
            'today': sum(d['bytes'] for d in days if d['day'] == today),
            'month': sum(d['bytes'] for d in days),
            'days': days,
            'since': start,
            'length': calendar.monthrange(year, month)[1],
            'quota_gb': self._settings.get('quota_gb', 0),
            'quota_day': first,
        }

    def _check_quota(self):
        quota = float(self._settings.get('quota_gb') or 0) * GB
        if not quota:
            return
        used = self._usage_summary()['month']
        level = 100 if used >= quota else 80 if used >= quota * 0.8 else 0
        mark = f'{self._month_start()}:{level}'
        if level and self._settings.get('quota_warned') != mark:
            self._save_setting('quota_warned', mark)
            self._notify(tr('You used {percent}% of your data plan ({used} GB).',
                            percent=int(used / quota * 100), used=round(used / GB, 1)), 'warn')

    def set_quota(self, gigabytes=0, reset_day=1):
        try:
            quota = max(0.0, float(str(gigabytes or 0).replace('٫', '.')))
            day = int(reset_day)
            if quota > 1e9:
                raise ValueError(quota)
        except (TypeError, ValueError):
            return _failed(tr('Enter a number of gigabytes.'))
        if not 1 <= day <= 28:
            return _failed(tr('The reset day must be between 1 and 28.'))
        self._settings.update(quota_gb=quota, quota_day=day, quota_warned='')
        self._save_settings()
        return _done(self._usage_summary())

    def get_history(self, hours=24):
        hours = max(1, min(24 * 30, float(hours or 24)))
        profile = self._active_profile_name
        return _done({
            'hours': hours,
            'profile': profile,
            'series': self._db.series(profile, hours),
            'by_hour': self._db.by_hour(profile),
            'cells': self._db.cells(profile),
            'events': self._db.events(profile),
            'speedtests': self._db.speedtests(profile),
            'usage': self._usage_summary(),
        })

    def export_history(self):
        path = self._ask_save_path(f"mawja-{time.strftime('%Y-%m-%d')}.csv", 'CSV (*.csv)')
        if not path:
            return _done({'saved': False})
        try:
            rows = self._db.export_csv(self._active_profile_name, path)
        except OSError as e:
            return _failed(tr('Could not write the file: {error}', error=e))
        return _done({'saved': True, 'rows': rows, 'path': path})

    def clear_history(self):
        self._db.clear(self._active_profile_name)
        return self.get_history()

    # ---------------------------------------------------------------- schedule

    def save_schedule(self, items):
        clean = []
        for item in items or []:
            try:
                hour, minute = (int(x) for x in str(item.get('time', '')).split(':'))
                days = sorted({int(d) for d in item.get('days') or range(7)})
            except (ValueError, AttributeError, TypeError):
                return _failed(tr('Enter the time as HH:MM.'))
            if not (0 <= hour < 24 and 0 <= minute < 60) or any(not 0 <= d <= 6 for d in days):
                return _failed(tr('Enter the time as HH:MM.'))
            if item.get('action') not in SCHEDULE_ACTIONS:
                return _failed(tr('Pick what the schedule should do.'))
            if item['action'] == 'preset' and not (item.get('lte_hex') or item.get('nr_bands')):
                return _failed(tr('Pick the bands for this schedule.'))
            clean.append({
                'id': str(item.get('id') or uuid.uuid4().hex[:8]),
                'time': f'{hour:02d}:{minute:02d}', 'days': days, 'action': item['action'],
                'enabled': bool(item.get('enabled', True)), 'label': str(item.get('label') or '')[:60],
                'lte_hex': str(item.get('lte_hex') or 'AUTO'), 'mode': str(item.get('mode') or '00'),
                'nr_bands': [int(b) for b in item.get('nr_bands') or [] if str(b).isdigit()],
            })
        self._save_setting('schedule', clean)
        return _done({'schedule': clean})

    def _schedule_tick(self, now=None):
        moment = time.localtime(now)
        clock, today = time.strftime('%H:%M', moment), time.strftime('%Y-%m-%d', moment)
        for item in self._settings.get('schedule') or []:
            if (not item.get('enabled') or item['time'] != clock or moment.tm_wday not in item['days']
                    or self._schedule_done.get(item['id']) == today):
                continue
            if not self._active_engine or self._is_running_task:
                continue  # stays due for the rest of this minute
            self._schedule_done[item['id']] = today
            self._append_log(tr('Schedule: running the {time} task.', time=item['time']))
            action = item['action']
            if action == 'reboot':
                self._reboot_now()
            elif action == 'reattach':
                self.reattach_wan()
            elif action == 'speedtest':
                self.run_speedtest()
            elif action == 'auto':
                self.reset_bands()
            else:
                self.apply_band_preset(item['lte_hex'], item['mode'], nr_bands=item['nr_bands'])


def _done(data=None):
    return {'ok': True, 'data': data, 'error': None}


def _failed(message):
    return {'ok': False, 'data': None, 'error': str(message)}
