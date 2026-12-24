/// Native Dart TP-Link Archer NX600 / NX200 (`TPLinkEXClient` exact wire protocol) Controller.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';

import '../core/constants.dart';
import '../core/lan_http_client.dart';
import 'router_models.dart';
import 'tplink_ex_crypto.dart';

typedef TpLinkTransport = Future<({int statusCode, String body, Map<String, String> headers})> Function(
  String method,
  Uri uri,
  Map<String, String> headers,
  String? body,
);

class TpLinkAuthException implements Exception {
  TpLinkAuthException(this.message, {this.code = ''});
  final String message;
  final String code;
  @override
  String toString() => message;
}

class TpLinkActException implements Exception {
  TpLinkActException(this.message, {this.code = '', this.oid = ''});
  final String message;
  final String code;
  final String oid;
  @override
  String toString() => message;
}

class TpLinkSessionExpiredException implements Exception {
  TpLinkSessionExpiredException(this.message);
  final String message;
  @override
  String toString() => message;
}

class TpLinkController implements RouterController {
  TpLinkController({
    required String ip,
    required this.password,
    this.username = 'user',
    this.useHttps = true,
    TpLinkTransport? transport,
    LanHttpClient? httpClient,
    TpLinkExCrypto? crypto,
  })  : ip = ip.trim().replaceAll(RegExp(r'^https?://'), '').replaceAll('/', ''),
        _crypto = crypto ?? TpLinkExCrypto(),
        _ownedClient = transport == null ? (httpClient ?? LanHttpClient(timeout: const Duration(seconds: 12))) : null {
    _transport = transport ?? _defaultTransport;
  }

  static const String lteStack = '1,0,0,0,0,0';
  static const String listStack = '0,0,0,0,0,0';
  static const String pStack = '0,0,0,0,0,0';
  static const Set<String> connectedLinkStates = {'2', '4'};
  static const Set<String> disconnectedLinkStates = {'0', '1', '3'};
  static const Map<String, String> actErrorCodes = {
    '9003': 'INVALID_ARGUMENTS',
    '9005': 'INVALID_PARAMETER_NAME',
    '9006': 'INVALID_PARAMETER_TYPE',
    '9007': 'INVALID_PARAMETER_VALUE',
    '9804': 'CMM_OBJECT_NOT_SUPPORTED',
    '9805': 'CMM_INSTANCE_NOT_FOUND',
    '71233': 'AUTH_WRONG_CREDENTIALS',
    '71235': 'AUTH_LOCKED_OUT',
  };

  final String ip;
  final String password;
  final String username;
  final bool useHttps;
  final TpLinkExCrypto _crypto;
  final LanHttpClient? _ownedClient;
  late final TpLinkTransport _transport;

  String _scheme = 'https';
  String _cookie = '';
  String _token = '';
  String _hash = '';
  String _nnHex = '';
  String _eeHex = '';
  int _seq = 0;
  bool _authorized = false;
  Map<String, String> deviceInfo = {};

  @override
  RouterEngineType get engineType => RouterEngineType.tplink;

