"""Offline unit tests for ds1_router_lock.services (benchmarks, diagnostics, watchdogs, windows_net)."""

import socket
import struct
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

from ds1_router_lock.services import benchmarks, diagnostics, watchdogs, windows_net


class ServicesBenchmarksTests(unittest.TestCase):
    def test_measure_download_fails_over_on_http_429(self):
        import time as real_time

        class FakeResp:
            def __init__(self, code, chunks=()):
                self.status_code = code
                self._chunks = chunks

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def iter_content(self, chunk_size=65536):
                for c in self._chunks:
                    real_time.sleep(0.05)
                    yield c

        class FakeSession:
            def get(self, url, **_kw):
                if 'cloudflare' in url:
                    return FakeResp(429)
                return FakeResp(200, [b'A' * 65536] * 40)

        with mock.patch.object(benchmarks.speedtest, 'Speedtest', side_effect=AssertionError('should not fallback to speedtest')):
            res = benchmarks.measure_download_mbps(
                duration_sec=1.9,
                mirrors=(('Cloudflare', 'https://speed.cloudflare.com/__down'), ('Hetzner', 'https://hetzner.test/100MB.bin')),
                session_factory=FakeSession,
            )
        self.assertGreater(res['dl_mbps'], 0.0)
        self.assertEqual(res['provider'], 'Hetzner')
        self.assertTrue(any('429' in p for p in res['blocked_providers']))

    def test_composite_score_profiles_and_dns_packet_roundtrip(self):
        gaming = benchmarks.compute_composite_score(120, 40, loaded_ping=22, jitter=1.5, profile='gaming')
        bad_ping = benchmarks.compute_composite_score(350, 40, loaded_ping=140, jitter=15.0, profile='gaming')
        self.assertGreater(gaming, bad_ping)

        dl_prof = benchmarks.compute_composite_score(360, 20, loaded_ping=90, profile='download')
        low_dl = benchmarks.compute_composite_score(80, 20, loaded_ping=20, profile='download')
        self.assertGreater(dl_prof, low_dl)

        txid, pkt = benchmarks.build_dns_query('cloudflare.com', txid=0x1234)
        self.assertEqual(txid, 0x1234)
        self.assertIn(b'cloudflare', pkt)
        ok_resp = struct.pack('!HHHHHH', 0x1234, 0x8180, 1, 1, 0, 0)
        self.assertTrue(benchmarks.parse_dns_response(ok_resp, 0x1234))
        bad_resp = struct.pack('!HHHHHH', 0x9999, 0x8180, 1, 1, 0, 0)
        self.assertFalse(benchmarks.parse_dns_response(bad_resp, 0x1234))


class ServicesDiagnosticsTests(unittest.TestCase):
    def test_stun_xor_mapped_address_parser_and_symmetric_cgnat(self):
        tx_id = b'123456789012'
        # IP 2.90.92.149 -> 0x025A5C95 ^ 0x2112A442, port 41822 ^ 0x2112
        xport = 41822 ^ (diagnostics.STUN_MAGIC_COOKIE >> 16)
        xip = 0x025A5C95 ^ diagnostics.STUN_MAGIC_COOKIE
        attr = struct.pack('!HHHHHI', diagnostics.STUN_ATTR_XOR_MAPPED_ADDR, 8, 0x0001, xport, xip >> 16, xip & 0xFFFF)
        # Pack cleanly as !HHBBHI
        attr = struct.pack('!HHBBHI', diagnostics.STUN_ATTR_XOR_MAPPED_ADDR, 8, 0, 1, xport, xip)
        pkt = struct.pack('!HHI12s', 0x0101, len(attr), diagnostics.STUN_MAGIC_COOKIE, tx_id) + attr
        ip_str, port = diagnostics.parse_stun_binding_response(pkt, tx_id)
        self.assertEqual(ip_str, '2.90.92.149')
        self.assertEqual(port, 41822)
        self.assertEqual(diagnostics.mask_ip(ip_str), '2.90.x.x')

    def test_ssh_health_parser_computes_thermals_cpu_hwnat_and_verdict(self):
        sample = """
===THERMAL===
soc_thermal:61400
modem_5g:67800
pmic_temp:54200
===STAT===
cpu  1000 0 200 8500 100 50 150 0 0 0
===SOFTNET===
00010000 00000000 00000000
===HWNAT===
HWNAT active bind entries: 384
===QDISC===
qdisc fq_codel 0: dev ccmni1 root refcnt 2
===CCMNI===
8: ccmni1: <POINTOPOINT,NOARP,UP> mtu 1280 qdisc fq_codel state UNKNOWN
"""
        parsed = diagnostics.parse_ssh_health_output(sample)
        self.assertEqual(parsed['soc_c'], 61.4)
        self.assertEqual(parsed['modem_5g_c'], 67.8)
        self.assertEqual(parsed['max_c'], 67.8)
        self.assertEqual(parsed['hwnat_sessions'], 384)
        self.assertEqual(parsed['qdisc'], 'fq_codel')
        self.assertEqual(parsed['ccmni_mtu'], 1280)
        self.assertEqual(parsed['verdict'], 'router_healthy')


    def ssh(self, **kwargs):
        done = SimpleNamespace(returncode=0, stdout='===THERMAL===\nsoc:48000\n', stderr='')
        with mock.patch.dict('sys.modules', paramiko=None), \
                mock.patch.object(diagnostics.shutil, 'which', return_value='ssh.exe'), \
                mock.patch.object(diagnostics.subprocess, 'run', return_value=done) as run:
            diagnostics.read_ssh_hardware_health('192.0.2.1', **kwargs)
        return run.call_args.args[0]

    def test_an_ssh_user_name_cannot_become_an_ssh_option(self):
        cmd = self.ssh(username='-oProxyCommand=calc')
        self.assertEqual(cmd[cmd.index('--') + 1], '-oProxyCommand=calc@192.0.2.1')

    def test_ssh_says_so_when_it_cannot_use_a_password(self):
        with self.assertRaisesRegex(RuntimeError, 'with a key only'):
            self.ssh(password='secret-pw')


