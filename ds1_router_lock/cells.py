"""Turn raw cell numbers into something readable: eNodeB and sector, carrier frequency, operator."""

# 3GPP TS 36.101 table 5.7.3-1: band -> (lowest downlink MHz, first downlink EARFCN, last)
LTE_DL_BANDS = {
    1: (2110, 0, 599), 2: (1930, 600, 1199), 3: (1805, 1200, 1949), 4: (2110, 1950, 2399),
    5: (869, 2400, 2649), 7: (2620, 2750, 3449), 8: (925, 3450, 3799), 11: (1475.9, 4750, 4949),
    12: (729, 5010, 5179), 13: (746, 5180, 5279), 14: (758, 5280, 5379), 17: (734, 5730, 5849),
    18: (860, 5850, 5999), 19: (875, 6000, 6149), 20: (791, 6150, 6449), 21: (1495.9, 6450, 6599),
    25: (1930, 8040, 8689), 26: (859, 8690, 9039), 28: (758, 9210, 9659), 29: (717, 9660, 9769),
    30: (2350, 9770, 9869), 32: (1452, 9920, 10359), 34: (2010, 36200, 36349), 38: (2570, 37750, 38249),
    39: (1880, 38250, 38649), 40: (2300, 38650, 39649), 41: (2496, 39650, 41589), 42: (3400, 41590, 43589),
    43: (3600, 43590, 45589), 46: (5150, 46790, 54539), 48: (3550, 55240, 56739),
    66: (2110, 66436, 67335), 71: (617, 68586, 68935),
}

# Saudi networks first (the only ones this app was tested on), then the rest of the GCC
OPERATORS = {
    '42001': 'STC', '42003': 'Mobily', '42004': 'Zain KSA', '42005': 'Virgin Mobile KSA', '42006': 'Lebara KSA',
    '42402': 'Etisalat UAE', '42403': 'du', '41902': 'Zain Kuwait', '41903': 'Ooredoo Kuwait', '41904': 'stc Kuwait',
    '42601': 'Batelco', '42602': 'Zain Bahrain', '42604': 'stc Bahrain', '42701': 'Ooredoo Qatar',
    '42702': 'Vodafone Qatar', '42202': 'Omantel', '42203': 'Ooredoo Oman',
}


def lte_frequency(earfcn):
    """1300 -> (3, 1815.0). None for a number outside the LTE table."""
    try:
        n = int(str(earfcn).strip())
    except ValueError:
        return None
    for band, (low, first, last) in LTE_DL_BANDS.items():
        if first <= n <= last:
            return band, round(low + 0.1 * (n - first), 1)
    return None


def nr_frequency(arfcn):
    """640704 -> 3610.56 MHz, from the global raster in 3GPP TS 38.104 section 5.4.2.1."""
    try:
        n = int(str(arfcn).strip())
    except ValueError:
        return None
    if 0 < n < 600000:
        return round(n * 0.005, 2)
    if n <= 2016666 and n >= 600000:
        return round(3000 + 0.015 * (n - 600000), 2)
    return None


def split_lte_cell(cell_id):
    """The 28-bit LTE cell identity is a 20-bit eNodeB number followed by an 8-bit sector."""
    text = str(cell_id or '').strip()
    try:
        value = int(text, 10) if text.isdigit() else int(text, 16)
    except ValueError:
        return None
    if not 256 <= value < 1 << 28:
        return None
    return {'enb': value >> 8, 'sector': value & 0xFF}


def operator_name(plmn):
    return OPERATORS.get(str(plmn or '').strip(), '')


def describe_cell(signal):
    """Extra fields for one signal reading. Anything unknown is left out."""
    out = {}
    cell = split_lte_cell(signal.get('cell_id'))
    if cell:
        out.update(cell)
    lte = lte_frequency((signal.get('lte_pcell') or {}).get('arfcn') or signal.get('earfcn'))
    if lte:
        out['lte_mhz'] = lte[1]
    nr = nr_frequency((signal.get('nr_pcell') or {}).get('arfcn'))
    if nr:
        out['nr_mhz'] = nr
    name = operator_name(signal.get('plmn')) or str(signal.get('isp_name') or '').strip()
    if name:
        out['operator'] = name
    return out
