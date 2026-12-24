import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mawja_mobile/routers/huawei_controller.dart';
import 'package:mawja_mobile/routers/router_models.dart';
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

      expect(await ctrl.reattachWan(pollInterval: const Duration(milliseconds: 20)), isTrue);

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
      for (var i = 0; i < 5; i++) {
        await expectLater(badAuth.getSignal(), throwsA(isA<TpLinkAuthException>()));
      }
      expect(attempts, 2, reason: 'a refresh must not send the refused password again');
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

      // NRBand absent guard when only 5G bands are requested
      await expectLater(
        hw.applyBands(lteHex: 'AUTO', nrBands: [77]),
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

  test('BandLock text stays short when a router lists every band', () {
    expect('${const BandLock()}', 'auto');
    expect('${const BandLock(lteHex: '5', nrBands: [78])}', 'B1 + B3 + n78');
    expect('${const BandLock(lteHex: '7a0080800d5', nrBands: [1, 78])}', '12× 4G + 2× 5G');
  });

  group('toggleMobileData', () {
    test('switches data back on after errors, and reports a refused "off"', () async {
      final calls = <bool>[];
      var failures = 2;
      await toggleMobileData(
        set: (on) async {
          calls.add(on);
          if (on && failures-- > 0) throw Exception('busy');
        },
        waitForDrop: () async => throw Exception('read failed'),
        retryDelay: Duration.zero,
      );
      expect(calls, [false, true, true, true]);

      calls.clear();
      await expectLater(
        toggleMobileData(
          set: (on) async {
            calls.add(on);
            if (!on) throw Exception('timeout');
          },
          waitForDrop: () async {},
          retryDelay: Duration.zero,
        ),
        throwsException,
      );
      expect(calls, [false, true]);
    });
  });

  group('Huawei protocol', () {
    const none = <String, String>{};
    String xml(Map<String, String> m) => '<response>${m.entries.map((e) => '<${e.key}>${e.value}</${e.key}>').join()}</response>';

    test('login values match the reference library', () {
      expect(
        HuaweiController.scramClientProof(
          password: 'Test-Pass1',
          saltHex: '00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff',
          iterations: 100,
          clientNonce: 'ab' * 32,
          serverNonce: '${'ab' * 32}SERVERNONCE123',
        ),
        '8249f54f1014ab1c2617eeaba76ac46fe7cf081b8c4baf996443560795f01371',
      );
      expect(
        HuaweiController.legacyPasswordHash('admin', 'Test-Pass1', 'TOKEN1'),
        'M2JkYzZiYzlhODg5NDUyMDg4ZGI4ZTM3ZjJiNDE2MGI1NDA1YTVjOTRjMzhkYWQwMWVkMTFhYTMwNzliMGZhNA==',
      );
    });

    test('login uses each CSRF token once and later writes use the token the router handed out', () async {
      final posts = <(String, String?)>[];
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'pw',
        transport: (method, uri, headers, body) async {
          final path = uri.path.replaceFirst('/api/', '');
          if (method == 'GET') {
            if (path == 'webserver/token') return (statusCode: 200, body: xml({'token': 'T0'}), headers: none);
            if (path == 'user/state-login') {
              return (statusCode: 200, body: xml({'State': '-1', 'password_type': '4'}), headers: none);
            }
            return (statusCode: 200, body: '<html/>', headers: none);
          }
          posts.add((path, headers['__RequestVerificationToken']));
          if (path == 'user/challenge_login') {
            return (
              statusCode: 200,
              body: xml({'salt': '0011', 'servernonce': 'abc', 'iterations': '1'}),
              headers: {'__requestverificationtoken': 'T1'},
            );
          }
          if (path == 'user/authentication_login') {
            return (
              statusCode: 200,
              body: '<response/>',
              headers: {'__requestverificationtokenone': 'T2', '__requestverificationtokentwo': 'T3'},
            );
          }
          return (statusCode: 200, body: '<response>OK</response>', headers: {'__requestverificationtoken': 'T4'});
        },
      );
      await hw.connect();
      await hw.deleteSms('5');
      await hw.deleteSms('6');
      expect(posts, [
        ('user/challenge_login', 'T0'),
        ('user/authentication_login', 'T1'),
        ('sms/delete-sms', 'T2'),
        ('sms/delete-sms', 'T3'),
      ]);
    });

    test('a wrong password stops at once', () async {
      var logins = 0;
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'bad',
        transport: (method, uri, headers, body) async {
          if (uri.path.endsWith('_login')) logins++;
          if (uri.path.endsWith('challenge_login')) {
            return (statusCode: 200, body: xml({'salt': '0011', 'servernonce': 'abc', 'iterations': '1'}), headers: none);
          }
          if (uri.path.endsWith('authentication_login')) {
            return (statusCode: 200, body: '<error><code>108006</code></error>', headers: none);
          }
          return (statusCode: 200, body: '<response/>', headers: none);
        },
      );
      await expectLater(hw.connect(), throwsA(isA<HuaweiApiException>().having((e) => e.code, 'code', '108006')));
      expect(logins, 2);
    });

    test('a password that stops working is not sent again with every refresh', () async {
      var logins = 0;
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'old',
        transport: (method, uri, headers, body) async {
          if (uri.path.endsWith('challenge_login')) {
            return (statusCode: 200, body: xml({'salt': '0011', 'servernonce': 'abc', 'iterations': '1'}), headers: none);
          }
          if (uri.path.endsWith('authentication_login')) {
            logins++;
            return (statusCode: 200, body: '<error><code>108006</code></error>', headers: none);
          }
          if (uri.path.endsWith('device/signal')) {
            return (statusCode: 200, body: '<error><code>125002</code></error>', headers: none);
          }
          return (statusCode: 200, body: '<response/>', headers: none);
        },
      );
      for (var i = 0; i < 5; i++) {
        await expectLater(hw.getSignal(), throwsA(isA<HuaweiApiException>().having((e) => e.code, 'code', '108006')));
      }
      expect(logins, 1);
    });

    test('secondary cells are read by position', () {
      final c = HuaweiController.parseSecCells('640704,N77,100MHz,364,-87dBm,-10dB,-64dBm,20dB;', nr: true).single;
      expect((c.bandLabel, c.dlBwMhz, c.pci, c.arfcn, c.rsrp, c.sinr), ('n77', 100, '364', '640704', '-87dBm', '20dB'));
      expect(HuaweiController.parseSecCells('', nr: false), isEmpty);
    });

    /// Router that keeps (or ignores) the last net-mode write.
    HuaweiController netModeRouter({required bool keeps}) {
      var state = {'NetworkMode': '00', 'NetworkBand': '3FFFFFFF', 'LTEBand': '4', 'NRBand': '7'};
      return HuaweiController(
        ip: '192.168.8.1',
        password: 'pw',
        transport: (method, uri, headers, body) async {
          if (method == 'POST' && keeps) state = HuaweiController.parseFlatXml(body!);
          return (statusCode: 200, body: method == 'POST' ? '<response>OK</response>' : xml(state), headers: none);
        },
      );
    }

    test('5G bands are sent as a mask and read back, n78 included', () async {
      final hw = netModeRouter(keeps: true);
      await hw.applyBands(lteHex: '5', nrBands: [77, 78]);
      final lock = await hw.getBandLock();
      expect(lock!.lteBands, [1, 3]);
      expect(lock.nrBands, [77, 78]);
      await hw.applyBands(lteHex: 'AUTO');
      expect((await hw.getBandLock())!.isAuto, isTrue);
    });

    test('an OK that changes nothing is an error', () async {
      await expectLater(
        netModeRouter(keeps: false).applyBands(lteHex: '5'),
        throwsA(isA<HuaweiApiException>().having((e) => e.code, 'code', 'READBACK_MISMATCH')),
      );
    });

    /// Firmware with the 4.x web UI: net-mode takes only the mode, bands and cells go through net/lock-freq.
    test('newer firmware: 4G, 5G and cell locks go through net/lock-freq', () async {
      final mode = {'NetworkMode': '00', 'NetworkBand': '0', 'LTEBand': '7A0080800D5', 'networkOption': '0'};
      const open = '<lock_mode>0</lock_mode><freq_infos></freq_infos><all_bands></all_bands>';
      final locks = {'lte_info': open, 'nr_info': open};
      const error = '<error><code>-1</code></error>';
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'pw',
        transport: (method, uri, headers, body) async {
          final path = uri.path.replaceFirst('/api/', '');
          var reply = '<error><code>100002</code></error>';
          if (method == 'GET' && path == 'net/net-mode') reply = xml(mode);
          if (method == 'GET' && path == 'net/lock-freq') reply = xml(locks);
          if (method == 'GET' && path == 'device/signal') reply = xml({'rsrp': '-91dBm', 'band': '3', 'nrearfcn': '640704'});
          if (method == 'GET' && path == 'device/seccellinfo') {
            reply = xml({'nrseccell_list': '640704,N78,100MHz,364,-87dBm,-10dB,-64dBm,20dB;'});
          }
          if (method == 'POST' && path == 'net/net-mode') {
            reply = body!.contains('LTEBand>') || !body.contains('networkOption') ? error : '<response>OK</response>';
          }
          if (method == 'POST' && path == 'net/lock-freq') {
            for (final side in locks.keys.toList()) {
              locks[side] = RegExp('<$side>(.*)</$side>').firstMatch(body!)?.group(1) ?? locks[side]!;
            }
            reply = '<response>OK</response>';
          }
          return (statusCode: 200, body: reply, headers: none);
        },
      );
      String bands(List<int> b) =>
          '<lock_mode>3</lock_mode><freq_infos>${b.map((n) => '<freq_info><band>$n</band></freq_info>').join()}</freq_infos>'
          '<all_bands>${b.join(',')}</all_bands>';

      expect(await hw.applyBands(lteHex: '5', nrBands: [77, 78]), isTrue);
      expect(locks, {'lte_info': bands([1, 3]), 'nr_info': bands([77, 78])});
      expect(await hw.getBandLock(), const BandLock(lteHex: '5', nrBands: [77, 78]));

      await hw.lockCell(pci: '364', earfcn: '640704');
      expect(locks['nr_info'], contains('<band>78</band><freq>640704</freq><pci>364</pci>'));
      expect(locks['lte_info'], bands([1, 3]));
      await hw.lockCell(pci: '', earfcn: '', enable: false);
      expect(locks, {'lte_info': bands([1, 3]), 'nr_info': open});

      await hw.applyBands(lteHex: 'AUTO');
      expect(locks, {'lte_info': open, 'nr_info': open});
      expect((await hw.getBandLock())!.lteBands, hexToBandNumbers('7A0080800D5'));
    });

    test('SMS list', () async {
      final hw = HuaweiController(
        ip: '192.168.8.1',
        password: 'pw',
        transport: (method, uri, headers, body) async => (
          statusCode: 200,
          body: '<response><Count>1</Count><Messages><Message><Smstat>0</Smstat><Index>40001</Index>'
              '<Phone>STC</Phone><Content>a &amp; b</Content><Date>2026-12-22 18:05:00</Date></Message></Messages></response>',
          headers: none,
        ),
      );
      final m = (await hw.getSms()).single;
      expect((m.id, m.phone, m.content, m.unread), ('40001', 'STC', 'a & b', true));
    });
  });

  group('ZTE protocol', () {
    test('write token matches the reference formula', () {
      expect(ZteController.writeToken('BD_MC801A_B01', 'CR1', 'RD9'), 'f84525d19f7a970f38741d4c341f1b23');
      expect(
        ZteController.writeToken('BD_MC888_B05', '', 'RD9'),
        '742F611EE0301FF20BC9CEB44410CCCFE99A9A28B30BD121D8FBB42ECD4AF2AD',
      );
    });

    late List<Map<String, String>> posts;
    late Map<String, Object> fields;
    late String Function(Map<String, String> form) answer;
    late int rd;

    setUp(() {
      posts = [];
      rd = 0;
      answer = (_) => 'success';
      fields = {'LD': 'aa', 'wa_inner_version': 'BD_MC801A_B01', 'cr_version': 'CR1'};
    });

    ZteController zte() => ZteController(
          ip: '192.168.0.1',
          password: 'pw',
          pollInterval: Duration.zero,
          transport: (method, uri, headers, body) async {
            if (method == 'POST') {
              final form = Uri.splitQueryString(body!);
              posts.add(form);
              return (statusCode: 200, body: '{"result":"${answer(form)}"}', headers: <String, String>{});
            }
            return (statusCode: 200, body: jsonEncode({...fields, 'RD': 'RD${rd++}'}), headers: <String, String>{});
          },
        );

    test('each write carries a fresh token', () async {
      await zte().applyBands(lteHex: '5', nrBands: [78]);
      expect(posts.map((p) => p['goformId']), ['SET_BEARER_PREFERENCE', 'BAND_SELECT', 'WAN_PERFORM_NR5G_BAND_LOCK']);
      expect(posts.map((p) => p['AD']), [
        for (var i = 0; i < 3; i++) ZteController.writeToken('BD_MC801A_B01', 'CR1', 'RD$i'),
      ]);
      expect(posts[1]['lte_band_mask'], '0x5');
      expect(posts[2]['nr5g_band_mask'], '78');
    });

    test('a refused write logs in again once, then fails loudly', () async {
      answer = (form) => form['goformId'] == 'LOGIN' ? '0' : 'failure';
      await expectLater(zte().deleteSms('3'), throwsA(isA<ZteException>()));
      expect(posts.map((p) => p['goformId']), ['DELETE_SMS', 'LOGIN', 'DELETE_SMS']);
    });

    test('a wrong password is tried once', () async {
      answer = (_) => '3';
      await expectLater(zte().connect(), throwsA(isA<ZteException>()));
      expect(posts, hasLength(1));
    });

    test('a password that stops working is not sent again with every refresh', () async {
      answer = (_) => '3';
      fields.addAll({'loginfo': '', 'lte_rsrp': '', 'Z5g_rsrp': ''});
      final router = zte();
      for (var i = 0; i < 5; i++) {
        await expectLater(router.getSignal(), throwsA(isA<ZteException>()));
      }
      expect(posts, hasLength(1));
    });

    test('a 4G-only lock also lifts an earlier 5G lock', () async {
      fields.addAll({'lte_band_lock': '0x5', 'nr5g_nsa_band_lock': '78'});
      await zte().applyBands(lteHex: '5');
      expect(posts.last['goformId'], 'WAN_PERFORM_NR5G_BAND_LOCK');
      expect(posts.last['nr5g_band_mask'], ZteController.allNrBands);

      posts.clear();
      fields['nr5g_nsa_band_lock'] = '';
      await zte().applyBands(lteHex: '5');
      expect(posts.map((p) => p['goformId']), ['SET_BEARER_PREFERENCE', 'BAND_SELECT']);
    });

    test('hex cell id and PCI become decimal, and the real SINR fields are read', () async {
      fields.addAll({'cell_id': '1E24102', 'lte_pci': '8E', 'lte_rsrp': '-90', 'lte_snr': '12', 'Z5g_SINR': '20', 'loginfo': 'ok'});
      final s = await zte().getSignal();
      expect((s.cellId, s.pci, s.sinr4g, s.sinr5g), ('31604994', '142', '12dB', '20dB'));
    });

    test('band lock is unknown when the firmware does not report it', () async {
      expect(await zte().getBandLock(), isNull);
      fields.addAll({'lte_band_lock': '0x5', 'nr5g_nsa_band_lock': '77,78'});
      expect(await zte().getBandLock(), const BandLock(lteHex: '5', nrBands: [77, 78]));
      fields['lte_band_lock'] = ZteController.allLteBandsMask;
      expect((await zte().getBandLock())!.lteBands, isEmpty);
    });

    test('SMS text and date are decoded', () async {
      fields['messages'] = [
        {'id': '9', 'number': 'STC', 'content': '0645063102310628', 'tag': '1', 'date': '26,12,22,18,5,09,+12'},
      ];
      final m = (await zte().getSms()).single;
      expect((m.id, m.content.length, m.date, m.unread), ('9', 4, '2026-12-22 18:05', true));
    });
  });

  group('TP-Link band lock and SMS', () {
    late TpLinkExCrypto crypto;
    late List<String> sent;
    late Map<String, Object> rows;

    setUp(() {
      crypto = TpLinkExCrypto(
        aesKey: Uint8List.fromList(utf8.encode('1234567890abcdef')),
        aesIv: Uint8List.fromList(utf8.encode('fedcba0987654321')),
      );
      sent = [];
      rows = {
        'DEV2_LTE_WAN_CFG': [{'networkPreferredModeSelected': '4G Preferred'}],
        'DEV2_LTE_BAND_SEARCH': [{'selectedMode': '2', 'selectedBand': 'N78;B3;B1'}],
        'DEV2_LTE_SMS_RECVMSGBOX': [{'totalNumber': '1'}],
        'DEV2_LTE_SMS_RECVMSGENTRY': [
          [
            {'index': '4', 'from': 'STC', 'content': 'hi', 'receivedTime': '2026-12-22T18:05:00', 'unread': '1', 'stack': '2,0,0,0,0,0'},
          ],
        ],
      };
    });

    TpLinkController tp() => TpLinkController(
          ip: '192.168.1.1',
          password: 'pw',
          crypto: crypto,
          transport: (method, uri, headers, body) async {
            if (uri.path.endsWith('cgi/getGDPRParm')) {
              return (statusCode: 200, body: 'var nn="${'A1B2C3D4' * 32}";var ee="010001";var seq="1";', headers: <String, String>{});
            }
            if (method == 'GET') {
              return (statusCode: 200, body: '<script>var token="tok-1";</script>', headers: <String, String>{});
            }
            final plain = crypto.aesDecrypt(RegExp(r'data=([^\r\n]+)').firstMatch(body!)!.group(1)!);
            if (plain.contains('"/cgi/login"')) {
              return (statusCode: 200, body: crypto.aesEncrypt(r'$.ret=0;'), headers: <String, String>{});
            }
            sent.add(plain);
            final oid = rows.keys.where((k) => plain.contains(k)).firstOrNull;
            return (
              statusCode: 200,
              body: crypto.aesEncrypt(jsonEncode({'errorcode': 0, 'data': rows[oid] ?? [{}]})),
              headers: <String, String>{},
            );
          },
        );

    test('reads the lock and accepts the same bands in another order', () async {
      final ctrl = tp();
      expect(await ctrl.getBandLock(), const BandLock(lteHex: '5', nrBands: [78], mode: '4G Preferred'));
      expect(await ctrl.applyBands(lteHex: '5', nrBands: [78]), isTrue);
    });

    test('a lock the router did not keep is an error', () async {
      await expectLater(
        tp().applyBands(lteHex: '4'),
        throwsA(isA<TpLinkActException>().having((e) => e.code, 'code', 'READBACK_MISMATCH')),
      );
    });

    test('reads SMS and deletes by the row the router gave', () async {
      final ctrl = tp();
      final m = (await ctrl.getSms()).single;
      expect((m.id, m.date, m.unread), ('4', '2026-12-22 18:05:00', true));
      await ctrl.deleteSms('4');
      expect(sent.last, contains('2,0,0,0,0,0'));
      await expectLater(ctrl.deleteSms('99'), throwsA(isA<TpLinkActException>()));
    });
  });
}
