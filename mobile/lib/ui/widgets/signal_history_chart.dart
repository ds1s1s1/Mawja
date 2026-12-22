/// Saved signal readings as a line chart (4G and 5G on one axis) with a min/avg/max table.
library;

import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/theme.dart';
import '../../services/signal_history.dart';

typedef _Series = ({String name, Color color, double? Function(SignalSample) value});

const Color _lteColor = Color(0xFF3B82F6);
const Color _nrColor = Color(0xFF10B981);

/// No reading for this long means the app was closed or the router was away: the line breaks.
const Duration _gap = Duration(minutes: 2);

const double _rightPad = 24;
const double _leftPad = 34;

class SignalHistoryCard extends StatefulWidget {
  const SignalHistoryCard({
    super.key,
    required this.lang,
    required this.history,
    required this.onCopyCsv,
    required this.onClear,
  });

  final AppLanguage lang;
  final List<SignalSample> history;
  final VoidCallback onCopyCsv;
  final VoidCallback onClear;

  @override
  State<SignalHistoryCard> createState() => _SignalHistoryCardState();
}

class _SignalHistoryCardState extends State<SignalHistoryCard> {
  bool _sinr = false;
  Duration? _range = const Duration(minutes: 15); // null = everything
  SignalSample? _picked;

  List<_Series> get _allSeries => _sinr
      ? [(name: '4G', color: _lteColor, value: (s) => s.sinr4g), (name: '5G', color: _nrColor, value: (s) => s.sinr5g)]
      : [(name: '4G', color: _lteColor, value: (s) => s.rsrp4g), (name: '5G', color: _nrColor, value: (s) => s.rsrp5g)];

  void _pick(double x, double width, List<SignalSample> shown) {
    final first = shown.first.at.millisecondsSinceEpoch;
    final span = shown.last.at.millisecondsSinceEpoch - first;
    final at = first + ((x - _leftPad) / (width - _leftPad - _rightPad)).clamp(0.0, 1.0) * span;
    double far(SignalSample s) => (s.at.millisecondsSinceEpoch - at).abs();
    setState(() => _picked = shown.reduce((a, b) => far(a) <= far(b) ? a : b));
  }

  @override
  Widget build(BuildContext context) {
    String t(String k) => MawjaStrings.of(widget.lang, k);
    final range = _range;
    final shown = range == null
        ? widget.history
        : widget.history.where((s) => widget.history.last.at.difference(s.at) <= range).toList();
    final series = _allSeries.where((e) => shown.any((s) => e.value(s) != null)).toList();
    final picked = shown.contains(_picked) ? _picked : null;
    final unit = _sinr ? 'dB' : 'dBm';

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(t('signal_history'), style: const TextStyle(fontWeight: FontWeight.w700))),
                IconButton(tooltip: t('copy_csv'), onPressed: widget.onCopyCsv, icon: const Icon(Icons.copy, size: 18)),
                IconButton(
                  tooltip: t('clear_history'),
                  onPressed: widget.onClear,
                  icon: const Icon(Icons.delete_outline, size: 20),
                ),
              ],
            ),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _Segments<bool>(
                  options: const {false: 'RSRP', true: 'SINR'},
                  value: _sinr,
                  onChanged: (v) => setState(() => _sinr = v),
                ),
                _Segments<Duration?>(
                  options: {
                    const Duration(minutes: 15): t('range_15m'),
                    const Duration(hours: 1): t('range_1h'),
                    null: t('range_all'),
                  },
                  value: _range,
                  onChanged: (v) => setState(() => _range = v),
                ),
              ],
            ),
            const SizedBox(height: 12),
            if (shown.length < 2 || series.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 24),
                child: Text(
                  t('no_samples'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted),
                ),
              )
            else ...[
              Directionality(
                textDirection: TextDirection.ltr,
                child: LayoutBuilder(
                  builder: (context, box) => GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    onTapUp: (d) => _pick(d.localPosition.dx, box.maxWidth, shown),
                    onHorizontalDragUpdate: (d) => _pick(d.localPosition.dx, box.maxWidth, shown),
                    child: RepaintBoundary(
                      child: CustomPaint(
                        size: Size(box.maxWidth, 170),
                        painter: _HistoryPainter(shown: shown, series: series, picked: picked, unit: unit),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              _StatsTable(lang: widget.lang, shown: shown, series: series, unit: unit),
            ],
          ],
        ),
      ),
    );
  }
}

