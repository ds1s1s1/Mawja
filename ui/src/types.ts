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
  full_label?: string;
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
  ping_ms: number | null;
  jitter_ms: number | null;
  mbps: number | null;
  score: number;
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
}

export interface ConnectionState {
  connected: boolean;
  status: 'disconnected' | 'connecting' | 'connected' | 'failed';
  engine: 'tplink' | 'huawei' | 'zte' | null;
  model: string | null;
  ip: string;
  capabilities: Capabilities;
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
  ca_keepalive: boolean;
  band_guard: boolean;
  ping_guard: boolean;
  guard_5g: boolean;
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
  progress: number;
  idle_ping?: number;
  jitter?: number;
  loaded_ping?: number;
  delta_ms?: number;
  grade?: string;
  grade_letter?: 'A+' | 'A' | 'B' | 'C' | 'D' | string;
  grade_level?: 'low' | 'medium' | 'high';
  done: boolean;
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
  settings: { language: LangCode; telemetry_enabled: boolean; [k: string]: unknown };
  telemetry_endpoint_configured: boolean;
  local_ip: string;
  connection: ConnectionState;
  signal: SignalData | null;
  task: TaskStatus;
  watchdogs: WatchdogsState;
  logs: LogEntry[];
}

export type TabKey = 'bands' | 'sector' | 'speed' | 'guards' | 'gaming' | 'help';
