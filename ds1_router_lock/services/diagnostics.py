"""STUN CGNAT detection, Path MTU probing, and optional read-only LAN SSH health."""

import ipaddress
import os
import re
import shutil
import socket
import struct
import subprocess

from ..i18n import tr
from .ping import ping_once

STUN_MAGIC_COOKIE = 0x2112A442
STUN_BINDING_REQUEST = 0x0001
STUN_ATTR_MAPPED_ADDR = 0x0001
STUN_ATTR_XOR_MAPPED_ADDR = 0x0020

# Strict allowlisted read-only shell command for optional Pro Mode LAN SSH hardware health.
READONLY_SSH_PROBE_CMD = (
    'echo "===THERMAL==="; '
    'for z in /sys/class/thermal/thermal_zone*; do '
    '[ -r "$z/temp" ] && echo "$(cat "$z/type" 2>/dev/null):$(cat "$z/temp" 2>/dev/null)"; '
    'done; '
    'echo "===STAT==="; head -n 1 /proc/stat 2>/dev/null; '
    'echo "===SOFTNET==="; head -n 4 /proc/net/softnet_stat 2>/dev/null; '
    'echo "===HWNAT==="; (hwnat -g 2>/dev/null || cat /proc/hwnat/hwnat_stat 2>/dev/null | head -n 5); '
    'echo "===QDISC==="; tc -s qdisc show 2>/dev/null | head -n 8; '
    'echo "===CCMNI==="; ip link show ccmni1 2>/dev/null | head -n 2'
)


def mask_ip(ip_str):
    """Mask the last two octets of an IPv4 address for safe logging/display."""
    s = str(ip_str or '').strip()
    parts = s.split('.')
    if len(parts) == 4:
        return f'{parts[0]}.{parts[1]}.x.x'
    return s


def build_stun_binding_request(tx_id=None):
    tid = os.urandom(12) if tx_id is None else bytes(tx_id)[:12].ljust(12, b'\x00')
    return tid, struct.pack('!HHI12s', STUN_BINDING_REQUEST, 0, STUN_MAGIC_COOKIE, tid)


def parse_stun_binding_response(packet, expected_tx_id):
    """Parse RFC 5389 XOR-MAPPED-ADDRESS (0x0020) or MAPPED-ADDRESS (0x0001)."""
    if not packet or len(packet) < 20:
        return None
    msg_type, msg_len, cookie, tx_id = struct.unpack('!HHI12s', packet[:20])
    if msg_type != 0x0101 or cookie != STUN_MAGIC_COOKIE or tx_id != expected_tx_id:
        return None

    offset = 20
    end = min(len(packet), 20 + msg_len)
    while offset + 4 <= end:
        attr_type, attr_len = struct.unpack('!HH', packet[offset:offset + 4])
        val_start = offset + 4
        val_end = val_start + attr_len
        if val_end > end:
            break
        val = packet[val_start:val_end]
        if attr_type == STUN_ATTR_XOR_MAPPED_ADDR and len(val) >= 8:
            family = val[1]
            if family == 0x01:
                xport, xip = struct.unpack('!HI', val[2:8])
                port = xport ^ (STUN_MAGIC_COOKIE >> 16)
                ip_int = xip ^ STUN_MAGIC_COOKIE
                return str(ipaddress.IPv4Address(ip_int)), port
        elif attr_type == STUN_ATTR_MAPPED_ADDR and len(val) >= 8:
            family = val[1]
            if family == 0x01:
                port, ip_int = struct.unpack('!HI', val[2:8])
                return str(ipaddress.IPv4Address(ip_int)), port
        offset = val_start + ((attr_len + 3) & ~3)
    return None