class ServicesWindowsNetAndWatchdogsTests(unittest.TestCase):
    def test_apply_windows_dns_never_disables_tcp_timestamps(self):
        cmds = []

        def fake_run(cmd, **_kw):
            cmds.append(list(cmd))
            return SimpleNamespace(returncode=0)

        with mock.patch.object(windows_net.subprocess, 'run', side_effect=fake_run):
            ok = windows_net.apply_windows_dns('208.67.222.222', '208.67.220.220')
        self.assertTrue(ok)
        joined = ' '.join(' '.join(c) for c in cmds).lower()
        self.assertNotIn('timestamps=disabled', joined)
        for cmd in cmds:  # by bare name Windows would run a netsh.exe lying next to the app first
            self.assertRegex(cmd[0].lower(), r'^[a-z]:\\.+\\system32\\\w+\.exe$')
        self.assertIn('autotuninglevel=normal', joined)

    def test_safe_lock_reverts_on_attach_failure_and_band_guard_detects_tplink_drift(self):
        reverted_args = []
        fake_tp = SimpleNamespace(
            wait_for_attach=lambda **_kw: {'connected': False, 'connect_status': '1', 'nr_attached': False},
            get_band_search_info=lambda: {'selected_mode': '2', 'sel_4g': ['3'], 'sel_5g': ['77']},
        )
        snap = {'engine': 'tplink', 'lte_hex': '5', 'mode': '00', 'nr_bands': [77, 78]}
        verdict = watchdogs.verify_or_revert_band_lock(
            'tplink', fake_tp, snap, require_nr=True, timeout=0.1, poll_interval=0,
            apply_fn=lambda h, m, n: reverted_args.append((h, m, n)),
        )
        self.assertFalse(verdict['ok'])
        self.assertTrue(verdict['reverted'])
        self.assertEqual(reverted_args, [('5', '00', [77, 78])])

        # Drift when router switched to B3+n77 instead of B1+B3+n77+n78
        self.assertTrue(watchdogs.check_band_guard_drift('tplink', fake_tp, '5', [77, 78]))
        # No drift when exact match
        self.assertFalse(watchdogs.check_band_guard_drift('tplink', fake_tp, '4', [77]))
        lock = {'lte_hex': 'AUTO', 'mode': '00', 'nr_bands': [78]}
        huawei = SimpleNamespace(cell_locked=False, get_band_lock=lambda: lock)
        self.assertFalse(watchdogs.check_band_guard_drift('huawei', huawei, 'AUTO', [77, 78]))
        self.assertTrue(watchdogs.check_band_guard_drift('huawei', huawei, '4', []))
        lock['nr_bands'] = []
        self.assertTrue(watchdogs.check_band_guard_drift('huawei', huawei, 'AUTO', [77, 78]))
        huawei.cell_locked = True
        self.assertFalse(watchdogs.check_band_guard_drift('huawei', huawei, '4', []))


class MeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(b'x' * 10000)
                        time.sleep(0.01)
                except OSError:
                    pass

            def do_POST(self):
                left = int(self.headers['Content-Length'])
                while left > 0:
                    chunk = self.rfile.read(min(left, 65536))
                    if not chunk:
                        return
                    left -= len(chunk)
                self.send_response(200)
                self.send_header('Content-Length', '0')
                self.end_headers()

        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_address[1]}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_upload_counts_partly_sent_posts(self):
        self.assertGreater(benchmarks.measure_upload_mbps(duration_sec=0.9, upload_url=self.url)['ul_mbps'], 1)

    def test_family_probe_leaves_the_global_resolver_alone(self):
        resolver = socket.getaddrinfo
        seen = []
        probe = threading.Thread(target=lambda: seen.append(
            benchmarks._quick_family_download(self.url, socket.AF_INET, duration_sec=0.5)))
        probe.start()
        time.sleep(0.2)
        self.assertIs(socket.getaddrinfo, resolver)
        probe.join()
        self.assertGreater(seen[0], 0)
        # The server only listens on IPv4, so asking for IPv6 has to fail
        self.assertIsNone(benchmarks._quick_family_download(self.url, socket.AF_INET6, duration_sec=0.5))

    def test_mtu_is_found_to_the_byte(self):
        def fake_ping(_host, timeout_ms, size, dont_fragment):
            return 10.0 if size + 28 <= 1428 else None

        with mock.patch.object(diagnostics, 'ping_once', side_effect=fake_ping):
            self.assertEqual(diagnostics.probe_path_mtu('1.1.1.1')['mtu'], 1428)

    def test_dns_goes_to_the_adapter_that_reaches_the_router(self):
        cmds = []
        with mock.patch.object(windows_net, 'adapter_index_towards', return_value=17), \
                mock.patch.object(windows_net.subprocess, 'run',
                                  side_effect=lambda cmd, **_kw: cmds.append(cmd) or SimpleNamespace(returncode=0)):
            self.assertTrue(windows_net.apply_windows_dns('1.1.1.1', '1.0.0.1', '192.168.8.1'))
        self.assertTrue(all('name=17' in c for c in cmds if 'dnsservers' in c))


if __name__ == '__main__':
    unittest.main()
