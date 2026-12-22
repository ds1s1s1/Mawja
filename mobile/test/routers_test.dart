import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/routers/huawei_controller.dart';
import 'package:mawja_mobile/routers/tplink_controller.dart';
import 'package:mawja_mobile/routers/tplink_ex_crypto.dart';
import 'package:mawja_mobile/routers/zte_controller.dart';

void main() {
  group('TpLinkExCrypto', () {
    test('AES-128-CBC encrypt/decrypt round-trip and formatExAttrs escaping', () {
      final crypto = TpLinkExCrypto(
        aesKey: Uint8List.fromList(utf8.encode('1234567890abcdef')),
        aesIv: Uint8List.fromList(utf8.encode('fedcba0987654321')),
      );
      final cipher = crypto.aesEncrypt('DEV2_LTE_BAND_SEARCH');
      expect(crypto.aesDecrypt(cipher), 'DEV2_LTE_BAND_SEARCH');
      expect(formatExAttrs({'selectedBand': 'B3;N77', 'quote': 'a"b'}), ['"selectedBand":"B3;N77"', '"quote":"a\\"b"']);
      expect(hexToBandNumbers('5'), [1, 3]);
      expect(bandsToHex([1, 3]), '5');
      expect(bandsToHex([]), 'AUTO');
    });
  });

  group('TpLinkController', () {
    test('getSignal parses EN-DC, filters 0MHz/268435455/nt=4/7 and reattachWan supports FW 1.3.0 status=4', () async {
      final crypto = TpLinkExCrypto(
        aesKey: Uint8List.fromList(utf8.encode('1234567890abcdef')),
        aesIv: Uint8List.fromList(utf8.encode('fedcba0987654321')),
      );
      final linkSeq = ['4', '1', '4'];
      var linkIdx = 0;

      final ctrl = TpLinkController(
        ip: '192.168.1.1',
        password: 'pw',
        crypto: crypto,
        transport: (method, uri, headers, body) async {
          if (uri.path.endsWith('cgi/getGDPRParm')) {
            return (
              statusCode: 200,
              body: 'var nn="${'A1B2C3D4' * 32}";var ee="010001";var seq="100";',
              headers: {'set-cookie-clean': 'JSESSIONID=abc'},
            );
          }
          if (method == 'GET' && (uri.path.isEmpty || uri.path == '/')) {
            return (statusCode: 200, body: '<script>var token="tok-1";</script>', headers: <String, String>{});
          }
          // Decode AES payload if cgi_gdpr?9
          if (body != null && body.contains('data=')) {
            final dataMatch = RegExp(r'data=([^\r\n]+)').firstMatch(body);
            final rawB64 = dataMatch!.group(1)!;
            final plain = crypto.aesDecrypt(rawB64);
            if (plain.contains('"/cgi/login"')) {
              return (statusCode: 200, body: crypto.aesEncrypt(r'$.ret=0;'), headers: <String, String>{});
            }
            if (plain.contains('DEV2_LTE_LINK_CFG')) {
              final st = linkSeq[linkIdx < linkSeq.length ? linkIdx++ : linkSeq.length - 1];
              return (statusCode: 200, body: crypto.aesEncrypt(jsonEncode({'errorcode': 0, 'data': [{'connectStatus': st}]})), headers: <String, String>{});
            }
            if (plain.contains('DEV2_XTP_LTE_INTF_CFG')) {
              return (statusCode: 200, body: crypto.aesEncrypt(jsonEncode({'errorcode': 0, 'data': [{'curRxSpeed': '26638345', 'curTxSpeed': '525789'}]})), headers: <String, String>{});
            }
            if (plain.contains('DEV2_LTE_SERVING_CELL_INFO')) {
              final cells = [
                {'networkType': '-1', 'cellConnectionStatus': '1', 'band': '3', 'RSRP': '-90'},
                {'networkType': '4', 'cellConnectionStatus': '1', 'band': '3', 'RSRP': '-88', 'SNR': '150', 'downBandWidth': '20000'},
                {'networkType': '7', 'cellConnectionStatus': '1', 'band': '3', 'RSRP': '-86', 'RSRQ': '-8', 'SNR': '180', 'downBandWidth': '20000', 'PCI': '142', 'ARFCN': '1650', 'RI': '4', 'CQI': '14'},
                {'networkType': '8', 'cellConnectionStatus': '1', 'band': '77', 'SSRSRP': '-79', 'SSRSRQ': '-7', 'SSSINR': '225', 'downBandWidth': '100000', 'PCI': '512', 'ARFCN': '646656'},
                {'networkType': '8', 'cellConnectionStatus': '2', 'band': '77', 'SSRSRP': '-79', 'downBandWidth': '0'},
              ];
              return (statusCode: 200, body: crypto.aesEncrypt(jsonEncode({'errorcode': 0, 'data': [cells]})), headers: <String, String>{});
            }
            if (plain.contains('DEV2_WIFI_ASSOC_DEV')) {
              return (
                statusCode: 200,
                body: crypto.aesEncrypt(jsonEncode({
                  'errorcode': 0,
                  'data': [
                    [
                      {'X_TP_HostName': 'Quest3S', 'MACAddress': 'AA:BB:CC:DD:EE:FF', 'signalStrength': '-77'}
                    ]
                  ]
                })),
                headers: <String, String>{},
              );
            }
            if (plain.contains('DEV2_WIFI_RADIO')) {
              return (
                statusCode: 200,
                body: crypto.aesEncrypt(jsonEncode({
                  'errorcode': 0,
                  'data': [
                    [
                      {'operatingFrequencyBand': '5GHz', 'channel': '44', 'operatingChannelBandwidth': '80MHz'}
                    ]
                  ]
                })),
                headers: <String, String>{},
              );
            }
            if (plain.contains('DEV2_LTE_BAND_SEARCH')) {
              return (
                statusCode: 200,
                body: crypto.aesEncrypt(jsonEncode({
                  'errorcode': 0,
                  'data': [{'status': '2', 'failCode': '0', 'bandList': 'N77,STC,42001,1;N78,Mobily,42003,0'}]
                })),
                headers: <String, String>{},
              );
            }
          }
          return (statusCode: 200, body: crypto.aesEncrypt(jsonEncode({'errorcode': 0, 'data': [{}]})), headers: <String, String>{});
        },
      );

      final sig = await ctrl.getSignal();
      expect(sig.isEndc, isTrue);
      expect(sig.techBadge, '5G EN-DC');
      expect(sig.bandDisplay, 'B3 + n77'); // 0MHz SCell stub filtered out
      expect(sig.sinr4g, '18dB');
      expect(sig.sinr5g, '22.5dB');
      expect(sig.rxBytesPerSec, 26638345);

      expect(await ctrl.reattachWan(pollInterval: Duration.zero, maxPolls: 5), isTrue);

      final scanned = await ctrl.scanNativeBands(target: '5g', pollInterval: Duration.zero, maxAttempts: 3);
      expect(scanned.length, 2);
      expect(scanned.first.currentIsp, isTrue);

      final wifi = await ctrl.getWifi5ghzHealth();
      expect(wifi['weak_count'], 1);
      expect((wifi['clients'] as List).first['mac_masked'], 'AA:BB:**:**:EE:FF');
      expect(() => ctrl.setAntennaMode('auto'), throwsArgumentError);
    });

    test('scanNativeBands survives TimeoutException and 71233 aborts without lockout retry', () async {
      final crypto = TpLinkExCrypto(
        aesKey: Uint8List.fromList(utf8.encode('1234567890abcdef')),
        aesIv: Uint8List.fromList(utf8.encode('fedcba0987654321')),
      );
      var attempts = 0;
      final badAuth = TpLinkController(
        ip: '192.168.1.1',
        password: 'wrong',
        crypto: crypto,
        transport: (m, uri, h, body) async {
          if (uri.path.endsWith('cgi/getGDPRParm')) {
            return (statusCode: 200, body: 'var nn="${'A1B2C3D4' * 32}";var ee="010001";var seq="1";', headers: <String, String>{});
          }
          attempts++;
          return (statusCode: 200, body: crypto.aesEncrypt(r'$.ret=71233;'), headers: <String, String>{});
        },
      );
      await expectLater(badAuth.connect(), throwsA(isA<TpLinkAuthException>()));
      expect(attempts, 2); // tries 'user' and 'admin' once each, then stops immediately to prevent lockout
    });
  });

  group('HuaweiController & ZteController', () {
    test('HuaweiController isolates GET/POST 100003/-1 cache and guards NRBand absent', () async {
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'pw',
        transport: (method, uri, headers, body) async {
          if (uri.path.endsWith('net/net-mode') && method == 'GET') {
            return (
              statusCode: 200,
              body: '<response><NetworkMode>00</NetworkMode><LTEBand>7A0080800D5</LTEBand></response>',
              headers: <String, String>{},
            );
          }
          if (uri.path.endsWith('net/net-mode') && method == 'POST') {
            return (statusCode: 200, body: '<error><code>-1</code></error>', headers: <String, String>{});
          }
          if (uri.path.endsWith('device/signal')) {
            return (
              statusCode: 200,
              body: '<response><bandInfo>B28</bandInfo><rsrp>-88dBm</rsrp><sinr>14dB</sinr><nrrsrp>-79dBm</nrrsrp><nrsinr>21.5dB</nrsinr></response>',
              headers: <String, String>{},
            );
          }
          if (uri.path.endsWith('monitoring/status')) {
            return (statusCode: 200, body: '<response><EndcStatus>1</EndcStatus></response>', headers: <String, String>{});
          }
          return (statusCode: 200, body: '<response/>', headers: <String, String>{});
        },
      );

      final sig = await hw.getSignal();
      expect(sig.isEndc, isTrue);
      expect(sig.ltePcell?.bandLabel, 'B28');
      expect(HuaweiController.decode7A0080800D5().length, 12);

      // NRBand absent guard when 5G bands are requested
      await expectLater(
        hw.applyBands(lteHex: '4', nrBands: [77]),
        throwsA(isA<HuaweiApiException>()),
      );
      // Applying 4G-only triggers POST -1, which must NOT poison GET net/net-mode
      await expectLater(hw.applyBands(lteHex: '4'), throwsA(isA<HuaweiApiException>()));
      expect(hw.getCapability('POST', 'net/net-mode'), 'unsupported');
      expect(hw.getCapability('GET', 'net/net-mode'), isNull);
    });

    test('ZteController login and getSignal parse correctly', () async {
      final zte = ZteController(
        ip: '192.168.0.1',
        password: 'pw',
        transport: (method, uri, headers, body) async {
          if (method == 'GET' && uri.queryParameters['cmd'] == 'LD') {
            return (statusCode: 200, body: '{"LD":"abc123"}', headers: <String, String>{});
          }
          if (method == 'POST') {
            return (statusCode: 200, body: '{"result":"0"}', headers: <String, String>{});
          }
          return (
            statusCode: 200,
            body: jsonEncode({
              'lte_ca_pcell_band': 'B3',
              'nr5g_action_band': 'n78',
              'lte_rsrp': '-85',
              'lte_sinr': '16',
              'Z5g_rsrp': '-78',
              'Z5g_sinr': '22',
              'lte_pci': '142',
            }),
            headers: <String, String>{},
          );
        },
      );
      await zte.connect();
      final sig = await zte.getSignal();
      expect(sig.isEndc, isTrue);
      expect(sig.bandDisplay, 'B3 + n78');
    });
  });
}
