/// Pure-UDP STUN CGNAT, Live UDP DNS Benchmark, Gaming Ping Matrix, IPv4/IPv6 & Speed/Bufferbloat.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'dart:typed_data';

import '../core/constants.dart';
import '../core/signal_utils.dart';

const int stunMagicCookie = 0x2112A442;

class StunNatResult {
  const StunNatResult({
    required this.ok,
    required this.natType,
    required this.cgnatDetected,
    this.publicIpMasked = '',
    this.ports = const [],
  });

  final bool ok;
  final String natType;
  final bool cgnatDetected;
  final String publicIpMasked;
  final List<int> ports;
}

class DnsBenchRow {
  const DnsBenchRow({
    required this.name,
    required this.ip,
    required this.avgMs,
    required this.failPct,
    this.recommended = false,
  });

  final String name;
  final String ip;
  final double? avgMs;
  final int failPct;
  final bool recommended;
}

class PingMatrixRow {
  const PingMatrixRow({required this.label, required this.ip, required this.region, required this.avgMs});
  final String label;
  final String ip;
  final String region;
  final double? avgMs;
}

class Ipv4Ipv6Result {
  const Ipv4Ipv6Result({required this.ipv6Available, required this.ipv4Ms, required this.ipv6Ms});
  final bool ipv6Available;
  final double? ipv4Ms;
  final double? ipv6Ms;
}

class NetworkLabService {
  /// A few empty DNS-sized packets, enough traffic to keep the carrier from dropping aggregated bands.
  Future<void> keepAlive() async {
    RawDatagramSocket? sock;
    try {
      sock = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
      for (var i = 0; i < 3; i++) {
        sock.send(Uint8List(64), InternetAddress('1.1.1.1'), 53);
      }
    } catch (_) {
      // offline: the other guards deal with that
    } finally {
      sock?.close();
    }
  }

  /// Builds an RFC 5389 STUN Binding Request (20 bytes).
  static Uint8List buildStunBindingRequest(Uint8List txId) {
    final bd = ByteData(20)
      ..setUint16(0, 0x0001)
      ..setUint16(2, 0)
      ..setUint32(4, stunMagicCookie);
    final out = bd.buffer.asUint8List();
    out.setRange(8, 20, txId);
    return out;
  }

  /// Parses `XOR-MAPPED-ADDRESS` (0x0020) or `MAPPED-ADDRESS` (0x0001).
  static ({String ip, int port})? parseStunXorMappedAddress(Uint8List pkt, Uint8List txId) {
    if (pkt.length < 20) return null;
    final bd = ByteData.sublistView(pkt);
    final msgType = bd.getUint16(0);
    if (msgType != 0x0101) return null;
    if (!List.generate(12, (i) => pkt[8 + i] == txId[i]).every((b) => b)) return null;

    final msgLen = bd.getUint16(2);
    var offset = 20;
    final limit = min(pkt.length, 20 + msgLen);
    while (offset + 4 <= limit) {
      final attrType = bd.getUint16(offset);
      final attrLen = bd.getUint16(offset + 2);
      final valStart = offset + 4;
      if (valStart + attrLen > limit) break;
      if ((attrType == 0x0020 || attrType == 0x0001) && attrLen >= 8 && pkt[valStart + 1] == 0x01) {
        final rawPort = bd.getUint16(valStart + 2);
        final rawIp = bd.getUint32(valStart + 4);
        final port = attrType == 0x0020 ? (rawPort ^ (stunMagicCookie >> 16)) : rawPort;
        final ipInt = attrType == 0x0020 ? (rawIp ^ stunMagicCookie) : rawIp;
        final ip = '${(ipInt >> 24) & 0xFF}.${(ipInt >> 16) & 0xFF}.${(ipInt >> 8) & 0xFF}.${ipInt & 0xFF}';
        return (ip: ip, port: port);
      }
      offset += 4 + ((attrLen + 3) & ~3);
    }
    return null;
  }

  static String maskPublicIp(String ip) {
    final parts = ip.split('.');
    return parts.length == 4 ? '${parts[0]}.${parts[1]}.x.x' : 'x.x.x.x';
  }

