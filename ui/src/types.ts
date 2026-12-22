export type LangCode = 'en' | 'ar' | 'es';

export interface ApiResult<T = unknown> {
  ok: boolean;
  data: T | null;
  error: string | null;
}

export interface RouterModelConfig {
  type: 'tplink' | 'huawei_std' | 'brovi_new' | 'zte';
  default_ip: string;
  auto_hex: string;
  net_band: string;
  nr_auto: string;
}

export interface ProfileEntry {
  model: string;
  ip: string;
  password: string;
  sim_pin?: string;
  auto_pin?: boolean;
}

export interface BandPreset {
  bands: string;
  mask: string;
  desc: string;
  nr_bands?: number[];
}

export interface CustomPreset {
  name: string;
  bands_4g: number[];
  bands_5g: number[];
  mode: string;
  summary: string;
}

export interface BandItem {
  label: string;
  /** Rare outside the Americas and East Asia, shown behind "More bands". */
  extra?: boolean;
  num: number;
  freq_mhz: string;
  tier: 'low' | 'mid' | 'high' | '5g';
}

export interface NetworkModeItem {
  code: string;
  desc: string;
}

export interface AntennaModeItem {
  name: string;
  key: 'auto' | 'external' | 'internal' | 'mix';
  desc: string;
}

export interface DnsPresetItem {
  dns1: string | null;
  dns2: string | null;
  desc: string;
}

export interface PingServerItem {
  label: string;
  ip: string;
  region?: string;
}

export interface PingMatrixRow {
  label: string;
  ip: string;
  region: string;
  avg_ms: number | null;
  jitter_ms: number | null;
  loss_pct: number;
}

export interface BenchmarkRow {
  bands: string;
  mask: string;
  nr_bands?: number[];
  ping_ms: number | null;
  jitter_ms: number | null;
  mbps: number | null;
  ul_mbps?: number | null;
  provider?: string;
  score: number;
}

export interface OperatorRadarData {
  target: string;
  current_isp: NativeScanBand[];
  other_carriers: NativeScanBand[];
}

export interface AntennaBenchRow {
  mode: string;
  dl_mbps: number;
  ul_mbps: number;
  ping_ms: number | null;
  rsrp_5g: string;
  sinr_5g: string;
  score: number;
}

export interface NatCgnatResult {
  ok: boolean;
  nat_type: string;
  cgnat_detected: boolean;
  public_ip_masked: string;
  ports: number[];
  note?: string;
}

export interface DnsBenchRow {
  name: string;
  ip: string;
  avg_ms: number | null;
  min_ms: number | null;
  fail_pct: number;
  is_router: boolean;
  recommended: boolean;
}

export interface Ipv4Ipv6Result {
  ipv6_available: boolean;
  colo: string;
  ipv4_ping_ms: number | null;
  ipv6_ping_ms: number | null;
  ipv4_mbps: number | null;
  ipv6_mbps: number | null;
  speedup_ratio: number | null;
}

export interface MtuProbeResult {
  host: string;
  mtu: number | null;
  tested: Array<{ mtu: number; payload: number; ok: boolean }>;
}

export interface Wifi5GhzClient {
  hostname: string;
  mac_masked: string;
  rssi_dbm: number | null;
  dl_phy_mbps: number | null;
  ul_phy_mbps: number | null;
  weak_signal: boolean;
}

export interface Wifi5GhzHealth {
  supported: boolean;
  channel: string;
  auto_channel: boolean;
  bandwidth: string;
  tx_power: string;
  mu_mimo: boolean;
  ofdma: boolean;
  twt: boolean;
  bss_color: boolean;
  txbf: boolean;
  clients: Wifi5GhzClient[];
  weak_count: number;
}

export interface SshHealthResult {
  error?: string;
  thermals?: Record<string, number>;
  soc_c?: number | null;
  modem_5g_c?: number | null;
  modem_4g_c?: number | null;
  pmic_c?: number | null;
  max_c?: number | null;
  cpu_pct?: number | null;
  softirq_pct?: number | null;
  softnet_drops?: number;
  hwnat_sessions?: number | null;
  qdisc?: string;
  ccmni_mtu?: number | null;
  verdict?: 'router_healthy' | 'thermal_throttle' | 'cpu_saturated';
  verdict_text?: string;
}

export interface Capabilities {
  cell_lock: boolean;
  cell_lock_code?: string;
  cell_lock_reason: string;
  dmz_upnp: boolean;
  dmz_upnp_reason: string;
  sim_pin_write: boolean;
  sim_pin_reason: string;
  native_band_scan: boolean;
  ca_test: boolean;
  antenna_modes: string[];
  sms_send: boolean;
  neighbors: boolean;
  fullcone_nat?: boolean;
  wifi_5ghz?: boolean;
  iqos_check?: boolean;
  ssh_pro_health?: boolean;
  band_guard?: boolean;
  ussd?: boolean;
  cell_lock_warning?: string;
}

