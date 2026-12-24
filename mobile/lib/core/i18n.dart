/// Arabic, English and Spanish texts.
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
    'more_bands': {AppLanguage.ar: 'ترددات أكثر', AppLanguage.en: 'More bands', AppLanguage.es: 'Más bandas'},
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
    'nat_symmetric': {
      AppLanguage.ar: 'متماثل: مزوّدك يضعك خلف CGNAT',
      AppLanguage.en: 'Symmetric: your provider puts you behind CGNAT',
      AppLanguage.es: 'Simétrico: tu operador usa CGNAT',
    },
    'nat_cone': {AppLanguage.ar: 'مفتوح (Cone)', AppLanguage.en: 'Open (cone)', AppLanguage.es: 'Abierto (cone)'},
    'nat_unreachable': {
      AppLanguage.ar: 'لم يرد خادم الفحص. حاول مرة أخرى.',
      AppLanguage.en: 'The test server did not answer. Try again.',
      AppLanguage.es: 'El servidor de prueba no respondió. Inténtalo de nuevo.',
    },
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
    'cancel': {
      AppLanguage.ar: 'إلغاء',
      AppLanguage.en: 'Cancel',
      AppLanguage.es: 'Cancelar',
    },
    'delete': {
      AppLanguage.ar: 'حذف',
      AppLanguage.en: 'Delete',
      AppLanguage.es: 'Eliminar',
    },
    'copy': {
      AppLanguage.ar: 'نسخ',
      AppLanguage.en: 'Copy',
      AppLanguage.es: 'Copiar',
    },
    'copied': {
      AppLanguage.ar: 'تم النسخ.',
      AppLanguage.en: 'Copied.',
      AppLanguage.es: 'Copiado.',
    },
    'op_failed': {
      AppLanguage.ar: 'فشلت العملية: {e}',
      AppLanguage.en: 'That did not work: {e}',
      AppLanguage.es: 'No funcionó: {e}',
    },
    'gateway_not_found': {
      AppLanguage.ar: 'لم أجد عنوان الراوتر. تأكد أنك على واي فاي الراوتر أو اكتب العنوان يدوياً.',
      AppLanguage.en: 'Router address not found. Check that you are on the router Wi-Fi, or type the address.',
      AppLanguage.es: 'No se encontró la IP del router. Comprueba el Wi-Fi o escríbela.',
    },
    'auto_refresh': {
      AppLanguage.ar: 'التحديث التلقائي (ثوانٍ)',
      AppLanguage.en: 'Auto refresh (seconds)',
      AppLanguage.es: 'Actualización automática (segundos)',
    },
    'off': {
      AppLanguage.ar: 'إيقاف',
      AppLanguage.en: 'Off',
      AppLanguage.es: 'No',
    },
    'no_answer': {
      AppLanguage.ar: 'الراوتر لا يرد. القيم المعروضة قديمة، وسأستمر بالمحاولة.',
      AppLanguage.en: 'The router is not answering. These values are old; still trying.',
      AppLanguage.es: 'El router no responde. Los valores son antiguos; se sigue intentando.',
    },
    'tower': {
      AppLanguage.ar: 'البرج',
      AppLanguage.en: 'Tower',
      AppLanguage.es: 'Torre',
    },
    'sector': {
      AppLanguage.ar: 'القطاع',
      AppLanguage.en: 'Sector',
      AppLanguage.es: 'Sector',
    },
    'signal_history': {
      AppLanguage.ar: 'سجل الإشارة',
      AppLanguage.en: 'Signal history',
      AppLanguage.es: 'Historial de señal',
    },
    'range_15m': {
      AppLanguage.ar: '15 د',
      AppLanguage.en: '15 min',
      AppLanguage.es: '15 min',
    },
    'range_1h': {
      AppLanguage.ar: 'ساعة',
      AppLanguage.en: '1 h',
      AppLanguage.es: '1 h',
    },
    'range_all': {
      AppLanguage.ar: 'الكل',
      AppLanguage.en: 'All',
      AppLanguage.es: 'Todo',
    },
    'stat_min': {
      AppLanguage.ar: 'الأدنى',
      AppLanguage.en: 'Min',
      AppLanguage.es: 'Mín',
    },
    'stat_avg': {
      AppLanguage.ar: 'المتوسط',
      AppLanguage.en: 'Avg',
      AppLanguage.es: 'Media',
    },
    'stat_max': {
      AppLanguage.ar: 'الأعلى',
      AppLanguage.en: 'Max',
      AppLanguage.es: 'Máx',
    },
    'no_samples': {
      AppLanguage.ar: 'لا توجد قراءات في هذه الفترة.',
      AppLanguage.en: 'No readings in this period.',
      AppLanguage.es: 'Sin lecturas en este periodo.',
    },
    'copy_csv': {
      AppLanguage.ar: 'نسخ السجل CSV',
      AppLanguage.en: 'Copy history as CSV',
      AppLanguage.es: 'Copiar historial en CSV',
    },
    'clear_history': {
      AppLanguage.ar: 'مسح السجل',
      AppLanguage.en: 'Clear history',
      AppLanguage.es: 'Borrar historial',
    },
    'clear_history_q': {
      AppLanguage.ar: 'مسح كل قراءات الإشارة المحفوظة؟',
      AppLanguage.en: 'Delete all saved signal readings?',
      AppLanguage.es: '¿Borrar todas las lecturas guardadas?',
    },
    'delete_profile_q': {
      AppLanguage.ar: 'حذف البروفايل "{name}" وكلمة مروره المحفوظة؟',
      AppLanguage.en: 'Delete the profile "{name}" and its saved password?',
      AppLanguage.es: '¿Eliminar el perfil "{name}" y su contraseña guardada?',
    },
    'custom_presets': {
      AppLanguage.ar: 'توليفاتي',
      AppLanguage.en: 'My presets',
      AppLanguage.es: 'Mis combinaciones',
    },
    'custom_presets_hint': {
      AppLanguage.ar: 'حدد الترددات ثم احفظها هنا باسم.',
      AppLanguage.en: 'Select bands above, then save them here under a name.',
      AppLanguage.es: 'Selecciona bandas arriba y guárdalas aquí con un nombre.',
    },
    'save_preset': {
      AppLanguage.ar: 'حفظ التحديد الحالي',
      AppLanguage.en: 'Save current selection',
      AppLanguage.es: 'Guardar la selección',
    },
    'preset_name': {
      AppLanguage.ar: 'اسم التوليفة',
      AppLanguage.en: 'Preset name',
      AppLanguage.es: 'Nombre de la combinación',
    },
    'delete_preset_q': {
      AppLanguage.ar: 'حذف التوليفة "{name}"؟',
      AppLanguage.en: 'Delete the preset "{name}"?',
      AppLanguage.es: '¿Eliminar la combinación "{name}"?',
    },
    'auto_reattach': {
      AppLanguage.ar: 'إعادة الاتصال تلقائياً بعد التثبيت',
      AppLanguage.en: 'Reconnect after a lock',
      AppLanguage.es: 'Reconectar tras fijar bandas',
    },
    'lock_done': {
      AppLanguage.ar: 'تم تطبيق: {bands}',
      AppLanguage.en: 'Applied: {bands}',
      AppLanguage.es: 'Aplicado: {bands}',
    },
    'lock_done_no_5g': {
      AppLanguage.ar: 'تم تطبيق: {bands}. هذا الراوتر لا يستطيع قفل ترددات 5G.',
      AppLanguage.en: 'Applied: {bands}. This router cannot lock 5G bands.',
      AppLanguage.es: 'Aplicado: {bands}. Este router no puede bloquear bandas 5G.',
    },
    'safelock_reverted': {
      AppLanguage.ar: 'لم يتصل الراوتر على الترددات الجديدة، فرجعت للإعداد السابق: {bands}',
      AppLanguage.en: 'No connection on the new bands. Previous setting restored: {bands}',
      AppLanguage.es: 'Sin conexión con las bandas nuevas. Se restauró lo anterior: {bands}',
    },
    'safelock_failed': {
      AppLanguage.ar: 'لم يتصل الراوتر، ولم أستطع إرجاع الإعداد السابق. اختر "تلقائي" من التوليفات أو أعد تشغيل الراوتر.',
      AppLanguage.en: 'No connection, and the previous setting could not be restored. Apply the AUTO preset or restart the router.',
      AppLanguage.es: 'Sin conexión y no se pudo restaurar lo anterior. Aplica la combinación AUTO o reinicia el router.',
    },
    'reattach_ok': {
      AppLanguage.ar: 'رجع الاتصال.',
      AppLanguage.en: 'The connection is back.',
      AppLanguage.es: 'La conexión ha vuelto.',
    },
    'reattach_slow': {
      AppLanguage.ar: 'أُرسل الطلب، لكن الاتصال لم يرجع بعد.',
      AppLanguage.en: 'Request sent, but the connection is not back yet.',
      AppLanguage.es: 'Petición enviada, pero la conexión aún no ha vuelto.',
    },
    'guards_note': {
      AppLanguage.ar: 'تعمل هذه الحراس فقط والتطبيق مفتوح أمامك، وتتوقف عند إغلاقه أو إرساله للخلفية.',
      AppLanguage.en: 'These only work while the app is open on screen. They stop when it is closed or in the background.',
      AppLanguage.es: 'Solo funcionan con la aplicación abierta en pantalla. Se detienen al cerrarla o en segundo plano.',
    },
    'band_guard_desc': {
      AppLanguage.ar: 'يعيد آخر تثبيت عملته من التطبيق إذا غيّره الراوتر.',
      AppLanguage.en: 'Re-applies the last lock you made here if the router changes it.',
      AppLanguage.es: 'Vuelve a aplicar el último bloqueo hecho aquí si el router lo cambia.',
    },
    'guard_5g_desc': {
      AppLanguage.ar: 'يجدد الاتصال إذا اختفى 5G بعد أن كان موجوداً، مرة كل دقيقتين كحد أقصى.',
      AppLanguage.en: 'Reconnects when 5G was there and disappears, at most once every 2 minutes.',
      AppLanguage.es: 'Reconecta si el 5G desaparece, como máximo una vez cada 2 minutos.',
    },
    'ca_keepalive_desc': {
      AppLanguage.ar: 'يرسل حزماً صغيرة كل ثانيتين حتى لا يخمل الاتصال.',
      AppLanguage.en: 'Sends a few tiny packets every 2 seconds so the connection does not go idle.',
      AppLanguage.es: 'Envía paquetes mínimos cada 2 segundos para que la conexión no quede inactiva.',
    },
    'guard_relocked': {
      AppLanguage.ar: 'تغيّر التثبيت، فأعدته: {bands}',
      AppLanguage.en: 'The lock had changed and was applied again: {bands}',
      AppLanguage.es: 'El bloqueo había cambiado y se aplicó de nuevo: {bands}',
    },
    'guard_gave_up': {
      AppLanguage.ar: 'الراوتر لا يحتفظ بهذا التثبيت: {bands}. توقف الحارس إلى أن تثبّت من جديد.',
      AppLanguage.en: 'The router does not keep this lock: {bands}. Band Guard stops until you lock again.',
      AppLanguage.es: 'El router no mantiene este bloqueo: {bands}. El guardián se detiene hasta un nuevo bloqueo.',
    },
    'guard_5g_reattach': {
      AppLanguage.ar: 'اختفى 5G، جاري تجديد الاتصال.',
      AppLanguage.en: '5G disappeared, reconnecting.',
      AppLanguage.es: 'El 5G desapareció, reconectando.',
    },
    'lock_pci': {
      AppLanguage.ar: 'قفل الخلية',
      AppLanguage.en: 'Lock cell',
      AppLanguage.es: 'Fijar celda',
    },
    'unlock': {
      AppLanguage.ar: 'إلغاء القفل',
      AppLanguage.en: 'Unlock',
      AppLanguage.es: 'Quitar',
    },
    'cell_lock_q': {
      AppLanguage.ar: 'قفل الراوتر على الخلية PCI {pci} / EARFCN {earfcn}؟ إذا كانت الخلية ضعيفة أو توقفت ستنقطع الخدمة إلى أن تلغي القفل. بعض الراوترات تطبقه بعد إعادة التشغيل.',
      AppLanguage.en: 'Lock the router to PCI {pci} / EARFCN {earfcn}? If that cell is weak or goes down, service stops until you unlock. Some routers apply this only after a restart.',
      AppLanguage.es: '¿Fijar el router a PCI {pci} / EARFCN {earfcn}? Si esa celda falla no habrá servicio hasta quitarlo. Algunos routers lo aplican al reiniciar.',
    },
    'cell_lock_invalid': {
      AppLanguage.ar: 'اكتب PCI من 0 إلى 503 (إلى 1007 في 5G) ورقم EARFCN صحيحاً.',
      AppLanguage.en: 'Enter a PCI from 0 to 503 (1007 on 5G) and a valid EARFCN.',
      AppLanguage.es: 'Escribe un PCI de 0 a 503 (1007 en 5G) y un EARFCN válido.',
    },
    'cell_lock_sent': {
      AppLanguage.ar: 'قبل الراوتر قفل الخلية. إذا لم يتغير شيء أعد تشغيله.',
      AppLanguage.en: 'The router accepted the cell lock. Restart it if nothing changes.',
      AppLanguage.es: 'El router aceptó el bloqueo de celda. Reinícialo si no cambia nada.',
    },
    'cell_lock_cleared': {
      AppLanguage.ar: 'أُلغي قفل الخلية. إذا بقي عليها أعد تشغيل الراوتر.',
      AppLanguage.en: 'Cell lock removed. Restart the router if it stays on the cell.',
      AppLanguage.es: 'Bloqueo de celda quitado. Reinicia el router si sigue en la celda.',
    },
    'cell_lock_na': {
      AppLanguage.ar: 'قفل الخلية غير متاح على هذا الراوتر.',
      AppLanguage.en: 'Cell lock is not available on this router.',
      AppLanguage.es: 'El bloqueo de celda no está disponible en este router.',
    },
    'antenna_set': {
      AppLanguage.ar: 'منفذ الأنتينا: {mode}',
      AppLanguage.en: 'Antenna port: {mode}',
      AppLanguage.es: 'Puerto de antena: {mode}',
    },
    'sms_title': {
      AppLanguage.ar: 'رسائل الشريحة SMS',
      AppLanguage.en: 'SIM messages (SMS)',
      AppLanguage.es: 'Mensajes SMS',
    },
    'sms_load': {
      AppLanguage.ar: 'قراءة الرسائل',
      AppLanguage.en: 'Read messages',
      AppLanguage.es: 'Leer mensajes',
    },
    'sms_empty': {
      AppLanguage.ar: 'لا توجد رسائل.',
      AppLanguage.en: 'No messages.',
      AppLanguage.es: 'No hay mensajes.',
    },
    'sms_delete_q': {
      AppLanguage.ar: 'حذف هذه الرسالة من الراوتر؟ لا يمكن استرجاعها.',
      AppLanguage.en: 'Delete this message from the router? It cannot be restored.',
      AppLanguage.es: '¿Eliminar este mensaje del router? No se puede recuperar.',
    },
    'timeout': {
      AppLanguage.ar: 'انتهت المهلة',
      AppLanguage.en: 'Timeout',
      AppLanguage.es: 'Sin respuesta',
    },
    'unavailable': {
      AppLanguage.ar: 'غير متاح',
      AppLanguage.en: 'Unavailable',
      AppLanguage.es: 'No disponible',
    },
    'unnamed_client': {
      AppLanguage.ar: 'جهاز',
      AppLanguage.en: 'Client',
      AppLanguage.es: 'Cliente',
    },
  };

  @visibleForTesting
  static Map<String, Map<AppLanguage, String>> get table => _table;

  static String of(AppLanguage lang, String key) {
    return _table[key]?[lang] ?? _table[key]?[AppLanguage.en] ?? key;
  }

  /// Fills `{name}` placeholders. In Arabic each value is isolated, so band lists keep their order.
  static String format(AppLanguage lang, String key, Map<String, String> args) => of(lang, key).replaceAllMapped(
        RegExp(r'\{(\w+)\}'),
        (m) => lang.isRtl ? '\u2068${args[m[1]]}\u2069' : '${args[m[1]]}',
      );
}
