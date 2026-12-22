/// Tab 3: live meter for aiming an antenna (keeps the screen on, vibrates on a new best) and cell lock.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/signal_utils.dart';
import '../../core/theme.dart';
import '../../state/mawja_controller.dart';
import '../../ui/widgets/custom_controls.dart';

class RadarAlignScreen extends ConsumerStatefulWidget {
  const RadarAlignScreen({super.key});

  @override
  ConsumerState<RadarAlignScreen> createState() => _RadarAlignScreenState();
}

class _RadarAlignScreenState extends ConsumerState<RadarAlignScreen> {
  final TextEditingController _pciCtrl = TextEditingController();
  final TextEditingController _earfcnCtrl = TextEditingController();

  @override
  void dispose() {
    _pciCtrl.dispose();
    _earfcnCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);

    if (!st.connected) {
      return ConnectRequiredGate(lang: st.lang, onGoConnect: () => ctrl.setTab(0));
    }

    final sig = st.signal;
    final caps = ctrl.activeCapabilities;
    final curRsrp = parseDbNum(sig?.rsrp5g) ?? parseDbNum(sig?.rsrp4g);
    final curSinr = parseDbNum(sig?.sinr5g) ?? parseDbNum(sig?.sinr4g);
    final deltaRsrp = (curRsrp != null && st.baselineRsrp != null) ? (curRsrp - st.baselineRsrp!) : null;

    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(t('roof_studio'), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: _BigMetric(
                        label: 'RSRP',
                        value: curRsrp != null ? '${curRsrp.round()} dBm' : '--',
                        sub: '${t('best_rsrp')}: \u2066${st.peakRsrp?.round() ?? '--'}\u2069',
                        color: MawjaColors.endc,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _BigMetric(
                        label: 'SINR',
                        value: curSinr != null ? '${curSinr.toStringAsFixed(1)} dB' : '--',
                        sub: '${t('best_sinr')}: \u2066${st.peakSinr?.toStringAsFixed(1) ?? '--'}\u2069',
                        color: MawjaColors.warn,
                      ),
                    ),
                  ],
                ),
                if (deltaRsrp != null) ...[
                  const SizedBox(height: 10),
                  Center(
                    child: Text(
                      'Delta: ${deltaRsrp >= 0 ? '+' : ''}${deltaRsrp.toStringAsFixed(1)} dB',
                      textDirection: TextDirection.ltr,
                      style: MawjaTypography.mono.copyWith(
                        fontWeight: FontWeight.w700,
                        color: deltaRsrp >= 0 ? MawjaColors.endc : MawjaColors.danger,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                ElevatedButton.icon(
                  onPressed: () => ctrl.toggleAlignment(!st.alignmentActive),
                  icon: Icon(st.alignmentActive ? Icons.stop : Icons.compass_calibration),
                  label: Text(st.alignmentActive ? t('stop_align') : t('start_align')),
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
                Text(t('cell_lock'), style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                if (!caps.cellLock)
                  Text(
                    t('cell_lock_na'),
                    style: const TextStyle(fontSize: 12, color: MawjaColors.warn),
                  )
                else ...[
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _pciCtrl,
                          keyboardType: TextInputType.number,
                          style: MawjaTypography.mono,
                          decoration: const InputDecoration(labelText: 'PCI'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          controller: _earfcnCtrl,
                          keyboardType: TextInputType.number,
                          style: MawjaTypography.mono,
                          decoration: const InputDecoration(labelText: 'EARFCN'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: ElevatedButton(
                          onPressed: st.busy
                              ? null
                              : () async {
                                  final text = MawjaStrings.format(
                                    st.lang,
                                    'cell_lock_q',
                                    {'pci': _pciCtrl.text, 'earfcn': _earfcnCtrl.text},
                                  );
                                  if (await confirmAction(context, st.lang, text: text, action: t('lock_pci'))) {
                                    await ctrl.lockCell(_pciCtrl.text, _earfcnCtrl.text, true);
                                  }
                                },
                          child: Text(t('lock_pci')),
                        ),
                      ),
                      const SizedBox(width: 8),
                      OutlinedButton(
                        onPressed: !st.busy ? () => ctrl.lockCell('', '', false) : null,
                        child: Text(t('unlock')),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _BigMetric extends StatelessWidget {
  const _BigMetric({required this.label, required this.value, required this.sub, required this.color});
  final String label;
  final String value;
  final String sub;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: MawjaColors.well,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: MawjaColors.hairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: color)),
          const SizedBox(height: 4),
          Text(
            value,
            textDirection: TextDirection.ltr,
            style: MawjaTypography.mono.copyWith(fontSize: 22, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 4),
          Text(sub, style: const TextStyle(fontSize: 11, color: MawjaColors.textMuted)),
        ],
      ),
    );
  }
}