  @override
  RouterCapabilities get capabilities => const RouterCapabilities(
        cellLock: false,
        cellLockReason: 'Cell lock is disabled on TP-Link NX600/NX200 firmware (INCLUDE_LTE_CELL_LOCK=0).',
        dmzUpnp: false,
        dmzUpnpReason: 'DMZ/UPnP writes are guarded on TP-Link (use Full-Cone NAT instead).',
        simPinWrite: false,
        simPinReason: 'SIM PIN/PUK changes are read-only on TP-Link NX600.',
        nativeBandScan: true,
        neighbors: false,
        fullconeNat: true,
        wifi5ghz: true,
        iqosCheck: true,
        antennaModes: ['internal', 'external'],
      );

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = Uri.parse('$_scheme://$ip/$path');
    return query == null ? base : base.replace(queryParameters: {...base.queryParameters, ...query});
  }

  Future<({int statusCode, String body, Map<String, String> headers})> _defaultTransport(
    String method,
    Uri uri,
    Map<String, String> headers,
    String? body,
  ) async {
    final c = _ownedClient!;
    if (method == 'GET') return c.get(uri, headers: headers);
    return c.postJson(uri, body ?? '', headers: headers);
  }

  void _captureCookie(Map<String, String> headers) {
    final clean = headers['set-cookie-clean'];
    if (clean != null && clean.isNotEmpty) {
      _cookie = clean;
      return;
    }
    final raw = headers['set-cookie'];
    if (raw == null || raw.isEmpty) return;
    final parts = raw.split(',').map((s) => s.split(';').first.trim()).where((s) => s.contains('='));
    if (parts.isNotEmpty) _cookie = parts.join('; ');
  }

  Map<String, String> _baseHeaders() => {
        'Origin': '$_scheme://$ip',
        'Referer': '$_scheme://$ip/',
        'Content-Type': 'text/plain',
        if (_cookie.isNotEmpty) 'Cookie': _cookie,
        if (_token.isNotEmpty) 'TokenID': _token,
      };

  Future<void> _fetchRsaParams() async {
    final ts = DateTime.now().millisecondsSinceEpoch.toString();
    var resp = await _transport(
      'POST',
      _uri('cgi/getGDPRParm', {'_': ts}),
      {'Referer': '$_scheme://$ip/'},
      '',
    );
    if (resp.statusCode == 404) {
      resp = await _transport(
        'POST',
        _uri('cgi/getParm', {'_': ts}),
        {'Referer': '$_scheme://$ip/'},
        '',
      );
    }
    _captureCookie(resp.headers);

    final nnMatch = RegExp(r'var\s+nn\s*=\s*"([0-9a-fA-F]+)"').firstMatch(resp.body);
    final eeMatch = RegExp(r'var\s+ee\s*=\s*"([0-9a-fA-F]+)"').firstMatch(resp.body);
    final seqMatch = RegExp(r'var\s+seq\s*=\s*"(\d+)"').firstMatch(resp.body);
    if (nnMatch != null && eeMatch != null) {
      _nnHex = nnMatch.group(1)!;
      _eeHex = eeMatch.group(1)!;
      _seq = int.tryParse(seqMatch?.group(1) ?? '0') ?? 0;
      return;
    }

    // Fallback: JSON RSA params
    try {
      final start = resp.body.indexOf('{');
      final end = resp.body.lastIndexOf('}');
      if (start >= 0 && end > start) {
        final parsed = jsonDecode(resp.body.substring(start, end + 1)) as Map;
        if (parsed['nn'] != null && parsed['ee'] != null) {
          _nnHex = parsed['nn'].toString();
          _eeHex = parsed['ee'].toString();
          _seq = int.tryParse(parsed['seq']?.toString() ?? '0') ?? 0;
          return;
        }
      }
    } catch (_) {}

    throw TpLinkAuthException('Missing RSA parameters from cgi/getGDPRParm (HTTP ${resp.statusCode})');
  }

  static int? _parseRetVal(String body) {
    final jsMatch = RegExp(r'\$\.ret\s*=\s*(\d+)').firstMatch(body);
    if (jsMatch != null) return int.tryParse(jsMatch.group(1)!);
    final jsonMatch = RegExp(r'"ret"\s*:\s*"?(\d+)"?').firstMatch(body);
    if (jsonMatch != null) return int.tryParse(jsonMatch.group(1)!);
    return null;
  }

  Future<void> _authorizeWithCredentials(String uname) async {
    await _fetchRsaParams();
    _hash = md5.convert(utf8.encode('$uname$password')).toString();

    final loginJson = jsonEncode({
      'data': {
        'UserName': base64Encode(utf8.encode(uname)),
        'Passwd': base64Encode(utf8.encode(password)),
        'Action': '1',
        'stack': '0,0,0,0,0,0',
        'pstack': '0,0,0,0,0,0',
      },
      'operation': 'cgi',
      'oid': '/cgi/login',
    });

    final encryptedData = _crypto.aesEncrypt(loginJson);
    final signHex = _crypto.buildSignature(
      seqPlusLen: _seq + encryptedData.length,
      isLogin: true,
      hash: _hash,
      nnHex: _nnHex,
      eeHex: _eeHex,
    );
    final body = 'sign=$signHex\r\ndata=$encryptedData\r\n';

    final resp = await _transport('POST', _uri('cgi_gdpr?9'), _baseHeaders(), body);
    _captureCookie(resp.headers);

    var decoded = resp.body.trim();
    if (decoded.isNotEmpty && !decoded.contains(r'$.ret') && !decoded.startsWith('{')) {
      try {
        decoded = _crypto.aesDecrypt(decoded);
      } catch (_) {}
    }

    final ret = _parseRetVal(decoded);
    if (ret == 71233) {
      throw TpLinkAuthException('Wrong username or password (71233)', code: '71233');
    }
    if (ret == 71235) {
      throw TpLinkAuthException('Router login locked out temporarily (71235)', code: '71235');
    }
    if (ret != null && ret != 0) {
      throw TpLinkAuthException('TP-Link login rejected (code $ret)', code: '$ret');
    }
    if (resp.statusCode == 401 || resp.statusCode == 403 || decoded.contains('Login failed')) {
      throw TpLinkAuthException('TP-Link login failed (HTTP ${resp.statusCode})');
    }

    // Request TokenID from index HTML (`var token="..."`)
    final tokMatch = RegExp(r'var\s+token\s*=\s*"([^"]+)"').firstMatch(decoded);
    if (tokMatch != null) {
      _token = tokMatch.group(1)!;
    } else {
      final idxResp = await _transport(
        'GET',
        _uri('', {'_': DateTime.now().millisecondsSinceEpoch.toString()}),
        {
          'Referer': '$_scheme://$ip/',
          if (_cookie.isNotEmpty) 'Cookie': _cookie,
        },
        null,
      );
      _captureCookie(idxResp.headers);
      final htmlTok = RegExp(r'var\s+token\s*=\s*"([^"]+)"').firstMatch(idxResp.body);
      if (htmlTok != null) _token = htmlTok.group(1)!;
    }

    _authorized = true;
  }

  final _latch = LoginLatch();

  // Without a code it was not the password: the router was restarting or answered something else.
  @override
  Future<void> connect() =>
      _latch.run(_login, isRefusal: (e) => e is TpLinkAuthException && e.code.isNotEmpty);

  Future<void> _login() async {
    _cookie = '';
    _token = '';
    _authorized = false;
    final schemes = useHttps ? ['https', 'http'] : ['http', 'https'];
    final usernames = username == 'admin' ? ['admin', 'user'] : ['user', 'admin'];
    Object? lastErr;

    for (final scheme in schemes) {
      _scheme = scheme;
      for (final uname in usernames) {
        try {
          await _authorizeWithCredentials(uname);
          return;
        } on TpLinkAuthException catch (e) {
          if (e.code == '71235') rethrow;
          lastErr = e;
          // On 71233 (wrong user/pass), try alternate username ('admin'/'user') once on the same scheme, then stop
          if (e.code == '71233' && uname == usernames.last) {
            rethrow;
          }
        } catch (e) {
          if (lastErr is! TpLinkAuthException) {
            lastErr = e;
          }
          // Network/TLS error on https -> allow fallback to http scheme
          break;
        }
      }
    }
    throw TpLinkAuthException('Could not log in to TP-Link ($ip): $lastErr');
  }

  Future<T> _withSession<T>(Future<T> Function() fn) async {
    if (!_authorized) await connect();
    try {
      return await fn();
    } on TpLinkSessionExpiredException {
      _authorized = false;
      await connect();
      return await fn();
    } on SocketException {
      _authorized = false;
      await connect();
      return await fn();
    } on HttpException {
      _authorized = false;
      await connect();
      return await fn();
    }
  }

  /// Sends encrypted EX `cgi_gdpr?9` JSON action (`op`: `'go'` GET, `'so'` SET, `'gl'` GL).
  Future<List<Map<String, dynamic>>> _execAct(
    String op,
    String oid,
    String stack,
    List<String> attrs, {
    bool requireData = true,
  }) async {
    final attrsStr = attrs.join(', ');
    final tpData =
        '{"data":{"stack":"$stack","pstack":"$pStack"${attrsStr.isNotEmpty ? ',$attrsStr' : ''}},"operation":"$op","oid":"$oid"}';
    final encrypted = _crypto.aesEncrypt(tpData);
    final signHex = _nnHex.isNotEmpty && _eeHex.isNotEmpty
        ? _crypto.buildSignature(
            seqPlusLen: _seq + encrypted.length,
            isLogin: false,
            hash: _hash,
            nnHex: _nnHex,
            eeHex: _eeHex,
          )
        : '00';
    final postBody = 'sign=$signHex\r\ndata=$encrypted\r\n';
    final resp = await _transport(
      'POST',
      Uri.parse('$_scheme://$ip/cgi_gdpr?9'),
      _baseHeaders(),
      postBody,
    );

    if (resp.statusCode == 401 || resp.statusCode == 403 || resp.body.contains('<html')) {
      throw TpLinkSessionExpiredException('TP-Link session expired (${resp.statusCode})');
    }

    var decoded = resp.body.trim();
    if (decoded.isNotEmpty && !decoded.startsWith('{') && !decoded.startsWith('[')) {
      try {
        decoded = _crypto.aesDecrypt(decoded);
      } catch (_) {}
    }
    decoded = decoded.replaceAll('\r', '').replaceAll('\n', '').replaceAll('\t', '');

    final errorMatch = RegExp(r'"errorcode"\s*:\s*(-?\d+)').firstMatch(decoded);
    if (errorMatch != null) {
      final code = errorMatch.group(1)!;
      if (code != '0') {
        final label = actErrorCodes[code] ?? 'ACT_ERROR';
        if (code == '71233' || code == '71235') {
          throw TpLinkAuthException('$label ($code)', code: code);
        }
        throw TpLinkActException('$oid failed ($code: $label)', code: code, oid: oid);
      }
    }

    final items = <Map<String, dynamic>>[];
    if (decoded.isNotEmpty) {
      try {
        final parsed = jsonDecode(decoded);
        if (parsed is Map && parsed['data'] != null) {
          items.addAll(normalizeActValues(parsed['data']));
        } else {
          items.addAll(normalizeActValues(parsed));
        }
      } catch (_) {
        throw TpLinkActException('$oid returned non-JSON payload', code: 'PARSE', oid: oid);
      }
    }

    if (requireData && items.isEmpty) {
      throw TpLinkActException('$oid returned empty data slot', code: 'EMPTY', oid: oid);
    }
    return items;
  }

  Future<List<Map<String, dynamic>>> _readOptionalFull(String op, String oid, String stack) async {
    try {
      return await _execAct(op, oid, stack, const [], requireData: false);
    } on TpLinkActException {
      return const []; // object missing on this firmware
    }
  }

  /// Address of one row in a list object. Firmwares name the field either way.
  static String? _stackOf(Map<String, dynamic> row) => (row['stack'] ?? row['__stack'])?.toString();

  static bool _isSentinel(Object? v) {
    final s = v?.toString().trim() ?? '';
    return s.isEmpty || s == '268435455' || s == '0x0FFFFFFF';
  }

  static int? _cleanBwMhz(Object? rawKhz) {
    if (_isSentinel(rawKhz)) return null;
    final khz = double.tryParse(rawKhz.toString().trim());
    if (khz == null || khz <= 0) return null;
    return (khz / 1000.0).round();
  }

  static String? _formatScaledDb(Object? raw, {double scale = 1.0, String suffix = 'dB'}) {
    if (_isSentinel(raw)) return null;
    final numVal = double.tryParse(raw.toString().trim());
    if (numVal == null) return null;
    final scaled = numVal / scale;
    final str = scaled == scaled.roundToDouble() ? scaled.round().toString() : scaled.toStringAsFixed(1);
    return '$str$suffix';
  }

  List<({CarrierCell cell, int nt, String status, String cid})> _parseServingCells(List<Map<String, dynamic>> raw) {
    final out = <({CarrierCell cell, int nt, String status, String cid})>[];
    for (final row in raw) {
      final nt = int.tryParse(row['networkType']?.toString().trim() ?? '') ?? -1;
      final status = row['cellConnectionStatus']?.toString().trim() ?? '';
      final bandRaw = row['band']?.toString().trim() ?? '';
      if (nt < 0 || status == '0' || bandRaw.isEmpty || bandRaw == '0') continue;

      final is5g = nt == 8; // 4=TD-SCDMA, 7=LTE+ (never 5G!)
      final bandNum = bandRaw.replaceAll(RegExp(r'^[BbNn]'), '');
      final bandLabel = is5g ? 'n$bandNum' : 'B$bandNum';

      final rsrp = _formatScaledDb(is5g ? row['SSRSRP'] : row['RSRP'], suffix: 'dBm');
      final rsrq = _formatScaledDb(is5g ? row['SSRSRQ'] : row['RSRQ'], suffix: 'dB');
      final sinr = _formatScaledDb(is5g ? row['SSSINR'] : row['SNR'], scale: 10.0, suffix: 'dB');

      out.add((
        nt: nt,
        status: status,
        cid: _isSentinel(row['cid']) ? '' : row['cid'].toString().trim(),
        cell: CarrierCell(
          bandLabel: bandLabel,
          dlBwMhz: _cleanBwMhz(row['downBandWidth']),
          pci: _isSentinel(row['PCI']) ? null : row['PCI'].toString().trim(),
          arfcn: _isSentinel(row['ARFCN']) ? null : row['ARFCN'].toString().trim(),
          rsrp: rsrp,
          rsrq: rsrq,
          sinr: sinr,
          ri: _isSentinel(row['RI']) ? null : row['RI'].toString().trim(),
          cqi: _isSentinel(row['CQI']) ? null : row['CQI'].toString().trim(),
          downMcs: _isSentinel(row['downMCS']) ? null : row['downMCS'].toString().trim(),
          downlinkMod: _isSentinel(row['downlinkModType']) ? null : row['downlinkModType'].toString().trim(),
        ),
      ));
    }
    return out;
  }

  @override
  Future<UnifiedSignal> getSignal() => _withSession(() async {
        final intfs = await _readOptionalFull('go', 'DEV2_XTP_LTE_INTF_CFG', lteStack);
        final nets = await _readOptionalFull('go', 'DEV2_LTE_NET_STATUS', lteStack);
        final rawCells = await _readOptionalFull('gl', 'DEV2_LTE_SERVING_CELL_INFO', listStack);

        final intf = intfs.isNotEmpty ? intfs.first : const <String, dynamic>{};
        final net = nets.isNotEmpty ? nets.first : const <String, dynamic>{};
        final parsed = _parseServingCells(rawCells);

        CarrierCell? ltePcell;
        final lteScells = <CarrierCell>[];
        CarrierCell? nrPcell;
        final nrScells = <CarrierCell>[];
        var cellId = '--';

        for (final entry in parsed) {
          // The LTE anchor identifies the tower; an NR cell id is only used when there is no LTE.
          if (entry.cid.isNotEmpty && (cellId == '--' || (entry.nt != 8 && entry.status == '1'))) cellId = entry.cid;
          if (entry.nt == 8) {
            if (entry.status == '1' && nrPcell == null) {
              nrPcell = entry.cell;
            } else if (entry.status == '2' && (entry.cell.dlBwMhz ?? 0) > 0) {
              nrScells.add(entry.cell);
            }
          } else if (entry.nt == 3 || entry.nt == 7) {
            if (entry.status == '1' && ltePcell == null) {
              ltePcell = entry.cell;
            } else if (entry.status == '2' && (entry.cell.dlBwMhz ?? 0) > 0) {
              lteScells.add(entry.cell);
            }
          }
        }

        final isEndc = ltePcell != null && nrPcell != null;
        final bandParts = <String>[
          if (ltePcell != null) ltePcell.bandLabel,
          ...lteScells.map((c) => c.bandLabel),
          if (nrPcell != null) nrPcell.bandLabel,
          ...nrScells.map((c) => c.bandLabel),
        ];

        final fallbackRsrp4g = _formatScaledDb(net['rfInfoRsrp'], suffix: 'dBm') ?? '--';
        final fallbackRsrq4g = _formatScaledDb(net['rfInfoRsrq'], suffix: 'dB') ?? '--';
        final fallbackSinr4g = _formatScaledDb(net['rfInfoSnr'], scale: 10.0, suffix: 'dB') ?? '--';

        final rx = int.tryParse(intf['curRxSpeed']?.toString().trim() ?? '') ?? 0;
        final tx = int.tryParse(intf['curTxSpeed']?.toString().trim() ?? '') ?? 0;
        final totalCarriers =
            (ltePcell != null ? 1 : 0) + lteScells.length + (nrPcell != null ? 1 : 0) + nrScells.length;

        return UnifiedSignal(
          bandDisplay: bandParts.isNotEmpty ? bandParts.join(' + ') : 'Auto',
          rsrp4g: ltePcell?.rsrp ?? fallbackRsrp4g,
          rsrq4g: ltePcell?.rsrq ?? fallbackRsrq4g,
          sinr4g: ltePcell?.sinr ?? fallbackSinr4g,
          rsrp5g: nrPcell?.rsrp ?? '--',
          rsrq5g: nrPcell?.rsrq ?? '--',
          sinr5g: nrPcell?.sinr ?? '--',
          isEndc: isEndc,
          techBadge: isEndc ? '5G EN-DC' : (totalCarriers >= 2 ? '4G+ CA' : '4G LTE'),
          cellId: cellId,
          pci: ltePcell?.pci ?? nrPcell?.pci ?? '--',
          earfcn: ltePcell?.arfcn ?? nrPcell?.arfcn ?? '--',
          rxBytesPerSec: rx,
          txBytesPerSec: tx,
          ltePcell: ltePcell,
          lteScells: lteScells,
          nrPcell: nrPcell,
          nrScells: nrScells,
        );
      });

  Future<Map<String, String>> getDeviceInfo() => _withSession(() async {
        final items = await _readOptionalFull('go', 'DEV2_DEV_INFO', pStack);
        final raw = items.isNotEmpty ? items.first : const <String, dynamic>{};
        final info = {
          'model_name': (raw['modelName'] ?? '').toString().trim(),
          'hardware_version': (raw['hardwareVersion'] ?? '').toString().trim(),
          'software_version': (raw['softwareVersion'] ?? '').toString().trim(),
          'lte_software_version': (raw['LTE_SoftwareVersion'] ?? '').toString().trim(),
        };
        deviceInfo = info;
        return info;
      });

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) =>
      _withSession(() async {
        // A restored lock carries the router's own mode name, which goes back unchanged.
        final netMode = const {'00': '5G/4G', '03': '4G Only', '08': '5G Only'}[mode] ?? mode;
        final bands4g = hexToBandNumbers(lteHex);
        final isAuto = lteHex.trim().toUpperCase() == 'AUTO' && nrBands.isEmpty;

        await _execAct('so', 'DEV2_LTE_WAN_CFG', lteStack, formatExAttrs({'networkPreferredModeSelected': netMode}),
            requireData: false);

        if (netMode != '3G Only') {
          final parts = <String>[
            if (netMode != '5G Only') ...bands4g.map((b) => 'B$b'),
            if (netMode != '4G Only' && netMode != '4G Preferred') ...nrBands.map((n) => 'N$n'),
          ];
          final selectedBand = parts.join(';');
          final bsAttrs = (isAuto || selectedBand.isEmpty)
              ? formatExAttrs({'selectedMode': '1'})
              : formatExAttrs({'selectedMode': '2', 'selectedBand': selectedBand});
          await _execAct('so', 'DEV2_LTE_BAND_SEARCH', lteStack, bsAttrs, requireData: false);

          final check = (await _execAct('go', 'DEV2_LTE_BAND_SEARCH', lteStack, const [])).first;
          final gotMode = (check['selectedMode'] ?? '').toString().trim();
          final gotBand = (check['selectedBand'] ?? '').toString().trim().toUpperCase();
          final manual = !isAuto && selectedBand.isNotEmpty;
          String sorted(String bands) => (bands.split(';')..sort()).join(';');
          if (gotMode != (manual ? '2' : '1') || (manual && sorted(gotBand) != sorted(selectedBand))) {
            throw TpLinkActException('The router did not keep the new bands (it reports "$gotBand")',
                code: 'READBACK_MISMATCH', oid: 'DEV2_LTE_BAND_SEARCH');
          }
        }
        return true;
      });

  @override
  Future<BandLock?> getBandLock() => _withSession(() async {
        final search = (await _execAct('go', 'DEV2_LTE_BAND_SEARCH', lteStack, const [])).first;
        final wan = (await _execAct('go', 'DEV2_LTE_WAN_CFG', lteStack, const [])).first;
        final mode = (wan['networkPreferredModeSelected'] ?? '').toString().trim();
        final manual = (search['selectedMode'] ?? '').toString().trim() == '2';
        final bands = manual ? (search['selectedBand'] ?? '').toString().toUpperCase().split(';') : const <String>[];
        List<int> pick(String prefix) =>
            [for (final b in bands) if (b.trim().startsWith(prefix)) ?int.tryParse(b.trim().substring(1))];
        return BandLock(
          lteHex: bandsToHex(pick('B')),
          nrBands: pick('N'),
          mode: mode.isEmpty ? '5G/4G' : mode,
        );
      });

  Future<String> _linkState() async {
    final links = await _readOptionalFull('go', 'DEV2_LTE_LINK_CFG', lteStack);
    return links.isEmpty ? '' : (links.first['connectStatus'] ?? '').toString().trim();
  }

  @override
  Future<bool> isAttached() => _withSession(() async => connectedLinkStates.contains(await _linkState()));

  @override
  Future<void> lockCell({required String pci, required String earfcn, bool enable = true}) =>
      Future.error(UnsupportedError(capabilities.cellLockReason));

  /// Message pages of 8, newest first. The router serves whichever page was selected last.
  Future<List<Map<String, dynamic>>> _smsPage(int page) async {
    await _execAct('so', 'DEV2_LTE_SMS_RECVMSGBOX', listStack, formatExAttrs({'pageNumber': '$page'}),
        requireData: false);
    return _execAct(
      'gl',
      'DEV2_LTE_SMS_RECVMSGENTRY',
      listStack,
      formatExAttrs({'index': '', 'from': '', 'content': '', 'receivedTime': '', 'unread': ''}),
      requireData: false,
    );
  }

  Future<int> _smsPageCount() async {
    final box = await _execAct('go', 'DEV2_LTE_SMS_RECVMSGBOX', listStack, const [], requireData: false);
    final total = box.isEmpty ? 0 : int.tryParse((box.first['totalNumber'] ?? '').toString()) ?? 0;
    return (total / 8).ceil();
  }

  @override
  Future<List<SmsMessage>> getSms() => _withSession(() async {
        final pages = await _smsPageCount();
        return [
          for (var page = 1; page <= pages && page <= 6; page++)
            for (final m in await _smsPage(page))
              SmsMessage(
                id: (m['index'] ?? '').toString(),
                phone: (m['from'] ?? '').toString(),
                date: (m['receivedTime'] ?? '').toString().replaceFirst('T', ' '),
                content: (m['content'] ?? '').toString(),
                unread: m['unread']?.toString() == '1',
              ),
        ];
      });

  @override
  Future<void> deleteSms(String id) => _withSession(() async {
        final pages = await _smsPageCount();
        for (var page = 1; page <= pages; page++) {
          for (final m in await _smsPage(page)) {
            if ((m['index'] ?? '').toString() != id) continue;
            final stack = _stackOf(m);
            if (stack == null) break;
            await _execAct('do', 'DEV2_LTE_SMS_RECVMSGENTRY', stack, const [], requireData: false);
            return;
          }
        }
        throw TpLinkActException('SMS not found', code: '9805', oid: 'DEV2_LTE_SMS_RECVMSGENTRY');
      });

  @override
  Future<bool> reattachWan({Duration pollInterval = const Duration(seconds: 1)}) => _withSession(() async {
        await toggleMobileData(
          set: (on) => _execAct(
            'so',
            'DEV2_LTE_WAN_CFG',
            lteStack,
            formatExAttrs({'dataSwitchStatusBackup': on ? '1' : '0', 'profileAction': '0'}),
            requireData: false,
          ),
          waitForDrop: () => pollUntil(
            () async => disconnectedLinkStates.contains(await _linkState()),
            timeout: pollInterval * 10,
            interval: pollInterval,
          ),
          retryDelay: pollInterval * 2,
        );
        return pollUntil(
          () async => connectedLinkStates.contains(await _linkState()),
          timeout: pollInterval * 30,
          interval: pollInterval,
        );
      });

  Future<List<NativeBandEntry>> scanNativeBands({
    String target = '4g',
    Duration pollInterval = const Duration(seconds: 2),
    int maxAttempts = 60,
  }) =>
      _withSession(() async {
        final action = target.toLowerCase() == '5g' ? '4' : '3';
        try {
          await _execAct('so', 'DEV2_LTE_BAND_SEARCH', lteStack, formatExAttrs({'action': action}), requireData: false);
        } on TimeoutException {
          // NX200/NX600 may drop HTTP response while starting scan; continue polling
        }
        for (var attempt = 0; attempt < maxAttempts; attempt++) {
          try {
            final items = await _execAct('go', 'DEV2_LTE_BAND_SEARCH', lteStack, const [], requireData: true);
            final obj = items.first;
            final st = (obj['status'] ?? '0').toString().trim();
            if (st == '2') {
              return parseBandList((obj['bandList'] ?? '').toString());
            }
            if (st == '3') {
              throw TpLinkActException('Native scan failed (failCode=${obj['failCode']})',
                  code: (obj['failCode'] ?? '3').toString(), oid: 'DEV2_LTE_BAND_SEARCH');
            }
          } on TimeoutException {
            // Tolerate transient ReadTimeout during active RF scan
          }
          if (pollInterval > Duration.zero) await Future<void>.delayed(pollInterval);
        }
        throw TpLinkActException('Native band scan timed out', code: 'SCAN_TIMEOUT', oid: 'DEV2_LTE_BAND_SEARCH');
      });

  @override
  Future<void> setAntennaMode(String mode) {
    final norm = mode.trim().toLowerCase();
    final target = switch (norm) {
      '0' || 'internal' => '0',
      '1' || 'external' => '1',
      _ => throw ArgumentError('TP-Link NX600 supports only internal (0) or external (1) antenna.'),
    };
    return _withSession(() async {
      await _execAct('so', 'DEV2_LTE_WAN_CFG', lteStack, formatExAttrs({'antennaType': target, 'profileAction': '0'}),
          requireData: false);
      final check = await _execAct('go', 'DEV2_LTE_WAN_CFG', lteStack, const [], requireData: true);
      if (check.first['antennaType']?.toString().trim() != target) {
        throw TpLinkActException('The router did not switch the antenna',
            code: 'READBACK_MISMATCH', oid: 'DEV2_LTE_WAN_CFG');
      }
    });
  }

  Future<({bool supported, bool enabled})> getIqosStatus() => _withSession(() async {
        final items = await _readOptionalFull('go', 'DEV2_IQOS', pStack);
        if (items.isEmpty) return (supported: false, enabled: false);
        return (supported: true, enabled: items.first['enable']?.toString().trim() == '1');
      });

  Future<bool> disableIqos() => _withSession(() async {
        final items = await _execAct('go', 'DEV2_IQOS', pStack, const [], requireData: true);
        final attrs = <String, String>{};
        items.first.forEach((k, v) {
          if (!k.startsWith('__') && k != 'stack' && k != 'pstack') {
            attrs[k] = k == 'enable' ? '0' : (v?.toString() ?? '');
          }
        });
        attrs['enable'] = '0';
        await _execAct('so', 'DEV2_IQOS', pStack, formatExAttrs(attrs), requireData: false);
        final check = await _execAct('go', 'DEV2_IQOS', pStack, const [], requireData: true);
        return check.first['enable']?.toString().trim() == '0';
      });

  Future<({bool supported, bool enabled})> getFullconeNat() => _withSession(() async {
        final nat = await _readOptionalFull('gl', 'DEV2_NAT_INTFSET', listStack);
        final row = nat.cast<Map<String, dynamic>?>().firstWhere(
              (r) => r != null && r.containsKey('X_TP_FullconeNATEnabled'),
              orElse: () => null,
            );
        if (row == null) return (supported: false, enabled: false);
        return (supported: true, enabled: row['X_TP_FullconeNATEnabled']?.toString().trim() == '1');
      });

  Future<bool> setFullconeNat(bool enable) => _withSession(() async {
        final val = enable ? '1' : '0';
        final nat = await _readOptionalFull('gl', 'DEV2_NAT_INTFSET', listStack);
        final row = nat.cast<Map<String, dynamic>?>().firstWhere(
              (r) => r != null && r.containsKey('X_TP_FullconeNATEnabled'),
              orElse: () => null,
            );
        if (row == null) {
          throw TpLinkActException('Full-Cone NAT not supported', code: '9804', oid: 'DEV2_NAT_INTFSET');
        }
        final stack = _stackOf(row) ?? listStack;
        await _execAct('so', 'DEV2_NAT_INTFSET', stack, formatExAttrs({'X_TP_FullconeNATEnabled': val}),
            requireData: false);
        if ((await getFullconeNat()).enabled != enable) {
          throw TpLinkActException('The router did not keep the Full-Cone NAT setting',
              code: 'READBACK_MISMATCH', oid: 'DEV2_NAT_INTFSET');
        }
        return true;
      });

  static String maskMac(Object? raw) {
    final s = (raw ?? '').toString().trim().toUpperCase();
    final parts = s.contains(':') ? s.split(':') : (s.contains('-') ? s.split('-') : const <String>[]);
    if (parts.length == 6) return '${parts[0]}:${parts[1]}:**:**:${parts[4]}:${parts[5]}';
    return s.isEmpty ? '' : '**';
  }

  Future<Map<String, dynamic>> getWifi5ghzHealth() => _withSession(() async {
        final radios = await _readOptionalFull('gl', 'DEV2_WIFI_RADIO', listStack);
        final aps = await _readOptionalFull('gl', 'DEV2_WIFI_AP', listStack);
        final assocs = await _readOptionalFull('gl', 'DEV2_WIFI_ASSOC_DEV', listStack);
        if (radios.isEmpty) return {'supported': false, 'clients': const <Map<String, dynamic>>[], 'weak_count': 0};

        final radio5g = radios.firstWhere(
          (r) =>
              (r['operatingFrequencyBand'] ?? '').toString().toLowerCase().contains('5g') ||
              ((int.tryParse(r['channel']?.toString() ?? '') ?? 0) >= 36),
          orElse: () => radios.last,
        );
        final ap5g = aps.firstWhere((a) => a.containsKey('OFDMAEnable'), orElse: () => aps.isNotEmpty ? aps.first : {});
        final clients = <Map<String, dynamic>>[];
        var weakCount = 0;
        for (final dev in assocs) {
          final rssi = int.tryParse((dev['signalStrength'] ?? dev['RSSI'] ?? '').toString().trim());
          final weak = rssi != null && rssi < -70;
          if (weak) weakCount++;
          clients.add({
            'hostname': (dev['X_TP_HostName'] ?? dev['hostName'] ?? 'Wi-Fi Client').toString().trim(),
            'mac_masked': maskMac(dev['MACAddress']),
            'rssi_dbm': rssi,
            'weak_signal': weak,
          });
        }
        return {
          'supported': true,
          'channel': (radio5g['channel'] ?? 'Auto').toString(),
          'bandwidth': (radio5g['operatingChannelBandwidth'] ?? 'Auto').toString(),
          'ofdma': ap5g['OFDMAEnable']?.toString().trim() == '1',
          'clients': clients,
          'weak_count': weakCount,
        };
      });

  @override
  Future<void> close() async {
    try {
      if (_authorized) {
        await _execAct('cgi', '/cgi/logout', pStack, const [], requireData: false);
      }
    } catch (_) {}
    _authorized = false;
    _ownedClient?.close(force: true);
  }
}
