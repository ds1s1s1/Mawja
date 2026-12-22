/// Riverpod application controller for Mawja Mobile (PC v6.2.0 parity, zero pre-selected personal defaults).
library;

import 'dart:async';

import 'package:flutter/services.dart';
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

class CustomBandPreset {
  const CustomBandPreset({required this.name, required this.bands4g, required this.bands5g});
  final String name;
  final List<int> bands4g;
  final List<int> bands5g;
}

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
    this.telemetryEnabled = false,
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
  final bool telemetryEnabled;
  final Map<String, String> deviceInfo;
  final List<String> logs;

  MawjaAppState copyWith({
    AppLanguage? lang,
    bool? outdoorContrast,
    int? tabIndex,
    RouterModelSpec? selectedModel,
    bool clearSelectedModel = false,
    List<RouterProfile>? profiles,
    String? activeProfileName,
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
    double? baselineRsrp,
    double? peakRsrp,
    double? peakSinr,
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
    Map<String, dynamic>? wifiHealth,
    bool? iqosSupported,
    bool? iqosEnabled,
    bool? fullconeSupported,
    bool? fullconeEnabled,
    String? assistantText,
    bool? telemetryEnabled,
    Map<String, String>? deviceInfo,
    List<String>? logs,
  }) {
    return MawjaAppState(
      lang: lang ?? this.lang,
      outdoorContrast: outdoorContrast ?? this.outdoorContrast,
      tabIndex: tabIndex ?? this.tabIndex,
      selectedModel: clearSelectedModel ? null : (selectedModel ?? this.selectedModel),
      profiles: profiles ?? this.profiles,
      activeProfileName: activeProfileName ?? this.activeProfileName,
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
      baselineRsrp: baselineRsrp ?? this.baselineRsrp,
      peakRsrp: peakRsrp ?? this.peakRsrp,
      peakSinr: peakSinr ?? this.peakSinr,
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
      wifiHealth: wifiHealth ?? this.wifiHealth,
      iqosSupported: iqosSupported ?? this.iqosSupported,
      iqosEnabled: iqosEnabled ?? this.iqosEnabled,
      fullconeSupported: fullconeSupported ?? this.fullconeSupported,
      fullconeEnabled: fullconeEnabled ?? this.fullconeEnabled,
      assistantText: assistantText ?? this.assistantText,
      telemetryEnabled: telemetryEnabled ?? this.telemetryEnabled,
      deviceInfo: deviceInfo ?? this.deviceInfo,
      logs: logs ?? this.logs,
    );
  }
}

final mawjaControllerProvider = NotifierProvider<MawjaController, MawjaAppState>(MawjaController.new);

class MawjaController extends Notifier<MawjaAppState> {
  final LanNetworkBinder _binder = LanNetworkBinder();
  final NetworkLabService _lab = NetworkLabService();
  final SafeLockService _safeLock = SafeLockService();
  final ProfileStore _store = ProfileStore();

  RouterController? _router;
  Timer? _alignTimer;

  @override
  MawjaAppState build() {
    ref.onDispose(() {
      _alignTimer?.cancel();
      _router?.close();
      _binder.unbind();
    });
    Future.microtask(_loadSavedProfiles);
    return const MawjaAppState();
  }

  Future<void> _loadSavedProfiles() async {
    final loaded = await _store.loadProfiles();
    if (loaded.isNotEmpty) {
      state = state.copyWith(profiles: loaded);
    }
  }

  void _log(String msg) {
    final now = DateTime.now();
    final ts =
        '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}:${now.second.toString().padLeft(2, '0')}';
    final next = [...state.logs, '[$ts] $msg'];
    state = state.copyWith(logs: next.length > 500 ? next.sublist(next.length - 500) : next);
  }

  void setLanguage(AppLanguage lang) => state = state.copyWith(lang: lang);
  void setOutdoorContrast(bool v) => state = state.copyWith(outdoorContrast: v);
  void setTab(int idx) => state = state.copyWith(tabIndex: idx);
  void setModel(RouterModelSpec m) => state = state.copyWith(selectedModel: m);
  void setNetworkMode(String mode) => state = state.copyWith(networkMode: mode);
  void setAutoReattach(bool v) => state = state.copyWith(autoReattach: v);
  void setSafeLock(bool v) => state = state.copyWith(safeLock: v);
  void setBandGuard(bool v) => state = state.copyWith(bandGuard: v);
  void setGuard5g(bool v) => state = state.copyWith(guard5g: v);
  void setCaKeepalive(bool v) => state = state.copyWith(caKeepalive: v);
  void setTelemetryEnabled(bool v) => state = state.copyWith(telemetryEnabled: v);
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

  Future<void> saveProfile(String name, String ip, String password) async {
    final model = state.selectedModel;
    final clean = name.trim();
    if (clean.isEmpty || model == null) return;
    final next = [
      ...state.profiles.where((p) => p.name != clean),
      RouterProfile(name: clean, model: model.name, ip: ip.trim(), password: password),
    ];
    await _store.saveProfiles(next);
    state = state.copyWith(profiles: next, activeProfileName: clean);
    _log('Profile saved: $clean');
  }

