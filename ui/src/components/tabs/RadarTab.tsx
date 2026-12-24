import { useMemo, useState } from 'react';
import { ArrowUpDown, Award, Compass, Lock, Radar, Unlock } from 'lucide-react';
import type { ConnectionState, SignalData, TaskStatus, TowerRow } from '../../types';
import { AnimatedSignalBar } from '../SignalMeters';
import { ConfirmButton, GuardBanner, parseDbValue } from './SharedPrimitives';

type SortField = 'score' | 'rsrp' | 'sinr' | 'pci' | 'ping';

interface RadarTabProps {
  connection: ConnectionState;
  signal: SignalData | null;
  task: TaskStatus;
  towerRows: TowerRow[];
  towerSummary: string;
  actions: {
    scanTowers: () => void;
    scanNeighbors: () => void;
    applyCellLock: (pci: string, earfcn: string, enable: boolean) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function RadarTab({ connection, signal, task, towerRows, towerSummary, actions, t }: RadarTabProps) {
  const [sortBy, setSortBy] = useState<SortField>('score');
  const [sortAsc, setSortAsc] = useState(false);
  const [pciInput, setPciInput] = useState('');
  const [earfcnInput, setEarfcnInput] = useState('');

  const connected = connection.connected;
  const caps = connection.capabilities;
  const busy = task.busy;

  const handleSort = (field: SortField) => {
    if (sortBy === field) setSortAsc((v) => !v);
    else {
      setSortBy(field);
      setSortAsc(field === 'ping' || field === 'pci');
    }
  };

  const bestBandKey = useMemo(() => {
    if (!towerRows.length) return '';
    return [...towerRows].sort((a, b) => b.score - a.score)[0]?.band ?? '';
  }, [towerRows]);

  const sortedTowers = useMemo(() => {
    const copy = [...towerRows];
    copy.sort((a, b) => {
      let va = 0;
      let vb = 0;
      if (sortBy === 'score') {
        va = a.score;
        vb = b.score;
      } else if (sortBy === 'rsrp') {
        va = parseDbValue(a.rsrp);
        vb = parseDbValue(b.rsrp);
      } else if (sortBy === 'sinr') {
        va = parseDbValue(a.sinr);
        vb = parseDbValue(b.sinr);
      } else if (sortBy === 'pci') {
        va = Number(a.pci) || 9999;
        vb = Number(b.pci) || 9999;
      } else {
        va = a.ping_ms ?? 9999;
        vb = b.ping_ms ?? 9999;
      }
      return sortAsc ? va - vb : vb - va;
    });
    return copy;
  }, [towerRows, sortBy, sortAsc]);

  const neighborsLte = signal?.neighbors?.lte || [];
  const neighborsNr = signal?.neighbors?.nr || [];

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
      <div className="lg:col-span-8 instrument-well rounded-xl p-3 flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xs font-semibold text-slate-100">{t('Tower Radar')}</h2>
            <p className="text-[11px] text-slate-400">{towerSummary || t('Click row to fill PCI / EARFCN')}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={!connected || !caps.neighbors}
              onClick={actions.scanNeighbors}
              className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-xs font-medium text-cyan-200 transition-colors cursor-pointer"
            >
              {t('Neighbor Scan (instant)')}
            </button>
            <button
              type="button"
              disabled={!connected || busy}
              onClick={actions.scanTowers}
              className="h-8 px-3.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
            >
              <Radar className="w-3.5 h-3.5" strokeWidth={1.75} />
              {t('Scan towers and find uncongested bands')}
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border border-white/10">
          <table className="w-full text-[11px] text-start">
            <thead className="bg-[#0B1220] text-slate-400 border-b border-white/10">
              <tr>
                <th className="py-2 px-2.5 font-medium text-start">{t('Band')}</th>
                <th className="py-2 px-2 font-medium text-start">
                  <button type="button" onClick={() => handleSort('rsrp')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                    RSRP <ArrowUpDown className="w-2.5 h-2.5" strokeWidth={1.75} />
                  </button>
                </th>
                <th className="py-2 px-2 font-medium text-start w-20">{t('Signal')}</th>
                <th className="py-2 px-2 font-medium text-start">
                  <button type="button" onClick={() => handleSort('sinr')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                    SINR <ArrowUpDown className="w-2.5 h-2.5" strokeWidth={1.75} />
                  </button>
                </th>
                <th className="py-2 px-2 font-medium text-start">
                  <button type="button" onClick={() => handleSort('pci')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                    PCI <ArrowUpDown className="w-2.5 h-2.5" strokeWidth={1.75} />
                  </button>
                </th>
                <th className="py-2 px-2 font-medium text-start">EARFCN</th>
                <th className="py-2 px-2 font-medium text-start">
                  <button type="button" onClick={() => handleSort('ping')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                    {t('Ping')} <ArrowUpDown className="w-2.5 h-2.5" strokeWidth={1.75} />
                  </button>
                </th>
                <th className="py-2 px-2.5 font-medium text-start">
                  <button type="button" onClick={() => handleSort('score')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                    {t('Distance & load')} <ArrowUpDown className="w-2.5 h-2.5" strokeWidth={1.75} />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {sortedTowers.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500">
                    {t('No scan data yet')}
                  </td>
                </tr>
              ) : (
                sortedTowers.map((row) => {
                  const isBest = row.band === bestBandKey;
                  const rVal = parseDbValue(row.rsrp);
                  const rNorm = rVal > -140 ? Math.max(0, Math.min(1, (rVal + 125) / 60)) : 0;
                  return (
                    <tr
                      key={row.band}
                      onClick={() => {
                        if (row.pci !== '--') setPciInput(row.pci);
                        if (row.earfcn !== '--') setEarfcnInput(row.earfcn);
                      }}
                      className={`hover:bg-slate-800/40 cursor-pointer transition-colors ${isBest ? 'bg-emerald-500/6' : ''}`}
                    >
                      <td className="py-2 px-2.5">
                        <div className="flex items-center gap-1.5">
                          <span className="rf-num font-semibold text-slate-100">{row.band}</span>
                          {isBest && (
                            <span className="inline-flex items-center gap-0.5 text-[9px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 whitespace-nowrap">
                              <Award className="w-2.5 h-2.5" strokeWidth={1.75} />
                              {t('Best Tower')}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-2 px-2 rf-num text-sky-300">{row.rsrp}</td>
                      <td className="py-2 px-2">
                        <AnimatedSignalBar
                          value={rNorm}
                          accent={row.level === 'low' ? 'emerald' : row.level === 'medium' ? 'amber' : 'rose'}
                          height={5}
                        />
                      </td>
                      <td className="py-2 px-2 rf-num text-cyan-300">{row.sinr}</td>
                      <td className="py-2 px-2 rf-num text-slate-200">{row.pci}</td>
                      <td className="py-2 px-2 rf-num text-slate-300">{row.earfcn}</td>
                      <td className="py-2 px-2 rf-num text-slate-200">
                        {row.ping_ms != null ? `${row.ping_ms}ms` : '--'}
                      </td>
                      <td className="py-2 px-2.5">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] border whitespace-nowrap ${
                            row.level === 'high'
                              ? 'bg-rose-500/12 text-rose-300 border-rose-500/30'
                              : row.level === 'medium'
                                ? 'bg-amber-500/12 text-amber-300 border-amber-500/30'
                                : 'bg-emerald-500/12 text-emerald-300 border-emerald-500/30'
                          }`}
                        >
                          {t(row.congestion)}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {(neighborsLte.length > 0 || neighborsNr.length > 0) && (
          <div className="space-y-1.5 pt-1">
            <div className="text-[11px] font-medium text-slate-400">
              {t('Neighbor cells')}{' '}
              <span className="rf-num text-slate-500">
                (LTE: {neighborsLte.length} · NR: {neighborsNr.length})
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5 rf-num text-[10px]">
              {neighborsLte.slice(0, 8).map((nc, i) => (
                <button
                  key={`nl-${i}`}
                  type="button"
                  onClick={() => {
                    if (nc.pci) setPciInput(String(nc.pci));
                    if (nc.earfcn || nc.arfcn) setEarfcnInput(String(nc.earfcn || nc.arfcn));
                  }}
                  className="px-2 py-1 rounded-md bg-[#0B1220] border border-white/10 hover:border-sky-400/60 text-slate-300 transition-colors cursor-pointer"
                >
                  {nc.band ? `${String(nc.band)} · ` : 'LTE · '}PCI {String(nc.pci ?? '--')} · CH{' '}
                  {String(nc.earfcn ?? nc.arfcn ?? '--')} · <b className="text-sky-300">{String(nc.rsrp ?? '--')}</b>
                </button>
              ))}
              {neighborsNr.slice(0, 6).map((nc, i) => (
                <span key={`nn-${i}`} className="px-2 py-1 rounded-md bg-[#0B1220] border border-cyan-500/30 text-cyan-200">
                  {nc.band ? `${String(nc.band)} · ` : 'NR · '}PCI {String(nc.pci ?? '--')} · ARFCN{' '}
                  {String(nc.arfcn ?? nc.earfcn ?? '--')} · <b>{String(nc.rsrp ?? '--')}</b>
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="lg:col-span-4 instrument-well rounded-xl p-3 flex flex-col justify-between gap-3">
        <div className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-slate-100">
              {t('Cell lock (stop the router hopping between cells)')}
            </h2>
            {connected && (
              <span
                className={`text-[10px] font-medium px-1.5 py-0.5 rounded border shrink-0 ${
                  caps.cell_lock
                    ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/35'
                    : 'bg-amber-500/12 text-amber-300 border-amber-500/35'
                }`}
              >
                {caps.cell_lock ? t('Supported') : t('Firmware Guard')}
              </span>
            )}
          </div>

          <p className="text-[11px] text-slate-400 leading-relaxed">
            {t("If the router keeps switching between a busy cell and a fast one,\nlock it to the fast cell's PCI and channel so it stays there")}
          </p>

          {connected && !caps.cell_lock && caps.cell_lock_reason && (
            <GuardBanner message={t(caps.cell_lock_reason)} code={caps.cell_lock_code} />
          )}

          {connected && caps.cell_lock && caps.cell_lock_warning && <GuardBanner message={caps.cell_lock_warning} />}

          <div className="grid grid-cols-2 gap-2">
            <div className="flex flex-col gap-1">
              <label htmlFor="cell-pci" className="rf-num text-[11px] text-slate-400">PCI</label>
              <input
                id="cell-pci"
                type="text"
                value={pciInput}
                onChange={(e) => setPciInput(e.target.value)}
                placeholder="142"
                dir="ltr"
                className="rf-num h-9 rounded-lg bg-[#0B1220] border border-white/10 px-2.5 text-xs text-center text-slate-100"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="cell-earfcn" className="rf-num text-[11px] text-slate-400">EARFCN</label>
              <input
                id="cell-earfcn"
                type="text"
                value={earfcnInput}
                onChange={(e) => setEarfcnInput(e.target.value)}
                placeholder="1650"
                dir="ltr"
                className="rf-num h-9 rounded-lg bg-[#0B1220] border border-white/10 px-2.5 text-xs text-center text-slate-100"
              />
            </div>
          </div>

          <button
            type="button"
            disabled={!connected || !signal}
            onClick={() => {
              if (signal?.pci && signal.pci !== '--') setPciInput(signal.pci);
              if (signal?.earfcn && signal.earfcn !== '--') setEarfcnInput(signal.earfcn);
            }}
            className="w-full h-8 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-xs text-slate-200 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <Compass className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
            {t('Use current cell')}
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-white/10">
          <ConfirmButton
            disabled={!connected || !caps.cell_lock}
            onConfirm={() => actions.applyCellLock(pciInput, earfcnInput, true)}
            confirmLabel={t('Lock to this cell?')}
            className="h-9 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <Lock className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Lock to this cell')}
          </ConfirmButton>
          <button
            type="button"
            disabled={!connected || !caps.cell_lock}
            onClick={() => actions.applyCellLock(pciInput, earfcnInput, false)}
            className="h-9 rounded-xl bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <Unlock className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Remove cell lock')}
          </button>
        </div>
      </div>
    </div>
  );
}
