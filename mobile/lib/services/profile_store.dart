/// Encrypted profile storage (Keystore/Keychain), Wi-Fi gateway auto-detect, and redacted diagnostics.
library;

import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:network_info_plus/network_info_plus.dart';

import '../core/constants.dart';
import '../routers/router_models.dart';
import 'signal_history.dart';

class RouterProfile {
  const RouterProfile({
    required this.name,
    required this.model,
    required this.ip,
    required this.password,
  });

  final String name;
  final String model;
  final String ip;
  final String password;

  Map<String, dynamic> toJson() => {
        'name': name,
        'model': model,
        'ip': ip,
        'password': password,
      };

  static RouterProfile fromJson(Map<String, dynamic> j) => RouterProfile(
        name: (j['name'] ?? '').toString(),
        model: (j['model'] ?? supportedRouterModels.first.name).toString(),
        ip: (j['ip'] ?? '192.168.1.1').toString(),
        password: (j['password'] ?? '').toString(),
      );
}

class ProfileStore {
  ProfileStore({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const String _profilesKey = 'mawja_profiles_v1';
  static const String _settingsKey = 'mawja_settings_v1';
  static const String _historyKey = 'mawja_history_v1';
  final FlutterSecureStorage _storage;

  Future<List<RouterProfile>> loadProfiles() async {
    try {
      final raw = await _storage.read(key: _profilesKey);
      if (raw == null || raw.isEmpty) return const [];
      final decoded = jsonDecode(raw);
      if (decoded is! List) return const [];
      return decoded
          .whereType<Map>()
          .map((m) => RouterProfile.fromJson(m.map((k, v) => MapEntry(k.toString(), v))))
          .toList();
    } catch (_) {
      return const [];
    }
  }

  Future<void> saveProfiles(List<RouterProfile> profiles) async {
    await _storage.write(
      key: _profilesKey,
      value: jsonEncode(profiles.map((p) => p.toJson()).toList()),
    );
  }

  Future<Map<String, dynamic>> loadSettings() async {
    try {
      final decoded = jsonDecode(await _storage.read(key: _settingsKey) ?? '{}');
      return decoded is Map<String, dynamic> ? decoded : const {};
    } catch (_) {
      return const {};
    }
  }

  Future<void> saveSettings(Map<String, dynamic> settings) =>
      _storage.write(key: _settingsKey, value: jsonEncode(settings));

  Future<List<SignalSample>> loadHistory() async {
    try {
      final decoded = jsonDecode(await _storage.read(key: _historyKey) ?? '[]');
      return [for (final row in decoded as List) SignalSample.fromJson(row as List)];
    } catch (_) {
      return const [];
    }
  }

  Future<void> saveHistory(List<SignalSample> history) =>
      _storage.write(key: _historyKey, value: jsonEncode(history));

  Future<String?> detectWifiGateway() async {
    try {
      final gw = await NetworkInfo().getWifiGatewayIP();
      if (gw != null && gw.trim().isNotEmpty) return gw.trim();
    } catch (_) {}
    return null;
  }

  /// Allowlist-only diagnostic report (strips passwords, tokens, cell IDs, MACs).
  static String buildRedactedReport({
    required String model,
    UnifiedSignal? signal,
    Map<String, String> deviceInfo = const {},
  }) {
    final buf = StringBuffer()
      ..writeln('=== Mawja (phone) $appVersion diagnostic report ===')
      ..writeln('Model: $model')
      ..writeln('DeviceInfo: ${deviceInfo['model_name'] ?? ''} ${deviceInfo['software_version'] ?? ''}'.trim())
      ..writeln('Tech: ${signal?.techBadge ?? '--'}')
      ..writeln('Band: ${signal?.bandDisplay ?? '--'}')
      ..writeln('4G: RSRP=${signal?.rsrp4g ?? '--'} SINR=${signal?.sinr4g ?? '--'} RSRQ=${signal?.rsrq4g ?? '--'}')
      ..writeln('5G: RSRP=${signal?.rsrp5g ?? '--'} SINR=${signal?.sinr5g ?? '--'} RSRQ=${signal?.rsrq5g ?? '--'}')
      ..writeln('Cell: (hidden)');
    return buf.toString();
  }
}
