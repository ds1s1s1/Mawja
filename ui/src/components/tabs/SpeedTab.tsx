import { useState } from 'react';
import { Activity, Gauge, Globe, RefreshCw } from 'lucide-react';
import type { BenchmarkRow, BootstrapData, ConnectionState, PingMatrixRow, SpeedData, TaskStatus } from '../../types';
import { AnimatedSignalBar, SpeedometerGauge } from '../SignalMeters';

interface SpeedTabProps {
  boot: BootstrapData;
  connection: ConnectionState;
  task: TaskStatus;
  speed: SpeedData | null;
  pingMatrix: PingMatrixRow[];
  benchmarkRows: BenchmarkRow[];
  pingServer: string;
  setPingServer: (s: string) => void;
  actions: {
    runSpeedtest: (serverLabel: string) => void;
    runBufferbloat: (serverLabel: string) => void;
    runPingMatrix: () => void;
    runPingBenchmark: (serverLabel: string) => void;
    runSpeedBenchmark: (profile: string, serverLabel: string) => void;
    applyBandPreset: (mask: string, mode: string, nr?: number[], label?: string) => void;
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function SpeedTab({
  boot,
  connection,
  task,
  speed,
  pingMatrix,
  benchmarkRows,
  pingServer,
  setPingServer,
  actions,
  t,
}: SpeedTabProps) {
  const [benchProfile, setBenchProfile] = useState<'balanced' | 'gaming' | 'download'>('balanced');
  const connected = connection.connected;
  const busy = task.busy;

  const gradeStyle = (letter?: string) => {
    if (letter === 'A+' || letter === 'A') return 'bg-emerald-500/15 text-emerald-300 border-emerald-400/50';
    if (letter === 'B') return 'bg-sky-500/15 text-sky-300 border-sky-400/45';
    if (letter === 'C') return 'bg-amber-500/15 text-amber-300 border-amber-400/45';
    return 'bg-rose-500/15 text-rose-300 border-rose-400/45';
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
      <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-xs font-semibold text-slate-100">{t('Speed, Ping & Bufferbloat')}</h2>
            {speed?.provider && (
              <span className="rf-num text-[10px] px-1.5 py-0.5 rounded bg-slate-900 border border-white/10 text-cyan-300">
                {speed.provider}
              </span>
            )}
          </div>
          {speed?.grade_letter && (
            <div className={`rf-num text-xs font-semibold px-2.5 py-0.5 rounded-md border ${gradeStyle(speed.grade_letter)}`}>
              {t('Bufferbloat')} {speed.grade_letter}
            </div>
          )}
        </div>

        <div className="flex flex-col sm:flex-row items-center gap-4 rounded-xl bg-[#090C11] border border-white/10 p-3">
          <SpeedometerGauge
            mbps={speed?.mbps ?? 0}
            progress={speed?.progress ?? 0}
            running={Boolean(busy && speed && !speed.done)}
          />
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 flex-1 w-full rf-num">
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Upload')}</div>
              <div className="text-sm font-semibold text-cyan-300 mt-0.5">
                {speed?.ul_mbps != null ? `${speed.ul_mbps} Mbps` : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Idle ping')}</div>
              <div className="text-sm font-semibold text-slate-100 mt-0.5">
                {speed?.idle_ping != null ? `${speed.idle_ping} ms` : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Jitter')}</div>
              <div className="text-sm font-semibold text-sky-300 mt-0.5">
                {speed?.jitter != null ? `${speed.jitter} ms` : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Loaded ping')}</div>
              <div className="text-sm font-semibold text-amber-300 mt-0.5">
                {speed?.loaded_ping != null ? `${speed.loaded_ping} ms` : '--'}
                {speed?.loaded_ul_ping != null && <span className="text-[10px] text-slate-400">{` ↑${speed.loaded_ul_ping}`}</span>}
              </div>
            </div>
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Delta')}</div>
              <div className="text-sm font-semibold text-emerald-300 mt-0.5">
                {speed?.delta_ms != null ? `+${speed.delta_ms} ms` : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-[#0F141D] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">{t('Loss')}</div>
              <div className="text-sm font-semibold text-slate-200 mt-0.5">
                {speed?.loss_pct != null ? `${speed.loss_pct}%` : '--'}
              </div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => actions.runSpeedtest(pingServer)}
            className="h-9 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center justify-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
          >
            <Gauge className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Run full speed test')}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => actions.runBufferbloat(pingServer)}
            className="h-9 rounded-xl bg-teal-600/25 hover:bg-teal-600/40 border border-teal-500/40 disabled:opacity-40 text-xs font-semibold text-teal-100 flex items-center justify-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
          >
            <Activity className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Test ping under load (bufferbloat)')}
          </button>
        </div>
      </div>

      <div className="lg:col-span-6 flex flex-col gap-2.5">
        <div className="instrument-well rounded-xl p-2.5 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Globe className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
              {t('Gaming Ping Matrix')}
            </span>
            <button
              type="button"
              onClick={actions.runPingMatrix}
              className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 text-[11px] text-slate-200 flex items-center gap-1 transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" strokeWidth={1.75} />
              {t('Ping all')}
            </button>
          </div>
          <div className="space-y-1">
            {(pingMatrix.length > 0
              ? pingMatrix
              : boot.ping_matrix_servers.map((s) => ({
                  label: s.label,
                  ip: s.ip,
                  region: s.region || '',
                  avg_ms: null,
                  jitter_ms: null,
                  loss_pct: 0,
                }))
            )
              .map((row) => {
                const ms = row.avg_ms;
                const color =
                  ms == null ? 'text-slate-500' : ms <= 35 ? 'text-emerald-300' : ms <= 75 ? 'text-amber-300' : 'text-rose-300';
                const barVal = ms == null ? 0 : Math.max(0.08, Math.min(1, 1 - ms / 140));
                return (
                  <div
                    key={row.ip}
                    className="grid grid-cols-12 items-center gap-2 rounded-md bg-[#0B1220] border border-white/10 px-2.5 py-1 text-[11px]"
                  >
                    <div className="col-span-5 flex items-center gap-1.5 min-w-0" title={`${row.label} (${row.ip})`}>
                      {row.region && (
                        <span className="rf-num text-[9px] px-1 py-0.5 rounded bg-slate-800/80 text-slate-400 shrink-0 leading-none">
                          {row.region}
                        </span>
                      )}
                      <bdi dir="ltr" className="text-slate-200 truncate">
                        {row.label}
                      </bdi>
                    </div>
                    <div className="col-span-3">
                      <AnimatedSignalBar
                        value={barVal}
                        accent={ms == null ? 'sky' : ms <= 35 ? 'emerald' : ms <= 75 ? 'amber' : 'rose'}
                        height={4}
                      />
                    </div>
                    <span className={`col-span-2 rf-num text-end font-semibold ${color}`}>
                      {ms != null ? `${ms}ms` : '--'}
                    </span>
                    <span className="col-span-2 rf-num text-end text-[10px] text-slate-400">
                      {row.jitter_ms != null ? `±${row.jitter_ms}` : '--'}
                    </span>
                  </div>
                );
              })}
          </div>
        </div>

        <div className="instrument-well rounded-xl p-2.5 flex flex-col gap-1.5">
          <div className="flex flex-wrap items-center justify-between gap-1.5 min-w-0">
            <span className="text-xs font-semibold text-amber-300 shrink-0">{t('Preset Benchmark')}</span>
            <div className="flex items-center gap-1.5 min-w-0 flex-1 justify-end">
              <select
                value={benchProfile}
                aria-label={t('Preset Benchmark')}
                onChange={(e) => setBenchProfile(e.target.value as 'balanced' | 'gaming' | 'download')}
                className="h-7 rounded-md bg-[#0B1220] border border-white/10 px-1.5 text-[11px] text-slate-200 cursor-pointer"
              >
                <option value="balanced" className="bg-slate-950">{t('Balanced')}</option>
                <option value="gaming" className="bg-slate-950">{t('Gaming')}</option>
                <option value="download" className="bg-slate-950">{t('Download')}</option>
              </select>
              <select
                value={pingServer}
                aria-label={t('Ping server')}
                dir="ltr"
                onChange={(e) => {
                  setPingServer(e.target.value);
                  actions.setWatchdog('ping_server_label', true, e.target.value);
                }}
                className="h-7 min-w-0 flex-1 max-w-[160px] rounded-md bg-[#0B1220] border border-white/10 px-2 text-[11px] text-slate-200 cursor-pointer"
              >
                {boot.ping_servers.map((srv) => (
                  <option key={srv.label} value={srv.label} className="bg-slate-950">
                    {srv.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!connected || busy}
                onClick={() => actions.runPingBenchmark(pingServer)}
                className="h-7 px-2 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] font-medium text-sky-200 transition-colors cursor-pointer"
              >
                {t('Ping')}
              </button>
              <button
                type="button"
                disabled={!connected || busy}
                onClick={() => actions.runSpeedBenchmark(benchProfile, pingServer)}
                className="h-7 px-2.5 rounded-md bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 disabled:opacity-35 text-[11px] font-medium text-emerald-200 transition-colors cursor-pointer"
              >
                DL+UL
              </button>
            </div>
          </div>

          {benchmarkRows.length === 0 ? (
            <div className="text-[11px] text-slate-500 text-center py-2.5">{t('No benchmark runs yet')}</div>
          ) : (
            <div className="overflow-auto max-h-44 rounded-lg border border-white/10">
              <table className="w-full text-[11px] text-start">
                <thead className="bg-[#0B1220] text-slate-400 border-b border-white/10">
                  <tr>
                    <th className="py-1 px-2 font-medium text-start">{t('Band')}</th>
                    <th className="py-1 px-2 font-medium text-start">{t('Ping')}</th>
                    <th className="py-1 px-2 font-medium text-start">DL</th>
                    <th className="py-1 px-2 font-medium text-start">UL</th>
                    <th className="py-1 px-2 font-medium text-start">{t('Score')}</th>
                    <th className="py-1 px-2 font-medium text-end" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 rf-num">
                  {benchmarkRows.map((br, idx) => (
                    <tr key={br.bands} className={idx === 0 ? 'bg-emerald-500/6' : ''}>
                      <td className="py-1 px-2 font-semibold text-slate-100">{br.bands}</td>
                      <td className="py-1 px-2 text-sky-300">{br.ping_ms != null ? `${br.ping_ms}ms` : '--'}</td>
                      <td className="py-1 px-2 text-emerald-300">{br.mbps != null ? br.mbps.toFixed(1) : '--'}</td>
                      <td className="py-1 px-2 text-cyan-300">{br.ul_mbps != null ? br.ul_mbps.toFixed(1) : '--'}</td>
                      <td className="py-1 px-2 text-amber-300">{br.score}</td>
                      <td className="py-1 px-2 text-end font-sans">
                        <button
                          type="button"
                          disabled={!connected || busy}
                          onClick={() => actions.applyBandPreset(br.mask, '00', br.nr_bands, br.bands)}
                          className="px-2 py-0.5 rounded bg-slate-800 hover:bg-blue-600 disabled:opacity-35 text-[10px] text-slate-100 transition-colors cursor-pointer"
                        >
                          {t('Apply')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
