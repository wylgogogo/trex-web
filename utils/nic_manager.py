import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from utils.log import logger

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF_DIR = os.path.join(BASE_DIR, 'conf')
INVENTORY_PATH = os.path.join(CONF_DIR, 'nic_inventory.json')
NETWORK_CONFIG_PATH = os.path.join(CONF_DIR, 'network_config.json')
ADMIN_OVERRIDES_PATH = os.path.join(CONF_DIR, 'nic_admin_overrides.json')
NM_UNMANAGED_CONF = '/etc/NetworkManager/conf.d/99-trex-unmanaged.conf'

DPDK_DRIVERS = {'vfio-pci', 'uio_pci_generic', 'igb_uio'}
PROTECTED_MANAGEMENT_PCIS = {
    p.strip() for p in os.environ.get('TREX_WEB_MGMT_PCIS', '').split(',') if p.strip()
}
PROTECTED_MANAGEMENT_IFACES = {
    i.strip() for i in os.environ.get('TREX_WEB_MGMT_IFACES', '').split(',') if i.strip()
}

DEVICE_PROFILES = {
    ('0x8086', '0x10fb'): {
        'model': 'Intel 82599ES 10GbE SFP+',
        'kernel_driver': 'ixgbe',
        'media_type': 'optical',
        'speed_gb': 10,
    },
    ('0x8086', '0x10c9'): {
        'model': 'Intel 82576 1GbE RJ45',
        'kernel_driver': 'igb',
        'media_type': 'electrical',
        'speed_gb': 1,
    },
    ('0x8086', '0x1521'): {
        'model': 'Intel I350 1GbE RJ45',
        'kernel_driver': 'igb',
        'media_type': 'electrical',
        'speed_gb': 1,
    },
    ('0x8086', '0x1522'): {
        'model': 'Intel I350 1GbE SFP Fiber',
        'kernel_driver': 'igb',
        'media_type': 'optical',
        'speed_gb': 1,
    },
    ('0x8086', '0x10d3'): {
        'model': 'Intel 82574L 1GbE RJ45',
        'kernel_driver': 'e1000e',
        'media_type': 'electrical',
        'speed_gb': 1,
    },
    ('0x10ec', '0x8167'): {
        'model': 'Realtek RTL8169/8110SC (管理口)',
        'kernel_driver': 'r8169',
        'media_type': 'electrical',
        'speed_gb': 1,
    },
}

_NIC_OP_LOCK = threading.Lock()


def _read_text(path, default=None):
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace').strip()
    except OSError:
        return default


def _run(cmd, timeout=15):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return res.returncode == 0, res.stdout.strip(), res.stderr.strip()
    except Exception as exc:
        return False, '', str(exc)


def _short_pci(full_pci):
    if full_pci and full_pci.startswith('0000:'):
        return full_pci[5:]
    return full_pci


def detect_management_interfaces():
    """动态识别管理网口与默认路由网口，禁止被测试流操作"""
    mgmt_ifaces = set(PROTECTED_MANAGEMENT_IFACES)
    mgmt_pcis = set(PROTECTED_MANAGEMENT_PCIS)

    ok, out, _ = _run(['ip', '-j', 'route', 'show', 'default'])
    if ok and out:
        try:
            for item in json.loads(out):
                dev = item.get('dev')
                if dev:
                    mgmt_ifaces.add(dev)
        except Exception:
            pass

    mgmt_ip = os.environ.get('TREX_WEB_MGMT_IP', '').strip()
    if not mgmt_ip:
        ssh_conn = os.environ.get('SSH_CONNECTION', '').split()
        if len(ssh_conn) >= 3:
            mgmt_ip = ssh_conn[2]

    if mgmt_ip:
        ok, out, _ = _run(['ip', '-j', 'addr', 'show'])
        if ok and out:
            try:
                for item in json.loads(out):
                    ifname = item.get('ifname')
                    for addr in item.get('addr_info', []):
                        if addr.get('local') == mgmt_ip and ifname:
                            mgmt_ifaces.add(ifname)
            except Exception:
                pass

    for ifname in list(mgmt_ifaces):
        dev_link = f'/sys/class/net/{ifname}/device'
        if os.path.exists(dev_link):
            full_pci = os.path.basename(os.path.realpath(dev_link))
            if full_pci:
                mgmt_pcis.add(full_pci)

    return mgmt_ifaces, mgmt_pcis


def _probe_generic_nic_details(full_pci, ifname):
    """当未命中预设芯片表时，通过 ethtool / lspci 自动识别介质类型、速率和型号"""
    media_type = 'unknown'
    speed_gb = 1
    model = None

    if ifname:
        ok, out, _ = _run(['ethtool', ifname], timeout=5)
        if ok and out:
            if 'FIBRE' in out or 'SFP' in out or 'CR' in out or 'LR' in out or 'SR' in out:
                media_type = 'optical'
            elif 'TP' in out or 'Twisted Pair' in out:
                media_type = 'electrical'
            if '10000base' in out or '10000Mb' in out:
                speed_gb = 10
            elif '25000base' in out:
                speed_gb = 25
            elif '40000base' in out:
                speed_gb = 40

    ok_pci, out_pci, _ = _run(['lspci', '-s', full_pci], timeout=5)
    if ok_pci and out_pci and ':' in out_pci:
        parts = out_pci.split(':', 2)
        model = parts[-1].strip() if len(parts) >= 2 else out_pci.strip()

    return media_type, speed_gb, model