export interface SavedLock {
  lte_hex: string;
  mode: string;
  nr_bands: number[];
  label: string;
}

export interface LockState {
  label: string;
  is_auto: boolean;
  armed: boolean;
  last: SavedLock | null;
  /** The saved lock is not what the router is using now. */
  differs: boolean;
}

export interface DeviceInfo {
  model_name?: string;
  hardware_version?: string;
  software_version?: string;
  lte_software_version?: string;
  product_id?: string;
}

export interface ConnectionState {
  connected: boolean;
  status: 'disconnected' | 'connecting' | 'connected' | 'failed' | 'reconnecting';
  engine: 'tplink' | 'huawei' | 'zte' | null;
  model: string | null;
  ip: string;
  device_info?: DeviceInfo;
  capabilities: Capabilities;
  lock?: LockState;
}

export interface CarrierCell {
  band_label?: string;
  dl_bw_mhz?: number | null;
  ul_bw_mhz?: number | null;
  ri?: string | number | null;
  cqi?: string | number | null;
  down_mcs?: string | number | null;
  downlink_mod?: string | null;
  transmode?: string | null;
  tx_power_pucch_dbm?: number | null;
  pci?: string | null;
  arfcn?: string | null;
  rsrp?: string | null;
  sinr?: string | null;
  role?: 'pcell' | 'scell';
}

export interface NeighborCell {
  band?: string;
  pci?: string;
  earfcn?: string;
  arfcn?: string;
  rsrp?: string;
  rsrq?: string;
  sinr?: string;
  [k: string]: unknown;
}

export interface SignalData {
  ts: string;
  primary_b: string;
  band_disp: string;
  locked_summary: string;
  rsrp_str: string;
  rsrq_str: string;
  sinr_str: string;
  rsrp_4g_num: number | null;
  rsrq_4g_num: number | null;
  sinr_4g_num: number | null;
  rsrp_5g: string;
  rsrq_5g: string;
  sinr_5g: string;
  rsrp_5g_num: number | null;
  sinr_5g_num: number | null;
  nr_active: boolean;
  rsrp_4g_norm: number;
  sinr_4g_norm: number;
  rsrp_5g_norm: number;
  sinr_5g_norm: number;
  cell_id: string;
  pci: string;
  earfcn: string;
  distance: string;
  congestion: string;
  congestion_color: string;
  congestion_level: 'low' | 'medium' | 'high' | 'idle';
  quality: string;
  quality_color: string;
  quality_grade: 'excellent' | 'good' | 'weak' | 'idle';
  is_endc: boolean;
  tech_badge: string;
  lte_pcell: CarrierCell | null;
  lte_scells: CarrierCell[];
  nr_pcell: CarrierCell | null;
  nr_scells: CarrierCell[];
  rx_speed: string | number | null;
  tx_speed: string | number | null;
  rx_formatted: string | null;
  tx_formatted: string | null;
  total_statistics: string | number | null;
  neighbors: { lte: NeighborCell[]; nr: NeighborCell[] };
  rf_detail: string;
  ping_ms?: number | null;
  plmn?: string;
  cell?: { enb?: number; sector?: number; lte_mhz?: number; nr_mhz?: number; operator?: string };
}

export interface HistorySample {
  ts: string;
  sinr4g: number | null;
  sinr5g: number | null;
  pingMs: number | null;
  rxMbps: number | null;
}

export interface TaskStatus {
  busy: boolean;
  label: string;
  progress: number | null;
}

export interface WatchdogsState {
  auto_reattach: boolean;
  safe_lock?: boolean;
  ca_keepalive: boolean;
  band_guard: boolean;
  ping_guard: boolean;
  guard_5g: boolean;
  net_guard?: boolean;
  net_guard_reboot?: boolean;
  auto_pin: boolean;
  ping_limit_ms: number;
  ping_server_label: string;
  alignment_active: boolean;
  alignment_sound: boolean;
}

export interface LogEntry {
  id: number;
  ts: string;
  text: string;
}

export interface ToastItem {
  id: number;
  message: string;
  level: 'info' | 'success' | 'warn' | 'error';
  ts: string;
}

export interface NativeScanBand {
  band: string;
  rat?: string;
  operator?: string;
  plmn?: string;
  current_isp?: boolean;
}

export interface NativeScanResult {
  target: '4g' | '5g';
  bands: NativeScanBand[];
  summary?: string;
  error?: string | null;
}

export interface TowerRow {
  band: string;
  b_num: string;
  score: number;
  rsrp: string;
  rsrq: string;
  sinr: string;
  pci: string;
  earfcn: string;
  ping_ms: number | null;
  distance: string;
  congestion: string;
  level: 'low' | 'medium' | 'high';
}

