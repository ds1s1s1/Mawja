"""Speed, upload, Ookla CLI, composite scoring, DNS, and IPv4/IPv6 benchmarks."""

import json
import random
import shutil
import socket
import struct
import subprocess
import threading
import time

import requests
import speedtest

DOWNLOAD_MIRRORS = (
    ('Cloudflare', 'https://speed.cloudflare.com/__down?bytes=100000000'),
    ('Hetzner', 'https://ash-speed.hetzner.com/100MB.bin'),
    ('OVH', 'https://proof.ovh.net/files/100Mb.dat'),
)
UPLOAD_URL = 'https://speed.cloudflare.com/__up'


def measure_download_mbps(
    duration_sec=8.0,
    on_progress=None,
    stop_check=None,
    mirrors=DOWNLOAD_MIRRORS,
    session_factory=requests.Session,
):
    """Multi-stream download speed test with strict status_code==200 checks & mirror failover."""
    stop_evt = threading.Event()
    start_time = time.time()
    warmup_end = start_time + 1.5
    end_time = start_time + float(duration_sec)
    bytes_after = [0]
    all_bytes = [0]
    lock = threading.Lock()
    blocked_providers = []
    used_providers = []

    def _worker():
        sess = session_factory()
        for name, url in mirrors:
            if stop_evt.is_set() or (stop_check and stop_check()) or time.time() >= end_time:
                break
            try:
                with sess.get(url, stream=True, timeout=4) as r:
                    if getattr(r, 'status_code', 0) != 200:
                        refusal = f'{name} (HTTP {r.status_code})'
                        with lock:
                            if refusal not in blocked_providers:
                                blocked_providers.append(refusal)
                        continue
                    with lock:
                        if name not in used_providers:
                            used_providers.append(name)
                    for chunk in r.iter_content(chunk_size=65536):
                        now = time.time()
                        if stop_evt.is_set() or (stop_check and stop_check()) or now >= end_time:
                            break
                        if chunk:
                            with lock:
                                all_bytes[0] += len(chunk)
                                if now >= warmup_end:
                                    bytes_after[0] += len(chunk)
                    if time.time() >= end_time or stop_evt.is_set():
                        break
            except Exception:
                continue

    threads = []
    for _ in range(8):
        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        threads.append(t)

    while time.time() < end_time and not (stop_check and stop_check()):
        time.sleep(0.25)
        now = time.time()
        elapsed = max(0.1, now - start_time)
        if on_progress:
            mbps = (
                round((bytes_after[0] * 8) / (max(0.2, now - warmup_end) * 1_000_000), 1)
                if now > warmup_end
                else round((all_bytes[0] * 8) / (elapsed * 1_000_000), 1)
            )
            on_progress(mbps, round(min(1.0, elapsed / max(0.1, float(duration_sec))), 3))

    # Take the time before joining: waiting for the threads is not transfer time
    stop_evt.set()
    measured = max(1.0, time.time() - warmup_end)
    for t in threads:
        t.join(timeout=0.5)

    final_mbps = round((bytes_after[0] * 8) / (measured * 1_000_000), 2)
    provider = used_providers[0] if used_providers else 'None'

    if final_mbps < 0.5 and not (stop_check and stop_check()):
        try:
            st = speedtest.Speedtest(secure=True)
            st.get_best_server()
            final_mbps = round(st.download(threads=16) / 1_000_000, 2)
            provider = 'speedtest-cli'
        except Exception:
            pass

    return {
        'dl_mbps': final_mbps,
        'provider': provider,
        'blocked_providers': blocked_providers,
    }


class _CountingBody:
    """Upload body that reports bytes as the socket takes them, so slow links are not rounded down to zero."""

    def __init__(self, size, on_bytes):
        self._left = size
        self._size = size
        self._on_bytes = on_bytes

    def __len__(self):
        return self._size

    def read(self, amount=-1):
        n = self._left if amount is None or amount < 0 else min(amount, self._left)
        self._left -= n
        if n and self._on_bytes(n):
            raise OSError('stopped')
        return b'M' * n


