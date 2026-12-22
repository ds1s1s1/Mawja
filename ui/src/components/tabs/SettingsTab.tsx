import { useState } from 'react';
import { CalendarClock, Download, FolderOpen, MonitorSmartphone, PictureInPicture2, RefreshCw, Trash2, Upload } from 'lucide-react';
import type { BootstrapData, DesktopOption, DesktopOptions, ScheduleAction, ScheduleItem, Translate, UpdateInfo } from '../../types';
import { BTN_GHOST, BTN_PRIMARY, dateLocale, FIELD, SwitchRow } from './SharedPrimitives';

interface SettingsTabProps {
  boot: BootstrapData;
  desktop: DesktopOptions;
  schedule: ScheduleItem[];
  liveInterval: number;
  update: UpdateInfo | null;
  sel4g: number[];
  sel5g: number[];
  netMode: string;
  actions: {
    setDesktopOption: (name: DesktopOption, enabled: boolean) => void;
    setLiveInterval: (seconds: number) => void;
    saveSchedule: (items: Array<Partial<ScheduleItem>>) => void;
    openMiniWindow: () => void;
    openDataFolder: () => void;
    exportBackup: () => void;
    importBackup: () => void;
    checkUpdate: () => void;
    openRelease: () => void;
  };
  t: Translate;
}

const OPTIONS: Array<{ key: DesktopOption; label: string; description?: string }> = [
  { key: 'auto_connect', label: 'Connect when the app opens', description: 'Uses the selected profile and its saved password.' },
  { key: 'start_with_windows', label: 'Start with Windows', description: 'Opens hidden next to the clock.' },
  { key: 'tray', label: 'Show an icon next to the clock' },
  { key: 'close_to_tray', label: 'Keep running when the window is closed', description: 'Guards, history and the schedule keep working.' },
  { key: 'notify', label: 'Windows notifications while the window is hidden' },
  { key: 'check_updates', label: 'Look for a new version when the app opens' },
];

const ACTIONS: Array<{ key: ScheduleAction; label: string }> = [
  { key: 'reboot', label: 'Restart the router' },
  { key: 'reattach', label: 'Reconnect to the tower' },
  { key: 'preset', label: 'Lock the bands ticked in the bands tab' },
  { key: 'auto', label: 'Go back to all bands' },
  { key: 'speedtest', label: 'Run a speed test' },
];

/** 0 is Monday. 2024-01-01 was a Monday. */
const dayName = (day: number) => new Date(Date.UTC(2024, 0, 1 + day)).toLocaleDateString(dateLocale(), { weekday: 'short', timeZone: 'UTC' });
const WEEK = [6, 0, 1, 2, 3, 4, 5];

const maskOf = (bands: number[]) =>
  bands.length ? bands.reduce((mask, b) => mask | (1n << BigInt(b - 1)), 0n).toString(16).toUpperCase() : 'AUTO';

