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
