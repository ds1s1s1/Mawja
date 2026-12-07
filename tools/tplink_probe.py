"""Dump what a TP-Link 4G/5G router reports, to help support new models.

Usage:  py tools/tplink_probe.py <router IP> <password> [username]

Read-only probe: logs in once using TPLinkEXClient (HTTPS first) and reads
DEV2_LTE_* objects with attrs=[] (full-object reads) plus local projection.
Sensitive subscriber, credential, cell-ID, and SMS fields are omitted/redacted.
"""

from base64 import b64decode
import re
import sys

try:
    import tplinkrouterc6u
except ImportError:
    sys.exit('Install the TP-Link library first: py -m pip install tplinkrouterc6u')

# Prefer TPLinkEXClient (CBC, verified on NX600) before GCM variants
EX_CLIENTS = [
    (name, getattr(tplinkrouterc6u, name))
    for name in ('TPLinkEXClient', 'TPLinkEXClientGCM', 'TPLinkEXClientGCMOAEP')
    if hasattr(tplinkrouterc6u, name)
]

LTE_STACK = '1,0,0,0,0,0'
PSTACK = '0,0,0,0,0,0'
LIST_STACK = '0,0,0,0,0,0'

CREDENTIAL_ERROR_CODES = ('71233', '71235')

# Explicit allowlist of non-sensitive diagnostic fields projected locally
SAFE_FIELDS = frozenset({
    '__stack', 'enable', 'connectStatus', 'networkType', 'roamingStatus', 'simStatus',
    'dataSwitch', 'smsUnreadCount', 'sigLevel', 'rfInfoRsrp', 'rfInfoRsrq', 'rfInfoSnr',
    'totalStatistics', 'curRxSpeed', 'curTxSpeed',
    'cellConnectionStatus', 'band', 'ARFCN', 'PCI', 'RSRP', 'RSRQ', 'SNR',
    'SSRSRP', 'SSRSRQ', 'SSSINR', 'TAC', 'downBandWidth', 'upBandWidth',
    'downFreq', 'upFreq', 'signalStrength', 'downlinkModType', 'uplinkModType',
    'CQI', 'RI', 'PMI', 'downMCS', 'upMCS', 'numRbs', 'tbSize', 'txPowerPUCCH',
    'selectedMode', 'selectedBand', 'bandList', 'status', 'failCode', 'action',
    'networkPreferredModeSelected', 'networkPreferredModeOptionList',
    'dataSwitchStatusBackup', 'antennaType', 'profileAction', 'roamingEnabled', 'NATEnabled',
    # Dataclass attributes from get_lte_status / get_lte_serving_cells
    'rsrp', 'rsrq', 'snr', 'network_type', 'network_type_info', 'sim_status',
    'arfcn', 'downlink_frequency', 'downlink_bandwidth', 'pci', 'signal_strength',
    'cell_connection_status',
})

DEV2_GET_OIDS = (
    'DEV2_LTE_LINK_CFG',
    'DEV2_XTP_LTE_INTF_CFG',
    'DEV2_LTE_NET_STATUS',
    'DEV2_LTE_PROF_STAT',
    'DEV2_LTE_BAND_SEARCH',
    'DEV2_LTE_WAN_CFG',
)


def project_safe(data):
    """Project only allowlisted diagnostic keys and summarize omitted key count."""
    if not isinstance(data, dict):
        return data
    out = {}
    omitted = 0
    for k, v in data.items():
        if k in SAFE_FIELDS:
            out[k] = v
        else:
            omitted += 1
    if omitted:
        out['_omitted_fields'] = omitted
    return out


def _is_credential_error(err):
    text = str(err)
    return any(code in text for code in CREDENTIAL_ERROR_CODES)


def _extract_errorcode(raw):
    if raw is None:
        return None
    if isinstance(raw, dict):
        for key in ('errorcode', 'ret'):
            val = raw.get(key)
            if val is not None and str(val).strip() not in ('', '0'):
                return str(val).strip()
        return None
    text = str(raw)
    m = re.search(r'"?(?:errorcode|ret)"?\s*[:=]\s*"?(-?\d+)"?', text, re.IGNORECASE)
    if m and m.group(1) != '0':
        return m.group(1)
    return None


def _normalize_items(values):
    if not values:
        return []
    if isinstance(values, dict):
        if all(str(k).isdigit() for k in values) and any(isinstance(v, dict) for v in values.values()):
            return [v for v in values.values() if isinstance(v, dict)]
        return [values]
    if isinstance(values, list):
        out = []
        for item in values:
            if isinstance(item, dict):
                out.append(item)
            elif isinstance(item, list):
                out.extend(sub for sub in item if isinstance(sub, dict))
        return out
    return []


