import type {
  ApiResult,
  BootstrapData,
  CustomPreset,
  DesktopOptions,
  HistoryData,
  NeighborCell,
  PingMatrixRow,
  ScheduleItem,
  UsageData,
} from './types';

export interface PyWebViewApi {
  get_bootstrap(): Promise<ApiResult<BootstrapData>>;
  save_profile(name: string, model: string, ip: string, password: string, sim_pin?: string, auto_pin?: boolean): Promise<ApiResult<{ profiles: BootstrapData['profiles']; active_profile: string }>>;
  rename_profile(old_name: string, new_name: string): Promise<ApiResult<{ profiles: BootstrapData['profiles']; active_profile: string }>>;
  delete_profile(name: string): Promise<ApiResult<{ profiles: BootstrapData['profiles']; active_profile: string }>>;
  save_custom_preset(name: string, bands_4g: number[], bands_5g: number[], mode?: string): Promise<ApiResult<{ custom_presets: CustomPreset[] }>>;
  delete_custom_preset(name: string): Promise<ApiResult<{ custom_presets: CustomPreset[] }>>;
  set_language(lang: string): Promise<ApiResult<{ language: string; dir: 'ltr' | 'rtl' }>>;
  set_telemetry_enabled(enabled: boolean): Promise<ApiResult<{ telemetry_enabled: boolean }>>;
  send_diagnostic_report(): Promise<ApiResult<{ sent: boolean; reason?: string; fingerprint: string }>>;
  copy_diagnostic_report(open_issues?: boolean): Promise<ApiResult<{ report: string; copied: boolean }>>;
  open_external_url(url: string): Promise<ApiResult<{ opened: boolean }>>;
  clear_logs(): Promise<ApiResult<{ cleared: boolean }>>;
  connect(model: string, ip: string, password: string, profile_name?: string): Promise<ApiResult<{ connecting: boolean }>>;
  disconnect(): Promise<ApiResult<{ connected: boolean }>>;
  reboot(): Promise<ApiResult<{ started: boolean }>>;
  refresh_signal(): Promise<ApiResult<unknown>>;
  reattach_wan(): Promise<ApiResult<{ started: boolean }>>;
  apply_band_preset(lte_hex: string, mode?: string, nr_bands?: number[], preset_label?: string): Promise<ApiResult<{ started: boolean }>>;
  apply_custom_bands(bands_4g: number[], bands_5g: number[], mode?: string): Promise<ApiResult<{ started: boolean }>>;
  run_native_band_scan(target: '4g' | '5g'): Promise<ApiResult<{ started: boolean }>>;
  run_smart_band_optimizer(profile?: string): Promise<ApiResult<{ started: boolean }>>;
  run_ca_test(): Promise<ApiResult<{ started: boolean }>>;
  scan_towers(): Promise<ApiResult<{ started: boolean }>>;
  scan_neighbors(): Promise<ApiResult<{ lte: NeighborCell[]; nr: NeighborCell[] }>>;
  apply_cell_lock(pci: string, earfcn: string, enable: boolean): Promise<ApiResult<{ started: boolean }>>;
  run_speedtest(server_label?: string): Promise<ApiResult<{ started: boolean }>>;
  run_bufferbloat(server_label?: string): Promise<ApiResult<{ started: boolean }>>;
  run_ping_matrix(): Promise<ApiResult<{ rows?: PingMatrixRow[]; started?: boolean }>>;
  run_ping_benchmark(server_label?: string): Promise<ApiResult<{ started: boolean }>>;
  run_speed_benchmark(profile?: string, server_label?: string): Promise<ApiResult<{ started: boolean }>>;
  run_antenna_benchmark(profile?: string): Promise<ApiResult<{ started: boolean }>>;
  detect_nat_cgnat(): Promise<ApiResult<{ started: boolean }>>;
  get_fullcone_nat(): Promise<ApiResult<{ supported: boolean; enabled: boolean }>>;
  set_fullcone_nat(enable: boolean): Promise<ApiResult<{ enabled: boolean }>>;
  run_dns_benchmark(): Promise<ApiResult<{ started: boolean }>>;
  run_ipv4_vs_ipv6(): Promise<ApiResult<{ started: boolean }>>;
  run_mtu_probe(host?: string): Promise<ApiResult<{ started: boolean }>>;
  get_wifi_5ghz_health(): Promise<ApiResult<{ started: boolean }>>;
  set_wifi_5ghz_settings(ofdma?: boolean, bandwidth?: string, channel?: string): Promise<ApiResult<{ started: boolean }>>;
  set_pro_ssh_enabled(enabled: boolean): Promise<ApiResult<{ pro_ssh_enabled: boolean }>>;
  run_ssh_hardware_health(host?: string, username?: string, password?: string, port?: number): Promise<ApiResult<{ started: boolean }>>;
  start_gateway_hunter(target_ms: number, server_label?: string): Promise<ApiResult<{ started: boolean }>>;
  set_watchdog(name: string, enabled: boolean, value?: unknown): Promise<ApiResult<unknown>>;
  set_antenna_mode(mode: string): Promise<ApiResult<{ started: boolean; mode: string }>>;
  toggle_alignment_mode(enable?: boolean, sound?: boolean): Promise<ApiResult<{ active: boolean; sound: boolean }>>;
  apply_gaming_nat(pc_ip: string, enable: boolean): Promise<ApiResult<{ started: boolean }>>;
  apply_windows_dns(dns1: string | null, dns2: string | null): Promise<ApiResult<{ started: boolean }>>;
  refresh_sim_status(): Promise<ApiResult<{ started: boolean }>>;
  enter_pin(pin: string): Promise<ApiResult<{ started: boolean }>>;
  enter_puk(puk: string, new_pin: string): Promise<ApiResult<{ started: boolean }>>;
  fetch_sms(): Promise<ApiResult<{ started: boolean }>>;
  send_sms(phone: string, body: string): Promise<ApiResult<{ started: boolean }>>;
  run_smart_assistant(mode_type: string): Promise<ApiResult<{ started: boolean }>>;
  execute_advisor_autofix(): Promise<ApiResult<{ started: boolean }>>;
  cancel_task(): Promise<ApiResult<{ stopping: boolean }>>;
  reset_bands(): Promise<ApiResult<{ started: boolean }>>;
  restore_last_lock(): Promise<ApiResult<{ started: boolean }>>;
  set_live_interval(seconds: number): Promise<ApiResult<{ live_interval: number }>>;
  get_history(hours: number): Promise<ApiResult<HistoryData>>;
  export_history(): Promise<ApiResult<{ saved: boolean; rows?: number; path?: string }>>;
  clear_history(): Promise<ApiResult<HistoryData>>;
  set_quota(gigabytes: string, reset_day: string): Promise<ApiResult<UsageData>>;
  save_schedule(items: Array<Partial<ScheduleItem>>): Promise<ApiResult<{ schedule: ScheduleItem[] }>>;
  set_desktop_option(name: string, enabled: boolean): Promise<ApiResult<DesktopOptions>>;
  list_devices(): Promise<ApiResult<{ started: boolean }>>;
  send_ussd(code: string): Promise<ApiResult<{ started: boolean }>>;
  delete_sms(id: string): Promise<ApiResult<{ started: boolean }>>;
  mark_sms_read(id: string): Promise<ApiResult<{ started: boolean }>>;
  open_cell_map(): Promise<ApiResult<{ opened: boolean }>>;
  open_mini_window(): Promise<ApiResult<{ open: boolean }>>;
  open_data_folder(): Promise<ApiResult<{ opened: boolean }>>;
  export_backup(): Promise<ApiResult<{ saved: boolean; path?: string }>>;
  import_backup(): Promise<ApiResult<{ loaded: boolean }>>;
  check_update(): Promise<ApiResult<{ started: boolean }>>;
}

