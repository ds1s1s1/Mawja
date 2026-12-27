"""Supported router models, band tables, presets and UI colors."""

from .i18n import tr_noop

APP_NAME = 'Mawja'
REPO_URL = 'https://github.com/ds1s1s1/Mawja'
ISSUES_URL = REPO_URL + '/issues/new'
# Optional HTTPS ingest endpoint for opt-in crash/diagnostic telemetry.
# Overridable via DS1_TELEMETRY_URL; empty string disables sending cleanly.
TELEMETRY_ENDPOINT_URL = ''

# Elevated obsidian/slate dark theme palette
COLOR_BG = '#080C14'
COLOR_CARD = '#101726'
COLOR_CARD_ALT = '#151F32'
COLOR_BORDER = '#1E2C44'
COLOR_SURFACE_MUTED = '#1E293B'
COLOR_LOG_BG = '#060911'
COLOR_ACCENT = '#2563EB'
COLOR_ACCENT_HOVER = '#1D4ED8'
COLOR_5G = '#22D3EE'
COLOR_LTE = '#38BDF8'
COLOR_SUCCESS = '#10B981'
COLOR_SUCCESS_HOVER = '#059669'
COLOR_WARN = '#F59E0B'
COLOR_DANGER = '#F43F5E'
COLOR_TEXT_MAIN = '#F8FAFC'
COLOR_TEXT_MUTED = '#94A3B8'

