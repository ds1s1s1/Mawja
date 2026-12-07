import { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  Antenna,
  ArrowUpDown,
  Award,
  Bookmark,
  Compass,
  Copy,
  ExternalLink,
  Gamepad2,
  Gauge,
  Globe,
  HelpCircle,
  KeyRound,
  Keyboard,
  Layers,
  Lock,
  Mail,
  Plus,
  Radar,
  RefreshCw,
  Send,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Unlock,
  Volume2,
  VolumeX,
  Wifi,
  X,
  Zap,
} from 'lucide-react';
import type {
  AlignmentData,
  BandItem,
  BenchmarkRow,
  BootstrapData,
  ConnectionState,
  CustomPreset,
  NativeScanResult,
  PingMatrixRow,
  SignalData,
  SimStatusData,
  SmsMessage,
  SpeedData,
  TabKey,
  TaskStatus,
  TowerRow,
  WatchdogsState,
} from '../types';
import { AnimatedSignalBar, SpeedometerGauge } from './SignalMeters';

interface ToggleProps {
  checked: boolean;
  disabled?: boolean;
  onChange: (next: boolean) => void;
  label: string;
  description?: string;
}

function SwitchRow({ checked, disabled, onChange, label, description }: ToggleProps) {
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
          transition={{ type: 'spring', stiffness: 520, damping: 32 }}
          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow ${
            checked ? 'translate-x-[17px]' : 'translate-x-[2px]'
          }`}
        />
      </span>
    </button>
  );
}

function GuardBanner({ message, code }: { message: string; code?: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 border border-amber-500/30 px-2.5 py-1.5 text-[11px] text-amber-200">
      <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-400" />
      <div className="min-w-0 flex-1 space-y-0.5">
        {code && <div className="rf-num text-[10px] font-semibold text-amber-300">{code}</div>}
        <div className="leading-snug">{message}</div>
      </div>
    </div>
  );
}

const TIER_DOT: Record<BandItem['tier'], string> = {
  low: 'bg-emerald-400',
  mid: 'bg-sky-400',
  high: 'bg-amber-400',
  '5g': 'bg-cyan-300',
};

const TIER_ACTIVE: Record<BandItem['tier'], string> = {
  low: 'bg-emerald-500/18 border-emerald-400/80 text-emerald-50',
  mid: 'bg-sky-500/18 border-sky-400/80 text-sky-50',
  high: 'bg-amber-500/18 border-amber-400/80 text-amber-50',
  '5g': 'bg-cyan-500/18 border-cyan-400/80 text-cyan-50',
};

function parseDbValue(s: string): number {
  const m = String(s || '').match(/-?\d+(?:\.\d+)?/);
  return m ? Number(m[0]) : -999;
}

function formatDeltaDb(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return '--';
  if (val > 0) return `+${val} dB`;
  if (val < 0) return `${val} dB`;
  return '0 dB';
}

export interface TabWorkspaceProps {
  activeTab: TabKey;
  onChangeTab: (tab: TabKey) => void;
  boot: BootstrapData;
  customPresets: CustomPreset[];
  connection: ConnectionState;
  signal: SignalData | null;
  task: TaskStatus;
  watchdogs: WatchdogsState;
  nativeScan: NativeScanResult | null;
  caTest: { summary: string; combo: string; n4: number; n5: number } | null;
  towerRows: TowerRow[];
  towerSummary: string;
  speed: SpeedData | null;
  pingMatrix: PingMatrixRow[];
  benchmarkRows: BenchmarkRow[];
  alignment: AlignmentData;
  simStatus: SimStatusData | null;
  smsMessages: SmsMessage[];
  assistantText: string;
  assistantHasAction: boolean;
  telemetryEnabled: boolean;
  actions: {
    applyCustomBands: (b4: number[], b5: number[], mode: string) => void;
    applyBandPreset: (mask: string, mode: string) => void;
    saveCustomPreset: (name: string, b4: number[], b5: number[], mode: string) => void;
    deleteCustomPreset: (name: string) => void;
    runNativeBandScan: (target: '4g' | '5g') => void;
    runCaTest: () => void;
    reattachWan: () => void;
    scanTowers: () => void;
    scanNeighbors: () => void;
    applyCellLock: (pci: string, earfcn: string, enable: boolean) => void;
    runSpeedtest: (serverLabel: string) => void;
    runBufferbloat: (serverLabel: string) => void;
    runPingMatrix: () => void;
    runPingBenchmark: (serverLabel: string) => void;
    runSpeedBenchmark: () => void;
    startGatewayHunter: (targetMs: number, serverLabel: string) => void;
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
    setAntennaMode: (mode: string) => void;
    toggleAlignment: (enable?: boolean, sound?: boolean) => void;
    applyGamingNat: (pcIp: string, enable: boolean) => void;
    applyWindowsDns: (dns1: string | null, dns2: string | null) => void;
    refreshSimStatus: () => void;
    enterPin: (pin: string) => void;
    enterPuk: (puk: string, newPin: string) => void;
    fetchSms: () => void;
    sendSms: (phone: string, body: string) => void;
    runSmartAssistant: (modeType: string) => void;
    executeAdvisorAutofix: () => void;
    setTelemetryEnabled: (enabled: boolean) => void;
    sendDiagnosticReport: () => void;
    copyDiagnosticReport: (openIssues: boolean) => void;
    openRepo: () => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const TABS: Array<{ key: TabKey; labelKey: string; icon: typeof Layers; shortcut: string }> = [
  { key: 'bands', labelKey: 'Bands & CA', icon: Layers, shortcut: '1' },
  { key: 'sector', labelKey: 'Tower scan & cell lock', icon: Radar, shortcut: '2' },
  { key: 'speed', labelKey: 'Speed test', icon: Gauge, shortcut: '3' },
  { key: 'guards', labelKey: 'Guards & antenna', icon: Shield, shortcut: '4' },
  { key: 'gaming', labelKey: 'Gaming, SIM & SMS', icon: Gamepad2, shortcut: '5' },
  { key: 'help', labelKey: 'Help', icon: HelpCircle, shortcut: '6' },
];

type SortField = 'score' | 'rsrp' | 'sinr' | 'pci' | 'ping';

export function TabWorkspace({
  activeTab,
  onChangeTab,
  boot,
  customPresets,
  connection,
  signal,
  task,
  watchdogs,
  nativeScan,
  caTest,
  towerRows,
  towerSummary,
  speed,
  pingMatrix,
  benchmarkRows,
  alignment,
  simStatus,
  smsMessages,
  assistantText,
  assistantHasAction,
  telemetryEnabled,
  actions,
  t,
}: TabWorkspaceProps) {
  const [sel4g, setSel4g] = useState<number[]>([1, 3]);
  const [sel5g, setSel5g] = useState<number[]>([77]);
  const [presetMask, setPresetMask] = useState(boot.presets[0]?.mask ?? 'AUTO');
  const [netMode, setNetMode] = useState(boot.network_modes[0]?.code ?? '00');
  const [savingPreset, setSavingPreset] = useState(false);
  const [customPresetName, setCustomPresetName] = useState('');

  const [sortBy, setSortBy] = useState<SortField>('score');
  const [sortAsc, setSortAsc] = useState(false);
  const [pciInput, setPciInput] = useState('');
  const [earfcnInput, setEarfcnInput] = useState('');

  const [pingServer, setPingServer] = useState(watchdogs.ping_server_label || boot.ping_servers[0]?.label || '');
  const [pingLimit, setPingLimit] = useState<number>(Math.round(watchdogs.ping_limit_ms || 130));
  const [targetPing, setTargetPing] = useState('45');
  const [selectedAntenna, setSelectedAntenna] = useState<string>('external');

  const [pcIp, setPcIp] = useState(boot.local_ip || '192.168.1.100');
  const [dnsIdx, setDnsIdx] = useState(0);
  const [pinInput, setPinInput] = useState('');
  const [pukInput, setPukInput] = useState('');
  const [newPinInput, setNewPinInput] = useState('');
  const [smsTo, setSmsTo] = useState('');
  const [smsBody, setSmsBody] = useState('');

  const connected = connection.connected;
  const caps = connection.capabilities;
  const busy = task.busy;

  const nsaAnchorMissing = sel5g.length > 0 && sel4g.length === 0 && netMode === '00';

  const toggleBand = (list: number[], setList: (v: number[]) => void, num: number) => {
    setList(list.includes(num) ? list.filter((x) => x !== num) : [...list, num].sort((a, b) => a - b));
  };

  const toggleDiscoveredBand = (token: string) => {
    const clean = token.trim().toUpperCase();
    const digits = clean.replace(/\D/g, '');
    const num = Number(digits);
    if (!Number.isInteger(num) || num <= 0) return;
    if (clean.startsWith('N')) {
      toggleBand(sel5g, setSel5g, num);
    } else if (clean.startsWith('B')) {
      toggleBand(sel4g, setSel4g, num);
    }
  };

  const commitCustomPreset = () => {
    const nm = customPresetName.trim();
    if (!nm || (sel4g.length === 0 && sel5g.length === 0)) return;
    actions.saveCustomPreset(nm, sel4g, sel5g, netMode);
    setCustomPresetName('');
    setSavingPreset(false);
  };

  const handleSort = (field: SortField) => {
    if (sortBy === field) {
      setSortAsc((v) => !v);
    } else {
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

  const gradeStyle = (letter?: string) => {
    if (letter === 'A+' || letter === 'A') return 'bg-emerald-500/15 text-emerald-300 border-emerald-400/50';
    if (letter === 'B') return 'bg-sky-500/15 text-sky-300 border-sky-400/45';
    if (letter === 'C') return 'bg-amber-500/15 text-amber-300 border-amber-400/45';
    return 'bg-rose-500/15 text-rose-300 border-rose-400/45';
  };

  return (
    <section className="instrument-card rounded-2xl flex flex-col flex-1 min-h-0 overflow-hidden">
      {/* Animated Tab Bar with Framer Motion layoutId pill */}
      <nav
        className="flex items-center gap-1 p-1.5 bg-[#080D18]/90 border-b border-[#1B2840] overflow-x-auto shrink-0"
        role="tablist"
      >
        {TABS.map(({ key, labelKey, icon: Icon, shortcut }) => {
          const isActive = activeTab === key;
          return (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => onChangeTab(key)}
              title={`${t(labelKey)} (Ctrl+${shortcut})`}
              className={`relative flex-auto flex items-center justify-center gap-1.5 rounded-xl px-2 xl:px-3 py-1.5 xl:py-2 text-[11px] xl:text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
                isActive ? 'text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {isActive && (
                <motion.span
                  layoutId="activeTabPill"
                  transition={{ type: 'spring', stiffness: 430, damping: 32 }}
                  className="absolute inset-0 rounded-xl bg-blue-600 border border-blue-400/40"
                />
              )}
              <Icon className="relative z-10 w-3.5 h-3.5 shrink-0" />
              <span className="relative z-10 truncate">{t(labelKey)}</span>
            </button>
          );
        })}
      </nav>

      {/* Active Workspace */}
      <div className="flex-1 min-h-0 overflow-y-auto p-2.5 xl:p-3">
        <AnimatePresence mode="wait">
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 5 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.14, ease: 'easeOut' }}
            className="min-h-full"
          >
            {/* ==================== TAB 1: BANDS & CA ==================== */}
            {activeTab === 'bands' && (
              <div className="flex flex-col gap-2.5">
                <div className="instrument-well rounded-xl p-3 flex flex-col gap-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-xs font-semibold text-slate-100">
                      {t('Manual band lock: tick the bands you want to combine, then press Lock')}
                    </h2>
                    <div className="flex flex-wrap items-center gap-2.5 text-[11px]">
                      {/* Quiet spectrum tier legend */}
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
                        className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-[11px] text-slate-300 cursor-pointer"
                      >
                        {t('Clear all')}
                      </button>
                    </div>
                  </div>

                  {/* 4G LTE Frequency Band Chip Grid */}
                  <div className="flex flex-col gap-1.5">
                    <span className="rf-num text-[11px] font-semibold text-sky-400">{t('4G (LTE):')}</span>
                    <div className="grid grid-cols-5 sm:grid-cols-10 gap-1.5">
                      {boot.bands_4g.map((b) => {
                        const active = sel4g.includes(b.num);
                        return (
                          <button
                            key={b.num}
                            type="button"
                            onClick={() => toggleBand(sel4g, setSel4g, b.num)}
                            className={`rounded-lg px-2 py-1.5 border text-center transition-all cursor-pointer active:scale-[0.97] ${
                              active
                                ? TIER_ACTIVE[b.tier]
                                : 'bg-[#0B1220] border-[#1B2840] text-slate-300 hover:border-slate-600'
                            }`}
                          >
                            <div className="flex items-center justify-center gap-1 rf-num text-xs font-bold leading-none">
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

                  {/* 5G NR Frequency Band Chip Grid + Action Row */}
                  <div className="flex flex-col gap-2">
                    <span className="rf-num text-[11px] font-semibold text-cyan-300">{t('5G (NR):')}</span>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="grid grid-cols-4 sm:grid-cols-8 gap-1.5 flex-1 min-w-[260px]">
                        {boot.bands_5g.map((b) => {
                          const active = sel5g.includes(b.num);
                          return (
                            <button
                              key={b.num}
                              type="button"
                              onClick={() => toggleBand(sel5g, setSel5g, b.num)}
                              className={`rounded-lg px-2 py-1.5 border text-center transition-all cursor-pointer active:scale-[0.97] ${
                                active
                                  ? TIER_ACTIVE[b.tier]
                                  : 'bg-[#0B1220] border-[#1B2840] text-slate-300 hover:border-slate-600'
                              }`}
                            >
                              <div className="flex items-center justify-center gap-1 rf-num text-xs font-bold leading-none">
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
                              className="p-0.5 text-slate-400 hover:text-slate-200 cursor-pointer"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            disabled={sel4g.length === 0 && sel5g.length === 0}
                            onClick={() => setSavingPreset(true)}
                            className="h-9 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer active:scale-[0.98]"
                          >
                            <Plus className="w-3.5 h-3.5 text-cyan-400" />
                            {t('Save preset')}
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={!connected || busy || (sel4g.length === 0 && sel5g.length === 0)}
                          onClick={() => actions.applyCustomBands(sel4g, sel5g, netMode)}
                          className="h-9 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center gap-1.5 cursor-pointer active:scale-[0.98] transition-colors"
                        >
                          <Lock className="w-3.5 h-3.5" />
                          {t('Lock selected bands')}
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Live EN-DC NSA Anchor Warning Badge */}
                  <AnimatePresence>
                    {nsaAnchorMissing && (
                      <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        exit={{ opacity: 0, height: 0 }}
                        className="overflow-hidden"
                      >
                        <div className="flex items-center gap-2 rounded-lg bg-amber-500/12 border border-amber-500/40 px-3 py-2 text-xs text-amber-200">
                          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                          <span>
                            {t('NSA anchor warning: locking 5G NR without a 4G LTE band in 5G/4G mode can drop service.')}
                          </span>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>

                {/* Bottom Split: Saudi + Custom Presets | Native Band Scan + CA Test */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
                  <div className="lg:col-span-7 instrument-well rounded-xl p-3 flex flex-col gap-2">
                    <div className="flex flex-wrap items-end gap-2">
                      <div className="flex-1 min-w-[190px] flex flex-col gap-1">
                        <label className="text-[11px] text-slate-400">{t('Preset:')}</label>
                        <select
                          value={presetMask}
                          onChange={(e) => setPresetMask(e.target.value)}
                          className="h-8 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2.5 text-xs text-slate-100 cursor-pointer"
                        >
                          {boot.presets.map((p) => (
                            <option key={p.mask} value={p.mask} className="bg-slate-950">
                              {p.bands} — {t(p.desc)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="w-40 flex flex-col gap-1">
                        <label className="text-[11px] text-slate-400">{t('Network mode:')}</label>
                        <select
                          value={netMode}
                          onChange={(e) => setNetMode(e.target.value)}
                          className="h-8 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2.5 text-xs text-slate-100 cursor-pointer"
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
                        onClick={() => actions.applyBandPreset(presetMask, netMode)}
                        className="h-8 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white cursor-pointer active:scale-[0.98]"
                      >
                        {t('Apply preset')}
                      </button>
                    </div>

                    {/* Saved Custom Presets */}
                    {customPresets.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-[#1B2840]/70">
                        <span className="text-[11px] text-slate-400 flex items-center gap-1 me-1">
                          <Bookmark className="w-3 h-3 text-cyan-400" />
                          {t('Custom presets')}:
                        </span>
                        {customPresets.map((cp) => (
                          <div
                            key={cp.name}
                            className="inline-flex items-center rounded-md bg-slate-900 border border-[#1B2840] text-[11px] overflow-hidden"
                          >
                            <button
                              type="button"
                              onClick={() => {
                                setSel4g(cp.bands_4g);
                                setSel5g(cp.bands_5g);
                                setNetMode(cp.mode || '00');
                              }}
                              title={cp.summary}
                              className="px-2 py-1 text-slate-200 hover:bg-slate-800 cursor-pointer inline-flex items-center gap-1.5"
                            >
                              <bdi dir="auto">{cp.name}</bdi>
                              <bdi dir="ltr" className="rf-num text-[10px] text-cyan-300">{cp.summary}</bdi>
                            </button>
                            <button
                              type="button"
                              onClick={() => actions.deleteCustomPreset(cp.name)}
                              aria-label={t('Delete')}
                              className="px-1.5 py-1 text-slate-500 hover:text-rose-300 hover:bg-rose-500/10 border-s border-[#1B2840] cursor-pointer"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 pt-1 border-t border-[#1B2840]/70">
                      <SwitchRow
                        checked={watchdogs.auto_reattach}
                        onChange={(v) => actions.setWatchdog('auto_reattach', v)}
                        label={t('Reconnect to the tower after locking (stops speeds getting stuck)')}
                      />
                      <SwitchRow
                        checked={watchdogs.ca_keepalive}
                        onChange={(v) => actions.setWatchdog('ca_keepalive', v)}
                        label={t('Keep CA carriers active')}
                      />
                    </div>
                  </div>

                  {/* Native Band Scan (TP-Link) + Clickable Discovered Chips + CA Test + WAN Reattach */}
                  <div className="lg:col-span-5 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100">{t('Native Band Scan')}</span>
                      <span className="rf-num text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 border border-[#1B2840]">
                        TP-Link EX
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        disabled={!connected || busy || !caps.native_band_scan}
                        onClick={() => actions.runNativeBandScan('4g')}
                        className="h-8 px-2.5 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/35 disabled:opacity-35 text-xs font-medium text-sky-200 cursor-pointer active:scale-[0.98]"
                      >
                        {t('Native 4G band scan')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected || busy || !caps.native_band_scan}
                        onClick={() => actions.runNativeBandScan('5g')}
                        className="h-8 px-2.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/35 disabled:opacity-35 text-xs font-medium text-cyan-200 cursor-pointer active:scale-[0.98]"
                      >
                        {t('Native 5G band scan')}
                      </button>
                    </div>

                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        disabled={!connected || busy || !caps.ca_test}
                        onClick={actions.runCaTest}
                        title={t('Test real CA and pick the best 4G + 5G')}
                        className="h-8 px-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs font-medium text-slate-200 flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <Zap className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                        <span className="truncate">{t('CA Test')}</span>
                      </button>
                      <button
                        type="button"
                        disabled={!connected || busy}
                        onClick={actions.reattachWan}
                        className="h-8 px-2.5 rounded-lg bg-teal-600/20 hover:bg-teal-600/35 border border-teal-500/35 disabled:opacity-35 text-xs font-medium text-teal-200 flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <Wifi className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">{t('WAN Reattach')}</span>
                      </button>
                    </div>

                    {nativeScan && (
                      <div className="rounded-lg bg-[#060A12] border border-[#1B2840] p-2 space-y-1.5">
                        {nativeScan.error ? (
                          <div className="text-[11px] text-rose-300">{nativeScan.error}</div>
                        ) : nativeScan.bands.length > 0 ? (
                          <>
                            <div className="text-[10px] text-slate-400">
                              {t('Click any discovered band to toggle it in your selection.')}
                            </div>
                            <div className="flex flex-wrap gap-1 rf-num text-[11px]">
                              {nativeScan.bands.map((item, idx) => {
                                const upper = item.band.toUpperCase();
                                const num = Number(upper.replace(/\D/g, ''));
                                const isSel = upper.startsWith('N') ? sel5g.includes(num) : sel4g.includes(num);
                                return (
                                  <button
                                    key={`${item.band}-${idx}`}
                                    type="button"
                                    onClick={() => toggleDiscoveredBand(item.band)}
                                    title={item.operator ? `${item.operator} (${item.plmn || ''})` : ''}
                                    className={`px-2 py-0.5 rounded border transition-colors cursor-pointer ${
                                      isSel
                                        ? 'bg-emerald-500/25 border-emerald-400 text-emerald-100 font-semibold'
                                        : item.current_isp
                                          ? 'bg-cyan-500/12 border-cyan-500/40 text-cyan-200 hover:border-cyan-300'
                                          : 'bg-slate-900 border-[#1B2840] text-slate-400 hover:text-slate-200'
                                    }`}
                                  >
                                    {item.band}
                                    {item.operator ? ` · ${item.operator}` : ''}
                                  </button>
                                );
                              })}
                            </div>
                          </>
                        ) : (
                          <div className="text-[11px] text-amber-300">{nativeScan.summary}</div>
                        )}
                      </div>
                    )}

                    {caTest && (
                      <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-1.5 text-[11px] text-emerald-200">
                        {caTest.summary}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* ==================== TAB 2: TOWER RADAR & CELL LOCK ==================== */}
            {activeTab === 'sector' && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                <div className="lg:col-span-8 instrument-well rounded-xl p-3.5 flex flex-col gap-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-xs font-semibold text-slate-100">{t('Tower Radar')}</h2>
                      <p className="text-[11px] text-slate-400">
                        {towerSummary || t('Click row to fill PCI / EARFCN')}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={!connected || !caps.neighbors}
                        onClick={actions.scanNeighbors}
                        className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs font-medium text-cyan-200 cursor-pointer"
                      >
                        {t('Neighbor Scan (instant)')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected || busy}
                        onClick={actions.scanTowers}
                        className="h-8 px-3.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1.5 cursor-pointer active:scale-[0.98]"
                      >
                        <Radar className="w-3.5 h-3.5" />
                        {t('Scan towers and find uncongested bands')}
                      </button>
                    </div>
                  </div>

                  {/* Sortable Radar Table */}
                  <div className="overflow-x-auto rounded-lg border border-[#1B2840]">
                    <table className="w-full text-[11px] text-start">
                      <thead className="bg-[#0B1220] text-slate-400 border-b border-[#1B2840]">
                        <tr>
                          <th className="py-2 px-2.5 font-medium text-start">{t('Band')}</th>
                          <th className="py-2 px-2 font-medium text-start">
                            <button type="button" onClick={() => handleSort('rsrp')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                              RSRP <ArrowUpDown className="w-2.5 h-2.5" />
                            </button>
                          </th>
                          <th className="py-2 px-2 font-medium text-start w-20">{t('Signal')}</th>
                          <th className="py-2 px-2 font-medium text-start">
                            <button type="button" onClick={() => handleSort('sinr')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                              SINR <ArrowUpDown className="w-2.5 h-2.5" />
                            </button>
                          </th>
                          <th className="py-2 px-2 font-medium text-start">
                            <button type="button" onClick={() => handleSort('pci')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                              PCI <ArrowUpDown className="w-2.5 h-2.5" />
                            </button>
                          </th>
                          <th className="py-2 px-2 font-medium text-start">EARFCN</th>
                          <th className="py-2 px-2 font-medium text-start">
                            <button type="button" onClick={() => handleSort('ping')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                              {t('Ping')} <ArrowUpDown className="w-2.5 h-2.5" />
                            </button>
                          </th>
                          <th className="py-2 px-2.5 font-medium text-start">
                            <button type="button" onClick={() => handleSort('score')} className="inline-flex items-center gap-1 hover:text-slate-100 cursor-pointer">
                              {t('Distance & load')} <ArrowUpDown className="w-2.5 h-2.5" />
                            </button>
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1B2840]/60">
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
                                className={`hover:bg-slate-800/40 cursor-pointer transition-colors ${
                                  isBest ? 'bg-emerald-500/6' : ''
                                }`}
                              >
                                <td className="py-2 px-2.5">
                                  <div className="flex items-center gap-1.5">
                                    <span className="rf-num font-semibold text-slate-100">{row.band}</span>
                                    {isBest && (
                                      <span className="inline-flex items-center gap-0.5 text-[9px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 whitespace-nowrap">
                                        <Award className="w-2.5 h-2.5" />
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

                  {/* Neighbor Cells (Huawei nbrcellinfo / demo) */}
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
                            className="px-2 py-1 rounded-md bg-[#0B1220] border border-[#1B2840] hover:border-sky-400/60 text-slate-300 cursor-pointer"
                          >
                            {nc.band ? `${String(nc.band)} · ` : 'LTE · '}PCI {String(nc.pci ?? '--')} · CH{' '}
                            {String(nc.earfcn ?? nc.arfcn ?? '--')} · <b className="text-sky-300">{String(nc.rsrp ?? '--')}</b>
                          </button>
                        ))}
                        {neighborsNr.slice(0, 6).map((nc, i) => (
                          <span
                            key={`nn-${i}`}
                            className="px-2 py-1 rounded-md bg-[#0B1220] border border-cyan-500/30 text-cyan-200"
                          >
                            {nc.band ? `${String(nc.band)} · ` : 'NR · '}PCI {String(nc.pci ?? '--')} · ARFCN{' '}
                            {String(nc.arfcn ?? nc.earfcn ?? '--')} · <b>{String(nc.rsrp ?? '--')}</b>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* Cell Lock Panel with Honest Firmware Guard Badge */}
                <div className="lg:col-span-4 instrument-well rounded-xl p-3.5 flex flex-col justify-between gap-3">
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

                    <div className="grid grid-cols-2 gap-2">
                      <div className="flex flex-col gap-1">
                        <label className="rf-num text-[11px] text-slate-400">PCI</label>
                        <input
                          type="text"
                          value={pciInput}
                          onChange={(e) => setPciInput(e.target.value)}
                          placeholder="142"
                          dir="ltr"
                          className="rf-num h-9 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2.5 text-xs text-center text-slate-100 focus:outline-none focus:border-cyan-500/70"
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label className="rf-num text-[11px] text-slate-400">EARFCN</label>
                        <input
                          type="text"
                          value={earfcnInput}
                          onChange={(e) => setEarfcnInput(e.target.value)}
                          placeholder="1650"
                          dir="ltr"
                          className="rf-num h-9 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2.5 text-xs text-center text-slate-100 focus:outline-none focus:border-cyan-500/70"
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
                      className="w-full h-8 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs text-slate-200 flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Compass className="w-3.5 h-3.5 text-cyan-400" />
                      {t('Use current cell')}
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-[#1B2840]/80">
                    <button
                      type="button"
                      disabled={!connected || !caps.cell_lock}
                      onClick={() => actions.applyCellLock(pciInput, earfcnInput, true)}
                      className="h-9 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Lock className="w-3.5 h-3.5" />
                      {t('Lock to this cell')}
                    </button>
                    <button
                      type="button"
                      disabled={!connected || !caps.cell_lock}
                      onClick={() => actions.applyCellLock(pciInput, earfcnInput, false)}
                      className="h-9 rounded-xl bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 disabled:cursor-not-allowed text-xs font-semibold text-white flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Unlock className="w-3.5 h-3.5" />
                      {t('Remove cell lock')}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* ==================== TAB 3: SPEED, PING & BUFFERBLOAT LAB ==================== */}
            {activeTab === 'speed' && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                {/* Speedometer + Bufferbloat Grade Card */}
                <div className="lg:col-span-6 instrument-well rounded-xl p-3.5 flex flex-col justify-between gap-3">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-xs font-semibold text-slate-100">{t('Speed, Ping & Bufferbloat')}</h2>
                    {speed?.grade_letter && (
                      <div className={`rf-num text-xs font-bold px-2.5 py-0.5 rounded-md border ${gradeStyle(speed.grade_letter)}`}>
                        {t('Bufferbloat')} {speed.grade_letter}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-col sm:flex-row items-center gap-4 rounded-xl bg-[#060A12] border border-[#1B2840] p-3">
                    <SpeedometerGauge
                      mbps={speed?.mbps ?? 0}
                      progress={speed?.progress ?? 0}
                      running={Boolean(busy && speed && !speed.done)}
                    />
                    <div className="grid grid-cols-2 gap-2 flex-1 w-full rf-num">
                      <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-2">
                        <div className="font-sans text-[10px] text-slate-400">{t('Idle ping')}</div>
                        <div className="text-sm font-bold text-slate-100 mt-0.5">
                          {speed?.idle_ping != null ? `${speed.idle_ping} ms` : '--'}
                        </div>
                      </div>
                      <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-2">
                        <div className="font-sans text-[10px] text-slate-400">{t('Jitter')}</div>
                        <div className="text-sm font-bold text-sky-300 mt-0.5">
                          {speed?.jitter != null ? `${speed.jitter} ms` : '--'}
                        </div>
                      </div>
                      <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-2">
                        <div className="font-sans text-[10px] text-slate-400">{t('Loaded ping')}</div>
                        <div className="text-sm font-bold text-amber-300 mt-0.5">
                          {speed?.loaded_ping != null ? `${speed.loaded_ping} ms` : '--'}
                        </div>
                      </div>
                      <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-2">
                        <div className="font-sans text-[10px] text-slate-400">{t('Delta')}</div>
                        <div className="text-sm font-bold text-emerald-300 mt-0.5">
                          {speed?.delta_ms != null ? `+${speed.delta_ms} ms` : '--'}
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => actions.runSpeedtest(pingServer)}
                      className="h-9 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.98]"
                    >
                      <Gauge className="w-3.5 h-3.5" />
                      {t('Run full speed test')}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => actions.runBufferbloat(pingServer)}
                      className="h-9 rounded-xl bg-teal-600/25 hover:bg-teal-600/40 border border-teal-500/40 disabled:opacity-40 text-xs font-semibold text-teal-100 flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.98]"
                    >
                      <Activity className="w-3.5 h-3.5" />
                      {t('Test ping under load (bufferbloat)')}
                    </button>
                  </div>
                </div>

                {/* Right Column: Multi-Server Gaming Ping Matrix + Ranked Auto-Benchmark Table */}
                <div className="lg:col-span-6 flex flex-col gap-2.5">
                  {/* Gaming Ping Matrix */}
                  <div className="instrument-well rounded-xl p-2.5 flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                        <Globe className="w-3.5 h-3.5 text-cyan-400" />
                        {t('Gaming Ping Matrix')}
                      </span>
                      <button
                        type="button"
                        onClick={actions.runPingMatrix}
                        className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-[11px] text-slate-200 flex items-center gap-1 cursor-pointer"
                      >
                        <RefreshCw className="w-3 h-3" />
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
                        .slice(0, 5)
                        .map((row) => {
                          const ms = row.avg_ms;
                          const color =
                            ms == null ? 'text-slate-500' : ms <= 35 ? 'text-emerald-300' : ms <= 75 ? 'text-amber-300' : 'text-rose-300';
                          const barVal = ms == null ? 0 : Math.max(0.08, Math.min(1, 1 - ms / 140));
                          return (
                            <div
                              key={row.ip}
                              className="grid grid-cols-12 items-center gap-2 rounded-md bg-[#0B1220] border border-[#1B2840]/80 px-2.5 py-1 text-[11px]"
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

                  {/* Preset Auto-Benchmark + Comparison Table */}
                  <div className="instrument-well rounded-xl p-2.5 flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2 min-w-0">
                      <span className="text-xs font-semibold text-amber-300 shrink-0">{t('Preset Benchmark')}</span>
                      <div className="flex items-center gap-1.5 min-w-0 flex-1 justify-end">
                        <select
                          value={pingServer}
                          dir="ltr"
                          onChange={(e) => {
                            setPingServer(e.target.value);
                            actions.setWatchdog('ping_server_label', true, e.target.value);
                          }}
                          className="h-7 min-w-0 flex-1 max-w-[205px] rounded-md bg-[#0B1220] border border-[#1B2840] px-2 text-[11px] text-slate-200 cursor-pointer"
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
                          className="h-7 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-[11px] font-medium text-sky-200 cursor-pointer"
                        >
                          {t('Ping')}
                        </button>
                        <button
                          type="button"
                          disabled={!connected || busy}
                          onClick={actions.runSpeedBenchmark}
                          className="h-7 px-2.5 rounded-md bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 disabled:opacity-35 text-[11px] font-medium text-emerald-200 cursor-pointer"
                        >
                          Mbps
                        </button>
                      </div>
                    </div>

                    {benchmarkRows.length === 0 ? (
                      <div className="text-[11px] text-slate-500 text-center py-2.5">
                        {t('No benchmark runs yet')}
                      </div>
                    ) : (
                      <div className="overflow-x-auto rounded-lg border border-[#1B2840]">
                        <table className="w-full text-[11px] text-start">
                          <thead className="bg-[#0B1220] text-slate-400 border-b border-[#1B2840]">
                            <tr>
                              <th className="py-1 px-2 font-medium text-start">{t('Band')}</th>
                              <th className="py-1 px-2 font-medium text-start">{t('Ping')}</th>
                              <th className="py-1 px-2 font-medium text-start">{t('Jitter')}</th>
                              <th className="py-1 px-2 font-medium text-start">Mbps</th>
                              <th className="py-1 px-2 font-medium text-end" />
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#1B2840]/60 rf-num">
                            {benchmarkRows.slice(0, 4).map((br, idx) => (
                              <tr key={br.bands} className={idx === 0 ? 'bg-emerald-500/6' : ''}>
                                <td className="py-1 px-2 font-semibold text-slate-100">{br.bands}</td>
                                <td className="py-1 px-2 text-sky-300">{br.ping_ms != null ? `${br.ping_ms}ms` : '--'}</td>
                                <td className="py-1 px-2 text-slate-400">{br.jitter_ms != null ? `${br.jitter_ms}ms` : '--'}</td>
                                <td className="py-1 px-2 text-emerald-300">{br.mbps != null ? br.mbps.toFixed(1) : '--'}</td>
                                <td className="py-1 px-2 text-end font-sans">
                                  <button
                                    type="button"
                                    disabled={!connected || busy}
                                    onClick={() => actions.applyBandPreset(br.mask, '00')}
                                    className="px-2 py-0.5 rounded bg-slate-800 hover:bg-blue-600 disabled:opacity-35 text-[10px] text-slate-100 cursor-pointer"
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
            )}

            {/* ==================== TAB 4: GUARDS, ANTENNA & ALIGNMENT ==================== */}
            {activeTab === 'guards' && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                {/* Tactile Watchdog Cards + Ping Guard Slider + Gateway Hunter */}
                <div className="lg:col-span-6 instrument-well rounded-xl p-3.5 flex flex-col justify-between gap-3">
                  <div className="space-y-1.5">
                    <h2 className="text-xs font-semibold text-slate-100 px-1">
                      {t('Guards and gateway hunter')}
                    </h2>
                    <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] divide-y divide-[#1B2840]/70">
                      <SwitchRow
                        checked={watchdogs.ca_keepalive}
                        onChange={(v) => actions.setWatchdog('ca_keepalive', v)}
                        label={t('Keep CA carriers active')}
                      />
                      <SwitchRow
                        checked={watchdogs.band_guard}
                        onChange={(v) => actions.setWatchdog('band_guard', v)}
                        label={t('Band guard: put the lock back if the router changes it')}
                      />
                      <SwitchRow
                        checked={watchdogs.guard_5g}
                        onChange={(v) => actions.setWatchdog('guard_5g', v)}
                        label={t('5G guard: wake 5G back up if it drops while gaming')}
                      />
                      <div className="pb-2">
                        <SwitchRow
                          checked={watchdogs.ping_guard}
                          onChange={(v) => actions.setWatchdog('ping_guard', v, pingLimit)}
                          label={t('Ping guard: reconnect when ping goes above (ms):')}
                        />
                        <div className="flex items-center gap-3 px-3 pt-1">
                          <span className="text-[10px] text-slate-400 whitespace-nowrap">{t('Threshold')}</span>
                          <input
                            type="range"
                            min={40}
                            max={300}
                            step={5}
                            value={pingLimit}
                            onChange={(e) => setPingLimit(Number(e.target.value))}
                            onMouseUp={() => actions.setWatchdog('ping_limit_ms', true, pingLimit)}
                            onTouchEnd={() => actions.setWatchdog('ping_limit_ms', true, pingLimit)}
                            className="mawja-slider flex-1"
                          />
                          <span className="rf-num text-xs font-semibold text-sky-300 w-14 text-end">
                            {pingLimit} ms
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Gateway Hunter */}
                  <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-3 flex flex-wrap items-center gap-2">
                    <div className="w-full text-xs font-medium text-amber-300">
                      {t('Gateway hunter: reconnect until you get the ping you want')}
                    </div>
                    <span className="text-[11px] text-slate-400">{t('Target ping below (ms):')}</span>
                    <input
                      type="number"
                      min={10}
                      max={500}
                      value={targetPing}
                      onChange={(e) => setTargetPing(e.target.value)}
                      dir="ltr"
                      className="rf-num h-8 w-16 rounded-lg bg-[#060A12] border border-[#1B2840] px-2 text-xs text-center text-slate-100"
                    />
                    <button
                      type="button"
                      disabled={!connected || busy}
                      onClick={() => actions.startGatewayHunter(Number(targetPing) || 45, pingServer)}
                      className="ms-auto h-8 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white cursor-pointer active:scale-[0.98]"
                    >
                      {t('Start hunting')}
                    </button>
                  </div>
                </div>

                {/* Antenna Mode Cards + Pro Alignment Studio (Peak-Hold + Delta vs Start) */}
                <div className="lg:col-span-6 instrument-well rounded-xl p-3.5 flex flex-col justify-between gap-3">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                        <Antenna className="w-3.5 h-3.5 text-emerald-400" />
                        {t('Antenna port')}
                      </h2>
                      <button
                        type="button"
                        disabled={!connected || !caps.antenna_modes.includes(selectedAntenna)}
                        onClick={() => actions.setAntennaMode(selectedAntenna)}
                        className="h-7 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-[11px] font-semibold text-white cursor-pointer"
                      >
                        {t('Apply antenna')}
                      </button>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                      {boot.antenna_modes.map((am) => {
                        const supported = !connected || caps.antenna_modes.includes(am.key);
                        const chosen = selectedAntenna === am.key;
                        return (
                          <button
                            key={am.key}
                            type="button"
                            disabled={!supported}
                            onClick={() => setSelectedAntenna(am.key)}
                            className={`rounded-lg p-2.5 border text-start transition-all cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed ${
                              chosen && supported
                                ? 'bg-cyan-500/15 border-cyan-400 text-cyan-50'
                                : 'bg-[#0B1220] border-[#1B2840] text-slate-300 hover:border-slate-600'
                            }`}
                          >
                            <div className="rf-num text-xs font-semibold">{am.name}</div>
                            <div className="text-[10px] text-slate-400 truncate mt-0.5">{t(am.desc)}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Pro Antenna Alignment Studio */}
                  <div className="rounded-xl bg-[#060A12] border border-[#1B2840] p-3.5 flex flex-col gap-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-emerald-300">
                        {t('Pro Alignment Studio')}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => actions.setWatchdog('alignment_sound', !watchdogs.alignment_sound)}
                          className={`h-7 px-2.5 rounded-lg border text-[11px] flex items-center gap-1 cursor-pointer ${
                            watchdogs.alignment_sound
                              ? 'bg-emerald-500/12 border-emerald-500/40 text-emerald-300'
                              : 'bg-slate-900 border-[#1B2840] text-slate-400'
                          }`}
                        >
                          {watchdogs.alignment_sound ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                          {t('Sound')}
                        </button>
                        <button
                          type="button"
                          disabled={!connected}
                          onClick={() => actions.toggleAlignment(!alignment.active, watchdogs.alignment_sound)}
                          className={`h-7 px-3 rounded-lg text-[11px] font-semibold text-white cursor-pointer disabled:opacity-35 ${
                            alignment.active ? 'bg-rose-600 hover:bg-rose-500' : 'bg-emerald-600 hover:bg-emerald-500'
                          }`}
                        >
                          {alignment.active ? t('Stop meter') : t('Start live meter')}
                        </button>
                      </div>
                    </div>

                    {/* RSRP Large Meter with Peak-Hold & Delta */}
                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between gap-2">
                        <div className="flex items-baseline gap-2">
                          <span className="rf-num text-xs text-slate-400">RSRP</span>
                          <span className="rf-num text-lg font-bold text-slate-50">
                            {alignment.rsrp_str || signal?.rsrp_str || '--'}
                          </span>
                          {alignment.delta_rsrp != null && (
                            <bdi
                              dir="ltr"
                              className={`rf-num text-[11px] font-semibold px-1.5 py-0.5 rounded ${
                                alignment.delta_rsrp >= 0
                                  ? 'bg-emerald-500/15 text-emerald-300'
                                  : 'bg-rose-500/15 text-rose-300'
                              }`}
                            >
                              {formatDeltaDb(alignment.delta_rsrp)}
                            </bdi>
                          )}
                        </div>
                        <span className="text-[11px] text-emerald-300">
                          {t('Best RSRP')}:{' '}
                          <bdi dir="ltr" className="rf-num font-semibold">
                            {alignment.peak_rsrp != null ? `${alignment.peak_rsrp}dBm` : '--'}
                          </bdi>
                        </span>
                      </div>
                      <AnimatedSignalBar
                        value={alignment.active ? (alignment.norm_rsrp ?? 0) : (signal?.rsrp_4g_norm ?? 0)}
                        peakValue={alignment.peak_rsrp_norm ?? null}
                        accent="emerald"
                        height={12}
                      />
                    </div>

                    {/* SINR Large Meter with Peak-Hold & Delta */}
                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between gap-2">
                        <div className="flex items-baseline gap-2">
                          <span className="rf-num text-xs text-slate-400">SINR</span>
                          <span className="rf-num text-lg font-bold text-slate-50">
                            {alignment.sinr_str || signal?.sinr_str || '--'}
                          </span>
                          {alignment.delta_sinr != null && (
                            <bdi
                              dir="ltr"
                              className={`rf-num text-[11px] font-semibold px-1.5 py-0.5 rounded ${
                                alignment.delta_sinr >= 0
                                  ? 'bg-emerald-500/15 text-emerald-300'
                                  : 'bg-rose-500/15 text-rose-300'
                              }`}
                            >
                              {formatDeltaDb(alignment.delta_sinr)}
                            </bdi>
                          )}
                        </div>
                        <span className="text-[11px] text-amber-300">
                          {t('Best SINR')}:{' '}
                          <bdi dir="ltr" className="rf-num font-semibold">
                            {alignment.peak_sinr != null ? `${alignment.peak_sinr}dB` : '--'}
                          </bdi>
                        </span>
                      </div>
                      <AnimatedSignalBar
                        value={alignment.active ? (alignment.norm_sinr ?? 0) : (signal?.sinr_4g_norm ?? 0)}
                        peakValue={alignment.peak_sinr_norm ?? null}
                        accent="amber"
                        height={12}
                      />
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* ==================== TAB 5: GAMING NAT, SIM & SMS ==================== */}
            {activeTab === 'gaming' && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
                <div className="lg:col-span-6 flex flex-col gap-2">
                  {/* DMZ / UPnP */}
                  <div className="instrument-well rounded-xl p-2.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-xs font-semibold text-slate-100">
                        {t('Open gaming ports and tune Windows networking')}
                      </h2>
                      {connected && !caps.dmz_upnp && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/12 text-amber-300 border border-amber-500/35 shrink-0">
                          {t('Firmware Guard')}
                        </span>
                      )}
                    </div>
                    {connected && !caps.dmz_upnp && caps.dmz_upnp_reason && (
                      <GuardBanner message={t(caps.dmz_upnp_reason)} />
                    )}
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] text-slate-400">{t("Your PC's IP:")}</span>
                      <input
                        type="text"
                        value={pcIp}
                        onChange={(e) => setPcIp(e.target.value)}
                        dir="ltr"
                        className="rf-num h-8 w-32 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2 text-xs text-center text-slate-100"
                      />
                      <button
                        type="button"
                        disabled={!connected || !caps.dmz_upnp}
                        onClick={() => actions.applyGamingNat(pcIp, true)}
                        className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 text-[11px] font-semibold text-white cursor-pointer"
                      >
                        {t('Open ports (DMZ)')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected || !caps.dmz_upnp}
                        onClick={() => actions.applyGamingNat(pcIp, false)}
                        className="h-8 px-2.5 rounded-lg bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 text-[11px] font-semibold text-white cursor-pointer"
                      >
                        {t('Turn off')}
                      </button>
                    </div>
                  </div>

                  {/* Windows DNS & TCP Optimizer with explicit Admin Check */}
                  <div className="instrument-well rounded-xl p-2.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100">{t('DNS & TCP Optimizer')}</span>
                      <span
                        className={`inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border ${
                          boot.is_admin
                            ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/35'
                            : 'bg-amber-500/12 text-amber-300 border-amber-500/35'
                        }`}
                      >
                        {boot.is_admin ? <ShieldCheck className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
                        {boot.is_admin ? t('Administrator') : t('Standard user')}
                      </span>
                    </div>
                    {!boot.is_admin && (
                      <p className="text-[11px] text-amber-200/90 leading-snug">
                        {t('Running without Administrator rights — Windows may ignore netsh DNS changes.')}
                      </p>
                    )}
                    <div className="flex items-center gap-1.5">
                      <select
                        value={dnsIdx}
                        onChange={(e) => setDnsIdx(Number(e.target.value))}
                        className="h-8 flex-1 min-w-0 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2 text-xs text-slate-100 cursor-pointer"
                      >
                        {boot.dns_presets.map((d, idx) => (
                          <option key={idx} value={idx} className="bg-slate-950">
                            {d.dns1 || 'DHCP'} — {t(d.desc)}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => {
                          const p = boot.dns_presets[dnsIdx];
                          actions.applyWindowsDns(p?.dns1 ?? null, p?.dns2 ?? null);
                        }}
                        className="h-8 px-3.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white cursor-pointer shrink-0"
                      >
                        {t('Apply')}
                      </button>
                    </div>
                  </div>

                  {/* SIM Card Status & PIN/PUK */}
                  <div className="instrument-well rounded-xl p-2.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                        <KeyRound className="w-3.5 h-3.5 text-amber-400" />
                        {t('SIM Card Status')}
                        {connected && !caps.sim_pin_write && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 border border-[#1B2840]">
                            {t('Read-only')}
                          </span>
                        )}
                      </span>
                      <button
                        type="button"
                        disabled={!connected}
                        onClick={actions.refreshSimStatus}
                        className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-[11px] text-slate-200 cursor-pointer"
                      >
                        {t('Check')}
                      </button>
                    </div>

                    <div className="text-[11px] font-medium" style={{ color: simStatus?.color || '#94A3B8' }}>
                      {simStatus?.full ? t(simStatus.full) : t('SIM status: — (press Check)')}
                    </div>
                    {simStatus?.simlock && (
                      <div className="text-[11px] text-slate-400">{t(simStatus.simlock.text)}</div>
                    )}
                    {connected && !caps.sim_pin_write && caps.sim_pin_reason && (
                      <GuardBanner message={t(caps.sim_pin_reason)} />
                    )}

                    <div className="flex flex-wrap items-center gap-1.5">
                      <input
                        type="password"
                        value={pinInput}
                        onChange={(e) => setPinInput(e.target.value)}
                        placeholder="PIN"
                        disabled={!caps.sim_pin_write}
                        dir="ltr"
                        className="rf-num h-7 w-16 rounded-md bg-[#0B1220] border border-[#1B2840] px-1.5 text-[11px] text-center text-slate-100 disabled:opacity-35"
                      />
                      <button
                        type="button"
                        disabled={!connected || !caps.sim_pin_write}
                        onClick={() => actions.enterPin(pinInput)}
                        className="h-7 px-2.5 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 text-[11px] font-medium text-white cursor-pointer"
                      >
                        {t('Enter PIN')}
                      </button>
                      <input
                        type="password"
                        value={pukInput}
                        onChange={(e) => setPukInput(e.target.value)}
                        placeholder={t('PUK (8 digits)')}
                        disabled={!caps.sim_pin_write}
                        dir="auto"
                        className="h-7 w-28 flex-1 min-w-[104px] rounded-md bg-[#0B1220] border border-[#1B2840] px-2 text-[11px] text-center text-slate-100 disabled:opacity-35"
                      />
                      <input
                        type="password"
                        value={newPinInput}
                        onChange={(e) => setNewPinInput(e.target.value)}
                        placeholder={t('New PIN:')}
                        disabled={!caps.sim_pin_write}
                        dir="auto"
                        className="h-7 w-24 min-w-[84px] rounded-md bg-[#0B1220] border border-[#1B2840] px-2 text-[11px] text-center text-slate-100 disabled:opacity-35"
                      />
                      <button
                        type="button"
                        disabled={!connected || !caps.sim_pin_write}
                        onClick={() => actions.enterPuk(pukInput, newPinInput)}
                        className="h-7 px-2.5 rounded-md bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 text-[11px] font-medium text-white cursor-pointer"
                      >
                        {t('Unlock with PUK')}
                      </button>
                    </div>
                  </div>
                </div>

                {/* SMS Inbox & Composer */}
                <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col gap-2.5 min-h-[260px]">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      disabled={!connected}
                      onClick={actions.fetchSms}
                      className="h-8 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1.5 cursor-pointer"
                    >
                      <Mail className="w-3.5 h-3.5" />
                      {t('Read SMS')}
                    </button>
                    <input
                      type="text"
                      value={smsTo}
                      onChange={(e) => setSmsTo(e.target.value)}
                      placeholder="900"
                      dir="ltr"
                      disabled={!caps.sms_send}
                      className="rf-num h-8 w-20 rounded-lg bg-[#0B1220] border border-[#1B2840] px-2 text-xs text-center text-slate-100 disabled:opacity-35"
                    />
                    <input
                      type="text"
                      value={smsBody}
                      onChange={(e) => setSmsBody(e.target.value)}
                      placeholder={t('Message...')}
                      disabled={!caps.sms_send}
                      className="h-8 flex-1 min-w-[110px] rounded-lg bg-[#0B1220] border border-[#1B2840] px-2.5 text-xs text-slate-100 disabled:opacity-35"
                    />
                    <button
                      type="button"
                      disabled={!connected || !caps.sms_send || !smsTo.trim() || !smsBody.trim()}
                      onClick={() => {
                        actions.sendSms(smsTo, smsBody);
                        setSmsBody('');
                      }}
                      className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1 cursor-pointer"
                    >
                      <Send className="w-3 h-3 icon-directional" />
                      {t('Send')}
                    </button>
                  </div>

                  <div className="flex-1 overflow-y-auto rounded-lg bg-[#060A12] border border-[#1B2840] p-2.5 space-y-2 max-h-[240px]">
                    {smsMessages.length === 0 ? (
                      <div className="py-12 text-center text-xs text-slate-500">
                        {t('Press Read SMS to load messages.')}
                      </div>
                    ) : (
                      smsMessages.map((m, i) => (
                        <div
                          key={`${m.phone}-${m.date}-${i}`}
                          className="rounded-lg bg-[#0B1220] border border-[#1B2840] px-3 py-2 text-xs"
                        >
                          <div className="flex items-center justify-between text-[11px] mb-1">
                            <bdi className="rf-num font-semibold text-cyan-300">{m.phone}</bdi>
                            <span className="rf-num text-slate-500">{m.date}</span>
                          </div>
                          <p className="text-slate-200 whitespace-pre-wrap leading-relaxed select-text">
                            <bdi>{m.content}</bdi>
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* ==================== TAB 6: HELP, TELEMETRY & DIAGNOSTICS ==================== */}
            {activeTab === 'help' && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                {/* Smart Assistant + Keyboard Shortcuts Card */}
                <div className="lg:col-span-7 flex flex-col gap-3">
                  <div className="instrument-well rounded-xl p-3.5 flex flex-col gap-2.5 flex-1">
                    <h2 className="text-xs font-semibold text-cyan-300 flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5" />
                      {t('Assistant: checks your signal and tells you what to do')}
                    </h2>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        disabled={!connected}
                        onClick={() => actions.runSmartAssistant('auto_diagnose')}
                        className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 text-xs font-semibold text-white cursor-pointer"
                      >
                        {t('Check my connection')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected}
                        onClick={() => actions.runSmartAssistant('slow_speed')}
                        className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs text-slate-200 cursor-pointer"
                      >
                        {t('Slow speed, strong signal')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected}
                        onClick={() => actions.runSmartAssistant('high_ping')}
                        className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] disabled:opacity-35 text-xs text-slate-200 cursor-pointer"
                      >
                        {t('High ping in games')}
                      </button>
                      <button
                        type="button"
                        disabled={!connected || busy || !assistantHasAction}
                        onClick={actions.executeAdvisorAutofix}
                        className="ms-auto h-8 px-3 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-35 text-xs font-semibold text-slate-950 cursor-pointer"
                      >
                        {t('Apply the suggested fix')}
                      </button>
                    </div>

                    <div className="flex-1 rounded-lg bg-[#060A12] border border-[#1B2840] p-3 text-xs text-slate-200 whitespace-pre-wrap leading-relaxed min-h-[115px] select-text">
                      {assistantText ||
                        t(
                          'Welcome to the assistant.\nIf you\'re not sure which band to pick, or you get slow downloads or high ping in games, press "Check my connection" above. It reads the router\'s signal, checks the tower and suggests a fix you can apply with one click.',
                        )}
                    </div>
                  </div>

                  {/* Keyboard Shortcuts Reference Card */}
                  <div className="instrument-well rounded-xl px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3">
                    <span className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
                      <Keyboard className="w-3.5 h-3.5 text-slate-400" />
                      {t('Keyboard shortcuts')}
                    </span>
                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      <span className="flex items-center gap-1.5">
                        <kbd className="kbd-cap">Ctrl+R</kbd>
                        {t('Refresh signal')}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <kbd className="kbd-cap">Ctrl+1..6</kbd>
                        {t('Switch tabs')}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <kbd className="kbd-cap">Ctrl+L</kbd>
                        {t('Toggle log drawer')}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Telemetry & Diagnostics */}
                <div className="lg:col-span-5 instrument-well rounded-xl p-3.5 flex flex-col justify-between gap-2.5">
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-100">{t('Help and feedback')}</span>
                      <span className="rf-num text-[11px] font-semibold text-cyan-300">
                        Mawja v{boot.version}
                      </span>
                    </div>

                    <div className="rounded-lg bg-[#0B1220] border border-[#1B2840] p-2.5 space-y-1">
                      <div className="flex items-center justify-between px-1">
                        <span className="text-[11px] font-medium text-slate-300">
                          {t('Privacy-safe telemetry')}
                        </span>
                        <span
                          className={`text-[10px] px-1.5 py-0.5 rounded border ${
                            boot.telemetry_endpoint_configured
                              ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/35'
                              : 'bg-slate-900 text-slate-400 border-[#1B2840]'
                          }`}
                        >
                          {boot.telemetry_endpoint_configured ? t('Ready') : t('Not configured')}
                        </span>
                      </div>
                      <SwitchRow
                        checked={telemetryEnabled}
                        onChange={actions.setTelemetryEnabled}
                        label={t('Send anonymous crash reports (opt-in)')}
                        description={t('No passwords, cookies, cell IDs, IMEI, IPs, or SMS content are ever sent.')}
                      />
                    </div>

                    <div className="flex flex-col gap-1.5">
                      <button
                        type="button"
                        onClick={actions.sendDiagnosticReport}
                        className="h-8 rounded-lg bg-teal-600/25 hover:bg-teal-600/40 border border-teal-500/40 text-xs font-semibold text-teal-100 flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <Send className="w-3.5 h-3.5 icon-directional" />
                        {t('Send diagnostic report')}
                      </button>
                      <button
                        type="button"
                        onClick={() => actions.copyDiagnosticReport(true)}
                        className="h-8 rounded-lg bg-rose-700/80 hover:bg-rose-600 text-xs font-semibold text-white flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        {t('Copy diagnostics and report a problem')}
                      </button>
                      <button
                        type="button"
                        onClick={actions.openRepo}
                        className="h-8 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-xs text-slate-200 flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        {t('Project page on GitHub')}
                      </button>
                    </div>
                  </div>

                  <p className="text-[11px] text-amber-300/90 text-center leading-snug pt-2 border-t border-[#1B2840]/70">
                    {t('Only tested on Saudi networks. The band presets may not suit other carriers.')}
                  </p>
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