  Future<({String ip, int port})?> _queryStunServer(String host, int port) async {
    RawDatagramSocket? sock;
    try {
      final addrs = await InternetAddress.lookup(host).timeout(const Duration(seconds: 2));
      final target = addrs.firstWhere((a) => a.type == InternetAddressType.IPv4, orElse: () => addrs.first);
      sock = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
      final rng = Random.secure();
      final txId = Uint8List.fromList(List.generate(12, (_) => rng.nextInt(256)));
      final req = buildStunBindingRequest(txId);
      final completer = Completer<({String ip, int port})?>();

      sock.listen((ev) {
        if (ev == RawSocketEvent.read && !completer.isCompleted) {
          final dg = sock?.receive();
          if (dg != null) {
            final parsed = parseStunXorMappedAddress(dg.data, txId);
            if (parsed != null) completer.complete(parsed);
          }
        }
      });

      sock.send(req, target, port);
      return await completer.future.timeout(const Duration(seconds: 3), onTimeout: () => null);
    } catch (_) {
      return null;
    } finally {
      sock?.close();
    }
  }

  Future<StunNatResult> detectStunNat() async {
    final r1 = await _queryStunServer('stun.l.google.com', 19302);
    final r2 = await _queryStunServer('stun.cloudflare.com', 3478);
    if (r1 == null && r2 == null) {
      return const StunNatResult(ok: false, natType: 'STUN unreachable', cgnatDetected: false);
    }
    if (r1 != null && r2 != null) {
      final symmetric = r1.port != r2.port || r1.ip != r2.ip;
      return StunNatResult(
        ok: true,
        natType: symmetric ? 'Symmetric (ISP CGNAT Detected)' : 'Cone NAT (Consistent Mapping)',
        cgnatDetected: symmetric,
        publicIpMasked: maskPublicIp(r1.ip),
        ports: [r1.port, r2.port],
      );
    }
    final only = r1 ?? r2!;
    return StunNatResult(
      ok: true,
      natType: 'Cone NAT (Single STUN)',
      cgnatDetected: false,
      publicIpMasked: maskPublicIp(only.ip),
      ports: [only.port],
    );
  }

  /// Builds a minimal UDP DNS A-record query packet.
  static (int, Uint8List) buildDnsQuery(String domain, {int? txid}) {
    final id = txid ?? Random.secure().nextInt(0x10000);
    final builder = BytesBuilder();
    final hdr = ByteData(12)
      ..setUint16(0, id)
      ..setUint16(2, 0x0100)
      ..setUint16(4, 1);
    builder.add(hdr.buffer.asUint8List());
    for (final label in domain.split('.').where((l) => l.isNotEmpty)) {
      final bytes = ascii.encode(label);
      builder.addByte(bytes.length);
      builder.add(bytes);
    }
    builder.add([0, 0, 1, 0, 1]);
    return (id, builder.toBytes());
  }

  static bool parseDnsResponse(Uint8List data, int expectedTxid) {
    if (data.length < 12) return false;
    final bd = ByteData.sublistView(data);
    return bd.getUint16(0) == expectedTxid && (bd.getUint16(2) & 0x8000) != 0;
  }

  Future<double?> _probeDnsMs(String serverIp) async {
    RawDatagramSocket? sock;
    try {
      sock = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
      final (txid, pkt) = buildDnsQuery('cloudflare.com');
      final completer = Completer<double?>();
      final sw = Stopwatch()..start();

      sock.listen((ev) {
        if (ev == RawSocketEvent.read && !completer.isCompleted) {
          final dg = sock?.receive();
          if (dg != null && parseDnsResponse(dg.data, txid)) {
            sw.stop();
            completer.complete(double.parse((sw.elapsedMicroseconds / 1000.0).toStringAsFixed(1)));
          }
        }
      });

      sock.send(pkt, InternetAddress(serverIp), 53);
      return await completer.future.timeout(const Duration(seconds: 2), onTimeout: () => null);
    } catch (_) {
      return null;
    } finally {
      sock?.close();
    }
  }

