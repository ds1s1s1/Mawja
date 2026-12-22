import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/routers/router_models.dart';
import 'package:mawja_mobile/services/network_lab_service.dart';
import 'package:mawja_mobile/services/profile_store.dart';
import 'package:mawja_mobile/services/safe_lock_service.dart';
import 'package:mawja_mobile/services/signal_history.dart';

import 'fake_router.dart';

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
    const quick = SafeLockService(settle: Duration.zero, timeout: Duration.zero, interval: Duration.zero);

    test('SafeLock puts the previous lock back, mode included, only when there is no connection', () async {
      final fake = FakeRouter();
      const before = BandLock(lteHex: '5', nrBands: [77], mode: '03');
      expect(await quick.verifyOrRevert(fake, before), SafeLockOutcome.attached);
      expect(fake.applied, isEmpty);

      fake.attached = false;
      expect(await quick.verifyOrRevert(fake, before), SafeLockOutcome.reverted);
      expect(fake.applied, [before]);
    });

    test('SafeLock says so when the previous lock cannot be restored', () async {
      final fake = FakeRouter()
        ..attached = false
        ..applyError = Exception('no answer');
      expect(await quick.verifyOrRevert(fake, const BandLock()), SafeLockOutcome.revertFailed);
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

  group('Signal history', () {
    final start = DateTime(2026, 12, 22, 18);
    SignalSample at(int seconds, {double? r4 = -90}) => SignalSample(at: start.add(Duration(seconds: seconds)), rsrp4g: r4);

    test('keeps one sample per step, drops empty ones and stays bounded', () {
      var h = addSample(const [], at(0));
      h = addSample(h, at(5));
      expect(h.length, 1);
      h = addSample(h, at(15, r4: null));
      expect(h.length, 1);
      for (var i = 1; i <= historyLimit + 10; i++) {
        h = addSample(h, at(i * 15));
      }
      expect(h.length, historyLimit);
      expect(h.last.at, at((historyLimit + 10) * 15).at);
    });

    test('a clock set back does not stop recording', () {
      final h = addSample([at(3600)], at(0));
      expect(h.length, 2);
    });

    test('storage row, summary and CSV', () {
      final s = SignalSample(at: start, rsrp4g: -90, rsrp5g: -80.5, sinr5g: 12);
      final back = SignalSample.fromJson(s.toJson());
      expect((back.at, back.rsrp4g, back.sinr4g, back.rsrp5g, back.sinr5g), (start, -90.0, null, -80.5, 12.0));
      expect(summarize([-90, null, -80, -100]), (min: -100.0, avg: -90.0, max: -80.0));
      expect(summarize([null]), isNull);
      expect(historyToCsv([s]).split('\n').last, '2026-12-22T18:00:00.000,-90.0,,-80.5,12.0');
    });
  });
}
