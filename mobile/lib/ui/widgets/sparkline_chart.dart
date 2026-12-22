/// RepaintBoundary-isolated rolling 60-sample SINR sparkline chart.
library;

import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/theme.dart';

class SparklineChart extends StatelessWidget {
  const SparklineChart({
    super.key,
    required this.samples,
    this.color = MawjaColors.endc,
  });

  final List<double> samples;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return RepaintBoundary(
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: SizedBox(
          height: 64,
          width: double.infinity,
          child: CustomPaint(
            painter: _SparkPainter(samples: samples, color: color),
          ),
        ),
      ),
    );
  }
}

class _SparkPainter extends CustomPainter {
  _SparkPainter({required this.samples, required this.color});
  final List<double> samples;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final gridPaint = Paint()
      ..color = MawjaColors.hairline
      ..strokeWidth = 1;
    canvas.drawLine(Offset(0, size.height * 0.3), Offset(size.width, size.height * 0.3), gridPaint);
    canvas.drawLine(Offset(0, size.height * 0.7), Offset(size.width, size.height * 0.7), gridPaint);

    if (samples.length < 2) return;
    final minV = samples.reduce(min);
    final maxV = samples.reduce(max);
    final range = max(4.0, maxV - minV);

    final path = Path();
    for (var i = 0; i < samples.length; i++) {
      final x = (i / (samples.length - 1)) * size.width;
      final y = size.height - 6 - ((samples[i] - minV) / range) * (size.height - 12);
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
    }

    final linePaint = Paint()
      ..color = color
      ..strokeWidth = 2.2
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant _SparkPainter oldDelegate) =>
      oldDelegate.samples != samples || oldDelegate.color != color;
}