export function SettingsTab({ boot, desktop, schedule, liveInterval, update, sel4g, sel5g, netMode, actions, t }: SettingsTabProps) {
  const [time, setTime] = useState('04:00');
  const [days, setDays] = useState<number[]>(WEEK);
  const [action, setAction] = useState<ScheduleAction>('reboot');

  const picked = [...sel4g.map((b) => `B${b}`), ...sel5g.map((n) => `n${n}`)].join(' + ');
  const canAdd = days.length > 0 && Boolean(time) && (action !== 'preset' || picked !== '');

  const add = () => {
    const bands = action === 'preset' ? { lte_hex: maskOf(sel4g), nr_bands: sel5g, mode: netMode, label: picked } : {};
    actions.saveSchedule([...schedule, { time, days, action, enabled: true, ...bands }]);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
      <div className="lg:col-span-5 flex flex-col gap-2.5">
        <div className="instrument-well rounded-xl p-3 space-y-2">
          <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
            <MonitorSmartphone className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
            {t('App')}
          </h2>
          <div className="rounded-lg bg-[#090C11] border border-white/10 divide-y divide-white/5">
            {OPTIONS.map((o) => (
              <SwitchRow
                key={o.key}
                checked={desktop[o.key]}
                onChange={(v) => actions.setDesktopOption(o.key, v)}
                label={t(o.label)}
                description={o.description && t(o.description)}
              />
            ))}
            <label className="flex items-center justify-between gap-3 px-2.5 py-2 text-xs font-medium text-slate-200">
              {t('Read the signal every')}
              <select value={liveInterval} onChange={(e) => actions.setLiveInterval(Number(e.target.value))} className={`${FIELD} cursor-pointer`}>
                {boot.live_intervals.map((s) => (
                  <option key={s} value={s} className="bg-slate-950">
                    {s === 0 ? t('Only when I press refresh') : t('{seconds} seconds', { seconds: s })}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button type="button" onClick={actions.openMiniWindow} className={`${BTN_GHOST} w-full`}>
            <PictureInPicture2 className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Open or close the small always-on-top window')}
          </button>
        </div>
      </div>

      <div className="lg:col-span-7 flex flex-col gap-2.5">
        <div className="instrument-well rounded-xl p-3 space-y-2">
          <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
            <CalendarClock className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
            {t('Schedule')}
          </h2>
          <p className="text-[11px] text-slate-400">{t('Runs while the app is open and connected to the router.')}</p>
          {schedule.length > 0 && (
            <ul className="rounded-lg bg-[#090C11] border border-white/10 divide-y divide-white/5">
              {schedule.map((item) => (
                <li key={item.id} className="flex items-center gap-1 pe-2">
                  <div className="flex-1 min-w-0">
                    <SwitchRow
                      checked={item.enabled}
                      onChange={(v) => actions.saveSchedule(schedule.map((s) => (s.id === item.id ? { ...s, enabled: v } : s)))}
                      label={`${item.time} · ${item.action === 'preset' ? t('Lock these bands') : t(ACTIONS.find((a) => a.key === item.action)?.label ?? '')}`}
                      description={[
                        item.days.length === 7 ? t('Every day') : WEEK.filter((d) => item.days.includes(d)).map(dayName).join(' '),
                        item.label && `\u2066${item.label}\u2069`,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    />
                  </div>
                  <button
                    type="button"
                    aria-label={t('Delete')}
                    title={t('Delete')}
                    onClick={() => actions.saveSchedule(schedule.filter((s) => s.id !== item.id))}
                    className="p-1.5 text-slate-500 hover:text-rose-300 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="rounded-lg bg-[#090C11] border border-white/10 p-2.5 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <input type="time" value={time} onChange={(e) => setTime(e.target.value)} aria-label={t('Time')} dir="ltr" className={`${FIELD} rf-num [color-scheme:dark]`} />
              <select value={action} onChange={(e) => setAction(e.target.value as ScheduleAction)} aria-label={t('What to do')} className={`${FIELD} flex-1 min-w-[180px] cursor-pointer`}>
                {ACTIONS.map((a) => (
                  <option key={a.key} value={a.key} className="bg-slate-950">{t(a.label)}</option>
                ))}
              </select>
              <button type="button" disabled={!canAdd} onClick={add} className={BTN_PRIMARY}>{t('Add')}</button>
            </div>
            <div className="flex flex-wrap items-center gap-1">
              {WEEK.map((d) => {
                const on = days.includes(d);
                return (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={on}
                    onClick={() => setDays(on ? days.filter((x) => x !== d) : [...days, d])}
                    className={`px-2 py-1 rounded-md border text-[11px] cursor-pointer transition-colors ${
                      on ? 'bg-sky-500/18 border-sky-400/70 text-sky-50' : 'bg-[#0F141D] border-white/10 text-slate-400'
                    }`}
                  >
                    {dayName(d)}
                  </button>
                );
              })}
              {action === 'preset' && (
                <span className="ms-auto text-[11px] text-slate-400">
                  {picked ? <bdi dir="ltr" className="rf-num text-cyan-300">{picked}</bdi> : t('Tick at least one band first.')}
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="instrument-well rounded-xl p-3 space-y-2">
          <h2 className="text-xs font-semibold text-slate-100">{t('Backup')}</h2>
          <p className="text-[11px] text-slate-400">{t('Profiles, presets, guards and the schedule. Passwords are not included.')}</p>
          <div className="flex flex-wrap gap-1.5">
            <button type="button" onClick={actions.exportBackup} className={BTN_GHOST}>
              <Download className="w-3 h-3" strokeWidth={1.75} />
              {t('Save a backup')}
            </button>
            <button type="button" onClick={actions.importBackup} className={BTN_GHOST}>
              <Upload className="w-3 h-3" strokeWidth={1.75} />
              {t('Restore a backup')}
            </button>
            <button type="button" onClick={actions.openDataFolder} className={BTN_GHOST}>
              <FolderOpen className="w-3 h-3" strokeWidth={1.75} />
              {t('Open the data folder')}
            </button>
          </div>
        </div>

        <div className="instrument-well rounded-xl p-3 flex flex-wrap items-center gap-2">
          <div className="flex-1 min-w-[180px]">
            <h2 className="text-xs font-semibold text-slate-100">{t('Updates')}</h2>
            <p className={`text-[11px] mt-0.5 ${update?.newer ? 'text-emerald-300' : 'text-slate-400'}`}>
              {update?.error
                ? t('Could not check for updates')
                : update?.newer
                  ? t('Version {version} is out', { version: update.latest ?? '' })
                  : update
                    ? t('You have the latest version')
                    : t('You have version {version}', { version: boot.version })}
            </p>
          </div>
          {update?.newer ? (
            <button type="button" onClick={actions.openRelease} className={BTN_PRIMARY}>{t('Download page')}</button>
          ) : (
            <button type="button" onClick={actions.checkUpdate} className={BTN_GHOST}>
              <RefreshCw className="w-3 h-3" strokeWidth={1.75} />
              {t('Check now')}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
