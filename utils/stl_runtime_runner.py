#!/usr/bin/env python3
import argparse
import base64
from collections import deque
import ipaddress
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

shutdown_requested = False


def log(message, stream=sys.stdout):
    print(message, file=stream, flush=True)


def handle_signal(signum, _frame):
    global shutdown_requested
    shutdown_requested = True
    log(f'STL runner received signal {signum}, shutting down...')


def load_trex_stl_api(trex_dir):
    api_path = os.path.join(trex_dir, 'automation', 'trex_control_plane', 'interactive')
    if api_path not in sys.path:
        sys.path.insert(0, api_path)

    from trex.stl.api import Ether, IP, STLClient, STLProfile, TCP, UDP  # noqa: E402

    return STLClient, STLProfile, Ether, IP, TCP, UDP


def normalize_ip_range(start_ip, end_ip, label):
    start = str(start_ip or '').strip()
    end = str(end_ip or '').strip()
    if not start and not end:
        return None
    if start and not end:
        end = start
    elif end and not start:
        start = end

    try:
        start_obj = ipaddress.ip_address(start)
    except ValueError as exc:
        raise ValueError(f'{label}起始 IP 格式不正确: {start}') from exc
    try:
        end_obj = ipaddress.ip_address(end)
    except ValueError as exc:
        raise ValueError(f'{label}结束 IP 格式不正确: {end}') from exc

    if start_obj.version != 4 or end_obj.version != 4:
        raise ValueError(f'{label}目前仅支持 IPv4 地址覆盖')
    if int(start_obj) > int(end_obj):
        raise ValueError(f'{label}起始 IP ({start}) 不能大于结束 IP ({end})')
    return str(start_obj), str(end_obj)


def patch_stream_ip(stream, ether_cls, ip_cls, tcp_cls, udp_cls, src_range=None, dst_range=None):
    """覆盖单条 STL 流的基础包头 IP 及 VM IP 变量，同时保留非 IP VM 指令与校验和修复"""
    if not src_range and not dst_range:
        return stream

    j = stream.to_json()
    pkt_info = j.get('packet') or {}
    binary_b64 = pkt_info.get('binary')
    if not binary_b64:
        return stream

    raw = base64.b64decode(binary_b64)
    pkt = ether_cls(raw)
    if ip_cls not in pkt:
        return stream

    ip_layer = pkt[ip_cls]
    ip_offset = len(raw) - len(bytes(ip_layer))
    src_offset = ip_offset + 12
    dst_offset = ip_offset + 16

    if src_range:
        ip_layer.src = src_range[0]
    if dst_range:
        ip_layer.dst = dst_range[0]

    del ip_layer.chksum
    if tcp_cls in pkt:
        del pkt[tcp_cls].chksum
    if udp_cls in pkt:
        del pkt[udp_cls].chksum

    new_raw = bytes(pkt)
    pkt_info['binary'] = base64.b64encode(new_raw).decode('ascii')
    j['packet'] = pkt_info

    vm = j.get('vm')
    if not isinstance(vm, dict):
        vm = {'instructions': []}
    ins = list(vm.get('instructions') or [])

    remove_offsets = set()
    if src_range:
        remove_offsets.add(src_offset)
    if dst_range:
        remove_offsets.add(dst_offset)

    filtered = []
    removed_vars = set()
    for inst in ins:
        if inst.get('type') in ('write_flow_var', 'write_mask_flow_var') and inst.get('pkt_offset') in remove_offsets:
            name = inst.get('name')
            if name:
                removed_vars.add(name)
                if '.' in name:
                    removed_vars.add(name.split('.', 1)[0])
            continue
        filtered.append(inst)

    referenced = set()
    for inst in filtered:
        if inst.get('type') in ('write_flow_var', 'write_mask_flow_var') and inst.get('name'):
            name = inst['name']
            referenced.add(name)
            if '.' in name:
                referenced.add(name.split('.', 1)[0])
        if inst.get('next_var'):
            referenced.add(inst['next_var'])

    orphan_vars = removed_vars - referenced
    filtered = [
        inst for inst in filtered
        if not (inst.get('type') in ('flow_var', 'flow_var_rand_limit', 'tuple_var') and inst.get('name') in orphan_vars)
    ]

    fix_ins = [inst for inst in filtered if str(inst.get('type', '')).startswith('fix_checksum')]
    other_ins = [inst for inst in filtered if not str(inst.get('type', '')).startswith('fix_checksum')]

    added_vm = False
    for var_name, ip_range, offset in (
        ('_tw_src_ip', src_range, src_offset),
        ('_tw_dst_ip', dst_range, dst_offset),
    ):
        if not ip_range or ip_range[0] == ip_range[1]:
            continue
        min_val = int(ipaddress.IPv4Address(ip_range[0]))
        max_val = int(ipaddress.IPv4Address(ip_range[1]))
        other_ins.append({
            'type': 'flow_var',
            'name': var_name,
            'size': 4,
            'op': 'inc',
            'next_var': None,
            'split_to_cores': (max_val - min_val + 1) >= 16,
            'init_value': min_val,
            'min_value': min_val,
            'max_value': max_val,
            'step': 1,
        })
        other_ins.append({
            'type': 'write_flow_var',
            'name': var_name,
            'pkt_offset': offset,
            'add_value': 0,
            'is_big_endian': True,
        })
        added_vm = True

    if added_vm:
        has_ip_fix = any(
            (inst.get('type') == 'fix_checksum_ipv4' and inst.get('pkt_offset') == ip_offset)
            or inst.get('type') == 'fix_checksum_hw'
            for inst in fix_ins
        )
        if not has_ip_fix:
            fix_ins.append({'type': 'fix_checksum_ipv4', 'pkt_offset': ip_offset})

    vm['instructions'] = other_ins + fix_ins
    j['vm'] = vm
    stream.fields['packet'] = j['packet']
    stream.fields['vm'] = j['vm']
    return stream