def measure_upload_mbps(
    duration_sec=4.0,
    on_progress=None,
    stop_check=None,
    upload_url=UPLOAD_URL,
    session_factory=requests.Session,
):
    """Multi-stream HTTP POST upload test (3-4s)."""
    stop_evt = threading.Event()
    start_time = time.time()
    end_time = start_time + float(duration_sec)
    # The first part only fills socket buffers, so it does not count
    warmup_end = start_time + min(1.0, float(duration_sec) / 3)
    sent_bytes = [0]
    refused = threading.Event()
    lock = threading.Lock()
    provider = 'Cloudflare'

    def _count(n):
        now = time.time()
        if now >= warmup_end:
            with lock:
                sent_bytes[0] += n
        return stop_evt.is_set() or now >= end_time or bool(stop_check and stop_check())

    def _worker():
        sess = session_factory()
        while not stop_evt.is_set() and not (stop_check and stop_check()) and time.time() < end_time:
            try:
                r = sess.post(upload_url, data=_CountingBody(4_000_000, _count), timeout=6)
                if getattr(r, 'status_code', 0) not in (200, 204):
                    refused.set()
                    break
            except Exception:
                break

    threads = []
    for _ in range(4):
        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        threads.append(t)

    while time.time() < end_time and not (stop_check and stop_check()):
        time.sleep(0.25)
        if on_progress:
            now = time.time()
            ul = round((sent_bytes[0] * 8) / (max(0.2, now - warmup_end) * 1_000_000), 1)
            on_progress(ul, round(min(1.0, (now - start_time) / max(0.1, float(duration_sec))), 3))

    stop_evt.set()
    measured = max(0.2, time.time() - warmup_end)
    for t in threads:
        t.join(timeout=0.5)

    ul_mbps = 0.0 if refused.is_set() else round((sent_bytes[0] * 8) / (measured * 1_000_000), 2)
    return {'ul_mbps': ul_mbps, 'provider': provider if ul_mbps > 0 else 'N/A'}


def run_ookla_cli_speedtest(timeout=45):
    """Run official Ookla Speedtest CLI (--format=json) when installed on PATH."""
    exe = shutil.which('speedtest')
    if not exe:
        return None
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        ver = subprocess.run(
            [exe, '--version'], capture_output=True, text=True, timeout=4, creationflags=flags
        )
        if 'ookla' not in ((ver.stdout or '') + (ver.stderr or '')).lower():
            return None
        res = subprocess.run(
            [exe, '--format=json', '--accept-license', '--accept-gdpr'],
            capture_output=True, text=True, timeout=timeout, creationflags=flags,
        )
        if res.returncode != 0 or not (res.stdout or '').strip():
            return None
        data = json.loads(res.stdout)
        dl_bps = (data.get('download') or {}).get('bandwidth', 0)
        ul_bps = (data.get('upload') or {}).get('bandwidth', 0)
        ping_obj = data.get('ping') or {}
        dl_lat = ((data.get('download') or {}).get('latency') or {}).get('iqm')
        ul_lat = ((data.get('upload') or {}).get('latency') or {}).get('iqm')
        return {
            'dl_mbps': round((dl_bps * 8) / 1_000_000, 2),
            'ul_mbps': round((ul_bps * 8) / 1_000_000, 2),
            'idle_ping': round(float(ping_obj.get('latency', 0.0)), 1),
            'jitter': round(float(ping_obj.get('jitter', 0.0)), 1),
            'loaded_dl_ping': round(float(dl_lat), 1) if dl_lat is not None else None,
            'loaded_ul_ping': round(float(ul_lat), 1) if ul_lat is not None else None,
            'loss_pct': round(float(data.get('packetLoss', 0.0) or 0.0), 1),
            'provider': 'Ookla CLI',
            'server_name': str((data.get('server') or {}).get('name', '')),
        }
    except Exception:
        return None


def compute_composite_score(dl_mbps, ul_mbps, loaded_ping, jitter=0.0, loss_pct=0.0, profile='balanced'):
    """Compute a 0-100+ composite score weighted for gaming, download, or balanced DL+UL."""
    dl = max(0.0, float(dl_mbps or 0.0))
    ul = max(0.0, float(ul_mbps or 0.0))
    lat = max(5.0, float(loaded_ping or 80.0))
    jit = max(0.0, float(jitter or 0.0))
    loss = max(0.0, float(loss_pct or 0.0))

    dl_norm = min(100.0, (dl / 400.0) * 100.0)
    ul_norm = min(100.0, (ul / 80.0) * 100.0)
    lat_score = max(0.0, 100.0 - max(0.0, lat - 15.0) * 0.75 - jit * 1.2 - loss * 4.0)

    prof = str(profile or 'balanced').strip().lower()
    if prof == 'gaming':
        score = 0.65 * lat_score + 0.20 * dl_norm + 0.15 * ul_norm
    elif prof == 'download':
        score = 0.70 * dl_norm + 0.15 * ul_norm + 0.15 * lat_score
    else:
        score = 0.45 * dl_norm + 0.25 * ul_norm + 0.30 * lat_score
    return round(max(0.0, score), 1)


def build_dns_query(domain, txid=None):
    """Build a standard A-record UDP DNS query packet."""
    tid = random.randint(0, 0xFFFF) if txid is None else (int(txid) & 0xFFFF)
    header = struct.pack('!HHHHHH', tid, 0x0100, 1, 0, 0, 0)
    labels = b''.join(
        bytes([len(part)]) + part.encode('ascii', errors='ignore')
        for part in str(domain).strip('.').split('.') if part
    )
    return tid, header + labels + b'\x00' + struct.pack('!HH', 1, 1)


def parse_dns_response(packet, expected_txid):
    """Validate a DNS UDP response packet header and answer count."""
    if not packet or len(packet) < 12:
        return False
    tid, flags, _qd, ancount, _ns, _ar = struct.unpack('!HHHHHH', packet[:12])
    rcode = flags & 0x000F
    is_response = bool(flags & 0x8000)
    return tid == (int(expected_txid) & 0xFFFF) and is_response and rcode == 0 and ancount >= 0


