import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MotionConfig } from 'framer-motion';
import { getApi, waitForPyWebView } from './api';
import { HeaderBar } from './components/HeaderBar';
import { LogDrawer, ToastStack } from './components/LogDrawer';
import { TabWorkspace } from './components/TabWorkspace';
import { TelemetryHero } from './components/TelemetryHero';
import { createTranslator } from './i18nExtra';
import type {
  AlignmentData,
  AntennaBenchRow,
  BenchmarkRow,
  BootstrapData,
  ConnectionState,
  CustomPreset,
  DesktopOptions,
  DeviceRow,
  DnsBenchRow,
  HistorySample,
  Ipv4Ipv6Result,
  LangCode,
  LogEntry,
  MtuProbeResult,
  NatCgnatResult,
  NativeScanResult,
  NeighborCell,
  OperatorRadarData,
  PingMatrixRow,
  ProfileEntry,
  ScheduleItem,
  SignalData,
  SimStatusData,
  SmsMessage,
  SpeedData,
  SshHealthResult,
  TabKey,
  TaskStatus,
  ToastItem,
  TowerRow,
  UpdateInfo,
  WatchdogsState,
  Wifi5GhzHealth,
} from './types';

const MAX_LOG_LINES = 500;
const MAX_HISTORY_SAMPLES = 60;
const TAB_ORDER: TabKey[] = ['bands', 'sector', 'speed', 'netlab', 'guards', 'gaming', 'monitor', 'settings', 'help'];