  Future<void> deleteProfile(String name) async {
    final next = state.profiles.where((p) => p.name != name).toList();
    await _store.saveProfiles(next);
    state = state.copyWith(profiles: next, activeProfileName: next.isNotEmpty ? next.first.name : null);
  }

  void saveCustomPreset(String name) {
    final clean = name.trim();
    if (clean.isEmpty || (state.selected4g.isEmpty && state.selected5g.isEmpty)) return;
    final next = [
      ...state.customPresets.where((p) => p.name != clean),
      CustomBandPreset(name: clean, bands4g: [...state.selected4g]..sort(), bands5g: [...state.selected5g]..sort()),
    ];
    state = state.copyWith(customPresets: next);
    _log('Saved custom preset: $clean');
  }

  Future<String?> detectGateway() async {
    final gw = await _store.detectWifiGateway();
    if (gw != null) _log('Detected Wi-Fi gateway: $gw');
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
    if (msg.contains('71235') || msg.contains('108007') || msg.contains('locked out')) {
      return 'err_locked_out';
    }
    if (msg.contains('71233') || msg.contains('108006') || msg.contains('wrong') || msg.contains('password')) {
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
    final cleanIp = ip.trim().isNotEmpty ? ip.trim() : model.defaultIp;
    state = state.copyWith(connecting: true, clearError: true);
    _log('Connecting to ${model.name} ($cleanIp)...');
    try {
      await _binder.bindToWifi();
      await _router?.close();
      final RouterController ctrl = switch (model.engine) {
        RouterEngineType.tplink => TpLinkController(ip: cleanIp, password: password),
        RouterEngineType.huawei => HuaweiController(ip: cleanIp, password: password),
        RouterEngineType.zte => ZteController(ip: cleanIp, password: password),
      };
      await ctrl.connect();
      _router = ctrl;
      final sig = await ctrl.getSignal();
      Map<String, String> devInfo = {};
      var iqosSup = false;
      var iqosOn = false;
      var fcSup = false;
      var fcOn = false;

      if (ctrl is TpLinkController) {
        try {
          devInfo = await ctrl.getDeviceInfo();
        } catch (_) {}
        try {
          final iq = await ctrl.getIqosStatus();
          iqosSup = iq.supported;
          iqosOn = iq.enabled;
        } catch (_) {}
        try {
          final fc = await ctrl.getFullconeNat();
          fcSup = fc.supported;
          fcOn = fc.enabled;
        } catch (_) {}
      }
      state = state.copyWith(
        connected: true,
        connecting: false,
        clearError: true,
        signal: sig,
        deviceInfo: devInfo,
        iqosSupported: iqosSup,
        iqosEnabled: iqosOn,
        fullconeSupported: fcSup,
        fullconeEnabled: fcOn,
      );
      _pushSinrSample(sig);
      _log('Connected (${sig.techBadge}: ${sig.bandDisplay}).');
    } catch (e) {
      final errKey = classifyConnectionErrorKey(e);
      final localized = MawjaStrings.of(state.lang, errKey);
      _log('Connection error: $e');
      state = state.copyWith(
        connected: false,
        connecting: false,
        connectionError: localized,
        connectionErrorDetail: e.toString(),
      );
    }
  }

  void _pushSinrSample(UnifiedSignal sig) {
    final v = parseDbNum(sig.sinr5g) ?? parseDbNum(sig.sinr4g);
    if (v == null) return;
    final next = [...state.sinrHistory, v];
    state = state.copyWith(sinrHistory: next.length > 60 ? next.sublist(next.length - 60) : next);
  }

  Future<void> disconnect() async {
    await toggleAlignment(false);
    await _router?.close();
    _router = null;
    await _binder.unbind();
    state = state.copyWith(
      connected: false,
      clearSignal: true,
      sinrHistory: const [],
      deviceInfo: const {},
      nativeScanBands: const [],
      wifiHealth: null,
      iqosSupported: false,
      iqosEnabled: false,
      fullconeSupported: false,
      fullconeEnabled: false,
    );
    _log('Disconnected cleanly.');
  }

  Future<void> refreshSignal() async {
    if (!state.connected || _router == null) return;
    try {
      final sig = await _router!.getSignal();
      state = state.copyWith(signal: sig);
      _pushSinrSample(sig);
    } catch (e) {
      _log('Refresh error: $e');
    }
  }

  Future<void> reattachWan() async {
    if (!state.connected || _router == null || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      await _router!.reattachWan();
      _log('WAN reattached cleanly.');
    } catch (e) {
      _log('Reattach error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> lockSelectedBands() async {
    if (!state.connected || _router == null || state.busy) return;
    final lteHex = bandsToHex(state.selected4g);
    state = state.copyWith(busy: true);
    try {
      await _router!.applyBands(lteHex: lteHex, nrBands: state.selected5g, mode: state.networkMode);
      if (state.autoReattach) {
        try {
          await _router!.reattachWan();
        } catch (_) {}
      }
      if (state.safeLock) {
        final res = await _safeLock.verifyOrRevertBandLock(
          controller: _router!,
          waitForAttach: () async {
            await Future<void>.delayed(const Duration(seconds: 3));
            final sig = await _router!.getSignal();
            return sig.rsrp4g != '--' || sig.rsrp5g != '--';
          },
          prevLteHex: state.selectedModel?.autoHex ?? 'AUTO',
        );
        _log(res.message);
      } else {
        _log('Band lock sent ($lteHex).');
      }
    } catch (e) {
      _log('Band lock error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> applyPreset(BandPreset preset) async {
    state = state.copyWith(
      selected4g: hexToBandNumbers(preset.lteHex),
      selected5g: preset.nrBands,
    );
    await lockSelectedBands();
  }

  Future<void> runNativeScan(String target) async {
    if (!state.connected || _router is! TpLinkController || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final bands = await (_router as TpLinkController).scanNativeBands(target: target);
      state = state.copyWith(nativeScanBands: bands);
      _log('Native ${target.toUpperCase()} scan found ${bands.length} bands.');
    } catch (e) {
      _log('Native scan error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> lockCell(String pci, String earfcn, bool enable) async {
    if (!state.connected || _router is! ZteController || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      await (_router as ZteController).lockSectorPci(pci: pci, earfcn: earfcn, enable: enable);
      _log(enable ? 'Cell lock sent (PCI $pci, EARFCN $earfcn).' : 'Cell lock cleared.');
    } catch (e) {
      _log('Cell lock error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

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

  Future<void> toggleAlignment(bool enable) async {
    _alignTimer?.cancel();
    if (!enable) {
      try {
        await WakelockPlus.disable();
      } catch (_) {}
      state = state.copyWith(alignmentActive: false);
      return;
    }
    try {
      await WakelockPlus.enable();
    } catch (_) {}
    final curR = parseDbNum(state.signal?.rsrp5g) ?? parseDbNum(state.signal?.rsrp4g);
    final curS = parseDbNum(state.signal?.sinr5g) ?? parseDbNum(state.signal?.sinr4g);
    state = state.copyWith(alignmentActive: true, baselineRsrp: curR, peakRsrp: curR, peakSinr: curS);
    if (_router != null) {
      _alignTimer = Timer.periodic(const Duration(seconds: 2), (_) async {
        if (!state.alignmentActive || _router == null) return;
        try {
          final sig = await _router!.getSignal();
          state = state.copyWith(signal: sig);
          _updateAlignmentPeaks(sig);
        } catch (_) {}
      });
    }
  }

  Future<void> runSpeedTest() async {
    if (state.busy) return;
    state = state.copyWith(
      busy: true,
      dlMbps: 0,
      ulMbps: 0,
      speedProgress: 0,
      bufferbloatGrade: '--',
      clearSpeedPings: true,
    );
    try {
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
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> runPingMatrix() async {
    if (state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final rows = await _lab.runPingMatrix();
      state = state.copyWith(pingMatrixRows: rows);
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> runStunCgnat() async {
    if (state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final res = await _lab.detectStunNat();
      state = state.copyWith(stunNat: res);
      _log('STUN NAT: ${res.natType}');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> runDnsBench(String routerIp) async {
    if (state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final rows = await _lab.runDnsBenchmark(routerIp: routerIp);
      state = state.copyWith(dnsRows: rows);
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> runIpv4VsIpv6() async {
    if (state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final res = await _lab.runIpv4VsIpv6Check();
      state = state.copyWith(ipv4VsIpv6: res);
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> readWifi5Ghz() async {
    if (!state.connected || _router is! TpLinkController || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      final h = await (_router as TpLinkController).getWifi5ghzHealth();
      state = state.copyWith(wifiHealth: h);
    } catch (e) {
      _log('Wi-Fi 5 GHz read error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> disableIqos() async {
    if (!state.connected || _router is! TpLinkController || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      await (_router as TpLinkController).disableIqos();
      state = state.copyWith(iqosEnabled: false);
      _log('DEV2_IQOS disabled.');
    } catch (e) {
      _log('IQOS error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> toggleFullconeNat(bool enable) async {
    if (!state.connected || _router is! TpLinkController || state.busy) return;
    state = state.copyWith(busy: true);
    try {
      await (_router as TpLinkController).setFullconeNat(enable);
      state = state.copyWith(fullconeEnabled: enable);
      _log('Full-Cone NAT -> ${enable ? 'ON' : 'OFF'}.');
    } catch (e) {
      _log('Full-Cone NAT error: $e');
    } finally {
      state = state.copyWith(busy: false);
    }
  }

  Future<void> setAntennaMode(String mode) async {
    if (!state.connected || _router is! TpLinkController) return;
    try {
      await (_router as TpLinkController).setAntennaMode(mode);
      _log('Antenna mode set to $mode.');
    } catch (e) {
      _log('Antenna error: $e');
    }
  }

  Future<void> copyDiagnostics() async {
    final text = ProfileStore.buildRedactedReport(
      model: state.selectedModel?.name ?? 'Not selected',
      signal: state.signal,
      deviceInfo: state.deviceInfo,
    );
    await Clipboard.setData(ClipboardData(text: text));
    _log('Redacted diagnostics copied.');
  }
}