def run_dns_benchmark(
    router_ip='192.168.1.1',
    domains=('cloudflare.com', 'google.com', 'github.com'),
    timeout=1.5,
):
    """Measure live UDP DNS lookup latency for Router DNS vs public resolvers."""
    targets = [
        ('Router DNS', str(router_ip or '192.168.1.1').strip(), True),
        ('OpenDNS', '208.67.222.222', False),
        ('Quad9', '9.9.9.9', False),
        ('Cloudflare', '1.1.1.1', False),
        ('Google', '8.8.8.8', False),
    ]
    rows = []
    for name, ip, is_router in targets:
        rtts = []
        failures = 0
        for dom in domains:
            tid, pkt = build_dns_query(dom)
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(float(timeout))
            try:
                t0 = time.perf_counter()
                sock.sendto(pkt, (ip, 53))
                resp, _ = sock.recvfrom(1024)
                dt = (time.perf_counter() - t0) * 1000.0
                if parse_dns_response(resp, tid):
                    rtts.append(round(dt, 1))
                else:
                    failures += 1
            except OSError:
                failures += 1
            finally:
                sock.close()
        total = max(1, len(domains))
        rows.append({
            'name': name,
            'ip': ip,
            'avg_ms': round(sum(rtts) / len(rtts), 1) if rtts else None,
            'min_ms': round(min(rtts), 1) if rtts else None,
            'fail_pct': round((failures / total) * 100),
            'is_router': is_router,
            'recommended': False,
        })

    rows.sort(key=lambda r: (r['avg_ms'] is None, r['avg_ms'] if r['avg_ms'] is not None else 99999.0))
    if rows and rows[0]['avg_ms'] is not None:
        rows[0]['recommended'] = True
    return rows


def _probe_tcp_family(host, port, family, timeout=3.0):
    try:
        infos = socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
    except OSError:
        return None
    if not infos:
        return None
    af, socktype, proto, _canon, sockaddr = infos[0]
    sock = socket.socket(af, socktype, proto)
    sock.settimeout(float(timeout))
    try:
        t0 = time.perf_counter()
        sock.connect(sockaddr)
        return round((time.perf_counter() - t0) * 1000.0, 1)
    except OSError:
        return None
    finally:
        sock.close()


class _FamilyAdapter(requests.adapters.HTTPAdapter):
    """Binding to the wildcard address of one family makes every address of the other one fail to connect."""

    def __init__(self, family):
        self._source = ('0.0.0.0' if family == socket.AF_INET else '::', 0)
        super().__init__()

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, source_address=self._source, **kwargs)


def _quick_family_download(url, family, duration_sec=2.5, timeout=3.5):
    """Quick single-family HTTP download speed probe forcing AF_INET or AF_INET6."""
    session = requests.Session()
    session.mount('https://', _FamilyAdapter(family))
    session.mount('http://', _FamilyAdapter(family))

    start = time.perf_counter()
    total_bytes = 0
    try:
        with session.get(url, stream=True, timeout=timeout) as r:
            if r.status_code != 200:
                return None
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    total_bytes += len(chunk)
                if (time.perf_counter() - start) >= duration_sec:
                    break
    except Exception:
        return None
    finally:
        session.close()

    elapsed = max(0.2, time.perf_counter() - start)
    return round((total_bytes * 8) / (elapsed * 1_000_000), 1) if total_bytes > 0 else 0.0


def run_ipv4_vs_ipv6_check(timeout=4.0):
    """Check Cloudflare Colo + compare international IPv4 vs IPv6 latency and speed."""
    colo = ''
    try:
        r = requests.get('https://www.cloudflare.com/cdn-cgi/trace', timeout=timeout)
        if r.status_code == 200:
            for line in r.text.splitlines():
                if line.startswith('colo='):
                    colo = line.split('=', 1)[1].strip()
                    break
    except Exception:
        pass

    v4_ping = _probe_tcp_family('speed.cloudflare.com', 443, socket.AF_INET, timeout=timeout)
    v6_ping = _probe_tcp_family('speed.cloudflare.com', 443, socket.AF_INET6, timeout=timeout)
    v4_mbps = _quick_family_download('https://speed.cloudflare.com/__down?bytes=25000000', socket.AF_INET) if v4_ping is not None else None
    v6_mbps = _quick_family_download('https://speed.cloudflare.com/__down?bytes=25000000', socket.AF_INET6) if v6_ping is not None else None

    ratio = None
    if v4_mbps and v6_mbps and v4_mbps > 0:
        ratio = round(v6_mbps / v4_mbps, 2)

    return {
        'ipv6_available': v6_ping is not None,
        'colo': colo or 'Unknown',
        'ipv4_ping_ms': v4_ping,
        'ipv6_ping_ms': v6_ping,
        'ipv4_mbps': v4_mbps,
        'ipv6_mbps': v6_mbps,
        'speedup_ratio': ratio,
    }
