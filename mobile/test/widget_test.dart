import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/core/i18n.dart';
import 'package:mawja_mobile/core/theme.dart';
import 'package:mawja_mobile/main.dart';
import 'package:mawja_mobile/services/signal_history.dart';
import 'package:mawja_mobile/state/mawja_controller.dart';
import 'package:mawja_mobile/ui/widgets/custom_controls.dart';
import 'package:mawja_mobile/ui/widgets/signal_history_chart.dart';

import 'fake_router.dart';

void main() {
  setUpAll(loadAppFonts);

  testWidgets('Splash animates cleanly, fresh install has zero personal defaults, and router tabs gate cleanly',
      (WidgetTester tester) async {
    await tester.pumpWidget(const ProviderScope(child: MawjaMobileApp()));
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.textContaining('7.0.1'), findsOneWidget);

    // Wait for splash intro to finish and transition into MawjaHomeShell
    await tester.pump(const Duration(milliseconds: 1600));
    await tester.pumpAndSettle();

    // Fresh-install privacy check: no pre-selected modem, no fake 5G EN-DC data
    final container = ProviderScope.containerOf(tester.element(find.byType(MawjaHomeShell)));
    final st = container.read(mawjaControllerProvider);
    expect(st.selectedModel, isNull);
    expect(st.selected4g, isEmpty);
    expect(st.selected5g, isEmpty);
    expect(st.connected, isFalse);

    expect(find.text('اختر موديل الراوتر...'), findsOneWidget);
    expect(find.text('5G EN-DC'), findsNothing);

    // Open searchable RouterPickerSheet and verify search across brands
    await tester.tap(find.text('اختر موديل الراوتر...'));
    await tester.pumpAndSettle();
    expect(find.text('TP-Link'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, 'Brovi');
    await tester.pumpAndSettle();
    expect(find.textContaining('H155-383'), findsAtLeastNWidgets(1));
    await tester.enterText(find.byType(TextField).last, 'Huawei');
    await tester.pumpAndSettle();
    expect(find.textContaining('H122-373'), findsAtLeastNWidgets(1));
    await tester.enterText(find.byType(TextField).last, 'H138');
    await tester.pumpAndSettle();
    expect(find.textContaining('H138-380'), findsAtLeastNWidgets(1));
    await tester.enterText(find.byType(TextField).last, 'ZTE');
    await tester.pumpAndSettle();
    expect(find.textContaining('MC888'), findsAtLeastNWidgets(1));

    // Dismiss sheet without selecting
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();

    // Tab 2 (Bands) must show ConnectRequiredGate instead of pre-checked bands
    await tester.tap(find.text('الترددات'));
    await tester.pumpAndSettle();
    expect(find.text('اتصل بالراوتر أولاً'), findsOneWidget);

    // Switch language to English and verify gate text updates
    await tester.tap(find.text('EN'));
    await tester.pumpAndSettle();
    expect(find.text('Connect to your router first'), findsOneWidget);

    // Verify error classification + visible connection-rejection alert on SignalScreen
    expect(MawjaController.classifyConnectionErrorKey(Exception('71233')), 'err_wrong_creds');
    expect(MawjaController.classifyConnectionErrorKey(Exception('71235')), 'err_locked_out');
    expect(MawjaController.classifyConnectionErrorKey(Exception('SocketException: Connection refused')), 'err_unreachable');

    await tester.tap(find.text('AR'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('الإشارة'));
    await tester.pumpAndSettle();
    container.read(mawjaControllerProvider.notifier).state = container.read(mawjaControllerProvider).copyWith(
          connectionError: 'كلمة المرور أو اسم المستخدم غير صحيح — تم إيقاف المحاولات لمنع حظر الحساب.',
          connectionErrorDetail: 'TpLinkAuthException: Wrong username or password (71233)',
        );
    await tester.pumpAndSettle();
    expect(find.text('فشل الاتصال بالراوتر'), findsOneWidget);
    expect(find.textContaining('71233'), findsOneWidget);
  });

  testWidgets('history chart draws both networks, answers a tap, and handles gaps and single readings', (tester) async {
    final start = DateTime(2026, 12, 22, 18);
    final history = [
      for (var i = 0; i < 40; i++)
        SignalSample(
          at: start.add(Duration(seconds: 15 * i + (i > 20 ? 600 : 0))),
          rsrp4g: -90.0 - i % 5,
          rsrp5g: i == 10 || i > 30 ? -80.0 + i % 3 : null,
          sinr4g: 10,
        ),
    ];
    var cleared = 0;
    Widget card(List<SignalSample> h) => MaterialApp(
          theme: buildMawjaTheme(),
          home: Scaffold(
            body: ListView(
              children: [
                SignalHistoryCard(lang: AppLanguage.en, history: h, onCopyCsv: () {}, onClear: () => cleared++),
              ],
            ),
          ),
        );
    await tester.pumpWidget(card(history));
    expect(find.textContaining('-94.0'), findsOneWidget); // table: 4G minimum
    expect(find.text('5G'), findsOneWidget);
    final chart = find.descendant(of: find.byType(SignalHistoryCard), matching: find.byType(RepaintBoundary)).last;
    await tester.tapAt(tester.getCenter(chart));
    await tester.pump();

    await tester.tap(find.text('SINR'));
    await tester.pump();
    expect(find.text('5G'), findsNothing); // no 5G SINR in this data
    await tester.tap(find.text('All'));
    await tester.pump();
    await tester.tap(find.byTooltip('Clear history'));
    expect(cleared, 1);

    await tester.pumpWidget(card([history.first]));
    expect(find.text('No readings in this period.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('chart axis has round limits and at most four steps', () {
    expect(axisFor(-94, -78), (lo: -95.0, hi: -75.0, step: 5.0));
    expect(axisFor(10, 10), (lo: 10.0, hi: 12.0, step: 2.0));
    final wide = axisFor(-140, 30);
    expect((wide.hi - wide.lo) / wide.step, lessThanOrEqualTo(4));
  });

  testWidgets('screen readers hear which band is chosen', (tester) async {
    tester.view
      ..physicalSize = const Size(800, 2000)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final handle = tester.ensureSemantics();
    FlutterSecureStorage.setMockInitialValues({});
    silencePlugins();
    final router = FakeRouter();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [routerFactoryProvider.overrideWithValue((m, ip, pw) => router)],
        child: const MawjaMobileApp(),
      ),
    );
    await tester.pump(const Duration(milliseconds: 1600));
    await tester.pumpAndSettle();
    final container = ProviderScope.containerOf(tester.element(find.byType(MawjaHomeShell)));
    final ctrl = container.read(mawjaControllerProvider.notifier)..setModel(supportedRouterModels.first);
    await ctrl.connect('192.168.1.1', 'pw');
    ctrl
      ..toggleBand4g(3)
      ..setTab(1);
    await tester.pump(); // starts the fade between tabs
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    final tiles = find.byType(BandTile);
    final chosen = [for (final e in tiles.evaluate()) (e.widget as BandTile).selected];
    expect(chosen, containsAll([true, false]));
    for (var i = 0; i < chosen.length; i++) {
      expect(tester.getSemantics(tiles.at(i)), isSemantics(isButton: true, isSelected: chosen[i], hasTapAction: true));
    }
    handle.dispose();
    await ctrl.disconnect();
    await tester.pumpAndSettle();
  });

  for (final lang in AppLanguage.values) {
    testWidgets('all connected screens fit a small phone in ${lang.name}', (tester) async {
      tester.view
        ..physicalSize = const Size(360, 640)
        ..devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      FlutterSecureStorage.setMockInitialValues({});
      silencePlugins();
      final router = FakeRouter()..signal = fakeSignal(rsrp5g: '-80dBm');
      await tester.pumpWidget(
        ProviderScope(
          overrides: [routerFactoryProvider.overrideWithValue((m, ip, pw) => router)],
          child: const MawjaMobileApp(),
        ),
      );
      await tester.pump(const Duration(milliseconds: 1600));
      await tester.pumpAndSettle();
      final container = ProviderScope.containerOf(tester.element(find.byType(MawjaHomeShell)));
      final ctrl = container.read(mawjaControllerProvider.notifier)
        ..setLanguage(lang)
        ..setModel(supportedRouterModels.first)
        ..setRefreshSeconds(30);
      await ctrl.connect('192.168.1.1', 'pw');
      await tester.pump(const Duration(seconds: 31)); // second history sample
      ctrl.toggleBand4g(3);
      await ctrl.saveCustomPreset('roof');
      await ctrl.loadSms();
      for (var tab = 0; tab < 5; tab++) {
        ctrl.setTab(tab);
        await tester.pump(const Duration(milliseconds: 400));
        for (var i = 0; i < 8; i++) {
          await tester.drag(find.byType(ListView).last, const Offset(0, -500));
          await tester.pump(const Duration(milliseconds: 100));
        }
      }
      expect(find.text('again'), findsOneWidget); // SMS on the last tab
      await ctrl.disconnect();
      await tester.pumpAndSettle();
    });
  }
}
