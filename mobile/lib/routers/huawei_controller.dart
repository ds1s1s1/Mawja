/// Native Dart Huawei / Brovi HiLink Router Controller (H155-383 / H153-381 / H138-380).
library;

import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart' show listEquals, setEquals;
import 'package:xml/xml.dart';

import '../core/constants.dart';
import '../core/lan_http_client.dart';
import 'router_models.dart';
import 'tplink_ex_crypto.dart' show bandsToHex, hexToBandNumbers;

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
    this.autoHex = '7fffffffffffffff',
    this.netBand = '3fffffff',
    this.pollInterval = const Duration(seconds: 1),
    HuaweiTransport? transport,
    LanHttpClient? httpClient,
  })  : ip = ip.trim().replaceAll(RegExp(r'^https?://'), '').replaceAll('/', ''),
        _ownedClient = transport == null ? (httpClient ?? LanHttpClient(timeout: const Duration(seconds: 8))) : null {
    _transport = transport ?? _defaultTransport;
  }

  static const Set<String> sessionErrorCodes = {'125002', '125003'};
  static const Set<String> authRejectCodes = {'108001', '108002', '108006', '108007', '115002'};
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
  static const List<int> allNrBands = [1, 2, 3, 5, 7, 8, 12, 20, 25, 28, 38, 40, 41, 66, 71, 75, 77, 78, 79];
  static const List<String> _lockSides = ['lte_info', 'nr_info'];

  /// 3GPP TS 36.101 table 5.7.3-1: LTE band, first and last downlink EARFCN.
  static const List<(int, int, int)> _lteEarfcns = [
    (1, 0, 599), (2, 600, 1199), (3, 1200, 1949), (4, 1950, 2399), (5, 2400, 2649), (7, 2750, 3449), (8, 3450, 3799), //
    (12, 5010, 5179), (13, 5180, 5279), (17, 5730, 5849), (18, 5850, 5999), (19, 6000, 6149), (20, 6150, 6449), //
    (25, 8040, 8689), (26, 8690, 9039), (28, 9210, 9659), (32, 9920, 10359), (34, 36200, 36349), (38, 37750, 38249), //
    (39, 38250, 38649), (40, 38650, 39649), (41, 39650, 41589), (42, 41590, 43589), (43, 43590, 45589), //
    (66, 66436, 67335), (71, 68586, 68935), //
  ];
  static const List<String> _cellLockPaths = ['net/lock-freq', 'ntwk/celllock', 'net/cell-lock'];

  final String ip;
  final String password;
  final String username;

  /// Masks that mean "every band" on this model, sent when the user picks auto.
  final String autoHex;
  final String netBand;
  final Duration pollInterval;
  final LanHttpClient? _ownedClient;
  late final HuaweiTransport _transport;

  String _cookie = '';
  final List<String> _tokens = [];
  // Last 5G lock, for firmwares that take one but do not let it be read
  List<int> _nrSent = const [];
  BigInt? _lteSupported;
  // Split GET/POST capability cache: prevents POST -1 from poisoning GET net/net-mode
  final Map<(String, String), String> _capabilityCache = {};

  @override
  RouterEngineType get engineType => RouterEngineType.huawei;

  @override
  RouterCapabilities get capabilities => RouterCapabilities(
        cellLock: !_cellLockPaths.every((p) => {'permission_gated', 'unsupported'}.contains(getCapability('POST', p))),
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

  void _captureCookie(Map<String, String> headers) {
    final clean = headers['set-cookie-clean'];
    if (clean != null && clean.isNotEmpty) {
      _cookie = clean;
      return;
    }
    final sc = headers['set-cookie'];
    if (sc == null || sc.isEmpty) return;
    final parts = sc.split(',').map((s) => s.split(';').first.trim()).where((s) => s.contains('='));
    if (parts.isNotEmpty) _cookie = parts.join('; ');
  }

  Future<String> _get(Uri uri) async {
    final resp = await _transport('GET', uri, {if (_cookie.isNotEmpty) 'Cookie': _cookie}, null);
    _captureCookie(resp.headers);
    return resp.body;
  }

  /// One POST with the CSRF token rules of the web UI: a queued token is used once,
  /// the last one is kept until the router hands out a new one.
  Future<String> _post(String path, String requestXml, {bool refreshTokens = false}) async {
    final token = _tokens.isEmpty ? null : _tokens.first;
    if (_tokens.length > 1) _tokens.removeAt(0);
    final resp = await _transport(
      'POST',
      _uri(path),
      {
        if (_cookie.isNotEmpty) 'Cookie': _cookie,
        '__RequestVerificationToken': ?token,
      },
      '<?xml version="1.0" encoding="UTF-8"?><request>$requestXml</request>',
    );
    _captureCookie(resp.headers);
    final h = resp.headers;
    final fresh = [
      for (final t in [
        h['__requestverificationtokenone'] ?? h['__requestverificationtoken'],
        h['__requestverificationtokentwo'],
      ])
        if (t != null && t.isNotEmpty) t,
    ];
    if (refreshTokens) _tokens.clear();
    if (fresh.isNotEmpty) {
      _tokens
        ..remove(token)
        ..addAll(fresh);
    }
    return resp.body;
  }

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

  static Map<String, String> _tryFlatXml(String body) {
    try {
      return extractErrorCode(body) == null ? parseFlatXml(body) : const {};
    } catch (_) {
      return const {};
    }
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

  /// Client proof for the firmware's SCRAM login. HMAC key and message are swapped compared
  /// to RFC 5802; the RFC order is rejected with 108006.
  static String scramClientProof({
    required String password,
    required String saltHex,
    required int iterations,
    required String clientNonce,
    required String serverNonce,
  }) {
    final salt = Uint8List.fromList([
      for (var i = 0; i + 1 < saltHex.length; i += 2) int.parse(saltHex.substring(i, i + 2), radix: 16),
    ]);
    final salted = pbkdf2HmacSha256(password, salt, iterations);
    final clientKey = Hmac(sha256, utf8.encode('Client Key')).convert(salted).bytes;
    final storedKey = sha256.convert(clientKey).bytes;
    final sig = Hmac(sha256, utf8.encode('$clientNonce,$serverNonce,$serverNonce')).convert(storedKey).bytes;
    return [
      for (var i = 0; i < clientKey.length; i++) (clientKey[i] ^ sig[i]).toRadixString(16).padLeft(2, '0'),
    ].join();
  }

  /// `Password` value of the older `user/login` call for password_type 4.
  static String legacyPasswordHash(String username, String password, String token) {
    String h(String s) => base64Encode(utf8.encode(sha256.convert(utf8.encode(s)).toString()));
    return h('$username${h(password)}$token');
  }

  Future<void> _loadTokens() async {
    _tokens.clear();
    final home = await _get(Uri.parse('http://$ip/'));
    _tokens.addAll(RegExp(r'name="csrf_token"\s+content="(\S+?)"').allMatches(home).map((m) => m.group(1)!));
    if (_tokens.isNotEmpty) return;
    final direct = _tryFlatXml(await _get(_uri('webserver/token')))['token'] ?? '';
    if (direct.isNotEmpty) {
      _tokens.add(direct);
      return;
    }
    final ses = _tryFlatXml(await _get(_uri('webserver/SesTokInfo')));
    if ((ses['SesInfo'] ?? '').isNotEmpty) _cookie = ses['SesInfo']!;
    if ((ses['TokInfo'] ?? '').isNotEmpty) _tokens.add(ses['TokInfo']!);
  }

  void _checkLogin(String step, String body) {
    final err = extractErrorCode(body);
    if (err == null) return;
    throw HuaweiApiException(
      authRejectCodes.contains(err) ? 'Huawei credentials rejected ($err)' : 'Huawei $step error $err',
      code: err,
    );
  }

  final _latch = LoginLatch();

  @override
  Future<void> connect() =>
      _latch.run(_login, isRefusal: (e) => e is HuaweiApiException && authRejectCodes.contains(e.code));

  Future<void> _login() async {
    _cookie = '';
    await _loadTokens();
    final stateLogin = _tryFlatXml(await _get(_uri('user/state-login')));
    final passwordType = stateLogin['password_type'] ?? '4';
    if (passwordType == '4' && await _loginScram()) return;

    if (_tokens.isEmpty) await _loadTokens();
    final value = passwordType == '4'
        ? legacyPasswordHash(username, password, _tokens.firstOrNull ?? '')
        : base64Encode(utf8.encode(password));
    _checkLogin(
      'user/login',
      await _post(
        'user/login',
        '<Username>$username</Username><Password>$value</Password><password_type>$passwordType</password_type>',
        refreshTokens: true,
      ),
    );
  }

  /// Returns false when the firmware has no challenge login, so the older call can be used.
  Future<bool> _loginScram() async {
    final rng = Random.secure();
    final nonce = List.generate(64, (_) => rng.nextInt(16).toRadixString(16)).join();
    final challenge = await _post(
      'user/challenge_login',
      '<username>$username</username><firstnonce>$nonce</firstnonce><mode>1</mode>',
      refreshTokens: true,
    );
    final err = extractErrorCode(challenge);
    if (err == '100002' || err == '100003') return false;
    _checkLogin('challenge_login', challenge);
    final ch = _tryFlatXml(challenge);
    final serverNonce = ch['servernonce'] ?? '';
    if ((ch['salt'] ?? '').isEmpty || serverNonce.isEmpty) return false;

    final proof = scramClientProof(
      password: password,
      saltHex: ch['salt']!,
      iterations: int.tryParse(ch['iterations'] ?? '') ?? 100,
      clientNonce: nonce,
      serverNonce: serverNonce,
    );
    _checkLogin(
      'authentication_login',
      await _post(
        'user/authentication_login',
        '<clientproof>$proof</clientproof><finalnonce>$serverNonce</finalnonce>',
        refreshTokens: true,
      ),
    );
    return true;
  }

  Future<String> _request(String method, String path, {String body = '', int retries = 1}) async {
    final key = (method, path);
    // Only reads are skipped from cache: a write can fail for one band set and work for the next.
    final cached = _capabilityCache[key];
    if (method == 'GET' && (cached == 'permission_gated' || cached == 'unsupported')) {
      throw HuaweiApiException('$path is $cached (cached)', code: cached!);
    }

    final resp = method == 'GET' ? await _get(_uri(path)) : await _post(path, body);
    final err = extractErrorCode(resp);
    if (err == null) return resp;
    // 100003 means "not allowed" on a live session, but also "logged out" on a dead one.
    final expired = sessionErrorCodes.contains(err) ||
        (err == '100003' && (_tryFlatXml(await _get(_uri('user/state-login')))['State'] ?? '0') != '0');
    if (expired && retries > 0) {
      await connect();
      return _request(method, path, body: body, retries: retries - 1);
    }
    if (err == '100003') {
      _capabilityCache[key] = 'permission_gated';
      throw HuaweiApiException('$path permission gated (100003)', code: err);
    }
    if (err == '-1' || err == '100002') {
      _capabilityCache[key] = 'unsupported';
      throw HuaweiApiException('$path unsupported ($err)', code: err);
    }
    throw HuaweiApiException('$path failed ($err)', code: err);
  }

  /// Extra telemetry that some firmwares lack. API errors give an empty map; network errors pass through.
  Future<Map<String, String>> _optional(String path) async {
    try {
      return parseFlatXml(await _request('GET', path));
    } on HuaweiApiException {
      return const {};
    } on XmlException {
      return const {};
    }
  }

  static List<String> decode7A0080800D5() => lte12BandsDecode.values.toList(growable: false);

  static String? _clean(String? v) {
    final s = v?.trim() ?? '';
    return s.isEmpty || s == '--' || s.toLowerCase() == 'none' ? null : s;
  }

  static int? _bandwidthMhz(String? raw) {
    final n = double.tryParse(RegExp(r'\d+(\.\d+)?').stringMatch(raw ?? '') ?? '');
    if (n == null || n <= 0) return null;
    return (n >= 1000 ? n / 1000 : n).round(); // some firmwares report kHz
  }

  /// Records of device/seccellinfo: `arfcn,band,bandwidth,pci,rsrp,rsrq,rssi,sinr;`
  static List<CarrierCell> parseSecCells(String? raw, {required bool nr}) => [
        for (final record in (raw ?? '').split(';'))
          if (record.split(',').map((x) => x.trim()).toList() case final f when f.length >= 4)
            CarrierCell(
              bandLabel: '${nr ? 'n' : 'B'}${f[1].replaceAll(RegExp(r'\D'), '')}',
              arfcn: _clean(f[0]),
              dlBwMhz: _bandwidthMhz(f[2]),
              pci: _clean(f[3]),
              rsrp: f.length > 4 ? _clean(f[4]) : null,
              rsrq: f.length > 5 ? _clean(f[5]) : null,
              sinr: f.length > 7 ? _clean(f[7]) : null,
            ),
      ];

  static String _primaryLteBand(Map<String, String> sig) {
    final info = RegExp(r'B?(\d+)', caseSensitive: false).firstMatch(_clean(sig['bandInfo']) ?? '');
    if (info != null) return info.group(1)!;
    final band = _clean(sig['band']) ?? '';
    // e.g. 20MHz@9310(B28) + 100MHz@640704(N77), or just 3 / B3 on older firmware
    return RegExp(r'\(B(\d+)\)', caseSensitive: false).firstMatch(band)?.group(1) ??
        RegExp(r'^B?(\d+)$', caseSensitive: false).firstMatch(band)?.group(1) ??
        '';
  }

  @override
  Future<UnifiedSignal> getSignal() async {
    final sig = parseFlatXml(await _request('GET', 'device/signal'));
    final sec = await _optional('device/seccellinfo');
    final status = await _optional('monitoring/status');
    final traffic = await _optional('monitoring/traffic-statistics');

    final lteBand = _primaryLteBand(sig);
    final rsrp4 = _clean(sig['rsrp']);
    final ltePcell = lteBand.isEmpty && rsrp4 == null
        ? null
        : CarrierCell(
            bandLabel: lteBand.isEmpty ? 'LTE' : 'B$lteBand',
            dlBwMhz: _bandwidthMhz(sig['dlbandwidth']),
            pci: _clean(sig['pci']),
            rsrp: rsrp4,
            rsrq: _clean(sig['rsrq']),
            sinr: _clean(sig['sinr']),
          );
    final lteScells = parseSecCells(sec['lteseccell_list'], nr: false);

    final nrCells = parseSecCells(sec['nrseccell_list'], nr: true);
    CarrierCell? nrPcell;
    if (nrCells.isNotEmpty) {
      final main = nrCells.indexWhere((c) => c.arfcn != null && c.arfcn == _clean(sig['nrearfcn']));
      nrPcell = nrCells.removeAt(main < 0 ? 0 : main);
    } else if (_clean(sig['nrrsrp']) != null) {
      nrPcell = CarrierCell(
        bandLabel: 'NR',
        dlBwMhz: _bandwidthMhz(sig['nrdlbandwidth']),
        rsrp: _clean(sig['nrrsrp']),
        rsrq: _clean(sig['nrrsrq']),
        sinr: _clean(sig['nrsinr']),
        ri: _clean(sig['nrrank']),
        cqi: _clean(sig['nrcqi0']),
      );
    }

    final isEndc = status['EndcStatus'] == '1' || (ltePcell != null && nrPcell != null);
    final labels = {
      if (lteBand.isNotEmpty) 'B$lteBand',
      ...lteScells.map((c) => c.bandLabel),
      ?nrPcell?.bandLabel,
      ...nrCells.map((c) => c.bandLabel),
    };
    final earfcn = RegExp(r'DL\s*:\s*(\d+)', caseSensitive: false).firstMatch(sig['earfcn'] ?? '')?.group(1) ??
        RegExp(r'\d+').stringMatch(sig['earfcn'] ?? '');

    return UnifiedSignal(
      bandDisplay: labels.isEmpty ? 'Auto' : labels.join(' + '),
      rsrp4g: rsrp4 ?? '--',
      rsrq4g: _clean(sig['rsrq']) ?? '--',
      sinr4g: _clean(sig['sinr']) ?? '--',
      rsrp5g: nrPcell?.rsrp ?? _clean(sig['nrrsrp']) ?? '--',
      rsrq5g: nrPcell?.rsrq ?? _clean(sig['nrrsrq']) ?? '--',
      sinr5g: nrPcell?.sinr ?? _clean(sig['nrsinr']) ?? '--',
      isEndc: isEndc,
      techBadge: isEndc ? '5G EN-DC' : (nrPcell != null ? '5G NR' : (lteScells.isNotEmpty ? '4G+ CA' : '4G LTE')),
      cellId: _clean(sig['cell_id']) ?? '--',
      pci: _clean(sig['pci']) ?? nrPcell?.pci ?? '--',
      earfcn: earfcn ?? '--',
      rxBytesPerSec: int.tryParse(traffic['CurrentDownloadRate'] ?? '') ?? 0,
      txBytesPerSec: int.tryParse(traffic['CurrentUploadRate'] ?? '') ?? 0,
      ltePcell: ltePcell,
      lteScells: lteScells,
      nrPcell: nrPcell,
      nrScells: nrCells,
    );
  }

  static Iterable<XmlElement> _lockEntries(XmlElement? side) =>
      side?.getElement('freq_infos')?.findElements('freq_info') ?? const [];

  static int _number(XmlElement e, String name) =>
      int.tryParse((e.getElement(name)?.innerText ?? '').replaceAll(RegExp(r'\D'), '')) ?? 0;

  static String _lockMode(XmlElement? side) => side?.getElement('lock_mode')?.innerText.trim() ?? '';

  static List<int> _lockedBands(XmlElement? side) =>
      _lockMode(side) != '3' ? [] : (({for (final e in _lockEntries(side)) _number(e, 'band')}..remove(0)).toList()..sort());

  /// net/lock-freq is how the newer web UI locks 5G bands and cells, one half for 4G and one for 5G.
  /// lock_mode: 0 open, 1 frequency, 2 cell, 3 bands. Returns the halves this firmware offers;
  /// one that cannot be read is null.
  Future<Map<String, XmlElement?>> _readLockFreq() async {
    try {
      final root = XmlDocument.parse(await _request('GET', 'net/lock-freq')).rootElement;
      return {
        for (final side in _lockSides)
          side: ?root.getElement(side),
      };
    } on HuaweiApiException catch (e) {
      if ({'100003', 'permission_gated'}.contains(e.code)) {
        // The H168-383 refuses the read and takes the write
        final offered = ((await _optional('net/net-feature-switch'))['lock_freq_switch'] ?? '0') != '0';
        return offered ? {for (final side in _lockSides) side: null} : const {};
      }
      if ({'-1', '100002', '100005', 'unsupported'}.contains(e.code)) return const {};
      rethrow;
    }
  }

  /// [changes] holds the new entries of a half: bands, or one cell with freq and pci, or nothing to open it.
  Future<void> _writeLockFreq(
    Map<String, List<Map<String, int>>> changes,
    Map<String, XmlElement?> locks,
    String mode,
  ) async {
    final unused = const {'03': 'nr_info', '08': 'lte_info'}[mode];
    late HuaweiApiException error;
    // The H155 web UI lists the bands (77,78) in all_bands and the H168 one sends a hex mask
    for (final asMask in [false, true]) {
      final body = StringBuffer();
      final wanted = <String, (String, Set<String>)>{};
      for (final side in _lockSides) {
        final entries = changes[side];
        if (entries == null) {
          if (side != unused) body.write(locks[side]?.toXmlString() ?? '');
          continue;
        }
        final bands = [for (final e in entries) e['band']!];
        final lockMode = entries.isEmpty ? '0' : (entries.first.containsKey('pci') ? '2' : '3');
        final all = bands.isNotEmpty && asMask ? bandsToHex(bands).toLowerCase() : bands.join(',');
        wanted[side] = (lockMode, {for (final e in entries) '${e['band']}/${e['freq'] ?? 0}/${e['pci'] ?? 0}'});
        body
          ..write('<$side><lock_mode>$lockMode</lock_mode><freq_infos>')
          ..writeAll([
            for (final e in entries)
              '<freq_info>${e.entries.map((f) => '<${f.key}>${f.value}</${f.key}>').join()}</freq_info>',
          ])
          ..write('</freq_infos><all_bands>$all</all_bands></$side>');
      }
      try {
        await _request('POST', 'net/lock-freq', body: '$body');
      } on HuaweiApiException catch (e) {
        if (e.code == '100003' || authRejectCodes.contains(e.code)) rethrow;
        error = e;
        continue;
      }
      final now = await _readLockFreq();
      final kept = wanted.entries.every((w) {
        final side = now[w.key];
        if (side == null) return true;
        final (lockMode, entries) = w.value;
        final got = {for (final e in _lockEntries(side)) '${_number(e, 'band')}/${_number(e, 'freq')}/${_number(e, 'pci')}'};
        return _lockMode(side) == lockMode && (entries.isEmpty || setEquals(got, entries));
      });
      if (kept) return;
      error = HuaweiApiException('The router did not keep the new lock (net/lock-freq).', code: 'READBACK_MISMATCH');
    }
    throw error;
  }

  /// Newer firmwares answer -1 to a net-mode write without the option field that belongs to its mode.
  static String _modeOption(Map<String, String> net, String mode, {bool auto = false}) {
    if (mode == '03') return net.containsKey('LTEBandOption') ? '<LTEBandOption>0</LTEBandOption>' : '';
    if (!net.containsKey('networkOption')) return '';
    if (mode == '08') return '<networkOption>1</networkOption>';
    // 0 NSA, 1 SA only, 2 both. Keep the user's choice, unless "5G SA only" is what is being left.
    final current = net['networkOption']!.isEmpty ? '2' : net['networkOption']!;
    final leavingSa = auto || net['NetworkMode'] == '08';
    return '<networkOption>${current == '1' && leavingSa ? '2' : current}</networkOption>';
  }

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    final cur = parseFlatXml(await _request('GET', 'net/net-mode'));
    final hasNrBandTag = cur.containsKey('NRBand');
    final locks = hasNrBandTag ? const <String, XmlElement?>{} : await _readLockFreq();
    final lteAuto = lteHex.trim().toUpperCase() == 'AUTO';
    final lte = (lteAuto ? autoHex : lteHex).trim().replaceFirst(RegExp(r'^0x', caseSensitive: false), '').toUpperCase();

    // Never silently fake a 5G lock: older firmwares have no way to set one
    final wantsNr = nrBands.isNotEmpty && mode != '03';
    final nrSkipped = wantsNr && !hasNrBandTag && !locks.containsKey('nr_info');
    if (nrSkipped && lteAuto) {
      throw HuaweiApiException('This firmware has no 5G band lock (no NRBand, no net/lock-freq).', code: 'NRBAND_ABSENT');
    }
    final nr = wantsNr && !nrSkipped ? nrBands : const <int>[];

    final changes = <String, List<Map<String, int>>>{};
    var nrTag = '';
    if (hasNrBandTag) {
      // No 5G bands also has to clear an earlier 5G lock. The firmware's own "everything" value is not
      // documented, so name every known band, and leave a long list alone: that is not a lock.
      final locked = hexToBandNumbers(cur['NRBand']!).length <= 8;
      nrTag = '<NRBand>${nr.isNotEmpty ? bandsToHex(nr) : (locked ? bandsToHex(allNrBands) : cur['NRBand'])}</NRBand>';
    } else if (nr.isNotEmpty) {
      changes['nr_info'] = [for (final b in nr) {'band': b}];
    } else if (_lockedBands(locks['nr_info']).isNotEmpty || (locks.containsKey('nr_info') && _nrSent.isNotEmpty)) {
      changes['nr_info'] = [];
    }

    final curNetBand = cur['NetworkBand'] ?? '';
    final netBandTag = '<NetworkBand>${curNetBand.isEmpty ? netBand : curNetBand}</NetworkBand>';
    final option = _modeOption(cur, mode, auto: lteAuto);
    final supported = lteAuto ? await _supportedLte() : BigInt.zero;
    final attempts = {
      '<LTEBand>$lte</LTEBand>$nrTag$option',
      '<LTEBand>$lte</LTEBand>$nrTag',
      if (supported > BigInt.zero) '<LTEBand>${supported.toRadixString(16).toUpperCase()}</LTEBand>$nrTag$option',
    }.toList();
    var lteByNetMode = true;
    for (final (i, attempt) in attempts.indexed) {
      try {
        await _request('POST', 'net/net-mode', body: '<NetworkMode>$mode</NetworkMode>$netBandTag$attempt');
        break;
      } on HuaweiApiException catch (e) {
        if (e.code != '-1' && e.code != '100002') rethrow;
        if (i + 1 < attempts.length) continue;
        // The 4.x web UI only sets the mode here and locks 4G bands through net/lock-freq too
        if (!locks.containsKey('lte_info')) rethrow;
        lteByNetMode = false;
      }
    }

    if (!lteByNetMode) {
      if (parseFlatXml(await _request('GET', 'net/net-mode'))['NetworkMode'] != mode) {
        await _request('POST', 'net/net-mode', body: '<NetworkMode>$mode</NetworkMode>$option');
      }
      final bands = lteAuto ? const <int>[] : hexToBandNumbers(lte);
      if (bands.isNotEmpty || locks['lte_info'] == null || _lockedBands(locks['lte_info']).isNotEmpty) {
        changes['lte_info'] = [for (final b in bands) {'band': b}];
      }
    } else if (_lockedBands(locks['lte_info']).isNotEmpty) {
      changes['lte_info'] = []; // a band lock left there would narrow the one just set
    }
    if (changes.isNotEmpty) {
      try {
        await _writeLockFreq(changes, locks, mode);
      } on HuaweiApiException {
        // Half a lock is worse than none
        if (lteByNetMode) {
          final old = cur['NetworkMode'] ?? '00';
          try {
            await _request(
              'POST',
              'net/net-mode',
              body: '<NetworkMode>$old</NetworkMode>$netBandTag<LTEBand>${cur['LTEBand']}</LTEBand>${_modeOption(cur, old)}',
            );
          } on HuaweiApiException catch (_) {}
        }
        rethrow;
      }
    }
    if (!hasNrBandTag) _nrSent = locks.containsKey('nr_info') && locks['nr_info'] == null ? nr : const [];

    // Some firmwares answer OK and keep the old value. For auto they may report only the bands they have.
    final now = await getBandLock();
    if (now == null || now.mode != mode || (!lteAuto && !now.isAuto && !listEquals(now.lteBands, hexToBandNumbers(lte)))) {
      throw HuaweiApiException('The router did not keep the new bands (it reports $now).', code: 'READBACK_MISMATCH');
    }
    return !nrSkipped;
  }

  /// Every LTE band the router says it has, or zero.
  Future<BigInt> _supportedLte() async {
    if (_lteSupported case final known?) return known;
    var mask = BigInt.zero;
    try {
      final list = XmlDocument.parse(await _request('GET', 'net/net-mode-list'));
      for (final e in list.findAllElements('Value')) {
        final value = BigInt.tryParse(e.innerText.trim(), radix: 16);
        // A wider one is the "All bands" entry, not what the radio has
        if (e.parentElement?.name.local == 'LTEBand' && value != null && hexToBandNumbers(e.innerText).length <= 40) mask |= value;
      }
    } on HuaweiApiException catch (_) {
    } on XmlException catch (_) {}
    return _lteSupported = mask;
  }

  Future<bool> _isAllLte(String lteHex) async {
    final value = BigInt.tryParse(lteHex, radix: 16);
    if (value == null || value == BigInt.tryParse(autoHex, radix: 16) || lteHex.toUpperCase() == '7FFFFFFFFFFFFFFF') return true;
    final supported = await _supportedLte();
    return supported > BigInt.zero && value & supported == supported;
  }

  @override
  Future<BandLock?> getBandLock() async {
    final cur = parseFlatXml(await _request('GET', 'net/net-mode'));
    if ((cur['LTEBand'] ?? '').isEmpty) return null;
    final locks = cur.containsKey('NRBand') ? const <String, XmlElement?>{} : await _readLockFreq();
    final lteBands = _lockedBands(locks['lte_info']);
    final lte = lteBands.isEmpty ? cur['LTEBand']! : bandsToHex(lteBands);
    final nr = hexToBandNumbers(cur['NRBand'] ?? '');
    return BandLock(
      lteHex: await _isAllLte(lte) ? 'AUTO' : lte,
      nrBands: cur.containsKey('NRBand')
          ? (nr.length <= 8 ? nr : const []) // a long list is "everything allowed", not a lock
          : (locks['nr_info'] == null ? _nrSent : _lockedBands(locks['nr_info'])),
      mode: cur['NetworkMode'] ?? '00',
    );
  }

  @override
  Future<bool> isAttached() async =>
      parseFlatXml(await _request('GET', 'monitoring/status'))['ConnectionStatus'] == '901';

  @override
  Future<bool> reattachWan() async {
    await toggleMobileData(
      set: (on) => _request('POST', 'dialup/mobile-dataswitch', body: '<dataswitch>${on ? 1 : 0}</dataswitch>'),
      waitForDrop: () => pollUntil(
        () async => !await isAttached(),
        timeout: pollInterval * 10,
        interval: pollInterval,
      ),
      retryDelay: pollInterval * 2,
    );
    return pollUntil(isAttached, timeout: pollInterval * 30, interval: pollInterval);
  }

  /// A 5G frequency can belong to several bands (n77 and n78), so take the band of the cell the router sees on it.
  Future<int> _servingNrBand(int arfcn) async {
    final sig = await getSignal();
    for (final c in [?sig.nrPcell, ...sig.nrScells]) {
      final band = int.tryParse(c.bandLabel.replaceAll(RegExp(r'\D'), ''));
      if (band != null && c.arfcn == '$arfcn') return band;
    }
    throw HuaweiApiException('The router does not see a cell on frequency $arfcn now.');
  }

  /// Endpoint names differ between firmwares; the first one that accepts wins.
  @override
  Future<void> lockCell({required String pci, required String earfcn, bool enable = true}) async {
    final locks = await _readLockFreq();
    if (locks.isNotEmpty) {
      final changes = <String, List<Map<String, int>>>{};
      if (enable) {
        final freq = int.parse(earfcn);
        final lteBand = _lteEarfcns.where((b) => freq >= b.$2 && freq <= b.$3).firstOrNull?.$1;
        final side = lteBand == null ? 'nr_info' : 'lte_info';
        if (!locks.containsKey(side)) throw HuaweiApiException('net/lock-freq has no $side on this firmware.', code: '-1');
        changes[side] = [
          {'band': lteBand ?? await _servingNrBand(freq), 'freq': freq, 'pci': int.parse(pci)},
        ];
      } else {
        for (final MapEntry(key: side, value: now) in locks.entries) {
          if (now == null || const {'1', '2'}.contains(_lockMode(now))) changes[side] = [];
        }
      }
      if (changes.isEmpty) return;
      return _writeLockFreq(changes, locks, parseFlatXml(await _request('GET', 'net/net-mode'))['NetworkMode'] ?? '00');
    }

    final on = enable ? '1' : '0';
    final p = enable ? pci : '0';
    final e = enable ? earfcn : '0';
    final bodies = [
      '<FreqLock>$on</FreqLock><Earfcn>$e</Earfcn><Pci>$p</Pci>',
      '<enable>$on</enable><pci>$p</pci><earfcn>$e</earfcn><cellRAT>7</cellRAT>',
      '<pci>$p</pci><earfcn>$e</earfcn><enable>$on</enable>',
    ];
    await _firstAccepted({for (final (i, path) in _cellLockPaths.indexed) path: bodies[i]});
  }

  @override
  Future<void> setAntennaMode(String mode) async {
    final v = switch (mode) {
      'internal' => 0,
      'external' => 1,
      'auto' => 3,
      _ => throw ArgumentError('Unknown antenna mode: $mode'),
    };
    await _firstAccepted({
      'device/antenna_set_type': '<antennasettype>$v</antennasettype>',
      'device/antenna_type': '<antennatype>$v</antennatype>',
    });
  }

  Future<void> _firstAccepted(Map<String, String> attempts) async {
    final errors = <String>[];
    for (final MapEntry(key: path, value: body) in attempts.entries) {
      try {
        await _request('POST', path, body: body);
        return;
      } on HuaweiApiException catch (e) {
        errors.add(e.message);
      }
    }
    throw HuaweiApiException('Not available on this firmware: ${errors.join(', ')}');
  }

  @override
  Future<List<SmsMessage>> getSms() async {
    // The B525 rejects these fields in any other order.
    final body = await _request(
      'POST',
      'sms/sms-list',
      body: '<PageIndex>1</PageIndex><ReadCount>50</ReadCount><BoxType>1</BoxType>'
          '<SortType>0</SortType><Ascending>0</Ascending><UnreadPreferred>0</UnreadPreferred>',
    );
    String field(XmlElement m, String name) => m.getElement(name)?.innerText.trim() ?? '';
    return [
      for (final m in XmlDocument.parse(body).findAllElements('Message'))
        SmsMessage(
          id: field(m, 'Index'),
          phone: field(m, 'Phone'),
          date: field(m, 'Date'),
          content: field(m, 'Content'),
          unread: field(m, 'Smstat') == '0',
        ),
    ];
  }

  @override
  Future<void> deleteSms(String id) => _request('POST', 'sms/delete-sms', body: '<Index>$id</Index>');

  @override
  Future<void> close() async {
    try {
      await _post('user/logout', '<Logout>1</Logout>');
    } catch (_) {}
    _ownedClient?.close(force: true);
  }
}
