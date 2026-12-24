/// ZTE 5G routers (MC801A / MC888 / MC889 / MU5001) through the `/goform/` web API.
library;

import 'dart:convert';

import 'package:crypto/crypto.dart';

import '../core/constants.dart';
import '../core/lan_http_client.dart';
import 'router_models.dart';
import 'tplink_ex_crypto.dart' show bandsToHex;

typedef ZteTransport = Future<({int statusCode, String body, Map<String, String> headers})> Function(
  String method,
  Uri uri,
  Map<String, String> headers,
  String? body,
);

class ZteException implements Exception {
  ZteException(this.message);
  final String message;
  @override
  String toString() => message;
}

class ZteController implements RouterController {
  ZteController({
    required String ip,
    required this.password,
    ZteTransport? transport,
    LanHttpClient? httpClient,
    this.pollInterval = const Duration(seconds: 1),
  })  : ip = ip.trim().replaceAll(RegExp(r'^https?://'), '').replaceAll('/', ''),
        _ownedClient = transport == null ? (httpClient ?? LanHttpClient(timeout: const Duration(seconds: 6))) : null {
    _transport = transport ?? _defaultTransport;
  }

  static const String allLteBandsMask = '0xA3E2AB0908DF';

  // Bands the web UI scripts send for "all", plus n40 which Saudi carriers use.
  static const String allNrBands =
      '1,2,3,5,7,8,20,28,38,40,41,50,51,66,70,71,74,75,76,77,78,79,80,81,82,83,84';

  final String ip;
  final String password;
  final Duration pollInterval;
  final LanHttpClient? _ownedClient;
  late final ZteTransport _transport;
  String _cookie = '';
  String _scheme = 'http';

  @override
  RouterEngineType get engineType => RouterEngineType.zte;

  @override
  RouterCapabilities get capabilities => const RouterCapabilities(
        cellLock: true,
        dmzUpnp: true,
        simPinWrite: true,
        nativeBandScan: false,
        neighbors: false,
        fullconeNat: false,
        wifi5ghz: false,
        iqosCheck: false,
        antennaModes: [],
      );

  Uri get _getUri => Uri.parse('$_scheme://$ip/goform/goform_get_cmd_process');
  Uri get _setUri => Uri.parse('$_scheme://$ip/goform/goform_set_cmd_process');