def detect_stun_nat(
    servers=(('stun.l.google.com', 19302), ('stun.cloudflare.com', 3478)),
    timeout=2.0,
    local_wan_ip=None,
):
    """Detect Symmetric ISP CGNAT vs Cone/Open NAT using one UDP socket across STUN servers."""
    mappings = []
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(float(timeout))
    try:
        sock.bind(('0.0.0.0', 0))
        for host, port in servers:
            tid, req = build_stun_binding_request()
            try:
                sock.sendto(req, (host, int(port)))
                resp, _ = sock.recvfrom(1024)
                parsed = parse_stun_binding_response(resp, tid)
                if parsed:
                    mappings.append({'server': f'{host}:{port}', 'ip': parsed[0], 'port': parsed[1]})
            except OSError:
                continue
    finally:
        sock.close()

    if not mappings:
        return {
            'ok': False,
            'nat_type': 'Unreachable',
            'cgnat_detected': False,
            'public_ip_masked': '--',
            'ports': [],
            'note': 'STUN UDP probes did not receive a reply.',
        }

    ports = [m['port'] for m in mappings]
    ips = [m['ip'] for m in mappings]
    unique_ports = len(set(ports))
    wan_is_cgnat = False
    if local_wan_ip:
        try:
            addr = ipaddress.ip_address(str(local_wan_ip).strip())
            cgnat_net = ipaddress.ip_network('100.64.0.0/10')
            wan_is_cgnat = (addr in cgnat_net) or addr.is_private
        except ValueError:
            pass

    if unique_ports > 1 or wan_is_cgnat:
        nat_type = 'Symmetric (ISP CGNAT Detected)'
        cgnat = True
    elif len(mappings) >= 2 and unique_ports == 1:
        nat_type = 'Cone / Open NAT'
        cgnat = False
    else:
        nat_type = 'Single-Server Cone'
        cgnat = False

    return {
        'ok': True,
        'nat_type': nat_type,
        'cgnat_detected': cgnat,
        'public_ip_masked': mask_ip(ips[0]),
        'ports': ports,
        'mappings': [{'server': m['server'], 'ip_masked': mask_ip(m['ip']), 'port': m['port']} for m in mappings],
    }


def probe_path_mtu(host='1.1.1.1', candidates=(1500, 1492, 1450, 1400, 1360, 1280)):
    """Find the largest packet that gets through unfragmented, to the byte."""
    tested = []

    def passes(mtu):
        payload = max(68, int(mtu) - 28)
        # Two tries, so one lost packet does not look like a smaller MTU
        ok = any(ping_once(host, timeout_ms=1200, size=payload, dont_fragment=True) is not None for _ in range(2))
        tested.append({'mtu': int(mtu), 'payload': payload, 'ok': ok})
        return ok

    best_mtu = next((int(mtu) for mtu in candidates if passes(mtu)), None)
    if best_mtu and best_mtu != candidates[0]:
        too_big = candidates[candidates.index(best_mtu) - 1]
        while too_big - best_mtu > 1:
            middle = (too_big + best_mtu) // 2
            if passes(middle):
                best_mtu = middle
            else:
                too_big = middle
    return {
        'host': str(host),
        'mtu': best_mtu,
        'tested': tested,
    }


