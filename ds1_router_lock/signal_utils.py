"""Helpers for signal readings and LTE band masks."""

import re
import socket

from .constants import COLOR_DANGER, COLOR_SUCCESS, COLOR_WARN
from .i18n import tr

# Masks that firmwares use to mean "all bands"
# Note: 7A0080800D5 is a specific 12-band LTE set (B1/3/5/7/8/20/28/38/40/41/42/43), not Auto.
AUTO_MASKS = ('AUTO', '7FFFFFFFFFFFFFFF', '0XA3E2AB0908DF')


def plain_digits(text):
    """An Arabic keyboard may type ١٢٣٤. A SIM or router counts that as a wrong PIN, so send 1234."""
    return ''.join(str(int(c)) if c.isdecimal() else c for c in str(text or '').strip())


def parse_db_num(value):
    """'-97dBm' -> -97, '-11.5dB' -> -11.5. Returns -999 when there is no number."""
    if not value:
        return -999
    match = re.search(r'(-?\d+(?:\.\d+)?)', str(value))
    if not match:
        return -999
    num = float(match.group(1))
    return int(num) if num.is_integer() else num


def band_mask(bands):
    """[1, 3] -> 0b101. Bit n-1 is set for band n."""
    mask = 0
    for band in bands:
        mask |= 1 << (int(band) - 1)
    return mask


def hex_to_band_numbers(lte_hex):
    """'5' -> [1, 3]. Auto masks give an empty list."""
    if not lte_hex or str(lte_hex).upper() in AUTO_MASKS:
        return []
    try:
        value = int(str(lte_hex).strip().upper().replace('0X', ''), 16)
    except ValueError:
        return []
    return [band for band in range(1, value.bit_length() + 1) if value & (1 << (band - 1))]


def local_ip_towards(router_ip='192.168.1.1'):
    """The PC's address on the router's network."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1.0)
        sock.connect((router_ip, 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return '192.168.1.100'


def describe_tower(rsrp, rsrq, sinr, connected=False):
    """Rough guess at tower distance and congestion from the signal values.

    Returns (distance text, congestion text, color, level). level is 'high',
    'medium' or 'low', or None when there is no reading yet.
    """
    if rsrp <= -140:
        if connected:
            return tr('Connected to the modem'), tr('Waiting for tower data...'), COLOR_SUCCESS, None
        return tr('Not connected'), tr('No signal'), '#64748b', None

    if rsrp >= -84:
        distance = tr('Tower very close')
    elif rsrp >= -94:
        distance = tr('Tower fairly close')
    elif rsrp >= -104:
        distance = tr('Tower at medium distance')
    else:
        distance = tr('Tower far away')

    if (rsrq != -999 and rsrq <= -14) or (sinr != -999 and sinr <= 2):
        return distance, tr('Very congested, heavy load'), COLOR_DANGER, 'high'
    if (rsrq != -999 and rsrq <= -11) or (sinr != -999 and sinr < 10):
        return distance, tr('Moderately congested'), COLOR_WARN, 'medium'
    return distance, tr('Not congested, very fast'), COLOR_SUCCESS, 'low'
