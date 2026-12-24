import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/core/constants.dart';
import 'package:mawja_mobile/core/lan_http_client.dart';
import 'package:mawja_mobile/core/signal_utils.dart';

void main() {
  test('an address typed on an Arabic keyboard is read as numbers', () {
    expect(plainDigits('١٩٢.١٦٨.٨.١'), '192.168.8.1');
    expect(plainDigits('router.lan'), 'router.lan');
  });

  group('Core utils', () {
    test('parseDbNum preserves decimal precision', () {
      expect(parseDbNum('-86dBm'), -86.0);
      expect(parseDbNum('-11.5dB'), -11.5);
      expect(parseDbNum('--'), isNull);
      expect(parseDbNum(null), isNull);
    });

    test('formatThroughput formats bytes/sec into human units', () {
      expect(formatThroughput(26638345), '26.6 MB/s');
      expect(formatThroughput(525789), '525.8 KB/s');
      expect(formatThroughput(512), '512 B/s');
      expect(formatThroughput(0), '0 B/s');
    });

    test('decodeLteCell splits a 28-bit LTE cell ID and refuses everything else', () {
      expect(decodeLteCell('31604994'), (enb: 123457, sector: 2));
      expect(decodeLteCell('--'), isNull);
      expect(decodeLteCell('0'), isNull);
      expect(decodeLteCell('8086159361'), isNull); // 36-bit NR cell
    });

    test('gradeBufferbloat maps boundaries accurately', () {
      expect(gradeBufferbloat(4.0).$1, 'A+');
      expect(gradeBufferbloat(15.0).$1, 'A');
      expect(gradeBufferbloat(30.0).$1, 'B');
      expect(gradeBufferbloat(70.0).$1, 'C');
      expect(gradeBufferbloat(95.0).$1, 'D');
    });

    test('isRfc1918Host and LanHttpClient scope self-signed certs strictly to LAN', () {
      final client = LanHttpClient();
      try {
        expect(isRfc1918Host('192.168.1.1'), isTrue);
        expect(isRfc1918Host('192.168.8.1'), isTrue);
        expect(isRfc1918Host('10.0.0.1'), isTrue);
        expect(isRfc1918Host('172.16.0.1'), isTrue);
        expect(isRfc1918Host('172.32.0.1'), isFalse);
        expect(isRfc1918Host('1.1.1.1'), isFalse);
        expect(isRfc1918Host('github.com'), isFalse);
        expect(client.allowsSelfSignedForHost('192.168.1.1'), isTrue);
        expect(client.allowsSelfSignedForHost('github.com'), isFalse);
      } finally {
        client.close(force: true);
      }
    });

    test('Catalog: 21 models, 14 Saudi presets, 10 LTE + 8 NR bands', () {
      expect(supportedRouterModels.length, 21);
      expect(supportedRouterModels.map((m) => m.brand).toSet(), {'TP-Link', 'Brovi', 'Huawei', 'ZTE'});
      expect(saudiBandPresets.length, 14);
      expect(saudiBandPresets.first.label, 'B3 + n77 + n78');
      expect(saudiBandPresets.first.nrBands, [77, 78]);
      expect(lteBandsCatalog.length, 10);
      expect(nrBandsCatalog.length, 8);
    });

    test('LanHttpClient.postJson sends Content-Length without chunked Transfer-Encoding', () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      String? seenContentLength;
      String? seenTransferEncoding;
      String? seenBody;
      server.listen((req) async {
        seenContentLength = req.headers.value(HttpHeaders.contentLengthHeader);
        seenTransferEncoding = req.headers.value(HttpHeaders.transferEncodingHeader);
        seenBody = await utf8.decodeStream(req);
        req.response.statusCode = 200;
        req.response.write('OK');
        await req.response.close();
      });

      final client = LanHttpClient();
      try {
        final payload = 'sign=abcd\r\ndata=1234\r\n';
        final res = await client.postJson(
          Uri.parse('http://127.0.0.1:${server.port}/cgi_gdpr?9'),
          payload,
          headers: {'Content-Type': 'text/plain'},
        );
        expect(res.statusCode, 200);
        expect(res.body, 'OK');
        expect(seenTransferEncoding, isNull);
        expect(seenContentLength, payload.length.toString());
        expect(seenBody, payload);
      } finally {
        client.close(force: true);
        await server.close(force: true);
      }
    });
  });
}
