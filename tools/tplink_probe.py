"""Dump what a TP-Link 4G/5G router reports, to help support new models.

Usage:  py tools/tplink_probe.py <router IP> <password>

It logs in the same way DS1 Router Lock does and prints the LTE status, the
serving cells and the band lock objects. IMEI, IMSI, ICCID, phone numbers and
PIN/PUK fields are left out, so the output can be pasted into an issue.
"""

import sys

try:
    import tplinkrouterc6u
except ImportError:
    sys.exit('Install the TP-Link library first: py -m pip install tplinkrouterc6u')

EX_CLIENTS = [(name, getattr(tplinkrouterc6u, name))
              for name in ('TPLinkEXClientGCMOAEP', 'TPLinkEXClientGCM', 'TPLinkEXClient')
              if hasattr(tplinkrouterc6u, name)]

OIDS = ('WAN_LTE_LINK_CFG', 'WAN_LTE_INTF_CFG', 'WAN_LTE_BAND_CFG', 'LTE_NET_STATUS', 'LTE_SERVING_CELL_INFO')
STACKS = ('2,1,0,0,0,0', '2,0,0,0,0,0', '1,1,0,0,0,0', '1,0,0,0,0,0', '0,0,0,0,0,0')
PRIVATE = ('imei', 'imsi', 'iccid', 'msisdn', 'pin', 'puk', 'passwd', 'password')


def safe(data):
    if not isinstance(data, dict):
        return data
    return {k: v for k, v in data.items() if not any(p in str(k).lower() for p in PRIVATE)}


def login(ip, password):
    last = None
    for scheme in ('https', 'http'):
        for label, cls in EX_CLIENTS:
            for user in ('admin', 'user'):
                try:
                    router = cls(f'{scheme}://{ip}', password, username=user, verify_ssl=False, timeout=12)
                    router.authorize()
                    print(f'Logged in with {label} ({scheme}://{ip}, user={user})\n')
                    return router
                except Exception as e:
                    last = f'{label}/{scheme}/{user}: {e}'
    sys.exit(f'Login failed. Last error: {last}')


def dump_oid(router, act, oid):
    """Try GL first, then GET on the usual stacks. Returns True if anything came back."""
    for mode_name in ('GL', 'GET'):
        mode = getattr(act, mode_name, None)
        if mode is None:
            continue
        for stack in (('0,0,0,0,0,0',) if mode_name == 'GL' else STACKS):
            try:
                _, values = router.req_act([act(mode, oid, stack, '0,0,0,0,0,0', [])])
            except Exception as e:
                if '406' not in str(e) and 'DOCTYPE' not in str(e):
                    print(f'   {oid} [{mode_name} @ {stack}] error: {str(e)[:80]}')
                continue
            if values and '<html' not in str(values).lower():
                print(f'\n### {oid} [{mode_name} @ {stack}]')
                for item in values if isinstance(values, list) else [values]:
                    print('   ', safe(item))
                return True
    return False


def main():
    if len(sys.argv) < 3:
        sys.exit('Usage: py tools/tplink_probe.py <router IP> <password>')
    router = login(sys.argv[1].strip(), sys.argv[2])
    act = getattr(router, 'ActItem', None)

    print('=' * 70)
    print('get_lte_status:')
    try:
        print('  ', safe(vars(router.get_lte_status())))
    except Exception as e:
        print('   error:', e)
    print('get_lte_serving_cells:')
    try:
        for cell in router.get_lte_serving_cells() or []:
            print('  ', safe(vars(cell)))
    except Exception as e:
        print('   error:', e)

    if not act or not hasattr(router, 'req_act'):
        print('\nThis client has no req_act/ActItem, so the band lock objects cannot be read.')
        return

    print('\n' + '=' * 70)
    for oid, attrs in (('DEV2_LTE_BAND_SEARCH', ['selectedMode', 'selectedBand', 'bandList', 'status']),
                       ('DEV2_LTE_WAN_CFG', ['networkPreferredModeSelected'])):
        print(f'{oid}:')
        try:
            _, values = router.req_act([act(act.GET, oid, '1,0,0,0,0,0', attrs=attrs)])
            print('   ', values)
        except Exception as e:
            print('   error:', e)

    print('\n' + '=' * 70)
    print('Other LTE objects:')
    for oid in OIDS:
        if not dump_oid(router, act, oid):
            print(f'   {oid}: no data on this model')

    try:
        router.logout()
    except Exception:
        pass
    print('\nDone. Copy everything above into your issue.')


if __name__ == '__main__':
    main()
