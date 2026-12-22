/// Safe-Lock dead-man's switch: auto-reverts dead band locks when the router fails to re-attach.
library;

import '../routers/router_models.dart';

class SafeLockResult {
  const SafeLockResult({
    required this.ok,
    required this.reverted,
    required this.message,
  });

  final bool ok;
  final bool reverted;
  final String message;
}

class SafeLockService {
  Future<SafeLockResult> verifyOrRevertBandLock({
    required RouterController controller,
    required Future<bool> Function() waitForAttach,
    required String prevLteHex,
    List<int> prevNrBands = const [],
    String prevMode = '00',
  }) async {
    final attached = await waitForAttach();
    if (attached) {
      return const SafeLockResult(
        ok: true,
        reverted: false,
        message: 'Safe-Lock verified connection after band change.',
      );
    }

    try {
      await controller.applyBands(lteHex: prevLteHex, nrBands: prevNrBands, mode: prevMode);
      return const SafeLockResult(
        ok: false,
        reverted: true,
        message: 'Router failed to attach; Safe-Lock reverted to previous bands.',
      );
    } catch (e) {
      return SafeLockResult(
        ok: false,
        reverted: false,
        message: 'Safe-Lock revert failed: $e',
      );
    }
  }
}
