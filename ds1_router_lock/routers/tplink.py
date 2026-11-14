"""TP-Link 4G/5G routers (Archer NX/MR series, Deco X50-5G) via tplinkrouterc6u."""

import re
import sys
import threading
import time

from ..i18n import tr
from ..signal_utils import hex_to_band_numbers

try:
    import tplinkrouterc6u
    from tplinkrouterc6u import TplinkRouterProvider
    TPLINK_AVAILABLE = True
except ImportError:
    tplinkrouterc6u = None
    TplinkRouterProvider = None
    TPLINK_AVAILABLE = False


def _load_ex_clients():
    """Newer firmwares (GDPR/HTTPS) need one of the EX clients. They differ in
    encryption and user name, and get_client() picks the wrong class
    (C3200/MRClient) on STC firmware, so we try them ourselves."""
    if tplinkrouterc6u is None:
        return []
    names = ('TPLinkEXClientGCMOAEP', 'TPLinkEXClientGCM', 'TPLinkEXClient')
    return [(name, getattr(tplinkrouterc6u, name)) for name in names if hasattr(tplinkrouterc6u, name)]


EX_CLIENTS = _load_ex_clients()

# Field names that may hold private data; never written to the log
_PRIVATE_KEYS = ('imei', 'imsi', 'iccid', 'msisdn', 'pin', 'puk', 'passwd')

_EMPTY = (None, '', '--', '0', 0)


def _filled(value):
    return value not in _EMPTY


