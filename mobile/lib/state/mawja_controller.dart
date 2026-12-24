/// Application state and everything that talks to the router. Nothing personal is pre-selected on a fresh install.
library;

import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart' show visibleForTesting;
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart' show AppLifecycleListener;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../core/constants.dart';
import '../core/i18n.dart';
import '../core/lan_http_client.dart';
import '../core/signal_utils.dart';
import '../routers/huawei_controller.dart';
import '../routers/router_models.dart';
import '../routers/tplink_controller.dart';
import '../routers/tplink_ex_crypto.dart';
import '../routers/zte_controller.dart';
import '../services/network_lab_service.dart';
import '../services/profile_store.dart';
import '../services/safe_lock_service.dart';
import '../services/signal_history.dart';

class CustomBandPreset {
  const CustomBandPreset({required this.name, required this.bands4g, required this.bands5g, this.mode = '00'});

  factory CustomBandPreset.fromJson(Map<String, dynamic> j) => CustomBandPreset(
        name: j['name'] as String,
        bands4g: (j['bands_4g'] as List).cast<int>(),
        bands5g: (j['bands_5g'] as List).cast<int>(),
        mode: j['mode'] as String,
      );

  final String name;
  final List<int> bands4g;
  final List<int> bands5g;
  final String mode;

  String get label => [...bands4g.map((b) => 'B$b'), ...bands5g.map((n) => 'n$n')].join(' + ');

  Map<String, dynamic> toJson() => {'name': name, 'bands_4g': bands4g, 'bands_5g': bands5g, 'mode': mode};
}

/// One message for the user. A new object each time, so the same text can show twice.
class AppNotice {
  AppNotice(this.text);
  final String text;
}

/// Default for nullable copyWith arguments, so that passing null clears the field.
const Object _keep = Object();

class MawjaAppState {
  const MawjaAppState({
    this.lang = AppLanguage.ar,
    this.outdoorContrast = false,
    this.tabIndex = 0,
    this.selectedModel, // null on fresh install — zero personal modem pre-selected!
    this.profiles = const [],
    this.activeProfileName,
    this.connected = false,
    this.connecting = false,
    this.connectionError,
    this.connectionErrorDetail,
    this.busy = false,
    this.signal,
    this.sinrHistory = const [],
    this.selected4g = const [], // empty on fresh install — zero pre-checked bands!
    this.selected5g = const [],
    this.networkMode = '00',
    this.autoReattach = true,
    this.safeLock = true,
    this.bandGuard = false,
    this.guard5g = false,
    this.caKeepalive = false,
    this.customPresets = const [],
    this.nativeScanBands = const [],
    this.alignmentActive = false,
    this.baselineRsrp,
    this.peakRsrp,
    this.peakSinr,
    this.dlMbps = 0,
    this.ulMbps = 0,
    this.speedProgress = 0,
    this.speedProvider = '--',
    this.idlePingMs,
    this.loadedPingMs,
    this.bufferbloatGrade = '--',
    this.pingMatrixRows = const [],
    this.stunNat,
    this.dnsRows = const [],
    this.ipv4VsIpv6,
    this.wifiHealth,
    this.iqosSupported = false,
    this.iqosEnabled = false,
    this.fullconeSupported = false,
    this.fullconeEnabled = false,
    this.assistantText = '',
    this.refreshSeconds = 5,
    this.refreshFailing = false,
    this.history = const [],
    this.sms,
    this.notice,
    this.deviceInfo = const {},
    this.logs = const [],
  });

  final AppLanguage lang;
  final bool outdoorContrast;
  final int tabIndex;
  final RouterModelSpec? selectedModel;
  final List<RouterProfile> profiles;
  final String? activeProfileName;
  final bool connected;
  final bool connecting;
  final String? connectionError;
  final String? connectionErrorDetail;
  final bool busy;
  final UnifiedSignal? signal;
  final List<double> sinrHistory;
  final List<int> selected4g;
  final List<int> selected5g;
  final String networkMode;
  final bool autoReattach;
  final bool safeLock;
  final bool bandGuard;
  final bool guard5g;
  final bool caKeepalive;
  final List<CustomBandPreset> customPresets;
  final List<NativeBandEntry> nativeScanBands;
  final bool alignmentActive;
  final double? baselineRsrp;
  final double? peakRsrp;
  final double? peakSinr;
  final double dlMbps;
  final double ulMbps;
  final double speedProgress;
  final String speedProvider;
  final double? idlePingMs;
  final double? loadedPingMs;
  final String bufferbloatGrade;
  final List<PingMatrixRow> pingMatrixRows;
  final StunNatResult? stunNat;
  final List<DnsBenchRow> dnsRows;
  final Ipv4Ipv6Result? ipv4VsIpv6;
  final Map<String, dynamic>? wifiHealth;
  final bool iqosSupported;
  final bool iqosEnabled;
  final bool fullconeSupported;
  final bool fullconeEnabled;
  final String assistantText;

