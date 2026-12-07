import { useState } from 'react';
import { motion } from 'framer-motion';
import type { HistorySample } from '../types';

interface MeterBarProps {
  value: number; // 0..1
  peakValue?: number | null; // optional 0..1 peak-hold tick
  accent: 'sky' | 'cyan' | 'emerald' | 'amber' | 'rose';
  height?: number;
}

const ACCENT_COLORS: Record<MeterBarProps['accent'], [string, string, string]> = {
  sky: ['#0284C7', '#38BDF8', '#BAE6FD'],
  cyan: ['#0891B2', '#22D3EE', '#A5F3FC'],
  emerald: ['#059669', '#34D399', '#A7F3D0'],
  amber: ['#D97706', '#FBBF24', '#FDE68A'],
  rose: ['#E11D48', '#FB7185', '#FECDD3'],
};

export function AnimatedSignalBar({ value, peakValue = null, accent, height = 8 }: MeterBarProps) {
  const clamped = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
  const peakClamped = peakValue != null && Number.isFinite(peakValue) ? Math.max(0, Math.min(1, peakValue)) : null;
  const [from, to, peakColor] = ACCENT_COLORS[accent];
  const gradId = `mbar-${accent}`;

  return (
    <div className="relative w-full" dir="ltr">
      <svg
        className="w-full block overflow-visible"
        height={height}
        viewBox={`0 0 100 ${height}`}
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor={from} />
            <stop offset="100%" stopColor={to} />
          </linearGradient>
        </defs>
        <rect
          x={0}
          y={0}
          width={100}
          height={height}
          rx={height / 2}
          fill="#0B1220"
          stroke="#1B2840"
          strokeWidth={0.45}
        />
        <motion.rect
          x={0}
          y={0}
          height={height}
          rx={height / 2}
          fill={`url(#${gradId})`}
          initial={false}
          animate={{ width: clamped > 0 ? Math.max(2.5, clamped * 100) : 0 }}
          transition={{ type: 'spring', stiffness: 180, damping: 24, mass: 0.65 }}
        />
      </svg>
      {peakClamped != null && peakClamped > 0.01 && (
        <motion.span
          initial={false}
          animate={{ left: `${peakClamped * 100}%` }}
          transition={{ type: 'spring', stiffness: 240, damping: 26 }}
          style={{ backgroundColor: peakColor }}
          className="absolute -top-0.5 -bottom-0.5 w-[2px] -translate-x-1/2 rounded-full shadow-sm pointer-events-none"
        />
      )}
    </div>
  );
}

interface ArcGaugeProps {
  title: string;
  valueLabel: string;
  valueNorm: number; // 0..1
  sinr: string;
  rsrq: string;
  active: boolean;
  semantic: 'lte' | 'nr' | 'endc';
  size?: number;
}

function rsrpSemanticColor(norm: number, active: boolean, semantic: ArcGaugeProps['semantic']) {
  if (!active || norm <= 0.01) return '#334155';
  if (norm >= 0.58) return semantic === 'endc' ? '#10B981' : semantic === 'nr' ? '#22D3EE' : '#38BDF8';
  if (norm >= 0.35) return '#F59E0B';
  return '#F43F5E';
}

