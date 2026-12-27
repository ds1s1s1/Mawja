"""Global MCC/MNC (PLMN) carrier lookup and starting 4G/5G band suggestions.

Band lists reflect commonly deployed 3GPP bands per carrier/region as a
starting point only. Actual availability varies by tower, plan and firmware.
"""

from __future__ import annotations

import re

# (carrier_name, country_code, region_label, suggested_4g_bands, suggested_5g_bands)
PLMN_TABLE: dict[str, tuple[str, str, str, list[int], list[int]]] = {
    # United Kingdom
    '23415': ('Vodafone UK', 'GB', 'EU/UK', [1, 3, 7, 20], [78]),
    '23430': ('EE UK', 'GB', 'EU/UK', [1, 3, 7, 20], [78]),
    '23433': ('EE UK', 'GB', 'EU/UK', [1, 3, 7, 20], [78]),
    '23434': ('EE UK', 'GB', 'EU/UK', [1, 3, 7, 20], [78]),
    '23410': ('O2 UK', 'GB', 'EU/UK', [1, 3, 20], [78]),
    '23420': ('Three UK', 'GB', 'EU/UK', [1, 3, 20], [78]),
    # Germany
    '26201': ('Telekom DE', 'DE', 'EU/UK', [1, 3, 7, 20], [78]),
    '26202': ('Vodafone DE', 'DE', 'EU/UK', [1, 3, 7, 20], [78]),
    '26203': ('O2 DE', 'DE', 'EU/UK', [1, 3, 7, 20], [78]),
    '26207': ('O2 DE', 'DE', 'EU/UK', [1, 3, 7, 20], [78]),
    # France
    '20801': ('Orange FR', 'FR', 'EU/UK', [1, 3, 7, 20], [78]),
    '20810': ('SFR FR', 'FR', 'EU/UK', [1, 3, 7, 20], [78]),
    '20815': ('Free Mobile FR', 'FR', 'EU/UK', [3, 7, 28], [78]),
    '20820': ('Bouygues FR', 'FR', 'EU/UK', [1, 3, 7, 20], [78]),
    # Spain
    '21401': ('Vodafone ES', 'ES', 'EU/UK', [1, 3, 7, 20], [78]),
    '21403': ('Orange ES', 'ES', 'EU/UK', [1, 3, 7, 20], [78]),
    '21404': ('Yoigo ES', 'ES', 'EU/UK', [1, 3, 7], [78]),
    '21407': ('Movistar ES', 'ES', 'EU/UK', [1, 3, 7, 20], [78]),
    # Italy
    '22201': ('TIM IT', 'IT', 'EU/UK', [1, 3, 7, 20], [78]),
    '22210': ('Vodafone IT', 'IT', 'EU/UK', [1, 3, 7, 20], [78]),
    '22288': ('WindTre IT', 'IT', 'EU/UK', [1, 3, 7, 20], [78]),
    '22250': ('Iliad IT', 'IT', 'EU/UK', [1, 3, 7, 28], [78]),
    # Netherlands
    '20404': ('Vodafone NL', 'NL', 'EU/UK', [1, 3, 7, 20], [78]),
    '20408': ('KPN NL', 'NL', 'EU/UK', [1, 3, 7, 20], [78]),
    '20416': ('Odido NL', 'NL', 'EU/UK', [1, 3, 7, 20], [78]),
    # Poland
    '26001': ('Plus PL', 'PL', 'EU/UK', [1, 3, 7, 20], [41]),
    '26002': ('T-Mobile PL', 'PL', 'EU/UK', [1, 3, 7, 20], [78]),
    '26003': ('Orange PL', 'PL', 'EU/UK', [1, 3, 7, 20], [78]),
    '26006': ('Play PL', 'PL', 'EU/UK', [1, 3, 7, 20], [78]),
    # North America
    '310260': ('T-Mobile US', 'US', 'NA', [2, 12, 66], [41, 71]),
    '310240': ('T-Mobile US', 'US', 'NA', [2, 12, 66], [41, 71]),
    '310490': ('T-Mobile US', 'US', 'NA', [2, 12, 66], [41, 71]),
    '310410': ('AT&T US', 'US', 'NA', [2, 12, 66], [77]),
    '310150': ('AT&T US', 'US', 'NA', [2, 12, 66], [77]),
    '311480': ('Verizon US', 'US', 'NA', [2, 4, 13, 66], [77]),
    '302220': ('Telus CA', 'CA', 'NA', [2, 4, 7, 66], [78]),
    '302610': ('Bell CA', 'CA', 'NA', [2, 4, 7, 66], [78]),
    '302720': ('Rogers CA', 'CA', 'NA', [2, 4, 7, 66], [78]),
    # Oceania & Asia
    '50501': ('Telstra AU', 'AU', 'APAC', [1, 3, 7, 28], [78]),
    '50502': ('Optus AU', 'AU', 'APAC', [1, 3, 7, 28], [78]),
    '50503': ('Vodafone AU', 'AU', 'APAC', [1, 3, 28], [78]),
    '44010': ('NTT Docomo JP', 'JP', 'APAC', [1, 3, 19], [78, 79]),
    '44020': ('SoftBank JP', 'JP', 'APAC', [1, 3, 8], [77]),
    '44050': ('au (KDDI) JP', 'JP', 'APAC', [1, 18, 28], [77, 78]),
    '45005': ('SK Telecom KR', 'KR', 'APAC', [1, 3, 5, 7], [78]),
    '45008': ('KT KR', 'KR', 'APAC', [1, 3, 8], [78]),
    '45006': ('LG U+ KR', 'KR', 'APAC', [1, 5, 7], [78]),
    '40445': ('Airtel IN', 'IN', 'APAC', [1, 3, 8, 40], [78]),
    '40410': ('Airtel IN', 'IN', 'APAC', [1, 3, 8, 40], [78]),
    '405854': ('Jio IN', 'IN', 'APAC', [3, 5, 40], [28, 78]),
    '405874': ('Jio IN', 'IN', 'APAC', [3, 5, 40], [28, 78]),
    # Middle East & North Africa
    '42001': ('STC', 'SA', 'ME', [1, 3, 40], [77, 78]),
    '42003': ('Mobily', 'SA', 'ME', [1, 3, 38, 41], [41, 77]),
    '42004': ('Zain KSA', 'SA', 'ME', [1, 3, 20], [41, 78]),
    '42402': ('e& (Etisalat)', 'AE', 'ME', [1, 3, 20], [78]),
    '42403': ('du', 'AE', 'ME', [1, 3, 20], [78]),
    '41902': ('Zain KW', 'KW', 'ME', [1, 3, 20], [78]),
    '41903': ('Ooredoo KW', 'KW', 'ME', [1, 3, 20], [78]),
    '41904': ('stc KW', 'KW', 'ME', [1, 3, 20], [78]),
    '42701': ('Ooredoo QA', 'QA', 'ME', [1, 3, 20], [78]),
    '42702': ('Vodafone QA', 'QA', 'ME', [1, 3, 20], [78]),
    '42601': ('Batelco BH', 'BH', 'ME', [1, 3, 20], [78]),
    '42602': ('Zain BH', 'BH', 'ME', [1, 3, 20], [78]),
    '42604': ('stc BH', 'BH', 'ME', [1, 3, 20], [78]),
    '60201': ('Orange EG', 'EG', 'MENA', [1, 3, 8], []),
    '60202': ('Vodafone EG', 'EG', 'MENA', [1, 3, 8], []),
    '60203': ('e& Egypt', 'EG', 'MENA', [1, 3, 8], []),
    '60204': ('WE EG', 'EG', 'MENA', [3, 28, 41], []),
}

