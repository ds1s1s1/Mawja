"""A Huawei 5G CPE on localhost: SCRAM login, one-time CSRF tokens and three ways firmwares take a band lock.

classic  net/net-mode takes LTEBand, there is no 5G lock (H112-370, H122-373)
webui4   net/net-mode only takes the mode, bands and cells go through net/lock-freq (H155-381 on 4.x)
masked   net/net-mode takes LTEBand with networkOption, net/lock-freq is write only and wants a hex mask (H168-383)

Run it with "python -m tests.fake_huawei 8099 webui4" to try the app by hand. The password is secret-pw.
"""

import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import xmltodict

PASSWORD = 'secret-pw'
# Huawei H138-380 product description, V100R001 issue 01, table 2-1
H138_LTE = (1, 3, 5, 7, 8, 18, 19, 20, 26, 28, 32, 34, 38, 39, 40, 41, 42, 43)
H138_NR = (1, 3, 5, 7, 8, 20, 28, 38, 40, 41, 71, 77, 78, 79)


def mask(bands):
    return sum(1 << (b - 1) for b in bands)


def numbers(value):
    return {b for b in range(1, 129) if value >> (b - 1) & 1}


class Refused(Exception):
    """The router answers with this error code."""


class FakeHuawei:
    def __init__(self, firmware='classic', port=0):
        self.firmware = firmware
        self.net_mode = {'NetworkMode': '00', 'NetworkBand': '3FFFFFFF', 'LTEBand': f'{mask(H138_LTE):X}'}
        if firmware != 'classic':
            self.net_mode.update(networkOption='2', LTEBandOption='0')
        self.lock = {side: {'lock_mode': '0', 'freq_infos': None, 'all_bands': None} for side in ('lte_info', 'nr_info')}
        self.online = True
        self.coverage = set(H138_LTE)  # LTE bands with a tower nearby
        self.sms = [{'Smstat': '0', 'Index': '40001', 'Phone': '900', 'Content': 'Balance 20 SAR',
                     'Date': '2026-12-22 10:11:12', 'Sca': None, 'SaveType': '0', 'Priority': '0', 'SmsType': '1'}]
        self.other = {}  # last body of every write that is only stored
        self.writes = []
        self.logins = self.failed_logins = 0
        self._sessions, self._tokens, self._challenge = set(), set(), None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            wbufsize = -1  # headers and body in one packet

            def log_message(self, *_args):
                pass

            def do_GET(self):
                self._answer(None)

            def do_POST(self):
                self._answer(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode())

            def _answer(self, body):
                outer._serve(self, body)

        self._server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.address = f'127.0.0.1:{self._server.server_port}'
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()

    def _token(self):
        token = secrets.token_hex(16)
        self._tokens.add(token)
        return token

    # ------------------------------------------------------------------ HTTP

    def _serve(self, http, body):
        cookie = re.search(r'SessionID=(\w+)', http.headers.get('Cookie') or '')
        session = cookie.group(1) if cookie else ''
        headers = {}
        if not session:
            session = secrets.token_hex(8)
            headers['Set-Cookie'] = f'SessionID={session}; path=/; HttpOnly'
        path = http.path.removeprefix('/api/').partition('?')[0]
        if http.path == '/':
            reply = f'<html><head><meta name="csrf_token" content="{self._token()}"/>\n' \
                    f'<meta name="csrf_token" content="{self._token()}"/></head></html>'
        else:
            try:
                if body is None:
                    data = self._get(path, session)
                else:
                    token = http.headers.get('__RequestVerificationToken')
                    if token not in self._tokens:
                        raise Refused(125002)
                    self._tokens.discard(token)
                    headers['__RequestVerificationToken'] = self._token()
                    data = self._post(path, xmltodict.parse(body)['request'] or {}, session)
                reply = json.dumps(data) if isinstance(data, list) else xmltodict.unparse({'response': data})
            except Refused as e:
                reply = f'<?xml version="1.0" encoding="UTF-8"?><error><code>{e}</code><message></message></error>'
        raw = reply.encode()
        http.send_response(200)
        http.send_header('Content-Type', 'text/html')
        http.send_header('Content-Length', str(len(raw)))
        for item in headers.items():
            http.send_header(*item)
        http.end_headers()
        http.wfile.write(raw)

    # ------------------------------------------------------------------ reads

    def _serving(self):
        """(LTE bands, 5G bands) the radio may use now."""
        lte, nr = numbers(int(self.net_mode['LTEBand'], 16)), set(H138_NR)
        for side, bands in (('lte_info', lte), ('nr_info', nr)):
            if self.lock[side]['lock_mode'] != '0':
                bands &= {int(e['band']) for e in self._entries(self.lock[side])}
        if self.net_mode['NetworkMode'] == '03':
            nr = set()
        return lte & self.coverage, nr

    @staticmethod
    def _entries(side):
        entries = (side.get('freq_infos') or {}).get('freq_info') or []
        return entries if isinstance(entries, list) else [entries]

    def _get(self, path, session):
        if path == 'user/state-login':
            return {'State': '0' if session in self._sessions else '-1', 'password_type': '4', 'lockstatus': '0',
                    'extern_password_type': '1', 'rsapadingtype': '1'}
        if path == 'device/basic_information':
            return {'classify': 'cpe', 'devicename': 'H138-380', 'multimode': '0'}
        if session not in self._sessions:
            raise Refused(100003)
        lte, nr = self._serving()
        up = self.online and bool(lte)
        band = 3 if 3 in lte else min(lte, default=0)
        if path == 'device/signal':
            out = {'pci': '142', 'cell_id': '41970150', 'rsrq': '-9.0dB', 'rsrp': '-91dBm', 'rssi': '-63dBm', 'sinr': '14dB',
                   'band': str(band), 'dlbandwidth': '20MHz', 'ulbandwidth': '20MHz', 'mode': '7',
                   'earfcn': {3: 'DL:1650 UL:19650', 1: 'DL:300 UL:18300'}.get(band, 'DL:0 UL:18000')} if up else {'mode': '7'}
            if up and 78 in nr:
                out.update(nrrsrp='-88dBm', nrrsrq='-10.5dB', nrsinr='18.5dB', nrearfcn='DL:636666 UL:636666',
                           nrdlbandwidth='100MHz', nrulbandwidth='100MHz')
            return out
        if path == 'device/seccellinfo' and self.firmware != 'classic':
            return {'lteseccell_list': None, 'nrseccell_list': '636666,N78,100MHz,364,-88dBm,-10dB,-64dBm,18dB;' if up and 78 in nr else None}
        if path == 'monitoring/status':
            return {'ConnectionStatus': '901' if up else '902', 'SignalIcon': '4', 'CurrentNetworkTypeEx': '1011',
                    'EndcStatus': '1' if up and nr else '0', 'SimStatus': '1'}
        if path == 'net/lock-freq' and self.firmware == 'webui4':
            return self.lock
        if path == 'net/lock-freq' and self.firmware == 'masked':
            raise Refused(100003)
        if self.firmware == 'masked' and path.endswith('/HostInfo'):
            if path != 'system/HostInfo':
                raise Refused(100002)
            return [{'HostName': 'Phone', 'IPAddress': '192.168.8.20', 'MACAddress': 'AA:BB:CC:00:11:22', 'Active': True,
                     'InterfaceType': 'Wireless'}, {'HostName': 'old', 'IPAddress': '192.168.8.21', 'Active': False}]
        answers = {
            'net/net-mode': self.net_mode,
            'net/net-mode-list': {
                'AccessList': {'Access': ['00', '08', '03']}, 'BandList': None,
                'LTEBandList': {'LTEBand': [{'Name': '/'.join(f'LTE BC{b}' for b in H138_LTE), 'Value': f'{mask(H138_LTE):x}'},
                                            {'Name': 'All bands', 'Value': '7ffffffffffffff'}]}},
            'net/net-feature-switch': {'net_mode_enable': '1', 'antenna_select_switch': '1',
                                       'lock_freq_switch': '0' if self.firmware == 'classic' else '3'},
            'net/current-plmn': {'State': '0', 'FullName': 'STC', 'ShortName': 'STC', 'Numeric': '42001', 'Rat': '12'},
            'monitoring/traffic-statistics': {'CurrentDownloadRate': '1500000', 'CurrentUploadRate': '90000',
                                              'TotalDownload': '5000', 'TotalUpload': '1000'},
            'lan/HostInfo': {'Hosts': {'Host': [
                {'HostName': 'Phone', 'IpAddress': '192.168.8.20', 'MacAddress': 'AA:BB:CC:00:11:22', 'Active': '1',
                 'InterfaceType': 'Wireless'}]}},
            'pin/status': {'SimState': '257', 'PinOptState': '258', 'SimPinTimes': '3', 'SimPukTimes': '10'},
            'pin/simlock': {'SimLockEnable': '0'},
            'sms/sms-count': {'LocalUnread': '1', 'LocalInbox': str(len(self.sms))},
            'ussd/status': {'result': '0'},
            'ussd/get': {'content': 'Your balance is 20 SAR'},
            'security/dmz': self.other.get('security/dmz', {'DmzStatus': '0', 'DmzIPAddress': None}),
            'security/upnp': self.other.get('security/upnp', {'UpnpStatus': '0'}),
            'device/antenna_set_type': self.other.get('device/antenna_set_type', {'antennasettype': '3'}),
        }
        if path not in answers:
            raise Refused(100002)
        return answers[path]

    # ------------------------------------------------------------------ writes

    def _post(self, path, data, session):
        if path == 'user/challenge_login':
            nonce = data['firstnonce'] + secrets.token_hex(16)
            self._challenge = (data['firstnonce'], nonce, secrets.token_bytes(32))
            return {'salt': self._challenge[2].hex(), 'iterations': '100', 'servernonce': nonce, 'modeselected': '1'}
        if path == 'user/authentication_login':
            first, nonce, salt = self._challenge
            message = f'{first},{nonce},{nonce}'.encode()
            salted = hashlib.pbkdf2_hmac('sha256', PASSWORD.encode(), salt, 100, 32)
            client_key = hmac.digest(b'Client Key', salted, 'sha256')
            signature = hmac.digest(message, hashlib.sha256(client_key).digest(), 'sha256')
            if data['clientproof'] != bytes(a ^ b for a, b in zip(client_key, signature)).hex():
                self.failed_logins += 1
                raise Refused(108006)
            self.logins += 1
            self._sessions = {session}  # one admin at a time
            return {'serversignature': hmac.new(message, hmac.digest(b'Server Key', salted, 'sha256'), 'sha256').hexdigest()}
        if session not in self._sessions:
            raise Refused(100003)
        self.writes.append((path, data))
        if path == 'user/logout':
            self._sessions.clear()
        elif path == 'net/net-mode':
            self._write_net_mode(data)
        elif path == 'net/lock-freq':
            self._write_lock(data)
        elif path == 'sms/sms-list':
            return {'Count': str(len(self.sms)), 'Messages': {'Message': self.sms} if self.sms else None}
        elif path == 'sms/delete-sms':
            self.sms = [m for m in self.sms if m['Index'] != data['Index']]
        elif path == 'dialup/mobile-dataswitch':
            self.online = data['dataswitch'] == '1'
        elif path in ('device/control', 'sms/send-sms', 'sms/set-read', 'ussd/send', 'security/dmz', 'security/upnp',
                      'device/antenna_set_type'):
            self.other[path] = data
        else:
            raise Refused(100002)
        return 'OK'

    def _write_net_mode(self, data):
        if self.firmware != 'classic':
            option = {'00': 'networkOption', '08': 'networkOption', '03': 'LTEBandOption'}[data['NetworkMode']]
            if option not in data:
                raise Refused(-1)
            if self.firmware == 'webui4' and 'LTEBand' in data:
                self.net_mode.update({k: data[k] for k in ('NetworkMode', option)})  # it does apply this half
                raise Refused(-1)
        if 'LTEBand' in data:
            allowed = int(data['LTEBand'], 16) & mask(H138_LTE)
            if not allowed:
                raise Refused(-1)
            data = {**data, 'LTEBand': f'{allowed:X}'}
        self.net_mode.update(data)

    def _write_lock(self, data):
        if self.firmware == 'classic' or not data.keys() <= {'lte_info', 'nr_info'}:
            raise Refused(100002)
        for side, value in data.items():
            entries, known = self._entries(value), H138_LTE if side == 'lte_info' else H138_NR
            bands = {int(e['band']) for e in entries}
            listed = value.get('all_bands') or ''
            wanted = {'1': {'band', 'freq'}, '2': {'band', 'freq', 'pci'}, '3': {'band'}}.get(value['lock_mode'], set())
            if value['lock_mode'] == '0':
                good = not entries and not listed
            elif self.firmware == 'masked':
                good = bool(entries) and listed == f'{mask(bands):x}'
            else:
                good = bool(entries) and listed == ','.join(str(b) for b in sorted(bands))
            if not good or not bands <= set(known) or any(e.keys() != wanted for e in entries):
                raise Refused(100006)
        self.lock.update(data)


if __name__ == '__main__':
    router = FakeHuawei(sys.argv[2] if len(sys.argv) > 2 else 'webui4', int(sys.argv[1]) if len(sys.argv) > 1 else 8099)
    print(f'{router.firmware} on http://{router.address}', flush=True)
    threading.Event().wait()
