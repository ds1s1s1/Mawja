/**
 * Dev-only realistic mock pywebview API harness (tree-shaken out of production builds).
 * Simulates live 5G EN-DC (B3 + B1 + n77 + n40), neighbor cells, native band scan,
 * speedometer, bufferbloat A/A+, ping matrix, alignment peak-hold, and honest firmware guards.
 */
import type { PyWebViewApi } from './api';
import type { BootstrapData, CustomPreset, LangCode, ProfileEntry, SignalData } from './types';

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
            sms_send: false,
            neighbors: false,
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
      mbps: 486.4,
      progress: 1,
      idle_ping: 19.2,
      jitter: 1.8,
      loaded_ping: 28.6,
      delta_ms: 9.4,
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
        { bands: 'B1 + B3', mask: '5', ping_ms: 18.4, jitter_ms: 1.4, mbps: 412.0, score: 20.5 },
        { bands: 'B1 + B3 + B40', mask: '8000000005', ping_ms: 22.1, jitter_ms: 2.2, mbps: 486.4, score: 25.4 },
        { bands: 'B3 only', mask: '4', ping_ms: 19.8, jitter_ms: 1.9, mbps: 295.0, score: 22.6 },
        { bands: 'B28 only', mask: '8000000', ping_ms: 46.5, jitter_ms: 8.1, mbps: 64.2, score: 58.6 },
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
        { phone: '900', date: '2026-12-07 06:42:10', content: 'Your 5G Home Unlimited plan is active. Next renewal: 2027-01-05.' },
        { phone: 'STC-Care', date: '2026-12-05 18:15:02', content: 'Scheduled tower maintenance completed in your area.' },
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
        version: '6.1.0',
        repo_url: 'https://github.com/ds1s1s1/ds1-router-lock',
        issues_url: 'https://github.com/ds1s1s1/ds1-router-lock/issues/new',
        language: lang,
        dir: lang === 'ar' ? 'rtl' : 'ltr',
        languages: { en: 'English', ar: 'العربية', es: 'Español' },
        translations: { en: {}, ar: AR_SAMPLE, es: {} },
        models: {
          'TP-Link Archer NX600 (5G)': { type: 'tplink', default_ip: '192.168.1.1', auto_hex: 'AUTO', net_band: '0', nr_auto: 'AUTO' },
          'Brovi H155-383 (5G)': { type: 'brovi_new', default_ip: '192.168.8.1', auto_hex: '7a0080800d5', net_band: '3fffffff', nr_auto: '7fffffffffffffff' },
          'ZTE MC888 / MC888 Pro (5G)': { type: 'zte', default_ip: '192.168.0.1', auto_hex: '0xA3E2AB0908DF', net_band: '0', nr_auto: '0' },
        },
        presets: [
          { bands: 'B1 + B3', mask: '5', desc: 'Balanced 2-band CA for gaming' },
          { bands: 'B1 + B3 + B28', mask: '8000005', desc: '3-band CA, all-round' },
          { bands: 'B1 + B3 + B40', mask: '8000000005', desc: '3-band CA for high speeds' },
          { bands: 'B1 + B3 + B40 + B28', mask: '8008000005', desc: '4-band CA, maximum speed' },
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
          { dns1: '1.1.1.1', dns2: '1.0.0.1', desc: 'Cloudflare, fast for gaming' },
          { dns1: '8.8.8.8', dns2: '8.8.4.4', desc: 'Google, stable worldwide' },
          { dns1: '9.9.9.9', dns2: '149.112.112.112', desc: 'Quad9, blocks malicious sites' },
          { dns1: null, dns2: null, desc: "Back to the router's default" },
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
          capabilities: capsFor(activeEngine),
        },
        signal: makeSignal(24),
        task: { busy: false, label: '', progress: null },
        watchdogs: {
          auto_reattach: true,
          ca_keepalive: true,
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
          { id: 1, ts: '07:19:01', text: 'Ready (6.1.0). Connected to TP-Link Archer NX600 (5G) [DEV MOCK].' },
          { id: 2, ts: '07:19:02', text: '[TP-Link] Authenticated via TPLinkEXClient (user=user, session reused).' },
          { id: 3, ts: '07:19:03', text: 'EN-DC active: LTE B3(20MHz)+B1(15MHz) + NR n77(100MHz)+n40(80MHz).' },
        ],
      };
      window.setTimeout(seedInitial, 40);
      window.setInterval(() => {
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
      return { ok: true, data: { report: '=== Mawja 6.1.0 diagnostic report ===\nCell: (hidden)\nModel: NX600\n', copied: true }, error: null };
    },
    async open_external_url() {
      return { ok: true, data: { opened: true }, error: null };
    },
    async clear_logs() {
      return { ok: true, data: { cleared: true }, error: null };
    },
    async connect(model, ip) {
      activeEngine = model.includes('Brovi') ? 'huawei' : model.includes('ZTE') ? 'zte' : 'tplink';
      emit('connection', { connected: true, status: 'connected', engine: activeEngine, model, ip, capabilities: capsFor(activeEngine) });
      emit('signal', makeSignal(25));
      logPush(`Connected to ${model} (${ip}) [DEV MOCK].`);
      return { ok: true, data: { connecting: true }, error: null };
    },
    async disconnect() {
      emit('connection', { connected: false, status: 'disconnected', engine: null, model: null, ip: '192.168.1.1', capabilities: capsFor('tplink') });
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
        emit('speed', { mbps: Math.round((210 + p * 318) * 10) / 10, progress: p, idle_ping: 18.4, jitter: 1.4, done: p >= 1 });
        if (p >= 1) window.clearInterval(iv);
      }, 150);
      return { ok: true, data: { started: true }, error: null };
    },
    async run_bufferbloat() {
      emit('speed', { mbps: 492.6, progress: 1, idle_ping: 18.2, jitter: 1.5, loaded_ping: 22.4, delta_ms: 4.2, grade: 'excellent, stays stable under load', grade_letter: 'A+', grade_level: 'low', done: true });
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
  };

  window.pywebview = { api };
  return api;
}