  Future<List<DnsBenchRow>> runDnsBenchmark({String? routerIp}) async {
    final targets = <(String, String)>[
      if (routerIp != null && routerIp.isNotEmpty) ('Router DNS', routerIp),
      for (final d in dnsPresets)
        if (d.dns1 != null) (d.name, d.dns1!),
    ];
    final rows = <DnsBenchRow>[];
    for (final (name, ip) in targets) {
      final samples = <double>[];
      for (var i = 0; i < 3; i++) {
        final ms = await _probeDnsMs(ip);
        if (ms != null) samples.add(ms);
      }
      final avg = samples.isEmpty
          ? null
          : double.parse((samples.reduce((a, b) => a + b) / samples.length).toStringAsFixed(1));
      final failPct = (((3 - samples.length) / 3.0) * 100).round();
      rows.add(DnsBenchRow(name: name, ip: ip, avgMs: avg, failPct: failPct));
    }
    rows.sort((a, b) => (a.avgMs ?? 99999).compareTo(b.avgMs ?? 99999));
    if (rows.isNotEmpty && rows.first.avgMs != null) {
      rows[0] = DnsBenchRow(
        name: rows.first.name,
        ip: rows.first.ip,
        avgMs: rows.first.avgMs,
        failPct: rows.first.failPct,
        recommended: true,
      );
    }
    return rows;
  }

  static double? medianOf(List<double> values) {
    if (values.isEmpty) return null;
    final sorted = [...values]..sort();
    final mid = sorted.length ~/ 2;
    final val = sorted.length.isOdd ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2.0;
    return double.parse(val.toStringAsFixed(1));
  }

  static double? parseIcmpPingOutput(String output) {
    final re = RegExp(r'time[=<]([0-9.]+)\s*ms', caseSensitive: false);
    final samples = <double>[];
    for (final m in re.allMatches(output)) {
      final v = double.tryParse(m.group(1) ?? '');
      if (v != null && v.isFinite) samples.add(v);
    }
    return medianOf(samples);
  }

  Future<double?> _icmpPingMs(String host) async {
    if (!(Platform.isAndroid || Platform.isLinux)) return null;
    try {
      final res = await Process.run(
        '/system/bin/ping',
        ['-c', '3', '-W', '2', '-i', '0.2', host],
      ).timeout(const Duration(seconds: 4));
      return parseIcmpPingOutput('${res.stdout}\n${res.stderr}');
    } catch (_) {
      return null;
    }
  }

  Future<double?> _tcpProbeMs(String ip, int port) async {
    final sw = Stopwatch()..start();
    try {
      final sock = await Socket.connect(ip, port, timeout: const Duration(seconds: 2));
      sw.stop();
      sock.destroy();
      return double.parse((sw.elapsedMicroseconds / 1000.0).toStringAsFixed(1));
    } catch (_) {
      return null;
    }
  }

  Future<double?> _tcpMedianProbeMs(String host, int port, {int samples = 3}) async {
    InternetAddress targetAddr;
    try {
      final parsed = InternetAddress.tryParse(host);
      if (parsed != null) {
        targetAddr = parsed;
      } else {
        final addrs = await InternetAddress.lookup(host).timeout(const Duration(seconds: 2));
        if (addrs.isEmpty) return null;
        targetAddr = addrs.firstWhere((a) => a.type == InternetAddressType.IPv4, orElse: () => addrs.first);
      }
    } catch (_) {
      return null;
    }

    // Warm-up connect so ARP/route setup does not skew median RTT.
    final warmup = await _tcpProbeMs(targetAddr.address, port);
    final times = <double>[];
    for (var i = 0; i < samples; i++) {
      final ms = await _tcpProbeMs(targetAddr.address, port);
      if (ms != null) times.add(ms);
    }
    if (times.isNotEmpty) return medianOf(times);
    return warmup;
  }

  Future<List<PingMatrixRow>> runPingMatrix() async {
    return Future.wait(
      gamingPingMatrix.map((srv) async {
        final ms = await _icmpPingMs(srv.ip) ?? await _tcpMedianProbeMs(srv.probeHost, srv.port);
        return PingMatrixRow(label: srv.label, ip: srv.ip, region: srv.region, avgMs: ms);
      }),
    );
  }

