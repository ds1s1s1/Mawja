import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mawja_mobile/main.dart';
import 'package:mawja_mobile/state/mawja_controller.dart';

void main() {
  testWidgets('Splash animates cleanly, fresh install has zero personal defaults, and router tabs gate cleanly',
      (WidgetTester tester) async {
    await tester.pumpWidget(const ProviderScope(child: MawjaMobileApp()));
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.textContaining('6.2.0'), findsOneWidget);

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
}
