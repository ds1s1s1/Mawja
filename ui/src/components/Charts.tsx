import { useEffect, useRef, useState } from 'react';

/** Validated together on #090C11 with the dataviz palette checker. */
export const SERIES_4G = '#0EA5E9';
export const SERIES_5G = '#10B981';
const GRID = '#1C2533';

export interface ChartSeries {
  label: string;
  color: string;
  values: Array<number | null>;
}

function useWidth() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    if (!ref.current) return;
    const watcher = new ResizeObserver(([entry]) => setWidth(Math.max(220, entry.contentRect.width)));
    watcher.observe(ref.current);
    return () => watcher.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Round axis steps: 1, 2 or 5 times a power of ten. */
export function niceTicks(low: number, high: number, count = 4): number[] {
  const span = high - low || 1;
  const raw = span / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= raw) ?? raw;
  const ticks: number[] = [];
  for (let v = Math.floor(low / step) * step; v < high + step; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

const short = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(1));

interface TimeChartProps {
  times: number[];
  from: number;
  to: number;
  step: number;
  series: ChartSeries[];
  unit: string;
  zeroBased?: boolean;
  formatTime: (ts: number) => string;
  emptyText: string;
  ariaLabel: string;
}

export function TimeChart({ times, from, to, step, series, unit, zeroBased, formatTime, emptyText, ariaLabel }: TimeChartProps) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const height = 190;
  const pad = { left: 40, right: 12, top: 10, bottom: 22 };
  const all = series.flatMap((s) => s.values).filter((v): v is number => v != null);

  if (all.length === 0) {
    return (
      <div ref={ref} className="h-[190px] flex items-center justify-center px-6 text-center text-xs text-slate-500">
        {emptyText}
      </div>
    );
  }

  const ticks = niceTicks(zeroBased ? 0 : Math.min(...all), Math.max(...all));
  const low = ticks[0];
  const high = ticks[ticks.length - 1];
  const x = (ts: number) => pad.left + ((ts - from) / Math.max(1, to - from)) * (width - pad.left - pad.right);
  const y = (v: number) => pad.top + (1 - (v - low) / (high - low || 1)) * (height - pad.top - pad.bottom);

  // A missing slot breaks the line: joining across it would hide the outage
  const path = (values: Array<number | null>) => {
    let line = '';
    let dots = ''; // readings with no neighbour on either side
    const shown = times.flatMap((ts, i) => (values[i] == null ? [] : [{ ts, at: `${x(ts).toFixed(1)},${y(values[i]!).toFixed(1)}` }]));
    const joins = (i: number) => i > 0 && i < shown.length && shown[i].ts - shown[i - 1].ts <= step * 2.5;
    shown.forEach(({ at }, i) => {
      line += `${joins(i) ? 'L' : 'M'}${at}`;
      if (!joins(i) && !joins(i + 1)) dots += `M${at}h0.01`;
    });
    return { line, dots };
  };

  const pick = (clientX: number, box: DOMRect) => {
    const ts = from + ((clientX - box.left - pad.left) / (width - pad.left - pad.right)) * (to - from);
    let best = 0;
    times.forEach((t, i) => {
      if (Math.abs(t - ts) < Math.abs(times[best] - ts)) best = i;
    });
    setHover(best);
  };

  const timeTicks = Array.from({ length: 5 }, (_, i) => from + ((to - from) * i) / 4);
  const hoverX = hover != null && times[hover] != null ? x(times[hover]) : null;

  return (
    <div ref={ref} className="relative" dir="ltr">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={ariaLabel}
        tabIndex={0}
        className="block focus:outline-none focus-visible:outline-2 focus-visible:outline-sky-400 rounded"
        onPointerMove={(e) => pick(e.clientX, e.currentTarget.getBoundingClientRect())}
        onPointerLeave={() => setHover(null)}
        onBlur={() => setHover(null)}
        onKeyDown={(e) => {
          const move = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (move) setHover((i) => Math.max(0, Math.min(times.length - 1, (i ?? times.length - 1) + move)));
        }}
      >
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.left} x2={width - pad.right} y1={y(v)} y2={y(v)} stroke={GRID} strokeWidth={1} />
            <text x={pad.left - 6} y={y(v) + 3} textAnchor="end" className="rf-num fill-slate-500 text-[10px]">
              {short(v)}
            </text>
          </g>
        ))}
        {timeTicks.map((ts, i) => (
          <text
            key={ts}
            x={x(ts)}
            y={height - 6}
            textAnchor={i === 0 ? 'start' : i === 4 ? 'end' : 'middle'}
            className="fill-slate-500 text-[10px]"
          >
            {formatTime(ts)}
          </text>
        ))}
        {series.map((s) => {
          const { line, dots } = path(s.values);
          return (
            <g key={s.label} fill="none" stroke={s.color} strokeLinecap="round" strokeLinejoin="round">
              <path d={line} strokeWidth={2} />
              <path d={dots} strokeWidth={6} />
            </g>
          );
        })}
        {hoverX != null && (
          <line x1={hoverX} x2={hoverX} y1={pad.top} y2={height - pad.bottom} stroke="#64748B" strokeWidth={1} />
        )}
        {hover != null &&
          series.map((s) => {
            const v = s.values[hover];
            return v == null ? null : (
              <circle key={s.label} cx={x(times[hover])} cy={y(v)} r={4} fill={s.color} stroke="#090C11" strokeWidth={2} />
            );
          })}
      </svg>
      {hoverX != null && hover != null && (
        <div
          className="absolute top-1 z-10 pointer-events-none rounded-lg bg-slate-950/95 border border-slate-700 px-2.5 py-1.5 text-[11px] whitespace-nowrap"
          style={hoverX > width / 2 ? { right: width - hoverX + 10 } : { left: hoverX + 10 }}
        >
          <div className="text-slate-400 mb-0.5">{formatTime(times[hover])}</div>
          {series.map((s) => (
            <div key={s.label} className="flex items-center gap-1.5">
              <span className="w-3 h-[2px] rounded" style={{ backgroundColor: s.color }} />
              <b className="rf-num text-slate-50">
                {s.values[hover] != null ? `${short(s.values[hover]!)} ${unit}` : '--'}
              </b>
              <span className="text-slate-400">{s.label}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChartLegend({ series }: { series: ChartSeries[] }) {
  if (series.length < 2) return null;
  return (
    <div className="flex items-center gap-3 text-[11px] text-slate-300">
      {series.map((s) => (
        <span key={s.label} className="flex items-center gap-1.5">
          <span className="w-3.5 h-[2px] rounded" style={{ backgroundColor: s.color }} />
          {s.label}
        </span>
      ))}
    </div>
  );
}

interface ColumnChartProps {
  items: Array<{ key: string; label: string; value: number | null; tip: string }>;
  color?: string;
  height?: number;
  /** Show every n-th label under the columns. */
  labelEvery?: number;
  ariaLabel: string;
}

export function ColumnChart({ items, color = SERIES_4G, height = 96, labelEvery = 1, ariaLabel }: ColumnChartProps) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const top = Math.max(...items.map((i) => i.value ?? 0), 0) || 1;
  const slot = width / Math.max(1, items.length);
  const bar = Math.max(2, Math.min(24, slot - 2));
  const plot = height - 18;

  return (
    <div ref={ref} className="relative" dir="ltr" role="group" aria-label={ariaLabel}>
      <svg width={width} height={height} className="block" onPointerLeave={() => setHover(null)}>
        <line x1={0} x2={width} y1={plot} y2={plot} stroke={GRID} strokeWidth={1} />
        {items.map((item, i) => {
          const h = item.value == null ? 0 : Math.max(2, (item.value / top) * (plot - 6));
          const left = i * slot + (slot - bar) / 2;
          const r = Math.min(4, bar / 2, h);
          return (
            <g key={item.key}>
              {h > 0 && (
                <path
                  d={`M${left},${plot}v${-(h - r)}q0,${-r} ${r},${-r}h${bar - 2 * r}q${r},0 ${r},${r}v${h - r}z`}
                  fill={color}
                  fillOpacity={hover == null || hover === i ? 1 : 0.5}
                />
              )}
              <rect
                x={i * slot}
                y={0}
                width={slot}
                height={plot}
                fill="transparent"
                tabIndex={0}
                role="img"
                aria-label={item.tip}
                onPointerEnter={() => setHover(i)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
              />
              {i % labelEvery === 0 && (
                <text x={i * slot + slot / 2} y={height - 5} textAnchor="middle" className="rf-num fill-slate-500 text-[9px]">
                  {item.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {hover != null && items[hover] && (
        <div
          className="absolute -top-1 z-10 pointer-events-none rounded-md bg-slate-950/95 border border-slate-700 px-2 py-1 text-[11px] text-slate-100 whitespace-nowrap"
          style={hover > items.length / 2 ? { right: width - hover * slot } : { left: (hover + 1) * slot }}
        >
          <bdi>{items[hover].tip}</bdi>
        </div>
      )}
    </div>
  );
}
