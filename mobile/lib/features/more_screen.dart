/// Tab 5: Watchdogs, DEV2_IQOS, Full-Cone NAT, Antenna Port, Outdoor Contrast, Diagnostics & BiDi-safe Logs.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/theme.dart';
import '../../state/mawja_controller.dart';

class MoreScreen extends ConsumerWidget {
  const MoreScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);
    final modes = ctrl.activeCapabilities.antennaModes;

    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(t('guards_title'), style: const TextStyle(fontWeight: FontWeight.w700)),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('band_guard'), style: const TextStyle(fontSize: 13)),
                  value: st.bandGuard,
                  onChanged: st.connected ? ctrl.setBandGuard : null,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('guard_5g'), style: const TextStyle(fontSize: 13)),
                  value: st.guard5g,
                  onChanged: st.connected ? ctrl.setGuard5g : null,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('ca_keepalive'), style: const TextStyle(fontSize: 13)),
                  value: st.caKeepalive,
                  onChanged: st.connected ? ctrl.setCaKeepalive : null,
                ),
              ],
            ),
          ),
        ),
        if (st.connected && (st.iqosSupported || st.fullconeSupported || modes.isNotEmpty)) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (st.iqosSupported) ...[
                    Row(
                      children: [
                        Expanded(child: Text(t('iqos_title'), style: const TextStyle(fontWeight: FontWeight.w700))),
                        if (st.iqosEnabled)
                          ElevatedButton(onPressed: !st.busy ? ctrl.disableIqos : null, child: Text(t('disable_iqos')))
                        else
                          const Text('OFF ✓', style: TextStyle(color: MawjaColors.endc, fontWeight: FontWeight.w700)),
                      ],
                    ),
                    const Divider(height: 20),
                  ],
                  if (st.fullconeSupported) ...[
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Full-Cone NAT', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                      value: st.fullconeEnabled,
                      onChanged: !st.busy ? ctrl.toggleFullconeNat : null,
                    ),
                    const Divider(height: 20),
                  ],
                  Text(t('antenna_port'), style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: modes
                        .map((m) => OutlinedButton(
                              onPressed: () => ctrl.setAntennaMode(m),
                              child: Text(m.toUpperCase()),
                            ))
                        .toList(),
                  ),
                ],
              ),
            ),
          ),
        ],
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('outdoor_mode'), style: const TextStyle(fontSize: 13)),
                  value: st.outdoorContrast,
                  onChanged: ctrl.setOutdoorContrast,
                ),
                const SizedBox(height: 8),
                ElevatedButton.icon(
                  onPressed: ctrl.copyDiagnostics,
                  icon: const Icon(Icons.copy),
                  label: Text(t('copy_diag')),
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
                Row(
                  children: [
                    Text('${t('activity_log')} (${st.logs.length}/500)', style: const TextStyle(fontWeight: FontWeight.w700)),
                    const Spacer(),
                    TextButton(onPressed: ctrl.clearLogs, child: Text(t('clear_all'))),
                  ],
                ),
                const SizedBox(height: 6),
                Directionality(
                  textDirection: TextDirection.ltr,
                  child: Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: MawjaColors.canvas,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: MawjaColors.hairline),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: st.logs.isEmpty
                          ? [
                              const Text('—', style: TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
                            ]
                          : st.logs.reversed
                              .take(25)
                              .map((line) => Padding(
                                    padding: const EdgeInsets.only(bottom: 3),
                                    child: Text(line, style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted)),
                                  ))
                              .toList(),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
