/// Animated Mawja Splash Screen: concentric RF wave ripples + glowing triple-wave logo.
library;

import 'dart:async';
import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/constants.dart';
import '../../core/i18n.dart';
import '../../core/theme.dart';
import 'custom_controls.dart';

class MawjaSplashScreen extends StatefulWidget {
  const MawjaSplashScreen({
    super.key,
    required this.lang,
    required this.onFinished,
  });

  final AppLanguage lang;
  final VoidCallback onFinished;

  @override
  State<MawjaSplashScreen> createState() => _MawjaSplashScreenState();
}

class _MawjaSplashScreenState extends State<MawjaSplashScreen> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  Timer? _doneTimer;
  bool _completed = false;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    )..forward();
    _doneTimer = Timer(const Duration(milliseconds: 1450), _finish);
  }

  void _finish() {
    if (_completed || !mounted) return;
    _completed = true;
    _doneTimer?.cancel();
    widget.onFinished();
  }

  @override
  void dispose() {
    _doneTimer?.cancel();
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final title = MawjaStrings.of(widget.lang, 'app_title');
    final sub = MawjaStrings.of(widget.lang, 'splash_sub');

    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: _finish,
      child: Scaffold(
        backgroundColor: MawjaColors.canvas,
        body: Center(
          child: AnimatedBuilder(
            animation: _ctrl,
            builder: (context, _) {
              final t = _ctrl.value;
              final scale = 0.86 + 0.14 * Curves.easeOutBack.transform(min(1.0, t * 1.4));
              final textOpacity = Curves.easeOut.transform(((t - 0.25) / 0.55).clamp(0.0, 1.0));
              return Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SizedBox(
                    width: 150,
                    height: 150,
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        CustomPaint(
                          size: const Size(150, 150),
                          painter: _RipplePainter(progress: t),
                        ),
                        Transform.scale(
                          scale: scale,
                          child: Container(
                            width: 78,
                            height: 78,
                            decoration: BoxDecoration(
                              color: MawjaColors.surface,
                              borderRadius: BorderRadius.circular(22),
                              border: Border.all(color: MawjaColors.nr.withValues(alpha: 0.45), width: 1.5),
                            ),
                            child: Center(
                              child: MawjaWaveLogo(size: 46, phase: t * 2 * pi),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  Opacity(
                    opacity: textOpacity,
                    child: Column(
                      children: [
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              title,
                              style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(width: 8),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: BoxDecoration(
                                color: MawjaColors.well,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: MawjaColors.hairline),
                              ),
                              child: Text(
                                'v$appVersion',
                                style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.nr),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          sub,
                          style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted),
                        ),
                      ],
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _RipplePainter extends CustomPainter {
  _RipplePainter({required this.progress});
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    for (var i = 0; i < 3; i++) {
      final p = ((progress - i * 0.16).clamp(0.0, 1.0));
      if (p <= 0) continue;
      final radius = 38.0 + p * 36.0;
      final paint = Paint()
        ..color = (i == 0 ? MawjaColors.primary : MawjaColors.endc).withValues(alpha: (1.0 - p) * 0.4)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6;
      canvas.drawCircle(center, radius, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _RipplePainter oldDelegate) => oldDelegate.progress != progress;
}
