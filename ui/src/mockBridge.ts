/**
 * Dev-only realistic mock pywebview API harness (tree-shaken out of production builds).
 * Simulates live 5G EN-DC (B3 + B1 + n77 + n40), neighbor cells, native band scan,
 * speedometer, bufferbloat A/A+, ping matrix, alignment peak-hold, and honest firmware guards.
 */
import type { PyWebViewApi } from './api';
import type { BootstrapData, CustomPreset, DesktopOptions, HistoryData, LangCode, ProfileEntry, ScheduleItem, SignalData } from './types';

function emit(ev: string, payload: unknown) {
  window.__mawjaDispatch?.(ev, payload);
}

function nowTs() {
  return new Date().toTimeString().slice(0, 8);
}

const AR_SAMPLE: Record<string, string> = {
  'Profile:': 'البروفايل:',
  'Save': 'حفظ',
  'Delete': 'حذف',
  'Language': 'اللغة',
  'Model:': 'الموديل:',
  'Password:': 'كلمة المرور:',
  'Password': 'كلمة المرور',
  'Connect': 'اتصال بالراوتر',
  'Reboot': 'إعادة تشغيل',
  'Connected': 'متصل بنجاح',
  'Not connected': 'غير متصل',
  'Connection failed': 'فشل الاتصال',
  'Active bands and CA': 'الترددات النشطة وحالة الدمج',
  'Current lock: all bands (auto)': 'القفل الحالي: تلقائي شامل',
  'Signal strength and quality': 'قوة وصفاء إشارة البرج',
  'Cell and congestion': 'بيانات السكتور والازدحام',
  'Line quality': 'تقييم الخط والتحكم',
  'Refresh': 'تحديث',
  'Reconnect': 'تجديد',
  'Locked: {bands}': 'القفل: {bands}',
  'Off': 'متوقف',
  'Excellent for gaming and downloads': 'ممتاز للألعاب والتحميل',
  'Tower fairly close': 'برج قريب إلى متوسط',
  'Not congested, very fast': 'غير مزدحم وسريع',
  'Moderately congested': 'ازدحام متوسط',
  'Very congested, heavy load': 'مزدحم جداً',
  'Bands & CA': 'الترددات والدمج',
  'Tower scan & cell lock': 'رادار الأبراج وقفل الخلية',
  'Speed test': 'اختبار السرعة',
  'Guards & antenna': 'الحراس والأنتينا',
  'Gaming, SIM & SMS': 'الألعاب والشريحة',
  'Help': 'المساعدة والتشخيص',
  'Activity log': 'سجل العمليات',
  'Clear log': 'مسح',
  'Manual band lock: tick the bands you want to combine, then press Lock':
    'دمج وقفل الترددات اليدوي — حدد الترددات ثم اضغط تثبيت',
  'Clear all': 'مسح التحديد',
  '4G (LTE):': '4G LTE',
  '5G (NR):': '5G NR',
  'Lock selected bands': 'تثبيت الترددات المحددة',
  'Preset:': 'توليفة جاهزة:',
  'Network mode:': 'وضع الشبكة:',
  'Apply preset': 'تطبيق التوليفة',
  'Reconnect to the tower after locking (stops speeds getting stuck)':
    'تجديد الجلسة بالبرج تلقائياً بعد القفل',
  'Keep CA carriers active': 'إبقاء قنوات الدمج CA نشطة',
  'Test real CA and pick the best 4G + 5G': 'فحص الدمج الحقيقي واختيار الأفضل',
  'Native 4G band scan': 'مسح 4G من الراوتر',
  'Native 5G band scan': 'مسح 5G من الراوتر',
  'Scan towers and find uncongested bands': 'بدء مسح الأبراج',
  'Cell lock (stop the router hopping between cells)': 'قفل السكتور والخلية (Cell Lock)',
  "If the router keeps switching between a busy cell and a fast one,\nlock it to the fast cell's PCI and channel so it stays there":
    'ثبّت الراوتر على PCI وقناة السكتور الأسرع لمنع التنقل العشوائي بين الخلايا.',
  'Use current cell': 'سحب السكتور الحالي',
  'Lock to this cell': 'تثبيت القفل',
  'Remove cell lock': 'إلغاء القفل',
  'Cell lock is disabled on TP-Link NX600 firmware (INCLUDE_LTE_CELL_LOCK=0) and is not supported.':
    'قفل السكتور معطّل في فيرموير TP-Link NX600 (INCLUDE_LTE_CELL_LOCK=0) وغير مدعوم.',
  'Run full speed test': 'بدء فحص السرعة',
  'Test ping under load (bufferbloat)': 'فحص ثبات الضغط (Bufferbloat)',
  'Auto optimizer: find the best band for you': 'المُحسّن الآلي للترددات',
  'Ping server for gaming tests:': 'سيرفر قياس البينق:',
  'Find and lock the most stable band for gaming': 'أثبت تردد للألعاب (Ping)',
  'Find and lock the fastest band for downloads': 'أسرع تردد للتحميل (Mbps)',
  'Guards and gateway hunter': 'الحراس الذكية وصائد البوابة',
  'Band guard: put the lock back if the router changes it': 'حارس ثبات التردد (إعادة القفل تلقائياً)',
  '5G guard: wake 5G back up if it drops while gaming': 'حارس الجيل الخامس (إيقاظ 5G عند الهبوط)',
  'Ping guard: reconnect when ping goes above (ms):': 'حارس البينق (إعادة الاتصال عند التجاوز)',
  'Gateway hunter: reconnect until you get the ping you want': 'صائد البوابة الأسرع',
  'Target ping below (ms):': 'البينق المستهدف أقل من (ms):',
  'Start hunting': 'بدء الصيد',
  'Apply antenna': 'تطبيق المنفذ',
  'Start live meter': 'تشغيل الميزان',
  'Stop meter': 'إيقاف الميزان',
  'Sound': 'الصوت',
  'Automatic': 'تلقائي',
  'External antenna': 'خارجية',
  'Internal antenna': 'داخلية',
  'Internal + external': 'مدمجة',
  'Open gaming ports and tune Windows networking': 'فتح منافذ الألعاب (DMZ / UPnP)',
  "Your PC's IP:": 'عنوان IP للجهاز:',
  'Open ports (DMZ)': 'تفعيل DMZ',
  'Turn off': 'إيقاف',
  'DMZ and UPnP writes are not supported on TP-Link yet (unverified firmware schema).':
    'تعديل DMZ و UPnP غير مدعوم على TP-Link حالياً (بنية الفيرموير غير موثقة بعد).',
  'SIM PIN / PUK': 'إدارة رمز PIN / PUK',
  'Check': 'فحص الحالة',
  'Enter PIN': 'إدخال PIN',
  'PUK (8 digits)': 'PUK (8 أرقام)',
  'New PIN:': 'PIN جديد',
  'Unlock with PUK': 'فتح بالـ PUK',
  'SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).':
    'تعديل PIN/PUK غير مدعوم على TP-Link حالياً (قراءة حالة الشريحة فقط).',
  'Read SMS': 'قراءة رسائل الشريحة',
  'Message...': 'نص الرسالة...',
  'Send': 'إرسال',
  'Assistant: checks your signal and tells you what to do': 'المساعد التشخيصي الذكي',
  'Check my connection': 'فحص اتصالي الآن',
  'Slow speed, strong signal': 'سرعة بطيئة وإشارة قوية',
  'High ping in games': 'بينق مرتفع في الألعاب',
  'Apply the suggested fix': 'تطبيق الحل المقترح',
  'Welcome to the assistant.\nIf you\'re not sure which band to pick, or you get slow downloads or high ping in games, press "Check my connection" above. It reads the router\'s signal, checks the tower and suggests a fix you can apply with one click.':
    'مرحباً بك في المساعد التشخيصي.\nإذا لم تكن متأكداً من التردد الأنسب، أو واجهت بطئاً في التحميل أو ارتفاعاً في البينق، اضغط «فحص اتصالي الآن» بالأعلى ليقرأ إشارة الراوتر والبرج ويقترح حلاً بضغطة واحدة.',
  'SIM ready ✓  |  PIN tries left: 3, PUK: 10': 'الشريحة جاهزة ✓  |  محاولات PIN المتبقية: 3، و PUK: 10',
  'Help and feedback': 'الدعم والملاحظات',
  'Send anonymous crash reports (opt-in)': 'إرسال تقارير الأعطال المجهولة (اختياري)',
  'Send diagnostic report': 'إرسال تقرير التشخيص',
  'Copy diagnostics and report a problem': 'نسخ تقرير التشخيص المنقّح',
  'Project page on GitHub': 'صفحة المشروع على GitHub',
  'Only tested on Saudi networks. The band presets may not suit other carriers.':
    'تمت التجربة على الشبكات السعودية فقط، وقد تختلف التوليفات المناسبة مع المشغّلين الآخرين.',
  'Balanced 2-band CA for gaming': 'دمج ثنائي متوازن للألعاب',
  '3-band CA, all-round': 'دمج ثلاثي شامل',
  '3-band CA for high speeds': 'دمج ثلاثي للسرعات العالية',
  '4-band CA, maximum speed': 'دمج رباعي أقصى سرعة',
  '5G and 4G': '5G و 4G معاً',
  '4G only': '4G فقط',
  '5G SA only': '5G SA فقط',
  'Cloudflare, fast for gaming': 'سريع للألعاب',
  'Google, stable worldwide': 'مستقر عالمياً',
  'Quad9, blocks malicious sites': 'حماية من المواقع الضارة',
  "Back to the router's default": 'الافتراضي من الراوتر',
  'Fastest 5G download on STC (349-378 Mbps verified)': 'أسرع تحميل 5G على STC (سرعة موثقة 349-378 Mbps)',
  'High-balance 5G CA with low bufferbloat': 'توازن عالٍ لدمج 5G مع ثبات ممتاز للبينق',
  '5G CA preserving high upload with B28 anchor': 'دمج 5G يحافظ على رفع عالٍ مع ارتكاز B28',
  'OpenDNS, fast fallback in KSA': 'OpenDNS، بديل سريع في السعودية',
  'Profile saved: {name}': 'تم حفظ البروفايل: {name}',
};

