/// Native Dart Huawei / Brovi HiLink Router Controller (H155-383 / H153-381).
library;

import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:xml/xml.dart';

import '../core/constants.dart';
import '../core/lan_http_client.dart';
import 'router_models.dart';

typedef HuaweiTransport = Future<({int statusCode, String body, Map<String, String> headers})> Function(
  String method,
  Uri uri,
  Map<String, String> headers,
  String? body,
);

class HuaweiApiException implements Exception {
  HuaweiApiException(this.message, {this.code = ''});
  final String message;
  final String code;
  @override
  String toString() => message;
}

class HuaweiController implements RouterController {
  HuaweiController({
    required String ip,
    required this.password,
    this.username = 'admin',
    HuaweiTransport? transport,
    LanHttpClient? httpClient,
  })  : ip = ip.trim().replaceAll(RegExp(r'^https?://'), '').replaceAll('/', ''),
        _ownedClient = transport == null ? (httpClient ?? LanHttpClient(timeout: const Duration(seconds: 8))) : null {
    _transport = transport ?? _defaultTransport;
  }

  static const Set<String> sessionErrorCodes = {'125002', '125003'};
  static const Set<String> authRejectCodes = {'108006', '108007'};
  static const Map<int, String> lte12BandsDecode = {
    0: 'B1',
    2: 'B3',
    4: 'B5',
    6: 'B7',
    7: 'B8',
    19: 'B20',
    27: 'B28',
    37: 'B38',
    39: 'B40',
    40: 'B41',
    41: 'B42',
    42: 'B43',
  };

  final String ip;
  final String password;
  final String username;
  final LanHttpClient? _ownedClient;
  late final HuaweiTransport _transport;

  String _cookie = '';
  final List<String> _tokens = [];
  // Split GET/POST capability cache: prevents POST -1 from poisoning GET net/net-mode
  final Map<(String, String), String> _capabilityCache = {};

  @override
  RouterEngineType get engineType => RouterEngineType.huawei;

  @override
  RouterCapabilities get capabilities => RouterCapabilities(
        cellLock: _capabilityCache[('POST', 'net/cell-lock')] != 'permission_gated' &&
            _capabilityCache[('POST', 'net/cell-lock')] != 'unsupported',
        cellLockReason: 'Huawei/Brovi firmware may gate cell lock with 100003 or -1.',
        dmzUpnp: true,
        simPinWrite: true,
        nativeBandScan: false,
        neighbors: true,
        fullconeNat: false,
        wifi5ghz: false,
        iqosCheck: false,
        antennaModes: const ['auto', 'internal', 'external'],
      );

  String? getCapability(String method, String path) => _capabilityCache[(method.toUpperCase(), path)];

  Uri _uri(String path) => Uri.parse('http://$ip/api/$path');

