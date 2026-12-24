/// Shared controls: logo, language pill, router picker, band tile, connect gate, dialogs.
library;

import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/constants.dart';
import '../../core/i18n.dart';
import '../../core/theme.dart';

class MawjaWaveLogo extends StatelessWidget {
  const MawjaWaveLogo({super.key, this.size = 24, this.phase = 0});
  final double size;
  final double phase;

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      size: Size(size, size),
      painter: _WaveLogoPainter(phase: phase),
    );
  }
}

class _WaveLogoPainter extends CustomPainter {
  _WaveLogoPainter({required this.phase});
  final double phase;

  @override
  void paint(Canvas canvas, Size size) {
    final colors = [MawjaColors.primary, MawjaColors.nr, MawjaColors.endc];
    for (var w = 0; w < 3; w++) {
      final yBase = size.height * (0.28 + w * 0.22);
      final path = Path();
      for (var x = 0.0; x <= size.width; x += 2.0) {
        final nx = (x / size.width) * 2 * pi;
        final y = yBase + sin(nx + phase + w * 0.7) * (size.height * 0.08);
        if (x == 0) {
          path.moveTo(x, y);
        } else {
          path.lineTo(x, y);
        }
      }
      final paint = Paint()
        ..color = colors[w]
        ..strokeWidth = max(2.0, size.width * 0.085)
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round;
      canvas.drawPath(path, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _WaveLogoPainter oldDelegate) => oldDelegate.phase != phase;
}

class CompactLangPill extends StatelessWidget {
  const CompactLangPill({super.key, required this.selected, required this.onSelect});
  final AppLanguage selected;
  final ValueChanged<AppLanguage> onSelect;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 30,
      padding: const EdgeInsets.all(2),
      decoration: BoxDecoration(
        color: MawjaColors.well,
        borderRadius: BorderRadius.circular(9),
        border: Border.all(color: MawjaColors.hairline),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: AppLanguage.values.map((lang) {
          final active = lang == selected;
          return Semantics(
            button: true,
            selected: active,
            child: GestureDetector(
              onTap: () => onSelect(lang),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                padding: const EdgeInsets.symmetric(horizontal: 9),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: active ? MawjaColors.accentBlue : Colors.transparent,
                  borderRadius: BorderRadius.circular(7),
                ),
                child: Text(
                  lang.shortLabel,
                  style: MawjaTypography.mono.copyWith(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: active ? Colors.white : MawjaColors.textMuted,
                  ),
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}

/// Bespoke 2-line frequency band tile (`B3 · 1800MHz` / `n77 · 3500MHz`) with animated selection.
class BandTile extends StatelessWidget {
  const BandTile({
    super.key,
    required this.meta,
    required this.selected,
    required this.onTap,
  });

  final BandMeta meta;
  final bool selected;
  final VoidCallback onTap;

  Color get _tierColor => switch (meta.tier) {
        BandTier.low => MawjaColors.endc,
        BandTier.mid => MawjaColors.primary,
        BandTier.high => MawjaColors.warn,
        BandTier.nr => MawjaColors.nr,
      };

  @override
  Widget build(BuildContext context) {
    final accent = _tierColor;
    return Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedScale(
          scale: selected ? 1.0 : 0.985,
          duration: const Duration(milliseconds: 140),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 160),
            constraints: const BoxConstraints(minHeight: 50, minWidth: 66),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            decoration: BoxDecoration(
              color: selected ? accent.withValues(alpha: 0.16) : MawjaColors.well,
              borderRadius: BorderRadius.circular(11),
              border: Border.all(
                color: selected ? accent.withValues(alpha: 0.85) : MawjaColors.hairline,
                width: selected ? 1.4 : 1.0,
              ),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(color: accent, shape: BoxShape.circle),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      meta.label,
                      style: MawjaTypography.mono.copyWith(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                        color: selected ? Colors.white : MawjaColors.textPrimary,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 2),
                Text(
                  meta.freqMhz,
                  style: MawjaTypography.mono.copyWith(
                    fontSize: 10,
                    color: selected ? accent : MawjaColors.textMuted,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Centered locked-state card shown on router tabs before the user connects.
class ConnectRequiredGate extends StatelessWidget {
  const ConnectRequiredGate({
    super.key,
    required this.lang,
    required this.onGoConnect,
  });

  final AppLanguage lang;
  final VoidCallback onGoConnect;

  @override
  Widget build(BuildContext context) {
    String t(String k) => MawjaStrings.of(lang, k);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(
                    color: MawjaColors.well,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: MawjaColors.primary.withValues(alpha: 0.35)),
                  ),
                  child: const Icon(Icons.router_outlined, color: MawjaColors.primary, size: 28),
                ),
                const SizedBox(height: 16),
                Text(
                  t('connect_gate_title'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                Text(
                  t('connect_gate_desc'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 13, color: MawjaColors.textMuted, height: 1.5),
                ),
                const SizedBox(height: 18),
                ElevatedButton.icon(
                  onPressed: onGoConnect,
                  icon: const Icon(Icons.login_rounded),
                  label: Text(t('go_connect')),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Searchable Bottom Sheet listing all 20 supported router models grouped by brand.
Future<RouterModelSpec?> showRouterPickerSheet(
  BuildContext context, {
  required AppLanguage lang,
  RouterModelSpec? current,
}) {
  return showModalBottomSheet<RouterModelSpec>(
    context: context,
    isScrollControlled: true,
    backgroundColor: MawjaColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
    ),
    builder: (ctx) => _RouterPickerBody(lang: lang, current: current),
  );
}

class _RouterPickerBody extends StatefulWidget {
  const _RouterPickerBody({required this.lang, this.current});
  final AppLanguage lang;
  final RouterModelSpec? current;

  @override
  State<_RouterPickerBody> createState() => _RouterPickerBodyState();
}

class _RouterPickerBodyState extends State<_RouterPickerBody> {
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final q = _query.trim().toLowerCase();
    final filtered = supportedRouterModels
        .where((m) => q.isEmpty || m.name.toLowerCase().contains(q) || m.brand.toLowerCase().contains(q))
        .toList();
    final brands = ['TP-Link', 'Brovi', 'Huawei', 'ZTE'];

    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.75,
      maxChildSize: 0.92,
      minChildSize: 0.5,
      builder: (context, scrollCtrl) {
        return Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
          child: Column(
            children: [
              Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(color: MawjaColors.hairline, borderRadius: BorderRadius.circular(2)),
              ),
              const SizedBox(height: 12),
              TextField(
                onChanged: (v) => setState(() => _query = v),
                decoration: InputDecoration(
                  hintText: MawjaStrings.of(widget.lang, 'search_models'),
                  prefixIcon: const Icon(Icons.search, size: 20),
                ),
              ),
              const SizedBox(height: 12),
              Expanded(
                child: ListView(
                  controller: scrollCtrl,
                  children: [
                    for (final brand in brands) ...[
                      if (filtered.any((m) => m.brand == brand)) ...[
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 4),
                          child: Text(
                            brand,
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: MawjaColors.primary,
                            ),
                          ),
                        ),
                        for (final m in filtered.where((x) => x.brand == brand))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: ListTile(
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(12),
                                side: BorderSide(
                                  color: widget.current?.name == m.name ? MawjaColors.primary : MawjaColors.hairline,
                                ),
                              ),
                              tileColor: MawjaColors.well,
                              leading: const Icon(Icons.router, color: MawjaColors.nr, size: 20),
                              title: Text(m.name, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                              subtitle: Text(m.defaultIp, style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted)),
                              trailing: widget.current?.name == m.name
                                  ? const Icon(Icons.check_circle, color: MawjaColors.endc, size: 20)
                                  : null,
                              onTap: () => Navigator.of(context).pop(m),
                            ),
                          ),
                      ],
                    ],
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

/// Yes/no question before something that cannot be undone or can cut the service.
Future<bool> confirmAction(BuildContext context, AppLanguage lang, {required String text, required String action}) async =>
    await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: MawjaColors.surface,
        content: Text(text),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(MawjaStrings.of(lang, 'cancel'))),
          ElevatedButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(action)),
        ],
      ),
    ) ??
    false;

/// Asks for a name. Null when cancelled or left empty.
Future<String?> askName(BuildContext context, AppLanguage lang, {required String title, required String label}) async {
  var name = '';
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: MawjaColors.surface,
      title: Text(title),
      content: TextField(
        autofocus: true,
        onChanged: (v) => name = v,
        onSubmitted: (_) => Navigator.of(ctx).pop(true),
        decoration: InputDecoration(labelText: label),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(MawjaStrings.of(lang, 'cancel'))),
        ElevatedButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(title)),
      ],
    ),
  );
  return ok == true && name.trim().isNotEmpty ? name.trim() : null;
}