  /// Seconds between automatic reads, 0 = off.
  final int refreshSeconds;

  /// The last reads got no answer; shown values are old.
  final bool refreshFailing;
  final List<SignalSample> history;

  /// Null until the inbox was read.
  final List<SmsMessage>? sms;
  final AppNotice? notice;
  final Map<String, String> deviceInfo;
  final List<String> logs;

  MawjaAppState copyWith({
    AppLanguage? lang,
    bool? outdoorContrast,
    int? tabIndex,
    RouterModelSpec? selectedModel,
    bool clearSelectedModel = false,
    List<RouterProfile>? profiles,
    Object? activeProfileName = _keep,
    bool? connected,
    bool? connecting,
    String? connectionError,
    String? connectionErrorDetail,
    bool clearError = false,
    bool? busy,
    UnifiedSignal? signal,
    bool clearSignal = false,
    List<double>? sinrHistory,
    List<int>? selected4g,
    List<int>? selected5g,
    String? networkMode,
    bool? autoReattach,
    bool? safeLock,
    bool? bandGuard,
    bool? guard5g,
    bool? caKeepalive,
    List<CustomBandPreset>? customPresets,
    List<NativeBandEntry>? nativeScanBands,
    bool? alignmentActive,
    Object? baselineRsrp = _keep,
    Object? peakRsrp = _keep,
    Object? peakSinr = _keep,
    double? dlMbps,
    double? ulMbps,
    double? speedProgress,
    String? speedProvider,
    double? idlePingMs,
    double? loadedPingMs,
    String? bufferbloatGrade,
    bool clearSpeedPings = false,
    List<PingMatrixRow>? pingMatrixRows,
    StunNatResult? stunNat,
    List<DnsBenchRow>? dnsRows,
    Ipv4Ipv6Result? ipv4VsIpv6,
    Object? wifiHealth = _keep,
    bool? iqosSupported,
    bool? iqosEnabled,
    bool? fullconeSupported,
    bool? fullconeEnabled,
    String? assistantText,
    int? refreshSeconds,
    bool? refreshFailing,
    List<SignalSample>? history,
    Object? sms = _keep,
    AppNotice? notice,
    Map<String, String>? deviceInfo,
    List<String>? logs,
  }) {
    return MawjaAppState(
      lang: lang ?? this.lang,
      outdoorContrast: outdoorContrast ?? this.outdoorContrast,
      tabIndex: tabIndex ?? this.tabIndex,
      selectedModel: clearSelectedModel ? null : (selectedModel ?? this.selectedModel),
      profiles: profiles ?? this.profiles,
      activeProfileName: identical(activeProfileName, _keep) ? this.activeProfileName : activeProfileName as String?,
      connected: connected ?? this.connected,
      connecting: connecting ?? this.connecting,
      connectionError: clearError ? null : (connectionError ?? this.connectionError),
      connectionErrorDetail: clearError ? null : (connectionErrorDetail ?? this.connectionErrorDetail),
      busy: busy ?? this.busy,
      signal: clearSignal ? null : (signal ?? this.signal),
      sinrHistory: sinrHistory ?? this.sinrHistory,
      selected4g: selected4g ?? this.selected4g,
      selected5g: selected5g ?? this.selected5g,
      networkMode: networkMode ?? this.networkMode,
      autoReattach: autoReattach ?? this.autoReattach,
      safeLock: safeLock ?? this.safeLock,
      bandGuard: bandGuard ?? this.bandGuard,
      guard5g: guard5g ?? this.guard5g,
      caKeepalive: caKeepalive ?? this.caKeepalive,
      customPresets: customPresets ?? this.customPresets,
      nativeScanBands: nativeScanBands ?? this.nativeScanBands,
      alignmentActive: alignmentActive ?? this.alignmentActive,
      baselineRsrp: identical(baselineRsrp, _keep) ? this.baselineRsrp : baselineRsrp as double?,
      peakRsrp: identical(peakRsrp, _keep) ? this.peakRsrp : peakRsrp as double?,
      peakSinr: identical(peakSinr, _keep) ? this.peakSinr : peakSinr as double?,
      dlMbps: dlMbps ?? this.dlMbps,
      ulMbps: ulMbps ?? this.ulMbps,
      speedProgress: speedProgress ?? this.speedProgress,
      speedProvider: speedProvider ?? this.speedProvider,
      idlePingMs: clearSpeedPings ? null : (idlePingMs ?? this.idlePingMs),
      loadedPingMs: clearSpeedPings ? null : (loadedPingMs ?? this.loadedPingMs),
      bufferbloatGrade: bufferbloatGrade ?? this.bufferbloatGrade,
      pingMatrixRows: pingMatrixRows ?? this.pingMatrixRows,
      stunNat: stunNat ?? this.stunNat,
      dnsRows: dnsRows ?? this.dnsRows,
      ipv4VsIpv6: ipv4VsIpv6 ?? this.ipv4VsIpv6,
      wifiHealth: identical(wifiHealth, _keep) ? this.wifiHealth : wifiHealth as Map<String, dynamic>?,
      iqosSupported: iqosSupported ?? this.iqosSupported,
      iqosEnabled: iqosEnabled ?? this.iqosEnabled,
      fullconeSupported: fullconeSupported ?? this.fullconeSupported,
      fullconeEnabled: fullconeEnabled ?? this.fullconeEnabled,
      assistantText: assistantText ?? this.assistantText,
      refreshSeconds: refreshSeconds ?? this.refreshSeconds,
      refreshFailing: refreshFailing ?? this.refreshFailing,
      history: history ?? this.history,
      sms: identical(sms, _keep) ? this.sms : sms as List<SmsMessage>?,
      notice: notice ?? this.notice,
      deviceInfo: deviceInfo ?? this.deviceInfo,
      logs: logs ?? this.logs,
    );
  }
}

