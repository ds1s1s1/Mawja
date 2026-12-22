/// Native Dart ZTE 5G Router Controller (MC801A / MC888 / MC889 / MU5001) via `/goform/`.
library;

import 'dart:convert';

import 'package:crypto/crypto.dart';

import '../core/constants.dart';
import '../core/lan_http_client.dart';
import 'router_models.dart';

typedef ZteTransport = Future<({int statusCode, String body, Map<String, String> headers})> Function(
  String method,
  Uri uri,
  Map<String, String> headers,
  String? body,
);

class ZteController implements RouterController {
  ZteController({
    required String ip,
    required this.password,
    ZteTransport? transport,
    LanHttpClient? httpClient,
  })  : ip = ip.trim().replaceAll(RegExp(r'^https?://'), '').replaceAll('/', ''),
        _ownedClient = transport == null ? (httpClient ?? LanHttpClient(timeout: const Duration(seconds: 6))) : null {
    _transport = transport ?? _defaultTransport;
  }

  final String ip;
  final String password;
  final LanHttpClient? _ownedClient;
  late final ZteTransport _transport;
  String _cookie = '';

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
        antennaModes: ['auto', 'internal', 'external', 'mix'],
      );

  Uri get _getUri => Uri.parse('http://$ip/goform/goform_get_cmd_process');
  Uri get _setUri => Uri.parse('http://$ip/goform/goform_set_cmd_process');

  Map<String, String> get _headers => {
        'Referer': 'http://$ip/index.html',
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

  Future<({int statusCode, String body, Map<String, String> headers})> _postForm(Map<String, String> data) async {
    final form = {'isTest': 'false', ...data};
    final encoded = form.entries.map((e) => '${Uri.encodeQueryComponent(e.key)}=${Uri.encodeQueryComponent(e.value)}').join('&');
    final resp = await _transport('POST', _setUri, _headers, encoded);
    _captureCookie(resp.headers);
    return resp;
  }

  @override
  Future<void> connect() async {
    final ts = DateTime.now().millisecondsSinceEpoch.toString();
    var ld = '';
    try {
      final r = await _transport(
        'GET',
        _getUri.replace(queryParameters: {'isTest': 'false', 'cmd': 'LD', '_': ts}),
        _headers,
        null,
      );
      _captureCookie(r.headers);
      final parsed = jsonDecode(r.body);
      if (parsed is Map && parsed['LD'] != null) ld = parsed['LD'].toString();
    } catch (_) {}

    if (ld.isNotEmpty) {
      final first = sha256.convert(utf8.encode(password)).toString().toUpperCase();
      final hashed = sha256.convert(utf8.encode('$first$ld')).toString().toUpperCase();
      final res = await _postForm({'goformId': 'LOGIN', 'password': hashed});
      if (res.body.contains('"result":"0"')) return;
    }

    final b64 = base64Encode(utf8.encode(password));
    final res = await _postForm({'goformId': 'LOGIN', 'password': b64});
    if (res.body.contains('"result":"0"')) return;
    throw Exception('ZTE login failed. Check the password.');
  }

  @override
  Future<UnifiedSignal> getSignal() async {
    const cmds = 'network_type,lte_ca_pcell_band,lte_ca_scell_band,lte_multi_ca_scell_info,'
        'cell_id,lte_pci,lte_earfcn,lte_rsrp,lte_rsrq,lte_sinr,'
        'Z5g_rsrp,Z5g_sinr,nr5g_action_band,nr5g_pci,nr5g_action_channel,wan_lte_ca';
    final ts = DateTime.now().millisecondsSinceEpoch.toString();
    final r = await _transport(
      'GET',
      _getUri.replace(queryParameters: {'isTest': 'false', 'multi_data': '1', 'cmd': cmds, '_': ts}),
      _headers,
      null,
    );
    final data = (jsonDecode(r.body) as Map).map((k, v) => MapEntry(k.toString(), v?.toString() ?? ''));
    final pcell = (data['lte_ca_pcell_band'] ?? '').replaceAll(RegExp(r'[Bb]'), '').trim();
    final scell = data['lte_ca_scell_band'] ?? '';
    final nrBand = data['nr5g_action_band'] ?? '';

    var bands = pcell.isNotEmpty ? 'B$pcell' : 'Auto';
    if (scell.isNotEmpty) bands += ' + $scell';
    if (nrBand.isNotEmpty) bands += ' + $nrBand';

    final lteR = data['lte_rsrp'] ?? '';
    final lteQ = data['lte_rsrq'] ?? '';
    final lteS = data['lte_sinr'] ?? '';
    final nrR = data['Z5g_rsrp'] ?? '';
    final nrS = data['Z5g_sinr'] ?? '';
    final isEndc = pcell.isNotEmpty && nrBand.isNotEmpty;

    return UnifiedSignal(
      bandDisplay: bands,
      rsrp4g: lteR.isNotEmpty ? '${lteR}dBm' : '--',
      rsrq4g: lteQ.isNotEmpty ? '${lteQ}dB' : '--',
      sinr4g: lteS.isNotEmpty ? '${lteS}dB' : '--',
      rsrp5g: nrR.isNotEmpty ? '${nrR}dBm' : '--',
      rsrq5g: '--',
      sinr5g: nrS.isNotEmpty ? '${nrS}dB' : '--',
      isEndc: isEndc,
      techBadge: isEndc ? '5G EN-DC' : (scell.isNotEmpty ? '4G+ CA' : '4G LTE'),
      cellId: (data['cell_id'] ?? '').isNotEmpty ? data['cell_id']! : '--',
      pci: (data['lte_pci'] ?? '').isNotEmpty ? data['lte_pci']! : (data['nr5g_pci'] ?? '--'),
      earfcn: (data['lte_earfcn'] ?? '').isNotEmpty ? data['lte_earfcn']! : (data['nr5g_action_channel'] ?? '--'),
    );
  }

  @override
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'}) async {
    try {
      await connect();
    } catch (_) {}
    final cleanHex = lteHex.replaceAll(RegExp(r'^0x', caseSensitive: false), '').trim();
    final mask = cleanHex.toUpperCase() == 'AUTO' ? '0xA3E2AB0908DF' : '0x$cleanHex';
    final bearer = mode == '00' ? 'WL_AND_5G' : (mode == '03' ? 'Only_LTE' : 'Only_5G');

    await _postForm({'goformId': 'SET_BEARER_PREFERENCE', 'BearerPreference': bearer});
    final res = await _postForm({'goformId': 'WAN_PERFORM_LTE_BAND_LOCK', 'lte_band_lock': mask});
    if (!res.body.toLowerCase().contains('success') && !res.body.contains('"result":"0"')) {
      await _postForm({'goformId': 'SET_LTE_BAND_LOCK', 'lte_band_lock': mask});
    }
    if (nrBands.isNotEmpty) {
      final nrStr = nrBands.join(',');
      for (final cmd in const ['WAN_PERFORM_NR5G_BAND_LOCK', 'SET_NR5G_BAND_LOCK']) {
        await _postForm({'goformId': cmd, 'nr5g_band_mask': nrStr});
      }
    }
    return true;
  }

  Future<bool> lockSectorPci({required String pci, required String earfcn, bool enable = true}) async {
    try {
      await connect();
    } catch (_) {}
    for (final cmd in const ['WAN_PERFORM_CELL_LOCK', 'SET_CELL_LOCK', 'LTE_LOCK_CELL_SET']) {
      await _postForm({
        'goformId': cmd,
        'pci': enable ? pci : '',
        'earfcn': enable ? earfcn : '',
        'enable': enable ? '1' : '0',
      });
    }
    return true;
  }

  @override
  Future<bool> reattachWan() async {
    try {
      await connect();
    } catch (_) {}
    await _postForm({'goformId': 'DISCONNECT_NETWORK'});
    await Future<void>.delayed(const Duration(seconds: 1));
    await _postForm({'goformId': 'CONNECT_NETWORK'});
    return true;
  }

  @override
  Future<void> close() async {
    _ownedClient?.close(force: true);
  }
}
