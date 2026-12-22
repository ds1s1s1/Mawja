/// 240-degree RepaintBoundary-isolated RF arc gauge with tabular figures.
library;

import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/theme.dart';

class ArcSignalGauge extends StatelessWidget {
  const ArcSignalGauge({
    super.key,
    required this.title,
    required this.valueLabel,
    required this.norm,
    required this.sinr,
    required this.rsrq,
    required this.accent,
    required this.active,
  });

  final String title;
  final String valueLabel;
  final double norm;
  final String sinr;
  final String rsrq;
  final Color accent;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final cleanNum = valueLabel.replaceAll(RegExp(r'dBm', caseSensitive: false), '').trim();
    return RepaintBoundary(
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: MawjaColors.well,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: MawjaColors.hairline),
        ),
        child: Column(
          children: [
            Row(
              children: [
                Container(
                  width: 8,
                  height: 8,
                  decoration: BoxDecoration(color: active ? accent : MawjaColors.textMuted, shape: BoxShape.circle),
                ),
                const SizedBox(width: 6),
                Text(title, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
              ],
            ),
            const SizedBox(height: 8),
            SizedBox(
              width: 96,
              height: 96,
              child: TweenAnimationBuilder<double>(
                tween: Tween<double>(end: active ? norm.clamp(0.0, 1.0) : 0.0),
                duration: const Duration(milliseconds: 280),
                curve: Curves.easeOutCubic,
                builder: (context, val, _) {
                  return CustomPaint(
                    painter: _ArcPainter(progress: val, color: active ? accent : MawjaColors.textMuted),
                    child: Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            active ? cleanNum : '--',
                            textDirection: TextDirection.ltr, // keeps the minus sign in front in Arabic
                            style: const TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w700,
                              fontFeatures: [FontFeature.tabularFigures()],
                            ),
                          ),
                          const Text('dBm', style: TextStyle(fontSize: 10, color: MawjaColors.textMuted)),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 6),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                _MiniStat(label: 'SINR', value: active ? sinr : '--'),
                _MiniStat(label: 'RSRQ', value: active ? rsrq : '--'),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _MiniStat extends StatelessWidget {
  const _MiniStat({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontSize: 10, color: MawjaColors.textMuted)),
        Text(
          value,
          textDirection: TextDirection.ltr,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            fontFeatures: [FontFeature.tabularFigures()],
          ),
        ),
      ],
    );
  }
}

class _ArcPainter extends CustomPainter {
  _ArcPainter({required this.progress, required this.color});
  final double progress;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    const startAngle = 150 * pi / 180;
    const sweepTotal = 240 * pi / 180;
    final rect = Rect.fromLTWH(6, 6, size.width - 12, size.height - 12);

    final trackPaint = Paint()
      ..color = const Color(0xFF1B2840)
      ..strokeWidth = 7
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(rect, startAngle, sweepTotal, false, trackPaint);

    if (progress > 0.01) {
      final activePaint = Paint()
        ..color = color
        ..strokeWidth = 7
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round;
      canvas.drawArc(rect, startAngle, sweepTotal * progress, false, activePaint);
    }
  }

  @override
  bool shouldRepaint(covariant _ArcPainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.color != color;
}