def _scan_sysfs_nics():
    """扫描当前 sysfs 中全部以太网 PCI 设备"""
    mgmt_ifaces, mgmt_pcis = detect_management_interfaces()
    pci_root = Path('/sys/bus/pci/devices')
    devices = {}

    if not pci_root.exists():
        return devices

    for dev_dir in sorted(pci_root.iterdir()):
        cls_val = _read_text(dev_dir / 'class', '')
        if not cls_val.startswith('0x0200'):
            continue

        full_pci = dev_dir.name
        short_pci = _short_pci(full_pci)
        vendor = (_read_text(dev_dir / 'vendor', '') or '').lower()
        device = (_read_text(dev_dir / 'device', '') or '').lower()
        profile = DEVICE_PROFILES.get((vendor, device))

        current_driver = None
        drv_link = dev_dir / 'driver'
        if drv_link.exists():
            current_driver = os.path.basename(os.path.realpath(drv_link))

        iommu_group = None
        iommu_link = dev_dir / 'iommu_group'
        if iommu_link.exists():
            try:
                iommu_group = int(os.path.basename(os.path.realpath(iommu_link)))
            except ValueError:
                iommu_group = None

        ifname = None
        mac = None
        net_dir = dev_dir / 'net'
        if net_dir.exists():
            ifaces = sorted(os.listdir(net_dir))
            if ifaces:
                ifname = ifaces[0]
                mac = _read_text(net_dir / ifname / 'address')

        if profile:
            model = profile['model']
            media_type = profile['media_type']
            speed_gb = profile['speed_gb']
            kernel_driver = profile['kernel_driver']
        else:
            probe_media, probe_speed, probe_model = _probe_generic_nic_details(full_pci, ifname)
            model = probe_model or f'Ethernet ({vendor}:{device})'
            media_type = probe_media
            speed_gb = probe_speed
            kernel_driver = current_driver if (current_driver and current_driver not in DPDK_DRIVERS) else 'unknown'

        is_mgmt = (full_pci in mgmt_pcis) or (ifname in mgmt_ifaces)

        devices[short_pci] = {
            'pci': short_pci,
            'full_pci': full_pci,
            'vendor': vendor,
            'device': device,
            'model': model,
            'media_type': media_type,
            'speed_gb': speed_gb,
            'kernel_driver': kernel_driver,
            'current_driver': current_driver,
            'iommu_group': iommu_group,
            'ifname': ifname,
            'mac': mac,
            'is_management': is_mgmt,
        }

    return devices


def _load_admin_overrides():
    default = {
        'management_mode': 'auto',
        'management_pcis': [],
        'name_overrides': {},
        'pair_overrides': {},
    }
    if not os.path.exists(ADMIN_OVERRIDES_PATH):
        return default
    try:
        raw = json.loads(Path(ADMIN_OVERRIDES_PATH).read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            return default
        mode = str(raw.get('management_mode') or 'auto').strip().lower()
        if mode not in ('auto', 'manual'):
            mode = 'auto'
        mgmt_pcis = []
        seen = set()
        for item in raw.get('management_pcis') or []:
            sp = _short_pci(str(item).strip())
            if sp and sp not in seen:
                seen.add(sp)
                mgmt_pcis.append(sp)
        name_ov = {}
        for k, v in (raw.get('name_overrides') or {}).items():
            sp = _short_pci(str(k).strip())
            sv = str(v or '').strip()
            if sp and sv:
                name_ov[sp] = sv
        pair_ov = {}
        for k, v in (raw.get('pair_overrides') or {}).items():
            sk = _short_pci(str(k).strip())
            sv = _short_pci(str(v or '').strip())
            if sk and sv and sk != sv:
                pair_ov[sk] = sv
        return {
            'management_mode': mode,
            'management_pcis': mgmt_pcis,
            'name_overrides': name_ov,
            'pair_overrides': pair_ov,
        }
    except Exception:
        return default


def _save_admin_overrides(data):
    os.makedirs(CONF_DIR, exist_ok=True)
    tmp_path = ADMIN_OVERRIDES_PATH + '.tmp'
    Path(tmp_path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp_path, ADMIN_OVERRIDES_PATH)


def load_or_refresh_inventory():
    """加载持久化硬件清单并用实时 sysfs 数据与管理员覆盖配置刷新"""
    existing = {}
    if os.path.exists(INVENTORY_PATH):
        try:
            existing = json.loads(Path(INVENTORY_PATH).read_text(encoding='utf-8'))
        except Exception:
            existing = {}

    overrides = _load_admin_overrides()
    manual_mgmt_mode = overrides['management_mode'] == 'manual'
    manual_mgmt_set = set(overrides['management_pcis'])
    name_overrides = overrides['name_overrides']
    protected_short_pcis = {_short_pci(p) for p in PROTECTED_MANAGEMENT_PCIS}

    live = _scan_sysfs_nics()
    merged = dict(existing)

    for pci, info in live.items():
        prev = merged.get(pci, {})
        detected_ifname = info['ifname'] or prev.get('detected_ifname') or prev.get('ifname')
        custom_name = (name_overrides.get(pci) or '').strip()
        effective_ifname = custom_name or detected_ifname
        auto_is_mgmt = bool(info['is_management'])
        if manual_mgmt_mode:
            effective_is_mgmt = (pci in manual_mgmt_set) or (pci in protected_short_pcis)
        else:
            effective_is_mgmt = auto_is_mgmt

        record = {
            'pci': pci,
            'full_pci': info['full_pci'],
            'vendor': info['vendor'],
            'device': info['device'],
            'model': info['model'] if info['model'] else prev.get('model', ''),
            'media_type': info['media_type'] if info['media_type'] != 'unknown' else prev.get('media_type', 'unknown'),
            'speed_gb': info['speed_gb'] or prev.get('speed_gb', 1),
            'kernel_driver': info['kernel_driver'] if info['kernel_driver'] != 'unknown' else prev.get('kernel_driver', 'unknown'),
            'ifname': effective_ifname,
            'detected_ifname': detected_ifname,
            'custom_name': custom_name,
            'mac': info['mac'] or prev.get('mac'),
            'iommu_group': info['iommu_group'] if info['iommu_group'] is not None else prev.get('iommu_group'),
            'is_management': effective_is_mgmt,
            'auto_is_management': auto_is_mgmt,
        }
        merged[pci] = record

    os.makedirs(CONF_DIR, exist_ok=True)
    Path(INVENTORY_PATH).write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding='utf-8')
    return merged, live


