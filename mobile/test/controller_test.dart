import 'dart:async';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/core/i18n.dart';
import 'package:mawja_mobile/routers/router_models.dart';
import 'package:mawja_mobile/services/network_lab_service.dart';
import 'package:mawja_mobile/services/safe_lock_service.dart';
import 'package:mawja_mobile/state/mawja_controller.dart';

import 'fake_router.dart';

class _FakeLab extends NetworkLabService {
  int keepalives = 0;
  @override
  Future<void> keepAlive() async => keepalives++;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late FakeRouter router;
  late _FakeLab lab;

  ProviderContainer newContainer() {
    final c = ProviderContainer(overrides: [
      routerFactoryProvider.overrideWithValue((model, ip, password) => router),
      networkLabProvider.overrideWithValue(lab),
      safeLockProvider.overrideWithValue(
        const SafeLockService(settle: Duration.zero, timeout: Duration.zero, interval: Duration.zero),
      ),
    ]);
    addTearDown(c.dispose);
    return c;
  }

  Future<(MawjaController, MawjaAppState Function())> connected() async {
    final c = newContainer();
    final ctrl = c.read(mawjaControllerProvider.notifier);
    await loadSaved();
    ctrl.setModel(supportedRouterModels.first);
    await ctrl.connect('192.168.1.1', 'pw');
    expect(c.read(mawjaControllerProvider).connected, isTrue);
    return (ctrl, () => c.read(mawjaControllerProvider));
  }

  setUp(() {
    silencePlugins();
    FlutterSecureStorage.setMockInitialValues({});
    router = FakeRouter();
    lab = _FakeLab();
  });

  test('copyWith clears nullable fields when null is passed and keeps them otherwise', () {
    const s = MawjaAppState(activeProfileName: 'home', wifiHealth: {'a': 1}, peakRsrp: -80);
    expect(s.copyWith(busy: true).wifiHealth, {'a': 1});
    expect(s.copyWith(busy: true).activeProfileName, 'home');
    final cleared = s.copyWith(activeProfileName: null, wifiHealth: null, peakRsrp: null);
    expect((cleared.activeProfileName, cleared.wifiHealth, cleared.peakRsrp), (null, null, null));
  });

  test('settings, guards, interval, custom presets and history survive a restart', () async {
    var (ctrl, state) = await connected();
    ctrl
      ..setLanguage(AppLanguage.es)
      ..setBandGuard(true)
      ..setGuard5g(true)
      ..setCaKeepalive(true)
      ..setSafeLock(false)
      ..setNetworkMode('03')
      ..setRefreshSeconds(30)
      ..toggleBand4g(3)
      ..toggleBand5g(78);
    await ctrl.saveCustomPreset(' roof ');
    await ctrl.disconnect();

    final c = newContainer();
    c.read(mawjaControllerProvider);
    await loadSaved();
    final s = c.read(mawjaControllerProvider);
    expect(s.lang, AppLanguage.es);
    expect((s.bandGuard, s.guard5g, s.caKeepalive, s.safeLock), (true, true, true, false));
    expect((s.networkMode, s.refreshSeconds), ('03', 30));
    expect(s.customPresets.single.name, 'roof');
    expect(s.customPresets.single.label, 'B3 + n78');
    expect(s.customPresets.single.mode, '03');
    expect(s.history, hasLength(1));
  });

  test('damaged saved settings fall back to defaults', () async {
    FlutterSecureStorage.setMockInitialValues({
      'mawja_settings_v1': '{"lang":"xx","refresh_seconds":1,"band_guard":"yes","custom_presets":[{"name":5}]}',
      'mawja_history_v1': '[[1',
    });
    final c = newContainer();
    c.read(mawjaControllerProvider);
    await loadSaved();
    final s = c.read(mawjaControllerProvider);
    expect((s.lang, s.refreshSeconds, s.bandGuard), (AppLanguage.ar, 5, false));
    expect(s.customPresets, isEmpty);
    expect(s.history, isEmpty);
  });

  test('a dead lock goes back to the lock the router had before, not to auto', () async {
    router.lock = const BandLock(lteHex: '4', nrBands: [78]);
    final (ctrl, state) = await connected();
    router.attached = false;
    ctrl.toggleBand4g(28);
    await ctrl.lockSelectedBands();
    expect(router.applied.map((b) => '$b'), ['B28', 'B3 + n78']);
    expect(state().notice!.text, contains('B3 + n78'));
    expect(state().busy, isFalse);
  });

