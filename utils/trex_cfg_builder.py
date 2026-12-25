import ipaddress
import json
import os
import re
from pathlib import Path
import yaml
from utils.nic_manager import _resolve_port_records, probe_missing_macs_if_idle

PAIR_INSTANCE_ALLOC = {
    ('0a:00.0', '0a:00.1'): {'prefix': 'work_10g_1', 'zmq_pub_port': 4510, 'zmq_rpc_port': 4511, 'port_bandwidth_gb': 10, 'mbuf_2048': 204800},
    ('09:00.0', '09:00.1'): {'prefix': 'work_10g_2', 'zmq_pub_port': 4520, 'zmq_rpc_port': 4521, 'port_bandwidth_gb': 10, 'mbuf_2048': 204800},
    ('05:00.0', '05:00.1'): {'prefix': 'work_1g_1',  'zmq_pub_port': 4530, 'zmq_rpc_port': 4531, 'port_bandwidth_gb': 1,  'mbuf_2048': 65536},
    ('06:00.0', '06:00.1'): {'prefix': 'work_1g_2',  'zmq_pub_port': 4540, 'zmq_rpc_port': 4541, 'port_bandwidth_gb': 1,  'mbuf_2048': 65536},
    ('07:00.0', '07:00.1'): {'prefix': 'work_1g_3',  'zmq_pub_port': 4550, 'zmq_rpc_port': 4551, 'port_bandwidth_gb': 1,  'mbuf_2048': 65536},
    ('08:00.0', '08:00.1'): {'prefix': 'work_1g_4',  'zmq_pub_port': 4560, 'zmq_rpc_port': 4561, 'port_bandwidth_gb': 1,  'mbuf_2048': 65536},
}

MAC_RE = re.compile(r'^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$')
META_PREFIX = '# TREX_WEB_CFG_META:'

ROUTE_PRESETS = [
    {
        'id': 'fw_dual_arm_192',
        'name': '防火墙/路由器双臂路由 (192.168.10.x / 20.x)',
        'description': 'Port 0 接入内网客户端侧，Port 1 接入外网服务端侧，TRex 自动通过 ARP 解析网关 MAC',
        'port0_ip': '192.168.10.2',
        'port0_gw': '192.168.10.1',
        'port1_ip': '192.168.20.2',
        'port1_gw': '192.168.20.1',
        'port0_vlan': None,
        'port1_vlan': None,
    },
    {
        'id': 'fw_dual_arm_10',
        'name': '企业核心路由压测 (10.10.1.x / 10.10.2.x)',
        'description': '常见 10 段测试网段，适合搭配 ASTF 16.0.0.0/48.0.0.0 业务流',
        'port0_ip': '10.10.1.2',
        'port0_gw': '10.10.1.1',
        'port1_ip': '10.10.2.2',
        'port1_gw': '10.10.2.1',
        'port0_vlan': None,
        'port1_vlan': None,
    },
    {
        'id': 'single_arm_vlan',
        'name': '双臂 VLAN Trunk 路由 (VLAN 100 / VLAN 200)',
        'description': '端口带 VLAN Tag 接入三层交换机或路由器子接口',
        'port0_ip': '172.16.100.2',
        'port0_gw': '172.16.100.1',
        'port1_ip': '172.16.200.2',
        'port1_gw': '172.16.200.1',
        'port0_vlan': 100,
        'port1_vlan': 200,
    },
]


def _validate_ipv4(val, label):
    text = str(val or '').strip()
    if not text:
        raise ValueError(f'{label} 不能为空')
    try:
        return str(ipaddress.IPv4Address(text))
    except ipaddress.AddressValueError as exc:
        raise ValueError(f'{label} 不是合法的 IPv4 地址: {text}') from exc


def _validate_mac(val, label):
    text = str(val or '').strip().lower()
    if not text or not MAC_RE.match(text):
        raise ValueError(f'{label} 不是合法的 MAC 地址 (示例 00:11:22:33:44:55): {val}')
    return text


def _validate_vlan(val, label):
    if val in (None, '', 0, '0'):
        return None
    try:
        num = int(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label} 必须为 1-4094 的整数') from exc
    if not (1 <= num <= 4094):
        raise ValueError(f'{label} 必须在 1-4094 之间')
    return num