class _Segments<T> extends StatelessWidget {
  const _Segments({required this.options, required this.value, required this.onChanged});
  final Map<T, String> options;
  final T value;
  final ValueChanged<T> onChanged;

  @override
  Widget build(BuildContext context) => SegmentedButton<T>(
        showSelectedIcon: false,
        style: const ButtonStyle(visualDensity: VisualDensity.compact),
        segments: [
          for (final o in options.entries)
            ButtonSegment(value: o.key, label: Text(o.value, style: const TextStyle(fontSize: 12))),
        ],
        selected: {value},
        onSelectionChanged: (s) => onChanged(s.first),
      );
}

/// Doubles as the legend: each row starts with its line colour.
class _StatsTable extends StatelessWidget {
  const _StatsTable({required this.lang, required this.shown, required this.series, required this.unit});
  final AppLanguage lang;
  final List<SignalSample> shown;
  final List<_Series> series;
  final String unit;

  @override
  Widget build(BuildContext context) {
    Widget cell(String text, {bool head = false}) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 3),
          child: Text(
            text,
            textAlign: TextAlign.end,
            style: head
                ? const TextStyle(fontSize: 11, color: MawjaColors.textMuted)
                : MawjaTypography.mono.copyWith(fontSize: 12),
          ),
        );
    return Table(
      defaultVerticalAlignment: TableCellVerticalAlignment.middle,
      children: [
        TableRow(children: [
          cell(unit, head: true),
          for (final k in const ['stat_min', 'stat_avg', 'stat_max']) cell(MawjaStrings.of(lang, k), head: true),
        ]),
        for (final e in series)
          if (summarize(shown.map(e.value)) case final sum?)
            TableRow(children: [
              Row(
                children: [
                  Container(width: 14, height: 3, color: e.color),
                  const SizedBox(width: 6),
                  Text(e.name, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                ],
              ),
              for (final v in [sum.min, sum.avg, sum.max]) cell('\u2066${v.toStringAsFixed(1)}\u2069'), // minus sign stays in front in Arabic
            ]),
      ],
    );
  }
}

/// Round axis limits with at most four steps between them.
@visibleForTesting
({double lo, double hi, double step}) axisFor(double min, double max) {
  for (final step in const [2.0, 5.0, 10.0, 20.0, 50.0]) {
    final lo = (min / step).floor() * step;
    final hi = (max / step).ceil() * step;
    if (hi - lo <= step * 4) return (lo: lo, hi: hi == lo ? lo + step : hi, step: step);
  }
  return (lo: min, hi: max, step: max - min);
}

class _HistoryPainter extends CustomPainter {
  _HistoryPainter({required this.shown, required this.series, required this.picked, required this.unit});
  final List<SignalSample> shown;
  final List<_Series> series;
  final SignalSample? picked;
  final String unit;

  static const TextStyle _label = TextStyle(fontFamily: 'JetBrainsMono', fontSize: 10, color: MawjaColors.textMuted);

  static TextPainter _text(String s, [TextStyle style = _label]) =>
      TextPainter(text: TextSpan(text: s, style: style), textDirection: TextDirection.ltr)..layout();