# Per-model settings:
#   type        how we talk to it: tplink, zte, huawei_std or brovi_new
#   default_ip  usual LAN address
#   auto_hex    LTE band mask the firmware uses for "all bands"
#   net_band    NetworkBand value sent along with net-mode requests
#   nr_auto     NR band mask for "all 5G bands"
ROUTER_MODELS = {
    'TP-Link Archer NX600 (5G)': {'type': 'tplink', 'default_ip': '192.168.1.1', 'auto_hex': 'AUTO', 'net_band': '0', 'nr_auto': 'AUTO'},
    'TP-Link Archer NX200 v2.0 (5G)': {'type': 'tplink', 'default_ip': '192.168.1.1', 'auto_hex': 'AUTO', 'net_band': '0', 'nr_auto': 'AUTO'},
    'TP-Link Archer NX200 / NX210 (5G)': {'type': 'tplink', 'default_ip': '192.168.1.1', 'auto_hex': 'AUTO', 'net_band': '0', 'nr_auto': 'AUTO'},
    'TP-Link Archer NX510v / Deco X50-5G': {'type': 'tplink', 'default_ip': '192.168.1.1', 'auto_hex': 'AUTO', 'net_band': '0', 'nr_auto': 'AUTO'},
    'TP-Link Archer MR600 / MR400 (4G+)': {'type': 'tplink', 'default_ip': '192.168.1.1', 'auto_hex': 'AUTO', 'net_band': '0', 'nr_auto': 'AUTO'},
    'Brovi H155-383 (5G)': {'type': 'brovi_new', 'default_ip': '192.168.8.1', 'auto_hex': '7a0080800d5', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Brovi H153-381 (5G)': {'type': 'brovi_new', 'default_ip': '192.168.8.1', 'auto_hex': '7a0080800d5', 'net_band': '0', 'nr_auto': '7fffffffffffffff'},
    'Brovi H155-381 (5G)': {'type': 'brovi_new', 'default_ip': '192.168.8.1', 'auto_hex': '7a0080800d5', 'net_band': '0', 'nr_auto': '7fffffffffffffff'},
    'Brovi H155-382 (5G)': {'type': 'brovi_new', 'default_ip': '192.168.8.1', 'auto_hex': '7a0080800d5', 'net_band': '0', 'nr_auto': '7fffffffffffffff'},
    'Brovi H158-381 (5G Pro)': {'type': 'brovi_new', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '0', 'nr_auto': '7fffffffffffffff'},
    'Huawei H138-380 (CPE Pro 3 5G)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Huawei H122-373 (CPE Pro 2 5G)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Huawei H112-370 (CPE Pro 5G)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Huawei H112-372 (CPE Pro 5G)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Huawei H312-371 (5G Outdoor)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '7fffffffffffffff'},
    'Huawei B818-263 (4G+ Cat19)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '0'},
    'Huawei B628 / B535 / B715 (4G+)': {'type': 'huawei_std', 'default_ip': '192.168.8.1', 'auto_hex': '7fffffffffffffff', 'net_band': '3fffffff', 'nr_auto': '0'},
    'ZTE MC801A / MC801A1 (5G)': {'type': 'zte', 'default_ip': '192.168.0.1', 'auto_hex': '0xA3E2AB0908DF', 'net_band': '0', 'nr_auto': '0'},
    'ZTE MC888 / MC888 Pro (5G)': {'type': 'zte', 'default_ip': '192.168.0.1', 'auto_hex': '0xA3E2AB0908DF', 'net_band': '0', 'nr_auto': '0'},
    'ZTE MC889 (5G Outdoor)': {'type': 'zte', 'default_ip': '192.168.0.1', 'auto_hex': '0xA3E2AB0908DF', 'net_band': '0', 'nr_auto': '0'},
    'ZTE MU5001 / MU5120 (5G MiFi)': {'type': 'zte', 'default_ip': '192.168.0.1', 'auto_hex': '0xA3E2AB0908DF', 'net_band': '0', 'nr_auto': '0'},
}

# (bands, LTE band mask, description). Includes common EU/UK, Asia, North America
# and Middle East combinations. Manual band selection supports all router bands.
BAND_PRESETS = [
    ('B1 + B3 + B7 + n78', '45', tr_noop('EU / UK / Asia 5G NSA high-speed CA')),
    ('B3 + B20 + n78', '80004', tr_noop('EU / UK 5G NSA balanced speed and range')),
    ('B1 + B3 + B7 + B20', '80045', tr_noop('EU / UK 4-band 4G+ CA')),
    ('B2 + B4 + B12', '80a', tr_noop('North America 3-band 4G+ CA')),
    ('B20 only', '80000', tr_noop('800 MHz for long range (EU / UK)')),
    ('B3 + n77 + n78', '4', tr_noop('Fastest 5G download on STC (349-378 Mbps verified)')),
    ('B1 + B3 + B40 + n77 + n78', '8000000005', tr_noop('High-balance 5G CA with low bufferbloat')),
    ('B28 + B3 + n40 + n77 + n78', '8000004', tr_noop('5G CA preserving high upload with B28 anchor')),
    ('B20 + B38 + B41 + n77 + n41', '12000080000', tr_noop('Mobily 5G high-capacity CA')),
    ('B1 + B3', '5', tr_noop('Balanced 2-band CA for gaming')),
    ('B1 + B3 + B28', '8000005', tr_noop('3-band CA, all-round')),
    ('B1 + B3 + B40', '8000000005', tr_noop('3-band CA for high speeds')),
    ('B1 + B3 + B40 + B28', '8008000005', tr_noop('4-band CA, maximum speed')),
    ('B1 + B3 + B38 + B41', '12000000005', tr_noop('4-band CA (Mobily)')),
    ('B1 + B3 + B8', '85', tr_noop('Stable 3-band CA')),
    ('B3 only', '4', tr_noop('1800 MHz only, most stable ping')),
    ('B1 only', '1', tr_noop('2100 MHz only')),
    ('B28 only', '8000000', tr_noop('700 MHz for long range')),
    ('Auto', 'AUTO', tr_noop('All bands and CA, automatic')),
]

# Explicit 5G NR band lists paired with 4G+5G presets (never wipes NR bands when mode='00')
BAND_PRESET_NR_BANDS = {
    'B1 + B3 + B7 + n78': [78],
    'B3 + B20 + n78': [78],
    'B3 + n77 + n78': [77, 78],
    'B1 + B3 + B40 + n77 + n78': [77, 78],
    'B28 + B3 + n40 + n77 + n78': [40, 77, 78],
    'B20 + B38 + B41 + n77 + n41': [41, 77],
}

INDIVIDUAL_4G_BANDS = {
    'B1 (2100)': 1, 'B3 (1800)': 3, 'B5 (850)': 5, 'B7 (2600)': 7, 'B8 (900)': 8,
    'B20 (800)': 20, 'B28 (700)': 28, 'B38 (2600)': 38, 'B40 (2300)': 40, 'B41 (2500)': 41,
}

INDIVIDUAL_5G_BANDS = {
    'n1': 1, 'n3': 3, 'n28': 28, 'n38': 38, 'n40': 40, 'n41': 41, 'n77': 77, 'n78': 78,
}

# Bands used outside the Gulf. Hidden behind "More bands" in the UI.
EXTRA_4G_BANDS = (2, 4, 12, 13, 17, 18, 19, 25, 26, 32, 34, 39, 42, 43, 66, 71)
EXTRA_5G_BANDS = (2, 5, 7, 8, 12, 20, 25, 66, 71, 75, 79)

# (label, band number, LTE band mask) tried one by one during the tower scan
RADAR_SCAN_BANDS = [
    ('B3 (1800 MHz)', '3', '4'),
    ('B1 (2100 MHz)', '1', '1'),
    ('B28 (700 MHz)', '28', '8000000'),
    ('B8 (900 MHz)', '8', '80'),
    ('B40 (2300 MHz)', '40', '8000000000'),
    ('B38 (2600 MHz)', '38', '2000000000'),
    ('B41 (2500 MHz)', '41', '10000000000'),
]

PING_SERVERS = {
    'Cloudflare Global (1.1.1.1)': '1.1.1.1',
    'Google Global DNS (8.8.8.8)': '8.8.8.8',
    'Quad9 Global (9.9.9.9)': '9.9.9.9',
    'OpenDNS Global (208.67.222.222)': '208.67.222.222',
    'Valve Europe (155.133.248.34)': '155.133.248.34',
    'AWS Bahrain Gaming (15.185.32.254)': '15.185.32.254',
}

# (code sent to the router, description)
NETWORK_MODES = [
    ('00', tr_noop('5G and 4G')),
    ('03', tr_noop('4G only')),
    ('08', tr_noop('5G SA only')),
]

# (name, canonical key, description) — mapped per router family in the backend
ANTENNA_MODES = [
    ('Auto', 'auto', tr_noop('Automatic')),
    ('External', 'external', tr_noop('External antenna')),
    ('Internal', 'internal', tr_noop('Internal antenna')),
    ('MIX', 'mix', tr_noop('Internal + external')),
]

# (primary DNS, secondary DNS, description). None switches back to DHCP.
DNS_PRESETS = [
    (None, None, tr_noop("Back to the router's default")),
    ('208.67.222.222', '208.67.220.220', tr_noop('OpenDNS, fast regional resolution')),
    ('9.9.9.9', '149.112.112.112', tr_noop('Quad9, blocks malicious sites')),
    ('1.1.1.1', '1.0.0.1', tr_noop('Cloudflare, fast for gaming')),
    ('8.8.8.8', '8.8.4.4', tr_noop('Google, stable worldwide')),
]
