import { useEffect, useState, type ReactNode } from 'react';
import { motion } from 'framer-motion';
import { ShieldAlert } from 'lucide-react';
import type { BandItem } from '../../types';

export interface SwitchRowProps {
  checked: boolean;
  disabled?: boolean;
  onChange: (next: boolean) => void;
  label: string;
  description?: string;
}

export function SwitchRow({ checked, disabled, onChange, label, description }: SwitchRowProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="w-full flex items-center justify-between gap-3 rounded-lg px-2.5 py-2 hover:bg-slate-800/35 disabled:opacity-40 disabled:cursor-not-allowed transition-colors text-start cursor-pointer"
    >
      <div className="min-w-0">
        <div className="text-xs font-medium text-slate-200 leading-snug">{label}</div>
        {description && <div className="text-[11px] text-slate-400 mt-0.5 leading-snug">{description}</div>}
      </div>
      <span
        dir="ltr"
        className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors ${
          checked ? 'bg-emerald-500 border-emerald-400' : 'bg-slate-900 border-slate-700'
        }`}
      >
        <motion.span
          layout
          transition={{ type: 'spring', bounce: 0, duration: 0.2 }}
          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow ${
            checked ? 'translate-x-[17px]' : 'translate-x-[2px]'
          }`}
        />
      </span>
    </button>
  );
}

export function GuardBanner({ message, code }: { message: string; code?: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 border border-amber-500/30 px-2.5 py-1.5 text-[11px] text-amber-200">
      <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-400" strokeWidth={1.75} />
      <div className="min-w-0 flex-1 space-y-0.5">
        {code && <div className="rf-num text-[10px] font-semibold text-amber-300">{code}</div>}
        <div className="leading-snug">{message}</div>
      </div>
    </div>
  );
}

export const TIER_DOT: Record<BandItem['tier'], string> = {
  low: 'bg-emerald-400',
  mid: 'bg-sky-400',
  high: 'bg-amber-400',
  '5g': 'bg-cyan-300',
};

export const TIER_ACTIVE: Record<BandItem['tier'], string> = {
  low: 'bg-emerald-500/18 border-emerald-400/80 text-emerald-50',
  mid: 'bg-sky-500/18 border-sky-400/80 text-sky-50',
  high: 'bg-amber-500/18 border-amber-400/80 text-amber-50',
  '5g': 'bg-cyan-500/18 border-cyan-400/80 text-cyan-50',
};

export function parseDbValue(s: string): number {
  const m = String(s || '').match(/-?\d+(?:\.\d+)?/);
  return m ? Number(m[0]) : -999;
}

export function formatDeltaDb(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return '--';
  if (val > 0) return `+${val} dB`;
  if (val < 0) return `${val} dB`;
  return '0 dB';
}

export const BTN_PRIMARY =
  'h-7 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-[11px] font-semibold text-white inline-flex items-center justify-center gap-1.5 transition-colors cursor-pointer';
export const BTN_GHOST =
  'h-7 px-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] font-medium text-slate-200 inline-flex items-center justify-center gap-1.5 transition-colors cursor-pointer';
export const FIELD =
  'h-7 rounded-md bg-[#090C11] border border-white/10 px-2 text-[11px] text-slate-100 disabled:opacity-35';

/** A button that asks once more before it runs. */
export function ConfirmButton({
  onConfirm,
  confirmLabel,
  children,
  disabled,
  title,
  className = BTN_GHOST,
}: {
  onConfirm: () => void;
  confirmLabel: string;
  children: ReactNode;
  disabled?: boolean;
  title?: string;
  className?: string;
}) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const timer = window.setTimeout(() => setArmed(false), 3500);
    return () => window.clearTimeout(timer);
  }, [armed]);
  return (
    <button
      type="button"
      disabled={disabled}
      title={title}
      aria-label={armed ? confirmLabel : title}
      onClick={() => {
        if (armed) onConfirm();
        setArmed(!armed);
      }}
      className={armed ? `${className} !w-auto px-2.5 !bg-rose-600 !text-white !border-rose-400` : className}
    >
      {armed ? <span className="whitespace-nowrap">{confirmLabel}</span> : children}
    </button>
  );
}

/** Arabic text with Gregorian dates and the digits the rest of the app uses. */
export function dateLocale(): string {
  const lang = document.documentElement.lang;
  return lang === 'ar' ? 'ar-SA-u-ca-gregory-nu-latn' : lang === 'es' ? 'es-ES' : 'en-GB';
}

export function formatDateTime(ts: number): string {
  return new Date(ts * 1000).toLocaleString(dateLocale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(2)} TB`;
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`;
  return `${Math.round(bytes / 1e6)} MB`;
}
