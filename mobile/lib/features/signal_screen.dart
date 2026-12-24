/// Tab 1: router login, saved profiles, live signal and its history.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/constants.dart';
import '../../core/i18n.dart';
import '../../core/signal_utils.dart';
import '../../core/theme.dart';
import '../../state/mawja_controller.dart';
import '../../ui/widgets/arc_signal_gauge.dart';
import '../../ui/widgets/carrier_strip.dart';
import '../../ui/widgets/custom_controls.dart';
import '../../ui/widgets/signal_history_chart.dart';
import '../../ui/widgets/sparkline_chart.dart';

class SignalScreen extends ConsumerWidget {
  const SignalScreen({
    super.key,
    required this.ipCtrl,
    required this.pwdCtrl,
    required this.obscurePwd,
    required this.onTogglePwd,
  });

  final TextEditingController ipCtrl;
  final TextEditingController pwdCtrl;
  final bool obscurePwd;
  final VoidCallback onTogglePwd;

  Future<void> _promptSaveProfile(BuildContext context, MawjaController ctrl, AppLanguage lang) async {
    final name = await askName(
      context,
      lang,
      title: MawjaStrings.of(lang, 'save_profile'),
      label: MawjaStrings.of(lang, 'profile_name'),
    );
    if (name != null) await ctrl.saveProfile(name, ipCtrl.text, pwdCtrl.text);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);
    final sig = st.signal;
    final model = st.selectedModel;
    final tower = sig == null ? null : decodeLteCell(sig.cellId);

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
                    Container(
                      width: 10,
                      height: 10,
                      decoration: BoxDecoration(
                        color: st.connecting
                            ? MawjaColors.warn
                            : (st.connected ? MawjaColors.endc : MawjaColors.danger),
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text(
                      st.connecting ? t('connecting') : (st.connected ? t('connected') : t('not_connected')),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const Spacer(),
                    if (st.connected && (st.deviceInfo['model_name'] ?? '').isNotEmpty)
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: MawjaColors.well,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: MawjaColors.hairline),
                        ),
                        child: Text(
                          st.deviceInfo['model_name']!,
                          style: MawjaTypography.mono.copyWith(fontSize: 10, color: MawjaColors.nr),
                        ),
                      ),
                  ],
                ),
                if (st.profiles.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: st.profiles.map((p) {
                        final active = st.activeProfileName == p.name;
                        return Padding(
                          padding: const EdgeInsetsDirectional.only(end: 8),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(10),
                            onTap: () {
                              ctrl.selectProfile(p);
                              ipCtrl.text = p.ip;
                              pwdCtrl.text = p.password;
                            },
                            onLongPress: () async {
                              final text = MawjaStrings.format(st.lang, 'delete_profile_q', {'name': p.name});
                              if (await confirmAction(context, st.lang, text: text, action: t('delete'))) {
                                await ctrl.deleteProfile(p.name);
                              }
                            },
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(
                                color: active ? MawjaColors.accentBlue.withValues(alpha: 0.2) : MawjaColors.well,
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: active ? MawjaColors.primary : MawjaColors.hairline),
                              ),
                              child: Text(p.name, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                            ),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                // Searchable Bottom Sheet Router Picker (neutral placeholder on fresh install)
                InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: () async {
                    final picked = await showRouterPickerSheet(context, lang: st.lang, current: model);
                    if (picked != null) {
                      ctrl.setModel(picked);
                      ipCtrl.text = picked.defaultIp;
                    }
                  },
                  child: Container(
                    constraints: const BoxConstraints(minHeight: 50),
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                    decoration: BoxDecoration(
                      color: MawjaColors.well,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: model != null ? MawjaColors.primary.withValues(alpha: 0.5) : MawjaColors.hairline),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.router, size: 20, color: model != null ? MawjaColors.nr : MawjaColors.textMuted),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            model?.name ?? t('select_model'),
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: model != null ? FontWeight.w600 : FontWeight.w400,
                              color: model != null ? MawjaColors.textPrimary : MawjaColors.textMuted,
                            ),
                          ),
                        ),
                        const Icon(Icons.keyboard_arrow_down, color: MawjaColors.textMuted),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: Directionality(
                        textDirection: TextDirection.ltr,
                        child: TextField(
                          controller: ipCtrl,
                          keyboardType: TextInputType.url,
                          style: MawjaTypography.mono.copyWith(fontSize: 13),
                          decoration: InputDecoration(
                            labelText: '\u2068${t('router_ip')}\u2069', // Arabic label in a left-to-right field
                            hintText: '192.168.x.x',
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(
                      onPressed: () async {
                        final gw = await ctrl.detectGateway();
                        if (gw != null) ipCtrl.text = gw;
                      },
                      child: Text(t('detect_gw')),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Directionality(
                  textDirection: TextDirection.ltr,
                  child: TextField(
                    controller: pwdCtrl,
                    obscureText: obscurePwd,
                    autocorrect: false, // a shown password must not end up in the keyboard's dictionary
                    enableSuggestions: false,
                    style: MawjaTypography.mono.copyWith(fontSize: 13),
                    decoration: InputDecoration(
                      labelText: '\u2068${t('password')}\u2069',
                      suffixIcon: IconButton(
                        onPressed: onTogglePwd,
                        icon: Icon(obscurePwd ? Icons.visibility : Icons.visibility_off),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        // Disconnecting in the middle of a lock would stop Safe-Lock from undoing it.
                        onPressed: (st.connecting || (st.connected ? st.busy : model == null))
                            ? null
                            : () => st.connected ? ctrl.disconnect() : ctrl.connect(ipCtrl.text, pwdCtrl.text),
                        icon: Icon(st.connected ? Icons.power_settings_new : Icons.link),
                        label: Text(st.connected ? t('disconnect') : t('connect')),
                      ),
                    ),
                    if (model != null) ...[
                      const SizedBox(width: 8),
                      OutlinedButton(
                        onPressed: () => _promptSaveProfile(context, ctrl, st.lang),
                        child: const Icon(Icons.bookmark_add_outlined, size: 20),
                      ),
                    ],
                  ],
                ),
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 220),
                  child: st.connectionError != null
                      ? Container(
                          key: ValueKey(st.connectionError),
                          margin: const EdgeInsets.only(top: 12),
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: MawjaColors.danger.withValues(alpha: 0.12),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: MawjaColors.danger.withValues(alpha: 0.55)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Row(
                                children: [
                                  const Icon(Icons.error_outline_rounded, color: MawjaColors.danger, size: 18),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      t('err_title'),
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w700,
                                        color: MawjaColors.danger,
                                      ),
                                    ),
                                  ),
                                  InkWell(
                                    onTap: ctrl.clearConnectionError,
                                    child: const Icon(Icons.close, size: 18, color: MawjaColors.textMuted),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                st.connectionError!,
                                style: const TextStyle(fontSize: 12, color: MawjaColors.textPrimary, height: 1.4),
                              ),
                              if ((st.connectionErrorDetail ?? '').isNotEmpty) ...[
                                const SizedBox(height: 6),
                                Directionality(
                                  textDirection: TextDirection.ltr,
                                  child: Text(
                                    st.connectionErrorDetail!,
                                    style: MawjaTypography.mono.copyWith(fontSize: 10, color: MawjaColors.textMuted),
                                  ),
                                ),
                              ],
                            ],
                          ),
                        )
                      : const SizedBox.shrink(),
                ),
              ],
            ),
          ),
        ),
        // Show telemetry ONLY when actually connected to a router!
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 240),
          child: (st.connected && sig != null)
              ? Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: ArcSignalGauge(
                              title: '4G LTE',
                              valueLabel: sig.rsrp4g,
                              norm: rsrpNorm(parseDbNum(sig.rsrp4g)),
                              sinr: sig.sinr4g,
                              rsrq: sig.rsrq4g,
                              accent: MawjaColors.primary,
                              active: sig.rsrp4g != '--',
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: ArcSignalGauge(
                              title: '5G NR',
                              valueLabel: sig.rsrp5g,
                              norm: rsrpNorm(parseDbNum(sig.rsrp5g)),
                              sinr: sig.sinr5g,
                              rsrq: sig.rsrq5g,
                              accent: MawjaColors.endc,
                              active: sig.rsrp5g != '--',
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      if (st.refreshFailing) ...[
                        Text(t('no_answer'), style: const TextStyle(fontSize: 12, color: MawjaColors.warn)),
                        const SizedBox(height: 10),
                      ],
                      CarrierStrip(signal: sig),
                      if (tower != null)
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                '${t('tower')} (eNB) \u2068${tower.enb}\u2069 · ${t('sector')} \u2068${tower.sector}\u2069',
                                style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted),
                              ),
                            ),
                            IconButton(
                              tooltip: t('copy'),
                              onPressed: () => ctrl.copyText('eNB ${tower.enb}, sector ${tower.sector}, cell ID ${sig.cellId}'),
                              icon: const Icon(Icons.copy, size: 16, color: MawjaColors.textMuted),
                            ),
                          ],
                        ),
                      const SizedBox(height: 10),
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(t('history'), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                              const SizedBox(height: 8),
                              SparklineChart(samples: st.sinrHistory),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 10),
                      Text(t('auto_refresh'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
                      const SizedBox(height: 6),
                      SegmentedButton<int>(
                        showSelectedIcon: false,
                        segments: [
                          for (final s in refreshIntervals)
                            ButtonSegment(value: s, label: Text(s == 0 ? t('off') : '$s', style: const TextStyle(fontSize: 12))),
                        ],
                        selected: {st.refreshSeconds},
                        onSelectionChanged: (v) => ctrl.setRefreshSeconds(v.first),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: ctrl.refreshSignal,
                              icon: const Icon(Icons.refresh),
                              label: Text(t('refresh')),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: st.busy ? null : ctrl.reattachWan,
                              icon: const Icon(Icons.wifi_tethering),
                              label: Text(t('reattach')),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                )
              : const SizedBox.shrink(),
        ),
        if (st.history.length >= 2) ...[
          const SizedBox(height: 12),
          SignalHistoryCard(
            lang: st.lang,
            history: st.history,
            onCopyCsv: ctrl.copyHistoryCsv,
            onClear: () async {
              if (await confirmAction(context, st.lang, text: t('clear_history_q'), action: t('delete'))) {
                await ctrl.clearHistory();
              }
            },
          ),
        ],
        const SizedBox(height: 12),
        Text(t('saudi_note'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
      ],
    );
  }
}
