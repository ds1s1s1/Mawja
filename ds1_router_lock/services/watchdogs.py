"""Safe-Lock dead-man's switch & multi-vendor Band Guard drift checks."""

from ..signal_utils import band_mask, hex_to_band_numbers


def snapshot_band_state(engine, client):
    """Capture current router band/mode configuration prior to a lock mutation."""
    if client is None:
        return None
    try:
        if engine == 'tplink':
            info = client.get_band_search_info() or {}
            sel_4g = [int(x) for x in (info.get('sel_4g') or []) if str(x).isdigit()]
            sel_5g = [int(x) for x in (info.get('sel_5g') or []) if str(x).isdigit()]
            selected_mode = str(info.get('selected_mode', '1')).strip()
            if not selected_mode:  # the read failed, which does not mean automatic
                return None
            net_mode = str(info.get('network_mode', '5G/4G')).strip() or '5G/4G'
            lte_hex = 'AUTO' if (selected_mode == '1' or not sel_4g) else f'{band_mask(sel_4g):X}'
            return {
                'engine': 'tplink',
                'lte_hex': lte_hex,
                'mode': net_mode,
                'nr_bands': sel_5g if selected_mode == '2' else [],
            }
        if engine in ('huawei', 'zte'):
            lock = client.get_band_lock()
            return {'engine': engine, **lock} if lock else None
    except Exception:
        return None
    return None


def verify_or_revert_band_lock(
    engine,
    client,
    snapshot,
    *,
    require_nr=False,
    timeout=15.0,
    poll_interval=1.0,
    apply_fn=None,
):
    """Verify router attached cleanly after lock; revert to snapshot inside try/finally on failure."""
    if client is None or not hasattr(client, 'wait_for_attach'):
        return {'ok': True, 'reverted': False, 'reason': ''}

    attached = False
    reverted = False
    reason = ''
    try:
        res = client.wait_for_attach(require_nr=require_nr, timeout=timeout, poll_interval=poll_interval)
        if res.get('connected') and (not require_nr or res.get('nr_attached')):
            attached = True
            return {'ok': True, 'reverted': False, 'reason': ''}
        if not res.get('connected'):
            reason = f"connectStatus={res.get('connect_status') or 'disconnected'}"
        else:
            reason = '5G NR did not attach within Safe-Lock timeout'
    except Exception as exc:
        reason = str(exc)
    finally:
        if not attached and snapshot and callable(apply_fn):
            try:
                apply_fn(
                    snapshot['lte_hex'],
                    snapshot['mode'],
                    snapshot.get('nr_bands') or [],
                )
                reverted = True
            except Exception as exc:
                reason = f'{reason}; revert failed: {exc}'

    return {'ok': False, 'reverted': reverted, 'reason': reason}


def check_band_guard_drift(engine, client, locked_hex, locked_nr_list):
    """Return True if the router's active band lock drifted away from the expected target."""
    target_hex = str(locked_hex or 'AUTO').strip().upper().replace('0X', '')
    if target_hex == 'AUTO' and not (locked_nr_list or []):
        return False

    if engine == 'huawei' and client is not None:
        lock = client.get_band_lock()
        if client.cell_locked:  # stricter than the bands, and locking them again would remove it
            return False
        # More than 8 bands read back as "everything", so there is nothing to compare
        if 0 < len(locked_nr_list or []) <= 8:
            nr = set(lock['nr_bands'])
            # A router without one of the bands leaves it out, which is not a change
            if not nr or not nr <= set(locked_nr_list):
                return True
        if target_hex == 'AUTO':
            return False
        return lock['lte_hex'] == 'AUTO' or int(lock['lte_hex'], 16) != int(target_hex, 16)

    if engine == 'zte' and client is not None:
        lock = client.get_band_lock()
        return bool(lock) and lock['lte_hex'] != (target_hex if target_hex == 'AUTO' else f'{int(target_hex, 16):X}')

    if engine == 'tplink' and client is not None:
        info = client.get_band_search_info() or {}
        if str(info.get('selected_mode', '')).strip() == '1':
            return True
        expected_4g = sorted(str(b) for b in hex_to_band_numbers(target_hex))
        expected_5g = sorted(str(n) for n in (locked_nr_list or []))
        actual_4g = sorted(str(b) for b in (info.get('sel_4g') or []))
        actual_5g = sorted(str(n) for n in (info.get('sel_5g') or []))
        return (expected_4g != actual_4g) or (expected_5g != actual_5g)

    return False