  @override
  void paint(Canvas canvas, Size size) {
    final plot = Rect.fromLTRB(_leftPad, 8, size.width - _rightPad, size.height - 20);
    final values = [for (final e in series) ...shown.map(e.value).nonNulls];
    final axis = axisFor(values.reduce(min), values.reduce(max));
    final start = shown.first.at;
    final span = max(1, shown.last.at.difference(start).inMilliseconds);
    double x(DateTime at) => plot.left + at.difference(start).inMilliseconds / span * plot.width;
    double y(double v) => plot.bottom - (v - axis.lo) / (axis.hi - axis.lo) * plot.height;

    final grid = Paint()
      ..color = MawjaColors.hairline
      ..strokeWidth = 1;
    for (var v = axis.lo; v <= axis.hi + 0.001; v += axis.step) {
      canvas.drawLine(Offset(plot.left, y(v)), Offset(plot.right, y(v)), grid);
      final p = _text(v.toStringAsFixed(0));
      p.paint(canvas, Offset(plot.left - p.width - 6, y(v) - p.height / 2));
    }

    String two(int n) => n.toString().padLeft(2, '0');
    String clock(DateTime d) => '${two(d.hour)}:${two(d.minute)}';
    final days = span > const Duration(hours: 20).inMilliseconds;
    for (final f in const [0.0, 0.5, 1.0]) {
      final at = start.add(Duration(milliseconds: (span * f).round()));
      final p = _text(days ? '${at.day}/${at.month} ${clock(at)}' : clock(at));
      p.paint(canvas, Offset((plot.left + plot.width * f - p.width / 2).clamp(0, size.width - p.width), plot.bottom + 6));
    }

    final ends = <({_Series series, Offset at})>[];
    for (final e in series) {
      final line = Paint()
        ..color = e.color
        ..strokeWidth = 2
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round;
      final path = Path();
      SignalSample? prev;
      for (final s in shown) {
        final v = e.value(s);
        if (v == null) {
          prev = null;
          continue;
        }
        final o = Offset(x(s.at), y(v));
        if (prev == null || s.at.difference(prev.at) > _gap) {
          path.moveTo(o.dx, o.dy);
          path.lineTo(o.dx, o.dy); // a lone reading still shows, as a dot
        } else {
          path.lineTo(o.dx, o.dy);
        }
        prev = s;
      }
      canvas.drawPath(path, line);
      final last = e.value(shown.last);
      if (last != null) ends.add((series: e, at: Offset(x(shown.last.at), y(last))));
    }

    // Names at the line ends, pushed apart when the lines finish close together.
    ends.sort((a, b) => a.at.dy.compareTo(b.at.dy));
    final close = ends.length == 2 && ends[1].at.dy - ends[0].at.dy < 13;
    for (final (i, end) in ends.indexed) {
      _dot(canvas, end.at, end.series.color);
      final p = _text(end.series.name, _label.copyWith(color: MawjaColors.textPrimary));
      final middle = close ? (ends[0].at.dy + ends[1].at.dy) / 2 + (i == 0 ? -7 : 7) : end.at.dy;
      p.paint(canvas, Offset(plot.right + 8, middle - p.height / 2));
    }

    final sel = picked;
    if (sel == null) return;
    final sx = x(sel.at);
    canvas.drawLine(
      Offset(sx, plot.top),
      Offset(sx, plot.bottom),
      Paint()
        ..color = MawjaColors.textMuted
        ..strokeWidth = 1,
    );
    final lines = [clock(sel.at)];
    for (final e in series) {
      final v = e.value(sel);
      lines.add('${e.name} ${v == null ? '--' : '${v.toStringAsFixed(1)} $unit'}');
      if (v != null) _dot(canvas, Offset(sx, y(v)), e.color);
    }
    final tip = _text(lines.join('\n'), _label.copyWith(fontSize: 11, height: 1.5, color: MawjaColors.textPrimary));
    final w = tip.width + 16;
    final left = sx + 10 + w <= plot.right ? sx + 10 : max(0.0, sx - 10 - w);
    final box = RRect.fromRectAndRadius(Rect.fromLTWH(left, plot.top, w, tip.height + 10), const Radius.circular(8));
    canvas.drawRRect(box, Paint()..color = MawjaColors.well);
    canvas.drawRRect(
      box,
      Paint()
        ..color = MawjaColors.textMuted.withValues(alpha: 0.5)
        ..style = PaintingStyle.stroke,
    );
    tip.paint(canvas, Offset(left + 8, plot.top + 5));
  }

  void _dot(Canvas canvas, Offset at, Color color) {
    canvas.drawCircle(at, 6, Paint()..color = MawjaColors.surface);
    canvas.drawCircle(at, 4, Paint()..color = color);
  }

  @override
  bool shouldRepaint(covariant _HistoryPainter old) =>
      old.shown.length != shown.length ||
      old.shown.last != shown.last ||
      old.shown.first != shown.first ||
      old.picked != picked ||
      old.unit != unit;
}
