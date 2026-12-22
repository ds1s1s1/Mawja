import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/routers/router_models.dart';

/// Plugins without a mock never answer inside testWidgets; this makes them answer "nothing".
void silencePlugins() => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.allMessagesHandler =
    (channel, handler, message) => handler == null ? Future.value() : handler(message);

/// The test font is much wider than the real ones, which would report overflows no phone has.
Future<void> loadAppFonts() async {
  final manifest = jsonDecode(await rootBundle.loadString('FontManifest.json')) as List;
  for (final font in manifest.cast<Map<String, dynamic>>()) {
    final loader = FontLoader(font['family'] as String);
    for (final file in (font['fonts'] as List).cast<Map<String, dynamic>>()) {
      loader.addFont(rootBundle.load(file['asset'] as String));
    }
    await loader.load();
  }
}

/// Lets the saved settings load. pumpEventQueue would hang inside testWidgets.
Future<void> loadSaved() async {
  for (var i = 0; i < 100; i++) {
    await null;
  }
}

UnifiedSignal fakeSignal({String band = 'B3', String rsrp5g = '--'}) => UnifiedSignal(
      bandDisplay: band,
      rsrp4g: '-85dBm',
      rsrq4g: '-8dB',
      sinr4g: '16dB',
      rsrp5g: rsrp5g,
      rsrq5g: '--',
      sinr5g: '--',
      isEndc: rsrp5g != '--',
      techBadge: '4G LTE',
      ltePcell: CarrierCell(bandLabel: band),
    );

/// In-memory router. Tests change its fields to act out what a real one does.
class FakeRouter implements RouterController {
  BandLock? lock = const BandLock();
  bool attached = true;
  bool locksNr = true;
  Exception? applyError;
  Exception? readError;
  UnifiedSignal signal = fakeSignal();
  Future<void>? holdSignal;
  final List<BandLock> applied = [];
  final List<SmsMessage> inbox = [
    const SmsMessage(id: '7', phone: 'STC', date: '2026-12-22 18:05', content: 'hi'),
    const SmsMessage(id: '8', phone: 'STC', date: '2026-12-22 18:06', content: 'again'),
  ];
  int reads = 0;
  int reattaches = 0;
  bool closed = false;

  @override
  RouterEngineType get engineType => RouterEngineType.zte;

  @override
  RouterCapabilities get capabilities => const RouterCapabilities(
        cellLock: true,
        dmzUpnp: false,
        simPinWrite: false,
        nativeBandScan: false,
        neighbors: false,
        fullconeNat: false,
        wifi5ghz: false,
        iqosCheck: false,
      );

  @override
  Future<void> connect() async {}

  @override
  Future<UnifiedSignal> getSignal() async {
    reads++;
    await holdSignal;
    if (readError case final e?) throw e;
    return signal;
  }

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    if (applyError case final e?) throw e;
    final next = BandLock(lteHex: lteHex, nrBands: locksNr ? nrBands : const [], mode: mode);
    applied.add(next);
    if (lock != null) lock = next;
    return locksNr || nrBands.isEmpty;
  }

  @override
  Future<BandLock?> getBandLock() async => lock;
  @override
  Future<bool> isAttached() async => attached;
  @override
  Future<bool> reattachWan() async {
    reattaches++;
    return true;
  }

  @override
  Future<void> lockCell({required String pci, required String earfcn, bool enable = true}) async {}
  @override
  Future<void> setAntennaMode(String mode) async {}
  @override
  Future<List<SmsMessage>> getSms() async => [...inbox];
  @override
  Future<void> deleteSms(String id) async => inbox.removeWhere((m) => m.id == id);
  @override
  Future<void> close() async => closed = true;
}
