/// Domain models and abstract RouterController contract for TP-Link, Huawei/Brovi, and ZTE.
library;

import 'package:flutter/foundation.dart';

import '../core/constants.dart';
import 'tplink_ex_crypto.dart' show hexToBandNumbers;

/// Band selection as the router stores it. `lteHex` is 'AUTO' when LTE is unrestricted.
@immutable
class BandLock {
  const BandLock({this.lteHex = 'AUTO', this.nrBands = const [], this.mode = '00'});

  final String lteHex;
  final List<int> nrBands;
  final String mode;

  List<int> get lteBands => hexToBandNumbers(lteHex);
  bool get isAuto => lteHex.trim().toUpperCase() == 'AUTO' && nrBands.isEmpty;

  @override
  bool operator ==(Object other) =>
      other is BandLock &&
      other.mode == mode &&
      listEquals(other.lteBands, lteBands) &&
      setEquals(other.nrBands.toSet(), nrBands.toSet());

  @override
  int get hashCode => Object.hash(mode, Object.hashAll(lteBands), Object.hashAllUnordered(nrBands.toSet()));

  @override
  String toString() {
    final bands = [...lteBands.map((b) => 'B$b'), ...nrBands.map((n) => 'n$n')];
    // Huawei reports "no lock" as a mask with every band in it.
    if (bands.length > 12) return '${lteBands.length}× 4G + ${nrBands.length}× 5G';
    return bands.isEmpty ? 'auto' : bands.join(' + ');
  }
}

class SmsMessage {
  const SmsMessage({
    required this.id,
    required this.phone,
    required this.date,
    required this.content,
    this.unread = false,
  });

  final String id;
  final String phone;
  final String date;
  final String content;
  final bool unread;
}

class CarrierCell {
  const CarrierCell({
    required this.bandLabel,
    this.dlBwMhz,
    this.pci,
    this.arfcn,
    this.rsrp,
    this.rsrq,
    this.sinr,
    this.ri,
    this.cqi,
    this.downMcs,
    this.downlinkMod,
  });

  final String bandLabel;
  final int? dlBwMhz;
  final String? pci;
  final String? arfcn;
  final String? rsrp;
  final String? rsrq;
  final String? sinr;
  final String? ri;
  final String? cqi;
  final String? downMcs;
  final String? downlinkMod;
}

class RouterCapabilities {
  const RouterCapabilities({
    required this.cellLock,
    required this.dmzUpnp,
    required this.simPinWrite,
    required this.nativeBandScan,
    required this.neighbors,
    required this.fullconeNat,
    required this.wifi5ghz,
    required this.iqosCheck,
    this.cellLockReason = '',
    this.dmzUpnpReason = '',
    this.simPinReason = '',
    this.antennaModes = const ['internal', 'external'],
  });

  final bool cellLock;
  final bool dmzUpnp;
  final bool simPinWrite;
  final bool nativeBandScan;
  final bool neighbors;
  final bool fullconeNat;
  final bool wifi5ghz;
  final bool iqosCheck;
  final String cellLockReason;
  final String dmzUpnpReason;
  final String simPinReason;
  final List<String> antennaModes;
}

class UnifiedSignal {
  const UnifiedSignal({
    required this.bandDisplay,
    required this.rsrp4g,
    required this.rsrq4g,
    required this.sinr4g,
    required this.rsrp5g,
    required this.rsrq5g,
    required this.sinr5g,
    required this.isEndc,
    required this.techBadge,
    this.cellId = '--',
    this.pci = '--',
    this.earfcn = '--',
    this.rxBytesPerSec = 0,
    this.txBytesPerSec = 0,
    this.ltePcell,
    this.lteScells = const [],
    this.nrPcell,
    this.nrScells = const [],
  });

  final String bandDisplay;
  final String rsrp4g;
  final String rsrq4g;
  final String sinr4g;
  final String rsrp5g;
  final String rsrq5g;
  final String sinr5g;
  final bool isEndc;
  final String techBadge;
  final String cellId;
  final String pci;
  final String earfcn;
  final int rxBytesPerSec;
  final int txBytesPerSec;
  final CarrierCell? ltePcell;
  final List<CarrierCell> lteScells;
  final CarrierCell? nrPcell;
  final List<CarrierCell> nrScells;
}

abstract class RouterController {
  RouterEngineType get engineType;
  RouterCapabilities get capabilities;

  Future<void> connect();
  Future<UnifiedSignal> getSignal();
  /// False when the 4G bands were locked but this router has no 5G band lock.
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'});

  /// Reads the lock the router holds now, or null when the firmware does not expose it.
  Future<BandLock?> getBandLock();

  /// True when the modem has a data connection.
  Future<bool> isAttached();

  /// Drops and restores mobile data. False when it did not come back in time.
  Future<bool> reattachWan();

  Future<void> lockCell({required String pci, required String earfcn, bool enable = true});
  Future<void> setAntennaMode(String mode);
  Future<List<SmsMessage>> getSms();
  Future<void> deleteSms(String id);
  Future<void> close();
}

/// Remembers that the router refused the password. Every refresh would otherwise log in again with it,
/// and a few of those lock the account. A new controller, made by pressing Connect, starts fresh.
class LoginLatch {
  Object? _refusal;

  Future<void> run(Future<void> Function() login, {required bool Function(Object error) isRefusal}) async {
    if (_refusal case final refusal?) throw refusal;
    try {
      await login();
    } catch (e) {
      if (isRefusal(e)) _refusal = e;
      rethrow;
    }
  }
}

/// Switches mobile data off, waits, then on again. The "on" half always runs, with retries:
/// an error in between must not leave the house without internet.
Future<void> toggleMobileData({
  required Future<void> Function(bool on) set,
  required Future<void> Function() waitForDrop,
  Duration retryDelay = const Duration(seconds: 2),
}) async {
  Object? offError;
  try {
    await set(false);
  } catch (e) {
    offError = e; // a timed-out "off" may still have reached the router
  }
  if (offError == null) {
    try {
      await waitForDrop();
    } catch (_) {}
  }
  for (var attempt = 1; ; attempt++) {
    try {
      await set(true);
      break;
    } catch (_) {
      if (attempt == 4) rethrow;
      await Future<void>.delayed(retryDelay);
    }
  }
  if (offError != null) throw offError;
}

/// Polls [check] until it is true or [timeout] passes. Read errors count as "not yet".
Future<bool> pollUntil(
  Future<bool> Function() check, {
  required Duration timeout,
  Duration interval = const Duration(seconds: 1),
}) async {
  final sw = Stopwatch()..start();
  while (true) {
    try {
      if (await check()) return true;
    } catch (_) {}
    if (sw.elapsed >= timeout) return false;
    await Future<void>.delayed(interval);
  }
}