def _read_pci_numa_node(short_pci):
    path = Path(f'/sys/bus/pci/devices/0000:{short_pci}/numa_node')
    try:
        val = int(path.read_text(encoding='utf-8').strip())
        return val if val >= 0 else 0
    except Exception:
        return 0


def _parse_cpulist(text):
    cpus = []
    for part in str(text or '').split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            try:
                lo_s, hi_s = part.split('-', 1)
                lo, hi = int(lo_s), int(hi_s)
                if lo <= hi:
                    cpus.extend(range(lo, hi + 1))
            except ValueError:
                continue
        else:
            try:
                cpus.append(int(part))
            except ValueError:
                continue
    return sorted(set(cpus))


def _read_numa_cpus(socket_id):
    path = Path(f'/sys/devices/system/node/node{socket_id}/cpulist')
    try:
        return _parse_cpulist(path.read_text(encoding='utf-8').strip())
    except Exception:
        return []


def _build_numa_platform(pci0, pci1, cores):
    """当测试网口位于非 0 号 NUMA 节点时，自动生成对应的 platform.dual_if 绑定与内存节点配置"""
    sock0 = _read_pci_numa_node(pci0)
    sock1 = _read_pci_numa_node(pci1)
    socket_id = sock0 if sock0 == sock1 else max(sock0, sock1)
    if socket_id <= 0:
        return None

    cpus = _read_numa_cpus(socket_id)
    if len(cpus) < 3:
        return None

    master_id = cpus[0]
    latency_id = cpus[1]
    dp_pool = cpus[2:]
    thread_count = max(1, min(int(cores), len(dp_pool)))
    # 按 PCI 对做确定性分散选择，避免同一 NUMA 节点上的多个实例全部挤在同一个轮询核
    pair_key = '_'.join(sorted([pci0, pci1]))
    offset = sum((idx + 1) * ord(ch) for idx, ch in enumerate(pair_key)) % len(dp_pool)
    dp_threads = [dp_pool[(offset + i) % len(dp_pool)] for i in range(thread_count)]
    return {
        'master_thread_id': master_id,
        'latency_thread_id': latency_id,
        'dual_if': [
            {
                'socket': socket_id,
                'threads': dp_threads,
            }
        ],
    }


def _instance_params(pci1, pci2, speed_gb=None):
    key = tuple(sorted([pci1, pci2]))
    if key in PAIR_INSTANCE_ALLOC:
        inst = dict(PAIR_INSTANCE_ALLOC[key])
    else:
        suffix = re.sub(r'[^0-9a-zA-Z]', '_', f'{pci1}_{pci2}')
        idx = (sum(ord(ch) for ch in suffix) % 30) + 1
        inst = {
            'prefix': f'work_{suffix}',
            'zmq_pub_port': 4600 + idx * 2,
            'zmq_rpc_port': 4601 + idx * 2,
            'port_bandwidth_gb': 1,
            'mbuf_2048': 65536,
        }
    if speed_gb is not None:
        bw = max(1, int(speed_gb))
        inst['port_bandwidth_gb'] = bw
        inst['mbuf_2048'] = 204800 if bw >= 10 else 65536
    return inst