  test('a good lock stays, and an apply error is reported', () async {
    final (ctrl, state) = await connected();
    ctrl.toggleBand4g(3);
    await ctrl.lockSelectedBands();
    expect(router.applied.map((b) => '$b'), ['B3']);

    router.applyError = Exception('refused');
    await ctrl.lockSelectedBands();
    expect(state().notice!.text, contains('refused'));
    expect(state().busy, isFalse);
  });

  test('a router without a 5G lock keeps the 4G part, and the app says so', () async {
    router.locksNr = false;
    final (ctrl, state) = await connected();
    ctrl
      ..setBandGuard(true)
      ..toggleBand4g(3)
      ..toggleBand5g(78);
    await ctrl.lockSelectedBands();
    expect(state().notice!.text, MawjaStrings.format(state().lang, 'lock_done_no_5g', {'bands': 'B3'}));
    await ctrl.runGuards();
    expect(router.applied, hasLength(1)); // the missing 5G lock is not a change to repair
  });

  test('band guard re-applies a changed lock and stops when the router keeps refusing it', () async {
    final (ctrl, state) = await connected();
    ctrl
      ..setBandGuard(true)
      ..toggleBand4g(3);
    await ctrl.lockSelectedBands();
    router.applied.clear();

    await ctrl.runGuards();
    expect(router.applied, isEmpty);

    router.lock = const BandLock(); // rebooted, or changed in the web page
    await ctrl.runGuards();
    expect(router.applied.map((b) => '$b'), ['B3']);

    for (var i = 0; i < 6; i++) {
      router.lock = const BandLock();
      await ctrl.runGuards();
    }
    expect(router.applied, hasLength(3)); // tries in a row
    expect(state().logs.where((l) => l.contains('does not keep')), hasLength(1));
  });

  test('band guard uses the serving band when the router hides its lock', () async {
    router.lock = null;
    final (ctrl, _) = await connected();
    ctrl
      ..setBandGuard(true)
      ..toggleBand4g(3);
    await ctrl.lockSelectedBands();
    router.applied.clear();
    await ctrl.runGuards();
    expect(router.applied, isEmpty);
    router.signal = fakeSignal(band: 'B28');
    await ctrl.runGuards();
    expect(router.applied.map((b) => '$b'), ['B3']);
  });

  test('guards do nothing when off, or before this app locked anything', () async {
    final (ctrl, _) = await connected();
    router.lock = const BandLock(lteHex: '4');
    await ctrl.runGuards();
    ctrl.setBandGuard(true);
    await ctrl.runGuards();
    expect(router.applied, isEmpty);
    expect(router.reattaches, 0);
  });

  test('5G guard reconnects once when 5G disappears, and never when it was not there', () async {
    final (ctrl, _) = await connected();
    ctrl.setGuard5g(true);
    for (var i = 0; i < 4; i++) {
      await ctrl.runGuards();
    }
    expect(router.reattaches, 0);

    router.signal = fakeSignal(rsrp5g: '-80dBm');
    await ctrl.runGuards();
    router.signal = fakeSignal();
    await ctrl.runGuards();
    expect(router.reattaches, 0); // one missing reading is not enough
    for (var i = 0; i < 6; i++) {
      await ctrl.runGuards();
    }
    expect(router.reattaches, 1); // cooldown
  });

  test('refreshDelay backs off after errors, up to a minute', () {
    expect([0, 1, 2, 3, 4, 9].map((e) => MawjaController.refreshDelay(5, e).inSeconds), [5, 10, 20, 40, 60, 60]);
    expect(MawjaController.refreshDelay(30, 1).inSeconds, 60);
  });