def _harden_router_encryption(router):
    enc = getattr(router, '_encryption', None)
    if enc is None or getattr(enc, '_ds1_utf8_hardened', False):
        return
    orig_decrypt = getattr(enc, 'aes_decrypt', None)
    if not callable(orig_decrypt):
        return

    def _safe_aes_decrypt(data):
        try:
            return orig_decrypt(data)
        except UnicodeDecodeError:
            make_cipher = getattr(enc, '_make_aes_cipher', None)
            if not callable(make_cipher):
                raise
            if getattr(enc, 'AES_IV_LEN', 16) == 12:
                tag = b64decode(data[-24:])
                raw = b64decode(data[:-24])
                plaintext = make_cipher().decrypt_and_verify(raw, tag)
            else:
                from Crypto.Util.Padding import unpad
                raw = b64decode(data)
                decrypted = make_cipher().decrypt(raw)
                try:
                    plaintext = unpad(decrypted, 16, 'pkcs7')
                except ValueError:
                    plaintext = decrypted.rstrip(b'\x00')
            return plaintext.decode('utf-8', errors='ignore')

    enc.aes_decrypt = _safe_aes_decrypt
    enc._ds1_utf8_hardened = True


def login(ip, password, preferred_user='user'):
    host = ip.strip().replace('http://', '').replace('https://', '').strip('/')
    users = [preferred_user] + (['admin'] if preferred_user == 'user' else ['user'])
    last = None
    for scheme in ('https', 'http'):
        url = f'{scheme}://{host}'
        for label, cls in EX_CLIENTS:
            cred_err = None
            for user in users:
                try:
                    router = cls(url, password, username=user, verify_ssl=False, timeout=12)
                    _harden_router_encryption(router)
                    router.authorize()
                    print(f'Logged in with {label} ({url}, user={user})\n')
                    return router
                except Exception as e:
                    last = f'{label}/{scheme}/{user}: {e}'
                    if _is_credential_error(e):
                        cred_err = last
                        if '71235' in str(e):
                            break
                        continue
                    break
            if cred_err is not None:
                sys.exit(f'Authentication rejected (stopped to avoid lockout): {cred_err}')
    sys.exit(f'Login failed. Last error: {last}')


def dump_full_oid(router, act_cls, op, oid, stack):
    try:
        raw, values = router.req_act([act_cls(op, oid, stack, PSTACK, [])])
    except Exception as e:
        print(f'   {oid} [{stack}] error: {e}')
        return
    err_code = _extract_errorcode(raw)
    items = _normalize_items(values)
    if err_code:
        print(f'   {oid} [{stack}] errorcode={err_code}')
        return
    if not items:
        print(f'   {oid} [{stack}] no data returned')
        return
    print(f'\n### {oid} [{stack}] ({len(items)} item(s))')
    for item in items:
        print('  ', project_safe(item))


def main():
    if len(sys.argv) < 3:
        sys.exit('Usage: py tools/tplink_probe.py <router IP> <password> [username]')
    preferred_user = sys.argv[3].strip() if len(sys.argv) >= 4 else 'user'
    router = login(sys.argv[1], sys.argv[2], preferred_user=preferred_user)
    try:
        act_cls = getattr(router, 'ActItem', None) or getattr(type(router), 'ActItem', None)

        print('=' * 70)
        print('Library helpers (sanitized):')
        print('get_lte_status:')
        try:
            print('  ', project_safe(vars(router.get_lte_status())))
        except Exception as e:
            print('   error:', e)
        print('get_lte_serving_cells:')
        try:
            for cell in router.get_lte_serving_cells() or []:
                print('  ', project_safe(vars(cell)))
        except Exception as e:
            print('   error:', e)

        if not act_cls or not hasattr(router, 'req_act'):
            print('\nThis client has no ActItem/req_act; DEV2 full-object reads skipped.')
            return

        print('\n' + '=' * 70)
        print('DEV2_LTE_* full-object reads (attrs=[]):')
        for oid in DEV2_GET_OIDS:
            dump_full_oid(router, act_cls, act_cls.GET, oid, LTE_STACK)

        dump_full_oid(router, act_cls, act_cls.GL, 'DEV2_LTE_SERVING_CELL_INFO', LIST_STACK)
    finally:
        try:
            router.logout()
        except Exception:
            pass
    print('\nDone. Review the output above before posting it to an issue.')


if __name__ == '__main__':
    main()