function makeSignal(tick = 0): SignalData {
  const sinr4 = 17 + Math.round(Math.sin(tick * 0.45) * 2.5 * 10) / 10;
  const sinr5 = 23 + Math.round(Math.cos(tick * 0.35) * 2.8 * 10) / 10;
  const rsrp4 = -86 + Math.round(Math.sin(tick * 0.25) * 2);
  const rsrp5 = -79 + Math.round(Math.cos(tick * 0.3) * 2);
  const rxBps = Math.round((24.8 + Math.sin(tick * 0.6) * 8.4) * 1_000_000);
  const txBps = Math.round((4.2 + Math.cos(tick * 0.5) * 1.4) * 1_000_000);
  const ping = Math.round((19 + Math.sin(tick * 0.7) * 3.5) * 10) / 10;

  return {
    ts: nowTs(),
    primary_b: '3',
    band_disp: 'B3 + B1 + n77 + n40',
    locked_summary: 'B3 + B1 + n77 + n40',
    rsrp_str: `${rsrp4}dBm`,
    rsrq_str: '-8dB',
    sinr_str: `${sinr4}dB`,
    rsrp_4g_num: rsrp4,
    rsrq_4g_num: -8,
    sinr_4g_num: sinr4,
    rsrp_5g: `${rsrp5}dBm`,
    rsrq_5g: '-7dB',
    sinr_5g: `${sinr5}dB`,
    rsrp_5g_num: rsrp5,
    sinr_5g_num: sinr5,
    nr_active: true,
    rsrp_4g_norm: Math.max(0, Math.min(1, (rsrp4 + 125) / 60)),
    sinr_4g_norm: Math.max(0, Math.min(1, (sinr4 + 5) / 35)),
    rsrp_5g_norm: Math.max(0, Math.min(1, (rsrp5 + 125) / 60)),
    sinr_5g_norm: Math.max(0, Math.min(1, (sinr5 + 5) / 35)),
    cell_id: '42001894',
    pci: '142',
    earfcn: '1650',
    distance: 'Tower fairly close',
    congestion: 'Not congested, very fast',
    congestion_color: '#10B981',
    congestion_level: 'low',
    quality: 'Excellent for gaming and downloads',
    quality_color: '#10B981',
    quality_grade: 'excellent',
    is_endc: true,
    tech_badge: '5G EN-DC',
    lte_pcell: { band_label: 'B3', dl_bw_mhz: 20, ri: '4', cqi: '14', down_mcs: '25', downlink_mod: '256QAM' },
    lte_scells: [{ band_label: 'B1', dl_bw_mhz: 15, ri: '2', cqi: '12' }],
    nr_pcell: { band_label: 'n77', dl_bw_mhz: 100, ri: '4', cqi: '15', down_mcs: '27', downlink_mod: '256QAM' },
    nr_scells: [{ band_label: 'n40', dl_bw_mhz: 80, ri: '4', cqi: '13' }],
    rx_speed: rxBps,
    tx_speed: txBps,
    rx_formatted: `${(rxBps / 1_000_000).toFixed(1)} MB/s`,
    tx_formatted: `${(txBps / 1_000_000).toFixed(1)} MB/s`,
    total_statistics: 184_510_029_312,
    neighbors: {
      lte: [
        { band: 'B3', pci: '142', earfcn: '1650', rsrp: '-86dBm', rsrq: '-8dB', sinr: '18dB' },
        { band: 'B1', pci: '145', earfcn: '300', rsrp: '-91dBm', rsrq: '-10dB', sinr: '13dB' },
        { band: 'B40', pci: '204', earfcn: '39150', rsrp: '-94dBm', rsrq: '-12dB', sinr: '9dB' },
        { band: 'B28', pci: '88', earfcn: '9460', rsrp: '-79dBm', rsrq: '-14dB', sinr: '4dB' },
      ],
      nr: [
        { band: 'n77', pci: '512', arfcn: '646656', rsrp: '-79dBm', rsrq: '-7dB', sinr: '24dB' },
        { band: 'n40', pci: '514', arfcn: '466000', rsrp: '-84dBm', rsrq: '-9dB', sinr: '19dB' },
      ],
    },
    rf_detail: '[EN-DC]  |  LTE: B3(20MHz)+B1(15MHz)  |  NR: n77(100MHz)+n40(80MHz)  |  RI:4 CQI:14 256QAM MCS:25',
    ping_ms: ping,
    plmn: '42001',
    cell: { enb: 164069, sector: 38, lte_mhz: 1850, nr_mhz: 3699.8, operator: 'STC' },
  };
}

