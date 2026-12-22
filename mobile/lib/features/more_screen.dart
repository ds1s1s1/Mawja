/// Tab 5: guards, SMS, router extras, contrast, diagnostics and the log.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/theme.dart';
import '../../routers/router_models.dart' show SmsMessage;
import '../../state/mawja_controller.dart';
import '../../ui/widgets/custom_controls.dart';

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
                const SizedBox(height: 4),
                Text(t('guards_note'), style: const TextStyle(fontSize: 12, color: MawjaColors.warn)),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('band_guard'), style: const TextStyle(fontSize: 13)),
                  subtitle: Text(t('band_guard_desc'), style: const TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
                  value: st.bandGuard,
                  onChanged: ctrl.setBandGuard,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('guard_5g'), style: const TextStyle(fontSize: 13)),
                  subtitle: Text(t('guard_5g_desc'), style: const TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
                  value: st.guard5g,
                  onChanged: ctrl.setGuard5g,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t('ca_keepalive'), style: const TextStyle(fontSize: 13)),
                  subtitle: Text(t('ca_keepalive_desc'), style: const TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
                  value: st.caKeepalive,
                  onChanged: ctrl.setCaKeepalive,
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
                  if (modes.isNotEmpty) ...[
                    Text(t('antenna_port'), style: const TextStyle(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: modes
                          .map((m) => OutlinedButton(
                                onPressed: st.busy ? null : () => ctrl.setAntennaMode(m),
                                child: Text(m.toUpperCase()),
                              ))
                          .toList(),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
        if (st.connected) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(t('sms_title'), style: const TextStyle(fontWeight: FontWeight.w700))),
                      OutlinedButton(onPressed: st.busy ? null : ctrl.loadSms, child: Text(t('sms_load'))),
                    ],
                  ),
                  if (st.sms?.isEmpty ?? false)
                    Text(t('sms_empty'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
                  for (final m in st.sms ?? const <SmsMessage>[])
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(
                        '\u2068${m.phone}\u2069 · \u2068${m.date}\u2069',
                        style: TextStyle(fontSize: 12, fontWeight: m.unread ? FontWeight.w700 : FontWeight.w400),
                      ),
                      subtitle: SelectableText(m.content, style: const TextStyle(fontSize: 13)),
                      trailing: IconButton(
                        tooltip: t('delete'),
                        icon: const Icon(Icons.delete_outline, size: 20),
                        onPressed: st.busy
                            ? null
                            : () async {
                                if (await confirmAction(context, st.lang, text: t('sms_delete_q'), action: t('delete'))) {
                                  await ctrl.deleteSms(m);
                                }
                              },
                      ),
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