def _build_auto_network_config(inventory):
    """首次部署无 network_config.json 时，按光学/电口类型自动生成默认仿真机箱布局"""
    overrides = _load_admin_overrides()
    pair_overrides = overrides.get('pair_overrides') or {}
    optical = []
    electrical = []
    for pci in sorted(inventory.keys()):
        rec = inventory[pci]
        if rec.get('is_management'):
            continue
        if rec.get('media_type') == 'optical':
            optical.append(rec)
        else:
            electrical.append(rec)

    def _resolve_pair_name(items, idx):
        cur_pci = items[idx]['pci']
        ov_pci = pair_overrides.get(cur_pci)
        if ov_pci and ov_pci in inventory and not inventory[ov_pci].get('is_management'):
            return inventory[ov_pci].get('ifname') or ov_pci
        if ov_pci is None and not pair_overrides:
            if idx % 2 == 0 and idx + 1 < len(items):
                return items[idx + 1].get('ifname') or items[idx + 1]['pci']
            if idx % 2 == 1:
                return items[idx - 1].get('ifname') or items[idx - 1]['pci']
        return ''

    slots = []
    if optical:
        cols = min(8, max(2, len(optical)))
        slots.append({
            'id': 'slot_optical_auto',
            'title': f'光口网卡 ({len(optical)}口 SFP+)',
            'type': 'optical',
            'layout': 'single-row',
            'cols': cols,
            'row_count': 1,
            'special': False,
            'ports': [
                {
                    'name': n.get('ifname') or n['pci'],
                    'pair': _resolve_pair_name(optical, i),
                    'label': str(i + 1),
                    'pci': n['pci'],
                    'media_type': 'optical',
                    'speed_gb': n.get('speed_gb') or 10,
                    'position': i,
                }
                for i, n in enumerate(optical)
            ],
        })

    if electrical:
        use_dual = len(electrical) >= 6
        cols = (len(electrical) + 1) // 2 if use_dual else max(2, len(electrical))
        slots.append({
            'id': 'slot_electrical_auto',
            'title': f'电口网卡 ({len(electrical)}口 RJ45)',
            'type': 'electrical',
            'layout': 'dual-row' if use_dual else 'single-row',
            'cols': cols,
            'row_count': 2 if use_dual else 1,
            'special': use_dual,
            'ports': [
                {
                    'name': n.get('ifname') or n['pci'],
                    'pair': _resolve_pair_name(electrical, i),
                    'label': str(i + 1),
                    'pci': n['pci'],
                    'media_type': 'electrical',
                    'speed_gb': n.get('speed_gb') or 1,
                    'position': i,
                }
                for i, n in enumerate(electrical)
            ],
        })

    return {
        'chassis_name': 'TRex 仿真测试设备前面板 (自动识别)',
        'rows': [{'id': 'row1', 'title': '设备前面板槽位', 'slots': slots}] if slots else [],
    }


def _load_network_config(inventory=None):
    if os.path.exists(NETWORK_CONFIG_PATH):
        try:
            cfg = json.loads(Path(NETWORK_CONFIG_PATH).read_text(encoding='utf-8'))
            if cfg.get('rows'):
                return cfg
        except Exception:
            pass
    if inventory is not None:
        return _build_auto_network_config(inventory)
    return {'chassis_name': 'TRex 仿真测试设备前面板', 'rows': []}


def _get_ipv4_addrs():
    addrs = {}
    ok, out, _ = _run(['ip', '-j', '-4', 'addr', 'show'])
    if not ok or not out:
        return addrs
    try:
        for item in json.loads(out):
            ifname = item.get('ifname')
            ips = []
            for info in item.get('addr_info', []):
                if info.get('local') and info.get('prefixlen') is not None:
                    ips.append(f"{info['local']}/{info['prefixlen']}")
            if ifname and ips:
                addrs[ifname] = ips
    except Exception:
        pass
    return addrs


def _check_interface_link(ifname):
    """检测内核态网口链路与速率（自动先拉起 admin UP 以便检测载波）"""
    if not ifname or not os.path.exists(f'/sys/class/net/{ifname}'):
        return None, None

    flags_raw = _read_text(f'/sys/class/net/{ifname}/flags')
    try:
        is_admin_up = bool(int(flags_raw, 16) & 0x1) if flags_raw else False
    except ValueError:
        is_admin_up = False

    mgmt_ifaces, _ = detect_management_interfaces()
    if not is_admin_up and ifname not in mgmt_ifaces:
        _run(['ip', 'link', 'set', ifname, 'up'])
        time.sleep(0.05)

    carrier = _read_text(f'/sys/class/net/{ifname}/carrier')
    operstate = _read_text(f'/sys/class/net/{ifname}/operstate')
    speed_raw = _read_text(f'/sys/class/net/{ifname}/speed')

    link_up = (carrier == '1') or (operstate == 'up')
    speed_mbps = None
    if link_up and speed_raw and speed_raw not in ('-1', '65535'):
        try:
            speed_val = int(speed_raw)
            if speed_val > 0:
                speed_mbps = speed_val
        except ValueError:
            pass
    return link_up, speed_mbps


def check_environment():
    """检查 DPDK 运行依赖（Hugepages / 内核模块 / hugetlbfs / NM 排除配置）"""
    meminfo = _read_text('/proc/meminfo', '') or ''
    hp_total = 0
    hp_free = 0
    for line in meminfo.splitlines():
        if line.startswith('HugePages_Total:'):
            hp_total = int(line.split()[1])
        elif line.startswith('HugePages_Free:'):
            hp_free = int(line.split()[1])

    modules = _read_text('/proc/modules', '') or ''
    loaded_mods = {line.split()[0] for line in modules.splitlines() if line.strip()}

    mounts = _read_text('/proc/mounts', '') or ''
    hugetlbfs_mounted = any('hugetlbfs' in line for line in mounts.splitlines())

    return {
        'hugepages_total': hp_total,
        'hugepages_free': hp_free,
        'hugepages_ok': hp_total >= 1024,
        'hugetlbfs_mounted': hugetlbfs_mounted,
        'vfio_loaded': 'vfio_pci' in loaded_mods,
        'uio_loaded': 'uio_pci_generic' in loaded_mods,
        'nm_unmanaged_configured': os.path.exists(NM_UNMANAGED_CONF),
    }


def ensure_environment():
    """自愈修复 DPDK 运行环境（大页、内核模块、hugetlbfs、NM 规则）"""
    steps = []
    env = check_environment()

    if not env['vfio_loaded']:
        ok, _, err = _run(['modprobe', 'vfio-pci'])
        steps.append(f"加载 vfio-pci: {'成功' if ok else '失败(' + err + ')'}")
    else:
        steps.append('vfio-pci 模块已就绪')

    if not env['uio_loaded']:
        ok, _, err = _run(['modprobe', 'uio_pci_generic'])
        steps.append(f"加载 uio_pci_generic: {'成功' if ok else '失败(' + err + ')'}")
    else:
        steps.append('uio_pci_generic 模块已就绪')

    if not env['hugepages_ok']:
        hp_file = '/sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages'
        try:
            Path(hp_file).write_text('2048\n', encoding='utf-8')
            steps.append('已分配 2048 个 2MB 大页 (4 GiB)')
        except OSError as exc:
            ok, _, err = _run(['sysctl', '-w', 'vm.nr_hugepages=2048'])
            steps.append(f"分配大页: {'成功' if ok else '失败(' + str(exc) + '/' + err + ')'}")
    else:
        steps.append(f"Hugepages 已就绪 ({env['hugepages_total']} 页, 空闲 {env['hugepages_free']} 页)")

    if not env['hugetlbfs_mounted']:
        os.makedirs('/dev/hugepages', exist_ok=True)
        ok, _, err = _run(['mount', '-t', 'hugetlbfs', 'nodev', '/dev/hugepages'])
        steps.append(f"挂载 /dev/hugepages: {'成功' if ok else '失败(' + err + ')'}")
    else:
        steps.append('hugetlbfs 已挂载')

    new_env = check_environment()
    return new_env, steps


