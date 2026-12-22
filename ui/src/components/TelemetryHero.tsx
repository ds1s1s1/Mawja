import { useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowDownUp, Loader2, Lock, MapPin, RefreshCw, Square, Wifi } from 'lucide-react';
import type { ConnectionState, HistorySample, SignalData, TaskStatus } from '../types';
import { ArcSignalGauge, MultiMetricSparkline, type SparkMetric } from './SignalMeters';

interface TelemetryHeroProps {
  connection: ConnectionState;
  signal: SignalData | null;
  history: HistorySample[];
  task: TaskStatus;
  onStop: () => void;
  onOpenMap: () => void;
  onRefresh: () => void;
  onReconnect: () => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function TelemetryHero({
  connection,
  signal,
  history,
  task,
  onStop,
  onOpenMap,
  onRefresh,
  onReconnect,
  t,
}: TelemetryHeroProps) {
  const [sparkMetric, setSparkMetric] = useState<SparkMetric>('sinr5g');
  const connected = connection.connected;
  const isEndc = Boolean(signal?.is_endc);
  const lteActive = Boolean(connected && signal && signal.rsrp_4g_num !== null);
  const nrActive = Boolean(connected && signal?.nr_active);

  const ltePcell = signal?.lte_pcell && signal.lte_pcell.dl_bw_mhz !== 0 ? signal.lte_pcell : null;
  const lteScells = (signal?.lte_scells || []).filter((c) => c.dl_bw_mhz !== 0);
  const nrPcell = signal?.nr_pcell && signal.nr_pcell.dl_bw_mhz !== 0 ? signal.nr_pcell : null;
  const nrScells = (signal?.nr_scells || []).filter((c) => c.dl_bw_mhz !== 0);
  const primaryCell = ltePcell || nrPcell || lteScells[0] || nrScells[0] || null;
  const totalCarriers = (ltePcell ? 1 : 0) + lteScells.length + (nrPcell ? 1 : 0) + nrScells.length;

  const congestion = connected ? signal?.congestion_level : undefined;
  const congBadgeStyle =
    congestion === 'high'
      ? 'bg-rose-500/12 text-rose-300 border-rose-500/30'
      : congestion === 'medium'
        ? 'bg-amber-500/12 text-amber-300 border-amber-500/30'
        : congestion === 'low'
          ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/30'
          : 'bg-slate-900 text-slate-400 border-[#1B2840]';

  return (
    <section className="flex flex-col gap-2 shrink-0">
      {/* Main Hero Row: 4G Gauge + 5G Gauge + 60-sample Multi-Metric Sparkline + Sector & Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.52fr)_minmax(0,0.98fr)_minmax(0,0.82fr)] xl:grid-cols-[minmax(0,1.32fr)_minmax(0,1.06fr)_minmax(0,0.82fr)] gap-2.5">
        {/* Dual Animated SVG Arc Gauges */}
        <div
          className={`instrument-card rounded-xl px-2.5 xl:px-3.5 py-2.5 grid grid-cols-2 gap-2 xl:gap-3 items-center ${
            isEndc ? 'border-emerald-500/30' : ''
          }`}
        >
          <ArcSignalGauge
            title="4G LTE"
            valueLabel={signal?.rsrp_str || '--'}
            valueNorm={signal?.rsrp_4g_norm ?? 0}
            sinr={signal?.sinr_str || '--'}
            rsrq={signal?.rsrq_str || '--'}
            active={lteActive}
            semantic="lte"
            size={72}
          />
          <div className="ps-2 xl:ps-3 border-s border-[#1B2840]">
            <ArcSignalGauge
              title="5G NR"
              valueLabel={nrActive ? (signal?.rsrp_5g || '--') : '--'}
              valueNorm={signal?.rsrp_5g_norm ?? 0}
              sinr={nrActive ? (signal?.sinr_5g || '--') : '--'}
              rsrq={nrActive ? (signal?.rsrq_5g || '--') : '--'}
              active={nrActive}
              semantic={isEndc ? 'endc' : 'nr'}
              size={72}
            />
          </div>
        </div>

        {/* Rolling 60-Sample Multi-Metric SVG Sparkline */}
        <div className="instrument-card rounded-xl px-3 xl:px-3.5 py-2.5 min-w-0">
          <MultiMetricSparkline
            history={history}
            metric={sparkMetric}
            onChangeMetric={setSparkMetric}
            t={t}
          />
        </div>

        {/* Sector / Cell / PCI / EARFCN + Congestion + Quick Actions */}
        <div className="instrument-card rounded-xl px-2.5 xl:px-3 py-2.5 flex flex-col justify-between gap-1.5 min-w-0">
          <div className="grid grid-cols-3 gap-1.5 rf-num text-[11px]">
            <div className="instrument-well rounded-md px-1.5 py-1 min-w-0">
              <div className="text-[9px] text-slate-500 leading-none">CELL</div>
              <div className="font-semibold text-slate-100 mt-0.5 truncate" title={signal?.cell_id}>
                {connected && signal ? signal.cell_id : '--'}
              </div>
            </div>
            <div className="instrument-well rounded-md px-1.5 py-1 min-w-0">
              <div className="text-[9px] text-slate-500 leading-none">PCI</div>
              <div className="font-semibold text-slate-100 mt-0.5 truncate">
                {connected && signal ? signal.pci : '--'}
              </div>
            </div>
            <div className="instrument-well rounded-md px-1.5 py-1 min-w-0">
              <div className="text-[9px] text-slate-500 leading-none">EARFCN</div>
              <div className="font-semibold text-slate-100 mt-0.5 truncate">
                {connected && signal ? signal.earfcn : '--'}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between gap-1.5 min-w-0">
            <span
              className={`text-[10px] font-medium px-2 py-0.5 rounded-md border truncate flex-1 ${congBadgeStyle}`}
              title={signal ? `${t(signal.distance)} — ${t(signal.congestion)}` : ''}
            >
              {connected && signal
                ? `${t(signal.distance)} · ${t(signal.congestion)}`
                : t('Waiting for tower data...')}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={onRefresh}
              disabled={!connected}
              title={`${t('Refresh')} (Ctrl+R)`}
              className="h-7 rounded-lg bg-slate-900 hover:bg-blue-600/85 border border-[#1B2840] hover:border-blue-500/60 disabled:opacity-35 disabled:cursor-not-allowed text-[11px] font-medium text-slate-100 flex items-center justify-center gap-1 transition-colors cursor-pointer active:scale-[0.98]"
            >
              <RefreshCw className="w-3 h-3 shrink-0" />
              <span className="truncate">{t('Refresh')}</span>
            </button>
            <button
              type="button"
              onClick={onReconnect}
              disabled={!connected || task.busy}
              className="h-7 rounded-lg bg-teal-600/20 hover:bg-teal-600/35 border border-teal-500/35 disabled:opacity-35 disabled:cursor-not-allowed text-[11px] font-medium text-teal-200 flex items-center justify-center gap-1 transition-colors cursor-pointer active:scale-[0.98]"
            >
              <Wifi className="w-3 h-3 shrink-0" />
              <span className="truncate">{t('Reconnect')}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Per-Carrier CA / EN-DC Telemetry Strip (zero 0MHz ghosts) */}
      <div className="instrument-card rounded-xl px-3.5 py-1.5 min-h-[34px] flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1.5 min-w-0 rf-num">
          {!connected || (totalCarriers === 0 && !signal?.rx_formatted) ? (
            <span className="text-slate-500 font-sans text-xs">
              {connected ? t('RF Telemetry') : t('Awaiting router telemetry')}
            </span>
          ) : (
            <>
              {isEndc ? (
                <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 font-semibold">
                  5G EN-DC
                </span>
              ) : totalCarriers >= 2 ? (
                <span className="px-2 py-0.5 rounded-md bg-sky-500/15 text-sky-300 border border-sky-500/35 font-semibold">
                  4G+ CA
                </span>
              ) : (
                <span className="px-2 py-0.5 rounded-md bg-slate-800 text-slate-300 border border-[#1B2840] font-semibold">
                  {signal?.tech_badge || 'LTE'}
                </span>
              )}

              {ltePcell && (
                <span className="px-2 py-0.5 rounded-md bg-sky-500/15 text-sky-100 border border-sky-400/40 font-semibold">
                  {ltePcell.band_label || 'LTE'}
                  {ltePcell.dl_bw_mhz ? ` · ${ltePcell.dl_bw_mhz}MHz` : ''}
                </span>
              )}
              {lteScells.map((c, idx) => (
                <span
                  key={`ls-${idx}`}
                  className="px-2 py-0.5 rounded-md bg-sky-500/8 text-sky-200/90 border border-sky-500/25"
                >
                  {c.band_label || 'LTE'}
                  {c.dl_bw_mhz ? ` · ${c.dl_bw_mhz}MHz` : ''}
                </span>
              ))}
              {nrPcell && (
                <span className="px-2 py-0.5 rounded-md bg-emerald-500/14 text-emerald-100 border border-emerald-400/40 font-semibold">
                  {nrPcell.band_label || 'NR'}
                  {nrPcell.dl_bw_mhz ? ` · ${nrPcell.dl_bw_mhz}MHz` : ''}
                </span>
              )}
              {nrScells.map((c, idx) => (
                <span
                  key={`ns-${idx}`}
                  className="px-2 py-0.5 rounded-md bg-cyan-500/10 text-cyan-200 border border-cyan-500/30"
                >
                  {c.band_label || 'NR'}
                  {c.dl_bw_mhz ? ` · ${c.dl_bw_mhz}MHz` : ''}
                </span>
              ))}

              {primaryCell && (
                <span className="flex items-center gap-2 text-slate-400 ms-1.5 ps-2 border-s border-[#1B2840]">
                  {primaryCell.ri != null && (
                    <span>
                      RI <b className="text-slate-100">{primaryCell.ri}</b>
                    </span>
                  )}
                  {primaryCell.cqi != null && (
                    <span>
                      CQI <b className="text-slate-100">{primaryCell.cqi}</b>
                    </span>
                  )}
                  {primaryCell.down_mcs != null && (
                    <span>
                      MCS <b className="text-slate-100">{primaryCell.down_mcs}</b>
                    </span>
                  )}
                  {primaryCell.downlink_mod && (
                    <span className="text-emerald-300 font-medium">{primaryCell.downlink_mod}</span>
                  )}
                  {primaryCell.transmode && (
                    <span className="text-slate-400">{primaryCell.transmode}</span>
                  )}
                </span>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-2 ms-auto">
          {connected && connection.lock && (
            <span
              className={`flex items-center gap-1.5 px-2.5 py-0.5 rounded-md border ${
                connection.lock.is_auto
                  ? 'bg-slate-900 border-[#1B2840] text-slate-400'
                  : 'bg-cyan-500/10 border-cyan-500/35 text-cyan-200'
              }`}
              title={t('Current lock')}
            >
              <Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} />
              <bdi dir={connection.lock.is_auto ? undefined : 'ltr'}>
                {connection.lock.is_auto ? t('All bands') : connection.lock.label}
              </bdi>
            </span>
          )}
          {connected && signal?.cell && (signal.cell.operator || signal.cell.enb) && (
            <button
              type="button"
              onClick={onOpenMap}
              title={t('Find this tower on CellMapper')}
              className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-md bg-[#080D18] border border-[#1B2840] hover:border-slate-500 text-slate-300 cursor-pointer transition-colors"
            >
              <MapPin className="w-3 h-3 text-slate-400" strokeWidth={1.75} />
              <bdi dir="ltr">
                {[
                  signal.cell.operator,
                  signal.cell.enb && `eNB ${signal.cell.enb}/${signal.cell.sector}`,
                  signal.cell.lte_mhz && `${signal.cell.lte_mhz} MHz`,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </bdi>
            </button>
          )}
          {connected && signal?.rx_formatted && (
            <div className="rf-num flex items-center gap-1.5 bg-[#080D18] border border-[#1B2840] px-2.5 py-0.5 rounded-md">
              <ArrowDownUp className="w-3 h-3 text-cyan-400" />
              <span className="text-emerald-300 font-medium">{signal.rx_formatted}</span>
              <span className="text-slate-600">/</span>
              <span className="text-sky-300 font-medium">{signal.tx_formatted || '0 B/s'}</span>
            </div>
          )}

          {task.busy && (
            <div className="flex items-center gap-1.5 text-amber-300 bg-amber-500/12 border border-amber-500/35 px-2.5 py-0.5 rounded-md">
              <Loader2 className="w-3 h-3 animate-spin shrink-0" />
              <span className="text-[11px] font-medium truncate max-w-[200px]">{task.label}</span>
              {typeof task.progress === 'number' && (
                <span className="rf-num text-[10px] text-amber-200">
                  {Math.round(task.progress * 100)}%
                </span>
              )}
              <button
                type="button"
                onClick={onStop}
                className="flex items-center gap-1 ps-2 ms-1 border-s border-amber-500/35 font-semibold text-amber-100 hover:text-white cursor-pointer"
              >
                <Square className="w-2.5 h-2.5 fill-current" />
                {t('Stop')}
              </button>
            </div>
          )}
        </div>
      </div>

      {task.busy && (
        <div className="h-[2px] w-full rounded-full bg-slate-900 overflow-hidden -mt-1">
          <motion.div
            className="h-full w-full origin-left bg-gradient-to-r from-amber-500 via-cyan-400 to-emerald-400"
            initial={false}
            animate={
              typeof task.progress === 'number'
                ? { scaleX: Math.max(0.05, Math.min(1, task.progress)), x: '0%' }
                : { scaleX: 0.36, x: ['-40%', '100%'] }
            }
            transition={
              typeof task.progress === 'number'
                ? { duration: 0.22 }
                : { repeat: Infinity, duration: 1.35, ease: 'easeInOut' }
            }
          />
        </div>
      )}
    </section>
  );
}
