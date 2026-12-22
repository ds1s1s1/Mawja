/// Complete instant AR (RTL) / EN (LTR) / ES (LTR) localization for Mawja Mobile.
library;

import 'package:flutter/widgets.dart';

enum AppLanguage { ar, en, es }

extension AppLanguageX on AppLanguage {
  String get code => name;
  Locale get locale => Locale(name);
  bool get isRtl => this == AppLanguage.ar;
  String get shortLabel => switch (this) {
        AppLanguage.ar => 'AR',
        AppLanguage.en => 'EN',
        AppLanguage.es => 'ES',
      };
}

class MawjaStrings {
  static const Map<String, Map<AppLanguage, String>> _table = {
    'app_title': {AppLanguage.ar: 'موجة', AppLanguage.en: 'Mawja', AppLanguage.es: 'Mawja'},
    'splash_sub': {
      AppLanguage.ar: 'مركز التحكم الاحترافي بشبكات 5G و 4G',
      AppLanguage.en: 'Precision 5G & 4G RF Command Center',
      AppLanguage.es: 'Centro de control RF 5G y 4G',
    },
    'tab_signal': {AppLanguage.ar: 'الإشارة', AppLanguage.en: 'Signal', AppLanguage.es: 'Señal'},
    'tab_bands': {AppLanguage.ar: 'الترددات', AppLanguage.en: 'Bands', AppLanguage.es: 'Bandas'},
    'tab_radar': {AppLanguage.ar: 'التوجيه', AppLanguage.en: 'Radar', AppLanguage.es: 'Radar'},
    'tab_lab': {AppLanguage.ar: 'المختبر', AppLanguage.en: 'Lab', AppLanguage.es: 'Lab'},
    'tab_more': {AppLanguage.ar: 'المزيد', AppLanguage.en: 'More', AppLanguage.es: 'Más'},
    'connected': {AppLanguage.ar: 'متصل بالراوتر', AppLanguage.en: 'Connected', AppLanguage.es: 'Conectado'},
    'not_connected': {AppLanguage.ar: 'غير متصل', AppLanguage.en: 'Not connected', AppLanguage.es: 'Sin conexión'},
    'connecting': {AppLanguage.ar: 'جاري الاتصال...', AppLanguage.en: 'Connecting...', AppLanguage.es: 'Conectando...'},
    'connect': {AppLanguage.ar: 'اتصال بالراوتر', AppLanguage.en: 'Connect to Router', AppLanguage.es: 'Conectar'},
    'disconnect': {AppLanguage.ar: 'قطع الاتصال', AppLanguage.en: 'Disconnect', AppLanguage.es: 'Desconectar'},
    'select_model': {
      AppLanguage.ar: 'اختر موديل الراوتر...',
      AppLanguage.en: 'Select router model...',
      AppLanguage.es: 'Seleccionar modelo...',
    },
    'search_models': {
      AppLanguage.ar: 'ابحث عن موديل الراوتر (Huawei, Brovi, ZTE, TP-Link)...',
      AppLanguage.en: 'Search router model (Huawei, Brovi, ZTE, TP-Link)...',
      AppLanguage.es: 'Buscar modelo (Huawei, Brovi, ZTE, TP-Link)...',
    },
    'profiles': {AppLanguage.ar: 'البروفايلات المحفوظة', AppLanguage.en: 'Saved Profiles', AppLanguage.es: 'Perfiles'},
    'save_profile': {AppLanguage.ar: 'حفظ البروفايل', AppLanguage.en: 'Save Profile', AppLanguage.es: 'Guardar'},
    'profile_name': {AppLanguage.ar: 'اسم البروفايل', AppLanguage.en: 'Profile name', AppLanguage.es: 'Nombre'},
    'detect_gw': {AppLanguage.ar: 'كشف IP', AppLanguage.en: 'Auto IP', AppLanguage.es: 'Auto IP'},
    'router_ip': {AppLanguage.ar: 'عنوان IP الراوتر', AppLanguage.en: 'Router IP', AppLanguage.es: 'IP del router'},
    'password': {AppLanguage.ar: 'كلمة مرور الراوتر', AppLanguage.en: 'Router Password', AppLanguage.es: 'Contraseña'},
    'connect_gate_title': {
      AppLanguage.ar: 'اتصل بالراوتر أولاً',
      AppLanguage.en: 'Connect to your router first',
      AppLanguage.es: 'Conéctate al router primero',
    },
    'connect_gate_desc': {
      AppLanguage.ar: 'اختر موديل الراوتر وأدخل كلمة المرور في تبويب الإشارة لقراءة الترددات والتحكم بها بأمان.',
      AppLanguage.en: 'Select your router model and sign in on the Signal tab to unlock live RF telemetry and band controls.',
      AppLanguage.es: 'Selecciona tu router e inicia sesión en Señal para desbloquear el control de bandas.',
    },
    'go_connect': {AppLanguage.ar: 'الانتقال للاتصال', AppLanguage.en: 'Go to Connect', AppLanguage.es: 'Ir a Conectar'},
    'refresh': {AppLanguage.ar: 'تحديث الإشارة', AppLanguage.en: 'Refresh', AppLanguage.es: 'Actualizar'},
    'reattach': {AppLanguage.ar: 'تجديد الجلسة WAN', AppLanguage.en: 'Reconnect WAN', AppLanguage.es: 'Reconectar WAN'},
    'history': {AppLanguage.ar: 'السجل الحي (60 عينة)', AppLanguage.en: 'Live History (60)', AppLanguage.es: 'Historial (60)'},
    'lock_bands': {AppLanguage.ar: 'تثبيت الترددات المحددة', AppLanguage.en: 'Lock Selected Bands', AppLanguage.es: 'Fijar Bandas'},
    'clear_all': {AppLanguage.ar: 'مسح', AppLanguage.en: 'Clear', AppLanguage.es: 'Limpiar'},
    'net_mode': {AppLanguage.ar: 'وضع الشبكة', AppLanguage.en: 'Network Mode', AppLanguage.es: 'Modo de red'},
    'mode_5g_4g': {AppLanguage.ar: '5G و 4G معاً', AppLanguage.en: '5G and 4G', AppLanguage.es: '5G y 4G'},
    'mode_4g_only': {AppLanguage.ar: '4G فقط', AppLanguage.en: '4G Only', AppLanguage.es: 'Solo 4G'},
    'mode_5g_sa': {AppLanguage.ar: '5G SA فقط', AppLanguage.en: '5G SA Only', AppLanguage.es: 'Solo 5G SA'},
    'presets': {AppLanguage.ar: 'توليفات السعودية الجاهزة (14)', AppLanguage.en: 'Saudi Presets (14)', AppLanguage.es: 'Combinaciones (14)'},
    'preset_stc_fast': {AppLanguage.ar: 'أسرع تحميل 5G على STC (موثق 349-378 Mbps)', AppLanguage.en: 'Fastest 5G download on STC (349-378 Mbps)', AppLanguage.es: 'Máxima descarga 5G STC'},
    'preset_5g_balanced': {AppLanguage.ar: 'توازن 5G CA مع ثبات عالٍ للبينق', AppLanguage.en: 'High-balance 5G CA with low bufferbloat', AppLanguage.es: '5G CA equilibrado'},
    'preset_5g_upload': {AppLanguage.ar: 'دمج 5G يحافظ على رفع عالٍ مع B28', AppLanguage.en: '5G CA preserving high upload with B28', AppLanguage.es: '5G CA con subida alta B28'},
    'preset_mobily_5g': {AppLanguage.ar: 'دمج موبايلي 5G عالي السعة', AppLanguage.en: 'Mobily 5G high-capacity CA', AppLanguage.es: 'Mobily 5G alta capacidad'},
    'preset_gaming_2ca': {AppLanguage.ar: 'دمج ثنائي متوازن للألعاب', AppLanguage.en: 'Balanced 2-band CA for gaming', AppLanguage.es: '2CA equilibrado juegos'},
    'preset_3ca_all': {AppLanguage.ar: 'دمج ثلاثي شامل', AppLanguage.en: '3-band CA, all-round', AppLanguage.es: '3CA todo uso'},
    'preset_3ca_speed': {AppLanguage.ar: 'دمج ثلاثي للسرعات العالية', AppLanguage.en: '3-band CA for high speeds', AppLanguage.es: '3CA alta velocidad'},
    'preset_4ca_max': {AppLanguage.ar: 'دمج رباعي أقصى سرعة', AppLanguage.en: '4-band CA, maximum speed', AppLanguage.es: '4CA velocidad máxima'},
    'preset_4ca_mobily': {AppLanguage.ar: 'دمج رباعي (موبايلي)', AppLanguage.en: '4-band CA (Mobily)', AppLanguage.es: '4CA (Mobily)'},
    'preset_3ca_stable': {AppLanguage.ar: 'دمج ثلاثي مستقر', AppLanguage.en: 'Stable 3-band CA', AppLanguage.es: '3CA estable'},
    'preset_b3_only': {AppLanguage.ar: '1800 MHz فقط — أثبت بينق', AppLanguage.en: '1800 MHz only, stable ping', AppLanguage.es: 'Solo 1800 MHz'},
    'preset_b1_only': {AppLanguage.ar: '2100 MHz فقط', AppLanguage.en: '2100 MHz only', AppLanguage.es: 'Solo 2100 MHz'},
    'preset_b28_only': {AppLanguage.ar: '700 MHz للمدى البعيد', AppLanguage.en: '700 MHz long range', AppLanguage.es: '700 MHz largo alcance'},
    'preset_auto': {AppLanguage.ar: 'تلقائي شامل لكل الترددات', AppLanguage.en: 'Auto all bands & CA', AppLanguage.es: 'Automático'},
    'safe_lock': {AppLanguage.ar: 'قفل الأمان (تراجع تلقائي عند الانقطاع)', AppLanguage.en: 'Safe-Lock (auto-revert on dead lock)', AppLanguage.es: 'Bloqueo seguro'},
    'nsa_warn': {
      AppLanguage.ar: 'تنبيه NSA: قفل 5G بدون تردد 4G أساسي في وضع 5G/4G قد يقطع الخدمة.',
      AppLanguage.en: 'NSA warning: locking 5G without a 4G LTE anchor may drop service.',
      AppLanguage.es: 'Aviso NSA: bloquear 5G sin banda 4G puede cortar el servicio.',
    },
    'native_scan_4g': {AppLanguage.ar: 'مسح 4G من الراوتر', AppLanguage.en: 'Native 4G Scan', AppLanguage.es: 'Escaneo 4G'},
    'native_scan_5g': {AppLanguage.ar: 'مسح 5G من الراوتر', AppLanguage.en: 'Native 5G Scan', AppLanguage.es: 'Escaneo 5G'},
    'roof_studio': {AppLanguage.ar: 'استوديو توجيه الأنتينا الميداني', AppLanguage.en: 'Roof Antenna Alignment Studio', AppLanguage.es: 'Estudio de Alineación'},
    'start_align': {AppLanguage.ar: 'بدء الميزان (إبقاء الشاشة)', AppLanguage.en: 'Start Live Meter', AppLanguage.es: 'Iniciar medidor'},
    'stop_align': {AppLanguage.ar: 'إيقاف الميزان', AppLanguage.en: 'Stop Meter', AppLanguage.es: 'Detener'},
    'best_rsrp': {AppLanguage.ar: 'أفضل RSRP', AppLanguage.en: 'Peak RSRP', AppLanguage.es: 'Pico RSRP'},
    'best_sinr': {AppLanguage.ar: 'أفضل SINR', AppLanguage.en: 'Peak SINR', AppLanguage.es: 'Pico SINR'},
    'cell_lock': {AppLanguage.ar: 'قفل السكتور والخلية (PCI)', AppLanguage.en: 'Cell / PCI Lock', AppLanguage.es: 'Bloqueo de celda'},
    'speed_lab': {AppLanguage.ar: 'السرعة و Bufferbloat', AppLanguage.en: 'Speed & Bufferbloat', AppLanguage.es: 'Velocidad y Bufferbloat'},
    'run_speed': {AppLanguage.ar: 'بدء فحص السرعة', AppLanguage.en: 'Run Speed Test', AppLanguage.es: 'Probar velocidad'},
    'ping_matrix': {AppLanguage.ar: 'مصفوفة بينق الألعاب (الشرق الأوسط وأوروبا)', AppLanguage.en: 'Gaming Ping Matrix', AppLanguage.es: 'Matriz Ping Gaming'},
    'run_matrix': {AppLanguage.ar: 'قياس السيرفرات', AppLanguage.en: 'Ping All', AppLanguage.es: 'Medir todo'},
    'cgnat_title': {AppLanguage.ar: 'كاشف CGNAT (STUN)', AppLanguage.en: 'CGNAT Detector (STUN)', AppLanguage.es: 'Detector CGNAT'},
    'check_cgnat': {AppLanguage.ar: 'فحص CGNAT', AppLanguage.en: 'Check CGNAT', AppLanguage.es: 'Detectar'},
    'dns_bench': {AppLanguage.ar: 'قياس DNS الحقيقي (UDP)', AppLanguage.en: 'Live UDP DNS Benchmark', AppLanguage.es: 'Prueba DNS UDP'},
    'run_dns': {AppLanguage.ar: 'فحص DNS', AppLanguage.en: 'Test DNS', AppLanguage.es: 'Probar DNS'},
    'ipv6_title': {AppLanguage.ar: 'المسار الدولي IPv4 ضد IPv6', AppLanguage.en: 'IPv4 vs IPv6 Path', AppLanguage.es: 'IPv4 vs IPv6'},
    'run_ipv6': {AppLanguage.ar: 'فحص المسار', AppLanguage.en: 'Test Path', AppLanguage.es: 'Probar'},
    'wifi_5g': {AppLanguage.ar: 'صحة واي فاي 5 GHz', AppLanguage.en: '5 GHz Wi-Fi Health', AppLanguage.es: 'Wi-Fi 5 GHz'},
    'read_wifi': {AppLanguage.ar: 'قراءة بث 5 GHz', AppLanguage.en: 'Read 5 GHz', AppLanguage.es: 'Leer 5 GHz'},
    'guards_title': {AppLanguage.ar: 'الحراس الذكية (Watchdogs)', AppLanguage.en: 'Smart Watchdogs', AppLanguage.es: 'Vigilantes'},
    'band_guard': {AppLanguage.ar: 'حارس ثبات التردد', AppLanguage.en: 'Band Guard', AppLanguage.es: 'Guardián de banda'},
    'guard_5g': {AppLanguage.ar: 'حارس 5G للألعاب', AppLanguage.en: '5G Gaming Guard', AppLanguage.es: 'Guardián 5G'},
    'ca_keepalive': {AppLanguage.ar: 'إبقاء الدمج CA نشطاً', AppLanguage.en: 'CA Keepalive', AppLanguage.es: 'Mantener CA'},
    'iqos_title': {AppLanguage.ar: 'فحص DEV2_IQOS (تحسين الرفع)', AppLanguage.en: 'DEV2_IQOS Check', AppLanguage.es: 'Estado IQOS'},
    'disable_iqos': {AppLanguage.ar: 'إيقاف IQOS', AppLanguage.en: 'Disable IQOS', AppLanguage.es: 'Desactivar IQOS'},
    'outdoor_mode': {AppLanguage.ar: 'وضع السطح (تباين عالٍ للشمس)', AppLanguage.en: 'Outdoor High Contrast', AppLanguage.es: 'Alto contraste'},
    'antenna_port': {AppLanguage.ar: 'منفذ الأنتينا', AppLanguage.en: 'Antenna Port', AppLanguage.es: 'Puerto de antena'},
    'copy_diag': {AppLanguage.ar: 'نسخ التشخيص المنقّح', AppLanguage.en: 'Copy Redacted Diagnostics', AppLanguage.es: 'Copiar diagnóstico'},
    'activity_log': {AppLanguage.ar: 'سجل العمليات', AppLanguage.en: 'Activity Log', AppLanguage.es: 'Registro'},
    'saudi_note': {
      AppLanguage.ar: 'تمت تجربة موجة على الشبكات السعودية؛ قد تختلف التوليفات المناسبة مع المشغّلين الآخرين.',
      AppLanguage.en: 'Tested on Saudi networks; optimal presets may vary by carrier.',
      AppLanguage.es: 'Probado en redes saudíes; puede variar según operador.',
    },
    'err_title': {
      AppLanguage.ar: 'فشل الاتصال بالراوتر',
      AppLanguage.en: 'Router Connection Failed',
      AppLanguage.es: 'Error de conexión al router',
    },
    'err_wrong_creds': {
      AppLanguage.ar: 'كلمة المرور أو اسم المستخدم غير صحيح — تم إيقاف المحاولات لمنع حظر الحساب.',
      AppLanguage.en: 'Wrong username or password — stopped retrying to avoid account lockout.',
      AppLanguage.es: 'Usuario o contraseña incorrectos.',
    },
    'err_locked_out': {
      AppLanguage.ar: 'الراوتر حظر تسجيل الدخول مؤقتاً لكثرة المحاولات — انتظر دقائق ثم أعد المحاولة.',
      AppLanguage.en: 'Router temporarily locked out login attempts — wait a few minutes and try again.',
      AppLanguage.es: 'Inicio de sesión bloqueado temporalmente por el router.',
    },
    'err_unreachable': {
      AppLanguage.ar: 'تعذّر الوصول للراوتر — تأكد أنك متصل بواي فاي الراوتر (وليس بيانات الجوال) وأن عنوان IP صحيح.',
      AppLanguage.en: 'Router unreachable — make sure you are connected to the router Wi-Fi (not cellular data) and check the IP.',
      AppLanguage.es: 'Router inaccesible — verifica tu conexión Wi-Fi y la IP.',
    },
    'err_timeout': {
      AppLanguage.ar: 'انتهت مهلة الاتصال بالراوتر — تأكد من اتصال الواي فاي وعنوان IP.',
      AppLanguage.en: 'Connection timed out — check your Wi-Fi connection and router IP.',
      AppLanguage.es: 'Tiempo de espera agotado al conectar al router.',
    },
    'err_tls': {
      AppLanguage.ar: 'فشل اتصال HTTPS مع الراوتر — تأكد من عنوان IP وأعد المحاولة.',
      AppLanguage.en: 'HTTPS handshake with router failed — verify router IP and retry.',
      AppLanguage.es: 'Error de enlace HTTPS con el router.',
    },
    'err_generic': {
      AppLanguage.ar: 'رفض الراوتر الاتصال — راجع التفاصيل التقنية أدناه.',
      AppLanguage.en: 'Router rejected the connection — see technical details below.',
      AppLanguage.es: 'El router rechazó la conexión — revisa los detalles.',
    },
    'ping_idle': {AppLanguage.ar: 'الخامل', AppLanguage.en: 'Idle', AppLanguage.es: 'Reposo'},
    'ping_loaded': {AppLanguage.ar: 'تحت الضغط', AppLanguage.en: 'Loaded', AppLanguage.es: 'Carga'},
    'bufferbloat_label': {AppLanguage.ar: 'Bufferbloat', AppLanguage.en: 'Bufferbloat', AppLanguage.es: 'Bufferbloat'},
  };

  static String of(AppLanguage lang, String key) {
    return _table[key]?[lang] ?? _table[key]?[AppLanguage.en] ?? key;
  }
}
