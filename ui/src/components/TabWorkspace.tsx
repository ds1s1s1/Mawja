import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ChartLine, Gamepad2, Gauge, Globe2, HelpCircle, Layers, Radar, Settings, Shield } from 'lucide-react';
import type {
  AlignmentData,
  AntennaBenchRow,
  BenchmarkRow,
  BootstrapData,
  ConnectionState,
  CustomPreset,
  DesktopOption,
  DesktopOptions,
  DeviceRow,
  DnsBenchRow,
  HistoryData,
  Ipv4Ipv6Result,
  MtuProbeResult,
  NatCgnatResult,
  NativeScanResult,
  OperatorRadarData,
  PingMatrixRow,
  ScheduleItem,
  SignalData,
  SimStatusData,
  SmsMessage,
  SpeedData,
  SshHealthResult,
  TabKey,
  TaskStatus,
  TowerRow,
  UpdateInfo,
  WatchdogsState,
  Wifi5GhzHealth,
} from '../types';
import { BandsTab } from './tabs/BandsTab';
import { GamingSimTab } from './tabs/GamingSimTab';
import { GuardsTab } from './tabs/GuardsTab';
import { HelpProTab } from './tabs/HelpProTab';
import { MonitorTab } from './tabs/MonitorTab';
import { NetworkLabTab } from './tabs/NetworkLabTab';
import { RadarTab } from './tabs/RadarTab';
import { SettingsTab } from './tabs/SettingsTab';
import { SpeedTab } from './tabs/SpeedTab';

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
  operatorRadar: OperatorRadarData | null;
  caTest: { summary: string; combo: string; n4: number; n5: number } | null;
  towerRows: TowerRow[];
  towerSummary: string;
  speed: SpeedData | null;
  pingMatrix: PingMatrixRow[];
  benchmarkRows: BenchmarkRow[];
  antennaBench: AntennaBenchRow[];
  natCgnat: NatCgnatResult | null;
  fullconeEnabled: boolean | null;
  dnsBench: DnsBenchRow[];
  ipv4Ipv6: Ipv4Ipv6Result | null;
  mtuProbe: MtuProbeResult | null;
  wifiHealth: Wifi5GhzHealth | null;
  proSshEnabled: boolean;
  sshHealth: SshHealthResult | null;
  alignment: AlignmentData;
  simStatus: SimStatusData | null;
  smsMessages: SmsMessage[];
  assistantText: string;
  assistantHasAction: boolean;
  telemetryEnabled: boolean;
  schedule: ScheduleItem[];
  desktop: DesktopOptions;
  liveInterval: number;
  update: UpdateInfo | null;
  devices: { rows?: DeviceRow[]; error?: string } | null;
  ussd: { code?: string; reply?: string; error?: string } | null;
  actions: {
    resetBands: () => void;
    restoreLastLock: () => void;
    loadHistory: (hours: number) => Promise<HistoryData | null>;
    exportHistory: () => void;
    clearHistory: () => Promise<HistoryData | null>;
    setQuota: (gigabytes: string, resetDay: string) => Promise<boolean>;
    setDesktopOption: (name: DesktopOption, enabled: boolean) => void;
    setLiveInterval: (seconds: number) => void;
    saveSchedule: (items: Array<Partial<ScheduleItem>>) => void;
    openMiniWindow: () => void;
    openDataFolder: () => void;
    exportBackup: () => void;
    importBackup: () => void;
    checkUpdate: () => void;
    openRelease: () => void;
    listDevices: () => void;
    sendUssd: (code: string) => void;
    deleteSms: (id: string) => void;
    markSmsRead: (id: string) => void;
    applyCustomBands: (b4: number[], b5: number[], mode: string) => void;
    applyBandPreset: (mask: string, mode: string, nr?: number[], label?: string) => void;
    saveCustomPreset: (name: string, b4: number[], b5: number[], mode: string) => void;
    deleteCustomPreset: (name: string) => void;
    runNativeBandScan: (target: '4g' | '5g') => void;
    runSmartBandOptimizer: (profile: string) => void;
    runCaTest: () => void;
    reattachWan: () => void;
    scanTowers: () => void;
    scanNeighbors: () => void;
    applyCellLock: (pci: string, earfcn: string, enable: boolean) => void;
    runSpeedtest: (serverLabel: string) => void;
    runBufferbloat: (serverLabel: string) => void;
    runPingMatrix: () => void;
    runPingBenchmark: (serverLabel: string) => void;
    runSpeedBenchmark: (profile: string, serverLabel: string) => void;
    startGatewayHunter: (targetMs: number, serverLabel: string) => void;
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
    setAntennaMode: (mode: string) => void;
    runAntennaBenchmark: (profile: string) => void;
    toggleAlignment: (enable?: boolean, sound?: boolean) => void;
    detectNatCgnat: () => void;
    setFullconeNat: (enable: boolean) => void;
    applyGamingNat: (pcIp: string, enable: boolean) => void;
    applyWindowsDns: (dns1: string | null, dns2: string | null) => void;
    runDnsBenchmark: () => void;
    runIpv4VsIpv6: () => void;
    runMtuProbe: (host?: string) => void;
    getWifi5ghzHealth: () => void;
    setWifi5ghzSettings: (ofdma?: boolean, bandwidth?: string, channel?: string) => void;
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
    setProSshEnabled: (enabled: boolean) => void;
    runSshHardwareHealth: (host?: string, username?: string, password?: string, port?: number) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const TABS: Array<{ key: TabKey; labelKey: string; icon: typeof Layers; shortcut: string }> = [
  { key: 'bands', labelKey: 'Bands & CA', icon: Layers, shortcut: '1' },
  { key: 'sector', labelKey: 'Tower scan & cell lock', icon: Radar, shortcut: '2' },
  { key: 'speed', labelKey: 'Speed test', icon: Gauge, shortcut: '3' },
  { key: 'netlab', labelKey: 'Network & Wi-Fi', icon: Globe2, shortcut: '4' },
  { key: 'guards', labelKey: 'Guards & antenna', icon: Shield, shortcut: '5' },
  { key: 'gaming', labelKey: 'Gaming, SIM & SMS', icon: Gamepad2, shortcut: '6' },
  { key: 'monitor', labelKey: 'Monitor', icon: ChartLine, shortcut: '7' },
  { key: 'settings', labelKey: 'Settings', icon: Settings, shortcut: '8' },
  { key: 'help', labelKey: 'Help', icon: HelpCircle, shortcut: '9' },
];

export function TabWorkspace(props: TabWorkspaceProps) {
  const { activeTab, onChangeTab, boot, watchdogs, t } = props;
  const [sel4g, setSel4g] = useState<number[]>([3]);
  const [sel5g, setSel5g] = useState<number[]>([77, 78]);
  const [presetMask, setPresetMask] = useState(boot.presets[0]?.mask ?? '4');
  const [netMode, setNetMode] = useState(boot.network_modes[0]?.code ?? '00');
  const [pingServer, setPingServer] = useState(watchdogs.ping_server_label || boot.ping_servers[0]?.label || '');

  return (
    <section className="instrument-card rounded-2xl flex flex-col flex-1 min-h-0 overflow-hidden short:basis-auto short:shrink-0 short:overflow-visible">
      <nav
        className="flex items-center gap-1 p-1.5 bg-[#090C11] border-b border-white/10 overflow-x-auto max-lg:flex-wrap shrink-0"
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
              className={`relative flex-auto flex items-center justify-center gap-1.5 rounded-xl px-2 xl:px-2.5 py-1.5 text-[11px] xl:text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
                isActive ? 'text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {isActive && (
                <motion.span
                  layoutId="activeTabPill"
                  transition={{ type: 'spring', bounce: 0, duration: 0.24 }}
                  className="absolute inset-0 rounded-xl bg-blue-600 border border-blue-400/40"
                />
              )}
              <Icon className="relative z-10 w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
              {key === 'settings' && props.update?.newer && (
                <span className="absolute top-1 end-1 w-1.5 h-1.5 rounded-full bg-emerald-400" title={t('Version {version} is out', { version: props.update.latest ?? '' })} />
              )}
              <span className="relative z-10 truncate">{t(labelKey)}</span>
            </button>
          );
        })}
      </nav>

      <div className="flex-1 min-h-0 overflow-y-auto short:overflow-visible p-2.5 xl:p-3">
        <AnimatePresence mode="wait">
          <motion.div
            key={activeTab}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.12 }}
            className="min-h-full"
          >
            {activeTab === 'bands' && (
              <BandsTab
                boot={boot}
                customPresets={props.customPresets}
                connection={props.connection}
                task={props.task}
                watchdogs={watchdogs}
                nativeScan={props.nativeScan}
                operatorRadar={props.operatorRadar}
                caTest={props.caTest}
                sel4g={sel4g}
                setSel4g={setSel4g}
                sel5g={sel5g}
                setSel5g={setSel5g}
                presetMask={presetMask}
                setPresetMask={setPresetMask}
                netMode={netMode}
                setNetMode={setNetMode}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'sector' && (
              <RadarTab
                connection={props.connection}
                signal={props.signal}
                task={props.task}
                towerRows={props.towerRows}
                towerSummary={props.towerSummary}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'speed' && (
              <SpeedTab
                boot={boot}
                connection={props.connection}
                task={props.task}
                speed={props.speed}
                pingMatrix={props.pingMatrix}
                benchmarkRows={props.benchmarkRows}
                pingServer={pingServer}
                setPingServer={setPingServer}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'netlab' && (
              <NetworkLabTab
                connection={props.connection}
                task={props.task}
                dnsBench={props.dnsBench}
                ipv4Ipv6={props.ipv4Ipv6}
                mtuProbe={props.mtuProbe}
                wifiHealth={props.wifiHealth}
                devices={props.devices}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'guards' && (
              <GuardsTab
                boot={boot}
                connection={props.connection}
                signal={props.signal}
                task={props.task}
                watchdogs={watchdogs}
                alignment={props.alignment}
                antennaBench={props.antennaBench}
                pingServer={pingServer}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'gaming' && (
              <GamingSimTab
                boot={boot}
                connection={props.connection}
                natCgnat={props.natCgnat}
                fullconeEnabled={props.fullconeEnabled}
                simStatus={props.simStatus}
                smsMessages={props.smsMessages}
                autoPin={watchdogs.auto_pin}
                ussd={props.ussd}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'monitor' && <MonitorTab connection={props.connection} actions={props.actions} t={t} />}
            {activeTab === 'settings' && (
              <SettingsTab
                boot={boot}
                desktop={props.desktop}
                schedule={props.schedule}
                liveInterval={props.liveInterval}
                update={props.update}
                sel4g={sel4g}
                sel5g={sel5g}
                netMode={netMode}
                actions={props.actions}
                t={t}
              />
            )}
            {activeTab === 'help' && (
              <HelpProTab
                boot={boot}
                connection={props.connection}
                task={props.task}
                assistantText={props.assistantText}
                assistantHasAction={props.assistantHasAction}
                telemetryEnabled={props.telemetryEnabled}
                proSshEnabled={props.proSshEnabled}
                sshHealth={props.sshHealth}
                actions={props.actions}
                t={t}
              />
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