def _resolve_port_records(port_names):
    """将网口名称或 PCI 地址解析为完整硬件记录，并校验非管理口"""
    inventory, live = load_or_refresh_inventory()
    cfg = _load_network_config(inventory)

    name_to_pci = {}
    for row in cfg.get('rows', []):
        for slot in row.get('slots', []):
            for p in slot.get('ports', []):
                if p.get('name') and p.get('pci'):
                    name_to_pci[p['name']] = p['pci']

    for pci, rec in inventory.items():
        if rec.get('ifname'):
            name_to_pci.setdefault(rec['ifname'], pci)
        if rec.get('detected_ifname'):
            name_to_pci.setdefault(rec['detected_ifname'], pci)

    resolved = []
    for pname in port_names:
        pci = name_to_pci.get(pname)
        if not pci and pname in inventory:
            pci = pname
        if not pci or pci not in inventory:
            raise ValueError(f'未识别的网口: {pname}')

        rec = dict(inventory[pci])
        live_rec = live.get(pci, {})
        rec['current_driver'] = live_rec.get('current_driver')
        if rec.get('is_management'):
            raise ValueError(f'安全拦截：禁止操作管理网口 {pname} ({pci})')
        resolved.append(rec)

    return resolved, inventory, live


def _choose_dpdk_driver(records, inventory):
    groups = {r.get('iommu_group') for r in records}
    selected_pcis = {r['pci'] for r in records}

    for g in groups:
        if g is None:
            return 'uio_pci_generic'
        peers_in_group = [
            pci for pci, rec in inventory.items()
            if rec.get('iommu_group') == g and not rec.get('is_management')
        ]
        if any(pci not in selected_pcis for pci in peers_in_group):
            return 'uio_pci_generic'

    return 'vfio-pci'


def _sysfs_bind_pci(full_pci, target_driver):
    """通过 Linux sysfs driver_override 原子切换 PCI 驱动"""
    dev_path = Path(f'/sys/bus/pci/devices/{full_pci}')
    if not dev_path.exists():
        raise RuntimeError(f'PCI 设备不存在: {full_pci}')

    drv_link = dev_path / 'driver'
    current_driver = os.path.basename(os.path.realpath(drv_link)) if drv_link.exists() else None
    if current_driver == target_driver:
        return f'{full_pci} 已绑定 {target_driver}'

    if current_driver:
        unbind_path = drv_link / 'unbind'
        unbind_path.write_text(f'{full_pci}\n', encoding='utf-8')
        time.sleep(0.05)

    override_path = dev_path / 'driver_override'
    override_path.write_text(f'{target_driver}\n', encoding='utf-8')

    bind_path = Path(f'/sys/bus/pci/drivers/{target_driver}/bind')
    if not bind_path.exists():
        _run(['modprobe', target_driver.replace('-', '_')])

    try:
        bind_path.write_text(f'{full_pci}\n', encoding='utf-8')
    finally:
        try:
            override_path.write_text('\n', encoding='utf-8')
        except OSError:
            pass

    time.sleep(0.1)
    new_drv = os.path.basename(os.path.realpath(drv_link)) if drv_link.exists() else None
    if new_drv != target_driver:
        raise RuntimeError(f'绑定 {full_pci} 到 {target_driver} 失败，当前驱动为 {new_drv}')
    return f'{full_pci}: {current_driver or "none"} -> {target_driver}'


def probe_missing_macs_if_idle(short_pcis):
    """当未运行 TRex 时，对处于 DPDK 态且缺少 MAC 缓存的网口短暂恢复内核态读取硬件 MAC 后再绑回"""
    normalized = [_short_pci(str(p).strip()) for p in (short_pcis or []) if str(p).strip()]
    with _NIC_OP_LOCK:
        inventory, live = load_or_refresh_inventory()
        if not normalized or _find_trex_pids_using_pcis(normalized):
            return inventory, live

        probed_any = False
        for pci in normalized:
            inv = inventory.get(pci) or {}
            lv = live.get(pci) or {}
            if inv.get('mac'):
                continue
            dpdk_drv = lv.get('current_driver')
            kernel_drv = inv.get('kernel_driver')
            full_pci = inv.get('full_pci') or f'0000:{pci}'
            if dpdk_drv not in DPDK_DRIVERS or not kernel_drv or kernel_drv == 'unknown':
                continue

            try:
                _sysfs_bind_pci(full_pci, kernel_drv)
                dev_net = Path(f'/sys/bus/pci/devices/{full_pci}/net')
                ifaces = []
                for _ in range(10):
                    if dev_net.exists():
                        ifaces = sorted(os.listdir(dev_net))
                        if ifaces:
                            break
                    time.sleep(0.1)
                if ifaces:
                    load_or_refresh_inventory()
                    for iface in ifaces:
                        _run(['ip', 'addr', 'flush', 'dev', iface])
                        _run(['ip', 'link', 'set', iface, 'down'])
                probed_any = True
            except Exception as exc:
                logger.warning(f'临时探测网口 {pci} 硬件 MAC 失败: {exc}')
            finally:
                try:
                    _sysfs_bind_pci(full_pci, dpdk_drv)
                except Exception as exc:
                    logger.warning(f'探测后恢复网口 {pci} 至 {dpdk_drv} 失败: {exc}')

        if probed_any:
            inventory, live = load_or_refresh_inventory()
        return inventory, live


def _find_trex_pids_using_pcis(pcis):
    hits = []
    proc_root = Path('/proc')
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        cmdline_raw = _read_text(entry / 'cmdline', '')
        if not cmdline_raw or 't-rex-64' not in cmdline_raw:
            continue
        cmdline = cmdline_raw.replace('\x00', ' ')
        m = re.search(r'--cfg\s+(\S+)', cmdline)
        if m:
            cfg_text = _read_text(m.group(1), '') or ''
            if any(pci in cfg_text for pci in pcis):
                hits.append(int(entry.name))
    return hits


