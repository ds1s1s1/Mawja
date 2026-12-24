import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, Bookmark, History, Lock, LockOpen, Plus, Radio, Sparkles, Wifi, X, Zap } from 'lucide-react';
import type {
  BootstrapData,
  ConnectionState,
  CustomPreset,
  NativeScanResult,
  OperatorRadarData,
  TaskStatus,
  WatchdogsState,
} from '../../types';
import { SwitchRow, TIER_ACTIVE, TIER_DOT } from './SharedPrimitives';

interface BandsTabProps {
  boot: BootstrapData;
  customPresets: CustomPreset[];
  connection: ConnectionState;
  task: TaskStatus;
  watchdogs: WatchdogsState;
  nativeScan: NativeScanResult | null;
  operatorRadar: OperatorRadarData | null;
  caTest: { summary: string; combo: string; n4: number; n5: number } | null;
  sel4g: number[];
  setSel4g: (v: number[]) => void;
  sel5g: number[];
  setSel5g: (v: number[]) => void;
  presetMask: string;
  setPresetMask: (m: string) => void;
  netMode: string;
  setNetMode: (m: string) => void;
  actions: {
    applyCustomBands: (b4: number[], b5: number[], mode: string) => void;
    resetBands: () => void;
    restoreLastLock: () => void;
    applyBandPreset: (mask: string, mode: string, nr?: number[], label?: string) => void;
    saveCustomPreset: (name: string, b4: number[], b5: number[], mode: string) => void;
    deleteCustomPreset: (name: string) => void;
    runNativeBandScan: (target: '4g' | '5g') => void;
    runSmartBandOptimizer: (profile: string) => void;
    runCaTest: () => void;
    reattachWan: () => void;
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function BandsTab({
  boot,
  customPresets,
  connection,
  task,
  watchdogs,
  nativeScan,
  operatorRadar,
  caTest,
  sel4g,
  setSel4g,
  sel5g,
  setSel5g,
  presetMask,
  setPresetMask,
  netMode,
  setNetMode,
  actions,
  t,
}: BandsTabProps) {
  const [savingPreset, setSavingPreset] = useState(false);
  const [customPresetName, setCustomPresetName] = useState('');
  const [selectedPresetIdx, setSelectedPresetIdx] = useState(0);
  const [moreBands, setMoreBands] = useState(false);
  // A ticked band stays visible, or it would be locked without being seen
  const bands4g = boot.bands_4g.filter((b) => moreBands || !b.extra || sel4g.includes(b.num));
  const bands5g = boot.bands_5g.filter((b) => moreBands || !b.extra || sel5g.includes(b.num));
  const lock = connection.lock;

  const connected = connection.connected;
  const caps = connection.capabilities;
  const busy = task.busy;
  const nsaAnchorMissing = sel5g.length > 0 && sel4g.length === 0 && netMode === '00';

  const toggleBand = (list: number[], setList: (v: number[]) => void, num: number) => {
    setList(list.includes(num) ? list.filter((x) => x !== num) : [...list, num].sort((a, b) => a - b));
  };

  const toggleDiscoveredBand = (token: string) => {
    const clean = token.trim().toUpperCase();
    const num = Number(clean.replace(/\D/g, ''));
    if (!Number.isInteger(num) || num <= 0) return;
    if (clean.startsWith('N')) toggleBand(sel5g, setSel5g, num);
    else if (clean.startsWith('B')) toggleBand(sel4g, setSel4g, num);
  };

  const commitCustomPreset = () => {
    const nm = customPresetName.trim();
    if (!nm || (sel4g.length === 0 && sel5g.length === 0)) return;
    actions.saveCustomPreset(nm, sel4g, sel5g, netMode);
    setCustomPresetName('');
    setSavingPreset(false);
  };

  const activePreset = boot.presets[selectedPresetIdx] || boot.presets[0];

  return (
    <div className="flex flex-col gap-2.5">
      <div className="instrument-well rounded-xl p-3 flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold text-slate-100">
            {t('Manual band lock: tick the bands you want to combine, then press Lock')}
          </h2>
          <div className="flex flex-wrap items-center gap-2.5 text-[11px]">
            <div className="hidden md:flex items-center gap-2 text-[10px] text-slate-400">
              {(['low', 'mid', 'high', '5g'] as const).map((tier) => (
                <span key={tier} className="flex items-center gap-1">
                  <span className={`w-1.5 h-1.5 rounded-full ${TIER_DOT[tier]}`} />
                  {t(tier === 'low' ? 'Low' : tier === 'mid' ? 'Mid' : tier === 'high' ? 'High' : '5G')}
                </span>
              ))}
            </div>
            <span className="rf-num text-slate-400">
              {t('Selected: {count}', { count: sel4g.length + sel5g.length })}
            </span>
            <button
              type="button"
              onClick={() => {
                setSel4g([]);
                setSel5g([]);
              }}
              className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 text-[11px] text-slate-300 transition-colors cursor-pointer"
            >
              {t('Clear all')}
            </button>
            <button
              type="button"
              aria-pressed={moreBands}
              onClick={() => setMoreBands((v) => !v)}
              title={t('Bands used in the Americas and East Asia')}
              className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 text-[11px] text-slate-300 transition-colors cursor-pointer"
            >
              {moreBands ? t('Fewer bands') : t('More bands')}
            </button>
            {lock?.differs && lock.last && (
              <button
                type="button"
                disabled={!connected || busy}
                onClick={actions.restoreLastLock}
                title={lock.last.label}
                className="h-6 px-2.5 rounded-md bg-cyan-500/12 hover:bg-cyan-500/25 border border-cyan-500/40 disabled:opacity-35 text-[11px] text-cyan-200 flex items-center gap-1 transition-colors cursor-pointer"
              >
                <History className="w-3 h-3" strokeWidth={1.75} />
                {t('Restore my last lock')}
              </button>
            )}
            <button
              type="button"
              disabled={!connected || busy || lock?.is_auto}
              onClick={actions.resetBands}
              className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] text-slate-200 flex items-center gap-1 transition-colors cursor-pointer"
            >
              <LockOpen className="w-3 h-3" strokeWidth={1.75} />
              {t('Remove the lock')}
            </button>
          </div>
        </div>

        {/* 4G LTE Band Chips */}
        <div className="flex flex-col gap-1.5">
          <span className="font-mono text-[11px] font-semibold text-sky-400">{t('4G (LTE):')}</span>
          <div className="grid grid-cols-5 sm:grid-cols-10 gap-1.5">
            {bands4g.map((b) => {
              const active = sel4g.includes(b.num);
              return (
                <button
                  key={b.num}
                  type="button"
                  onClick={() => toggleBand(sel4g, setSel4g, b.num)}
                  aria-pressed={active}
                  className={`rounded-lg px-2 py-1.5 border text-center transition-[background-color,border-color,color,transform] cursor-pointer active:scale-[0.97] ${
                    active ? TIER_ACTIVE[b.tier] : 'bg-[#0B1220] border-white/10 text-slate-300 hover:border-slate-600'
                  }`}
                >
                  <div className="flex items-center justify-center gap-1 rf-num text-xs font-semibold leading-none">
                    <span className={`w-1.5 h-1.5 rounded-full ${TIER_DOT[b.tier]}`} />
                    {b.label}
                  </div>
                  <div className="rf-num text-[9px] text-slate-400 mt-1 leading-none">
                    {b.freq_mhz ? `${b.freq_mhz}MHz` : ''}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* 5G NR Band Chips + Save/Lock */}
        <div className="flex flex-col gap-2">
          <span className="font-mono text-[11px] font-semibold text-cyan-300">{t('5G (NR):')}</span>
          <div className="flex flex-wrap items-center gap-2">
            <div className="grid grid-cols-4 sm:grid-cols-8 gap-1.5 flex-1 min-w-[260px]">
              {bands5g.map((b) => {
                const active = sel5g.includes(b.num);
                return (
                  <button
                    key={b.num}
                    type="button"
                    onClick={() => toggleBand(sel5g, setSel5g, b.num)}
                    aria-pressed={active}
                    className={`rounded-lg px-2 py-1.5 border text-center transition-[background-color,border-color,color,transform] cursor-pointer active:scale-[0.97] ${
                      active ? TIER_ACTIVE[b.tier] : 'bg-[#0B1220] border-white/10 text-slate-300 hover:border-slate-600'
                    }`}
                  >
                    <div className="flex items-center justify-center gap-1 rf-num text-xs font-semibold leading-none">
                      <span className={`w-1.5 h-1.5 rounded-full ${TIER_DOT[b.tier]}`} />
                      {b.label}
                    </div>
                    <div className="rf-num text-[9px] text-slate-400 mt-1 leading-none">
                      {b.freq_mhz ? `${b.freq_mhz}MHz` : ''}
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              {savingPreset ? (
                <div className="flex items-center gap-1 bg-slate-950 border border-cyan-500/60 rounded-lg px-2 py-1">
                  <input
                    type="text"
                    value={customPresetName}
                    onChange={(e) => setCustomPresetName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') commitCustomPreset();
                      if (e.key === 'Escape') setSavingPreset(false);
                    }}
                    placeholder={t('Preset name')}
                    autoFocus
                    className="w-28 bg-transparent text-xs text-slate-100 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={commitCustomPreset}
                    className="px-2 py-0.5 rounded bg-blue-600 text-[11px] text-white cursor-pointer"
                  >
                    {t('Save')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSavingPreset(false)}
                    aria-label={t('Cancel')}
                    className="p-0.5 text-slate-400 hover:text-slate-200 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" strokeWidth={1.75} />
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={sel4g.length === 0 && sel5g.length === 0}
                  onClick={() => setSavingPreset(true)}
                  className="h-9 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-xs text-slate-200 flex items-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
                >
                  <Plus className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
                  {t('Save preset')}
                </button>
              )}
              <button
                type="button"
                disabled={!connected || busy || (sel4g.length === 0 && sel5g.length === 0)}
                onClick={() => actions.applyCustomBands(sel4g, sel5g, netMode)}
                className="h-9 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center gap-1.5 cursor-pointer active:scale-[0.98] transition-colors"
              >
                <Lock className="w-3.5 h-3.5" strokeWidth={1.75} />
                {t('Lock selected bands')}
              </button>
            </div>
          </div>
        </div>

        <AnimatePresence>
          {nsaAnchorMissing && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.16 }}
            >
              <div className="flex items-center gap-2 rounded-lg bg-amber-500/12 border border-amber-500/40 px-3 py-2 text-xs text-amber-200">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" strokeWidth={1.75} />
                <span>
                  {t('NSA anchor warning: locking 5G NR without a 4G LTE band in 5G/4G mode can drop service.')}
                </span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Bottom Split: Presets + Safe-Lock | Native Scan + Operator Radar + Smart Optimizer */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
        <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col gap-2">
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex-1 min-w-[180px] flex flex-col gap-1">
              <label htmlFor="preset" className="text-[11px] text-slate-400">{t('Preset:')}</label>
              <select
                id="preset"
                value={selectedPresetIdx}
                onChange={(e) => {
                  const idx = Number(e.target.value);
                  setSelectedPresetIdx(idx);
                  const p = boot.presets[idx];
                  if (p) setPresetMask(p.mask);
                }}
                className="h-8 rounded-lg bg-[#0B1220] border border-white/10 px-2.5 text-xs text-slate-100 cursor-pointer"
              >
                {boot.presets.map((p, idx) => (
                  <option key={`${p.bands}-${idx}`} value={idx} className="bg-slate-950">
                    {`\u2066${p.bands}\u2069 — ${t(p.desc)}`}
                  </option>
                ))}
              </select>
            </div>
            <div className="w-36 flex flex-col gap-1">
              <label htmlFor="network-mode" className="text-[11px] text-slate-400">{t('Network mode:')}</label>
              <select
                id="network-mode"
                value={netMode}
                onChange={(e) => setNetMode(e.target.value)}
                className="h-8 rounded-lg bg-[#0B1220] border border-white/10 px-2.5 text-xs text-slate-100 cursor-pointer"
              >
                {boot.network_modes.map((m) => (
                  <option key={m.code} value={m.code} className="bg-slate-950">
                    {m.code} — {t(m.desc)}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              disabled={!connected || busy}
              onClick={() =>
                actions.applyBandPreset(
                  activePreset?.mask ?? presetMask,
                  netMode,
                  activePreset?.nr_bands,
                  activePreset?.bands,
                )
              }
              className="h-8 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white cursor-pointer active:scale-[0.98] transition-colors"
            >
              {t('Apply preset')}
            </button>
          </div>

          {customPresets.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-white/10">
              <span className="text-[11px] text-slate-400 flex items-center gap-1 me-1">
                <Bookmark className="w-3 h-3 text-cyan-400" strokeWidth={1.75} />
                {t('Custom presets')}:
              </span>
              {customPresets.map((cp) => (
                <div
                  key={cp.name}
                  className="inline-flex items-center rounded-md bg-slate-900 border border-white/10 text-[11px] overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => {
                      setSel4g(cp.bands_4g);
                      setSel5g(cp.bands_5g);
                      setNetMode(cp.mode || '00');
                    }}
                    title={cp.summary}
                    className="px-2 py-1 text-slate-200 hover:bg-slate-800 cursor-pointer inline-flex items-center gap-1.5 transition-colors"
                  >
                    <bdi dir="auto">{cp.name}</bdi>
                    <bdi dir="ltr" className="rf-num text-[10px] text-cyan-300">
                      {cp.summary}
                    </bdi>
                  </button>
                  <button
                    type="button"
                    onClick={() => actions.deleteCustomPreset(cp.name)}
                    aria-label={t('Delete')}
                    className="px-1.5 py-1 text-slate-500 hover:text-rose-300 hover:bg-rose-500/10 border-s border-white/10 cursor-pointer transition-colors"
                  >
                    <X className="w-3 h-3" strokeWidth={1.75} />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 pt-1 border-t border-white/10">
            <SwitchRow
              checked={watchdogs.safe_lock ?? true}
              onChange={(v) => actions.setWatchdog('safe_lock', v)}
              label={t('Safe-Lock (auto-revert on dead lock)')}
            />
            <SwitchRow
              checked={watchdogs.auto_reattach}
              onChange={(v) => actions.setWatchdog('auto_reattach', v)}
              label={t('Reconnect to the tower after locking (stops speeds getting stuck)')}
            />
          </div>
        </div>

        {/* Native Scan + Operator Radar + Smart Optimizer v2 + Loaded CA Test */}
        <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Radio className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
              {t('Native Band Scan')}
            </span>
            <button
              type="button"
              disabled={!connected || busy || !caps.native_band_scan}
              onClick={() => actions.runSmartBandOptimizer('balanced')}
              className="h-7 px-3 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/35 border border-emerald-500/40 disabled:opacity-35 text-[11px] font-semibold text-emerald-200 flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" strokeWidth={1.75} />
              {t('Smart Band Optimizer v2')}
            </button>
          </div>

          <div className="grid grid-cols-2 min-[1180px]:grid-cols-4 gap-1.5">
            <button
              type="button"
              disabled={!connected || busy || !caps.native_band_scan}
              onClick={() => actions.runNativeBandScan('4g')}
              className="h-8 px-2 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/35 disabled:opacity-35 text-[11px] font-medium text-sky-200 transition-colors cursor-pointer truncate"
            >
              {t('Native 4G band scan')}
            </button>
            <button
              type="button"
              disabled={!connected || busy || !caps.native_band_scan}
              onClick={() => actions.runNativeBandScan('5g')}
              className="h-8 px-2 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/35 disabled:opacity-35 text-[11px] font-medium text-cyan-200 transition-colors cursor-pointer truncate"
            >
              {t('Native 5G band scan')}
            </button>
            <button
              type="button"
              disabled={!connected || busy || !caps.ca_test}
              onClick={actions.runCaTest}
              title={t('Test real CA and pick the best 4G + 5G')}
              className="h-8 px-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] font-medium text-slate-200 flex items-center justify-center gap-1 transition-colors cursor-pointer"
            >
              <Zap className="w-3.5 h-3.5 text-amber-400 shrink-0" strokeWidth={1.75} />
              <span className="truncate">{t('CA Test')}</span>
            </button>
            <button
              type="button"
              disabled={!connected || busy}
              onClick={actions.reattachWan}
              className="h-8 px-2 rounded-lg bg-teal-600/20 hover:bg-teal-600/35 border border-teal-500/35 disabled:opacity-35 text-[11px] font-medium text-teal-200 flex items-center justify-center gap-1 transition-colors cursor-pointer"
            >
              <Wifi className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
              <span className="truncate">{t('WAN Reattach')}</span>
            </button>
          </div>

          {/* Current Carrier vs Competing Carriers Nearby */}
          {operatorRadar ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div className="rounded-lg bg-[#090C11] border border-cyan-500/25 p-2 space-y-1">
                <div className="text-[10px] font-semibold text-cyan-300">{t('Your Carrier Bands')}</div>
                <div className="flex flex-wrap gap-1 rf-num text-[10px]">
                  {operatorRadar.current_isp.map((item, idx) => (
                    <button
                      key={`cur-${item.band}-${idx}`}
                      type="button"
                      onClick={() => toggleDiscoveredBand(item.band)}
                      className="px-1.5 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/35 text-cyan-100 hover:bg-cyan-500/25 cursor-pointer"
                    >
                      {item.band}
                    </button>
                  ))}
                </div>
              </div>
              <div className="rounded-lg bg-[#090C11] border border-white/10 p-2 space-y-1">
                <div className="text-[10px] font-semibold text-slate-400">{t('Nearby Competing Carriers')}</div>
                <div className="flex flex-wrap gap-1 rf-num text-[10px]">
                  {operatorRadar.other_carriers.slice(0, 8).map((item, idx) => (
                    <span
                      key={`oth-${item.band}-${idx}`}
                      className="px-1.5 py-0.5 rounded bg-slate-900 border border-white/10 text-slate-400"
                    >
                      {item.band}
                      {item.operator ? ` · ${item.operator}` : ''}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            nativeScan && (
              <div className="rounded-lg bg-[#090C11] border border-white/10 p-2 space-y-1">
                {nativeScan.error ? (
                  <div className="text-[11px] text-rose-300">{nativeScan.error}</div>
                ) : (
                  <div className="text-[11px] text-slate-300">{nativeScan.summary}</div>
                )}
              </div>
            )
          )}

          {caTest && (
            <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-1.5 text-[11px] text-emerald-200">
              {caTest.summary}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
