import { useState } from 'react';
import { Antenna, Award, Volume2, VolumeX } from 'lucide-react';
import type {
  AlignmentData,
  AntennaBenchRow,
  BootstrapData,
  ConnectionState,
  SignalData,
  TaskStatus,
  WatchdogsState,
} from '../../types';
import { AnimatedSignalBar } from '../SignalMeters';
import { formatDeltaDb, SwitchRow } from './SharedPrimitives';

interface GuardsTabProps {
  boot: BootstrapData;
  connection: ConnectionState;
  signal: SignalData | null;
  task: TaskStatus;
  watchdogs: WatchdogsState;
  alignment: AlignmentData;
  antennaBench: AntennaBenchRow[];
  pingServer: string;
  actions: {
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
    startGatewayHunter: (targetMs: number, serverLabel: string) => void;
    setAntennaMode: (mode: string) => void;
    runAntennaBenchmark: (profile: string) => void;
    toggleAlignment: (enable?: boolean, sound?: boolean) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function GuardsTab({
  boot,
  connection,
  signal,
  task,
  watchdogs,
  alignment,
  antennaBench,
  pingServer,
  actions,
  t,
}: GuardsTabProps) {
  const [pingLimit, setPingLimit] = useState<number>(Math.round(watchdogs.ping_limit_ms || 130));
  const [targetPing, setTargetPing] = useState('45');
  const [selectedAntenna, setSelectedAntenna] = useState<string>('external');

  const connected = connection.connected;
  const caps = connection.capabilities;
  const busy = task.busy;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
      {/* Left: Watchdogs + Gateway Hunter */}
      <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2.5">
        <div className="space-y-1.5">
          <h2 className="text-xs font-semibold text-slate-100 px-1">{t('Guards and gateway hunter')}</h2>
          <div className="rounded-lg bg-[#090C11] border border-white/10 divide-y divide-white/5">
            <SwitchRow
              checked={watchdogs.safe_lock ?? true}
              onChange={(v) => actions.setWatchdog('safe_lock', v)}
              label={t('Safe-Lock (auto-revert on dead lock)')}
            />
            <SwitchRow
              checked={watchdogs.ca_keepalive}
              onChange={(v) => actions.setWatchdog('ca_keepalive', v)}
              label={t('Keep CA carriers active')}
            />
            <SwitchRow
              checked={watchdogs.band_guard}
              onChange={(v) => actions.setWatchdog('band_guard', v)}
              label={t('Band guard: put the lock back if the router changes it')}
            />
            <SwitchRow
              checked={watchdogs.guard_5g}
              onChange={(v) => actions.setWatchdog('guard_5g', v)}
              label={t('5G guard: wake 5G back up if it drops while gaming')}
            />
            <SwitchRow
              checked={watchdogs.net_guard ?? false}
              onChange={(v) => actions.setWatchdog('net_guard', v)}
              label={t('Internet guard: reconnect when the internet stops')}
            />
            <SwitchRow
              checked={watchdogs.net_guard_reboot ?? false}
              disabled={!watchdogs.net_guard}
              onChange={(v) => actions.setWatchdog('net_guard_reboot', v)}
              label={t('Restart the router if it stays down for 3 minutes')}
              description={t('Once an hour at most')}
            />
            <div className="pb-2">
              <SwitchRow
                checked={watchdogs.ping_guard}
                onChange={(v) => actions.setWatchdog('ping_guard', v, pingLimit)}
                label={t('Ping guard: reconnect when ping goes above (ms):')}
              />
              <div className="flex items-center gap-3 px-3 pt-1">
                <span className="text-[10px] text-slate-400 whitespace-nowrap">{t('Threshold')}</span>
                <input
                  type="range"
                  min={40}
                  max={300}
                  step={5}
                  value={pingLimit}
                  onChange={(e) => setPingLimit(Number(e.target.value))}
                  onMouseUp={() => actions.setWatchdog('ping_limit_ms', true, pingLimit)}
                  onTouchEnd={() => actions.setWatchdog('ping_limit_ms', true, pingLimit)}
                  onKeyUp={() => actions.setWatchdog('ping_limit_ms', true, pingLimit)}
                  aria-label={t('Threshold')}
                  className="mawja-slider flex-1"
                />
                <span className="rf-num text-xs font-semibold text-sky-300 w-14 text-end">{pingLimit} ms</span>
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-lg bg-[#090C11] border border-white/10 p-3 flex flex-wrap items-center gap-2">
          <div className="w-full text-xs font-medium text-amber-300">
            {t('Gateway hunter: reconnect until you get the ping you want')}
          </div>
          <label htmlFor="target-ping" className="text-[11px] text-slate-400">{t('Target ping below (ms):')}</label>
          <input
            id="target-ping"
            inputMode="numeric"
            value={targetPing}
            onChange={(e) => setTargetPing(e.target.value)}
            dir="ltr"
            className="rf-num h-8 w-16 rounded-lg bg-[#0F141D] border border-white/10 px-2 text-xs text-center text-slate-100"
          />
          <button
            type="button"
            disabled={!connected || busy}
            onClick={() => actions.startGatewayHunter(Number(targetPing) || 45, pingServer)}
            className="ms-auto h-8 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white transition-colors cursor-pointer active:scale-[0.98]"
          >
            {t('Start hunting')}
          </button>
        </div>
      </div>

      {/* Right: Antenna Modes + A/B Auto-Benchmark + Pro Alignment Studio */}
      <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2.5">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Antenna className="w-3.5 h-3.5 text-emerald-400" strokeWidth={1.75} />
              {t('Antenna port')}
            </h2>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={!connected || busy}
                onClick={() => actions.runAntennaBenchmark('balanced')}
                className="h-7 px-2.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/35 border border-emerald-500/35 disabled:opacity-35 text-[11px] font-medium text-emerald-200 flex items-center gap-1 transition-colors cursor-pointer"
              >
                <Award className="w-3 h-3" strokeWidth={1.75} />
                {t('Antenna A/B Bench')}
              </button>
              <button
                type="button"
                disabled={!connected || !caps.antenna_modes.includes(selectedAntenna)}
                onClick={() => actions.setAntennaMode(selectedAntenna)}
                className="h-7 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-[11px] font-semibold text-white transition-colors cursor-pointer"
              >
                {t('Apply antenna')}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
            {boot.antenna_modes.map((am) => {
              const supported = !connected || caps.antenna_modes.includes(am.key);
              const chosen = selectedAntenna === am.key;
              return (
                <button
                  key={am.key}
                  type="button"
                  disabled={!supported}
                  onClick={() => setSelectedAntenna(am.key)}
                  className={`rounded-lg p-2 border text-start transition-colors cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed ${
                    chosen && supported
                      ? 'bg-cyan-500/15 border-cyan-400 text-cyan-50'
                      : 'bg-[#090C11] border-white/10 text-slate-300 hover:border-slate-600'
                  }`}
                >
                  <div className="rf-num text-xs font-semibold">{am.name}</div>
                  <div className="text-[10px] text-slate-400 truncate mt-0.5">{t(am.desc)}</div>
                </button>
              );
            })}
          </div>

          {antennaBench.length > 0 && (
            <div className="overflow-x-auto rounded-lg border border-white/10 bg-[#090C11]">
              <table className="w-full text-[11px] text-start">
                <thead className="text-slate-400 border-b border-white/10">
                  <tr>
                    <th className="py-1 px-2 text-start font-medium">{t('Antenna')}</th>
                    <th className="py-1 px-2 text-start font-medium">DL</th>
                    <th className="py-1 px-2 text-start font-medium">UL</th>
                    <th className="py-1 px-2 text-start font-medium">{t('Ping')}</th>
                    <th className="py-1 px-2 text-start font-medium">5G SINR</th>
                    <th className="py-1 px-2 text-end" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 rf-num">
                  {antennaBench.map((row, idx) => (
                    <tr key={row.mode} className={idx === 0 ? 'bg-emerald-500/8' : ''}>
                      <td className="py-1 px-2 font-sans font-semibold text-slate-100 capitalize">{row.mode}</td>
                      <td className="py-1 px-2 text-emerald-300">{row.dl_mbps}M</td>
                      <td className="py-1 px-2 text-cyan-300">{row.ul_mbps}M</td>
                      <td className="py-1 px-2 text-sky-300">{row.ping_ms != null ? `${row.ping_ms}ms` : '--'}</td>
                      <td className="py-1 px-2 text-slate-200">{row.sinr_5g}</td>
                      <td className="py-1 px-2 text-end font-sans">
                        <button
                          type="button"
                          disabled={!connected}
                          onClick={() => actions.setAntennaMode(row.mode)}
                          className="px-2 py-0.5 rounded bg-slate-800 hover:bg-blue-600 text-[10px] text-slate-100 cursor-pointer"
                        >
                          {t('Lock winner')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Pro Alignment Studio */}
        <div className="rounded-xl bg-[#090C11] border border-white/10 p-3 flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-emerald-300">{t('Pro Alignment Studio')}</span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => actions.setWatchdog('alignment_sound', !watchdogs.alignment_sound)}
                className={`h-7 px-2.5 rounded-lg border text-[11px] flex items-center gap-1 transition-colors cursor-pointer ${
                  watchdogs.alignment_sound
                    ? 'bg-emerald-500/12 border-emerald-500/40 text-emerald-300'
                    : 'bg-slate-900 border-white/10 text-slate-400'
                }`}
              >
                {watchdogs.alignment_sound ? <Volume2 className="w-3.5 h-3.5" strokeWidth={1.75} /> : <VolumeX className="w-3.5 h-3.5" strokeWidth={1.75} />}
                {t('Sound')}
              </button>
              <button
                type="button"
                disabled={!connected}
                onClick={() => actions.toggleAlignment(!alignment.active, watchdogs.alignment_sound)}
                className={`h-7 px-3 rounded-lg text-[11px] font-semibold text-white transition-colors cursor-pointer disabled:opacity-35 ${
                  alignment.active ? 'bg-rose-600 hover:bg-rose-500' : 'bg-emerald-600 hover:bg-emerald-500'
                }`}
              >
                {alignment.active ? t('Stop meter') : t('Start live meter')}
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-baseline justify-between gap-2">
              <div className="flex items-baseline gap-2">
                <span className="rf-num text-xs text-slate-400">RSRP</span>
                <span className="rf-num text-lg font-semibold text-slate-50">
                  {alignment.rsrp_str || signal?.rsrp_str || '--'}
                </span>
                {alignment.delta_rsrp != null && (
                  <bdi
                    dir="ltr"
                    className={`rf-num text-[11px] font-semibold px-1.5 py-0.5 rounded ${
                      alignment.delta_rsrp >= 0 ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'
                    }`}
                  >
                    {formatDeltaDb(alignment.delta_rsrp)}
                  </bdi>
                )}
              </div>
              <span className="text-[11px] text-emerald-300">
                {t('Best RSRP')}:{' '}
                <bdi dir="ltr" className="rf-num font-semibold">
                  {alignment.peak_rsrp != null ? `${alignment.peak_rsrp}dBm` : '--'}
                </bdi>
              </span>
            </div>
            <AnimatedSignalBar
              value={alignment.active ? (alignment.norm_rsrp ?? 0) : (signal?.rsrp_4g_norm ?? 0)}
              peakValue={alignment.peak_rsrp_norm ?? null}
              accent="emerald"
              height={10}
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-baseline justify-between gap-2">
              <div className="flex items-baseline gap-2">
                <span className="rf-num text-xs text-slate-400">SINR</span>
                <span className="rf-num text-lg font-semibold text-slate-50">
                  {alignment.sinr_str || signal?.sinr_str || '--'}
                </span>
                {alignment.delta_sinr != null && (
                  <bdi
                    dir="ltr"
                    className={`rf-num text-[11px] font-semibold px-1.5 py-0.5 rounded ${
                      alignment.delta_sinr >= 0 ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'
                    }`}
                  >
                    {formatDeltaDb(alignment.delta_sinr)}
                  </bdi>
                )}
              </div>
              <span className="text-[11px] text-amber-300">
                {t('Best SINR')}:{' '}
                <bdi dir="ltr" className="rf-num font-semibold">
                  {alignment.peak_sinr != null ? `${alignment.peak_sinr}dB` : '--'}
                </bdi>
              </span>
            </div>
            <AnimatedSignalBar
              value={alignment.active ? (alignment.norm_sinr ?? 0) : (signal?.sinr_4g_norm ?? 0)}
              peakValue={alignment.peak_sinr_norm ?? null}
              accent="amber"
              height={10}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
