/// Tab 2: band selection and lock, own presets, Saudi presets, network mode and router scan.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/constants.dart';
import '../../core/i18n.dart';
import '../../core/theme.dart';
import '../../state/mawja_controller.dart';
import '../../ui/widgets/custom_controls.dart';

class BandsScreen extends ConsumerWidget {
  const BandsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);

    if (!st.connected) {
      return ConnectRequiredGate(lang: st.lang, onGoConnect: () => ctrl.setTab(0));
    }

    final nsaMissingAnchor = st.selected5g.isNotEmpty && st.selected4g.isEmpty;

    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Text('4G LTE', style: MawjaTypography.mono.copyWith(fontWeight: FontWeight.w700, color: MawjaColors.primary)),
                    const Spacer(),
                    TextButton(onPressed: ctrl.clearBandSelection, child: Text(t('clear_all'))),
                  ],
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: lteBandsCatalog
                      .map((b) => BandTile(
                            meta: b,
                            selected: st.selected4g.contains(b.num),
                            onTap: () => ctrl.toggleBand4g(b.num),
                          ))
                      .toList(),
                ),
                const SizedBox(height: 14),
                Text('5G NR', style: MawjaTypography.mono.copyWith(fontWeight: FontWeight.w700, color: MawjaColors.nr)),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: nrBandsCatalog
                      .map((b) => BandTile(
                            meta: b,
                            selected: st.selected5g.contains(b.num),
                            onTap: () => ctrl.toggleBand5g(b.num),
                          ))
                      .toList(),
                ),
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  childrenPadding: const EdgeInsets.only(bottom: 8),
                  expandedCrossAxisAlignment: CrossAxisAlignment.start,
                  initiallyExpanded: extraLteBands.any((b) => st.selected4g.contains(b.num)) ||
                      extraNrBands.any((b) => st.selected5g.contains(b.num)),
                  title: Text(t('more_bands'), style: const TextStyle(fontSize: 13)),
                  children: [
                    for (final (bands, selected, toggle) in [
                      (extraLteBands, st.selected4g, ctrl.toggleBand4g),
                      (extraNrBands, st.selected5g, ctrl.toggleBand5g),
                    ])
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            for (final b in bands)
                              BandTile(meta: b, selected: selected.contains(b.num), onTap: () => toggle(b.num)),
                          ],
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(t('net_mode'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: networkModesCatalog.map((m) {
                    final on = st.networkMode == m.code;
                    return Semantics(
                      button: true,
                      selected: on,
                      child: GestureDetector(
                        onTap: () => ctrl.setNetworkMode(m.code),
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                          decoration: BoxDecoration(
                            color: on ? MawjaColors.accentBlue.withValues(alpha: 0.22) : MawjaColors.well,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: on ? MawjaColors.primary : MawjaColors.hairline),
                          ),
                          child: Text(t(m.labelKey), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        ),
                      ),
                    );
                  }).toList(),
                ),
                if (nsaMissingAnchor) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: MawjaColors.warn.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: MawjaColors.warn.withValues(alpha: 0.45)),
                    ),
                    child: Text(t('nsa_warn'), style: const TextStyle(fontSize: 12, color: MawjaColors.warn)),
                  ),
                ],
                const SizedBox(height: 14),
                ElevatedButton.icon(
                  onPressed: !st.busy ? ctrl.lockSelectedBands : null,
                  icon: const Icon(Icons.lock_outline),
                  label: Text(t('lock_bands')),
                ),
                const SizedBox(height: 6),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('safe_lock'), style: const TextStyle(fontSize: 13)),
                  value: st.safeLock,
                  onChanged: ctrl.setSafeLock,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('auto_reattach'), style: const TextStyle(fontSize: 13)),
                  value: st.autoReattach,
                  onChanged: ctrl.setAutoReattach,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(t('custom_presets'), style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 6),
                if (st.customPresets.isEmpty)
                  Text(t('custom_presets_hint'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
                for (final p in st.customPresets)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    onTap: !st.busy ? () => ctrl.applyCustomPreset(p) : null,
                    title: Text(p.name, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                    subtitle: Text(
                      p.label,
                      textDirection: TextDirection.ltr,
                      style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted),
                    ),
                    trailing: IconButton(
                      tooltip: t('delete'),
                      icon: const Icon(Icons.delete_outline, size: 20),
                      onPressed: () async {
                        final text = MawjaStrings.format(st.lang, 'delete_preset_q', {'name': p.name});
                        if (await confirmAction(context, st.lang, text: text, action: t('delete'))) {
                          await ctrl.deleteCustomPreset(p.name);
                        }
                      },
                    ),
                  ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: st.selected4g.isEmpty && st.selected5g.isEmpty
                      ? null
                      : () async {
                          final name = await askName(
                            context,
                            st.lang,
                            title: t('save_preset'),
                            label: t('preset_name'),
                          );
                          if (name != null) await ctrl.saveCustomPreset(name);
                        },
                  icon: const Icon(Icons.bookmark_add_outlined, size: 20),
                  label: Text(t('save_preset')),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(t('presets'), style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 10),
                for (final p in saudiBandPresets)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(12),
                      onTap: !st.busy ? () => ctrl.applyPreset(p) : null,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                        decoration: BoxDecoration(
                          color: MawjaColors.well,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: MawjaColors.hairline),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Directionality(
                                    textDirection: TextDirection.ltr,
                                    child: Text(
                                      p.label,
                                      style: MawjaTypography.mono.copyWith(fontSize: 13, fontWeight: FontWeight.w700, color: MawjaColors.primary),
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(t(p.descKey), style: const TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
                                ],
                              ),
                            ),
                            const Icon(Icons.bolt, size: 18, color: MawjaColors.endc),
                          ],
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
        if (ctrl.activeCapabilities.nativeBandScan) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: !st.busy ? () => ctrl.runNativeScan('4g') : null,
                          child: Text(t('native_scan_4g')),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton(
                          onPressed: !st.busy ? () => ctrl.runNativeScan('5g') : null,
                          child: Text(t('native_scan_5g')),
                        ),
                      ),
                    ],
                  ),
                  if (st.nativeScanBands.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: st.nativeScanBands
                          .map((e) => Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: e.currentIsp ? MawjaColors.endc.withValues(alpha: 0.14) : MawjaColors.well,
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(color: e.currentIsp ? MawjaColors.endc : MawjaColors.hairline),
                                ),
                                child: Text('${e.band} · ${e.operatorName}', style: MawjaTypography.mono.copyWith(fontSize: 11)),
                              ))
                          .toList(),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ],
    );
  }
}
