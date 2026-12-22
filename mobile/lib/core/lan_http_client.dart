/// LAN-scoped HTTP/HTTPS client and Android Wi-Fi network binder.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

import 'signal_utils.dart';

class LanNetworkBinder {
  static const MethodChannel _channel = MethodChannel('dev.mawja/lan_network');

  /// Binds process sockets to Wi-Fi on Android so router LAN sessions survive
  /// transient WAN/cellular drops during band locking.
  Future<bool> bindToWifi() async {
    if (!Platform.isAndroid) return false;
    try {
      final res = await _channel.invokeMethod<bool>('bindToWifi');
      return res ?? false;
    } catch (_) {
      return false;
    }
  }

  Future<void> unbind() async {
    if (!Platform.isAndroid) return;
    try {
      await _channel.invokeMethod<bool>('unbindNetwork');
    } catch (_) {}
  }
}

class LanHttpClient {
  LanHttpClient({this.timeout = const Duration(seconds: 12)}) : _client = HttpClient() {
    _client.connectionTimeout = timeout;
    // Allow self-signed router certificates ONLY on RFC1918 LAN / loopback hosts.
    _client.badCertificateCallback = (X509Certificate cert, String host, int port) {
      return isRfc1918Host(host);
    };
  }

  final Duration timeout;
  final HttpClient _client;

  /// Exposed purely for unit testing certificate-pinning policy.
  bool allowsSelfSignedForHost(String host) => isRfc1918Host(host);

  static Map<String, String> _extractHeaders(HttpClientResponse resp) {
    final out = <String, String>{};
    resp.headers.forEach((name, values) {
      if (values.isNotEmpty) out[name.toLowerCase()] = values.join('; ');
    });
    if (resp.cookies.isNotEmpty) {
      out['set-cookie-clean'] = resp.cookies.map((c) => '${c.name}=${c.value}').join('; ');
    }
    return out;
  }

  static Future<String> _readBody(HttpClientResponse resp, Duration timeout) async {
    final bytes = await resp.fold<List<int>>(<int>[], (acc, chunk) => acc..addAll(chunk)).timeout(timeout);
    return utf8.decode(bytes, allowMalformed: true);
  }

  static void _applyDefaultHeaders(HttpClientRequest req, Map<String, String> headers) {
    req.headers.set('Accept', '*/*');
    req.headers.set('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:90.0) Gecko/20100101 Firefox/90.0');
    headers.forEach((k, v) => req.headers.set(k, v));
  }

  Future<({int statusCode, String body, Map<String, String> headers})> postJson(
    Uri uri,
    String body, {
    Map<String, String> headers = const {},
  }) async {
    final req = await _client.postUrl(uri).timeout(timeout);
    final bytes = utf8.encode(body);
    req.headers.chunkedTransferEncoding = false;
    req.contentLength = bytes.length;
    req.headers.set('Connection', 'keep-alive');
    _applyDefaultHeaders(req, headers);
    if (bytes.isNotEmpty) {
      req.add(bytes);
    }
    final resp = await req.close().timeout(timeout);
    final text = await _readBody(resp, timeout);
    return (statusCode: resp.statusCode, body: text, headers: _extractHeaders(resp));
  }

  Future<({int statusCode, String body, Map<String, String> headers})> get(
    Uri uri, {
    Map<String, String> headers = const {},
  }) async {
    final req = await _client.getUrl(uri).timeout(timeout);
    _applyDefaultHeaders(req, headers);
    final resp = await req.close().timeout(timeout);
    final text = await _readBody(resp, timeout);
    return (statusCode: resp.statusCode, body: text, headers: _extractHeaders(resp));
  }

  void close({bool force = false}) {
    _client.close(force: force);
  }
}
