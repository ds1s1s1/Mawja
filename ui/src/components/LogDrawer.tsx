import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Info,
  Search,
  Terminal,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import type { LogEntry, ToastItem } from '../types';

interface LogDrawerProps {
  open: boolean;
  onToggle: () => void;
  logs: LogEntry[];
  onClear: () => void;
  onCopy: (text: string) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function LogDrawer({ open, onToggle, logs, onClear, onCopy, t }: LogDrawerProps) {
  const [filter, setFilter] = useState('');
  const listRef = useRef<HTMLDivElement | null>(null);

  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return logs;
    return logs.filter((e) => e.text.toLowerCase().includes(q) || e.ts.includes(q));
  }, [logs, filter]);

  useEffect(() => {
    if (open && listRef.current && !filter) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [logs.length, open, filter]);

  return (
    <section className="instrument-card rounded-xl overflow-hidden flex flex-col shrink-0 short:sticky short:bottom-2 short:z-20">
      <div className="flex items-center justify-between gap-2 px-3 py-1.5 bg-[#080D18]/90 border-b border-[#1B2840]/80">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          className="flex items-center gap-2 text-xs font-medium text-slate-300 hover:text-slate-100 cursor-pointer"
        >
          <Terminal className="w-3.5 h-3.5 text-cyan-400" />
          <span>{t('Activity log')}</span>
          <span className="rf-num text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 border border-[#1B2840]">
            {logs.length}/500
          </span>
          <span className="kbd-cap hidden sm:inline">Ctrl+L</span>
          {open ? (
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          ) : (
            <ChevronUp className="w-3.5 h-3.5 text-slate-400" />
          )}
        </button>

        <div className="flex items-center gap-1.5">
          {open && (
            <div className="relative flex items-center">
              <Search className="w-3 h-3 text-slate-500 absolute start-2 pointer-events-none" />
              <input
                type="text"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder={t('Filter logs...')}
                aria-label={t('Filter logs...')}
                className="h-6 w-36 rounded-md bg-[#060A12] border border-[#1B2840] ps-6 pe-2 text-[11px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-cyan-500/60"
              />
            </div>
          )}
          <button
            type="button"
            onClick={() => onCopy(visible.map((e) => `[${e.ts}] ${e.text}`).join('\n'))}
            className="h-6 px-2 rounded-md bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-[11px] text-slate-300 flex items-center gap-1 cursor-pointer"
          >
            <Copy className="w-3 h-3" />
            <span className="hidden sm:inline">{t('Copy logs')}</span>
          </button>
          <button
            type="button"
            onClick={onClear}
            className="h-6 px-2 rounded-md bg-slate-900 hover:bg-rose-500/15 hover:border-rose-500/40 hover:text-rose-300 border border-[#1B2840] text-[11px] text-slate-300 flex items-center gap-1 cursor-pointer"
          >
            <Trash2 className="w-3 h-3" />
            <span className="hidden sm:inline">{t('Clear log')}</span>
          </button>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 108, opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.16, ease: 'easeOut' }}
            className="overflow-hidden"
          >
            <div
              ref={listRef}
              className="h-[108px] overflow-y-auto bg-[#05080F] px-3 py-1.5 font-mono text-[11px] leading-[1.55] space-y-0.5 select-text"
            >
              {visible.map((entry) => {
                const isErr = /error|failed|rejected|خطأ|فشل|رفض/i.test(entry.text);
                const isWarn = !isErr && /warn|not supported|guarded|تحذير|غير مدعوم|aviso/i.test(entry.text);
                const isOk = !isErr && !isWarn && /connected|locked|applied|sent|active|✓|بنجاح|تم/i.test(entry.text);
                return (
                  <div key={entry.id} className="flex items-start gap-2 break-words">
                    <span className="rf-num text-slate-600 shrink-0 select-none">[{entry.ts}]</span>
                    <span
                      className={
                        isErr
                          ? 'text-rose-300'
                          : isWarn
                            ? 'text-amber-300'
                            : isOk
                              ? 'text-emerald-200/95'
                              : 'text-slate-300'
                      }
                    >
                      <bdi>{entry.text}</bdi>
                    </span>
                  </div>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

interface ToastStackProps {
  toasts: ToastItem[];
  onDismiss: (id: number) => void;
  t: (key: string) => string;
}

export function ToastStack({ toasts, onDismiss, t }: ToastStackProps) {
  return (
    <div role="status" className="fixed bottom-14 end-4 z-50 flex flex-col gap-2 pointer-events-none max-w-sm">
      <AnimatePresence>
        {toasts.map((toast) => {
          const palette =
            toast.level === 'success'
              ? 'border-emerald-500/45 bg-slate-950/95 text-emerald-100'
              : toast.level === 'error'
                ? 'border-rose-500/50 bg-slate-950/95 text-rose-100'
                : toast.level === 'warn'
                  ? 'border-amber-500/45 bg-slate-950/95 text-amber-100'
                  : 'border-cyan-500/40 bg-slate-950/95 text-slate-100';
          const Icon =
            toast.level === 'success'
              ? CheckCircle2
              : toast.level === 'error'
                ? XCircle
                : toast.level === 'warn'
                  ? AlertTriangle
                  : Info;
          const iconColor =
            toast.level === 'success'
              ? 'text-emerald-400'
              : toast.level === 'error'
                ? 'text-rose-400'
                : toast.level === 'warn'
                  ? 'text-amber-400'
                  : 'text-cyan-400';

          return (
            <motion.div
              key={toast.id}
              initial={{ opacity: 0, y: 12, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 6, scale: 0.96 }}
              transition={{ type: 'spring', stiffness: 380, damping: 28 }}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3 py-2.5 shadow-2xl shadow-black/60 ${palette}`}
            >
              <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${iconColor}`} />
              <p className="text-xs leading-snug flex-1">{toast.message}</p>
              <button
                type="button"
                onClick={() => onDismiss(toast.id)}
                className="text-slate-400 hover:text-slate-200 p-0.5 cursor-pointer"
                aria-label={t('Dismiss')}
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