def parse_ssh_health_output(raw_text):
    """Parse read-only thermal, CPU/SoftIRQ, HWNAT, qdisc, and ccmni1 MTU output."""
    section = ''
    thermals = {}
    cpu_pct = None
    softirq_pct = None
    softnet_drops = 0
    hwnat_sessions = None
    qdisc = ''
    ccmni_mtu = None

    for line in str(raw_text or '').splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith('===') and s.endswith('==='):
            section = s.strip('=')
            continue

        if section == 'THERMAL' and ':' in s:
            ztype, ztemp = s.split(':', 1)
            try:
                val = float(ztemp.strip())
                if val > 1000:
                    val = round(val / 1000.0, 1)
                else:
                    val = round(val, 1)
                thermals[ztype.strip()] = val
            except ValueError:
                pass
        elif section == 'STAT' and s.startswith('cpu '):
            nums = [int(x) for x in s.split()[1:] if x.isdigit()]
            if len(nums) >= 7:
                total = max(1, sum(nums))
                idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
                cpu_pct = round(((total - idle) / total) * 100.0, 1)
                softirq_pct = round((nums[6] / total) * 100.0, 1)
        elif section == 'SOFTNET':
            cols = s.split()
            if len(cols) >= 2:
                try:
                    softnet_drops += int(cols[1], 16)
                except ValueError:
                    pass
        elif section == 'HWNAT':
            m = re.search(r'(?:entries|sessions|count|bind)\s*[:=]\s*(\d+)', s, re.IGNORECASE)
            if m:
                hwnat_sessions = int(m.group(1))
        elif section == 'QDISC':
            for q in ('fq_codel', 'cake', 'pfifo_fast', 'htb', 'noqueue'):
                if q in s.lower():
                    qdisc = q
                    break
        elif section == 'CCMNI':
            m = re.search(r'\bmtu\s+(\d+)', s, re.IGNORECASE)
            if m:
                ccmni_mtu = int(m.group(1))

    def _pick_temp(*keywords):
        for k, v in thermals.items():
            kl = k.lower()
            if any(kw in kl for kw in keywords):
                return v
        return None

    soc_c = _pick_temp('soc', 'cpu', 'ap')
    modem_5g_c = _pick_temp('5g', 'nr', 'modem', 'md')
    modem_4g_c = _pick_temp('4g', 'lte', 'rf')
    pmic_c = _pick_temp('pmic', 'pm')
    max_c = max(thermals.values()) if thermals else None

    if max_c is not None and max_c >= 85.0:
        verdict = 'thermal_throttle'
        verdict_text = f'Thermal throttling risk ({max_c}°C) — improve router airflow.'
    elif cpu_pct is not None and cpu_pct >= 80.0:
        verdict = 'cpu_saturated'
        verdict_text = f'Router CPU load is high ({cpu_pct}%) — check HWNAT/QoS.'
    else:
        verdict = 'router_healthy'
        verdict_text = 'Router hardware is healthy — current ceiling is tower RF (SINR/RBs), not device thermals or CPU.'

    return {
        'thermals': thermals,
        'soc_c': soc_c,
        'modem_5g_c': modem_5g_c,
        'modem_4g_c': modem_4g_c,
        'pmic_c': pmic_c,
        'max_c': max_c,
        'cpu_pct': cpu_pct,
        'softirq_pct': softirq_pct,
        'softnet_drops': softnet_drops,
        'hwnat_sessions': hwnat_sessions,
        'qdisc': qdisc or 'unknown',
        'ccmni_mtu': ccmni_mtu,
        'verdict': verdict,
        'verdict_text': verdict_text,
    }


def read_ssh_hardware_health(host, username='admin', password='', port=22, timeout=6.0):
    """Read-only Pro Mode hardware health probe via optional paramiko or ssh.exe."""
    clean_host = str(host or '').strip()
    if not clean_host:
        raise ValueError('Router LAN IP is required for SSH health check.')
    clean_user = str(username or 'admin').strip()

    try:
        import paramiko  # type: ignore
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                clean_host, port=int(port), username=clean_user, password=str(password or ''),
                timeout=float(timeout), look_for_keys=True, allow_agent=False,
            )
            _stdin, stdout, _stderr = client.exec_command(READONLY_SSH_PROBE_CMD, timeout=float(timeout))
            out = stdout.read().decode('utf-8', errors='ignore')
            return parse_ssh_health_output(out)
        finally:
            client.close()
    except ImportError:
        if password:  # ssh.exe cannot take one, and trying without it only ends in "Permission denied"
            raise RuntimeError(tr('This version signs in to SSH with a key only. Set up a key and leave the password empty.')) from None

    ssh_exe = shutil.which('ssh')
    if not ssh_exe:
        raise RuntimeError('SSH client not found (install OpenSSH client or paramiko).')

    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    res = subprocess.run(
        [
            ssh_exe,
            '-p', str(int(port)),
            '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=accept-new',
            '-o', f'ConnectTimeout={max(2, int(timeout))}',
            '--', f'{clean_user}@{clean_host}',
            READONLY_SSH_PROBE_CMD,
        ],
        capture_output=True, text=True, timeout=float(timeout) + 3.0, creationflags=flags,
    )
    if res.returncode != 0 and not (res.stdout or '').strip():
        err = (res.stderr or '').strip() or f'SSH exited with code {res.returncode}'
        raise RuntimeError(err)
    return parse_ssh_health_output(res.stdout)