export function App() {
  const [boot, setBoot] = useState<BootstrapData | null>(null);
  const [demoMode, setDemoMode] = useState(false);
  const [bridgeMissing, setBridgeMissing] = useState(false);

  const [lang, setLang] = useState<LangCode>('en');
  const [profiles, setProfiles] = useState<Record<string, ProfileEntry>>({});
  const [activeProfile, setActiveProfile] = useState('');
  const [customPresets, setCustomPresets] = useState<CustomPreset[]>([]);
  const [model, setModel] = useState('TP-Link Archer NX600 (5G)');
  const [ip, setIp] = useState('192.168.1.1');
  const [password, setPassword] = useState('');

  const [connection, setConnection] = useState<ConnectionState>({
    connected: false,
    status: 'disconnected',
    engine: null,
    model: null,
    ip: '192.168.1.1',
    capabilities: {
      cell_lock: false,
      cell_lock_code: '',
      cell_lock_reason: '',
      dmz_upnp: false,
      dmz_upnp_reason: '',
      sim_pin_write: false,
      sim_pin_reason: '',
      native_band_scan: false,
      ca_test: false,
      antenna_modes: ['auto', 'internal', 'external', 'mix'],
      sms_send: false,
      neighbors: false,
    },
  });
  const [signal, setSignal] = useState<SignalData | null>(null);
  const [history, setHistory] = useState<HistorySample[]>([]);
  const [task, setTask] = useState<TaskStatus>({ busy: false, label: '', progress: null });
  const [watchdogs, setWatchdogs] = useState<WatchdogsState>({
    auto_reattach: true,
    ca_keepalive: true,
    band_guard: true,
    ping_guard: false,
    guard_5g: false,
    auto_pin: false,
    ping_limit_ms: 130,
    ping_server_label: '',
    alignment_active: false,
    alignment_sound: true,
  });

  const [activeTab, setActiveTab] = useState<TabKey>('bands');
  const [logOpen, setLogOpen] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastSeq = useRef(0);
  const lastPingRef = useRef<number | null>(null);

  const [nativeScan, setNativeScan] = useState<NativeScanResult | null>(null);
  const [operatorRadar, setOperatorRadar] = useState<OperatorRadarData | null>(null);
  const [caTest, setCaTest] = useState<{ summary: string; combo: string; n4: number; n5: number } | null>(null);
  const [towerRows, setTowerRows] = useState<TowerRow[]>([]);
  const [towerSummary, setTowerSummary] = useState('');
  const [speed, setSpeed] = useState<SpeedData | null>(null);
  const [pingMatrix, setPingMatrix] = useState<PingMatrixRow[]>([]);
  const [benchmarkRows, setBenchmarkRows] = useState<BenchmarkRow[]>([]);
  const [antennaBench, setAntennaBench] = useState<AntennaBenchRow[]>([]);
  const [natCgnat, setNatCgnat] = useState<NatCgnatResult | null>(null);
  const [fullconeEnabled, setFullconeEnabled] = useState<boolean | null>(null);
  const [dnsBench, setDnsBench] = useState<DnsBenchRow[]>([]);
  const [ipv4Ipv6, setIpv4Ipv6] = useState<Ipv4Ipv6Result | null>(null);
  const [mtuProbe, setMtuProbe] = useState<MtuProbeResult | null>(null);
  const [wifiHealth, setWifiHealth] = useState<Wifi5GhzHealth | null>(null);
  const [proSshEnabled, setProSshEnabled] = useState(false);
  const [sshHealth, setSshHealth] = useState<SshHealthResult | null>(null);
  const [alignment, setAlignment] = useState<AlignmentData>({ active: false });
  const [simStatus, setSimStatus] = useState<SimStatusData | null>(null);
  const [smsMessages, setSmsMessages] = useState<SmsMessage[]>([]);
  const [assistantText, setAssistantText] = useState('');
  const [assistantHasAction, setAssistantHasAction] = useState(false);
  const [telemetryEnabled, setTelemetryEnabled] = useState(false);
  const [schedule, setSchedule] = useState<ScheduleItem[]>([]);
  const [desktop, setDesktop] = useState<DesktopOptions | null>(null);
  const [liveInterval, setLiveInterval] = useState(5);
  const [update, setUpdate] = useState<UpdateInfo | null>(null);
  const [devices, setDevices] = useState<{ rows?: DeviceRow[]; error?: string } | null>(null);
  const [ussd, setUssd] = useState<{ code?: string; reply?: string; error?: string } | null>(null);

  const pushToast = useCallback((message: string, level: ToastItem['level'] = 'info') => {
    toastSeq.current += 1;
    const id = toastSeq.current;
    const ts = new Date().toTimeString().slice(0, 8);
    setToasts((prev) => [...prev.slice(-3), { id, message, level, ts }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const appendHistoryFromSignal = useCallback((s: SignalData) => {
    const rxNum = s.rx_speed != null && s.rx_speed !== '' ? Number(s.rx_speed) : NaN;
    const rxMbps = Number.isFinite(rxNum) ? Math.round((rxNum / 1_000_000) * 100) / 100 : null;
    const ping = typeof s.ping_ms === 'number' ? s.ping_ms : lastPingRef.current;
    const sample: HistorySample = {
      ts: s.ts || new Date().toTimeString().slice(0, 8),
      sinr4g: s.sinr_4g_num,
      sinr5g: s.nr_active ? s.sinr_5g_num : null,
      pingMs: ping,
      rxMbps,
    };
    setHistory((prev) => [...prev.slice(-(MAX_HISTORY_SAMPLES - 1)), sample]);
  }, []);

  // Instant RTL/LTR direction switch with zero restart
  useEffect(() => {
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.documentElement.lang = lang;
    document.title = lang === 'ar' ? `موجة — Mawja ${boot?.version ?? ''}`.trim() : `Mawja ${boot?.version ?? ''}`.trim();
  }, [lang, boot?.version]);

  // Global keyboard shortcuts: Ctrl+R (refresh), Ctrl+1..9 (tabs), Ctrl+L (log drawer)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.altKey || e.metaKey) return;
      const key = e.key.toLowerCase();
      if (key === 'r') {
        e.preventDefault();
        if (connection.connected) {
          void getApi()?.refresh_signal();
        }
      } else if (key === 'l') {
        e.preventDefault();
        setLogOpen((v) => !v);
      } else if (key >= '1' && key <= '9') {
        const idx = Number(key) - 1;
        if (TAB_ORDER[idx]) {
          e.preventDefault();
          setActiveTab(TAB_ORDER[idx]);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [connection.connected]);

  // Global push handler invoked by Python's window.evaluate_js
  useEffect(() => {
    window.__mawjaDispatch = (eventName: string, payload: unknown) => {
      switch (eventName) {
        case 'log': {
          const entry = payload as LogEntry;
          setLogs((prev) => {
            const next = [...prev, entry];
            return next.length > MAX_LOG_LINES ? next.slice(next.length - MAX_LOG_LINES) : next;
          });
          break;
        }
        case 'connection': {
          const st = payload as ConnectionState;
          setConnection(st);
          if (st.connected && st.ip) setIp(st.ip);
          if (!st.connected) {
            setDevices(null);
            setUssd(null);
            setSmsMessages([]);
            setSimStatus(null);
          }
          break;
        }
        case 'signal': {
          const s = payload as SignalData | null;
          setSignal(s);
          if (s) {
            appendHistoryFromSignal(s);
          } else {
            setHistory([]);
          }
          break;
        }
        case 'neighbors': {
          const nbr = payload as { lte: NeighborCell[]; nr: NeighborCell[] };
          setSignal((prev) => (prev ? { ...prev, neighbors: nbr } : prev));
          break;
        }
        case 'task_status':
          setTask(payload as TaskStatus);
          break;
        case 'toast': {
          const item = payload as { message: string; level?: ToastItem['level'] };
          pushToast(item.message, item.level ?? 'info');
          break;
        }
        case 'profiles': {
          const p = payload as { profiles: Record<string, ProfileEntry>; active_profile: string };
          setProfiles(p.profiles);
          setActiveProfile(p.active_profile);
          break;
        }
        case 'watchdogs':
          setWatchdogs((prev) => ({ ...prev, ...(payload as Partial<WatchdogsState>) }));
          break;
        case 'native_scan':
          setNativeScan(payload as NativeScanResult);
          break;
        case 'operator_radar':
          setOperatorRadar(payload as OperatorRadarData);
          break;
        case 'antenna_bench': {
          const ab = payload as { rows: AntennaBenchRow[] };
          setAntennaBench(ab.rows || []);
          break;
        }
        case 'nat_cgnat':
          setNatCgnat(payload as NatCgnatResult);
          break;
        case 'dns_bench': {
          const db = payload as { rows: DnsBenchRow[] };
          setDnsBench(db.rows || []);
          break;
        }
        case 'ipv4_ipv6':
          setIpv4Ipv6(payload as Ipv4Ipv6Result);
          break;
        case 'mtu_probe':
          setMtuProbe(payload as MtuProbeResult);
          break;
        case 'wifi_5ghz':
          setWifiHealth(payload as Wifi5GhzHealth);
          break;
        case 'ssh_health':
          setSshHealth(payload as SshHealthResult);
          break;
        case 'ca_test':
          setCaTest(payload as { summary: string; combo: string; n4: number; n5: number });
          break;
        case 'tower_scan': {
          const d = payload as { rows: TowerRow[]; summary?: string };
          setTowerRows(d.rows || []);
          if (d.summary) setTowerSummary(d.summary);
          break;
        }
        case 'speed': {
          const sp = payload as SpeedData;
          // Upload and result events only carry what changed
          setSpeed((prev) => (prev && !prev.done ? { ...prev, phase: undefined, ...sp } : sp));
          if (typeof sp.idle_ping === 'number') {
            lastPingRef.current = sp.idle_ping;
          }
          break;
        }
        case 'ping_matrix': {
          const pm = payload as { rows: PingMatrixRow[] };
          setPingMatrix(pm.rows || []);
          const firstValid = pm.rows?.find((r) => typeof r.avg_ms === 'number');
          if (firstValid?.avg_ms != null) lastPingRef.current = firstValid.avg_ms;
          break;
        }
        case 'benchmark': {
          const bm = payload as { rows: BenchmarkRow[] };
          setBenchmarkRows(bm.rows || []);
          break;
        }
        case 'alignment':
          setAlignment(payload as AlignmentData);
          break;
        case 'sim_status':
          setSimStatus(payload as SimStatusData);
          break;
        case 'sms_list': {
          const d = payload as { messages?: SmsMessage[]; error?: string };
          if (d.messages) setSmsMessages(d.messages);
          else if (d.error) pushToast(d.error, 'error');
          break;
        }
        case 'devices':
          setDevices(payload as { rows?: DeviceRow[]; error?: string });
          break;
        case 'ussd':
          setUssd(payload as { code?: string; reply?: string; error?: string });
          break;
        case 'update':
          setUpdate(payload as UpdateInfo);
          break;
        case 'assistant': {
          const d = payload as { text: string; has_action: boolean };
          setAssistantText(d.text || '');
          setAssistantHasAction(Boolean(d.has_action));
          break;
        }
      }
    };
    return () => {
      delete window.__mawjaDispatch;
    };
  }, [appendHistoryFromSignal, pushToast]);

  const applyBootstrap = useCallback(
    (d: BootstrapData) => {
      setBoot(d);
      setLang(d.language);
      setProfiles(d.profiles);
      setCustomPresets(d.custom_presets || []);
      const firstProfName = d.active_profile || Object.keys(d.profiles)[0] || '';
      setActiveProfile(firstProfName);
      const prof = d.profiles[firstProfName];
      if (prof) {
        if (prof.model && d.models[prof.model]) setModel(prof.model);
        if (prof.ip) setIp(prof.ip);
        setPassword(prof.password || '');
      }
      setConnection(d.connection);
      setSignal(d.signal);
      if (d.signal) appendHistoryFromSignal(d.signal);
      setTask(d.task);
      setWatchdogs(d.watchdogs);
      setLogs(d.logs || []);
      setTelemetryEnabled(Boolean(d.settings?.telemetry_enabled));
      setProSshEnabled(Boolean(d.settings?.pro_ssh_enabled));
      setSchedule(d.schedule);
      setDesktop(d.desktop);
      setLiveInterval(d.live_interval);
    },
    [appendHistoryFromSignal],
  );

  // Bootstrap from pywebview (or dev-only mock harness)
  useEffect(() => {
    let active = true;
    waitForPyWebView().then(async ({ api, demo }) => {
      if (!active) return;
      if (!api) {
        setBridgeMissing(true);
        return;
      }
      setDemoMode(demo);
      const res = await api.get_bootstrap();
      if (!active || !res.ok || !res.data) {
        setBridgeMissing(true);
        return;
      }
      applyBootstrap(res.data);
      if (res.data.desktop.check_updates) void api.check_update();
    });
    return () => {
      active = false;
    };
  }, [applyBootstrap]);

  const t = useMemo(
    () => createTranslator(lang, boot?.translations ?? { en: {}, ar: {}, es: {} }),
    [lang, boot?.translations],
  );

  const callApi = useCallback(
    async <T,>(
      fn: (api: NonNullable<ReturnType<typeof getApi>>) => Promise<{ ok: boolean; data: T | null; error: string | null }>,
    ) => {
      const api = getApi();
      if (!api) return null;
      try {
        const res = await fn(api);
        if (!res.ok && res.error) {
          pushToast(res.error, 'error');
        }
        return res;
      } catch (e) {
        pushToast(String(e), 'error');
        return null;
      }
    },
    [pushToast],
  );

  const loadHistory = useCallback(
    async (hours: number) => (await callApi((api) => api.get_history(hours)))?.data ?? null,
    [callApi],
  );

  const handleSelectProfile = (name: string) => {
    setActiveProfile(name);
    const p = profiles[name];
    if (!p) return;
    if (p.model && boot?.models[p.model]) setModel(p.model);
    if (p.ip) setIp(p.ip);
    setPassword(p.password || '');
  };

  const handleChangeModel = (nextModel: string) => {
    setModel(nextModel);
    const defIp = boot?.models[nextModel]?.default_ip;
    if (defIp) setIp(defIp);
  };

  const handleChangeLang = async (next: LangCode) => {
    setLang(next);
    await callApi((api) => api.set_language(next));
  };

  const copyText = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      pushToast(t('Copied to clipboard'), 'success');
    } catch {
      // Fallback handled in Python copy_diagnostic_report via clip.exe
    }
  };

  if (bridgeMissing) {
    return (
      <div className="h-full flex items-center justify-center bg-[#060A12] p-6">
        <div className="instrument-card rounded-2xl p-6 max-w-md text-center space-y-2">
          <h1 className="text-lg font-semibold text-cyan-300">Mawja</h1>
          <p className="text-xs text-slate-300">{t('Backend not connected')}</p>
          <p className="rf-num text-[11px] text-slate-500">python run.py</p>
        </div>
      </div>
    );
  }

  if (!boot || !desktop) {
    return (
      <div className="h-full flex items-center justify-center bg-[#060A12]">
        <div className="flex items-center gap-2.5 text-slate-400 text-xs">
          <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 animate-pulse" />
          <span className="font-semibold text-slate-200">Mawja</span>
        </div>
      </div>
    );
  }

  const topBarClass = !connection.connected
    ? 'bg-rose-500/40'
    : signal?.is_endc || signal?.nr_active
      ? 'bg-emerald-500'
      : 'bg-sky-500';

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative h-full w-full flex flex-col bg-[#090C11] overflow-hidden short:overflow-y-auto">
        {/* Crisp 2px semantic link-state bar (no radial glow blobs) */}
        <div className={`h-[2px] w-full shrink-0 transition-colors duration-300 ${topBarClass}`} aria-hidden="true" />

        <main className="relative z-10 flex-1 min-h-0 short:flex-none short:min-h-full flex flex-col gap-2.5 p-3 max-w-[1600px] w-full mx-auto">
          <HeaderBar
            version={boot.version}
            demoMode={demoMode}
            lang={lang}
            onChangeLang={handleChangeLang}
            profiles={profiles}
            activeProfile={activeProfile}
            onSelectProfile={handleSelectProfile}
            onSaveProfile={async (name) => {
              const res = await callApi((api) => api.save_profile(name, model, ip, password));
              if (res?.ok && res.data) {
                setProfiles(res.data.profiles);
                setActiveProfile(res.data.active_profile);
                pushToast(t('Profile saved: {name}', { name }), 'success');
              }
            }}
            onRenameProfile={async (oldName, newName) => {
              const res = await callApi((api) => api.rename_profile(oldName, newName));
              if (res?.ok && res.data) {
                setProfiles(res.data.profiles);
                setActiveProfile(res.data.active_profile);
                pushToast(t('Profile saved: {name}', { name: newName }), 'success');
              }
            }}
            onDeleteProfile={async (name) => {
              const res = await callApi((api) => api.delete_profile(name));
              if (res?.ok && res.data) {
                setProfiles(res.data.profiles);
                setActiveProfile(res.data.active_profile);
                const nextP = res.data.profiles[res.data.active_profile];
                if (nextP) {
                  setModel(nextP.model);
                  setIp(nextP.ip);
                  setPassword(nextP.password || '');
                }
              }
            }}
            models={boot.models}
            model={model}
            onChangeModel={handleChangeModel}
            ip={ip}
            onChangeIp={setIp}
            password={password}
            onChangePassword={setPassword}
            connection={connection}
            busy={task.busy}
            onConnect={() => void callApi((api) => api.connect(model, ip, password, activeProfile))}
            onDisconnect={() => void callApi((api) => api.disconnect())}
            onReboot={() => void callApi((api) => api.reboot())}
            t={t}
          />

          <TelemetryHero
            connection={connection}
            signal={signal}
            history={history}
            task={task}
            onStop={() => void callApi((api) => api.cancel_task())}
            onOpenMap={() => void callApi((api) => api.open_cell_map())}
            onRefresh={() => void callApi((api) => api.refresh_signal())}
            onReconnect={() => void callApi((api) => api.reattach_wan())}
            t={t}
          />

          <TabWorkspace
            activeTab={activeTab}
            onChangeTab={setActiveTab}
            boot={boot}
            customPresets={customPresets}
            connection={connection}
            signal={signal}
            task={task}
            watchdogs={watchdogs}
            nativeScan={nativeScan}
            operatorRadar={operatorRadar}
            caTest={caTest}
            towerRows={towerRows}
            towerSummary={towerSummary}
            speed={speed}
            pingMatrix={pingMatrix}
            benchmarkRows={benchmarkRows}
            antennaBench={antennaBench}
            natCgnat={natCgnat}
            fullconeEnabled={fullconeEnabled}
            dnsBench={dnsBench}
            ipv4Ipv6={ipv4Ipv6}
            mtuProbe={mtuProbe}
            wifiHealth={wifiHealth}
            proSshEnabled={proSshEnabled}
            sshHealth={sshHealth}
            alignment={alignment}
            simStatus={simStatus}
            smsMessages={smsMessages}
            assistantText={assistantText}
            assistantHasAction={assistantHasAction}
            telemetryEnabled={telemetryEnabled}
            schedule={schedule}
            desktop={desktop}
            liveInterval={liveInterval}
            update={update}
            devices={devices}
            ussd={ussd}
            actions={{
              resetBands: () => void callApi((api) => api.reset_bands()),
              restoreLastLock: () => void callApi((api) => api.restore_last_lock()),
              loadHistory,
              exportHistory: async () => {
                const res = await callApi((api) => api.export_history());
                if (res?.data?.saved) pushToast(t('Saved to {path}', { path: res.data.path ?? '' }), 'success');
              },
              clearHistory: async () => (await callApi((api) => api.clear_history()))?.data ?? null,
              setQuota: async (gb, day) => Boolean((await callApi((api) => api.set_quota(gb, day)))?.ok),
              setDesktopOption: async (name, on) => {
                const res = await callApi((api) => api.set_desktop_option(name, on));
                if (res?.data) setDesktop(res.data);
              },
              setLiveInterval: async (seconds) => {
                const res = await callApi((api) => api.set_live_interval(seconds));
                if (res?.data) setLiveInterval(res.data.live_interval);
              },
              saveSchedule: async (items) => {
                const res = await callApi((api) => api.save_schedule(items));
                if (res?.data) setSchedule(res.data.schedule);
              },
              openMiniWindow: () => void callApi((api) => api.open_mini_window()),
              openDataFolder: () => void callApi((api) => api.open_data_folder()),
              exportBackup: async () => {
                const res = await callApi((api) => api.export_backup());
                if (res?.data?.saved) pushToast(t('Saved to {path}', { path: res.data.path ?? '' }), 'success');
              },
              importBackup: async () => {
                const res = await callApi((api) => api.import_backup());
                if (!res?.data?.loaded) return;
                const fresh = await callApi((api) => api.get_bootstrap());
                if (fresh?.data) applyBootstrap(fresh.data);
                pushToast(t('Backup restored'), 'success');
              },
              checkUpdate: () => void callApi((api) => api.check_update()),
              openRelease: () => void callApi((api) => api.open_external_url(update?.url ?? boot.repo_url)),
              listDevices: () => void callApi((api) => api.list_devices()),
              sendUssd: (code) => {
                setUssd(null);
                void callApi((api) => api.send_ussd(code));
              },
              deleteSms: (id) => void callApi((api) => api.delete_sms(id)),
              markSmsRead: (id) => void callApi((api) => api.mark_sms_read(id)),
              applyCustomBands: (b4, b5, m) => void callApi((api) => api.apply_custom_bands(b4, b5, m)),
              applyBandPreset: (mask, m, nr, lbl) => void callApi((api) => api.apply_band_preset(mask, m, nr, lbl)),
              saveCustomPreset: async (name, b4, b5, m) => {
                const res = await callApi((api) => api.save_custom_preset(name, b4, b5, m));
                if (res?.ok && res.data) {
                  setCustomPresets(res.data.custom_presets);
                  pushToast(t('Profile saved: {name}', { name }), 'success');
                }
              },
              deleteCustomPreset: async (name) => {
                const res = await callApi((api) => api.delete_custom_preset(name));
                if (res?.ok && res.data) setCustomPresets(res.data.custom_presets);
              },
              runNativeBandScan: (tgt) => void callApi((api) => api.run_native_band_scan(tgt)),
              runSmartBandOptimizer: (prof) => void callApi((api) => api.run_smart_band_optimizer(prof)),
              runCaTest: () => void callApi((api) => api.run_ca_test()),
              reattachWan: () => void callApi((api) => api.reattach_wan()),
              scanTowers: () => void callApi((api) => api.scan_towers()),
              scanNeighbors: () => void callApi((api) => api.scan_neighbors()),
              applyCellLock: (p, e, en) => void callApi((api) => api.apply_cell_lock(p, e, en)),
              runSpeedtest: (srv) => void callApi((api) => api.run_speedtest(srv)),
              runBufferbloat: (srv) => void callApi((api) => api.run_bufferbloat(srv)),
              runPingMatrix: () => void callApi((api) => api.run_ping_matrix()),
              runPingBenchmark: (srv) => void callApi((api) => api.run_ping_benchmark(srv)),
              runSpeedBenchmark: (prof, srv) => void callApi((api) => api.run_speed_benchmark(prof, srv)),
              startGatewayHunter: (ms, srv) => void callApi((api) => api.start_gateway_hunter(ms, srv)),
              setWatchdog: async (name, enabled, value) => {
                const res = await callApi((api) => api.set_watchdog(name, enabled, value));
                if (res?.ok) {
                  setWatchdogs((prev) => ({
                    ...prev,
                    ...(name === 'ping_limit_ms'
                      ? { ping_limit_ms: Number(value) || prev.ping_limit_ms }
                      : name === 'ping_server_label'
                        ? { ping_server_label: String(value) }
                        : { [name]: enabled }),
                  }));
                }
              },
              setAntennaMode: (m) => void callApi((api) => api.set_antenna_mode(m)),
              runAntennaBenchmark: (prof) => void callApi((api) => api.run_antenna_benchmark(prof)),
              toggleAlignment: async (en, snd) => {
                const res = await callApi((api) => api.toggle_alignment_mode(en, snd));
                if (res?.ok && res.data) {
                  setAlignment((prev) => ({ ...prev, active: res.data!.active }));
                }
              },
              detectNatCgnat: () => void callApi((api) => api.detect_nat_cgnat()),
              setFullconeNat: async (en) => {
                const res = await callApi((api) => api.set_fullcone_nat(en));
                if (res?.ok && res.data) setFullconeEnabled(res.data.enabled);
              },
              applyGamingNat: (pIp, en) => void callApi((api) => api.apply_gaming_nat(pIp, en)),
              applyWindowsDns: (d1, d2) => void callApi((api) => api.apply_windows_dns(d1, d2)),
              runDnsBenchmark: () => void callApi((api) => api.run_dns_benchmark()),
              runIpv4VsIpv6: () => void callApi((api) => api.run_ipv4_vs_ipv6()),
              runMtuProbe: (host) => void callApi((api) => api.run_mtu_probe(host)),
              getWifi5ghzHealth: () => void callApi((api) => api.get_wifi_5ghz_health()),
              setWifi5ghzSettings: (ofdma, bw, ch) => void callApi((api) => api.set_wifi_5ghz_settings(ofdma, bw, ch)),
              refreshSimStatus: () => void callApi((api) => api.refresh_sim_status()),
              enterPin: (pin) => void callApi((api) => api.enter_pin(pin)),
              enterPuk: (puk, np) => void callApi((api) => api.enter_puk(puk, np)),
              fetchSms: () => void callApi((api) => api.fetch_sms()),
              sendSms: (to, body) => void callApi((api) => api.send_sms(to, body)),
              runSmartAssistant: (mt) => void callApi((api) => api.run_smart_assistant(mt)),
              executeAdvisorAutofix: () => void callApi((api) => api.execute_advisor_autofix()),
              setTelemetryEnabled: async (en) => {
                const res = await callApi((api) => api.set_telemetry_enabled(en));
                if (res?.ok) setTelemetryEnabled(en);
              },
              sendDiagnosticReport: () => void callApi((api) => api.send_diagnostic_report()),
              copyDiagnosticReport: async (openIssues) => {
                const res = await callApi((api) => api.copy_diagnostic_report(openIssues));
                if (res?.ok && res.data?.report) {
                  try {
                    await navigator.clipboard.writeText(res.data.report);
                  } catch {
                    // Copied via Windows clip.exe fallback in Python
                  }
                  pushToast(t('Copied to clipboard'), 'success');
                }
              },
              openRepo: () => void callApi((api) => api.open_external_url(boot.repo_url)),
              setProSshEnabled: async (en) => {
                const res = await callApi((api) => api.set_pro_ssh_enabled(en));
                if (res?.ok) setProSshEnabled(en);
              },
              runSshHardwareHealth: (h, u, p, port) => void callApi((api) => api.run_ssh_hardware_health(h, u, p, port)),
            }}
            t={t}
          />

          <LogDrawer
            open={logOpen}
            onToggle={() => setLogOpen((v) => !v)}
            logs={logs}
            onClear={async () => {
              setLogs([]);
              await callApi((api) => api.clear_logs());
            }}
            onCopy={copyText}
            t={t}
          />
        </main>

        <ToastStack toasts={toasts} onDismiss={dismissToast} t={t} />
      </div>
    </MotionConfig>
  );
}
export default App;