  Map<String, String> get _headers => {
        'Referer': '$_scheme://$ip/index.html',
        'X-Requested-With': 'XMLHttpRequest',
        if (_cookie.isNotEmpty) 'Cookie': _cookie,
      };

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
    final raw = headers['set-cookie'];
    if (raw == null || raw.isEmpty) return;
    final parts = raw.split(',').map((s) => s.split(';').first.trim()).where((s) => s.contains('='));
    if (parts.isNotEmpty) _cookie = parts.join('; ');
  }

  /// Reads one or more status fields. Unknown fields come back empty or missing.
  Future<Map<String, dynamic>> _read(String cmd, [Map<String, String> extra = const {}]) async {
    final r = await _transport(
      'GET',
      _getUri.replace(queryParameters: {
        'isTest': 'false',
        if (cmd.contains(',')) 'multi_data': '1',
        'cmd': cmd,
        ...extra,
        '_': DateTime.now().millisecondsSinceEpoch.toString(),
      }),
      _headers,
      null,
    );
    _captureCookie(r.headers);
    // Message text can hold raw control characters, which JSON does not allow.
    final parsed = jsonDecode(r.body.replaceAll(RegExp(r'[\x00-\x1F\x7F]'), ''));
    return parsed is Map ? parsed.map((k, v) => MapEntry(k.toString(), v)) : const {};
  }

  /// Posts a form and returns the router's `result` value.
  Future<String> _post(Map<String, String> data) async {
    final encoded = {'isTest': 'false', ...data}
        .entries
        .map((e) => '${Uri.encodeQueryComponent(e.key)}=${Uri.encodeQueryComponent(e.value)}')
        .join('&');
    final resp = await _transport('POST', _setUri, _headers, encoded);
    _captureCookie(resp.headers);
    try {
      final parsed = jsonDecode(resp.body);
      return parsed is Map ? (parsed['result'] ?? '').toString() : '';
    } on FormatException {
      return '';
    }
  }

  static bool _accepted(String result) => result == '0' || result.toLowerCase() == 'success';

  /// Token every write needs: H(H(wa_inner_version + cr_version) + RD).
  static String writeToken(String innerVersion, String crVersion, String rd) {
    final sha = innerVersion.contains('MC888') || innerVersion.contains('MC889');
    String h(String s) =>
        sha ? sha256.convert(utf8.encode(s)).toString().toUpperCase() : md5.convert(utf8.encode(s)).toString();
    return h(h(innerVersion + crVersion) + rd);
  }

  /// Sends a write command with a fresh token, logging in again once if the session is gone.
  Future<void> _write(Map<String, String> data) async {
    var result = '';
    for (var attempt = 0; attempt < 2; attempt++) {
      if (attempt == 1) await connect();
      final v = await _read('wa_inner_version,cr_version,RD');
      final version = (v['wa_inner_version'] ?? '').toString();
      final ad = version.isEmpty
          ? null
          : writeToken(version, (v['cr_version'] ?? '').toString(), (v['RD'] ?? '').toString());
      result = await _post({...data, 'AD': ?ad});
      if (_accepted(result)) return;
    }
    throw ZteException('${data['goformId']} was rejected by the router (result: ${result.isEmpty ? 'none' : result})');
  }

  final _latch = LoginLatch();

  @override
  Future<void> connect() => _latch.run(_login, isRefusal: (e) => e is ZteException);

  Future<void> _login() async {
    _cookie = '';
    var ld = '';
    for (final scheme in const ['http', 'https']) {
      _scheme = scheme;
      try {
        ld = ((await _read('LD'))['LD'] ?? '').toString().toUpperCase();
        break;
      } on FormatException {
        break; // answered, but without LD: old firmware
      } catch (_) {
        if (scheme == 'https') rethrow;
      }
    }

    if (ld.isNotEmpty) {
      String h(String s) => sha256.convert(utf8.encode(s)).toString().toUpperCase();
      final result = await _post({'goformId': 'LOGIN', 'password': h(h(password) + ld)});
      if (_accepted(result)) return;
      // Trying the old format after a wrong password only uses up login attempts.
      if (result == '3') throw ZteException('ZTE login failed: wrong password.');
    }
    if (_accepted(await _post({'goformId': 'LOGIN', 'password': base64Encode(utf8.encode(password))}))) return;
    throw ZteException('ZTE login failed. Check the password.');
  }

  static String _hexToDec(String v) => int.tryParse(v, radix: 16)?.toString() ?? '--';

  @override
  Future<UnifiedSignal> getSignal() async {
    const cmds = 'network_type,lte_ca_pcell_band,lte_ca_pcell_bandwidth,lte_ca_scell_band,lte_multi_ca_scell_info,'
        'cell_id,lte_pci,lte_earfcn,lte_ca_pcell_arfcn,wan_active_channel,lte_rsrp,lte_rsrq,lte_sinr,lte_snr,'
        'Z5g_rsrp,Z5g_rsrq,Z5g_sinr,Z5g_SINR,nr5g_action_band,nr5g_pci,nr5g_action_channel,wan_lte_ca,'
        'realtime_rx_thrpt,realtime_tx_thrpt,loginfo';
    var raw = await _read(cmds);
    // A logged-out session answers with empty fields instead of an error.
    if (raw.containsKey('loginfo') && raw['loginfo'] != 'ok' && '${raw['lte_rsrp']}${raw['Z5g_rsrp']}'.isEmpty) {
      await connect();
      raw = await _read(cmds);
    }
    String first(List<String> keys) {
      for (final k in keys) {
        final v = (raw[k] ?? '').toString().trim();
        if (v.isNotEmpty) return v;
      }
      return '';
    }

    String unit(List<String> keys, String suffix) {
      final v = first(keys);
      return v.isEmpty ? '--' : '$v$suffix';
    }

    final digits = RegExp(r'\d+');
    final pcell = digits.stringMatch(first(['lte_ca_pcell_band'])) ?? '';
    final nr = digits.stringMatch(first(['nr5g_action_band']).replaceFirst('5G', '')) ?? '';
    // Each entry: ?,?,?,band,?,bandwidth;
    final scells = <CarrierCell>[
      for (final entry in first(['lte_multi_ca_scell_info']).split(';'))
        if (entry.split(',') case final f when f.length >= 6 && digits.hasMatch(f[3]))
          CarrierCell(bandLabel: 'B${digits.stringMatch(f[3])}', dlBwMhz: double.tryParse(f[5])?.round()),
    ];
    if (scells.isEmpty && first(['lte_ca_scell_band']).isNotEmpty) {
      scells.add(CarrierCell(bandLabel: 'B${digits.stringMatch(first(['lte_ca_scell_band'])) ?? '?'}'));
    }

    final rsrp4 = unit(['lte_rsrp'], 'dBm');
    final rsrp5 = unit(['Z5g_rsrp'], 'dBm');
    final sinr4 = unit(['lte_snr', 'lte_sinr'], 'dB');
    final sinr5 = unit(['Z5g_SINR', 'Z5g_sinr'], 'dB');
    final isEndc = pcell.isNotEmpty && nr.isNotEmpty;
    final pci4 = _hexToDec(first(['lte_pci']));
    final ltePcell = pcell.isEmpty
        ? null
        : CarrierCell(
            bandLabel: 'B$pcell',
            dlBwMhz: double.tryParse(first(['lte_ca_pcell_bandwidth']))?.round(),
            rsrp: rsrp4,
            sinr: sinr4,
          );
    final nrPcell = nr.isEmpty ? null : CarrierCell(bandLabel: 'n$nr', rsrp: rsrp5, sinr: sinr5);
    final labels = [?ltePcell?.bandLabel, ...scells.map((c) => c.bandLabel), ?nrPcell?.bandLabel];
    final arfcn = first(['lte_earfcn', 'lte_ca_pcell_arfcn', 'wan_active_channel', 'nr5g_action_channel']);

    return UnifiedSignal(
      bandDisplay: labels.isEmpty ? 'Auto' : labels.join(' + '),
      rsrp4g: rsrp4,
      rsrq4g: unit(['lte_rsrq'], 'dB'),
      sinr4g: sinr4,
      rsrp5g: rsrp5,
      rsrq5g: unit(['Z5g_rsrq'], 'dB'),
      sinr5g: sinr5,
      isEndc: isEndc,
      techBadge: isEndc ? '5G EN-DC' : (nr.isNotEmpty ? '5G NR' : (scells.isNotEmpty ? '4G+ CA' : '4G LTE')),
      // cell_id and PCI are hex on ZTE, decimal everywhere else in the app.
      cellId: _hexToDec(first(['cell_id'])),
      pci: pci4 != '--' ? pci4 : _hexToDec(first(['nr5g_pci'])),
      earfcn: arfcn.isEmpty ? '--' : arfcn,
      rxBytesPerSec: int.tryParse(first(['realtime_rx_thrpt'])) ?? 0,
      txBytesPerSec: int.tryParse(first(['realtime_tx_thrpt'])) ?? 0,
      ltePcell: ltePcell,
      lteScells: scells,
      nrPcell: nrPcell,
    );
  }

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    final clean = lteHex.trim().replaceFirst(RegExp(r'^0x', caseSensitive: false), '');
    final lteAuto = clean.toUpperCase() == 'AUTO';
    await _write({
      'goformId': 'SET_BEARER_PREFERENCE',
      'BearerPreference': switch (mode) { '03' => 'Only_LTE', '08' => 'Only_5G', _ => 'WL_AND_5G' },
    });
    await _write({
      'goformId': 'BAND_SELECT',
      'is_gw_band': '0',
      'gw_band_mask': '0',
      'is_lte_band': '1',
      'lte_band_mask': lteAuto ? allLteBandsMask : '0x${clean.toLowerCase()}',
    });
    // "Auto" and a 4G-only lock also have to clear an earlier 5G lock.
    if (nrBands.isNotEmpty || lteAuto || await _hasNrLock()) {
      await _write({
        'goformId': 'WAN_PERFORM_NR5G_BAND_LOCK',
        'nr5g_band_mask': nrBands.isEmpty ? allNrBands : nrBands.join(','),
      });
    }
    return true;
  }

  Future<bool> _hasNrLock() async {
    final locked = (await getBandLock())?.nrBands ?? const [];
    return locked.isNotEmpty && locked.length < allNrBands.split(',').length;
  }

  /// Firmwares differ in what they report. Without an LTE lock field this returns null,
  /// and callers fall back to the serving band.
  @override
  Future<BandLock?> getBandLock() async {
    final d = await _read('lte_band_lock,nr5g_nsa_band_lock,nr5g_sa_band_lock');
    final lte = BigInt.tryParse(
      (d['lte_band_lock'] ?? '').toString().trim().replaceFirst(RegExp(r'^0x', caseSensitive: false), ''),
      radix: 16,
    );
    if (lte == null || lte == BigInt.zero) return null;
    final nr = (d['nr5g_nsa_band_lock'] ?? d['nr5g_sa_band_lock'] ?? '').toString();
    final all = BigInt.parse(allLteBandsMask.substring(2), radix: 16);
    return BandLock(
      lteHex: lte == all ? bandsToHex(const []) : lte.toRadixString(16).toUpperCase(),
      nrBands: [for (final n in nr.split(',')) ?int.tryParse(n.trim())],
    );
  }

  @override
  Future<bool> isAttached() async {
    final d = await _read('ppp_status,lte_rsrp,Z5g_rsrp');
    final ppp = (d['ppp_status'] ?? '').toString();
    if (ppp.isEmpty) return '${d['lte_rsrp'] ?? ''}${d['Z5g_rsrp'] ?? ''}'.isNotEmpty;
    return ppp.contains('connected') && !ppp.contains('disconnected');
  }

  @override
  Future<bool> reattachWan() async {
    await toggleMobileData(
      set: (on) => _write({'goformId': on ? 'CONNECT_NETWORK' : 'DISCONNECT_NETWORK', 'notCallback': 'true'}),
      waitForDrop: () => pollUntil(
        () async => !await isAttached(),
        timeout: pollInterval * 10,
        interval: pollInterval,
      ),
      retryDelay: pollInterval * 2,
    );
    return pollUntil(isAttached, timeout: pollInterval * 30, interval: pollInterval);
  }

  /// The router applies the cell lock after a restart.
  @override
  Future<void> lockCell({required String pci, required String earfcn, bool enable = true}) => _write({
        'goformId': 'LTE_LOCK_CELL_SET',
        'lte_pci_lock': enable ? pci : '0',
        'lte_earfcn_lock': enable ? earfcn : '0',
      });

  @override
  Future<void> setAntennaMode(String mode) =>
      Future.error(ZteException('Antenna selection is not available on ZTE routers.'));

  static String _decodeUcs2(String hex) {
    if (hex.isEmpty || hex.length % 4 != 0 || !RegExp(r'^[0-9a-fA-F]+$').hasMatch(hex)) return hex;
    return String.fromCharCodes([
      for (var i = 0; i < hex.length; i += 4) int.parse(hex.substring(i, i + 4), radix: 16),
    ]);
  }

  // shortcut: newer firmwares encrypt SMS text (RED), shown as received; decode it when someone needs it.
  @override
  Future<List<SmsMessage>> getSms() async {
    final d = await _read('sms_data_total', {
      'page': '0',
      'data_per_page': '50',
      'mem_store': '1',
      'tags': '10',
      'order_by': 'order by id desc',
    });
    return [
      for (final m in ((d['messages'] as List?) ?? const []).whereType<Map>())
        SmsMessage(
          id: (m['id'] ?? '').toString(),
          phone: (m['number'] ?? '').toString(),
          date: _smsDate((m['date'] ?? '').toString()),
          content: _decodeUcs2((m['content'] ?? '').toString()),
          unread: m['tag']?.toString() == '1',
        ),
    ];
  }

  /// `26,12,22,18,05,09,+12` -> `2026-12-22 18:05`
  static String _smsDate(String raw) {
    final f = raw.split(',');
    if (f.length < 5) return raw;
    final p = [for (final x in f.take(5)) x.trim().padLeft(2, '0')];
    return '20${p[0]}-${p[1]}-${p[2]} ${p[3]}:${p[4]}';
  }

  @override
  Future<void> deleteSms(String id) => _write({'goformId': 'DELETE_SMS', 'msg_id': id, 'notCallback': 'true'});

  @override
  Future<void> close() async {
    _ownedClient?.close(force: true);
  }
}