  Future<({int statusCode, String body, Map<String, String> headers})> _defaultTransport(
    String method,
    Uri uri,
    Map<String, String> headers,
    String? body,
  ) async {
    final c = _ownedClient!;
    if (method == 'GET') return c.get(uri, headers: headers);
    return c.postJson(uri, body ?? '', headers: {
      ...headers,
      'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    });
  }

  void _captureHeaders(Map<String, String> headers) {
    final clean = headers['set-cookie-clean'];
    if (clean != null && clean.isNotEmpty) {
      _cookie = clean;
    } else {
      final sc = headers['set-cookie'];
      if (sc != null && sc.isNotEmpty) {
        final parts = sc.split(',').map((s) => s.split(';').first.trim()).where((s) => s.contains('='));
        if (parts.isNotEmpty) _cookie = parts.join('; ');
      }
    }
    final tok1 = headers['__requestverificationtokenone'];
    final tok2 = headers['__requestverificationtokentwo'];
    final tokSingle = headers['__requestverificationtoken'];
    if (tok1 != null && tok1.isNotEmpty) _tokens.add(tok1);
    if (tok2 != null && tok2.isNotEmpty) _tokens.add(tok2);
    if ((tok1 == null && tok2 == null) && tokSingle != null && tokSingle.isNotEmpty) {
      _tokens.add(tokSingle);
    }
  }

  Map<String, String> _headers({bool withToken = false}) => {
        if (_cookie.isNotEmpty) 'Cookie': _cookie,
        if (withToken && _tokens.isNotEmpty) '__RequestVerificationToken': _tokens.removeAt(0),
      };

  static Map<String, String> parseFlatXml(String xmlBody) {
    final doc = XmlDocument.parse(xmlBody);
    final out = <String, String>{};
    for (final el in doc.rootElement.childElements) {
      out[el.name.local] = el.innerText.trim();
    }
    return out;
  }

  static String? extractErrorCode(String xmlBody) {
    try {
      final doc = XmlDocument.parse(xmlBody);
      if (doc.rootElement.name.local == 'error') {
        return doc.rootElement.getElement('code')?.innerText.trim() ?? '';
      }
    } catch (_) {}
    return null;
  }

  /// Pure Dart PBKDF2-HMAC-SHA256 for Huawei SCRAM-SHA256 login.
  static Uint8List pbkdf2HmacSha256(String secret, Uint8List salt, int iterations) {
    final hmac = Hmac(sha256, utf8.encode(secret));
    final block = Uint8List(salt.length + 4)..setAll(0, salt);
    block[salt.length + 3] = 1;
    var u = Uint8List.fromList(hmac.convert(block).bytes);
    final out = Uint8List.fromList(u);
    for (var i = 1; i < iterations; i++) {
      u = Uint8List.fromList(hmac.convert(u).bytes);
      for (var j = 0; j < out.length; j++) {
        out[j] ^= u[j];
      }
    }
    return out;
  }

  @override
  Future<void> connect() async {
    final tokResp = await _transport('GET', _uri('webserver/SesTokInfo'), const {}, null);
    _captureHeaders(tokResp.headers);
    final sesMap = parseFlatXml(tokResp.body);
    if ((sesMap['SesInfo'] ?? '').isNotEmpty) _cookie = sesMap['SesInfo']!;
    if ((sesMap['TokInfo'] ?? '').isNotEmpty) _tokens.add(sesMap['TokInfo']!);

    final rng = Random.secure();
    final nonce = List.generate(32, (_) => rng.nextInt(16).toRadixString(16)).join();
    final challengeBody =
        '<request><username>$username</username><firstnonce>$nonce</firstnonce><mode>1</mode></request>';
    final chResp = await _transport('POST', _uri('user/challenge_login'), _headers(withToken: true), challengeBody);
    _captureHeaders(chResp.headers);
    final chErr = extractErrorCode(chResp.body);
    if (chErr != null) {
      if (authRejectCodes.contains(chErr)) {
        throw HuaweiApiException('Huawei credentials rejected ($chErr)', code: chErr);
      }
      throw HuaweiApiException('Huawei challenge_login error $chErr', code: chErr);
    }

    final chXml = parseFlatXml(chResp.body);
    final saltHex = chXml['salt'] ?? '';
    final iter = int.tryParse(chXml['iterations'] ?? '100') ?? 100;
    final serverNonce = chXml['servernonce'] ?? '';
    final saltBytes = Uint8List.fromList([
      for (var i = 0; i + 1 < saltHex.length; i += 2) int.parse(saltHex.substring(i, i + 2), radix: 16),
    ]);
    final salted = pbkdf2HmacSha256(password, saltBytes, iter);
    final clientKey = Hmac(sha256, salted).convert(utf8.encode('Client Key')).bytes;
    final storedKey = sha256.convert(clientKey).bytes;
    final authMsg = '$nonce,$serverNonce,$serverNonce';
    final sig = Hmac(sha256, storedKey).convert(utf8.encode(authMsg)).bytes;
    final proof = Uint8List(clientKey.length);
    for (var i = 0; i < proof.length; i++) {
      proof[i] = clientKey[i] ^ sig[i];
    }
    final proofHex = proof.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
    final authBody =
        '<request><clientproof>$proofHex</clientproof><finalnonce>$serverNonce</finalnonce></request>';
    final authResp = await _transport('POST', _uri('user/authentication_login'), _headers(withToken: true), authBody);
    _captureHeaders(authResp.headers);
    final authErr = extractErrorCode(authResp.body);
    if (authErr != null) {
      throw HuaweiApiException('Huawei authentication_login failed ($authErr)', code: authErr);
    }
  }

  Future<String> _request(String method, String path, {String? body, int retries = 1}) async {
    final key = (method.toUpperCase(), path);
    final cached = _capabilityCache[key];
    if (cached == 'permission_gated' || cached == 'unsupported') {
      throw HuaweiApiException('$path is $cached (cached)', code: cached!);
    }

    final resp = await _transport(method, _uri(path), _headers(withToken: method == 'POST'), body);
    _captureHeaders(resp.headers);
    final err = extractErrorCode(resp.body);
    if (err != null) {
      if (err == '100003') {
        _capabilityCache[key] = 'permission_gated';
        throw HuaweiApiException('$path permission gated (100003)', code: '100003');
      }
      if (err == '-1') {
        _capabilityCache[key] = 'unsupported';
        throw HuaweiApiException('$path unsupported (-1)', code: '-1');
      }
      if (sessionErrorCodes.contains(err) && retries > 0) {
        await connect();
        return _request(method, path, body: body, retries: retries - 1);
      }
      throw HuaweiApiException('$path failed ($err)', code: err);
    }
    return resp.body;
  }

  static List<String> decode7A0080800D5() => lte12BandsDecode.values.toList(growable: false);

  @override
  Future<UnifiedSignal> getSignal() async {
    final sigXml = await _request('GET', 'device/signal');
    final sig = parseFlatXml(sigXml);

    var endcActive = false;
    try {
      final mon = parseFlatXml(await _request('GET', 'monitoring/status'));
      endcActive = mon['EndcStatus'] == '1';
    } catch (_) {}

    final nrScells = <CarrierCell>[];
    try {
      final secDoc = XmlDocument.parse(await _request('GET', 'device/seccellinfo'));
      for (final node in secDoc.findAllElements('nrseccell_list').expand((e) => e.childElements)) {
        final b = node.getElement('band')?.innerText.trim() ?? '';
        if (b.isNotEmpty) {
          nrScells.add(CarrierCell(
            bandLabel: b.startsWith('N') || b.startsWith('n') ? 'n${b.substring(1)}' : 'n$b',
            dlBwMhz: int.tryParse(node.getElement('nrdlbandwidth')?.innerText.trim() ?? ''),
            pci: node.getElement('pci')?.innerText.trim(),
            rsrp: node.getElement('nrrsrp')?.innerText.trim(),
            rsrq: node.getElement('nrrsrq')?.innerText.trim(),
            sinr: node.getElement('nrsinr')?.innerText.trim(),
          ));
        }
      }
    } catch (_) {}

    // Extract primary LTE band from bandInfo (avoid corrupting composite band string)
    final bandInfo = sig['bandInfo'] ?? '';
    final bandDisplay = (sig['band'] ?? '').isNotEmpty ? sig['band']! : (bandInfo.isNotEmpty ? bandInfo : 'Auto');
    final hasNr = (sig['nrrsrp'] ?? '').isNotEmpty || endcActive;

    return UnifiedSignal(
      bandDisplay: bandDisplay,
      rsrp4g: sig['rsrp'] ?? '--',
      rsrq4g: sig['rsrq'] ?? '--',
      sinr4g: sig['sinr'] ?? '--',
      rsrp5g: sig['nrrsrp'] ?? '--',
      rsrq5g: sig['nrrsrq'] ?? '--',
      sinr5g: sig['nrsinr'] ?? '--',
      isEndc: endcActive || (bandInfo.isNotEmpty && hasNr),
      techBadge: (endcActive || hasNr) ? '5G EN-DC' : '4G LTE',
      cellId: sig['cell_id'] ?? '--',
      pci: sig['pci'] ?? '--',
      earfcn: sig['earfcn'] ?? '--',
      ltePcell: bandInfo.isNotEmpty ? CarrierCell(bandLabel: bandInfo, rsrp: sig['rsrp'], rsrq: sig['rsrq'], sinr: sig['sinr']) : null,
      nrPcell: hasNr
          ? CarrierCell(
              bandLabel: 'NR',
              rsrp: sig['nrrsrp'],
              rsrq: sig['nrrsrq'],
              sinr: sig['nrsinr'],
              ri: sig['nrrank'],
              cqi: sig['nrcqi0'],
            )
          : null,
      nrScells: nrScells,
    );
  }

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    final curXml = await _request('GET', 'net/net-mode');
    final cur = parseFlatXml(curXml);
    final hasNrBandTag = cur.containsKey('NRBand');
    if (nrBands.isNotEmpty && !hasNrBandTag) {
      throw HuaweiApiException('NRBand is absent on this firmware; 5G NR band lock is unsupported.', code: 'NRBAND_ABSENT');
    }
    final nrXml = hasNrBandTag ? '<NRBand>${cur['NRBand']}</NRBand>' : '';
    final payload = '<request><NetworkMode>$mode</NetworkMode><NetworkBand>3FFFFFFF</NetworkBand>'
        '<LTEBand>$lteHex</LTEBand>$nrXml</request>';
    await _request('POST', 'net/net-mode', body: payload);
    return true;
  }

  @override
  Future<bool> reattachWan() async {
    await _request('POST', 'dialup/mobile-dataswitch', body: '<request><dataswitch>0</dataswitch></request>');
    await Future<void>.delayed(const Duration(seconds: 1));
    await _request('POST', 'dialup/mobile-dataswitch', body: '<request><dataswitch>1</dataswitch></request>');
    return true;
  }

  @override
  Future<void> close() async {
    try {
      await _transport('POST', _uri('user/logout'), _headers(withToken: true), '<request><Logout>1</Logout></request>');
    } catch (_) {}
    _ownedClient?.close(force: true);
  }
}