  Future<Ipv4Ipv6Result> runIpv4VsIpv6Check() async {
    final v4 = await _tcpProbeMs('1.1.1.1', 443);
    double? v6;
    try {
      final sw = Stopwatch()..start();
      final s6 = await Socket.connect(InternetAddress('2606:4700:4700::1111'), 443, timeout: const Duration(seconds: 2));
      sw.stop();
      await s6.close();
      v6 = double.parse((sw.elapsedMicroseconds / 1000.0).toStringAsFixed(1));
    } catch (_) {}
    return Ipv4Ipv6Result(ipv6Available: v6 != null, ipv4Ms: v4, ipv6Ms: v6);
  }

  /// Multi-stream HTTP download + upload speed test with warm-up exclusion & Bufferbloat probe.
  Future<({
    double dlMbps,
    double ulMbps,
    double? idlePingMs,
    double? loadedPingMs,
    String bufferbloatGrade,
    String provider,
    List<String> blocked,
  })> measureDownloadMbps({
    Duration duration = const Duration(seconds: 7),
    void Function(double mbps, double progress)? onProgress,
  }) async {
    const mirrors = [
      ('Cloudflare', 'https://speed.cloudflare.com/__down?bytes=100000000'),
      ('Hetzner', 'https://ash-speed.hetzner.com/100MB.bin'),
      ('OVH', 'https://proof.ovh.net/files/100Mb.dat'),
    ];
    const streams = 4;
    const warmup = Duration(milliseconds: 1200);

    final idlePingMs = await _tcpMedianProbeMs('1.1.1.1', 443, samples: 3);

    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 4)
      ..maxConnectionsPerHost = 8;
    final blocked = <String>[];
    var provider = 'None';
    var totalBytes = 0;
    var steadyBytes = 0;
    final totalSw = Stopwatch();
    final steadySw = Stopwatch();
    final loadedSamples = <double>[];
    var downloading = true;

    try {
      String? activeUrl;
      for (final (name, url) in mirrors) {
        try {
          final probeReq = await client.getUrl(Uri.parse(url)).timeout(const Duration(seconds: 4));
          final probeResp = await probeReq.close().timeout(const Duration(seconds: 4));
          if (probeResp.statusCode == 200) {
            provider = name;
            activeUrl = url;
            await probeResp.drain<void>();
            break;
          }
          blocked.add('$name (HTTP ${probeResp.statusCode})');
          await probeResp.drain<void>();
        } catch (_) {
          continue;
        }
      }

      if (activeUrl != null) {
        final targetUri = Uri.parse(activeUrl);
        final deadline = DateTime.now().add(duration);
        totalSw.start();

        final loadedPingFuture = () async {
          await Future.delayed(const Duration(milliseconds: 1300));
          for (var i = 0; i < 4 && downloading && DateTime.now().isBefore(deadline); i++) {
            final ms = await _tcpProbeMs('1.1.1.1', 443);
            if (ms != null) loadedSamples.add(ms);
            if (i < 3 && downloading) {
              await Future.delayed(const Duration(milliseconds: 800));
            }
          }
        }();

        await Future.wait(
          List.generate(streams, (_) async {
            try {
              final req = await client.getUrl(targetUri).timeout(const Duration(seconds: 4));
              final resp = await req.close().timeout(const Duration(seconds: 4));
              if (resp.statusCode != 200) {
                await resp.drain<void>();
                return;
              }
              await for (final chunk in resp) {
                totalBytes += chunk.length;
                if (totalSw.elapsed >= warmup) {
                  if (!steadySw.isRunning) steadySw.start();
                  steadyBytes += chunk.length;
                }
                final activeSec = steadySw.isRunning
                    ? max(0.2, steadySw.elapsedMilliseconds / 1000.0)
                    : max(0.2, totalSw.elapsedMilliseconds / 1000.0);
                final activeBytes = steadySw.isRunning ? steadyBytes : totalBytes;
                final mbps = (activeBytes * 8) / (activeSec * 1000000.0);
                final prog = ((totalSw.elapsedMilliseconds / duration.inMilliseconds).clamp(0.0, 1.0)) * 0.70;
                onProgress?.call(double.parse(mbps.toStringAsFixed(1)), prog);
                if (DateTime.now().isAfter(deadline)) break;
              }
            } catch (_) {}
          }),
        );

        downloading = false;
        await loadedPingFuture;
      }
    } finally {
      downloading = false;
      client.close(force: true);
    }