def prepare_port_pair(port1, port2):
    """自动完成 DPDK 环境自愈、清理内核 IP/Link 并绑定两个网口到 DPDK 驱动"""
    with _NIC_OP_LOCK:
        records, inventory, _ = _resolve_port_records([port1, port2])
        if records[0]['pci'] == records[1]['pci']:
            raise ValueError('不能选择同一个网口')
        if records[0]['kernel_driver'] != records[1]['kernel_driver']:
            raise ValueError(
                f"不能混用不同型号的网口: {port1}({records[0]['kernel_driver']}) 与 {port2}({records[1]['kernel_driver']})"
            )

        active_pids = _find_trex_pids_using_pcis([r['pci'] for r in records])
        if active_pids:
            raise RuntimeError(f'网口正被活跃的 TRex 进程占用 (PID: {active_pids})，请先停止对应打流任务')

        env, env_steps = ensure_environment()
        if not env['hugepages_ok']:
            raise RuntimeError(f"系统大页内存不足: HugePages_Total={env['hugepages_total']}")

        target_driver = _choose_dpdk_driver(records, inventory)
        steps = list(env_steps)
        steps.append(f'为网口对 {port1} ↔ {port2} 选择 DPDK 驱动: {target_driver}')

        for rec in records:
            sysfs_ifname = rec.get('detected_ifname') or rec.get('ifname')
            if rec.get('current_driver') not in DPDK_DRIVERS and sysfs_ifname and os.path.exists(f'/sys/class/net/{sysfs_ifname}'):
                _run(['ip', 'addr', 'flush', 'dev', sysfs_ifname])
                _run(['ip', 'link', 'set', sysfs_ifname, 'down'])
                steps.append(f'已清理 {sysfs_ifname} IP 并置为 down')

        for rec in records:
            msg = _sysfs_bind_pci(rec['full_pci'], target_driver)
            steps.append(msg)

        return {
            'ports': records,
            'dpdk_driver': target_driver,
            'environment': env,
            'steps': steps,
        }


def restore_port_pair_to_kernel(port1, port2):
    """将网口对从 DPDK 解绑并恢复内核驱动与链路检测状态（不配 IP）"""
    with _NIC_OP_LOCK:
        records, _, _ = _resolve_port_records([port1, port2])
        active_pids = _find_trex_pids_using_pcis([r['pci'] for r in records])
        if active_pids:
            raise RuntimeError(f'网口正被 TRex 进程占用 (PID: {active_pids})，无法解绑')

        steps = []
        for rec in records:
            kdrv = rec.get('kernel_driver')
            if not kdrv or kdrv == 'unknown':
                raise RuntimeError(f"未知网口 {rec['pci']} 的原内核驱动")
            msg = _sysfs_bind_pci(rec['full_pci'], kdrv)
            steps.append(msg)

        time.sleep(0.4)
        for rec in records:
            dev_net = Path(f"/sys/bus/pci/devices/{rec['full_pci']}/net")
            if dev_net.exists():
                for iface in sorted(os.listdir(dev_net)):
                    _run(['ip', 'addr', 'flush', 'dev', iface])
                    _run(['ip', 'link', 'set', iface, 'up'])
                    steps.append(f'已恢复 {iface} ({kdrv}) 并启用网线链路检测')

        load_or_refresh_inventory()
        return steps


def ensure_cfg_ports_ready(cfg_path):
    """打流前自检：读取 trex_cfg.yaml 中的 interfaces，确保全处于 DPDK 绑定且大页就绪"""
    if not os.path.exists(cfg_path):
        raise FileNotFoundError(f'TRex 配置文件不存在: {cfg_path}')

    import yaml
    data = yaml.safe_load(Path(cfg_path).read_text(encoding='utf-8'))
    if not isinstance(data, list) or not data:
        raise ValueError(f'TRex 配置文件格式无效: {cfg_path}')

    interfaces = data[0].get('interfaces') or []
    short_pcis = [_short_pci(str(x).strip()) for x in interfaces if str(x).strip()]
    if len(short_pcis) < 2:
        raise ValueError(f'配置文件缺少成对的 interfaces: {cfg_path}')

    env, _ = ensure_environment()
    if not env['hugepages_ok']:
        raise RuntimeError(f"大页内存不足: HugePages_Total={env['hugepages_total']}")

    inventory, live = load_or_refresh_inventory()
    need_prepare = False
    resolved_names = []
    for pci in short_pcis[:2]:
        rec = inventory.get(pci)
        if not rec:
            raise ValueError(f'配置文件中的 PCI 网口不存在: {pci}')
        if rec.get('is_management'):
            raise ValueError(f'安全拦截：配置文件引用了管理网口 {pci}')
        cur_drv = (live.get(pci) or {}).get('current_driver')
        if cur_drv not in DPDK_DRIVERS:
            need_prepare = True
        resolved_names.append(rec.get('ifname') or pci)

    if need_prepare:
        logger.info(f'检测到端口未就绪，自动执行 DPDK 绑定: {resolved_names}')
        return prepare_port_pair(resolved_names[0], resolved_names[1])

    return {'ports': short_pcis[:2], 'steps': ['DPDK 端口与大页均已就绪'], 'environment': env}


