/// Domain models and abstract RouterController contract for TP-Link, Huawei/Brovi, and ZTE.
library;

import '../core/constants.dart';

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
  Future<bool> applyBands({required String lteHex, List<int> nrBands = const [], String mode = '00'});
  Future<bool> reattachWan();
  Future<void> close();
}