export interface SpeedData {
  mbps: number;
  phase?: 'upload';
  ul_mbps?: number;
  progress: number;
  idle_ping?: number;
  jitter?: number;
  loaded_ping?: number;
  loaded_ul_ping?: number;
  delta_ms?: number;
  loss_pct?: number;
  provider?: string;
  grade?: string;
  grade_letter?: 'A+' | 'A' | 'B' | 'C' | 'D' | string;
  grade_level?: 'low' | 'medium' | 'high';
  done: boolean;
}

export interface HistoryRow {
  t: number;
  rsrp4: number | null;
  rsrq4: number | null;
  sinr4: number | null;
  rsrp5: number | null;
  sinr5: number | null;
  ping: number | null;
  rx: number | null;
  tx: number | null;
}

export interface UsageData {
  today: number;
  month: number;
  days: Array<{ day: string; bytes: number }>;
  since: string;
  length: number;
  quota_gb: number;
  quota_day: number;
}

export interface HistoryData {
  hours: number;
  profile: string;
  series: { from: number; to: number; step: number; rows: HistoryRow[] };
  by_hour: Array<{ hour: number; ping: number | null; sinr4: number | null; n: number }>;
  cells: Array<{
    cell: string;
    pci: string;
    band: string;
    share: number;
    rsrp4: number | null;
    sinr4: number | null;
    rsrp5: number | null;
    ping: number | null;
    last: number;
  }>;
  events: Array<{ ts: number; kind: string; detail: string; seconds: number | null }>;
  speedtests: Array<{
    ts: number;
    dl: number | null;
    ul: number | null;
    ping: number | null;
    jitter: number | null;
    loaded: number | null;
    band: string;
    provider: string;
  }>;
  usage: UsageData;
}

export type ScheduleAction = 'reboot' | 'reattach' | 'preset' | 'auto' | 'speedtest';

export interface ScheduleItem {
  id: string;
  time: string;
  /** 0 is Monday, as in Python. */
  days: number[];
  action: ScheduleAction;
  enabled: boolean;
  label: string;
  lte_hex: string;
  mode: string;
  nr_bands: number[];
}

export type DesktopOption = 'notify' | 'tray' | 'close_to_tray' | 'start_with_windows' | 'auto_connect' | 'check_updates';
export type DesktopOptions = Record<DesktopOption, boolean>;

export interface DeviceRow {
  name: string;
  ip: string;
  mac: string;
  link: 'wifi' | 'lan';
  band?: string;
}

export interface UpdateInfo {
  latest?: string;
  newer?: boolean;
  url?: string;
  error?: string;
}

export interface AlignmentData {
  active: boolean;
  rsrp_str?: string;
  sinr_str?: string;
  baseline_rsrp?: number | null;
  baseline_sinr?: number | null;
  delta_rsrp?: number | null;
  delta_sinr?: number | null;
  peak_rsrp?: number | null;
  peak_sinr?: number | null;
  norm_rsrp?: number;
  norm_sinr?: number;
  peak_rsrp_norm?: number;
  peak_sinr_norm?: number;
}

export interface SimStatusData {
  state: 'ready' | 'pin' | 'puk' | 'missing' | 'checking' | 'unknown';
  label: string;
  full?: string;
  color: string;
  pin_tries: string;
  puk_tries: string;
  simlock: { locked: boolean; tries: string; text: string } | null;
}

export interface SmsMessage {
  id?: string;
  unread?: boolean;
  phone: string;
  date: string;
  content: string;
}

export interface BootstrapData {
  app_name: string;
  version: string;
  repo_url: string;
  issues_url: string;
  language: LangCode;
  dir: 'ltr' | 'rtl';
  languages: Record<LangCode, string>;
  translations: Record<LangCode, Record<string, string>>;
  models: Record<string, RouterModelConfig>;
  presets: BandPreset[];
  custom_presets: CustomPreset[];
  bands_4g: BandItem[];
  bands_5g: BandItem[];
  network_modes: NetworkModeItem[];
  antenna_modes: AntennaModeItem[];
  dns_presets: DnsPresetItem[];
  ping_servers: PingServerItem[];
  ping_matrix_servers: PingServerItem[];
  is_admin: boolean;
  profiles: Record<string, ProfileEntry>;
  active_profile: string;
  settings: { language: LangCode; telemetry_enabled: boolean; pro_ssh_enabled?: boolean; [k: string]: unknown };
  telemetry_endpoint_configured: boolean;
  local_ip: string;
  connection: ConnectionState;
  signal: SignalData | null;
  task: TaskStatus;
  watchdogs: WatchdogsState;
  logs: LogEntry[];
  live_intervals: number[];
  live_interval: number;
  schedule: ScheduleItem[];
  desktop: DesktopOptions;
}

export type TabKey = 'bands' | 'sector' | 'speed' | 'netlab' | 'guards' | 'gaming' | 'monitor' | 'settings' | 'help';
export type Translate = (key: string, vars?: Record<string, string | number>) => string;