def _build_port_info(port_cfg, slot_type, fallback_position, inventory, live, ipv4_map, allocations_map):
    name = port_cfg['name']
    pci = port_cfg.get('pci')
    if not pci:
        for k, v in inventory.items():
            if v.get('ifname') == name:
                pci = k
                break

    inv = inventory.get(pci, {}) if pci else {}
    lv = live.get(pci, {}) if pci else {}
    cur_drv = lv.get('current_driver')
    dpdk_ready = cur_drv in DPDK_DRIVERS
    driver_state = 'dpdk' if dpdk_ready else ('kernel' if cur_drv else 'unbound')

    sysfs_ifname = lv.get('ifname') or inv.get('detected_ifname') or inv.get('ifname') or name
    link_up = None
    link_speed = None
    if driver_state == 'kernel':
        link_up, link_speed = _check_interface_link(sysfs_ifname)

    media_type = port_cfg.get('media_type')
    if not media_type or media_type == 'unknown':
        if slot_type in ('optical', 'electrical'):
            media_type = slot_type
        else:
            media_type = inv.get('media_type', 'electrical')

    alloc = allocations_map.get(name)
    pos = port_cfg.get('position')
    if pos is None:
        pos = fallback_position

    return {
        'name': name,
        'pair': port_cfg.get('pair', ''),
        'label': port_cfg.get('label', ''),
        'position': int(pos),
        'pci': pci,
        'full_pci': inv.get('full_pci') or (f'0000:{pci}' if pci else None),
        'mac': lv.get('mac') or inv.get('mac'),
        'model': inv.get('model', ''),
        'media_type': media_type,
        'speed_gb': port_cfg.get('speed_gb') or inv.get('speed_gb', 1),
        'kernel_driver': inv.get('kernel_driver', 'unknown'),
        'current_driver': cur_drv,
        'driver_state': driver_state,
        'dpdk_ready': dpdk_ready,
        'iommu_group': inv.get('iommu_group'),
        'link_up': link_up,
        'link_speed': link_speed,
        'ipv4_addrs': ipv4_map.get(sysfs_ifname, []),
        'available': port_cfg.get('available', True),
        'enabled': port_cfg.get('enabled', True),
        'allocated_by': alloc.get('username') if alloc else None,
        'allocated_at': alloc.get('allocated_at') if alloc else None,
    }