def read_control_ports(cfg_path):
    text = Path(cfg_path).read_text()
    rpc_match = re.search(r'zmq_rpc_port\s*:\s*(\d+)', text)
    pub_match = re.search(r'zmq_pub_port\s*:\s*(\d+)', text)
    sync_port = int(rpc_match.group(1)) if rpc_match else 4501
    async_port = int(pub_match.group(1)) if pub_match else 4500
    return sync_port, async_port


def format_rate(value):
    value = float(value or 0.0)
    units = ['bps', 'Kbps', 'Mbps', 'Gbps', 'Tbps']
    unit_index = 0
    while value >= 1000 and unit_index < len(units) - 1:
        value /= 1000.0
        unit_index += 1
    return f'{value:.2f} {units[unit_index]}'


def format_count(value, suffix=''):
    value = float(value or 0.0)
    units = ['', 'K', 'M', 'G', 'T']
    unit_index = 0
    while value >= 1000 and unit_index < len(units) - 1:
        value /= 1000.0
        unit_index += 1
    text = f'{value:.2f} {units[unit_index]}'.strip()
    return f'{text}{suffix}'


def normalize_port_stats(port_id, stats, info=None):
    info = info or {}
    return {
        'port_id': port_id,
        'name': info.get('description') or f'Port {port_id}',
        'link': info.get('link'),
        'status': info.get('status'),
        'tx_bps': stats.get('tx_bps', 0.0),
        'tx_bps_l1': stats.get('tx_bps_L1', stats.get('tx_bps_l1', 0.0)),
        'rx_bps': stats.get('rx_bps', 0.0),
        'rx_bps_l1': stats.get('rx_bps_L1', stats.get('rx_bps_l1', 0.0)),
        'tx_pps': stats.get('tx_pps', 0.0),
        'rx_pps': stats.get('rx_pps', 0.0),
        'opackets': stats.get('opackets', 0),
        'ipackets': stats.get('ipackets', 0),
        'obytes': stats.get('obytes', 0),
        'ibytes': stats.get('ibytes', 0),
    }