/** Invented readings with a daily rhythm, a gap and a few events, so every part of the Monitor tab shows. */
function makeHistory(hours: number, quotaGb: number, quotaDay: number): HistoryData {
  const to = Math.floor(Date.now() / 1000);
  const step = Math.max(1, Math.floor((hours * 3600) / 240));
  const from = to - hours * 3600;
  const wave = (ts: number) => Math.sin(((ts % 86400) / 86400) * Math.PI * 2);
  const rows = Array.from({ length: 240 }, (_, i) => from + i * step)
    .filter((_, i) => i < 150 || i > 162)
    .map((ts, i) => ({
      t: ts,
      rsrp4: Math.round((-87 + wave(ts) * 4 + Math.sin(i * 1.7) * 1.5) * 10) / 10,
      rsrq4: -9,
      sinr4: Math.round((15 + wave(ts) * 5 + Math.cos(i * 1.3)) * 10) / 10,
      rsrp5: i > 60 && i < 75 ? null : Math.round((-80 + wave(ts) * 3 + Math.cos(i) * 1.2) * 10) / 10,
      sinr5: i > 60 && i < 75 ? null : Math.round((21 + wave(ts) * 4 + Math.sin(i)) * 10) / 10,
      ping: Math.round((28 - wave(ts) * 9 + Math.abs(Math.sin(i * 2.1)) * 6) * 10) / 10,
      rx: Math.round(6e6 + Math.abs(Math.sin(i / 9)) * 2.4e7),
      tx: Math.round(1e6 + Math.abs(Math.cos(i / 7)) * 4e6),
    }));
  const days = Array.from({ length: 16 }, (_, i) => ({
    day: new Date((to - (15 - i) * 86400) * 1000).toISOString().slice(0, 10),
    bytes: Math.round((18 + Math.abs(Math.sin(i * 1.1)) * 34) * 1e9),
  }));
  return {
    hours,
    profile: 'TP-Link NX600',
    series: { from, to, step, rows },
    by_hour: Array.from({ length: 24 }, (_, hour) => ({
      hour,
      ping: Math.round((30 + Math.sin(((hour - 14) / 24) * Math.PI * 2) * 14) * 10) / 10,
      sinr4: Math.round(15 - Math.sin(((hour - 14) / 24) * Math.PI * 2) * 4),
      n: 200,
    })),
    cells: [
      { cell: '42001894', pci: '142', band: 'B3 + B1 + n77 + n40', share: 81.4, rsrp4: -86.2, sinr4: 17.1, rsrp5: -79.4, ping: 21.3, last: to },
      { cell: '42001895', pci: '145', band: 'B1 + n78', share: 14.2, rsrp4: -92.8, sinr4: 11.5, rsrp5: -88.1, ping: 29.8, last: to - 9000 },
      { cell: '42001640', pci: '88', band: 'B28', share: 4.4, rsrp4: -101.3, sinr4: 3.2, rsrp5: null, ping: 58.4, last: to - 40000 },
    ],
    events: [
      { ts: to - 1800, kind: 'nr_back', detail: '', seconds: null },
      { ts: to - 2600, kind: 'nr_lost', detail: '', seconds: null },
      { ts: to - 9000, kind: 'cell', detail: 'PCI 145 → 142', seconds: null },
      { ts: to - 21000, kind: 'outage', detail: '', seconds: 74 },
      { ts: to - 30000, kind: 'guard', detail: 'B3 + n77', seconds: null },
      { ts: to - 41000, kind: 'band', detail: 'B28 → B3 + B1 + n77 + n40', seconds: null },
    ],
    speedtests: [
      { ts: to - 4000, dl: 349.1, ul: 49.2, ping: 19.2, jitter: 1.8, loaded: 28.6, band: 'B3 + B1 + n77 + n40', provider: 'Cloudflare' },
      { ts: to - 52000, dl: 212.7, ul: 38.4, ping: 27.9, jitter: 4.1, loaded: 71.2, band: 'B1 + n78', provider: 'Cloudflare' },
    ],
    usage: {
      today: days[15].bytes,
      month: days.reduce((sum, d) => sum + d.bytes, 0),
      days,
      since: days[0].day,
      length: 31,
      quota_gb: quotaGb,
      quota_day: quotaDay,
    },
  };
}