typedef RouterFactory = RouterController Function(RouterModelSpec model, String ip, String password);

/// Overridden in tests with fake routers.
final routerFactoryProvider = Provider<RouterFactory>(
  (_) => (model, ip, password) => switch (model.engine) {
        RouterEngineType.tplink => TpLinkController(ip: ip, password: password),
        RouterEngineType.huawei => HuaweiController(
            ip: ip,
            password: password,
            autoHex: model.autoHex,
            netBand: model.netBand,
          ),
        RouterEngineType.zte => ZteController(ip: ip, password: password),
      },
);
final networkLabProvider = Provider((_) => NetworkLabService());
final safeLockProvider = Provider((_) => const SafeLockService());

final mawjaControllerProvider = NotifierProvider<MawjaController, MawjaAppState>(MawjaController.new);

class MawjaController extends Notifier<MawjaAppState> {
  static const Duration guardPeriod = Duration(seconds: 15);
  static const Duration keepalivePeriod = Duration(seconds: 2);
  static const Duration _nrReattachCooldown = Duration(minutes: 2);
  static const Duration _historySavePeriod = Duration(minutes: 1);

  final LanNetworkBinder _binder = LanNetworkBinder();
  final ProfileStore _store = ProfileStore();

  RouterController? _router;
  Timer? _refreshTimer;
  Timer? _guardTimer;
  Timer? _keepaliveTimer;
  bool _foreground = true;
  bool _refreshing = false;
  bool _guarding = false;
  bool _settingsLoaded = false;
  int _refreshErrors = 0;
  DateTime? _historySavedAt;

  // Band guard: what this app locked, and what the router reported right after.
  BandLock? _appliedLock;
  BandLock? _lockReference;
  int _driftFixes = 0;

  // 5G guard: only acts when 5G was there before.
  bool _nrSeen = false;
  int _nrMisses = 0;
  DateTime? _nrReattachedAt;

  NetworkLabService get _lab => ref.read(networkLabProvider);

  @override
  MawjaAppState build() {
    final lifecycle = AppLifecycleListener(onHide: () => setForeground(false), onShow: () => setForeground(true));
    ref.onDispose(() {
      lifecycle.dispose();
      _stopTimers();
      _router?.close();
      _binder.unbind();
    });
    Future.microtask(_loadSaved);
    return const MawjaAppState();
  }

  Future<void> _loadSaved() async {
    final j = await _store.loadSettings();
    final profiles = await _store.loadProfiles();
    final history = await _store.loadHistory();
    T? get<T>(String key) => j[key] is T ? j[key] as T : null;
    var presets = const <CustomBandPreset>[];
    try {
      presets = [for (final p in get<List>('custom_presets') ?? const []) CustomBandPreset.fromJson(p as Map<String, dynamic>)];
    } catch (_) {
      _log('Saved custom presets could not be read.');
    }
    final seconds = get<int>('refresh_seconds');
    state = state.copyWith(
      lang: AppLanguage.values.asNameMap()[get<String>('lang')],
      outdoorContrast: get<bool>('outdoor_contrast'),
      networkMode: get<String>('network_mode'),
      autoReattach: get<bool>('auto_reattach'),
      safeLock: get<bool>('safe_lock'),
      bandGuard: get<bool>('band_guard'),
      guard5g: get<bool>('guard_5g'),
      caKeepalive: get<bool>('ca_keepalive'),
      refreshSeconds: refreshIntervals.contains(seconds) ? seconds : null,
      customPresets: presets,
      profiles: profiles,
      history: history,
    );
    _settingsLoaded = true;
  }

  /// Applies a changed setting and stores all of them.
  Future<void> _applySettings(MawjaAppState next) async {
    state = next;
    if (!_settingsLoaded) return; // saving now would write defaults over what is stored
    try {
      await _store.saveSettings({
        'lang': next.lang.name,
        'outdoor_contrast': next.outdoorContrast,
        'network_mode': next.networkMode,
        'auto_reattach': next.autoReattach,
        'safe_lock': next.safeLock,
        'band_guard': next.bandGuard,
        'guard_5g': next.guard5g,
        'ca_keepalive': next.caKeepalive,
        'refresh_seconds': next.refreshSeconds,
        'custom_presets': next.customPresets,
      });
    } catch (e) {
      _log('Settings could not be saved: $e');
    }
  }