def build_trex_cfg_yaml(port1, port2, net_mode='l2', options=None):
    """生成经过校验的 TRex v2 配置文件（支持 l2 / l3 / l3_static）"""
    options = options or {}
    net_mode = str(net_mode or 'l2').strip().lower()
    if net_mode not in ('l2', 'l3', 'l3_static'):
        raise ValueError(f'不支持的网络模式: {net_mode}，仅支持 l2 / l3 / l3_static')

    records, _, _ = _resolve_port_records([port1, port2])
    r0, r1 = records[0], records[1]
    pci0, pci1 = r0['pci'], r1['pci']
    mac0 = (r0.get('mac') or '').lower()
    mac1 = (r1.get('mac') or '').lower()

    hw_speed_gb = max(int(r0.get('speed_gb') or 1), int(r1.get('speed_gb') or 1))
    inst = _instance_params(pci0, pci1, speed_gb=hw_speed_gb)

    cores = options.get('cores', 1)
    try:
        cores = int(cores)
    except (TypeError, ValueError):
        cores = 1
    cores = max(1, min(cores, 4))
    # Intel 82576 (1G / igb) 在 TRex STF_BATCH(ASTF/REPLAY) 下仅支持单核 (-c 1)
    if inst.get('port_bandwidth_gb', 1) <= 1 or r0.get('kernel_driver') == 'igb':
        cores = 1

    stack = str(options.get('stack') or '').strip()
    if stack and stack not in ('legacy', 'linux_based'):
        raise ValueError('stack 仅支持 legacy 或 linux_based')

    entry = {
        'version': 2,
        'port_limit': 2,
        'c': cores,
        'port_bandwidth_gb': inst['port_bandwidth_gb'],
        'memory': {'mbuf_2048': inst['mbuf_2048']},
        'prefix': inst['prefix'],
        'interfaces': [pci0, pci1],
        'zmq_pub_port': inst['zmq_pub_port'],
        'zmq_rpc_port': inst['zmq_rpc_port'],
    }
    if stack:
        entry['stack'] = stack

    platform_cfg = _build_numa_platform(pci0, pci1, cores)
    if platform_cfg:
        entry['platform'] = platform_cfg

    dut_routes = []

    if net_mode == 'l2':
        if not mac0 or not mac1:
            inventory, _ = probe_missing_macs_if_idle([pci0, pci1])
            mac0 = ((inventory.get(pci0) or {}).get('mac') or mac0).lower()
            mac1 = ((inventory.get(pci1) or {}).get('mac') or mac1).lower()
        if not mac0 or not mac1:
            raise ValueError('无法读取网口硬件 MAC 地址：网口当前已被 DPDK 接管且无缓存记录，请先释放网口或由管理员执行「重置网口驱动」恢复内核态后再试')
        entry['port_info'] = [
            {'dest_mac': mac1, 'src_mac': mac0},
            {'dest_mac': mac0, 'src_mac': mac1},
        ]
    elif net_mode == 'l3':
        p0_ip = _validate_ipv4(options.get('port0_ip', '192.168.10.2'), '端口 0 IP')
        p0_gw = _validate_ipv4(options.get('port0_gw', '192.168.10.1'), '端口 0 网关')
        p1_ip = _validate_ipv4(options.get('port1_ip', '192.168.20.2'), '端口 1 IP')
        p1_gw = _validate_ipv4(options.get('port1_gw', '192.168.20.1'), '端口 1 网关')
        if p0_ip == p1_ip:
            raise ValueError('端口 0 与端口 1 的 IP 地址不能相同')
        if p0_ip == p0_gw:
            raise ValueError('端口 0 的 IP 不能与自身网关相同')
        if p1_ip == p1_gw:
            raise ValueError('端口 1 的 IP 不能与自身网关相同')

        p0_vlan = _validate_vlan(options.get('port0_vlan'), '端口 0 VLAN')
        p1_vlan = _validate_vlan(options.get('port1_vlan'), '端口 1 VLAN')

        pi0 = {'ip': p0_ip, 'default_gw': p0_gw}
        pi1 = {'ip': p1_ip, 'default_gw': p1_gw}
        if p0_vlan:
            pi0['vlan'] = p0_vlan
        if p1_vlan:
            pi1['vlan'] = p1_vlan
        entry['port_info'] = [pi0, pi1]

        dut_routes = [
            {'side': f'端口 0 ({port1}) 接口配置', 'dut_ip': f'{p0_gw}/24' + (f' (VLAN {p0_vlan})' if p0_vlan else ''), 'route_hint': f'客户端流量网段 (如 16.0.0.0/8) 下一跳指向 {p0_ip}'},
            {'side': f'端口 1 ({port2}) 接口配置', 'dut_ip': f'{p1_gw}/24' + (f' (VLAN {p1_vlan})' if p1_vlan else ''), 'route_hint': f'服务端流量网段 (如 48.0.0.0/8) 下一跳指向 {p1_ip}'},
        ]
    else:
        p0_gw_mac = _validate_mac(options.get('port0_gw_mac'), '端口 0 网关 MAC')
        p1_gw_mac = _validate_mac(options.get('port1_gw_mac'), '端口 1 网关 MAC')
        p0_vlan = _validate_vlan(options.get('port0_vlan'), '端口 0 VLAN')
        p1_vlan = _validate_vlan(options.get('port1_vlan'), '端口 1 VLAN')

        pi0 = {'dest_mac': p0_gw_mac}
        pi1 = {'dest_mac': p1_gw_mac}
        if mac0:
            pi0['src_mac'] = mac0
        if mac1:
            pi1['src_mac'] = mac1
        if p0_vlan:
            pi0['vlan'] = p0_vlan
        if p1_vlan:
            pi1['vlan'] = p1_vlan
        entry['port_info'] = [pi0, pi1]

        dut_routes = [
            {'side': f'端口 0 ({port1}) 静态邻居', 'dut_ip': f'DUT 接口 MAC 应为 {p0_gw_mac}' + (f' (VLAN {p0_vlan})' if p0_vlan else ''), 'route_hint': f'DUT 路由表需将回程流量转发至 TRex MAC {mac0 or "端口硬件 MAC"}'},
            {'side': f'端口 1 ({port2}) 静态邻居', 'dut_ip': f'DUT 接口 MAC 应为 {p1_gw_mac}' + (f' (VLAN {p1_vlan})' if p1_vlan else ''), 'route_hint': f'DUT 路由表需将去程流量转发至 TRex MAC {mac1 or "端口硬件 MAC"}'},
        ]

    meta = {
        'net_mode': net_mode,
        'port1': port1,
        'port2': port2,
        'pci1': pci0,
        'pci2': pci1,
        'speed_gb': inst['port_bandwidth_gb'],
        'cores': cores,
        'stack': stack or None,
        'options': {
            'port0_ip': options.get('port0_ip'),
            'port0_gw': options.get('port0_gw'),
            'port0_vlan': options.get('port0_vlan'),
            'port0_gw_mac': options.get('port0_gw_mac'),
            'port1_ip': options.get('port1_ip'),
            'port1_gw': options.get('port1_gw'),
            'port1_vlan': options.get('port1_vlan'),
            'port1_gw_mac': options.get('port1_gw_mac'),
            'cores': cores,
            'stack': stack,
        },
    }

    yaml_body = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, default_flow_style=False)
    parsed = yaml.safe_load(yaml_body)
    if not isinstance(parsed, list) or not parsed or 'interfaces' not in parsed[0]:
        raise RuntimeError('生成的 TRex YAML 校验失败')

    yaml_text = f"{META_PREFIX} {json.dumps(meta, ensure_ascii=False)}\n{yaml_body}"
    return yaml_text, meta, dut_routes


