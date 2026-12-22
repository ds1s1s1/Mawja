/// Bounded signal history: what is kept, and how it is summed up for the chart.
library;

import '../core/signal_utils.dart';
import '../routers/router_models.dart';

class SignalSample {
  const SignalSample({required this.at, this.rsrp4g, this.sinr4g, this.rsrp5g, this.sinr5g});

  factory SignalSample.fromSignal(UnifiedSignal s, DateTime at) => SignalSample(
        at: at,
        rsrp4g: parseDbNum(s.rsrp4g),
        sinr4g: parseDbNum(s.sinr4g),
        rsrp5g: parseDbNum(s.rsrp5g),
        sinr5g: parseDbNum(s.sinr5g),
      );

  factory SignalSample.fromJson(List<dynamic> j) {
    double? n(int i) => (j[i] as num?)?.toDouble();
    return SignalSample(
      at: DateTime.fromMillisecondsSinceEpoch((j[0] as int) * 1000),
      rsrp4g: n(1),
      sinr4g: n(2),
      rsrp5g: n(3),
      sinr5g: n(4),
    );
  }

  final DateTime at;
  final double? rsrp4g;
  final double? sinr4g;
  final double? rsrp5g;
  final double? sinr5g;

  bool get isEmpty => rsrp4g == null && rsrp5g == null;

  // One short row per sample keeps the stored value small.
  List<num?> toJson() => [at.millisecondsSinceEpoch ~/ 1000, rsrp4g, sinr4g, rsrp5g, sinr5g];
}

/// 15 s apart, 1440 rows: six hours with the app open.
const Duration historyStep = Duration(seconds: 15);
const int historyLimit = 1440;

/// Adds a sample unless it is empty or too close to the previous one. Returns the same list when nothing was added.
List<SignalSample> addSample(List<SignalSample> history, SignalSample s) {
  if (s.isEmpty) return history;
  if (history.isNotEmpty) {
    final gap = s.at.difference(history.last.at);
    if (gap >= Duration.zero && gap < historyStep) return history;
  }
  final next = [...history, s];
  return next.length > historyLimit ? next.sublist(next.length - historyLimit) : next;
}

({double min, double avg, double max})? summarize(Iterable<double?> values) {
  final v = values.nonNulls.toList();
  if (v.isEmpty) return null;
  final sorted = [...v]..sort();
  return (min: sorted.first, avg: v.reduce((a, b) => a + b) / v.length, max: sorted.last);
}

String historyToCsv(List<SignalSample> history) => [
      'time,rsrp_4g_dbm,sinr_4g_db,rsrp_5g_dbm,sinr_5g_db',
      for (final s in history)
        [s.at.toIso8601String(), s.rsrp4g, s.sinr4g, s.rsrp5g, s.sinr5g].map((x) => x ?? '').join(','),
    ].join('\n');
