/// BiDi-isolated horizontal per-carrier CA / EN-DC badge strip + formatted Rx/Tx.
library;

import 'package:material_ui/material_ui.dart';

import '../../core/signal_utils.dart';
import '../../core/theme.dart';
import '../../routers/router_models.dart';

class CarrierStrip extends StatelessWidget {
  const CarrierStrip({super.key, required this.signal});
  final UnifiedSignal signal;

  @override
  Widget build(BuildContext context) {
    final chips = <Widget>[
      _BadgeChip(
        label: signal.techBadge,
        color: signal.isEndc ? MawjaColors.endc : MawjaColors.primary,
        bold: true,
      ),
      if (signal.ltePcell != null)
        _BadgeChip(
          label: '${signal.ltePcell!.bandLabel}${signal.ltePcell!.dlBwMhz != null ? ' · ${signal.ltePcell!.dlBwMhz}MHz' : ''}',
          color: MawjaColors.primary,
        ),
      for (final c in signal.lteScells)
        _BadgeChip(
          label: '${c.bandLabel}${c.dlBwMhz != null ? ' · ${c.dlBwMhz}MHz' : ''}',
          color: MawjaColors.primary.withValues(alpha: 0.75),
        ),
      if (signal.nrPcell != null)
        _BadgeChip(
          label: '${signal.nrPcell!.bandLabel}${signal.nrPcell!.dlBwMhz != null ? ' · ${signal.nrPcell!.dlBwMhz}MHz' : ''}',
          color: MawjaColors.endc,
        ),
      for (final c in signal.nrScells)
        _BadgeChip(
          label: '${c.bandLabel}${c.dlBwMhz != null ? ' · ${c.dlBwMhz}MHz' : ''}',
          color: MawjaColors.nr,
        ),
    ];

    return Directionality(
      textDirection: TextDirection.ltr,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: MawjaColors.well,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: MawjaColors.hairline),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: chips
                    .map((w) => Padding(padding: const EdgeInsets.only(right: 6), child: w))
                    .toList(),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              '↓ ${formatThroughput(signal.rxBytesPerSec)}   ↑ ${formatThroughput(signal.txBytesPerSec)}   PCI ${signal.pci}',
              style: const TextStyle(
                fontSize: 11,
                color: MawjaColors.textMuted,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _BadgeChip extends StatelessWidget {
  const _BadgeChip({required this.label, required this.color, this.bold = false});
  final String label;
  final Color color;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: bold ? FontWeight.w700 : FontWeight.w600,
          color: color,
          fontFeatures: const [FontFeature.tabularFigures()],
        ),
      ),
    );
  }
}