def get_all_ports_status(allocations_map=None):
    """汇总网口拓扑 + 硬件/驱动/链路实时状态 + 环境健康状态"""
    allocations_map = allocations_map or {}
    inventory, live = load_or_refresh_inventory()
    cfg = _load_network_config(inventory)
    ipv4_map = _get_ipv4_addrs()
    env = check_environment()

    rows_out = []
    flat_ports = []

    for row in cfg.get('rows', []):
        slots_out = []
        for slot in row.get('slots', []):
            slot_type = slot.get('type', 'electrical')
            raw_ports = slot.get('ports', [])
            ports_out = []
            for idx, port_cfg in enumerate(raw_ports):
                port_info = _build_port_info(
                    port_cfg, slot_type, idx, inventory, live, ipv4_map, allocations_map
                )
                ports_out.append(port_info)
                flat_ports.append(port_info)

            row_count = slot.get('row_count')
            if not row_count:
                row_count = 2 if slot.get('layout') == 'dual-row' else 1
            cols = slot.get('cols')
            if not cols:
                cols = max(1, (len(ports_out) + row_count - 1) // row_count) if ports_out else 4

            slots_out.append({
                'id': slot.get('id'),
                'title': slot.get('title'),
                'type': slot_type,
                'layout': slot.get('layout', 'dual-row' if row_count >= 2 else 'single-row'),
                'cols': int(cols),
                'row_count': int(row_count),
                'special': bool(slot.get('special', False)),
                'ports': ports_out,
            })

        rows_out.append({
            'id': row.get('id'),
            'title': row.get('title'),
            'slots': slots_out,
        })

    return {
        'chassis_name': cfg.get('chassis_name', 'TRex 仿真测试设备前面板'),
        'rows': rows_out,
        'ports': flat_ports,
        'environment': env,
    }


def discover_all_nics(allocations_map=None):
    """管理员一键识别主机上所有物理网卡（同时返回全量网卡、非管理测试口与管理口列表）"""
    allocations_map = allocations_map or {}
    inventory, live = load_or_refresh_inventory()
    overrides = _load_admin_overrides()
    pair_overrides = dict(overrides.get('pair_overrides') or {})
    ipv4_map = _get_ipv4_addrs()
    cfg = _load_network_config(inventory)

    name_to_pci = {}
    for pci_k, rec_v in inventory.items():
        if rec_v.get('ifname'):
            name_to_pci[rec_v['ifname']] = pci_k
        if rec_v.get('detected_ifname'):
            name_to_pci.setdefault(rec_v['detected_ifname'], pci_k)

    placed_pcis = set()
    cfg_pairs = {}
    for row in cfg.get('rows', []):
        for slot in row.get('slots', []):
            for p in slot.get('ports', []):
                ppci = p.get('pci')
                if ppci:
                    placed_pcis.add(ppci)
                    if p.get('pair'):
                        partner_pci = name_to_pci.get(p['pair']) or (_short_pci(p['pair']) if _short_pci(p['pair']) in inventory else None)
                        if partner_pci and partner_pci != ppci:
                            cfg_pairs[ppci] = partner_pci

    nics = []
    all_nics = []
    management_nics = []

    for pci in sorted(inventory.keys()):
        inv = inventory[pci]
        lv = live.get(pci, {})
        cur_drv = lv.get('current_driver')
        dpdk_ready = cur_drv in DPDK_DRIVERS
        driver_state = 'dpdk' if dpdk_ready else ('kernel' if cur_drv else 'unbound')
        sysfs_ifname = lv.get('ifname') or inv.get('detected_ifname') or inv.get('ifname') or pci
        logical_name = inv.get('ifname') or sysfs_ifname
        is_mgmt = bool(inv.get('is_management'))

        link_up = None
        link_speed = None
        if driver_state == 'kernel':
            link_up, link_speed = _check_interface_link(sysfs_ifname)

        alloc = allocations_map.get(logical_name) or allocations_map.get(sysfs_ifname)
        ipv4_addrs = ipv4_map.get(sysfs_ifname, [])

        pair_pci = ''
        pair_name = ''
        if not is_mgmt:
            cand_pair_pci = pair_overrides.get(pci) or cfg_pairs.get(pci) or ''
            if cand_pair_pci and cand_pair_pci in inventory and cand_pair_pci != pci and not inventory[cand_pair_pci].get('is_management'):
                pair_pci = cand_pair_pci
                pair_name = inventory[cand_pair_pci].get('ifname') or cand_pair_pci

        entry = {
            'name': logical_name,
            'detected_ifname': inv.get('detected_ifname') or sysfs_ifname,
            'custom_name': inv.get('custom_name') or '',
            'pci': pci,
            'full_pci': inv.get('full_pci') or f'0000:{pci}',
            'mac': lv.get('mac') or inv.get('mac'),
            'model': inv.get('model', ''),
            'media_type': inv.get('media_type', 'electrical'),
            'speed_gb': inv.get('speed_gb', 1),
            'kernel_driver': inv.get('kernel_driver', 'unknown'),
            'current_driver': cur_drv,
            'driver_state': driver_state,
            'dpdk_ready': dpdk_ready,
            'iommu_group': inv.get('iommu_group'),
            'link_up': link_up,
            'link_speed': link_speed,
            'ipv4_addrs': ipv4_addrs,
            'is_management': is_mgmt,
            'auto_is_management': bool(inv.get('auto_is_management', False)),
            'pair_pci': pair_pci,
            'pair_name': pair_name,
            'placed': pci in placed_pcis,
            'allocated_by': alloc.get('username') if alloc else None,
        }
        all_nics.append(entry)

        if is_mgmt:
            management_nics.append({
                'name': logical_name,
                'pci': pci,
                'mac': entry['mac'],
                'model': entry['model'],
                'ipv4_addrs': ipv4_addrs,
            })
        else:
            nics.append(entry)

    return {
        'nics': nics,
        'all_nics': all_nics,
        'placed_pcis': sorted(placed_pcis),
        'management_nics': management_nics,
        'management_mode': overrides['management_mode'],
        'management_pcis': overrides['management_pcis'],
    }


def save_admin_nic_config(payload, allocations_map=None):
    """管理员保存全量网卡映射名、管理口定义与双向配对关系"""
    if not isinstance(payload, dict):
        raise ValueError('配置数据格式错误')

    allocations_map = allocations_map or {}
    inventory, _ = load_or_refresh_inventory()

    mgmt_mode = str(payload.get('management_mode') or 'manual').strip().lower()
    if mgmt_mode not in ('auto', 'manual'):
        raise ValueError(f'不支持的管理口识别模式: {mgmt_mode}')

    raw_mgmt_pcis = payload.get('management_pcis') or []
    mgmt_pcis = []
    mgmt_set = set()
    for item in raw_mgmt_pcis:
        pci = _short_pci(str(item).strip())
        if not pci or pci not in inventory:
            raise ValueError(f'管理口 PCI 不存在: {item}')
        if pci in mgmt_set:
            continue
        inv = inventory[pci]
        alloc = allocations_map.get(inv.get('ifname')) or allocations_map.get(inv.get('detected_ifname'))
        if mgmt_mode == 'manual' and alloc:
            raise ValueError(f'网口 {inv.get("ifname") or pci} ({pci}) 当前已被用户 {alloc.get("username")} 占用，无法设为管理口')
        mgmt_set.add(pci)
        mgmt_pcis.append(pci)

    if mgmt_mode == 'manual' and not mgmt_pcis:
        raise ValueError('手动模式下至少需要保留一个管理网口')

    raw_name_ov = payload.get('name_overrides') or {}
    name_overrides = {}
    name_pattern = re.compile(r'^[A-Za-z0-9._:-]{1,48}$')
    for k, v in raw_name_ov.items():
        pci = _short_pci(str(k).strip())
        if pci not in inventory:
            raise ValueError(f'名称映射对应的 PCI 不存在: {k}')
        val = str(v or '').strip()
        if not val:
            continue
        if not name_pattern.match(val):
            raise ValueError(f'自定义网卡名称不合法: {val}（仅允许字母、数字、._:-，长度 1~48）')
        detected = inventory[pci].get('detected_ifname') or ''
        if val != detected:
            name_overrides[pci] = val

    # 校验所有网卡的有效名称全局唯一
    seen_names = {}
    for pci, inv in inventory.items():
        eff_name = name_overrides.get(pci) or inv.get('detected_ifname') or pci
        if eff_name in seen_names and seen_names[eff_name] != pci:
            raise ValueError(f'网卡名称重复: {eff_name} 同时映射到了 {seen_names[eff_name]} 与 {pci}')
        seen_names[eff_name] = pci

    # 计算最终管理口集合用于校验配对
    effective_mgmt_set = set(mgmt_pcis) if mgmt_mode == 'manual' else {
        pci for pci, inv in inventory.items() if inv.get('auto_is_management')
    }
    protected_short_pcis = {_short_pci(p) for p in PROTECTED_MANAGEMENT_PCIS}
    effective_mgmt_set.update(protected_short_pcis)

    # 规范化双向配对映射
    raw_pair_ov = payload.get('pair_overrides') or {}
    pair_overrides = {}
    for k, v in raw_pair_ov.items():
        a = _short_pci(str(k).strip())
        b = _short_pci(str(v or '').strip())
        if not a or not b:
            continue
        if a not in inventory:
            raise ValueError(f'配对 PCI 不存在: {a}')
        if b not in inventory:
            raise ValueError(f'配对目标 PCI 不存在: {b}')
        if a == b:
            continue
        if a in effective_mgmt_set or b in effective_mgmt_set:
            raise ValueError(f'安全拦截：管理网口不能参与打流配对 ({a} <-> {b})')
        # 清理旧冲突保证严格双向 1:1
        old_a = pair_overrides.pop(a, None)
        if old_a and pair_overrides.get(old_a) == a:
            pair_overrides.pop(old_a, None)
        old_b = pair_overrides.pop(b, None)
        if old_b and pair_overrides.get(old_b) == b:
            pair_overrides.pop(old_b, None)
        pair_overrides[a] = b
        pair_overrides[b] = a

    _save_admin_overrides({
        'management_mode': mgmt_mode,
        'management_pcis': mgmt_pcis if mgmt_mode == 'manual' else [],
        'name_overrides': name_overrides,
        'pair_overrides': pair_overrides,
    })

    # 立即刷新库存
    inventory, _ = load_or_refresh_inventory()

    # 同步已存在的 network_config.json（移除新标记为管理口的端口，更新名称与双向配对）
    if os.path.exists(NETWORK_CONFIG_PATH):
        try:
            cfg = json.loads(Path(NETWORK_CONFIG_PATH).read_text(encoding='utf-8'))
            for row in cfg.get('rows', []):
                for slot in row.get('slots', []):
                    new_ports = []
                    for p in slot.get('ports', []):
                        pci = _short_pci(str(p.get('pci') or '').strip())
                        if not pci or pci not in inventory:
                            continue
                        if inventory[pci].get('is_management'):
                            continue
                        partner_pci = pair_overrides.get(pci)
                        if partner_pci and partner_pci in inventory and not inventory[partner_pci].get('is_management'):
                            partner_name = inventory[partner_pci].get('ifname') or partner_pci
                        else:
                            partner_name = ''
                        p['pci'] = pci
                        p['name'] = inventory[pci].get('ifname') or pci
                        p['pair'] = partner_name
                        new_ports.append(p)
                    slot['ports'] = new_ports
            tmp_cfg = NETWORK_CONFIG_PATH + '.tmp'
            Path(tmp_cfg).write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding='utf-8')
            os.replace(tmp_cfg, NETWORK_CONFIG_PATH)
        except Exception as exc:
            logger.warning(f'同步 network_config.json 失败: {exc}')

    logger.info(
        f'管理员已更新网卡配置: mode={mgmt_mode}, mgmt={mgmt_pcis}, '
        f'name_overrides={len(name_overrides)}, pairs={len(pair_overrides) // 2}'
    )
    disc = discover_all_nics(allocations_map=allocations_map)
    layout = get_all_ports_status(allocations_map=allocations_map)
    return {
        **disc,
        'layout': layout,
    }


