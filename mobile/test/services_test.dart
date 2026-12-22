import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/routers/router_models.dart';
import 'package:mawja_mobile/services/network_lab_service.dart';
import 'package:mawja_mobile/services/profile_store.dart';
import 'package:mawja_mobile/services/safe_lock_service.dart';

class _FakeRouter implements RouterController {
  String lastHex = '';
  @override
  RouterEngineType get engineType => RouterEngineType.tplink;
  @override
  RouterCapabilities get capabilities => const RouterCapabilities(
        cellLock: false,
        dmzUpnp: false,
        simPinWrite: false,
        nativeBandScan: true,
        neighbors: false,
        fullconeNat: true,
        wifi5ghz: true,
        iqosCheck: true,
      );
  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    lastHex = lteHex;
    return true;
  }

  @override
  Future<void> close() async {}
  @override
  Future<void> connect() async {}
  @override
  Future<UnifiedSignal> getSignal() async => const UnifiedSignal(
        bandDisplay: 'B3',
        rsrp4g: '-85dBm',
        rsrq4g: '-8dB',
        sinr4g: '16dB',
        rsrp5g: '--',
        rsrq5g: '--',
        sinr5g: '--',
        isEndc: false,
        techBadge: '4G LTE',
      );
  @override
  Future<bool> reattachWan() async => true;
}

void main() {
  group('NetworkLabService', () {
    test('STUN XOR-MAPPED-ADDRESS parser decodes IPv4 and port', () {
      final txId = Uint8List.fromList(List.generate(12, (i) => i + 1));
      final req = NetworkLabService.buildStunBindingRequest(txId);
      expect(req.length, 20);

      // Build synthetic STUN Binding Success Response (0x0101) with XOR-MAPPED-ADDRESS (0x0020)
      final xPort = 41822 ^ (stunMagicCookie >> 16);
      final xIp = 0x025A5C95 ^ stunMagicCookie; // 2.90.92.149
      final resp = Uint8List(32);
      final bd = ByteData.sublistView(resp);
      bd.setUint16(0, 0x0101);
      bd.setUint16(2, 12);
      bd.setUint32(4, stunMagicCookie);
      resp.setRange(8, 20, txId);
      bd.setUint16(20, 0x0020);
      bd.setUint16(22, 8);
      resp[24] = 0x00;
      resp[25] = 0x01;
      bd.setUint16(26, xPort);
      bd.setUint32(28, xIp);

      final parsed = NetworkLabService.parseStunXorMappedAddress(resp, txId);
      expect(parsed, isNotNull);
      expect(parsed!.ip, '2.90.92.149');
      expect(parsed.port, 41822);
      expect(NetworkLabService.maskPublicIp(parsed.ip), '2.90.x.x');
    });

    test('UDP DNS query builder and response parser round-trip', () {
      final (txid, pkt) = NetworkLabService.buildDnsQuery('cloudflare.com', txid: 0x1234);
      expect(txid, 0x1234);
      expect(pkt.length, greaterThan(12));

      final ok = Uint8List(12);
      ByteData.sublistView(ok)
        ..setUint16(0, 0x1234)
        ..setUint16(2, 0x8180);
      expect(NetworkLabService.parseDnsResponse(ok, 0x1234), isTrue);
      expect(NetworkLabService.parseDnsResponse(ok, 0x9999), isFalse);
    });

    test('parseIcmpPingOutput extracts median rounded to 1 decimal', () {
      const sample = '''
PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.
64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=34.2 ms
64 bytes from 1.1.1.1: icmp_seq=2 ttl=57 time=38.9 ms
64 bytes from 1.1.1.1: icmp_seq=3 ttl=57 time=35.1 ms
''';
      expect(NetworkLabService.parseIcmpPingOutput(sample), 35.1);
      expect(NetworkLabService.parseIcmpPingOutput('100% packet loss'), isNull);
    });

    test('medianOf handles odd, even, and empty lists', () {
      expect(NetworkLabService.medianOf([]), isNull);
      expect(NetworkLabService.medianOf([30.0, 10.0, 20.0]), 20.0);
      expect(NetworkLabService.medianOf([10.0, 20.0, 30.0, 40.0]), 25.0);
      expect(NetworkLabService.medianOf([12.35, 12.37]), 12.4);
    });

    test('gamingPingMatrix targets define reachable tcpHost endpoints', () {
      expect(gamingPingMatrix.length, 5);
      for (final srv in gamingPingMatrix) {
        expect(srv.probeHost.trim(), isNotEmpty);
        expect(srv.port, 443);
      }
    });
  });

  group('SafeLockService & ProfileStore', () {
    test('SafeLock reverts to previous bands when attach check fails', () async {
      final fake = _FakeRouter();
      final res = await SafeLockService().verifyOrRevertBandLock(
        controller: fake,
        waitForAttach: () async => false,
        prevLteHex: '5',
        prevNrBands: const [77],
      );
      expect(res.ok, isFalse);
      expect(res.reverted, isTrue);
      expect(fake.lastHex, '5');
    });

    test('Redacted diagnostics strips cell ID', () {
      final rep = ProfileStore.buildRedactedReport(
        model: 'TP-Link Archer NX600 (5G)',
        signal: const UnifiedSignal(
          bandDisplay: 'B3 + n77',
          rsrp4g: '-85dBm',
          rsrq4g: '-8dB',
          sinr4g: '16dB',
          rsrp5g: '-78dBm',
          rsrq5g: '-7dB',
          sinr5g: '21dB',
          isEndc: true,
          techBadge: '5G EN-DC',
          cellId: 'SECRET_CID_999',
        ),
      );
      expect(rep, isNot(contains('SECRET_CID_999')));
      expect(rep, contains('Cell: (hidden)'));
    });
  });
}