    final useSteady = steadySw.isRunning && steadySw.elapsedMilliseconds >= 500 && steadyBytes > 0;
    final dlSec = useSteady
        ? steadySw.elapsedMilliseconds / 1000.0
        : max(0.5, totalSw.elapsedMilliseconds / 1000.0);
    final finalMbps = totalBytes == 0
        ? 0.0
        : double.parse((((useSteady ? steadyBytes : totalBytes) * 8) / (dlSec * 1000000.0)).toStringAsFixed(1));

    final loadedPingMs = medianOf(loadedSamples);
    final bufferbloatGrade = (idlePingMs != null && loadedPingMs != null)
        ? gradeBufferbloat(max(0.0, loadedPingMs - idlePingMs)).$1
        : '--';

    final ulMbps = await measureUploadMbps(
      onProgress: (ul, p) => onProgress?.call(finalMbps, 0.70 + (p * 0.30)),
    );
    return (
      dlMbps: finalMbps,
      ulMbps: ulMbps,
      idlePingMs: idlePingMs,
      loadedPingMs: loadedPingMs,
      bufferbloatGrade: bufferbloatGrade,
      provider: provider,
      blocked: blocked,
    );
  }

  Future<double> measureUploadMbps({
    void Function(double ulMbps, double progress)? onProgress,
  }) async {
    const streams = 4;
    const duration = Duration(seconds: 5);
    const warmup = Duration(milliseconds: 600);
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 4)
      ..maxConnectionsPerHost = 8;
    final chunk = Uint8List(2 * 1024 * 1024); // 2 MB
    var totalSent = 0;
    var steadySent = 0;
    final totalSw = Stopwatch()..start();
    final steadySw = Stopwatch();
    final deadline = DateTime.now().add(duration);
    final targetUri = Uri.parse('https://speed.cloudflare.com/__up');

    try {
      await Future.wait(
        List.generate(streams, (_) async {
          while (DateTime.now().isBefore(deadline)) {
            try {
              final req = await client.postUrl(targetUri).timeout(const Duration(seconds: 4));
              req.headers.chunkedTransferEncoding = false;
              req.contentLength = chunk.length;
              req.add(chunk);
              final resp = await req.close().timeout(const Duration(seconds: 4));
              await resp.drain<void>();
              totalSent += chunk.length;
              if (totalSw.elapsed >= warmup) {
                if (!steadySw.isRunning) steadySw.start();
                steadySent += chunk.length;
              }
              final activeSec = steadySw.isRunning
                  ? max(0.2, steadySw.elapsedMilliseconds / 1000.0)
                  : max(0.2, totalSw.elapsedMilliseconds / 1000.0);
              final activeBytes = steadySw.isRunning ? steadySent : totalSent;
              final ul = (activeBytes * 8) / (activeSec * 1000000.0);
              onProgress?.call(
                double.parse(ul.toStringAsFixed(1)),
                (totalSw.elapsedMilliseconds / duration.inMilliseconds).clamp(0.0, 1.0),
              );
            } catch (_) {
              break;
            }
          }
        }),
      );
    } finally {
      client.close(force: true);
    }

    final useSteady = steadySw.isRunning && steadySw.elapsedMilliseconds >= 500 && steadySent > 0;
    final sec = useSteady
        ? steadySw.elapsedMilliseconds / 1000.0
        : max(0.5, totalSw.elapsedMilliseconds / 1000.0);
    final bytes = useSteady ? steadySent : totalSent;
    return bytes == 0 ? 0.0 : double.parse(((bytes * 8) / (sec * 1000000.0)).toStringAsFixed(1));
  }
}