# MCC -> (country_code, region_label, generic_4g_bands, generic_5g_bands)
MCC_FALLBACK: dict[str, tuple[str, str, list[int], list[int]]] = {
    '234': ('GB', 'EU/UK', [1, 3, 7, 20], [78]),
    '262': ('DE', 'EU/UK', [1, 3, 7, 20], [78]),
    '208': ('FR', 'EU/UK', [1, 3, 7, 20], [78]),
    '214': ('ES', 'EU/UK', [1, 3, 7, 20], [78]),
    '222': ('IT', 'EU/UK', [1, 3, 7, 20], [78]),
    '204': ('NL', 'EU/UK', [1, 3, 7, 20], [78]),
    '260': ('PL', 'EU/UK', [1, 3, 7, 20], [78]),
    '310': ('US', 'NA', [2, 4, 12, 66], [41, 71, 77]),
    '311': ('US', 'NA', [2, 4, 12, 66], [41, 71, 77]),
    '302': ('CA', 'NA', [2, 4, 7, 66], [78]),
    '505': ('AU', 'APAC', [1, 3, 7, 28], [78]),
    '440': ('JP', 'APAC', [1, 3, 19], [78]),
    '450': ('KR', 'APAC', [1, 3, 7], [78]),
    '404': ('IN', 'APAC', [1, 3, 8, 40], [78]),
    '405': ('IN', 'APAC', [1, 3, 5, 40], [78]),
    '420': ('SA', 'ME', [1, 3, 28, 40], [77, 78]),
    '424': ('AE', 'ME', [1, 3, 20], [78]),
    '419': ('KW', 'ME', [1, 3, 20], [78]),
    '427': ('QA', 'ME', [1, 3, 20], [78]),
    '426': ('BH', 'ME', [1, 3, 20], [78]),
    '602': ('EG', 'MENA', [1, 3, 8, 28], []),
}


def normalize_plmn(plmn: str | None) -> str:
    """Strip whitespace and separators, returning digits only."""
    if not plmn:
        return ''
    return re.sub(r'\D+', '', str(plmn))


def lookup_carrier(plmn: str | None) -> dict[str, object] | None:
    """Return carrier metadata and suggested starting bands for an MCC/MNC string.

    Matches exact PLMN first (5 or 6 digits), then falls back to the 3-digit MCC
    region defaults so unfamiliar MVNOs still get sensible starting bands.
    """
    code = normalize_plmn(plmn)
    if len(code) < 3:
        return None
    if code in PLMN_TABLE:
        name, country, region, b4, b5 = PLMN_TABLE[code]
        return {
            'plmn': code,
            'carrier': name,
            'country': country,
            'region': region,
            'suggested_4g': list(b4),
            'suggested_5g': list(b5),
            'exact': True,
        }
    mcc = code[:3]
    if mcc in MCC_FALLBACK:
        country, region, b4, b5 = MCC_FALLBACK[mcc]
        return {
            'plmn': code,
            'carrier': '',
            'country': country,
            'region': region,
            'suggested_4g': list(b4),
            'suggested_5g': list(b5),
            'exact': False,
        }
    return None