def parse_existing_cfg(cfg_path):
    """解析用户现有的 trex_cfg.yaml，返回结构化摘要"""
    if not os.path.exists(cfg_path):
        return None
    raw = Path(cfg_path).read_text(encoding='utf-8', errors='replace')
    meta = None
    for line in raw.splitlines():
        if line.startswith(META_PREFIX):
            try:
                meta = json.loads(line[len(META_PREFIX):].strip())
            except json.JSONDecodeError:
                meta = None
            break

    parsed = None
    try:
        data = yaml.safe_load(raw)
        if isinstance(data, list) and data:
            parsed = data[0]
    except Exception:
        parsed = None

    if not parsed:
        return {'exists': True, 'raw_yaml': raw, 'net_mode': 'unknown'}

    port_info = parsed.get('port_info') or []
    inferred_mode = 'l2'
    if port_info and isinstance(port_info[0], dict) and 'ip' in port_info[0]:
        inferred_mode = 'l3'
    elif meta and meta.get('net_mode'):
        inferred_mode = meta['net_mode']

    return {
        'exists': True,
        'net_mode': (meta or {}).get('net_mode') or inferred_mode,
        'port1': (meta or {}).get('port1'),
        'port2': (meta or {}).get('port2'),
        'interfaces': parsed.get('interfaces') or [],
        'prefix': parsed.get('prefix'),
        'zmq_pub_port': parsed.get('zmq_pub_port'),
        'zmq_rpc_port': parsed.get('zmq_rpc_port'),
        'port_bandwidth_gb': parsed.get('port_bandwidth_gb'),
        'cores': parsed.get('c'),
        'stack': parsed.get('stack'),
        'port_info': port_info,
        'options': (meta or {}).get('options', {}),
        'raw_yaml': raw,
    }