  testWidgets('auto refresh: no overlap, stops in the background, resumes at once', (tester) async {
    final (ctrl, state) = await connected();
    final afterConnect = router.reads;
    await tester.pump(const Duration(seconds: 5));
    expect(router.reads, afterConnect + 1);

    final gate = Completer<void>();
    router.holdSignal = gate.future;
    await tester.pump(const Duration(seconds: 5));
    await tester.pump(const Duration(seconds: 60));
    expect(router.reads, afterConnect + 2); // still waiting for the slow one
    router.holdSignal = null;
    gate.complete();
    await tester.pump();

    ctrl
      ..setCaKeepalive(true)
      ..setForeground(false);
    final reads = router.reads;
    await tester.pump(const Duration(minutes: 5));
    expect(router.reads, reads);
    expect(lab.keepalives, 0);

    ctrl.setForeground(true);
    await tester.pump();
    expect(router.reads, reads + 1);
    await tester.pump(const Duration(seconds: 2));
    expect(lab.keepalives, 1);

    ctrl.setRefreshSeconds(0);
    final last = router.reads;
    await tester.pump(const Duration(minutes: 1));
    expect(router.reads, last);
    expect(state().connected, isTrue);
    await ctrl.disconnect();
    expect(router.closed, isTrue);
  });

  test('two failed reads show the router as not answering, one good read clears it', () async {
    final (ctrl, state) = await connected();
    router.readError = const SocketException('gone');
    await ctrl.refreshSignal();
    expect(state().refreshFailing, isFalse);
    await ctrl.refreshSignal();
    expect(state().refreshFailing, isTrue);
    router.readError = null;
    await ctrl.refreshSignal();
    expect(state().refreshFailing, isFalse);
  });

  test('SMS: read and delete', () async {
    final (ctrl, state) = await connected();
    expect(state().sms, isNull);
    await ctrl.loadSms();
    expect(state().sms, hasLength(2));
    await ctrl.deleteSms(state().sms!.first);
    expect(state().sms!.single.id, '8');
    expect(router.inbox.single.id, '8');
  });

  test('cell lock refuses bad numbers', () async {
    final (ctrl, state) = await connected();
    await ctrl.lockCell('504', '1300', true);
    expect(state().notice!.text, MawjaStrings.of(state().lang, 'cell_lock_invalid'));
    await ctrl.lockCell('100', '1300', true);
    expect(state().notice!.text, MawjaStrings.of(state().lang, 'cell_lock_sent'));
  });

  test('deleting a profile keeps another one active and clears its own', () async {
    final (ctrl, state) = await connected();
    await ctrl.saveProfile('a', '1.1.1.1', 'x');
    await ctrl.saveProfile('b', '1.1.1.2', 'y');
    await ctrl.deleteProfile('a');
    expect(state().activeProfileName, 'b');
    await ctrl.deleteProfile('b');
    expect(state().activeProfileName, isNull);
  });

  group('texts', () {
    test('every key has all three languages with the same placeholders', () {
      Set<String?> holes(String s) => RegExp(r'\{(\w+)\}').allMatches(s).map((m) => m[1]).toSet();
      for (final MapEntry(key: key, value: row) in MawjaStrings.table.entries) {
        expect(row.keys.toSet(), AppLanguage.values.toSet(), reason: key);
        for (final text in row.values) {
          expect(text.trim(), isNotEmpty, reason: key);
          expect(holes(text), holes(row[AppLanguage.en]!), reason: key);
        }
      }
    });

    test('every key used in the code exists', () {
      final used = <String>{
        ...saudiBandPresets.map((p) => p.descKey),
        ...networkModesCatalog.map((m) => m.labelKey),
      };
      final call = RegExp(r"""(?:\bt\(|_notify\(|MawjaStrings\.(?:of|format)\([\w.]+,)\s*'(\w+)'""");
      for (final f in Directory('lib').listSync(recursive: true).whereType<File>().where((f) => f.path.endsWith('.dart'))) {
        used.addAll(call.allMatches(f.readAsStringSync()).map((m) => m[1]!));
      }
      expect(used.length, greaterThan(80));
      expect(used.difference(MawjaStrings.table.keys.toSet()), isEmpty);
    });

    test('values are isolated in Arabic so band lists keep their order', () {
      expect(MawjaStrings.format(AppLanguage.en, 'lock_done', {'bands': 'B3 + n78'}), 'Applied: B3 + n78');
      expect(MawjaStrings.format(AppLanguage.ar, 'lock_done', {'bands': 'B3 + n78'}), contains('\u2068B3 + n78\u2069'));
    });
  });
}