export function installDevMockBridge(): PyWebViewApi {
  let logSeq = 10;
  let tick = 1;
  let lang: LangCode = (new URLSearchParams(window.location.search).get('lang') as LangCode) || 'en';
  if (!['en', 'ar', 'es'].includes(lang)) lang = 'en';

  let profiles: Record<string, ProfileEntry> = {
    'TP-Link NX600': { model: 'TP-Link Archer NX600 (5G)', ip: '192.168.1.1', password: 'demo-password' },
    'Brovi H155-383': { model: 'Brovi H155-383 (5G)', ip: '192.168.8.1', password: 'demo-password' },
    'ZTE MC888 Pro': { model: 'ZTE MC888 / MC888 Pro (5G)', ip: '192.168.0.1', password: 'demo-password' },
  };
  let activeProfile = 'TP-Link NX600';
  let customPresets: CustomPreset[] = [
    { name: 'STC Riyadh 5G+', bands_4g: [1, 3], bands_5g: [40, 77], mode: '00', summary: 'B1 + B3 + n40 + n77' },
  ];
  let telemetryEnabled = false;
  let alignTimer: number | null = null;
  let activeEngine: 'tplink' | 'huawei' | 'zte' = 'tplink';
  let isConnected = true;
  let currentIp = '192.168.1.1';
  let liveInterval = 5;
  let quota = { gb: 800, day: 1 };
  let schedule: ScheduleItem[] = [
    { id: 'a1', time: '04:30', days: [0, 1, 2, 3, 4, 5, 6], action: 'reboot', enabled: true, label: '', lte_hex: 'AUTO', mode: '00', nr_bands: [] },
    { id: 'a2', time: '20:00', days: [3, 4], action: 'preset', enabled: true, label: 'B3 + n78', lte_hex: '4', mode: '00', nr_bands: [78] },
  ];
  let desktop: DesktopOptions = {
    notify: true, tray: true, close_to_tray: false, start_with_windows: false, auto_connect: false, check_updates: true,
  };
  const demoLock = {
    label: 'B3 + n77', is_auto: false, armed: true, differs: true,
    last: { lte_hex: '4', mode: '00', nr_bands: [78], label: 'B3 + n78' },
  };

  const logPush = (text: string) => {
    logSeq += 1;
    emit('log', { id: logSeq, ts: nowTs(), text });
  };

  const capsFor = (eng: 'tplink' | 'huawei' | 'zte') =>
    eng === 'tplink'
      ? {
          cell_lock: false,
          cell_lock_code: 'INCLUDE_LTE_CELL_LOCK=0',
          cell_lock_reason: 'Cell lock is disabled on TP-Link NX600 firmware (INCLUDE_LTE_CELL_LOCK=0) and is not supported.',
          dmz_upnp: false,
          dmz_upnp_reason: 'DMZ and UPnP writes are not supported on TP-Link yet (unverified firmware schema).',
          sim_pin_write: false,
          sim_pin_reason: 'SIM PIN/PUK changes are not supported on TP-Link yet (read-only SIM status only).',
          native_band_scan: true,
          ca_test: true,
          antenna_modes: ['internal', 'external'],
          sms_send: true,
          neighbors: false,
          fullcone_nat: true,
          wifi_5ghz: true,
          iqos_check: true,
          ssh_pro_health: true,
          band_guard: true,
        }
      : eng === 'huawei'
        ? {
            cell_lock: false,
            cell_lock_code: '100003',
            cell_lock_reason: 'Huawei/Brovi firmware blocked cell lock with error 100003 (permission gated on this firmware).',
            dmz_upnp: true,
            dmz_upnp_reason: '',
            sim_pin_write: true,
            sim_pin_reason: '',
            native_band_scan: false,
            ca_test: false,
            antenna_modes: ['auto', 'internal', 'external'],
            sms_send: true,
            neighbors: true,
            ussd: true,
            band_guard: true,
          }
        : {
            cell_lock: true,
            cell_lock_code: '',
            cell_lock_reason: '',
            dmz_upnp: true,
            dmz_upnp_reason: '',
            sim_pin_write: true,
            sim_pin_reason: '',
            native_band_scan: false,
            ca_test: false,
            antenna_modes: ['auto', 'internal', 'external', 'mix'],
            sms_send: true,
            neighbors: false,
            band_guard: true,
            cell_lock_warning: 'On some ZTE firmware a cell lock can only be removed with a factory reset.',
          };

  const seedInitial = () => {
    // Pre-populate realistic demo results for QA inspection across every tab
    emit('native_scan', {
      target: '5g',
      bands: [
        { band: 'N77', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
        { band: 'N40', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
        { band: 'N78', rat: '5G', operator: 'Mobily', plmn: '42003', current_isp: false },
        { band: 'N41', rat: '5G', operator: 'Zain', plmn: '42004', current_isp: false },
      ],
      summary: 'Native 5G band scan found 4 band(s): N77, N40, N78, N41',
      error: null,
    });
    emit('operator_radar', {
      target: '4g+5g',
      current_isp: [
        { band: 'B3', rat: '4G', operator: 'STC', plmn: '42001', current_isp: true },
        { band: 'B1', rat: '4G', operator: 'STC', plmn: '42001', current_isp: true },
        { band: 'N77', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
        { band: 'N78', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
      ],
      other_carriers: [
        { band: 'B38', rat: '4G', operator: 'Mobily', plmn: '42003', current_isp: false },
        { band: 'N78', rat: '5G', operator: 'Mobily', plmn: '42003', current_isp: false },
        { band: 'N41', rat: '5G', operator: 'Zain', plmn: '42004', current_isp: false },
      ],
    });
    emit('dns_bench', {
      rows: [
        { name: 'Router DNS', ip: '192.168.1.1', avg_ms: 34.7, min_ms: 31.2, fail_pct: 0, is_router: true, recommended: true },
        { name: 'OpenDNS', ip: '208.67.222.222', avg_ms: 61.4, min_ms: 58.0, fail_pct: 0, is_router: false, recommended: false },
        { name: 'Quad9', ip: '9.9.9.9', avg_ms: 74.2, min_ms: 70.1, fail_pct: 0, is_router: false, recommended: false },
        { name: 'Google', ip: '8.8.8.8', avg_ms: 84.2, min_ms: 81.0, fail_pct: 0, is_router: false, recommended: false },
        { name: 'Cloudflare', ip: '1.1.1.1', avg_ms: 87.1, min_ms: 83.4, fail_pct: 0, is_router: false, recommended: false },
      ],
    });
    emit('ipv4_ipv6', {
      ipv6_available: true,
      colo: 'RUH',
      ipv4_ping_ms: 48.2,
      ipv6_ping_ms: 41.5,
      ipv4_mbps: 104.2,
      ipv6_mbps: 198.4,
      speedup_ratio: 1.9,
    });
    emit('mtu_probe', { host: '1.1.1.1', mtu: 1280, tested: [] });
    emit('wifi_5ghz', {
      supported: true,
      channel: '44',
      auto_channel: false,
      bandwidth: '80MHz',
      tx_power: '100%',
      mu_mimo: true,
      ofdma: false,
      twt: false,
      bss_color: true,
      txbf: true,
      weak_count: 1,
      clients: [
        { hostname: 'Meta Quest 3S', mac_masked: 'A4:C1:**:**:9E:12', rssi_dbm: -77, dl_phy_mbps: 144, ul_phy_mbps: 1, weak_signal: true },
        { hostname: 'Gaming-PC', mac_masked: 'D8:3A:**:**:4F:09', rssi_dbm: -52, dl_phy_mbps: 1201, ul_phy_mbps: 960, weak_signal: false },
      ],
    });
    emit('nat_cgnat', {
      ok: true,
      nat_type: 'Symmetric (ISP CGNAT Detected)',
      cgnat_detected: true,
      public_ip_masked: '2.90.x.x',
      ports: [41822, 52910],
    });
    emit('tower_scan', {
      rows: [
        { band: 'B3 (1800 MHz)', b_num: '3', score: -64.2, rsrp: '-86dBm', rsrq: '-8dB', sinr: '18dB', pci: '142', earfcn: '1650', ping_ms: 19, distance: 'Tower fairly close', congestion: 'Not congested, very fast', level: 'low' },
        { band: 'B1 (2100 MHz)', b_num: '1', score: -74.6, rsrp: '-91dBm', rsrq: '-10dB', sinr: '13dB', pci: '145', earfcn: '300', ping_ms: 23, distance: 'Tower fairly close', congestion: 'Not congested, very fast', level: 'low' },
        { band: 'B40 (2300 MHz)', b_num: '40', score: -88.2, rsrp: '-94dBm', rsrq: '-12dB', sinr: '9dB', pci: '204', earfcn: '39150', ping_ms: 31, distance: 'Tower at medium distance', congestion: 'Moderately congested', level: 'medium' },
        { band: 'B28 (700 MHz)', b_num: '28', score: -89.4, rsrp: '-79dBm', rsrq: '-14dB', sinr: '4dB', pci: '88', earfcn: '9460', ping_ms: 48, distance: 'Tower very close', congestion: 'Very congested, heavy load', level: 'high' },
      ],
      summary: 'Best bands: B3 + B1 + B40 (best PCI: 142)',
      done: true,
    });
    emit('speed', {
      mbps: 349.1,
      ul_mbps: 49.2,
      progress: 1,
      idle_ping: 19.2,
      jitter: 1.8,
      loaded_ping: 28.6,
      delta_ms: 9.4,
      loss_pct: 0,
      provider: 'Cloudflare',
      grade: 'excellent, stays stable under load',
      grade_letter: 'A',
      grade_level: 'low',
      done: true,
    });
    emit('ping_matrix', {
      rows: [
        { label: 'Cloudflare ME (Riyadh/Doha)', ip: '1.1.1.1', region: 'ME', avg_ms: 18.4, jitter_ms: 1.2, loss_pct: 0 },
        { label: 'AWS Bahrain (me-south-1)', ip: '15.185.32.254', region: 'ME', avg_ms: 21.7, jitter_ms: 1.6, loss_pct: 0 },
        { label: 'AWS UAE (me-central-1)', ip: '3.28.0.1', region: 'ME', avg_ms: 29.1, jitter_ms: 2.3, loss_pct: 0 },
        { label: 'Google DNS (Anycast)', ip: '8.8.8.8', region: 'Global', avg_ms: 24.5, jitter_ms: 1.9, loss_pct: 0 },
        { label: 'Valve Frankfurt (EU)', ip: '155.133.226.71', region: 'EU', avg_ms: 88.2, jitter_ms: 3.4, loss_pct: 0 },
      ],
      ts: nowTs(),
    });
    emit('benchmark', {
      kind: 'ping',
      rows: [
        { bands: 'B3 + n77 + n78', mask: '4', nr_bands: [77, 78], ping_ms: 18.4, jitter_ms: 1.4, mbps: 349.1, ul_mbps: 49.2, score: 89.4 },
        { bands: 'B1 + B3 + B40 + n77 + n78', mask: '8000000005', nr_bands: [77, 78], ping_ms: 21.1, jitter_ms: 1.9, mbps: 338.0, ul_mbps: 44.5, score: 84.1 },
        { bands: 'B28 + B3 + n40 + n77 + n78', mask: '8000004', nr_bands: [40, 77, 78], ping_ms: 24.5, jitter_ms: 2.2, mbps: 295.0, ul_mbps: 52.8, score: 81.2 },
      ],
      done: true,
    });
    emit('sim_status', {
      state: 'ready',
      label: 'SIM ready ✓',
      full: 'SIM ready ✓  |  PIN tries left: 3, PUK: 10',
      color: '#10B981',
      pin_tries: '3',
      puk_tries: '10',
      simlock: { locked: false, tries: '10', text: 'Network lock: off (unlocked) ✓' },
    });
    emit('sms_list', {
      messages: [
        { id: '2', unread: true, phone: '900', date: '2026-12-07 06:42:10', content: 'Your 5G Home Unlimited plan is active. Next renewal: 2027-01-05.' },
        { id: '1', unread: false, phone: 'STC-Care', date: '2026-12-05 18:15:02', content: 'Scheduled tower maintenance completed in your area.' },
      ],
    });
    // Seed 24-point sparkline history
    for (let i = 0; i < 24; i += 1) {
      emit('signal', makeSignal(i));
    }
  };

  window.__mawjaDevSeed = seedInitial;

  const api: PyWebViewApi = {
    async get_bootstrap() {
      const boot: BootstrapData = {
        app_name: 'Mawja',
        version: '7.0.0',
        repo_url: 'https://github.com/ds1s1s1/ds1-router-lock',
        issues_url: 'https://github.com/ds1s1s1/ds1-router-lock/issues/new',
        language: lang,
        dir: lang === 'ar' ? 'rtl' : 'ltr',
        languages: { en: 'English', ar: 'العربية', es: 'Español' },
        translations: { en: {}, ar: AR_SAMPLE, es: {} },
        models: {
          'TP-Link Archer NX600 (5G)': { type: 'tplink', default_ip: '192.168.1.1', auto_hex: 'AUTO', net_band: '0', nr_auto: 'AUTO' },
          'TP-Link Archer NX200 v2.0 (5G)': { type: 'tplink', default_ip: '192.168.1.1', auto_hex: 'AUTO', net_band: '0', nr_auto: 'AUTO' },
          'Brovi H155-383 (5G)': { type: 'brovi_new', default_ip: '192.168.8.1', auto_hex: '7a0080800d5', net_band: '3fffffff', nr_auto: '7fffffffffffffff' },
          'ZTE MC888 / MC888 Pro (5G)': { type: 'zte', default_ip: '192.168.0.1', auto_hex: '0xA3E2AB0908DF', net_band: '0', nr_auto: '0' },
        },
        presets: [
          { bands: 'B3 + n77 + n78', mask: '4', nr_bands: [77, 78], desc: 'Fastest 5G download on STC (349-378 Mbps verified)' },
          { bands: 'B1 + B3 + B40 + n77 + n78', mask: '8000000005', nr_bands: [77, 78], desc: 'High-balance 5G CA with low bufferbloat' },
          { bands: 'B28 + B3 + n40 + n77 + n78', mask: '8000004', nr_bands: [40, 77, 78], desc: '5G CA preserving high upload with B28 anchor' },
          { bands: 'B1 + B3', mask: '5', desc: 'Balanced 2-band CA for gaming' },
          { bands: 'Auto', mask: 'AUTO', desc: 'All bands and CA, automatic' },
        ],
        custom_presets: customPresets,
        bands_4g: [
          { label: 'B28', num: 28, freq_mhz: '700', tier: 'low' },
          { label: 'B20', num: 20, freq_mhz: '800', tier: 'low' },
          { label: 'B5', num: 5, freq_mhz: '850', tier: 'low' },
          { label: 'B8', num: 8, freq_mhz: '900', tier: 'low' },
          { label: 'B3', num: 3, freq_mhz: '1800', tier: 'mid' },
          { label: 'B1', num: 1, freq_mhz: '2100', tier: 'mid' },
          { label: 'B40', num: 40, freq_mhz: '2300', tier: 'high' },
          { label: 'B41', num: 41, freq_mhz: '2500', tier: 'high' },
          { label: 'B7', num: 7, freq_mhz: '2600', tier: 'high' },
          { label: 'B38', num: 38, freq_mhz: '2600', tier: 'high' },
          { label: 'B66', num: 66, freq_mhz: '1700', tier: 'mid', extra: true },
          { label: 'B71', num: 71, freq_mhz: '600', tier: 'low', extra: true },
        ],
        bands_5g: [
          { label: 'n28', num: 28, freq_mhz: '700', tier: 'low' },
          { label: 'n3', num: 3, freq_mhz: '1800', tier: 'mid' },
          { label: 'n1', num: 1, freq_mhz: '2100', tier: 'mid' },
          { label: 'n40', num: 40, freq_mhz: '2300', tier: 'high' },
          { label: 'n41', num: 41, freq_mhz: '2500', tier: 'high' },
          { label: 'n38', num: 38, freq_mhz: '2600', tier: 'high' },
          { label: 'n77', num: 77, freq_mhz: '3500', tier: '5g' },
          { label: 'n78', num: 78, freq_mhz: '3500', tier: '5g' },
        ],
        network_modes: [
          { code: '00', desc: '5G and 4G' },
          { code: '03', desc: '4G only' },
          { code: '08', desc: '5G SA only' },
        ],
        antenna_modes: [
          { name: 'Auto', key: 'auto', desc: 'Automatic' },
          { name: 'External', key: 'external', desc: 'External antenna' },
          { name: 'Internal', key: 'internal', desc: 'Internal antenna' },
          { name: 'MIX', key: 'mix', desc: 'Internal + external' },
        ],
        dns_presets: [
          { dns1: null, dns2: null, desc: "Back to the router's default" },
          { dns1: '1.1.1.1', dns2: '1.0.0.1', desc: 'Cloudflare, fast for gaming' },
          { dns1: '8.8.8.8', dns2: '8.8.4.4', desc: 'Google, stable worldwide' },
          { dns1: '208.67.222.222', dns2: '208.67.220.220', desc: 'OpenDNS, fast fallback in KSA' },
          { dns1: '9.9.9.9', dns2: '149.112.112.112', desc: 'Quad9, blocks malicious sites' },
        ],
        ping_servers: [
          { label: 'Cloudflare Middle East (1.1.1.1)', ip: '1.1.1.1' },
          { label: 'AWS Bahrain Gaming (15.185.32.254)', ip: '15.185.32.254' },
          { label: 'Valve Europe Frankfurt (155.133.226.71)', ip: '155.133.226.71' },
        ],
        ping_matrix_servers: [],
        is_admin: false,
        profiles,
        active_profile: activeProfile,
        settings: { language: lang, telemetry_enabled: telemetryEnabled },
        telemetry_endpoint_configured: false,
        local_ip: '192.168.1.104',
        connection: {
          connected: true,
          status: 'connected',
          engine: activeEngine,
          model: 'TP-Link Archer NX600 (5G)',
          ip: '192.168.1.1',
          device_info: { model_name: 'Archer NX200 v2.0', hardware_version: 'v2.0', software_version: '1.3.0 3.0.0 v60e0.0' },
          capabilities: capsFor(activeEngine),
          lock: demoLock,
        },
        live_intervals: [0, 2, 5, 10, 30, 60],
        live_interval: liveInterval,
        schedule,
        desktop,
        signal: makeSignal(24),
        task: { busy: false, label: '', progress: null },
        watchdogs: {
          auto_reattach: true,
          ca_keepalive: true,
          safe_lock: true,
          band_guard: true,
          ping_guard: false,
          guard_5g: true,
          auto_pin: false,
          ping_limit_ms: 95,
          ping_server_label: 'Cloudflare Middle East (1.1.1.1)',
          alignment_active: false,
          alignment_sound: true,
        },
        logs: [
          { id: 1, ts: '07:19:01', text: 'Ready (7.0.0). Connected to TP-Link Archer NX600 (5G) [DEV MOCK].' },
          { id: 2, ts: '07:19:02', text: '[TP-Link] Authenticated via TPLinkEXClient (user=user, session reused).' },
          { id: 3, ts: '07:19:03', text: 'EN-DC active: LTE B3(20MHz)+B1(15MHz) + NR n77(100MHz)+n40(80MHz).' },
        ],
      };
      window.setTimeout(seedInitial, 40);
      window.setInterval(() => {
        if (!isConnected) return;
        tick += 1;
        emit('signal', makeSignal(24 + tick));
      }, 3000);
      return { ok: true, data: boot, error: null };
    },
    async save_profile(name, model, ip, password) {
      profiles = { ...profiles, [name]: { model, ip, password } };
      activeProfile = name;
      logPush(`Profile saved: ${name}`);
      return { ok: true, data: { profiles, active_profile: activeProfile }, error: null };
    },
    async rename_profile(oldName, newName) {
      const next: Record<string, ProfileEntry> = {};
      for (const [k, v] of Object.entries(profiles)) next[k === oldName ? newName : k] = v;
      profiles = next;
      if (activeProfile === oldName) activeProfile = newName;
      logPush(`Profile renamed: ${oldName} -> ${newName}`);
      return { ok: true, data: { profiles, active_profile: activeProfile }, error: null };
    },
    async delete_profile(name) {
      const next = { ...profiles };
      delete next[name];
      profiles = next;
      activeProfile = Object.keys(profiles)[0] || '';
      return { ok: true, data: { profiles, active_profile: activeProfile }, error: null };
    },
    async save_custom_preset(name, b4, b5, mode = '00') {
      const summary = [...b4.map((x) => `B${x}`), ...b5.map((x) => `n${x}`)].join(' + ');
      customPresets = [...customPresets.filter((p) => p.name !== name), { name, bands_4g: b4, bands_5g: b5, mode, summary }];
      logPush(`Saved custom preset: ${name} (${summary})`);
      return { ok: true, data: { custom_presets: customPresets }, error: null };
    },
    async delete_custom_preset(name) {
      customPresets = customPresets.filter((p) => p.name !== name);
      return { ok: true, data: { custom_presets: customPresets }, error: null };
    },
    async set_language(next) {
      lang = (['en', 'ar', 'es'].includes(next) ? next : 'en') as LangCode;
      return { ok: true, data: { language: lang, dir: lang === 'ar' ? 'rtl' : 'ltr' }, error: null };
    },
    async set_telemetry_enabled(en) {
      telemetryEnabled = en;
      logPush(en ? 'Anonymous crash reporting enabled (opt-in).' : 'Anonymous crash reporting disabled.');
      return { ok: true, data: { telemetry_enabled: en }, error: null };
    },
    async send_diagnostic_report() {
      emit('toast', { message: 'Telemetry endpoint is not configured yet (demo mode).', level: 'warn' });
      return { ok: true, data: { sent: false, reason: 'endpoint_not_configured', fingerprint: 'a4c91f02e81b7304' }, error: null };
    },
    async copy_diagnostic_report() {
      return { ok: true, data: { report: '=== Mawja 7.0.0 diagnostic report ===\nCell: (hidden)\nModel: NX600\n', copied: true }, error: null };
    },
    async open_external_url() {
      return { ok: true, data: { opened: true }, error: null };
    },
    async clear_logs() {
      return { ok: true, data: { cleared: true }, error: null };
    },
    async connect(model, ip) {
      isConnected = true;
      currentIp = ip || currentIp;
      activeEngine = model.includes('Brovi') ? 'huawei' : model.includes('ZTE') ? 'zte' : 'tplink';
      const device_info = activeEngine === 'tplink'
        ? { model_name: 'Archer NX200 v2.0', hardware_version: 'v2.0', software_version: '1.3.0 3.0.0 v60e0.0' }
        : undefined;
      emit('connection', { connected: true, status: 'connected', engine: activeEngine, model, ip: currentIp, device_info, capabilities: capsFor(activeEngine), lock: demoLock });
      emit('signal', makeSignal(25));
      logPush(`Connected to ${model} (${currentIp}) [DEV MOCK].`);
      return { ok: true, data: { connecting: true }, error: null };
    },
    async disconnect() {
      isConnected = false;
      emit('connection', { connected: false, status: 'disconnected', engine: null, model: null, ip: currentIp, capabilities: capsFor('tplink') });
      emit('signal', null);
      return { ok: true, data: { connected: false }, error: null };
    },
    async reboot() {
      emit('toast', { message: 'Reboot command simulated.', level: 'warn' });
      return { ok: true, data: { started: true }, error: null };
    },
    async refresh_signal() {
      tick += 1;
      emit('signal', makeSignal(24 + tick));
      return { ok: true, data: makeSignal(24 + tick), error: null };
    },
    async reattach_wan() {
      emit('task_status', { busy: true, label: 'Reconnecting WAN...', progress: 0.5 });
      window.setTimeout(() => {
        emit('task_status', { busy: false, label: '', progress: null });
        emit('toast', { message: 'WAN reattached and DNS flushed.', level: 'success' });
      }, 600);
      return { ok: true, data: { started: true }, error: null };
    },
    async apply_band_preset(mask) {
      logPush(`Applied preset mask ${mask} [DEV MOCK].`);
      emit('toast', { message: 'Preset locked and CA refreshed.', level: 'success' });
      return { ok: true, data: { started: true }, error: null };
    },
    async apply_custom_bands(b4, b5) {
      logPush(`Locked custom bands 4G:[${b4.join(',')}] 5G:[${b5.join(',')}] [DEV MOCK].`);
      emit('toast', { message: 'Bands locked and CA refreshed.', level: 'success' });
      return { ok: true, data: { started: true }, error: null };
    },
    async run_native_band_scan(target) {
      emit('task_status', { busy: true, label: `${target.toUpperCase()}: SEARCHING (1/3)`, progress: 0.35 });
      window.setTimeout(() => {
        emit('task_status', { busy: false, label: '', progress: null });
        emit('native_scan', {
          target,
          bands: target === '4g'
            ? [
                { band: 'B3', rat: '4G', operator: 'STC', plmn: '42001', current_isp: true },
                { band: 'B1', rat: '4G', operator: 'STC', plmn: '42001', current_isp: true },
                { band: 'B40', rat: '4G', operator: 'STC', plmn: '42001', current_isp: true },
                { band: 'B28', rat: '4G', operator: 'Mobily', plmn: '42003', current_isp: false },
              ]
            : [
                { band: 'N77', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
                { band: 'N40', rat: '5G', operator: 'STC', plmn: '42001', current_isp: true },
                { band: 'N78', rat: '5G', operator: 'Mobily', plmn: '42003', current_isp: false },
              ],
          summary: `Native ${target.toUpperCase()} scan complete`,
          error: null,
        });
      }, 650);
      return { ok: true, data: { started: true }, error: null };
    },
    async run_smart_band_optimizer() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_ca_test() {
      emit('ca_test', { summary: '4G dual CA: available ✓  |  4G+5G: available ✓', combo: 'B3+B1 + n77+n40', n4: 2, n5: 2 });
      return { ok: true, data: { started: true }, error: null };
    },
    async scan_towers() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async scan_neighbors() {
      const s = makeSignal(tick);
      emit('neighbors', s.neighbors);
      return { ok: true, data: s.neighbors, error: null };
    },
    async apply_cell_lock() {
      return { ok: false, data: null, error: 'Cell lock blocked by firmware guard.' };
    },
    async run_speedtest() {
      let step = 0;
      const iv = window.setInterval(() => {
        step += 1;
        const p = Math.min(1, step / 6);
        emit('speed', { mbps: Math.round((210 + p * 140) * 10) / 10, ul_mbps: 49.2, progress: p, idle_ping: 18.4, jitter: 1.4, provider: 'Cloudflare', done: p >= 1 });
        if (p >= 1) window.clearInterval(iv);
      }, 150);
      return { ok: true, data: { started: true }, error: null };
    },
    async run_bufferbloat() {
      emit('speed', { mbps: 349.1, ul_mbps: 49.2, progress: 1, idle_ping: 18.2, jitter: 1.5, loaded_ping: 22.4, delta_ms: 4.2, loss_pct: 0, provider: 'Cloudflare', grade: 'excellent, stays stable under load', grade_letter: 'A+', grade_level: 'low', done: true });
      return { ok: true, data: { started: true }, error: null };
    },
    async run_ping_matrix() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_ping_benchmark() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_speed_benchmark() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_antenna_benchmark() {
      emit('antenna_bench', {
        rows: [
          { mode: 'external', dl_mbps: 349.1, ul_mbps: 49.2, ping_ms: 19.2, rsrp_5g: '-79dBm', sinr_5g: '20.3dB', score: 89.4 },
          { mode: 'internal', dl_mbps: 347.5, ul_mbps: 17.7, ping_ms: 21.8, rsrp_5g: '-85dBm', sinr_5g: '15.1dB', score: 74.2 },
        ],
        done: true,
      });
      return { ok: true, data: { started: true }, error: null };
    },
    async detect_nat_cgnat() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async get_fullcone_nat() {
      return { ok: true, data: { supported: true, enabled: false }, error: null };
    },
    async set_fullcone_nat(enable) {
      return { ok: true, data: { enabled: Boolean(enable) }, error: null };
    },
    async run_dns_benchmark() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_ipv4_vs_ipv6() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async run_mtu_probe() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async get_wifi_5ghz_health() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async set_wifi_5ghz_settings(ofdma, bandwidth, channel) {
      emit('wifi_5ghz', {
        supported: true,
        channel: channel || '44',
        auto_channel: channel === 'Auto',
        bandwidth: bandwidth || '80MHz',
        tx_power: '100%',
        mu_mimo: true,
        ofdma: ofdma ?? true,
        twt: false,
        bss_color: true,
        txbf: true,
        weak_count: 1,
        clients: [
          { hostname: 'Meta Quest 3S', mac_masked: 'A4:C1:**:**:9E:12', rssi_dbm: -77, dl_phy_mbps: 144, ul_phy_mbps: 1, weak_signal: true },
        ],
      });
      return { ok: true, data: { started: true }, error: null };
    },
    async set_pro_ssh_enabled(enabled) {
      return { ok: true, data: { pro_ssh_enabled: Boolean(enabled) }, error: null };
    },
    async run_ssh_hardware_health() {
      emit('ssh_health', {
        max_c: 64.2,
        cpu_pct: 14.5,
        hwnat_sessions: 412,
        qdisc: 'fq_codel',
        verdict: 'router_healthy',
        verdict_text: 'Router hardware is healthy — current ceiling is tower RF (SINR/RBs), not device thermals or CPU.',
      });
      return { ok: true, data: { started: true }, error: null };
    },
    async start_gateway_hunter() {
      emit('toast', { message: 'Found a good gateway, ping: 18.4ms', level: 'success' });
      return { ok: true, data: { started: true }, error: null };
    },
    async set_watchdog(name, enabled) {
      logPush(`Watchdog ${name} -> ${enabled ? 'ON' : 'OFF'}`);
      return { ok: true, data: { name, enabled }, error: null };
    },
    async set_antenna_mode(mode) {
      logPush(`Antenna mode set to ${mode} [DEV MOCK].`);
      emit('toast', { message: `Antenna mode: ${mode}`, level: 'success' });
      return { ok: true, data: { started: true, mode }, error: null };
    },
    async toggle_alignment_mode(enable) {
      if (alignTimer) {
        window.clearInterval(alignTimer);
        alignTimer = null;
      }
      const active = Boolean(enable);
      if (active) {
        let a = 0;
        let peakR = -86;
        let peakS = 18;
        const push = () => {
          a += 1;
          const r = -86 + Math.round(Math.sin(a * 0.7) * 5);
          const s = 18 + Math.round(Math.cos(a * 0.6) * 4);
          if (r > peakR) peakR = r;
          if (s > peakS) peakS = s;
          emit('alignment', {
            active: true,
            rsrp_str: `${r}dBm`,
            sinr_str: `${s}dB`,
            baseline_rsrp: -86,
            baseline_sinr: 18,
            delta_rsrp: r - -86,
            delta_sinr: s - 18,
            peak_rsrp: peakR,
            peak_sinr: peakS,
            norm_rsrp: (r + 125) / 60,
            norm_sinr: (s + 5) / 35,
            peak_rsrp_norm: (peakR + 125) / 60,
            peak_sinr_norm: (peakS + 5) / 35,
          });
        };
        push();
        alignTimer = window.setInterval(push, 900);
      } else {
        emit('alignment', { active: false });
      }
      return { ok: true, data: { active, sound: true }, error: null };
    },
    async apply_gaming_nat() {
      return { ok: false, data: null, error: 'DMZ/UPnP guarded on TP-Link NX600.' };
    },
    async apply_windows_dns() {
      emit('toast', { message: 'DNS update simulated (non-admin warning visible).', level: 'warn' });
      return { ok: true, data: { started: true }, error: null };
    },
    async refresh_sim_status() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async enter_pin() {
      return { ok: false, data: null, error: 'Read-only on NX600.' };
    },
    async enter_puk() {
      return { ok: false, data: null, error: 'Read-only on NX600.' };
    },
    async fetch_sms() {
      seedInitial();
      return { ok: true, data: { started: true }, error: null };
    },
    async send_sms(phone, body) {
      logPush(`SMS queued to ${phone}: ${body.length} chars [DEV MOCK].`);
      emit('toast', { message: 'Message sent.', level: 'success' });
      return { ok: true, data: { started: true }, error: null };
    },
    async run_smart_assistant() {
      emit('assistant', {
        text: 'Tower check: Tower fairly close — Not congested, very fast\nRSRP: -86dBm | SINR: 18dB | RSRQ: -8dB | Ping: 19ms\n────────────────────────────────────\nDiagnosis: your signal and line quality are excellent.\nSuggested fix: lock B3 + B1 + n77 + n40 for maximum throughput.',
        has_action: true,
      });
      return { ok: true, data: { started: true }, error: null };
    },
    async execute_advisor_autofix() {
      emit('toast', { message: 'Suggested fix applied.', level: 'success' });
      return { ok: true, data: { started: true }, error: null };
    },
    async cancel_task() {
      emit('task_status', { busy: false, label: '', progress: null });
      return { ok: true, data: { stopping: true }, error: null };
    },
    async reset_bands() {
      return api.apply_band_preset('AUTO');
    },
    async restore_last_lock() {
      return api.apply_band_preset('4');
    },
    async set_live_interval(seconds) {
      liveInterval = seconds;
      return { ok: true, data: { live_interval: seconds }, error: null };
    },
    async get_history(hours) {
      return { ok: true, data: makeHistory(hours, quota.gb, quota.day), error: null };
    },
    async export_history() {
      return { ok: true, data: { saved: true, rows: 240, path: 'C:\\Users\\demo\\mawja.csv' }, error: null };
    },
    async clear_history() {
      return api.get_history(24);
    },
    async set_quota(gb, day) {
      quota = { gb: Number(gb), day: Number(day) };
      return { ok: true, data: makeHistory(24, quota.gb, quota.day).usage, error: null };
    },
    async save_schedule(items) {
      schedule = items.map((s, i) => ({ id: `s${i}`, label: '', lte_hex: 'AUTO', mode: '00', nr_bands: [], ...s }) as ScheduleItem);
      return { ok: true, data: { schedule }, error: null };
    },
    async set_desktop_option(name, enabled) {
      desktop = { ...desktop, [name]: enabled };
      return { ok: true, data: desktop, error: null };
    },
    async list_devices() {
      emit('devices', {
        rows: [
          { name: 'Gaming-PC', ip: '192.168.1.104', mac: 'D8:3A:00:00:4F:09', link: 'lan' },
          { name: 'Living room TV', ip: '192.168.1.110', mac: '00:11:22:33:44:55', link: 'wifi', band: '5 GHz' },
          { name: '', ip: '192.168.1.117', mac: '66:77:88:99:AA:BB', link: 'wifi', band: '2.4 GHz' },
        ],
      });
      return { ok: true, data: { started: true }, error: null };
    },
    async send_ussd(code) {
      emit('ussd', { code, reply: 'Your balance is 25.00 SAR.' });
      return { ok: true, data: { started: true }, error: null };
    },
    async delete_sms() {
      emit('sms_list', { messages: [] });
      return { ok: true, data: { started: true }, error: null };
    },
    async mark_sms_read() {
      return { ok: true, data: { started: true }, error: null };
    },
    async open_cell_map() {
      return { ok: true, data: { opened: true }, error: null };
    },
    async open_mini_window() {
      return { ok: true, data: { open: true }, error: null };
    },
    async open_data_folder() {
      return { ok: true, data: { opened: true }, error: null };
    },
    async export_backup() {
      return { ok: true, data: { saved: true, path: 'C:\\Users\\demo\\mawja-backup.json' }, error: null };
    },
    async import_backup() {
      return { ok: true, data: { loaded: true }, error: null };
    },
    async check_update() {
      emit('update', { latest: '7.0.0', newer: false, url: '' });
      return { ok: true, data: { started: true }, error: null };
    },
  };

  window.pywebview = { api };
  return api;
}
