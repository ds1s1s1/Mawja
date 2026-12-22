/// Router models, Saudi band presets, band metadata, DNS and ping servers. Mirrors the desktop app's constants.py.
library;

const String appVersion = '7.0.0';

/// Seconds between signal reads. 0 is off.
const List<int> refreshIntervals = [0, 3, 5, 10, 30];
const int rfSentinel = 268435455; // 0x0FFFFFFF

enum RouterEngineType { tplink, huawei, zte }

enum BandTier { low, mid, high, nr }

class RouterModelSpec {
  const RouterModelSpec({
    required this.brand,
    required this.name,
    required this.engine,
    required this.defaultIp,
    required this.autoHex,
    this.netBand = '0',
  });

  final String brand;
  final String name;
  final RouterEngineType engine;
  final String defaultIp;
  final String autoHex;
  final String netBand;
}

/// Same catalog as `ds1_router_lock/constants.py`.
const List<RouterModelSpec> supportedRouterModels = [
  // TP-Link
  RouterModelSpec(brand: 'TP-Link', name: 'TP-Link Archer NX600 (5G)', engine: RouterEngineType.tplink, defaultIp: '192.168.1.1', autoHex: 'AUTO'),
  RouterModelSpec(brand: 'TP-Link', name: 'TP-Link Archer NX200 v2.0 (5G)', engine: RouterEngineType.tplink, defaultIp: '192.168.1.1', autoHex: 'AUTO'),
  RouterModelSpec(brand: 'TP-Link', name: 'TP-Link Archer NX200 / NX210 (5G)', engine: RouterEngineType.tplink, defaultIp: '192.168.1.1', autoHex: 'AUTO'),
  RouterModelSpec(brand: 'TP-Link', name: 'TP-Link Archer NX510v / Deco X50-5G', engine: RouterEngineType.tplink, defaultIp: '192.168.1.1', autoHex: 'AUTO'),
  RouterModelSpec(brand: 'TP-Link', name: 'TP-Link Archer MR600 / MR400 (4G+)', engine: RouterEngineType.tplink, defaultIp: '192.168.1.1', autoHex: 'AUTO'),
  // Brovi 5G
  RouterModelSpec(brand: 'Brovi', name: 'Brovi H155-383 (5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7a0080800d5', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Brovi', name: 'Brovi H153-381 (5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7a0080800d5', netBand: '0'),
  RouterModelSpec(brand: 'Brovi', name: 'Brovi H155-381 (5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7a0080800d5', netBand: '0'),
  RouterModelSpec(brand: 'Brovi', name: 'Brovi H155-382 (5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7a0080800d5', netBand: '0'),
  RouterModelSpec(brand: 'Brovi', name: 'Brovi H158-381 (5G Pro)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '0'),
  // Huawei
  RouterModelSpec(brand: 'Huawei', name: 'Huawei H138-380 (CPE Pro 3 5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei H122-373 (CPE Pro 2 5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei H112-370 (CPE Pro 5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei H112-372 (CPE Pro 5G)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei H312-371 (5G Outdoor)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei B818-263 (4G+ Cat19)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  RouterModelSpec(brand: 'Huawei', name: 'Huawei B628 / B535 / B715 (4G+)', engine: RouterEngineType.huawei, defaultIp: '192.168.8.1', autoHex: '7fffffffffffffff', netBand: '3fffffff'),
  // ZTE
  RouterModelSpec(brand: 'ZTE', name: 'ZTE MC801A / MC801A1 (5G)', engine: RouterEngineType.zte, defaultIp: '192.168.0.1', autoHex: '0xA3E2AB0908DF'),
  RouterModelSpec(brand: 'ZTE', name: 'ZTE MC888 / MC888 Pro (5G)', engine: RouterEngineType.zte, defaultIp: '192.168.0.1', autoHex: '0xA3E2AB0908DF'),
  RouterModelSpec(brand: 'ZTE', name: 'ZTE MC889 (5G Outdoor)', engine: RouterEngineType.zte, defaultIp: '192.168.0.1', autoHex: '0xA3E2AB0908DF'),
  RouterModelSpec(brand: 'ZTE', name: 'ZTE MU5001 / MU5120 (5G MiFi)', engine: RouterEngineType.zte, defaultIp: '192.168.0.1', autoHex: '0xA3E2AB0908DF'),
];

class BandMeta {
  const BandMeta({required this.num, required this.label, required this.freqMhz, required this.tier});
  final int num;
  final String label;
  final String freqMhz;
  final BandTier tier;
}

const List<BandMeta> lteBandsCatalog = [
  BandMeta(num: 28, label: 'B28', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 20, label: 'B20', freqMhz: '800MHz', tier: BandTier.low),
  BandMeta(num: 5, label: 'B5', freqMhz: '850MHz', tier: BandTier.low),
  BandMeta(num: 8, label: 'B8', freqMhz: '900MHz', tier: BandTier.low),
  BandMeta(num: 3, label: 'B3', freqMhz: '1800MHz', tier: BandTier.mid),
  BandMeta(num: 1, label: 'B1', freqMhz: '2100MHz', tier: BandTier.mid),
  BandMeta(num: 40, label: 'B40', freqMhz: '2300MHz', tier: BandTier.high),
  BandMeta(num: 41, label: 'B41', freqMhz: '2500MHz', tier: BandTier.high),
  BandMeta(num: 7, label: 'B7', freqMhz: '2600MHz', tier: BandTier.high),
  BandMeta(num: 38, label: 'B38', freqMhz: '2600MHz', tier: BandTier.high),
];

const List<BandMeta> nrBandsCatalog = [
  BandMeta(num: 28, label: 'n28', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 3, label: 'n3', freqMhz: '1800MHz', tier: BandTier.mid),
  BandMeta(num: 1, label: 'n1', freqMhz: '2100MHz', tier: BandTier.mid),
  BandMeta(num: 40, label: 'n40', freqMhz: '2300MHz', tier: BandTier.high),
  BandMeta(num: 41, label: 'n41', freqMhz: '2500MHz', tier: BandTier.high),
  BandMeta(num: 38, label: 'n38', freqMhz: '2600MHz', tier: BandTier.high),
  BandMeta(num: 77, label: 'n77', freqMhz: '3500MHz', tier: BandTier.nr),
  BandMeta(num: 78, label: 'n78', freqMhz: '3500MHz', tier: BandTier.nr),
];

/// Bands used outside the Gulf, behind "More bands".
const List<BandMeta> extraLteBands = [
  BandMeta(num: 71, label: 'B71', freqMhz: '600MHz', tier: BandTier.low),
  BandMeta(num: 12, label: 'B12', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 13, label: 'B13', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 17, label: 'B17', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 18, label: 'B18', freqMhz: '850MHz', tier: BandTier.low),
  BandMeta(num: 19, label: 'B19', freqMhz: '850MHz', tier: BandTier.low),
  BandMeta(num: 26, label: 'B26', freqMhz: '850MHz', tier: BandTier.low),
  BandMeta(num: 32, label: 'B32', freqMhz: '1500MHz', tier: BandTier.mid),
  BandMeta(num: 4, label: 'B4', freqMhz: '1700MHz', tier: BandTier.mid),
  BandMeta(num: 66, label: 'B66', freqMhz: '1700MHz', tier: BandTier.mid),
  BandMeta(num: 2, label: 'B2', freqMhz: '1900MHz', tier: BandTier.mid),
  BandMeta(num: 25, label: 'B25', freqMhz: '1900MHz', tier: BandTier.mid),
  BandMeta(num: 39, label: 'B39', freqMhz: '1900MHz', tier: BandTier.mid),
  BandMeta(num: 34, label: 'B34', freqMhz: '2000MHz', tier: BandTier.mid),
  BandMeta(num: 42, label: 'B42', freqMhz: '3500MHz', tier: BandTier.high),
  BandMeta(num: 43, label: 'B43', freqMhz: '3700MHz', tier: BandTier.high),
];

const List<BandMeta> extraNrBands = [
  BandMeta(num: 71, label: 'n71', freqMhz: '600MHz', tier: BandTier.low),
  BandMeta(num: 12, label: 'n12', freqMhz: '700MHz', tier: BandTier.low),
  BandMeta(num: 20, label: 'n20', freqMhz: '800MHz', tier: BandTier.low),
  BandMeta(num: 5, label: 'n5', freqMhz: '850MHz', tier: BandTier.low),
  BandMeta(num: 8, label: 'n8', freqMhz: '900MHz', tier: BandTier.low),
  BandMeta(num: 75, label: 'n75', freqMhz: '1500MHz', tier: BandTier.mid),
  BandMeta(num: 66, label: 'n66', freqMhz: '1700MHz', tier: BandTier.mid),
  BandMeta(num: 2, label: 'n2', freqMhz: '1900MHz', tier: BandTier.mid),
  BandMeta(num: 25, label: 'n25', freqMhz: '1900MHz', tier: BandTier.mid),
  BandMeta(num: 7, label: 'n7', freqMhz: '2600MHz', tier: BandTier.high),
  BandMeta(num: 79, label: 'n79', freqMhz: '4700MHz', tier: BandTier.nr),
];

class BandPreset {
  const BandPreset({
    required this.label,
    required this.lteHex,
    required this.nrBands,
    required this.descKey,
  });

  final String label;
  final String lteHex;
  final List<int> nrBands;
  final String descKey;
}

/// Same presets as `ds1_router_lock/constants.py`.
const List<BandPreset> saudiBandPresets = [
  BandPreset(label: 'B3 + n77 + n78', lteHex: '4', nrBands: [77, 78], descKey: 'preset_stc_fast'),
  BandPreset(label: 'B1 + B3 + B40 + n77 + n78', lteHex: '8000000005', nrBands: [77, 78], descKey: 'preset_5g_balanced'),
  BandPreset(label: 'B28 + B3 + n40 + n77 + n78', lteHex: '8000004', nrBands: [40, 77, 78], descKey: 'preset_5g_upload'),
  BandPreset(label: 'B20 + B38 + B41 + n77 + n41', lteHex: '12000080000', nrBands: [41, 77], descKey: 'preset_mobily_5g'),
  BandPreset(label: 'B1 + B3', lteHex: '5', nrBands: [], descKey: 'preset_gaming_2ca'),
  BandPreset(label: 'B1 + B3 + B28', lteHex: '8000005', nrBands: [], descKey: 'preset_3ca_all'),
  BandPreset(label: 'B1 + B3 + B40', lteHex: '8000000005', nrBands: [], descKey: 'preset_3ca_speed'),
  BandPreset(label: 'B1 + B3 + B40 + B28', lteHex: '8008000005', nrBands: [], descKey: 'preset_4ca_max'),
  BandPreset(label: 'B1 + B3 + B38 + B41', lteHex: '12000000005', nrBands: [], descKey: 'preset_4ca_mobily'),
  BandPreset(label: 'B1 + B3 + B8', lteHex: '85', nrBands: [], descKey: 'preset_3ca_stable'),
  BandPreset(label: 'B3 only', lteHex: '4', nrBands: [], descKey: 'preset_b3_only'),
  BandPreset(label: 'B1 only', lteHex: '1', nrBands: [], descKey: 'preset_b1_only'),
  BandPreset(label: 'B28 only', lteHex: '8000000', nrBands: [], descKey: 'preset_b28_only'),
  BandPreset(label: 'Auto', lteHex: 'AUTO', nrBands: [], descKey: 'preset_auto'),
];

class NetworkModeOption {
  const NetworkModeOption({required this.code, required this.labelKey});
  final String code;
  final String labelKey;
}

const List<NetworkModeOption> networkModesCatalog = [
  NetworkModeOption(code: '00', labelKey: 'mode_5g_4g'),
  NetworkModeOption(code: '03', labelKey: 'mode_4g_only'),
  NetworkModeOption(code: '08', labelKey: 'mode_5g_sa'),
];

class DnsPreset {
  const DnsPreset({required this.name, required this.dns1, required this.dns2});
  final String name;
  final String? dns1;
  final String? dns2;
}

const List<DnsPreset> dnsPresets = [
  DnsPreset(name: 'Router DNS', dns1: null, dns2: null),
  DnsPreset(name: 'OpenDNS', dns1: '208.67.222.222', dns2: '208.67.220.220'),
  DnsPreset(name: 'Quad9', dns1: '9.9.9.9', dns2: '149.112.112.112'),
  DnsPreset(name: 'Cloudflare', dns1: '1.1.1.1', dns2: '1.0.0.1'),
  DnsPreset(name: 'Google', dns1: '8.8.8.8', dns2: '8.8.4.4'),
];

class PingServerTarget {
  const PingServerTarget({
    required this.label,
    required this.ip,
    required this.region,
    this.tcpHost,
    this.port = 443,
  });
  final String label;
  final String ip;
  final String region;
  final String? tcpHost;
  final int port;
  String get probeHost => tcpHost ?? ip;
}

const List<PingServerTarget> gamingPingMatrix = [
  PingServerTarget(label: 'Cloudflare ME (Riyadh/Doha)', ip: '1.1.1.1', tcpHost: '1.1.1.1', region: 'ME'),
  PingServerTarget(label: 'AWS Bahrain (me-south-1)', ip: '15.185.32.254', tcpHost: 'dynamodb.me-south-1.amazonaws.com', region: 'ME'),
  PingServerTarget(label: 'AWS UAE (me-central-1)', ip: '3.28.0.1', tcpHost: 'dynamodb.me-central-1.amazonaws.com', region: 'ME'),
  PingServerTarget(label: 'Google DNS (Anycast)', ip: '8.8.8.8', tcpHost: '8.8.8.8', region: 'Global'),
  PingServerTarget(label: 'AWS / Valve Frankfurt (EU)', ip: '155.133.226.71', tcpHost: 'dynamodb.eu-central-1.amazonaws.com', region: 'EU'),
];
