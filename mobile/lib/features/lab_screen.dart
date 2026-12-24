/// Tab 4: Speedtest (DL+UL), Gaming Ping Matrix, STUN CGNAT, Live UDP DNS Benchmark, IPv4/IPv6 & 5 GHz Wi-Fi.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/theme.dart';
import '../../state/mawja_controller.dart';

class LabScreen extends ConsumerWidget {
  const LabScreen({super.key, required this.routerIp});
  final String routerIp;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(mawjaControllerProvider);
    final ctrl = ref.read(mawjaControllerProvider.notifier);
    String t(String k) => MawjaStrings.of(st.lang, k);
    final wifiClients = (st.wifiHealth?['clients'] as List?) ?? const [];

    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(t('speed_lab'), style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 10),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.baseline,
                  textBaseline: TextBaseline.alphabetic,
                  children: [
                    Text(
                      '${st.dlMbps.toStringAsFixed(1)} Mbps',
                      textDirection: TextDirection.ltr,
                      style: MawjaTypography.mono.copyWith(fontSize: 26, fontWeight: FontWeight.w700, color: MawjaColors.endc),
                    ),
                    const SizedBox(width: 12),
                    Text(
                      '↑ ${st.ulMbps.toStringAsFixed(1)} Mbps',
                      textDirection: TextDirection.ltr,
                      style: MawjaTypography.mono.copyWith(fontSize: 14, fontWeight: FontWeight.w600, color: MawjaColors.primary),
                    ),
                  ],
                ),
                if (st.bufferbloatGrade != '--' || st.idlePingMs != null) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: (st.bufferbloatGrade == 'A+' || st.bufferbloatGrade == 'A'
                                  ? MawjaColors.endc
                                  : st.bufferbloatGrade == 'B'
                                      ? MawjaColors.primary
                                      : MawjaColors.warn)
                              .withValues(alpha: 0.16),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          '${t('bufferbloat_label')}: ${st.bufferbloatGrade}',
                          style: MawjaTypography.mono.copyWith(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: st.bufferbloatGrade == 'A+' || st.bufferbloatGrade == 'A'
                                ? MawjaColors.endc
                                : st.bufferbloatGrade == 'B'
                                    ? MawjaColors.primary
                                    : MawjaColors.warn,
                          ),
                        ),
                      ),
                      if (st.idlePingMs != null)
                        Text(
                          '${t('ping_idle')}: ${st.idlePingMs!.toStringAsFixed(1)} ms',
                          style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted),
                        ),
                      if (st.loadedPingMs != null)
                        Text(
                          '${t('ping_loaded')}: ${st.loadedPingMs!.toStringAsFixed(1)} ms',
                          style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted),
                        ),
                      if (st.speedProvider != '--')
                        Text(
                          st.speedProvider,
                          style: MawjaTypography.mono.copyWith(fontSize: 11, color: MawjaColors.textMuted),
                        ),
                    ],
                  ),
                ],
                const SizedBox(height: 8),
                LinearProgressIndicator(
                  value: st.busy ? (st.speedProgress > 0 ? st.speedProgress : null) : (st.speedProgress > 0 ? st.speedProgress : 0),
                ),
                const SizedBox(height: 10),
                ElevatedButton.icon(
                  onPressed: st.busy ? null : ctrl.runSpeedTest,
                  icon: const Icon(Icons.speed),
                  label: Text(t('run_speed')),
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
                    Expanded(child: Text(t('ping_matrix'), style: const TextStyle(fontWeight: FontWeight.w700))),
                    OutlinedButton(onPressed: st.busy ? null : ctrl.runPingMatrix, child: Text(t('run_matrix'))),
                  ],
                ),
                for (final r in st.pingMatrixRows)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Row(
                        children: [
                          Expanded(child: Text(r.label, style: const TextStyle(fontSize: 12))),
                          Text(
                            r.avgMs != null ? '${r.avgMs!.toStringAsFixed(1)} ms' : t('timeout'),
                            style: MawjaTypography.mono.copyWith(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: r.avgMs == null
                                  ? MawjaColors.warn
                                  : r.avgMs! < 50
                                      ? MawjaColors.endc
                                      : r.avgMs! < 100
                                          ? MawjaColors.primary
                                          : MawjaColors.warn,
                            ),
                          ),
                        ],
                      ),
                    ),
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
                    Text(t('cgnat_title'), style: const TextStyle(fontWeight: FontWeight.w700)),
                    const Spacer(),
                    OutlinedButton(onPressed: st.busy ? null : ctrl.runStunCgnat, child: Text(t('check_cgnat'))),
                  ],
                ),
                if (st.stunNat != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    [
                      t(st.stunNat!.natType),
                      if (st.stunNat!.publicIpMasked.isNotEmpty) '\u2066(${st.stunNat!.publicIpMasked})\u2069',
                    ].join(' '),
                    style: TextStyle(
                      fontSize: 12,
                      color: st.stunNat!.ok && !st.stunNat!.cgnatDetected ? MawjaColors.endc : MawjaColors.warn,
                    ),
                  ),
                ],
                const Divider(height: 22),
                Row(
                  children: [
                    Text(t('ipv6_title'), style: const TextStyle(fontWeight: FontWeight.w700)),
                    const Spacer(),
                    OutlinedButton(onPressed: st.busy ? null : ctrl.runIpv4VsIpv6, child: Text(t('run_ipv6'))),
                  ],
                ),
                if (st.ipv4VsIpv6 != null) ...[
                  const SizedBox(height: 6),
                  Directionality(
                    textDirection: TextDirection.ltr,
                    child: Text(
                      'IPv4: ${st.ipv4VsIpv6!.ipv4Ms ?? '--'} ms   |   IPv6: ${st.ipv4VsIpv6!.ipv6Available ? '${st.ipv4VsIpv6!.ipv6Ms} ms' : t('unavailable')}',
                      style: MawjaTypography.mono.copyWith(fontSize: 12, color: MawjaColors.primary),
                    ),
                  ),
                ],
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
                    Text(t('dns_bench'), style: const TextStyle(fontWeight: FontWeight.w700)),
                    const Spacer(),
                    OutlinedButton(
                      onPressed: st.busy ? null : () => ctrl.runDnsBench(routerIp),
                      child: Text(t('run_dns')),
                    ),
                  ],
                ),
                for (final r in st.dnsRows)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Row(
                        children: [
                          Expanded(child: Text('${r.name} (${r.ip})', style: const TextStyle(fontSize: 12))),
                          Text(
                            r.avgMs != null ? '${r.avgMs} ms' : t('timeout'),
                            style: MawjaTypography.mono.copyWith(
                              fontWeight: FontWeight.w700,
                              color: r.recommended ? MawjaColors.endc : MawjaColors.textPrimary,
                            ),
                          ),
                        ],
                      ),
                    ),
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
                    Text(t('wifi_5g'), style: const TextStyle(fontWeight: FontWeight.w700)),
                    const Spacer(),
                    OutlinedButton(
                      onPressed: st.connected && !st.busy ? ctrl.readWifi5Ghz : null,
                      child: Text(t('read_wifi')),
                    ),
                  ],
                ),
                if (!st.connected)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(t('connect_gate_title'), style: const TextStyle(fontSize: 12, color: MawjaColors.textMuted)),
                  ),
                for (final c in wifiClients.whereType<Map>())
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text((c['hostname'] ?? t('unnamed_client')).toString()),
                    subtitle: Text((c['mac_masked'] ?? '').toString(), style: MawjaTypography.mono.copyWith(fontSize: 11)),
                    trailing: Text(
                      '${c['rssi_dbm'] ?? '--'} dBm',
                      textDirection: TextDirection.ltr,
                      style: MawjaTypography.mono.copyWith(
                        color: c['weak_signal'] == true ? MawjaColors.danger : MawjaColors.endc,
                        fontWeight: FontWeight.w700,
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