export function ArcSignalGauge({
  title,
  valueLabel,
  valueNorm,
  sinr,
  rsrq,
  active,
  semantic,
  size = 84,
}: ArcGaugeProps) {
  const stroke = 6.5;
  const r = (size - stroke - 4) / 2;
  const circ = 2 * Math.PI * r;
  const sweep = circ * (240 / 360);
  const clamped = active ? Math.max(0, Math.min(1, valueNorm)) : 0;
  const strokeColor = rsrpSemanticColor(clamped, active, semantic);
  const cleanNum = valueLabel.replace(/dBm/i, '').trim();
  const hasDbm = /dBm/i.test(valueLabel);

  return (
    <div className="flex items-center gap-2 xl:gap-3 min-w-0">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="block">
          {/* Subtle semantic range track */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="#162238"
            strokeWidth={stroke}
            strokeDasharray={`${sweep} ${circ}`}
            strokeLinecap="round"
            transform={`rotate(150 ${size / 2} ${size / 2})`}
          />
          {/* Subtle red/amber/good thin outer guide arc */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r + stroke / 2 + 1.5}
            fill="none"
            stroke="#1E2D47"
            strokeWidth={1}
            strokeDasharray={`${sweep} ${circ}`}
            transform={`rotate(150 ${size / 2} ${size / 2})`}
          />
          {/* Active spring arc */}
          <motion.circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={strokeColor}
            strokeWidth={stroke}
            strokeDasharray={`${sweep} ${circ}`}
            strokeLinecap="round"
            transform={`rotate(150 ${size / 2} ${size / 2})`}
            initial={false}
            animate={{ strokeDashoffset: sweep * (1 - clamped) }}
            transition={{ type: 'spring', stiffness: 155, damping: 22, mass: 0.7 }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center pt-1 pointer-events-none">
          <span className={`rf-num text-[15px] font-bold leading-none ${active ? 'text-slate-50' : 'text-slate-500'}`}>
            {active ? cleanNum : '--'}
          </span>
          <span className="rf-num text-[9px] text-slate-400 mt-0.5">
            {active && hasDbm ? 'dBm' : 'RSRP'}
          </span>
        </div>
      </div>

      <div className="flex flex-col justify-center gap-1 min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span
            className="h-1.5 w-1.5 rounded-full shrink-0"
            style={{ backgroundColor: strokeColor }}
          />
          <span className="rf-num text-xs font-semibold text-slate-100 truncate">{title}</span>
        </div>
        <div className="grid grid-cols-2 gap-1 xl:gap-1.5 pt-0.5">
          <div className="instrument-well rounded-md px-1.5 xl:px-2 py-1 min-w-0">
            <div className="rf-num text-[9px] text-slate-500 leading-none">SINR</div>
            <div className={`rf-num text-[10px] xl:text-[11px] font-semibold mt-0.5 whitespace-nowrap ${active ? 'text-slate-100' : 'text-slate-600'}`}>
              {active ? sinr : '--'}
            </div>
          </div>
          <div className="instrument-well rounded-md px-1.5 xl:px-2 py-1 min-w-0">
            <div className="rf-num text-[9px] text-slate-500 leading-none">RSRQ</div>
            <div className={`rf-num text-[10px] xl:text-[11px] font-semibold mt-0.5 whitespace-nowrap ${active ? 'text-slate-200' : 'text-slate-600'}`}>
              {active ? rsrq : '--'}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export type SparkMetric = 'sinr4g' | 'sinr5g' | 'pingMs' | 'rxMbps';

interface MultiSparkProps {
  history: HistorySample[];
  metric: SparkMetric;
  onChangeMetric: (m: SparkMetric) => void;
  t: (key: string) => string;
}

const METRIC_CFG: Record<SparkMetric, { shortKey: string; labelKey: string; unit: string; color: string; pick: (s: HistorySample) => number | null }> = {
  sinr4g: { shortKey: '4G', labelKey: '4G SINR', unit: 'dB', color: '#38BDF8', pick: (s) => s.sinr4g },
  sinr5g: { shortKey: '5G', labelKey: '5G SINR', unit: 'dB', color: '#10B981', pick: (s) => s.sinr5g },
  pingMs: { shortKey: 'Ping', labelKey: 'Ping ms', unit: 'ms', color: '#F59E0B', pick: (s) => s.pingMs },
  rxMbps: { shortKey: 'Rx', labelKey: 'Rx MB/s', unit: 'MB/s', color: '#22D3EE', pick: (s) => s.rxMbps },
};

export function MultiMetricSparkline({ history, metric, onChangeMetric, t }: MultiSparkProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const cfg = METRIC_CFG[metric];

  const valid = history
    .map((h) => ({ ts: h.ts, val: cfg.pick(h) }))
    .filter((x): x is { ts: string; val: number } => typeof x.val === 'number' && Number.isFinite(x.val));

  const w = 260;
  const h = 52;
  const padX = 4;
  const padY = 6;

  const vals = valid.map((v) => v.val);
  const minVal = vals.length ? Math.min(...vals) : 0;
  const maxVal = vals.length ? Math.max(...vals) : 10;
  const avgVal = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  const span = Math.max(2, maxVal - minVal);
  const floor = minVal - span * 0.1;
  const ceil = maxVal + span * 0.15;
  const range = Math.max(1, ceil - floor);

  const pts = valid.map((item, i) => {
    const x = valid.length === 1 ? w - padX : padX + (i / (valid.length - 1)) * (w - padX * 2);
    const y = h - padY - ((item.val - floor) / range) * (h - padY * 2);
    return { x, y, ...item };
  });

  const linePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const areaPath =
    pts.length >= 2
      ? `${linePath} L${pts[pts.length - 1].x.toFixed(1)},${h} L${pts[0].x.toFixed(1)},${h} Z`
      : '';

  const activePt = hoverIdx != null && pts[hoverIdx] ? pts[hoverIdx] : pts[pts.length - 1] ?? null;

  const handleMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (pts.length < 2) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / Math.max(1, rect.width)) * w;
    const idx = Math.max(0, Math.min(pts.length - 1, Math.round(((relX - padX) / (w - padX * 2)) * (pts.length - 1))));
    setHoverIdx(idx);
  };

  return (
    <div className="flex flex-col justify-between gap-1.5 h-full min-w-0">
      <div className="flex items-center justify-between gap-1.5 min-w-0">
        <div className="flex items-center gap-0.5 bg-[#080D18] border border-[#1B2840] rounded-lg p-0.5 min-w-0">
          {(['sinr4g', 'sinr5g', 'pingMs', 'rxMbps'] as SparkMetric[]).map((m) => {
            const on = m === metric;
            return (
              <button
                key={m}
                type="button"
                title={t(METRIC_CFG[m].labelKey)}
                onClick={() => {
                  onChangeMetric(m);
                  setHoverIdx(null);
                }}
                className={`px-1.5 xl:px-2 py-0.5 rounded text-[10px] font-medium whitespace-nowrap transition-colors cursor-pointer ${
                  on ? 'bg-slate-700/90 text-slate-50' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <bdi>{t(METRIC_CFG[m].shortKey)}</bdi>
              </button>
            );
          })}
        </div>

        <div className="rf-num text-[11px] font-semibold shrink-0" style={{ color: activePt ? cfg.color : '#64748B' }}>
          {activePt ? `${activePt.val.toFixed(1)} ${cfg.unit}` : '--'}
        </div>
      </div>

      <div className="relative w-full instrument-well rounded-lg px-1 py-0.5 overflow-hidden" dir="ltr">
        <svg
          className="w-full h-[52px] block cursor-crosshair"
          viewBox={`0 0 ${w} ${h}`}
          preserveAspectRatio="none"
          onMouseMove={handleMove}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={`spark-grad-${metric}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={cfg.color} stopOpacity="0.26" />
              <stop offset="100%" stopColor={cfg.color} stopOpacity="0" />
            </linearGradient>
          </defs>
          {/* Quiet horizontal reference rules */}
          <line x1={0} y1={h * 0.25} x2={w} y2={h * 0.25} stroke="#162238" strokeWidth={0.7} />
          <line x1={0} y1={h * 0.65} x2={w} y2={h * 0.65} stroke="#162238" strokeWidth={0.7} />
          {pts.length === 0 ? (
            <line
              x1={padX}
              y1={h / 2}
              x2={w - padX}
              y2={h / 2}
              stroke="#243554"
              strokeWidth={1.2}
              strokeDasharray="4 4"
            />
          ) : (
            <>
              {areaPath && <path d={areaPath} fill={`url(#spark-grad-${metric})`} />}
              <path
                d={linePath}
                fill="none"
                stroke={cfg.color}
                strokeWidth={1.8}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {activePt && (
                <>
                  {hoverIdx != null && (
                    <line
                      x1={activePt.x}
                      y1={0}
                      x2={activePt.x}
                      y2={h}
                      stroke={cfg.color}
                      strokeOpacity={0.4}
                      strokeWidth={1}
                      strokeDasharray="2 2"
                    />
                  )}
                  <circle cx={activePt.x} cy={activePt.y} r={3} fill={cfg.color} stroke="#060A12" strokeWidth={1.2} />
                </>
              )}
            </>
          )}
        </svg>
        {hoverIdx != null && activePt && (
          <div className="rf-num absolute top-1 start-1.5 text-[9px] text-slate-300 bg-slate-950/90 border border-slate-700/80 rounded px-1.5 py-0.5 pointer-events-none">
            {activePt.ts} · {activePt.val.toFixed(1)} {cfg.unit}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between text-[10px] text-slate-400">
        <span className="truncate">{t('Telemetry history')}</span>
        <div className="flex items-center gap-2.5 rf-num shrink-0">
          <span>
            <span className="text-slate-500">{t('Min')} </span>
            {vals.length ? minVal.toFixed(1) : '--'}
          </span>
          <span>
            <span className="text-slate-500">{t('Avg')} </span>
            {avgVal != null ? avgVal.toFixed(1) : '--'}
          </span>
          <span className="text-slate-500">{valid.length}/60</span>
        </div>
      </div>
    </div>
  );
}

interface SpeedometerProps {
  mbps: number;
  progress: number;
  running: boolean;
}

export function SpeedometerGauge({ mbps, progress, running }: SpeedometerProps) {
  const maxScale = mbps > 500 ? 1000 : mbps > 250 ? 600 : mbps > 100 ? 300 : 150;
  const ratio = Math.max(0, Math.min(1, mbps / maxScale));
  const size = 186;
  const stroke = 11;
  const r = (size - stroke - 10) / 2;
  const circ = 2 * Math.PI * r;
  const sweep = circ * (240 / 360);
  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="relative flex items-center justify-center shrink-0" style={{ width: size, height: size - 22 }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="block -mb-5">
        <defs>
          <linearGradient id="speed-arc-grad" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#0284C7" />
            <stop offset="55%" stopColor="#22D3EE" />
            <stop offset="100%" stopColor="#10B981" />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="#131E33"
          strokeWidth={stroke}
          strokeDasharray={`${sweep} ${circ}`}
          strokeLinecap="round"
          transform={`rotate(150 ${size / 2} ${size / 2})`}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="url(#speed-arc-grad)"
          strokeWidth={stroke}
          strokeDasharray={`${sweep} ${circ}`}
          strokeLinecap="round"
          transform={`rotate(150 ${size / 2} ${size / 2})`}
          initial={false}
          animate={{ strokeDashoffset: sweep * (1 - ratio) }}
          transition={{ type: 'spring', stiffness: 110, damping: 18 }}
        />
        {ticks.map((tk) => {
          const deg = 150 + tk * 240;
          const rad = (deg * Math.PI) / 180;
          const x1 = size / 2 + (r - 12) * Math.cos(rad);
          const y1 = size / 2 + (r - 12) * Math.sin(rad);
          const x2 = size / 2 + (r - 7) * Math.cos(rad);
          const y2 = size / 2 + (r - 7) * Math.sin(rad);
          return <line key={tk} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#334155" strokeWidth={1.5} strokeLinecap="round" />;
        })}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center pt-5 pointer-events-none">
        <span className="rf-num text-3xl font-bold text-slate-50 leading-none">
          {mbps.toFixed(1)}
        </span>
        <span className="rf-num text-xs text-cyan-300 font-medium mt-1">Mbps</span>
        <span className="rf-num text-[10px] text-slate-500 mt-1">
          {running ? `${Math.round(progress * 100)}%` : `0–${maxScale}`}
        </span>
      </div>
    </div>
  );
}
