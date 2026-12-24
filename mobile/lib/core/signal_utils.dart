/// Deterministic RF metric parsing, normalization, formatting, and RFC1918 checks.
library;

import 'dart:io';

/// An Arabic keyboard may type ١٩٢.١٦٨.١.١, which is not an address to anything else.
String plainDigits(String text) => text.replaceAllMapped(
      RegExp('[٠-٩]'),
      (m) => '${m[0]!.codeUnitAt(0) - 0x660}',
    );

/// Parses a signed integer or decimal RF reading like `-86dBm` or `-11.5dB`.
double? parseDbNum(Object? raw) {
  if (raw == null) return null;
  final text = raw.toString().trim();
  if (text.isEmpty || text == '--') return null;
  final match = RegExp(r'-?\d+(?:\.\d+)?').firstMatch(text);
  if (match == null) return null;
  return double.tryParse(match.group(0)!);
}

/// Normalizes RSRP (-125..-65 dBm) into 0.0..1.0.
double rsrpNorm(double? rsrp) {
  if (rsrp == null) return 0.0;
  return ((rsrp + 125.0) / 60.0).clamp(0.0, 1.0);
}

/// Normalizes SINR (-5..+30 dB) into 0.0..1.0.
double sinrNorm(double? sinr) {
  if (sinr == null) return 0.0;
  return ((sinr + 5.0) / 35.0).clamp(0.0, 1.0);
}

/// Splits an LTE cell id into site (eNB) and sector, as CellMapper lists them.
/// Null for missing ids and for 5G ids, which are longer than 28 bits and split differently per carrier.
({int enb, int sector})? decodeLteCell(String cellId) {
  final id = int.tryParse(cellId.trim());
  if (id == null || id < 256 || id > 0xFFFFFFF) return null;
  return (enb: id >> 8, sector: id & 0xFF);
}

/// Formats raw bytes/sec into compact `MB/s`, `KB/s`, or `B/s`.
String formatThroughput(num? bytesPerSec) {
  final v = (bytesPerSec ?? 0).toDouble();
  if (v <= 0 || v.isNaN || v.isInfinite) return '0 B/s';
  if (v >= 1000000) return '${(v / 1000000).toStringAsFixed(1)} MB/s';
  if (v >= 1000) return '${(v / 1000).toStringAsFixed(1)} KB/s';
  return '${v.round()} B/s';
}

/// Returns `(gradeLetter, severityLevel)` for loaded latency delta in ms.
(String, String) gradeBufferbloat(double deltaMs) {
  if (deltaMs <= 5.0) return ('A+', 'low');
  if (deltaMs <= 20.0) return ('A', 'low');
  if (deltaMs <= 45.0) return ('B', 'medium');
  if (deltaMs <= 80.0) return ('C', 'medium');
  return ('D', 'high');
}

/// Returns true only for private RFC1918 IPv4 / loopback addresses.
/// Used to strictly scope self-signed router HTTPS exceptions to LAN hosts.
bool isRfc1918Host(String host) {
  final clean = host.trim().toLowerCase();
  if (clean == 'localhost' || clean == '127.0.0.1') return true;
  final parsed = InternetAddress.tryParse(clean);
  if (parsed == null || parsed.type != InternetAddressType.IPv4) return false;
  final b = parsed.rawAddress;
  if (b.length != 4) return false;
  if (b[0] == 10) return true; // 10.0.0.0/8
  if (b[0] == 172 && b[1] >= 16 && b[1] <= 31) return true; // 172.16.0.0/12
  if (b[0] == 192 && b[1] == 168) return true; // 192.168.0.0/16
  return false;
}