def build_stats_payload(stats, port_infos):
    total = stats.get('total', {})
    global_stats = stats.get('global', {})
    ports = []
    for port_id, info in port_infos.items():
        port_stats = stats.get(port_id, {})
        ports.append(normalize_port_stats(port_id, port_stats, info))

    return {
        'global': {
            'cpu_util': global_stats.get('cpu_util', 0.0),
            'rx_cpu_util': global_stats.get('rx_cpu_util', 0.0),
            'queue_full': global_stats.get('queue_full', 0),
            'rx_drop_bps': global_stats.get('rx_drop_bps', 0.0),
            'active_flows': global_stats.get('active_flows', 0),
            'open_flows': global_stats.get('open_flows', 0),
            'socket_util': global_stats.get('socket_util', 0.0),
            'tx_cps': global_stats.get('tx_cps', 0.0),
        },
        'total': {
            'tx_bps': total.get('tx_bps', 0.0),
            'tx_bps_l1': total.get('tx_bps_L1', total.get('tx_bps_l1', 0.0)),
            'rx_bps': total.get('rx_bps', 0.0),
            'rx_bps_l1': total.get('rx_bps_L1', total.get('rx_bps_l1', 0.0)),
            'tx_pps': total.get('tx_pps', 0.0),
            'rx_pps': total.get('rx_pps', 0.0),
            'opackets': total.get('opackets', 0),
            'ipackets': total.get('ipackets', 0),
            'obytes': total.get('obytes', 0),
            'ibytes': total.get('ibytes', 0),
        },
        'ports': ports,
    }


def emit_stats(stats, port_infos):
    payload = build_stats_payload(stats, port_infos)
    total = payload['total']
    global_stats = payload['global']

    log(f"Total-Tx        : {format_rate(total['tx_bps'])}")
    log(f"Total-Rx        : {format_rate(total['rx_bps'])}")
    log(f"Total-PPS       : {format_count(total['tx_pps'], ' pps')}")
    log(f"Total-CPS       : {format_count(global_stats['tx_cps'], ' cps')}")
    log(f"Drop-Rate       : {format_rate(global_stats['rx_drop_bps'])}")
    log(
        'Active-flows    : '
        f"{int(global_stats['active_flows'] or 0)} "
        f"Socket-util : {float(global_stats['socket_util'] or 0.0):.2f}"
    )
    log(f"Open-flows      : {int(global_stats['open_flows'] or 0)}")
    log('TREX_WEB_STATS ' + json.dumps(payload, ensure_ascii=False))


def _drain_server_output(pipe, tail_buffer):
    try:
        for raw_line in iter(pipe.readline, b''):
            if not raw_line:
                break
            text = raw_line.decode('utf-8', errors='replace').strip()
            if text:
                tail_buffer.append(text)
    except Exception:
        pass
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def start_server(args):
    cmd = ['./t-rex-64', '--stl', '-i', '--cfg', args.cfg, '--no-watchdog', '--no-scapy-server']
    log('Starting STL server: ' + ' '.join(cmd))
    proc = subprocess.Popen(
        cmd,
        cwd=args.trex_dir,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
    )
    tail_buffer = deque(maxlen=120)
    reader = threading.Thread(target=_drain_server_output, args=(proc.stdout, tail_buffer), daemon=True)
    reader.start()
    return proc, tail_buffer


def wait_for_client(server_proc, tail_buffer, timeout, server_host, sync_port, async_port, stl_client_cls):
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline and not shutdown_requested:
        if server_proc.poll() is not None:
            tail = ' | '.join(list(tail_buffer)[-10:])
            raise RuntimeError(f'STL server exited early with code {server_proc.returncode}: {tail}')
        client = stl_client_cls(server=server_host, sync_port=sync_port, async_port=async_port)
        try:
            client.connect()
            log('STL client connected to local server')
            return client
        except Exception as exc:  # pragma: no cover
            last_error = exc
            try:
                client.disconnect()
            except Exception:
                pass
            time.sleep(1)
    tail = ' | '.join(list(tail_buffer)[-10:])
    raise RuntimeError(f'Unable to connect to STL server: {last_error} ({tail})')


