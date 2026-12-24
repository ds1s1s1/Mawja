import { useCallback, useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  Download,
  RadioTower,
  RefreshCw,
  Shield,
  Signal,
  TrendingDown,
  Table2,
  Trash2,
  WifiOff,
} from 'lucide-react';
import type { ConnectionState, HistoryData, HistoryRow, Translate } from '../../types';
import { ChartLegend, ColumnChart, SERIES_4G, SERIES_5G, TimeChart, type ChartSeries } from '../Charts';
import { BTN_GHOST, BTN_PRIMARY, ConfirmButton, dateLocale, FIELD, formatBytes, formatDateTime } from './SharedPrimitives';

interface MonitorTabProps {
  connection: ConnectionState;
  actions: {
    loadHistory: (hours: number) => Promise<HistoryData | null>;
    exportHistory: () => void;
    clearHistory: () => Promise<HistoryData | null>;
    setQuota: (gigabytes: string, resetDay: string) => Promise<boolean>;
  };
  t: Translate;
}

type Metric = 'signal' | 'quality' | 'ping' | 'speed';
const RANGES = [
  { hours: 1, label: '1 hour' },
  { hours: 24, label: '24 hours' },
  { hours: 168, label: '7 days' },
  { hours: 720, label: '30 days' },
];
const METRICS: Array<{ key: Metric; label: string; unit: string }> = [
  { key: 'signal', label: 'Signal strength', unit: 'dBm' },
  { key: 'quality', label: 'Signal quality', unit: 'dB' },
  { key: 'ping', label: 'Ping', unit: 'ms' },
  { key: 'speed', label: 'Data rate', unit: 'Mbps' },
];
const EVENTS: Record<string, { label: string; icon: typeof Signal; tone: string }> = {
  cell: { label: 'Moved to another cell', icon: RadioTower, tone: 'text-sky-300' },
  band: { label: 'Bands changed', icon: ArrowLeftRight, tone: 'text-slate-300' },
  nr_lost: { label: '5G dropped', icon: TrendingDown, tone: 'text-amber-300' },
  nr_back: { label: '5G is back', icon: Signal, tone: 'text-emerald-300' },
  outage: { label: 'Internet outage', icon: WifiOff, tone: 'text-rose-300' },
  guard: { label: 'Band guard restored the lock', icon: Shield, tone: 'text-cyan-300' },
};

function seriesFor(metric: Metric, rows: HistoryRow[], t: Translate): ChartSeries[] {
  const column = (key: keyof HistoryRow) => rows.map((r) => r[key]);
  const mbps = (key: 'rx' | 'tx') => rows.map((r) => (r[key] == null ? null : Math.round((r[key]! * 8) / 1e5) / 10));
  const all: ChartSeries[] =
    metric === 'signal'
      ? [
          { label: '4G RSRP', color: SERIES_4G, values: column('rsrp4') },
          { label: '5G RSRP', color: SERIES_5G, values: column('rsrp5') },
        ]
      : metric === 'quality'
        ? [
            { label: '4G SINR', color: SERIES_4G, values: column('sinr4') },
            { label: '5G SINR', color: SERIES_5G, values: column('sinr5') },
          ]
        : metric === 'ping'
          ? [{ label: t('Ping'), color: SERIES_4G, values: column('ping') }]
          : [
              { label: t('Download'), color: SERIES_4G, values: mbps('rx') },
              { label: t('Upload'), color: SERIES_5G, values: mbps('tx') },
            ];
  return all.filter((s, i) => i === 0 || s.values.some((v) => v != null));
}

const num = (v: number | null, unit = '') => (v == null ? '--' : `${v}${unit}`);