class TPLinkController:
    def __init__(self, ip, password, log_callback=None):
        self.ip = ip.strip().replace('http://', '').replace('https://', '').strip('/')
        self.password = password.strip()
        self.host_url = f'https://{self.ip}'
        self.locked_summary = 'Auto All Bands'
        self.log_cb = log_callback
        self._session_lock = threading.Lock()
        self._last_logout_ts = 0.0
        self._first_dump_logged = False
        # (client class, scheme, user name, ip) of the last login that worked
        self._winning_client = None

    def _log(self, msg):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _open_authorized_router(self):
        if not TPLINK_AVAILABLE:
            raise Exception(tr('The TP-Link library is not installed. Run: py -m pip install tplinkrouterc6u'))

        # The router refuses a new login right after a logout
        elapsed = time.time() - self._last_logout_ts
        if elapsed < 0.45:
            time.sleep(0.45 - elapsed)

        ips_to_try = [self.ip]
        for fallback_ip in ('192.168.1.1', '192.168.0.1'):
            if fallback_ip not in ips_to_try:
                ips_to_try.append(fallback_ip)

        if self._winning_client:
            cls, scheme, uname, cand_ip = self._winning_client
            try:
                router = cls(f'{scheme}://{cand_ip}', self.password, username=uname, verify_ssl=False, timeout=12)
                router.authorize()
                return router
            except Exception:
                self._winning_client = None

        # NX200/NX600/NX510v want HTTPS and an EX client. Try every
        # (client, scheme, user, ip) combination, then get_client() as a last resort.
        last_err = None
        for candidate_ip in ips_to_try:
            for scheme in ('https', 'http'):
                url = f'{scheme}://{candidate_ip}'
                for label, cls in EX_CLIENTS:
                    for uname in ('admin', 'user'):
                        try:
                            router = cls(url, self.password, username=uname, verify_ssl=False, timeout=12)
                            router.authorize()
                            self._winning_client = (cls, scheme, uname, candidate_ip)
                            if candidate_ip != self.ip or scheme != 'https':
                                self.ip = candidate_ip
                                self.host_url = url
                            self._log(tr('Connected to the TP-Link router via {client} ({url}, user={user})',
                                         client=label, url=url, user=uname))
                            return router
                        except Exception as e:
                            last_err = e
                # May pick MRClient/C3200, which suits some older models
                try:
                    router = TplinkRouterProvider.get_client(url, self.password, verify_ssl=False, timeout=12)
                    router.authorize()
                    if candidate_ip != self.ip or scheme != 'https':
                        self.ip = candidate_ip
                        self.host_url = url
                    self._log(tr('Connected to the TP-Link router via auto-detection ({url})', url=url))
                    return router
                except Exception as e:
                    last_err = e
        raise Exception(tr('Could not log in to the TP-Link router ({url}): {error}', url=self.host_url, error=last_err))

    def _close_router(self, router):
        try:
            router.logout()
        except Exception:
            pass
        self._last_logout_ts = time.time()

    def _get_real_act_item_cls(self, router):
        if hasattr(router, 'ActItem'):
            return router.ActItem
        req_fn = getattr(router, 'req_act', None)
        if req_fn and hasattr(req_fn, '__globals__') and 'ActItem' in req_fn.__globals__:
            return req_fn.__globals__['ActItem']
        for mod_name, mod_obj in list(sys.modules.items()):
            if mod_name.startswith('tplinkrouterc6u') and hasattr(mod_obj, 'ActItem'):
                return getattr(mod_obj, 'ActItem')
        return None

    def _normalize_act_values(self, values):
        if not values:
            return []
        if isinstance(values, list):
            return [v for v in values if isinstance(v, dict)]
        if isinstance(values, dict):
            if all(str(k).isdigit() for k in values.keys()) and any(isinstance(v, dict) for v in values.values()):
                return [v for v in values.values() if isinstance(v, dict)]
            return [values]
        return []

    def _query_oid_dump(self, router, ActCls, oid_name,
                        stacks=('2,1,0,0,0,0', '2,0,0,0,0,0', '1,1,0,0,0,0', '1,0,0,0,0,0', '0,0,0,0,0,0')):
        """Read every field of an OID. Passing attrs=[] avoids error 9805 on the NX600."""
        if not ActCls or not hasattr(router, 'req_act'):
            return []
        # GL and GS return every instance together with its __stack
        for act_mode in (ActCls.GL, ActCls.GS):
            try:
                _, vals = router.req_act([ActCls(act_mode, oid_name, '0,0,0,0,0,0', '0,0,0,0,0,0', [])])
                norm = self._normalize_act_values(vals)
                if norm:
                    return norm
            except Exception:
                pass
        # Otherwise a plain GET on the usual stacks
        for st in stacks:
            try:
                _, vals = router.req_act([ActCls(ActCls.GET, oid_name, st, '0,0,0,0,0,0', [])])
                norm = self._normalize_act_values(vals)
                if norm:
                    for item in norm:
                        item.setdefault('__stack', st)
                    return norm
            except Exception:
                pass
        return []

    def _format_sinr_val(self, raw_val):
        if raw_val in (None, '', '--', 'None'):
            return '--'
        try:
            f_val = float(str(raw_val).replace('dB', '').strip())
            # Some firmwares report SINR in tenths of a dB
            if 45 < abs(f_val) < 500:
                f_val = round(f_val / 10.0, 1)
            else:
                f_val = int(f_val) if f_val.is_integer() else round(f_val, 1)
            return f'{f_val}dB'
        except ValueError:
            return f'{raw_val}dB'

    def get_signal(self):
        with self._session_lock:
            router = self._open_authorized_router()
            ActCls = self._get_real_act_item_cls(router)
            try:
                band_str = 'Auto'
                primary_b_num = ''
                mode_str = '5G/4G'
                cell_id = pci = earfcn = '--'
                rsrp_4g = rsrq_4g = sinr_4g = '--'
                rsrp_5g = sinr_5g = '--'
                active_4g_bands = []
                active_5g_bands = []

                # Newer EX clients (HTTPS) give us get_lte_status and get_lte_serving_cells
                if hasattr(router, 'get_lte_status'):
                    try:
                        lte_st = router.get_lte_status()
                        st = vars(lte_st) if hasattr(lte_st, '__dict__') else {}
                        if st.get('rsrp') not in (None, '', 0, '0'):
                            rsrp_4g = f"{st.get('rsrp')}dBm"
                        if st.get('rsrq') not in (None, '', 0, '0'):
                            rsrq_4g = f"{st.get('rsrq')}dB"
                        if st.get('snr') not in (None, ''):
                            sinr_4g = self._format_sinr_val(st.get('snr'))
                        nt = st.get('network_type') or st.get('network_type_info')
                        if nt not in (None, '', '--'):
                            mode_str = str(nt)
                            # NSA/SA/NR in the network type means we are on 5G
                            if any(tok in str(nt).upper() for tok in ('NR', '5G', 'NSA', 'SA')):
                                if rsrp_5g == '--' and rsrp_4g != '--':
                                    rsrp_5g = rsrp_4g
                    except Exception:
                        pass

                if hasattr(router, 'get_lte_serving_cells'):
                    try:
                        for sc in (router.get_lte_serving_cells() or []):
                            d = vars(sc) if hasattr(sc, '__dict__') else {}
                            nt = d.get('network_type')
                            b = d.get('band')
                            ch = d.get('arfcn') or d.get('downlink_frequency')
                            c_r = d.get('rsrp')
                            c_q = d.get('rsrq')
                            try:
                                b_int = int(b)
                            except (TypeError, ValueError):
                                b_int = None
                            # network_type 8 or a band number >= 70 is a 5G NR cell
                            is_5g = (nt == 8) or (b_int is not None and b_int >= 70)
                            if is_5g:
                                if b_int and f'n{b_int}' not in active_5g_bands:
                                    active_5g_bands.append(f'n{b_int}')
                                if c_r not in (None, '', 0, '0') and rsrp_5g == '--':
                                    rsrp_5g = f'{c_r}dBm'
                            else:
                                if b_int and f'B{b_int}' not in active_4g_bands:
                                    active_4g_bands.append(f'B{b_int}')
                                    if not primary_b_num:
                                        primary_b_num = str(b_int)
                                if ch not in (None, '', 0, '0') and earfcn == '--':
                                    earfcn = str(ch)
                                if c_r not in (None, '', 0, '0') and rsrp_4g == '--':
                                    rsrp_4g = f'{c_r}dBm'
                                if c_q not in (None, '', 0, '0') and rsrq_4g == '--':
                                    rsrq_4g = f'{c_q}dB'
                    except Exception:
                        pass

                # Older NX600 firmware: read the modem tables directly
                serving_cells = self._query_oid_dump(router, ActCls, 'LTE_SERVING_CELL_INFO')
                if not serving_cells:
                    serving_cells = self._query_oid_dump(router, ActCls, 'WAN_LTE_SERVING_CELL_INFO')

                net_status_list = self._query_oid_dump(router, ActCls, 'LTE_NET_STATUS',
                                                       stacks=('2,1,0,0,0,0', '1,1,0,0,0,0', '2,0,0,0,0,0', '1,0,0,0,0,0'))
                link_cfg_list = self._query_oid_dump(router, ActCls, 'WAN_LTE_LINK_CFG',
                                                     stacks=('2,1,0,0,0,0', '1,1,0,0,0,0'))
                intf_cfg_list = self._query_oid_dump(router, ActCls, 'WAN_LTE_INTF_CFG',
                                                     stacks=('2,0,0,0,0,0', '1,0,0,0,0,0', '2,1,0,0,0,0'))

                # Log the fields once, which makes new firmware layouts easy to support
                if not self._first_dump_logged:
                    self._first_dump_logged = True
                    for tag, lst in (
                        ('LTE_NET_STATUS', net_status_list),
                        ('LTE_SERVING_CELL_INFO', serving_cells),
                        ('WAN_LTE_INTF_CFG', intf_cfg_list),
                        ('WAN_LTE_LINK_CFG', link_cfg_list),
                    ):
                        if lst:
                            sample = {k: v for k, v in lst[0].items()
                                      if not any(p in k.lower() for p in _PRIVATE_KEYS)}
                            self._log(f'[NX600 Data] {tag} ({len(lst)}): {sample}')

                # Serving cells: 4G cells, CA secondaries and 5G NR cells
                for cell in serving_cells:
                    conn_st = str(cell.get('cellConnectionStatus', '1'))
                    b_raw = str(cell.get('band') or cell.get('Band') or '').strip()
                    net_t = str(cell.get('networkType') or cell.get('rat') or '').upper()

                    c_rsrp = cell.get('rsrp') if _filled(cell.get('rsrp')) else cell.get('RSRP')
                    c_rsrq = cell.get('rsrq') if _filled(cell.get('rsrq')) else cell.get('RSRQ')
                    if _filled(cell.get('sinr')):
                        c_sinr = cell.get('sinr')
                    else:
                        c_sinr = cell.get('snr') if _filled(cell.get('snr')) else cell.get('SINR')
                    c_cid = cell.get('cellId') or cell.get('cid') or cell.get('CID') or cell.get('ECI')
                    c_pci = cell.get('pci') or cell.get('PCI') or cell.get('physicalCellId')
                    c_earfcn = (cell.get('earfcn') or cell.get('downlinkFreq') or cell.get('arfcn')
                                or cell.get('EARFCN') or cell.get('channel'))

                    is_5g_cell = 'NR' in net_t or '5G' in net_t or net_t in ('4', '7') or b_raw.lower().startswith('n')

                    if is_5g_cell:
                        if b_raw and b_raw not in ('0', '--', 'None', '255'):
                            num_nr = re.sub(r'\D', '', b_raw)
                            if num_nr and f'n{num_nr}' not in active_5g_bands:
                                active_5g_bands.append(f'n{num_nr}')
                        if _filled(c_rsrp):
                            rsrp_5g = f"{str(c_rsrp).replace('dBm', '')}dBm"
                        if _filled(c_sinr):
                            sinr_5g = self._format_sinr_val(c_sinr)
                        if _filled(c_pci) and pci == '--':
                            pci = str(c_pci)
                        if _filled(c_earfcn) and earfcn == '--':
                            earfcn = str(c_earfcn)
                    else:
                        if conn_st == '0' and not c_rsrp:
                            continue
                        if b_raw and b_raw not in ('0', '--', 'None', '255'):
                            num_only = re.sub(r'\D', '', b_raw)
                            if num_only:
                                if f'B{num_only}' not in active_4g_bands:
                                    active_4g_bands.append(f'B{num_only}')
                                if not primary_b_num:
                                    primary_b_num = num_only
                        if _filled(c_rsrp) and rsrp_4g == '--':
                            rsrp_4g = f"{str(c_rsrp).replace('dBm', '')}dBm"
                        if _filled(c_rsrq) and rsrq_4g == '--':
                            rsrq_4g = f"{str(c_rsrq).replace('dB', '')}dB"
                        if _filled(c_sinr) and sinr_4g == '--':
                            sinr_4g = self._format_sinr_val(c_sinr)
                        if _filled(c_cid) and cell_id == '--':
                            cell_id = str(c_cid)
                        if _filled(c_pci) and pci == '--':
                            pci = str(c_pci)
                        if _filled(c_earfcn) and earfcn == '--':
                            earfcn = str(c_earfcn)

                for v_net in net_status_list:
                    for key in ('rfInfoRsrp', 'rsrp', 'RSRP', 'lteRsrp'):
                        if _filled(v_net.get(key)) and rsrp_4g == '--':
                            rsrp_4g = f"{str(v_net.get(key)).replace('dBm', '')}dBm"
                    for key in ('rfInfoRsrq', 'rsrq', 'RSRQ', 'lteRsrq'):
                        if _filled(v_net.get(key)) and rsrq_4g == '--':
                            rsrq_4g = f"{str(v_net.get(key)).replace('dB', '')}dB"
                    for key in ('rfInfoSnr', 'rfInfoSinr', 'snr', 'sinr', 'SINR', 'SNR'):
                        if _filled(v_net.get(key)) and sinr_4g == '--':
                            sinr_4g = self._format_sinr_val(v_net.get(key))
                    for key in ('nrRsrp', 'rfInfoNrRsrp', 'ssRsrp', 'rsrp5g', 'nr_rsrp'):
                        if _filled(v_net.get(key)) and rsrp_5g == '--':
                            rsrp_5g = f"{str(v_net.get(key)).replace('dBm', '')}dBm"
                    for key in ('nrSinr', 'nrSnr', 'rfInfoNrSnr', 'ssSinr', 'nr_snr'):
                        if _filled(v_net.get(key)) and sinr_5g == '--':
                            sinr_5g = self._format_sinr_val(v_net.get(key))
                    for key in ('cellId', 'cid', 'CID', 'eci'):
                        if _filled(v_net.get(key)) and cell_id == '--':
                            cell_id = str(v_net.get(key))
                    for key in ('pci', 'PCI', 'nrPci', 'physicalCellId'):
                        if _filled(v_net.get(key)) and pci == '--':
                            pci = str(v_net.get(key))
                    for key in ('earfcn', 'EARFCN', 'nrArfcn', 'channel', 'dlEarfcn'):
                        if _filled(v_net.get(key)) and earfcn == '--':
                            earfcn = str(v_net.get(key))

                    b4_net = v_net.get('band') or v_net.get('lteBand') or v_net.get('curBand')
                    if b4_net and str(b4_net) not in ('0', '--', 'None', '', '255'):
                        num_b = re.sub(r'\D', '', str(b4_net))
                        if num_b and f'B{num_b}' not in active_4g_bands:
                            active_4g_bands.append(f'B{num_b}')
                            if not primary_b_num:
                                primary_b_num = num_b
                    b5_net = v_net.get('nrBand') or v_net.get('curNrBand')
                    if b5_net and str(b5_net) not in ('0', '--', 'None', '', '255'):
                        num_nr = re.sub(r'\D', '', str(b5_net))
                        if num_nr and f'n{num_nr}' not in active_5g_bands:
                            active_5g_bands.append(f'n{num_nr}')

                # Band and mode from the WAN config when nothing else had them
                for v_cfg in link_cfg_list + intf_cfg_list:
                    if v_cfg.get('networkType') not in (None, '', '--'):
                        mode_str = str(v_cfg.get('networkType'))
                    b_cfg = v_cfg.get('band') or v_cfg.get('curBand') or v_cfg.get('searchBand')
                    if b_cfg and not active_4g_bands and str(b_cfg) not in ('0', 'All', 'auto', 'Auto', '--', '255'):
                        active_4g_bands.append(str(b_cfg))
                        if not primary_b_num:
                            primary_b_num = re.sub(r'\D', '', str(b_cfg).split(',')[0])
                    nr_cfg = v_cfg.get('nrBand') or v_cfg.get('curNrBand') or v_cfg.get('nrSearchBand')
                    if nr_cfg and not active_5g_bands and str(nr_cfg) not in ('0', 'All', 'auto', 'Auto', '--', '255'):
                        active_5g_bands.append(str(nr_cfg))

                if active_4g_bands:
                    band_str = ' + '.join(active_4g_bands)
                if active_5g_bands:
                    band_str = (band_str + ' + ' if band_str != 'Auto' else '') + ' + '.join(active_5g_bands)

                return {
                    'band': band_str,
                    'primary_b': primary_b_num,
                    'mode': mode_str,
                    'cell_id': cell_id,
                    'pci': pci,
                    'earfcn': earfcn,
                    'locked_hex': self.locked_summary,
                    'rsrp_4g': rsrp_4g,
                    'rsrq_4g': rsrq_4g,
                    'sinr_4g': sinr_4g,
                    'rsrp_5g': rsrp_5g,
                    'sinr_5g': sinr_5g,
                }
            finally:
                self._close_router(router)

    def apply_band(self, lte_hex, mode='00', nr_bands_list=None):
        """Lock bands on TP-Link EX routers (NX200/NX600) through DEV2_LTE_BAND_SEARCH.

        Taken from the firmware's advanceLte.htm page:
          selectedMode  1 = auto, 2 = manual
          selectedBand  bands separated by ';', 4G as B#, 5G as N#, e.g. "B1;B3;B28;N77"
        The network mode lives in DEV2_LTE_WAN_CFG.networkPreferredModeSelected.
        """
        bands_4g = hex_to_band_numbers(lte_hex)
        bands_5g = [int(x) for x in (nr_bands_list or [])]
        is_auto = str(lte_hex).upper() == 'AUTO' and not bands_5g

        parts = [f'B{b}' for b in bands_4g] + [f'N{n}' for n in bands_5g]
        selected_band = ';'.join(parts)

        if is_auto:
            self.locked_summary = 'Auto All Bands'
        else:
            self.locked_summary = ' + '.join(parts) if parts else 'Auto'

        net_mode = {'00': '5G/4G', '03': '4G Only', '08': '5G Only'}.get(str(mode), '5G/4G')
        lte_stack = '1,0,0,0,0,0'

        with self._session_lock:
            router = self._open_authorized_router()
            ActCls = self._get_real_act_item_cls(router)
            try:
                if not ActCls or not hasattr(router, 'req_act'):
                    self._log(tr('Band lock is not available: this client has no req_act/ActItem.'))
                    return

                try:
                    router.req_act([ActCls(ActCls.SET, 'DEV2_LTE_WAN_CFG', lte_stack, '0,0,0,0,0,0',
                                           [f'"networkPreferredModeSelected":"{net_mode}"'])])
                except Exception as e:
                    self._log(tr('Network mode note: {error}', error=e))

                attrs = [f'"selectedMode":"{"1" if is_auto else "2"}"']
                if not is_auto and selected_band:
                    attrs.append(f'"selectedBand":"{selected_band}"')
                try:
                    router.req_act([ActCls(ActCls.SET, 'DEV2_LTE_BAND_SEARCH', lte_stack, '0,0,0,0,0,0', attrs)])
                    self._log(tr('Band lock applied, mode: {mode} | bands: [{bands}]',
                                 mode=net_mode, bands=selected_band or tr('auto')))
                except Exception as e:
                    self._log(tr('Band lock through DEV2_LTE_BAND_SEARCH failed: {error}', error=e))
            finally:
                self._close_router(router)

    def get_band_search_info(self):
        """Bands the carrier allows (from DEV2_LTE_BAND_SEARCH) and the ones selected now."""
        with self._session_lock:
            router = self._open_authorized_router()
            A = self._get_real_act_item_cls(router)
            avail_4g, sel_4g, sel_5g = [], [], []
            try:
                if A and hasattr(router, 'req_act'):
                    _, v = router.req_act([A(A.GET, 'DEV2_LTE_BAND_SEARCH', '1,0,0,0,0,0', '0,0,0,0,0,0',
                                             ['selectedMode', 'selectedBand', 'bandList'])])
                    obj = v[0] if isinstance(v, list) and v else v
                    if isinstance(obj, list):
                        obj = obj[0] if obj else {}
                    obj = obj or {}
                    # bandList looks like "B1,Operator,PLMN,flag;..." and flag 1 means allowed
                    for item in str(obj.get('bandList', '')).split(';'):
                        f = item.split(',')
                        if f and f[0].startswith('B') and len(f) >= 4 and f[-1].strip() == '1':
                            bn = f[0][1:]
                            if bn and bn not in avail_4g:
                                avail_4g.append(bn)
                    for part in str(obj.get('selectedBand', '')).split(';'):
                        p = part.strip()
                        if p.startswith('B'):
                            sel_4g.append(p[1:])
                        elif p.upper().startswith('N'):
                            sel_5g.append(p[1:])
            except Exception as e:
                self._log(tr('Could not read the available bands: {error}', error=e))
            finally:
                self._close_router(router)
            return {'avail_4g': avail_4g, 'sel_4g': sel_4g, 'sel_5g': sel_5g}

    def get_connected_cells(self):
        """Cells the router is actually connected to. Used to measure CA."""
        with self._session_lock:
            router = self._open_authorized_router()
            out = []
            try:
                for c in (router.get_lte_serving_cells() or []):
                    d = vars(c) if hasattr(c, '__dict__') else {}
                    out.append({
                        'nt': d.get('network_type'),
                        'band': d.get('band'),
                        'rsrp': d.get('rsrp'),
                        'rsrq': d.get('rsrq'),
                    })
            except Exception:
                pass
            finally:
                self._close_router(router)
            return out

    def reattach_wan(self):
        with self._session_lock:
            router = self._open_authorized_router()
            ActCls = self._get_real_act_item_cls(router)
            try:
                if hasattr(router, 'set_ewan_connect'):
                    try:
                        router.set_ewan_connect(False)
                        time.sleep(1.2)
                        router.set_ewan_connect(True)
                        return
                    except Exception:
                        pass
                if not ActCls or not hasattr(router, 'req_act'):
                    return
                # Older firmware: flip the data switch on the WAN objects
                for oid_name, stacks in (
                    ('WAN_LTE_INTF_CFG', ('2,0,0,0,0,0', '1,0,0,0,0,0')),
                    ('WAN_LTE_LINK_CFG', ('2,1,0,0,0,0', '1,1,0,0,0,0')),
                ):
                    for obj in self._query_oid_dump(router, ActCls, oid_name, stacks=stacks):
                        st_idx = obj.get('__stack', stacks[0])
                        key = 'dataSwitch' if 'dataSwitch' in obj else ('enable' if 'enable' in obj else None)
                        if key:
                            try:
                                router.req_act([ActCls(ActCls.SET, oid_name, st_idx, '0,0,0,0,0,0', [f'{key}=0'])])
                                time.sleep(1.2)
                                router.req_act([ActCls(ActCls.SET, oid_name, st_idx, '0,0,0,0,0,0', [f'{key}=1'])])
                                return
                            except Exception:
                                pass
            finally:
                self._close_router(router)

    def get_sms_list(self):
        with self._session_lock:
            router = self._open_authorized_router()
            ActCls = self._get_real_act_item_cls(router)
            messages = []
            try:
                if hasattr(router, 'get_sms') and 'C3200' not in router.__class__.__name__:
                    for m in router.get_sms():
                        messages.append({
                            'phone': getattr(m, 'sender', 'Unknown'),
                            'date': str(getattr(m, 'received_at', '')),
                            'content': getattr(m, 'message', ''),
                        })
                elif ActCls and hasattr(router, 'req_act'):
                    for sms_oid in ('LTE_SMS_RECVMSG_ENTRY', 'WAN_LTE_SMS_RECVMSG_ENTRY'):
                        for m in self._query_oid_dump(router, ActCls, sms_oid):
                            messages.append({
                                'phone': str(m.get('from') or m.get('number') or 'Unknown'),
                                'date': str(m.get('receivedTime') or m.get('time') or ''),
                                'content': str(m.get('content') or m.get('text') or ''),
                            })
                        if messages:
                            break
            except Exception:
                pass
            finally:
                self._close_router(router)
            return messages

    def send_sms(self, phone, content):
        with self._session_lock:
            router = self._open_authorized_router()
            ActCls = self._get_real_act_item_cls(router)
            try:
                if hasattr(router, 'send_sms') and 'C3200' not in router.__class__.__name__:
                    router.send_sms(phone, content)
                    return True
                if ActCls and hasattr(router, 'req_act'):
                    router.req_act([ActCls(ActCls.SET, 'LTE_SMS_SENDNEWMSG', '2,1,0,0,0,0', '0,0,0,0,0,0',
                                           [f'to={phone}', f'textContent={content}'])])
                    return True
            finally:
                self._close_router(router)
            return False

    def reboot(self):
        with self._session_lock:
            router = self._open_authorized_router()
            try:
                router.reboot()
            finally:
                self._close_router(router)