def save_chassis_layout(layout_data):
    """校验并保存管理员拖拽编排的仿真机箱面板布局到 network_config.json"""
    if not isinstance(layout_data, dict):
        raise ValueError('布局数据格式错误')

    rows = layout_data.get('rows')
    if not isinstance(rows, list) or not rows:
        raise ValueError('机箱布局至少需要包含一排 (rows)')

    chassis_name = str(layout_data.get('chassis_name') or 'TRex 仿真测试设备前面板').strip() or 'TRex 仿真测试设备前面板'
    inventory, _ = load_or_refresh_inventory()

    seen_pcis = set()
    normalized_rows = []

    for r_idx, row in enumerate(rows):
        row_id = str(row.get('id') or f'row{r_idx + 1}').strip()
        row_title = str(row.get('title') or f'第 {r_idx + 1} 排').strip()
        slots = row.get('slots')
        if not isinstance(slots, list):
            raise ValueError(f'{row_title} 的插槽列表格式错误')

        normalized_slots = []
        for s_idx, slot in enumerate(slots):
            slot_id = str(slot.get('id') or f'{row_id}_slot{s_idx + 1}').strip()
            slot_title = str(slot.get('title') or f'插槽 {s_idx + 1}').strip()
            slot_type = str(slot.get('type') or 'electrical').strip().lower()
            if slot_type not in ('optical', 'electrical', 'mixed', 'empty'):
                raise ValueError(f'不支持的插槽类型: {slot_type}')

            try:
                cols = int(slot.get('cols', 4))
                row_count = int(slot.get('row_count', 1))
            except (TypeError, ValueError) as exc:
                raise ValueError(f'插槽 {slot_title} 的行列数必须为整数') from exc

            if not (1 <= cols <= 12) or not (1 <= row_count <= 4):
                raise ValueError(f'插槽 {slot_title} 行列数超出允许范围 (cols: 1~12, rows: 1~4)')

            max_positions = cols * row_count
            raw_ports = slot.get('ports') or []
            normalized_ports = []

            for p_idx, p in enumerate(raw_ports):
                pci = str(p.get('pci') or '').strip()
                pname = str(p.get('name') or '').strip()
                if not pci and pname:
                    for k, rec in inventory.items():
                        if rec.get('ifname') == pname:
                            pci = k
                            break

                if not pci or pci not in inventory:
                    raise ValueError(f'插槽 {slot_title} 包含未识别的网卡: {pname or pci}')

                inv = inventory[pci]
                if inv.get('is_management'):
                    raise ValueError(f'安全拦截：禁止将管理网口 {inv.get("ifname") or pci} ({pci}) 编排到测试面板中')

                if pci in seen_pcis:
                    raise ValueError(f'网口 {inv.get("ifname") or pci} ({pci}) 重复摆放，请检查')
                seen_pcis.add(pci)

                pos = p.get('position')
                if pos is None:
                    pos = p_idx
                pos = int(pos)
                if not (0 <= pos < max_positions):
                    raise ValueError(f'网口 {pname or pci} 的孔位坐标 {pos} 超出插槽容量 {max_positions}')

                media = str(p.get('media_type') or '').strip().lower()
                if media not in ('optical', 'electrical'):
                    media = slot_type if slot_type in ('optical', 'electrical') else inv.get('media_type', 'electrical')
                if media not in ('optical', 'electrical'):
                    media = 'electrical'

                normalized_ports.append({
                    'name': inv.get('ifname') or pname or pci,
                    'pair': str(p.get('pair') or '').strip(),
                    'label': str(p.get('label') or '').strip(),
                    'pci': pci,
                    'media_type': media,
                    'speed_gb': int(p.get('speed_gb') or inv.get('speed_gb') or 1),
                    'position': pos,
                    'available': True,
                    'enabled': True,
                })

            normalized_ports.sort(key=lambda item: item['position'])
            normalized_slots.append({
                'id': slot_id,
                'title': slot_title,
                'type': slot_type,
                'layout': 'dual-row' if row_count >= 2 else 'single-row',
                'cols': cols,
                'row_count': row_count,
                'special': bool(slot.get('special', False)),
                'ports': normalized_ports,
            })

        normalized_rows.append({
            'id': row_id,
            'title': row_title,
            'slots': normalized_slots,
        })

    final_cfg = {
        'chassis_name': chassis_name,
        'rows': normalized_rows,
    }

    os.makedirs(CONF_DIR, exist_ok=True)
    tmp_path = NETWORK_CONFIG_PATH + '.tmp'
    Path(tmp_path).write_text(json.dumps(final_cfg, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp_path, NETWORK_CONFIG_PATH)
    logger.info(f'已保存新机箱面板布局，共摆放 {len(seen_pcis)} 个测试网口')
    return get_all_ports_status()


def blink_port_led(port_or_pci, seconds=5):
    """触发网口物理指示灯闪烁，辅助管理员在机箱面板上定位实际网口"""
    try:
        secs = int(seconds)
    except (TypeError, ValueError):
        secs = 5
    secs = max(2, min(secs, 15))

    records, _, _ = _resolve_port_records([port_or_pci])
    rec = records[0]
    if rec.get('current_driver') in DPDK_DRIVERS:
        return False, f"网口 {rec.get('ifname') or rec['pci']} 当前由 DPDK ({rec['current_driver']}) 接管，释放恢复内核驱动后才支持闪灯定位"

    ifname = rec.get('detected_ifname') or rec.get('ifname')
    if not ifname or not os.path.exists(f'/sys/class/net/{ifname}'):
        return False, f"未找到内核接口 {ifname or rec['pci']}"

    subprocess.Popen(
        ['ethtool', '-p', ifname, str(secs)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True, f'网口 {ifname} ({rec["pci"]}) 指示灯将闪烁 {secs} 秒，请观察设备面板对应网口'