declare global {
  interface Window {
    pywebview?: { api?: PyWebViewApi };
    __mawjaDispatch?: (eventName: string, payload: unknown) => void;
    __mawjaDevSeed?: () => void;
  }
}

/** pywebview creates `api` empty and fills it a moment later. Calling it in between fails for good. */
export function getApi(): PyWebViewApi | null {
  const api = window.pywebview?.api;
  return typeof api?.get_bootstrap === 'function' ? api : null;
}

export async function waitForPyWebView(timeoutMs = 20000): Promise<{ api: PyWebViewApi | null; demo: boolean }> {
  const present = getApi();
  if (present) {
    return { api: present, demo: false };
  }

  // Strictly dev-only mock harness (tree-shaken out of production Vite build)
  const devTimeout = import.meta.env.DEV ? 250 : timeoutMs;
  const realApi = await new Promise<PyWebViewApi | null>((resolve) => {
    let settled = false;
    const done = (api: PyWebViewApi | null) => {
      if (settled) return;
      settled = true;
      window.removeEventListener('pywebviewready', onReady);
      clearTimeout(timer);
      resolve(api);
    };
    const onReady = () => done(getApi());
    window.addEventListener('pywebviewready', onReady, { once: true });
    const timer = window.setTimeout(() => done(getApi()), devTimeout);
  });

  if (realApi) {
    return { api: realApi, demo: false };
  }

  if (import.meta.env.DEV) {
    const mod = await import('./mockBridge');
    const mockApi = mod.installDevMockBridge();
    return { api: mockApi, demo: true };
  }

  return { api: null, demo: false };
}