export function MonitorTab({ connection, actions, t }: MonitorTabProps) {
  const [hours, setHours] = useState(24);
  const [metric, setMetric] = useState<Metric>('signal');
  const [data, setData] = useState<HistoryData | null>(null);
  const [loading, setLoading] = useState(false);
  const [asTable, setAsTable] = useState(false);
  const [quota, setQuota] = useState('');
  const [resetDay, setResetDay] = useState('1');

  const show = useCallback((next: HistoryData | null) => {
    setLoading(false);
    if (!next) return;
    setData(next);
  }, []);

  const { loadHistory } = actions;
  const reload = useCallback(() => {
    setLoading(true);
    void loadHistory(hours).then(show);
  }, [hours, loadHistory, show]);

  useEffect(() => {
    reload();
    const timer = window.setInterval(reload, 30_000); // one new row is stored every 30 seconds
    return () => window.clearInterval(timer);
  }, [reload, connection.connected]);

  const savedQuota = data?.usage.quota_gb;
  const savedDay = data?.usage.quota_day;
  useEffect(() => {
    if (savedQuota != null) setQuota(savedQuota ? String(savedQuota) : '');
    if (savedDay != null) setResetDay(String(savedDay));
  }, [savedQuota, savedDay]);

  const unit = METRICS.find((m) => m.key === metric)!.unit;
  const rows = data?.series.rows ?? [];
  const series = seriesFor(metric, rows, t);
  const formatTime = (ts: number) =>
    new Date(ts * 1000).toLocaleString(
      dateLocale(),
      hours <= 24
        ? { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
        : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' },
    );

  const usage = data?.usage;
  const used = usage ? usage.month / 1e9 : 0;
  const share = usage?.quota_gb ? used / usage.quota_gb : 0;

  const byHour = Array.from({ length: 24 }, (_, hour) => {
    const row = data?.by_hour.find((r) => r.hour === hour);
    return {
      key: String(hour),
      label: String(hour),
      value: row?.ping ?? null,
      tip: `${String(hour).padStart(2, '0')}:00 · ${num(row?.ping ?? null, ' ms')} · SINR ${num(row?.sinr4 ?? null, ' dB')}`,
    };
  });
  const timed = byHour.filter((h) => h.value != null).sort((a, b) => a.value! - b.value!);

  return (
    <div className={`flex flex-col gap-2.5 transition-opacity ${loading && !data ? 'opacity-60' : ''}`}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center rounded-lg bg-[#090C11] border border-white/10 p-0.5" role="group" aria-label={t('Period')}>
          {RANGES.map((r) => (
            <button
              key={r.hours}
              type="button"
              aria-pressed={hours === r.hours}
              onClick={() => setHours(r.hours)}
              className={`px-2.5 py-1 rounded-md text-[11px] font-medium cursor-pointer transition-colors ${
                hours === r.hours ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {t(r.label)}
            </button>
          ))}
        </div>
        <span className="text-[11px] text-slate-500">
          <bdi>{data?.profile}</bdi>
        </span>
        <div className="flex items-center gap-1.5 ms-auto">
          <button type="button" onClick={reload} className={BTN_GHOST}>
            <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} strokeWidth={1.75} />
            {t('Refresh')}
          </button>
          <button type="button" onClick={actions.exportHistory} className={BTN_GHOST}>
            <Download className="w-3 h-3" strokeWidth={1.75} />
            {t('Export to Excel')}
          </button>
          <ConfirmButton onConfirm={() => void actions.clearHistory().then(show)} confirmLabel={t('Delete the history?')} title={t('Delete history')}>
            <Trash2 className="w-3 h-3" strokeWidth={1.75} />
          </ConfirmButton>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
        <div className="lg:col-span-8 instrument-well rounded-xl p-3 flex flex-col gap-2 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1" role="group" aria-label={t('Chart')}>
              {METRICS.map((m) => (
                <button
                  key={m.key}
                  type="button"
                  aria-pressed={metric === m.key}
                  onClick={() => setMetric(m.key)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium cursor-pointer transition-colors ${
                    metric === m.key ? 'bg-slate-700 text-slate-50' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {t(m.label)}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-3">
              <ChartLegend series={series} />
              <button
                type="button"
                aria-pressed={asTable}
                title={t('Show as a table')}
                aria-label={t('Show as a table')}
                onClick={() => setAsTable((v) => !v)}
                className={`p-1 rounded cursor-pointer ${asTable ? 'text-cyan-300' : 'text-slate-500 hover:text-slate-200'}`}
              >
                <Table2 className="w-3.5 h-3.5" strokeWidth={1.75} />
              </button>
            </div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 p-1.5">
            {asTable ? (
              <div className="h-[190px] overflow-y-auto">
                <table className="w-full text-[11px]">
                  <thead className="text-slate-400 sticky top-0 bg-[#090C11]">
                    <tr>
                      <th className="py-1 px-2 text-start font-medium">{t('Time')}</th>
                      {series.map((s) => (
                        <th key={s.label} className="py-1 px-2 text-start font-medium">{`${s.label} (${unit})`}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {rows
                      .map((r, i) => (
                        <tr key={r.t}>
                          <td className="py-1 px-2 text-slate-300">{formatDateTime(r.t)}</td>
                          {series.map((s) => (
                            <td key={s.label} className="py-1 px-2 rf-num text-slate-100">{num(s.values[i])}</td>
                          ))}
                        </tr>
                      ))
                      .reverse()}
                  </tbody>
                </table>
              </div>
            ) : (
              <TimeChart
                times={rows.map((r) => r.t)}
                from={data?.series.from ?? 0}
                to={data?.series.to ?? 1}
                step={data?.series.step ?? 1}
                series={series}
                unit={unit}
                zeroBased={metric === 'ping' || metric === 'speed'}
                formatTime={formatTime}
                emptyText={t('No readings for this period yet. They are collected while the app is connected.')}
                ariaLabel={t(METRICS.find((m) => m.key === metric)!.label)}
              />
            )}
          </div>

          <div className="flex items-baseline justify-between gap-2 pt-1">
            <h2 className="text-xs font-semibold text-slate-100">{t('Average ping by hour of the day, last 7 days')}</h2>
            {timed.length >= 6 && (
              <span className="text-[11px] text-slate-400">
                {t('Fastest around {best}, slowest around {worst}', {
                  best: `${timed[0].label}:00`,
                  worst: `${timed[timed.length - 1].label}:00`,
                })}
              </span>
            )}
          </div>
          {timed.length > 0 ? (
            <ColumnChart items={byHour} height={84} labelEvery={2} ariaLabel={t('Average ping by hour of the day, last 7 days')} />
          ) : (
            <p className="text-[11px] text-slate-500">{t('Not enough data yet')}</p>
          )}
        </div>

        <div className="lg:col-span-4 instrument-well rounded-xl p-3 flex flex-col gap-2.5 min-w-0">
          <h2 className="text-xs font-semibold text-slate-100">{t('Data usage')}</h2>
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2.5">
              <div className="text-[11px] text-slate-400">{t('Today')}</div>
              <div className="text-xl font-semibold text-slate-50 mt-0.5" dir="ltr">
                <bdi>{formatBytes(usage?.today ?? 0)}</bdi>
              </div>
            </div>
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2.5">
              <div className="text-[11px] text-slate-400">{t('This month')}</div>
              <div className="text-xl font-semibold text-slate-50 mt-0.5" dir="ltr">
                <bdi>{formatBytes(usage?.month ?? 0)}</bdi>
              </div>
            </div>
          </div>
          {usage && usage.days.length > 0 && (
            <ColumnChart
              height={78}
              labelEvery={usage.days.length > 14 ? 3 : usage.days.length > 7 ? 2 : 1}
              ariaLabel={t('Data usage')}
              items={usage.days.map((d) => ({
                key: d.day,
                label: String(Number(d.day.slice(8))),
                value: d.bytes,
                tip: `${d.day.slice(5)} · ${formatBytes(d.bytes)}`,
              }))}
            />
          )}
          {usage && usage.quota_gb > 0 && (
            <div className="space-y-1">
              <div className="h-2 rounded-full bg-[#090C11] overflow-hidden" role="meter" aria-valuenow={Math.round(share * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={t('Data plan')}>
                <div
                  className={`h-full rounded-full ${share >= 1 ? 'bg-rose-500' : share >= 0.8 ? 'bg-amber-500' : 'bg-sky-500'}`}
                  style={{ width: `${Math.min(100, share * 100)}%` }}
                />
              </div>
              <div className="text-[11px] text-slate-400">
                {t('{percent}% of {quota} GB used', { percent: Math.round(share * 100), quota: usage.quota_gb })}
              </div>
            </div>
          )}
          <form
            className="mt-auto flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void actions.setQuota(quota.trim() || '0', resetDay.trim() || '1').then((saved) => saved && reload());
            }}
          >
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              {t('Data plan (GB)')}
              <input inputMode="decimal" value={quota} onChange={(e) => setQuota(e.target.value)} placeholder="0" dir="ltr" className={`${FIELD} rf-num w-20 text-center`} />
            </label>
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              {t('Renews on day')}
              <input inputMode="numeric" value={resetDay} onChange={(e) => setResetDay(e.target.value)} dir="ltr" className={`${FIELD} rf-num w-16 text-center`} />
            </label>
            <button type="submit" className={BTN_PRIMARY}>{t('Save')}</button>
          </form>
          <p className="text-[10px] text-slate-500 leading-snug">
            {t('Counted from the router while the app is running, so it can differ from your carrier.')}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
        <div className="lg:col-span-8 instrument-well rounded-xl p-3 space-y-3 min-w-0">
          <div>
            <h2 className="text-xs font-semibold text-slate-100 mb-1.5">{t('Cells seen in the last 7 days')}</h2>
            {data && data.cells.length > 0 ? (
              <div className="overflow-x-auto max-h-44 overflow-y-auto rounded-lg border border-white/10 bg-[#090C11]">
                <table className="w-full text-[11px]">
                  <thead className="text-slate-400 bg-[#0B1220] sticky top-0">
                    <tr>
                      {[t('Band'), t('Cell'), 'PCI', t('Time spent'), 'RSRP', 'SINR', '5G RSRP', t('Ping')].map((h) => (
                        <th key={h} className="py-1.5 px-2 text-start font-medium whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {data.cells.map((c, i) => (
                      <tr key={`${c.cell}-${c.pci}-${c.band}`} className={i === 0 ? 'bg-sky-500/6' : ''}>
                        <td className="py-1 px-2 text-slate-100 font-medium"><bdi dir="ltr">{c.band}</bdi></td>
                        <td className="py-1 px-2 text-slate-300"><bdi dir="ltr" className="rf-num">{c.cell}</bdi></td>
                        <td className="py-1 px-2 text-slate-300"><bdi dir="ltr" className="rf-num">{c.pci}</bdi></td>
                        <td className="py-1 px-2 text-slate-100"><bdi dir="ltr" className="rf-num">{c.share}%</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(c.rsrp4)}</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(c.sinr4)}</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(c.rsrp5)}</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(c.ping, ' ms')}</bdi></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-[11px] text-slate-500">{t('Not enough data yet')}</p>
            )}
          </div>
          <div>
            <h2 className="text-xs font-semibold text-slate-100 mb-1.5">{t('Speed test history')}</h2>
            {data && data.speedtests.length > 0 ? (
              <div className="overflow-x-auto max-h-44 overflow-y-auto rounded-lg border border-white/10 bg-[#090C11]">
                <table className="w-full text-[11px]">
                  <thead className="text-slate-400 bg-[#0B1220] sticky top-0">
                    <tr>
                      {[t('Time'), t('Download'), t('Upload'), t('Ping'), t('Loaded ping'), t('Band')].map((h) => (
                        <th key={h} className="py-1.5 px-2 text-start font-medium whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {data.speedtests.map((s, i) => (
                      <tr key={`${s.ts}-${i}`}>
                        <td className="py-1 px-2 text-slate-300 whitespace-nowrap">{formatDateTime(s.ts)}</td>
                        <td className="py-1 px-2 text-slate-100"><bdi dir="ltr" className="rf-num">{num(s.dl, ' Mbps')}</bdi></td>
                        <td className="py-1 px-2 text-slate-100"><bdi dir="ltr" className="rf-num">{num(s.ul, ' Mbps')}</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(s.ping, ' ms')}</bdi></td>
                        <td className="py-1 px-2 text-slate-200"><bdi dir="ltr" className="rf-num">{num(s.loaded, ' ms')}</bdi></td>
                        <td className="py-1 px-2 text-slate-300"><bdi dir="ltr">{s.band}</bdi></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-[11px] text-slate-500">{t('No speed tests yet')}</p>
            )}
          </div>
        </div>

        <div className="lg:col-span-4 instrument-well rounded-xl p-3 min-w-0">
          <h2 className="text-xs font-semibold text-slate-100 mb-1.5">{t('What happened')}</h2>
          {data && data.events.length > 0 ? (
            <ul className="space-y-1 max-h-[24rem] overflow-y-auto">
              {data.events.map((e, i) => {
                const kind = EVENTS[e.kind] ?? EVENTS.band;
                return (
                  <li key={`${e.ts}-${i}`} className="flex items-start gap-2 rounded-lg bg-[#090C11] border border-white/10 px-2.5 py-1.5 text-[11px]">
                    <kind.icon className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${kind.tone}`} strokeWidth={1.75} />
                    <div className="min-w-0 flex-1">
                      <div className="text-slate-200">
                        {t(kind.label)}
                        {e.seconds != null && ` · ${t('{seconds} seconds', { seconds: e.seconds })}`}
                      </div>
                      {e.detail && <bdi dir="ltr" className="block text-[10px] text-slate-400 truncate" title={e.detail}>{e.detail}</bdi>}
                    </div>
                    <span className="text-[10px] text-slate-500 whitespace-nowrap">{formatDateTime(e.ts)}</span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-[11px] text-slate-500">{t('Cell changes, 5G drops and outages will be listed here.')}</p>
          )}
        </div>
      </div>
    </div>
  );
}
