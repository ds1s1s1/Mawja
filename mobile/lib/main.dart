import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import 'core/constants.dart';
import 'core/i18n.dart';
import 'core/theme.dart';
import 'features/bands_screen.dart';
import 'features/lab_screen.dart';
import 'features/more_screen.dart';
import 'features/radar_align_screen.dart';
import 'features/signal_screen.dart';
import 'state/mawja_controller.dart';
import 'ui/widgets/custom_controls.dart';
import 'ui/widgets/splash_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ProviderScope(child: MawjaMobileApp()));
}

class MawjaMobileApp extends ConsumerStatefulWidget {
  const MawjaMobileApp({super.key});

  @override
  ConsumerState<MawjaMobileApp> createState() => _MawjaMobileAppState();
}

class _MawjaMobileAppState extends ConsumerState<MawjaMobileApp> {
  bool _showSplash = true;

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(mawjaControllerProvider);

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Mawja $appVersion',
      locale: st.lang.locale,
      supportedLocales: const [Locale('ar'), Locale('en'), Locale('es')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: buildMawjaTheme(outdoorHighContrast: st.outdoorContrast),
      home: AnimatedSwitcher(
        duration: const Duration(milliseconds: 360),
        child: _showSplash
            ? MawjaSplashScreen(
                lang: st.lang,
                onFinished: () => setState(() => _showSplash = false),
              )
            : const MawjaHomeShell(),
      ),
    );
  }
}

class MawjaHomeShell extends ConsumerStatefulWidget {
  const MawjaHomeShell({super.key});

  @override
  ConsumerState<MawjaHomeShell> createState() => _MawjaHomeShellState();
}

class _MawjaHomeShellState extends ConsumerState<MawjaHomeShell> {
  final TextEditingController _ipCtrl = TextEditingController(); // empty until user selects model or Auto IP
  final TextEditingController _pwdCtrl = TextEditingController();
  bool _obscurePwd = true;

  @override
  void dispose() {
    _ipCtrl.dispose();
    _pwdCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);
    ref.listen(mawjaControllerProvider.select((s) => s.notice), (_, notice) {
      if (notice == null) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(notice.text), behavior: SnackBarBehavior.floating));
    });

    final pages = [
      SignalScreen(
        key: const ValueKey('tab-0'),
        ipCtrl: _ipCtrl,
        pwdCtrl: _pwdCtrl,
        obscurePwd: _obscurePwd,
        onTogglePwd: () => setState(() => _obscurePwd = !_obscurePwd),
      ),
      const BandsScreen(key: ValueKey('tab-1')),
      const RadarAlignScreen(key: ValueKey('tab-2')),
      LabScreen(key: const ValueKey('tab-3'), routerIp: _ipCtrl.text),
      const MoreScreen(key: ValueKey('tab-4')),
    ];

    return Directionality(
      textDirection: st.lang.isRtl ? TextDirection.rtl : TextDirection.ltr,
      child: Scaffold(
        appBar: AppBar(
          backgroundColor: MawjaColors.surface,
          elevation: 0,
          scrolledUnderElevation: 0,
          title: Row(
            children: [
              const MawjaWaveLogo(size: 22),
              const SizedBox(width: 8),
              Text(
                t('app_title'),
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
              ),
              const SizedBox(width: 6),
              Text(
                'v$appVersion',
                style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted),
              ),
              const Spacer(),
              CompactLangPill(selected: st.lang, onSelect: ctrl.setLanguage),
            ],
          ),
        ),
        body: SafeArea(
          child: AnimatedSwitcher(
            duration: const Duration(milliseconds: 200),
            switchInCurve: Curves.easeOutCubic,
            child: pages[st.tabIndex],
          ),
        ),
        bottomNavigationBar: Container(
          decoration: const BoxDecoration(
            color: MawjaColors.surface,
            border: Border(top: BorderSide(color: MawjaColors.hairline)),
          ),
          child: NavigationBar(
            backgroundColor: Colors.transparent,
            elevation: 0,
            indicatorColor: MawjaColors.accentBlue.withValues(alpha: 0.2),
            selectedIndex: st.tabIndex,
            onDestinationSelected: ctrl.setTab,
            destinations: [
              NavigationDestination(icon: const Icon(Icons.network_cell_rounded), label: t('tab_signal')),
              NavigationDestination(icon: const Icon(Icons.layers_rounded), label: t('tab_bands')),
              NavigationDestination(icon: const Icon(Icons.radar_rounded), label: t('tab_radar')),
              NavigationDestination(icon: const Icon(Icons.speed_rounded), label: t('tab_lab')),
              NavigationDestination(icon: const Icon(Icons.tune_rounded), label: t('tab_more')),
            ],
          ),
        ),
      ),
    );
  }
}