def stop_server(server_proc):
    if not server_proc:
        return

    try:
        pgid = os.getpgid(server_proc.pid)
    except ProcessLookupError:
        return

    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return

    deadline = time.time() + 8
    while time.time() < deadline:
        if server_proc.poll() is not None:
            return
        time.sleep(0.2)

    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        return

    try:
        server_proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def main():
    parser = argparse.ArgumentParser(description='TRex STL runtime runner for trex_web')
    parser.add_argument('--trex-dir', required=True)
    parser.add_argument('--cfg', required=True)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--duration', required=True, type=int)
    parser.add_argument('--mult', default='1')
    parser.add_argument('--client-start-ip', default='')
    parser.add_argument('--client-end-ip', default='')
    parser.add_argument('--server-start-ip', default='')
    parser.add_argument('--server-end-ip', default='')
    parser.add_argument('--server', default='127.0.0.1')
    parser.add_argument('--startup-timeout', default=45, type=int)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    server_proc = None
    tail_buffer = deque(maxlen=120)
    client = None
    ports = []
    try:
        if not Path(args.profile).exists():
            raise FileNotFoundError(f'STL profile not found: {args.profile}')
        if not Path(args.cfg).exists():
            raise FileNotFoundError(f'TRex config not found: {args.cfg}')

        STLClient, STLProfile, Ether, IP, TCP, UDP = load_trex_stl_api(args.trex_dir)

        client_range = normalize_ip_range(args.client_start_ip, args.client_end_ip, 'STL 客户端')
        server_range = normalize_ip_range(args.server_start_ip, args.server_end_ip, 'STL 服务端')

        sync_port, async_port = read_control_ports(args.cfg)
        log(f'Using STL control ports rpc={sync_port}, pub={async_port}')

        server_proc, tail_buffer = start_server(args)
        client = wait_for_client(server_proc, tail_buffer, args.startup_timeout, args.server, sync_port, async_port, STLClient)

        ports = client.get_all_ports()
        if not ports:
            raise RuntimeError('No TRex ports available for STL task')

        client.acquire(ports=ports, force=True)
        client.reset(ports=ports)
        profile_text = Path(args.profile).read_text(errors='ignore')
        tunables = ['--loop_count', '0'] if (args.duration > 0 and '--loop_count' in profile_text) else []
        for idx, port_id in enumerate(ports):
            direction = idx % 2
            if tunables:
                try:
                    profile = STLProfile.load_py(args.profile, direction=direction, port_id=port_id, tunables=tunables)
                    if idx == 0:
                        log(f'Applied STL tunables {tunables} to loop continuously for {args.duration}s')
                except Exception as tunable_exc:
                    if idx == 0:
                        log(f'Fallback to default STL tunables (reason: {tunable_exc})')
                    profile = STLProfile.load_py(args.profile, direction=direction, port_id=port_id)
            else:
                profile = STLProfile.load_py(args.profile, direction=direction, port_id=port_id)
            streams = profile.get_streams()
            if client_range or server_range:
                src_r = client_range if direction == 0 else server_range
                dst_r = server_range if direction == 0 else client_range
                streams = [
                    patch_stream_ip(s, Ether, IP, TCP, UDP, src_range=src_r, dst_range=dst_r)
                    for s in streams
                ]
            client.add_streams(streams, ports=[port_id])

        if client_range or server_range:
            log(f'Applied STL IP override: client={client_range or "default"}, server={server_range or "default"}')
        client.clear_stats(ports=ports)

        port_infos = {info['index']: info for info in client.get_port_info(ports)}

        log(f'Loaded STL profile: {Path(args.profile).name}')
        log(f'Acquired ports: {ports}')
        log(f'Starting traffic with mult={args.mult} for {args.duration}s')
        client.start(ports=ports, mult=args.mult, duration=args.duration, total=True, force=True)

        start_ts = time.monotonic()
        while not shutdown_requested:
            stats = client.get_stats(ports=ports)
            emit_stats(stats, port_infos)
            active_ports = client.get_active_ports()
            if not active_ports and (time.monotonic() - start_ts) >= 1:
                elapsed = time.monotonic() - start_ts
                if args.duration > 0 and elapsed < max(1, args.duration - 2):
                    log(f'All streams in {Path(args.profile).name} finished after {elapsed:.1f}s (finite burst/loop profile, requested duration={args.duration}s).')
                break
            if args.duration > 0 and (time.monotonic() - start_ts) >= (args.duration + 1):
                break
            time.sleep(1)

        try:
            stats = client.get_stats(ports=ports)
            emit_stats(stats, port_infos)
        except Exception:
            pass
        return 0
    except Exception as exc:
        log(f'STL runner failed: {exc}', stream=sys.stderr)
        for line in list(tail_buffer)[-20:]:
            log(f'[t-rex-64] {line}', stream=sys.stderr)
        return 1
    finally:
        if client is not None:
            try:
                active_ports = client.get_active_ports(owned=False)
            except Exception:
                active_ports = []
            if active_ports:
                try:
                    client.stop(ports=active_ports)
                except Exception:
                    pass
            if ports:
                try:
                    client.release(ports=ports)
                except Exception:
                    pass
            try:
                client.disconnect()
            except Exception:
                pass
        stop_server(server_proc)


if __name__ == '__main__':
    raise SystemExit(main())
