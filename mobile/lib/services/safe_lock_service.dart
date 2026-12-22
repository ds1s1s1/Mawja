/// Safe-Lock: puts the previous bands back when the modem gets no data connection after a lock.
library;

import '../routers/router_models.dart';

enum SafeLockOutcome { attached, reverted, revertFailed }

class SafeLockService {
  const SafeLockService({
    this.settle = const Duration(seconds: 3),
    this.timeout = const Duration(seconds: 25),
    this.interval = const Duration(seconds: 2),
  });

  /// Right after a band change the router can still report the old connection.
  final Duration settle;
  final Duration timeout;
  final Duration interval;

  Future<SafeLockOutcome> verifyOrRevert(RouterController controller, BandLock previous) async {
    await Future<void>.delayed(settle);
    if (await pollUntil(controller.isAttached, timeout: timeout, interval: interval)) return SafeLockOutcome.attached;

    for (var attempt = 0; attempt < 3; attempt++) {
      try {
        await controller.applyBands(lteHex: previous.lteHex, nrBands: previous.nrBands, mode: previous.mode);
        return SafeLockOutcome.reverted;
      } catch (_) {
        await Future<void>.delayed(interval);
      }
    }
    return SafeLockOutcome.revertFailed;
  }
}