  void _log(String msg) {
    final ts = DateTime.now().toIso8601String().substring(11, 19);
    final next = [...state.logs, '[$ts] $msg'];
    state = state.copyWith(logs: next.length > 500 ? next.sublist(next.length - 500) : next);
  }

  void _notify(String key, [Map<String, String> args = const {}]) {
    _log(MawjaStrings.format(AppLanguage.en, key, args));
    state = state.copyWith(notice: AppNotice(MawjaStrings.format(state.lang, key, args)));
  }

  // Router sessions break when two requests run at once, so every router call goes through this queue.
  Future<void> _queue = Future.value();
  Future<T> _serial<T>(Future<T> Function() call) {
    final run = _queue.then((_) => call());
    _queue = run.then<void>((_) {}, onError: (_) {});
    return run;
  }

  /// Runs one user job at a time, reports its error, and always clears `busy`.
  Future<void> _job(Future<void> Function() body) async {
    if (state.busy) return;
    state = state.copyWith(busy: true);
    try {
      await body();
    } catch (e) {
      _notify('op_failed', {'e': '$e'});
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> _routerJob(Future<void> Function(RouterController r) body) async {
    final r = _router;
    if (!state.connected || r == null) return;
    await _job(() => body(r));
  }

  void setLanguage(AppLanguage lang) => _applySettings(state.copyWith(lang: lang));
  void setOutdoorContrast(bool v) => _applySettings(state.copyWith(outdoorContrast: v));
  void setTab(int idx) => state = state.copyWith(tabIndex: idx);
  void setModel(RouterModelSpec m) => state = state.copyWith(selectedModel: m);
  void setNetworkMode(String mode) => _applySettings(state.copyWith(networkMode: mode));
  void setAutoReattach(bool v) => _applySettings(state.copyWith(autoReattach: v));
  void setSafeLock(bool v) => _applySettings(state.copyWith(safeLock: v));

  void setBandGuard(bool v) {
    _driftFixes = 0;
    _applySettings(state.copyWith(bandGuard: v));
  }

  void setGuard5g(bool v) => _applySettings(state.copyWith(guard5g: v));

  void setCaKeepalive(bool v) {
    _applySettings(state.copyWith(caKeepalive: v));
    _startTimers();
  }

  void setRefreshSeconds(int seconds) {
    _applySettings(state.copyWith(refreshSeconds: seconds));
    _scheduleRefresh();
  }

  void clearLogs() => state = state.copyWith(logs: const []);
  void clearConnectionError() => state = state.copyWith(clearError: true);

  void toggleBand4g(int band) {
    HapticFeedback.selectionClick();
    final next = [...state.selected4g];
    next.contains(band) ? next.remove(band) : next.add(band);
    state = state.copyWith(selected4g: next);
  }

  void toggleBand5g(int band) {
    HapticFeedback.selectionClick();
    final next = [...state.selected5g];
    next.contains(band) ? next.remove(band) : next.add(band);
    state = state.copyWith(selected5g: next);
  }

  void clearBandSelection() => state = state.copyWith(selected4g: const [], selected5g: const []);

  void selectProfile(RouterProfile p) => state = state.copyWith(
        activeProfileName: p.name,
        selectedModel: supportedRouterModels.where((m) => m.name == p.model).firstOrNull,
      );

  Future<void> saveProfile(String name, String ip, String password) async {
    final model = state.selectedModel;
    final clean = name.trim();
    if (clean.isEmpty || model == null) return;
    final next = [
      ...state.profiles.where((p) => p.name != clean),
      RouterProfile(name: clean, model: model.name, ip: ip.trim(), password: password),
    ];
    try {
      await _store.saveProfiles(next);
    } catch (e) {
      return _notify('op_failed', {'e': '$e'});
    }
    state = state.copyWith(profiles: next, activeProfileName: clean);
    _log('Profile saved: $clean');
  }

  Future<void> deleteProfile(String name) async {
    final next = state.profiles.where((p) => p.name != name).toList();
    try {
      await _store.saveProfiles(next);
    } catch (e) {
      return _notify('op_failed', {'e': '$e'});
    }
    state = state.copyWith(
      profiles: next,
      activeProfileName: state.activeProfileName == name ? null : state.activeProfileName,
    );
  }

  Future<void> saveCustomPreset(String name) async {
    final clean = name.trim();
    if (clean.isEmpty || (state.selected4g.isEmpty && state.selected5g.isEmpty)) return;
    await _applySettings(state.copyWith(customPresets: [
      ...state.customPresets.where((p) => p.name != clean),
      CustomBandPreset(
        name: clean,
        bands4g: [...state.selected4g]..sort(),
        bands5g: [...state.selected5g]..sort(),
        mode: state.networkMode,
      ),
    ]));
    _log('Saved custom preset: $clean');
  }

  Future<void> deleteCustomPreset(String name) =>
      _applySettings(state.copyWith(customPresets: state.customPresets.where((p) => p.name != name).toList()));

  Future<String?> detectGateway() async {
    final gw = await _store.detectWifiGateway();
    if (gw == null) {
      _notify('gateway_not_found');
    } else {
      _log('Detected Wi-Fi gateway: $gw');
    }
    return gw;
  }

  RouterCapabilities get activeCapabilities =>
      _router?.capabilities ??
      const RouterCapabilities(
        cellLock: false,
        dmzUpnp: false,
        simPinWrite: false,
        nativeBandScan: false,
        neighbors: false,
        fullconeNat: false,
        wifi5ghz: false,
        iqosCheck: false,
      );

  static String classifyConnectionErrorKey(Object error) {
    final msg = error.toString().toLowerCase();
    if (msg.contains('71235') || msg.contains('108007') || msg.contains('115002') || msg.contains('locked out')) {
      return 'err_locked_out';
    }
    if (msg.contains('71233') || RegExp('10800[126]').hasMatch(msg) || msg.contains('wrong') || msg.contains('password')) {
      return 'err_wrong_creds';
    }
    if (error is TimeoutException || msg.contains('timed out') || msg.contains('timeout')) {
      return 'err_timeout';
    }
    if (msg.contains('socketexception') || msg.contains('connection refused') || msg.contains('network is unreachable') || msg.contains('no route to host')) {
      return 'err_unreachable';
    }
    if (msg.contains('handshake') || msg.contains('tls') || msg.contains('certificate')) {
      return 'err_tls';
    }
    return 'err_generic';
  }

  Future<void> connect(String ip, String password) async {
    final model = state.selectedModel;
    if (state.connecting || model == null) return;
    final typedIp = plainDigits(ip.trim());
    final cleanIp = typedIp.isNotEmpty ? typedIp : model.defaultIp;
    state = state.copyWith(connecting: true, clearError: true);
    _log('Connecting to ${model.name} ($cleanIp)...');
    RouterController? ctrl;
    try {
      await _binder.bindToWifi();
      await _router?.close();
      final r = ctrl = ref.read(routerFactoryProvider)(model, cleanIp, password);
      await r.connect();
      final sig = await r.getSignal();
      Map<String, String> devInfo = {};
      var iqosSup = false;
      var iqosOn = false;
      var fcSup = false;
      var fcOn = false;

      if (r is TpLinkController) {
        try {
          devInfo = await r.getDeviceInfo();
        } catch (_) {}
        try {
          final iq = await r.getIqosStatus();
          iqosSup = iq.supported;
          iqosOn = iq.enabled;
        } catch (_) {}
        try {
          final fc = await r.getFullconeNat();
          fcSup = fc.supported;
          fcOn = fc.enabled;
        } catch (_) {}
      }
      _router = r;
      _forgetLock();
      _refreshErrors = 0;
      state = state.copyWith(
        connected: true,
        connecting: false,
        clearError: true,
        refreshFailing: false,
        deviceInfo: devInfo,
        iqosSupported: iqosSup,
        iqosEnabled: iqosOn,
        fullconeSupported: fcSup,
        fullconeEnabled: fcOn,
        sms: null,
      );
      _onSignal(sig);
      _startTimers();
      _log('Connected (${sig.techBadge}: ${sig.bandDisplay}).');
    } catch (e) {
      await ctrl?.close();
      _router = null;
      _log('Connection error: $e');
      state = state.copyWith(
        connected: false,
        connecting: false,
        connectionError: MawjaStrings.of(state.lang, classifyConnectionErrorKey(e)),
        connectionErrorDetail: e.toString(),
      );
    }
  }

  void _forgetLock() {
    _appliedLock = null;
    _lockReference = null;
    _driftFixes = 0;
    _nrSeen = false;
    _nrMisses = 0;
    _nrReattachedAt = null;
  }

  Future<void> disconnect() async {
    _stopTimers();
    final r = _router;
    _router = null;
    _forgetLock();
    state = state.copyWith(
      connected: false,
      clearSignal: true,
      refreshFailing: false,
      sinrHistory: const [],
      deviceInfo: const {},
      nativeScanBands: const [],
      wifiHealth: null,
      sms: null,
      iqosSupported: false,
      iqosEnabled: false,
      fullconeSupported: false,
      fullconeEnabled: false,
    );
    await toggleAlignment(false);
    await _saveHistory();
    await r?.close();
    await _binder.unbind();
    _log('Disconnected.');
  }

  // ------------------------------------------------------------------ live signal

  void _onSignal(UnifiedSignal sig) {
    final sinr = parseDbNum(sig.sinr5g) ?? parseDbNum(sig.sinr4g);
    final live = [...state.sinrHistory, ?sinr];
    state = state.copyWith(
      signal: sig,
      refreshFailing: false,
      sinrHistory: live.length > 60 ? live.sublist(live.length - 60) : live,
      history: addSample(state.history, SignalSample.fromSignal(sig, DateTime.now())),
    );
    if (parseDbNum(sig.rsrp5g) != null) {
      _nrSeen = true;
      _nrMisses = 0;
    }
    if (state.alignmentActive) _updateAlignmentPeaks(sig);
    final saved = _historySavedAt;
    if (saved == null || DateTime.now().difference(saved) >= _historySavePeriod) unawaited(_saveHistory());
  }

  Future<void> _saveHistory() async {
    _historySavedAt = DateTime.now();
    try {
      await _store.saveHistory(state.history);
    } catch (e) {
      _log('Signal history could not be saved: $e');
    }
  }

  Future<void> clearHistory() async {
    state = state.copyWith(history: const []);
    await _saveHistory();
  }

  Future<void> copyHistoryCsv() async {
    await Clipboard.setData(ClipboardData(text: historyToCsv(state.history)));
    _notify('copied');
  }

  /// Reads the signal once. A call while another read is running does nothing.
  Future<void> refreshSignal() async {
    final r = _router;
    if (!state.connected || r == null || _refreshing) return;
    _refreshing = true;
    try {
      final sig = await _serial(r.getSignal);
      if (!identical(r, _router)) return; // disconnected meanwhile
      _refreshErrors = 0;
      _onSignal(sig);
    } catch (e) {
      if (!identical(r, _router)) return;
      _refreshErrors++;
      if (_refreshErrors == 1) _log('Refresh error: $e');
      if (_refreshErrors == 2) state = state.copyWith(refreshFailing: true);
    } finally {
      _refreshing = false;
    }
  }

  /// Doubles the wait after each failed read, up to a minute.
  @visibleForTesting
  static Duration refreshDelay(int seconds, int errors) =>
      Duration(seconds: errors == 0 ? seconds : min(60, seconds << min(errors, 5)));

  void _scheduleRefresh() {
    _refreshTimer?.cancel();
    final seconds = state.alignmentActive ? 2 : state.refreshSeconds;
    if (!_foreground || !state.connected || seconds == 0) return;
    _refreshTimer = Timer(refreshDelay(seconds, _refreshErrors), () async {
      if (!state.busy) await refreshSignal();
      _scheduleRefresh();
    });
  }

  void _startTimers() {
    _stopTimers();
    if (!_foreground || !state.connected) return;
    _scheduleRefresh();
    _guardTimer = Timer.periodic(guardPeriod, (_) => runGuards());
    if (state.caKeepalive) _keepaliveTimer = Timer.periodic(keepalivePeriod, (_) => _lab.keepAlive());
  }

  void _stopTimers() {
    _refreshTimer?.cancel();
    _guardTimer?.cancel();
    _keepaliveTimer?.cancel();
  }

  /// Everything periodic stops while the app is in the background.
  @visibleForTesting
  void setForeground(bool value) {
    if (_foreground == value) return;
    _foreground = value;
    if (value) {
      _refreshErrors = 0;
      unawaited(refreshSignal());
      _startTimers();
    } else {
      _stopTimers();
      unawaited(_saveHistory());
    }
  }

  // ------------------------------------------------------------------ guards

  @visibleForTesting
  Future<void> runGuards() async {
    final r = _router;
    if (r == null || !state.connected || state.busy || state.alignmentActive || _guarding) return;
    if (!state.bandGuard && !state.guard5g) return;
    _guarding = true;
    try {
      await refreshSignal();
      if (state.refreshFailing) return;
      if (state.bandGuard) await _checkBandGuard(r);
      if (state.guard5g && identical(r, _router)) await _check5gGuard(r);
    } catch (e) {
      _log('Guard check failed: $e');
    } finally {
      _guarding = false;
    }
  }

  Future<void> _checkBandGuard(RouterController r) async {
    final want = _appliedLock;
    if (want == null) return;
    final now = await _serial(r.getBandLock);
    final reference = _lockReference;
    final drifted = now != null && reference != null ? now != reference : _servingOutside(want);
    if (!drifted) {
      _driftFixes = 0;
      return;
    }
    // A router that keeps refusing the lock would otherwise lose its connection every 15 seconds.
    if (_driftFixes >= 3) {
      if (_driftFixes++ == 3) _notify('guard_gave_up', {'bands': '$want'});
      return;
    }
    if (state.busy || !identical(want, _appliedLock)) return;
    _driftFixes++;
    await _job(() => _serial(() async {
          await r.applyBands(lteHex: want.lteHex, nrBands: want.nrBands, mode: want.mode);
          if (state.autoReattach) await _tryReattach(r);
          _notify('guard_relocked', {'bands': '$want'});
        }));
  }

  /// For routers that do not report their lock: is the main 4G band one we did not lock?
  bool _servingOutside(BandLock want) {
    final band = int.tryParse((state.signal?.ltePcell?.bandLabel ?? '').replaceFirst('B', ''));
    return band != null && want.lteBands.isNotEmpty && !want.lteBands.contains(band);
  }

  Future<void> _check5gGuard(RouterController r) async {
    if (!_nrSeen || parseDbNum(state.signal?.rsrp5g) != null || ++_nrMisses < 2) return;
    final last = _nrReattachedAt;
    if (state.busy || (last != null && DateTime.now().difference(last) < _nrReattachCooldown)) return;
    _nrReattachedAt = DateTime.now();
    _nrMisses = 0;
    _notify('guard_5g_reattach');
    await _job(() => _serial(r.reattachWan));
  }

  // ------------------------------------------------------------------ router actions

  Future<void> reattachWan() => _routerJob((r) async {
        final back = await _serial(r.reattachWan);
        _notify(back ? 'reattach_ok' : 'reattach_slow');
      });

  Future<void> lockSelectedBands() => _applyLock(BandLock(
        lteHex: bandsToHex(state.selected4g),
        nrBands: [...state.selected5g]..sort(),
        mode: state.networkMode,
      ));

  Future<void> _applyLock(BandLock target) => _routerJob((r) => _serial(() async {
        BandLock? before;
        try {
          before = await r.getBandLock();
        } catch (e) {
          _log('Could not read the current lock: $e');
        }
        // Routers that hide their lock: go back to what this app set last, or to auto.
        final previous = before ?? _appliedLock ?? const BandLock();
        final previousApplied = _appliedLock;

        // A failed apply can leave half of the change on the router, so Safe-Lock checks that too.
        Object? error;
        var done = target;
        var nrLocked = true;
        try {
          nrLocked = await r.applyBands(lteHex: target.lteHex, nrBands: target.nrBands, mode: target.mode);
          if (!nrLocked) done = BandLock(lteHex: target.lteHex, mode: target.mode);
          if (state.autoReattach) await _tryReattach(r);
        } catch (e) {
          error = e;
        }
        _nrSeen = false;

        var kept = true;
        if (state.safeLock) {
          final outcome = await ref.read(safeLockProvider).verifyOrRevert(r, previous);
          kept = outcome == SafeLockOutcome.attached;
          if (outcome == SafeLockOutcome.reverted) {
            if (state.autoReattach) await _tryReattach(r);
            _notify('safelock_reverted', {'bands': '$previous'});
          } else if (outcome == SafeLockOutcome.revertFailed) {
            _notify('safelock_failed');
          }
        }
        if (error != null) throw error;
        if (kept) _notify(nrLocked ? 'lock_done' : 'lock_done_no_5g', {'bands': '$done'});

        _driftFixes = 0;
        _appliedLock = !kept ? previousApplied : (done == const BandLock() ? null : done);
        try {
          _lockReference = await r.getBandLock();
        } catch (_) {
          _lockReference = null;
        }
      }));

  Future<void> _tryReattach(RouterController r) async {
    try {
      await r.reattachWan();
    } catch (e) {
      _log('Reattach error: $e');
    }
  }

  Future<void> applyPreset(BandPreset preset) async {
    if (state.busy) return;
    state = state.copyWith(selected4g: hexToBandNumbers(preset.lteHex), selected5g: preset.nrBands);
    await lockSelectedBands();
  }

  Future<void> applyCustomPreset(CustomBandPreset p) async {
    if (state.busy) return;
    state = state.copyWith(selected4g: p.bands4g, selected5g: p.bands5g);
    setNetworkMode(p.mode);
    await lockSelectedBands();
  }

  Future<void> runNativeScan(String target) => _routerJob((r) async {
        final bands = await _serial(() => (r as TpLinkController).scanNativeBands(target: target));
        state = state.copyWith(nativeScanBands: bands);
        _log('Native ${target.toUpperCase()} scan found ${bands.length} bands.');
      });

  Future<void> lockCell(String pci, String earfcn, bool enable) async {
    final p = int.tryParse(pci.trim());
    final e = int.tryParse(earfcn.trim());
    // LTE channel numbers end below 70000, 5G ones start far above
    if (enable && (p == null || e == null || p < 0 || e < 0 || p > (e > 70000 ? 1007 : 503))) return _notify('cell_lock_invalid');
    await _routerJob((r) async {
      await _serial(() => r.lockCell(pci: '${p ?? 0}', earfcn: '${e ?? 0}', enable: enable));
      // Some routers keep one lock for bands and cells, so the guard must not take this for a change
      if (_appliedLock != null) _lockReference = await _serial(r.getBandLock);
      _notify(enable ? 'cell_lock_sent' : 'cell_lock_cleared');
    });
  }

  Future<void> loadSms() => _routerJob((r) async {
        state = state.copyWith(sms: await _serial(r.getSms));
      });

  Future<void> deleteSms(SmsMessage m) => _routerJob((r) async {
        await _serial(() => r.deleteSms(m.id));
        state = state.copyWith(sms: state.sms?.where((x) => x.id != m.id).toList());
      });

  void _updateAlignmentPeaks(UnifiedSignal sig) {
    final curR = parseDbNum(sig.rsrp5g) ?? parseDbNum(sig.rsrp4g);
    final curS = parseDbNum(sig.sinr5g) ?? parseDbNum(sig.sinr4g);
    var newPeak = false;
    var pR = state.peakRsrp;
    var pS = state.peakSinr;
    if (curR != null && (pR == null || curR > pR)) {
      pR = curR;
      newPeak = true;
    }
    if (curS != null && (pS == null || curS > pS)) {
      pS = curS;
      newPeak = true;
    }
    if (newPeak) HapticFeedback.heavyImpact();
    state = state.copyWith(
      baselineRsrp: state.baselineRsrp ?? curR,
      peakRsrp: pR,
      peakSinr: pS,
    );
  }

  /// While active, the signal is read every 2 seconds whatever the chosen interval is.
  Future<void> toggleAlignment(bool enable) async {
    if (enable) {
      final curR = parseDbNum(state.signal?.rsrp5g) ?? parseDbNum(state.signal?.rsrp4g);
      final curS = parseDbNum(state.signal?.sinr5g) ?? parseDbNum(state.signal?.sinr4g);
      state = state.copyWith(alignmentActive: true, baselineRsrp: curR, peakRsrp: curR, peakSinr: curS);
    } else {
      state = state.copyWith(alignmentActive: false);
    }
    _scheduleRefresh();
    try {
      await WakelockPlus.toggle(enable: enable);
    } catch (_) {}
  }

  Future<void> runSpeedTest() => _job(() async {
        state = state.copyWith(
          dlMbps: 0,
          ulMbps: 0,
          speedProgress: 0,
          bufferbloatGrade: '--',
          clearSpeedPings: true,
        );
        final res = await _lab.measureDownloadMbps(
          onProgress: (mbps, p) => state = state.copyWith(dlMbps: mbps, speedProgress: p),
        );
        state = state.copyWith(
          dlMbps: res.dlMbps,
          ulMbps: res.ulMbps,
          speedProgress: 1.0,
          speedProvider: res.provider,
          idlePingMs: res.idlePingMs,
          loadedPingMs: res.loadedPingMs,
          bufferbloatGrade: res.bufferbloatGrade,
        );
        _log('Speedtest (${res.provider}): DL ${res.dlMbps} / UL ${res.ulMbps} Mbps | Bufferbloat ${res.bufferbloatGrade}');
      });

  Future<void> runPingMatrix() =>
      _job(() async => state = state.copyWith(pingMatrixRows: await _lab.runPingMatrix()));

  Future<void> runStunCgnat() => _job(() async {
        final res = await _lab.detectStunNat();
        state = state.copyWith(stunNat: res);
        _log('STUN NAT: ${MawjaStrings.of(AppLanguage.en, res.natType)}');
      });

  Future<void> runDnsBench(String routerIp) =>
      _job(() async => state = state.copyWith(dnsRows: await _lab.runDnsBenchmark(routerIp: routerIp)));

  Future<void> runIpv4VsIpv6() =>
      _job(() async => state = state.copyWith(ipv4VsIpv6: await _lab.runIpv4VsIpv6Check()));

  Future<void> readWifi5Ghz() => _routerJob((r) async {
        state = state.copyWith(wifiHealth: await _serial(() => (r as TpLinkController).getWifi5ghzHealth()));
      });

  Future<void> disableIqos() => _routerJob((r) async {
        final off = await _serial(() => (r as TpLinkController).disableIqos());
        state = state.copyWith(iqosEnabled: !off);
        _log('DEV2_IQOS ${off ? 'disabled' : 'is still on'}.');
      });

  Future<void> toggleFullconeNat(bool enable) => _routerJob((r) async {
        await _serial(() => (r as TpLinkController).setFullconeNat(enable));
        state = state.copyWith(fullconeEnabled: enable);
        _log('Full-Cone NAT -> ${enable ? 'ON' : 'OFF'}.');
      });

  Future<void> setAntennaMode(String mode) => _routerJob((r) async {
        await _serial(() => r.setAntennaMode(mode));
        _notify('antenna_set', {'mode': mode});
      });

  Future<void> copyDiagnostics() async {
    final text = ProfileStore.buildRedactedReport(
      model: state.selectedModel?.name ?? 'Not selected',
      signal: state.signal,
      deviceInfo: state.deviceInfo,
    );
    await Clipboard.setData(ClipboardData(text: text));
    _notify('copied');
  }

  Future<void> copyText(String text) async {
    await Clipboard.setData(ClipboardData(text: text));
    _notify('copied');
  }
}
