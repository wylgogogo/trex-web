import os
import sqlite3
import hashlib
import sys
import re
import json
import ipaddress
import tempfile
import shutil
import tarfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from utils.log import logger
from utils.func import process_manager,validate_rule_data
from conf.config import *
from datetime import datetime,timedelta
import subprocess
import threading
import signal
import time
import inspect
from collections import deque
import yaml
from utils.nic_manager import ensure_cfg_ports_ready, load_or_refresh_inventory

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, 'dbs', 'users.db')
STL_RUNTIME_RUNNER = os.path.join(BASE_DIR, 'utils', 'stl_runtime_runner.py')


class TRexManager:
    """TRex 任务管理器"""

    _live_stats = {}
    _live_stats_lock = threading.Lock()
    _stats_history = {}
    _last_history_ts = {}
    _finished_stats = {}
    _port_counters_cache = {}
    _temp_profiles = {}
    _temp_profiles_lock = threading.Lock()
    _startup_progress = {}
    _startup_progress_lock = threading.Lock()
    _task_logs = {}
    _task_logs_lock = threading.Lock()
    _stop_requested_tasks = set()
    _stop_requested_lock = threading.Lock()

    @staticmethod
    def _normalize_astf_value(value):
        if value is None:
            return None
        value = str(value).strip()
        return value or None

    @staticmethod
    def set_startup_progress(username, stage, message, extra=None):
        payload = {
            'stage': stage,
            'message': message,
            'updated_at': datetime.now().isoformat()
        }
        if extra:
            payload.update(extra)
        with TRexManager._startup_progress_lock:
            TRexManager._startup_progress[username] = payload

    @staticmethod
    def get_startup_progress(username):
        with TRexManager._startup_progress_lock:
            payload = TRexManager._startup_progress.get(username)
            return dict(payload) if payload else None

    @staticmethod
    def clear_startup_progress(username):
        with TRexManager._startup_progress_lock:
            TRexManager._startup_progress.pop(username, None)

    @staticmethod
    def _append_task_log(task_id, line):
        with TRexManager._task_logs_lock:
            buf = TRexManager._task_logs.get(task_id)
            if buf is None:
                buf = deque(maxlen=200)
                TRexManager._task_logs[task_id] = buf
            buf.append(line)

    @staticmethod
    def get_task_logs(task_id):
        with TRexManager._task_logs_lock:
            buf = TRexManager._task_logs.get(task_id)
            return list(buf) if buf else []

    @staticmethod
    def _diagnose_error(lines):
        joined = '\n'.join(lines[-40:])
        lower = joined.lower()
        hints = []
        if 'arp' in lower or 'resolve' in lower or 'dest mac' in lower or 'gateway' in lower:
            hints.append('ARP 解析失败：请检查路由模式下端口 IP/网关配置、网线连通性以及对端设备路由/ARP 是否可达')
        if 'hugepage' in lower or 'cannot allocate memory' in lower or 'mbuf' in lower:
            hints.append('大页内存不足：请前往“网口配置”页点击环境修复或检查 HugePages_Free')
        if 'vfio' in lower or 'iommu' in lower or 'no probed ethernet' in lower or 'pci' in lower:
            hints.append('DPDK 网卡未就绪：请重新绑定网口或由管理员执行“重置网口驱动”')
        if 'link down' in lower or 'no link' in lower:
            hints.append('物理链路未连通（Link Down）：请检查网线或光模块是否插紧、对端端口是否开启')
        if 'port is already' in lower or 'address already in use' in lower or 'zmq' in lower:
            hints.append('端口或 ZMQ 控制端口冲突：请检查是否有残留 TRex 进程占用同一网口')
        if 'more than one core' in lower or '(-c 1)' in lower:
            hints.append('当前 1G 网卡 (igb) 在 ASTF/回放模式下仅支持 1 个发包线程 (-c 1)，请在网口配置中将线程数改为 1')
        err_lines = [
            line for line in lines
            if any(k in line.lower() for k in ('error', 'failed', 'exception', 'fatal', 'abort', 'unable', 'not found', 'does not support', 'try with setting'))
        ]
        if err_lines:
            last_err = ' | '.join(err_lines[-2:])
        elif lines:
            last_err = ' | '.join(lines[-2:])
        else:
            last_err = ''
        if hints:
            return f"{last_err} | 排障建议: {'; '.join(hints)}" if last_err else '; '.join(hints)
        return last_err or 'TRex 进程异常退出，请查看详细日志'

    @staticmethod
    def get_last_finished_task(username):
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, username, mode, config_file, duration, multiplier,
                       run_params, start_time, end_time, status, pid, created_at, error_message
                FROM trex_tasks
                WHERE username = ?
                ORDER BY id DESC LIMIT 1
            ''', (username,))
            row = cursor.fetchone()
            if not row:
                return None
            columns = [d[0] for d in cursor.description]
            task = TRexManager._decode_task_run_params(dict(zip(columns, row)))
            task['recent_logs'] = TRexManager.get_task_logs(task['id'])
            return task

    @staticmethod
    def _validate_ip_address(value, field_name):
        try:
            return str(ipaddress.ip_address(value))
        except ValueError as exc:
            raise ValueError(f'{field_name} 格式不正确: {value}') from exc

    @staticmethod
    def _validate_ip_range(start_ip, end_ip, side_label):
        start_norm = TRexManager._validate_ip_address(start_ip, f'{side_label}起始 IP')
        end_norm = TRexManager._validate_ip_address(end_ip, f'{side_label}结束 IP')
        start_obj = ipaddress.ip_address(start_norm)
        end_obj = ipaddress.ip_address(end_norm)
        if start_obj.version != end_obj.version:
            raise ValueError(f'{side_label}起始 IP 与结束 IP 版本不一致')
        if int(start_obj) > int(end_obj):
            raise ValueError(f'{side_label}起始 IP ({start_norm}) 不能大于结束 IP ({end_norm})')
        return start_norm, end_norm

    @staticmethod
    def _normalize_replay_ip_params(extra_params):
        cs = TRexManager._normalize_astf_value(extra_params.get('client_start_ip'))
        ce = TRexManager._normalize_astf_value(extra_params.get('client_end_ip'))
        c_raw = TRexManager._normalize_astf_value(extra_params.get('client_ip'))
        if cs or ce:
            if not (cs and ce):
                raise ValueError('REPLAY 客户端 IP 范围需要同时填写起始和结束地址')
            cs, ce = TRexManager._validate_ip_range(cs, ce, '客户端')
            extra_params['client_start_ip'] = cs
            extra_params['client_end_ip'] = ce
            extra_params['client_ip'] = f'{cs} {ce}'
        elif c_raw:
            parts = c_raw.split()
            if len(parts) != 2:
                raise ValueError('REPLAY 客户端 IP 范围格式不正确，应为: 起始IP 结束IP')
            cs, ce = TRexManager._validate_ip_range(parts[0], parts[1], '客户端')
            extra_params['client_start_ip'] = cs
            extra_params['client_end_ip'] = ce
            extra_params['client_ip'] = f'{cs} {ce}'

        ss = TRexManager._normalize_astf_value(extra_params.get('server_start_ip'))
        se = TRexManager._normalize_astf_value(extra_params.get('server_end_ip'))
        s_raw = TRexManager._normalize_astf_value(extra_params.get('server_ip'))
        if ss or se:
            if not (ss and se):
                raise ValueError('REPLAY 服务端 IP 范围需要同时填写起始和结束地址')
            ss, se = TRexManager._validate_ip_range(ss, se, '服务端')
            extra_params['server_start_ip'] = ss
            extra_params['server_end_ip'] = se
            extra_params['server_ip'] = f'{ss} {se}'
        elif s_raw:
            parts = s_raw.split()
            if len(parts) != 2:
                raise ValueError('REPLAY 服务端 IP 范围格式不正确，应为: 起始IP 结束IP')
            ss, se = TRexManager._validate_ip_range(parts[0], parts[1], '服务端')
            extra_params['server_start_ip'] = ss
            extra_params['server_end_ip'] = se
            extra_params['server_ip'] = f'{ss} {se}'

    @staticmethod
    def _normalize_stl_ip_params(extra_params):
        for prefix, label in (('client', 'STL 客户端'), ('server', 'STL 服务端')):
            start_key = f'{prefix}_start_ip'
            end_key = f'{prefix}_end_ip'
            s = TRexManager._normalize_astf_value(extra_params.get(start_key))
            e = TRexManager._normalize_astf_value(extra_params.get(end_key))
            if not s and not e:
                extra_params.pop(start_key, None)
                extra_params.pop(end_key, None)
                continue
            if s and not e:
                e = s
            elif e and not s:
                s = e
            s, e = TRexManager._validate_ip_range(s, e, label)
            if ipaddress.ip_address(s).version != 4 or ipaddress.ip_address(e).version != 4:
                raise ValueError(f'{label}目前仅支持 IPv4 地址覆盖')
            extra_params[start_key] = s
            extra_params[end_key] = e

    @staticmethod
    def _replace_call_arg(call_text, arg_name, rendered_value, pattern=None):
        if pattern and re.search(pattern, call_text, re.DOTALL):
            replacement = f'{arg_name}={rendered_value}'
            return re.sub(pattern, lambda _: replacement, call_text, count=1, flags=re.DOTALL)

        insert_at = call_text.rfind(')')
        if insert_at == -1:
            raise ValueError(f'未找到可写入的 {arg_name} 参数')

        prefix = ', ' if call_text[call_text.find('(') + 1:insert_at].strip() else ''
        return call_text[:insert_at] + f'{prefix}{arg_name}={rendered_value}' + call_text[insert_at:]

    @staticmethod
    def _replace_nth_call(text, pattern, occurrence, transform, missing_message):
        matches = list(re.finditer(pattern, text, re.DOTALL))
        if len(matches) < occurrence:
            raise ValueError(missing_message)

        match = matches[occurrence - 1]
        replaced = transform(match.group(0))
        return text[:match.start()] + replaced + text[match.end():]

    @staticmethod
    def _sanitize_profile_name(filename):
        filename = os.path.basename(str(filename or '').strip())
        if not filename:
            raise ValueError('文件名不能为空')
        if not filename.endswith('.py'):
            filename += '.py'
        if not re.fullmatch(r'[A-Za-z0-9._-]+\.py', filename):
            raise ValueError('文件名只能包含字母、数字、点、下划线和中划线')
        return filename

    @staticmethod
    def _get_astf_root_dir(username):
        return os.path.join(f'/home/{username}/trex', 'astf')

    @staticmethod
    def _get_astf_customize_dir(username):
        return os.path.join(TRexManager._get_astf_root_dir(username), 'customize')

    @staticmethod
    def _resolve_astf_profile_path(username, filename, customize_only=False):
        raw_name = str(filename or '').strip().replace('\\', '/')
        if not raw_name:
            raise ValueError('文件名不能为空')

        scope = 'builtin'
        safe_name = raw_name
        if raw_name.startswith('customize/'):
            scope = 'customize'
            safe_name = raw_name.split('/', 1)[1]
        elif customize_only:
            scope = 'customize'

        safe_name = TRexManager._sanitize_profile_name(safe_name)
        base_dir = TRexManager._get_astf_customize_dir(username) if scope == 'customize' else TRexManager._get_astf_root_dir(username)
        ref_name = f'customize/{safe_name}' if scope == 'customize' else safe_name
        return os.path.join(base_dir, safe_name), safe_name, scope, ref_name

    @staticmethod
    def _build_astf_file_entry(scope, safe_name):
        value = f'customize/{safe_name}' if scope == 'customize' else safe_name
        return {
            'value': value,
            'filename': safe_name,
            'scope': scope,
            'label': f'自定义 / {safe_name}' if scope == 'customize' else f'内置 / {safe_name}'
        }

    @staticmethod
    def _extract_stl_profile_traits(content, filename):
        lower_name = filename.lower()
        stream_count = len(re.findall(r'STLStream\s*\(', content))
        if 'STLTXCont' in content:
            traffic_model = 'continuous'
        elif 'load_pcap' in content:
            traffic_model = 'pcap_loop' if '--loop_count' in content else 'burst'
        elif 'STLTXSingleBurst' in content or 'STLTXMultiBurst' in content:
            traffic_model = 'burst'
        else:
            traffic_model = 'unknown'
        protocols = []
        for token, label in [('UDP(', 'UDP'), ('TCP(', 'TCP'), ('ICMP', 'ICMP'), ('IPv6', 'IPv6'), ('VXLAN', 'VXLAN'), ('MPLS', 'MPLS')]:
            if token in content and label not in protocols:
                protocols.append(label)
        if not protocols:
            protocols.append('L3/L4 未显式标注')

        if 'syn_attack' in lower_name:
            category = '攻击/压测'
            summary = '面向 SYN 攻击或防护设备承压测试。'
            use_case = '防火墙、IPS、清洗设备的抗 SYN Flood 能力验证。'
            rate_advice = '优先用 PPS 或链路占比，从较低值开始逐步抬升。'
        elif 'imix' in lower_name:
            category = '混合流量'
            summary = '多种包长混合，更接近真实业务口径。'
            use_case = '观察设备在混合包长下的吞吐、队列和丢包。'
            rate_advice = '优先用 L1 带宽或链路占比，便于贴近口速评估。'
        elif 'pcap' in lower_name:
            category = '报文回放'
            summary = '从 PCAP 或报文模板复现流量。'
            use_case = '复现特定业务报文或异常报文。'
            rate_advice = '优先用倍率或 BPS，避免一开始放得过大。'
        elif 'latency' in lower_name or 'flow_stats' in lower_name:
            category = '观测/统计'
            summary = '偏向统计、延迟或流级可观测性验证。'
            use_case = '看流统计、时延、收发匹配是否正常。'
            rate_advice = '优先低速起步，先验证统计正确性。'
        elif 'bench' in lower_name:
            category = '基准压测'
            summary = '偏吞吐和性能基线测量。'
            use_case = '做平台基线、核数/队列/调度能力测试。'
            rate_advice = '优先用 L1 带宽或百分比，便于逐档压测。'
        elif 'burst' in lower_name or traffic_model == 'burst':
            category = '突发流量'
            summary = '短时突发，常用于冲击缓存、队列或告警阈值。'
            use_case = '观察设备面对瞬时爆发流量时的抗压表现。'
            rate_advice = '优先用 PPS 或 BPS，先小后大；这类 profile 很可能很快结束。'
        elif 'udp_1pkt' in lower_name or 'simple' in lower_name:
            category = '基础验证'
            summary = '结构简单，适合连通性和基础打流验证。'
            use_case = '验证链路、端口、收发和基础速率控制是否正常。'
            rate_advice = '优先用倍率或 PPS，适合做首轮试流。'
        else:
            category = '通用配置'
            summary = '未命中特殊模板，建议先低速验证其行为。'
            use_case = '先确认是持续流还是突发流，再决定压测方式。'
            rate_advice = '优先低速倍率或 PPS。'

        if traffic_model == 'burst':
            risk_note = '该配置是突发型/有限次发包模板，发完设定包数后会提前结束（不受持续时间限制）；如需按时长持续压测，请选择持续型模板（如 udp_1pkt.py / imix.py / bench.py）。'
        elif traffic_model == 'pcap_loop':
            risk_note = '该配置为 PCAP 报文回放模板，将按设定持续时间循环发流（自动启用 loop_count=0）。'
        elif traffic_model == 'continuous':
            risk_note = '该配置是持续型，适合按设定时长持续发流。'
        else:
            risk_note = '该模板类型未明确标注，建议先低速试流确认是否为持续流。'
        return {
            'category': category,
            'summary': summary,
            'use_case': use_case,
            'rate_advice': rate_advice,
            'traffic_model': traffic_model,
            'stream_count': stream_count,
            'protocols': protocols,
            'risk_note': risk_note,
        }

    @staticmethod
    def _build_stl_file_entry(username, filename):
        safe_name = TRexManager._sanitize_profile_name(filename)
        profile_path = os.path.join(f'/home/{username}/trex', 'stl', safe_name)
        content = ''
        if os.path.exists(profile_path):
            try:
                content = Path(profile_path).read_text(errors='ignore')
            except Exception:
                content = ''
        traits = TRexManager._extract_stl_profile_traits(content, safe_name)
        return {
            'value': safe_name,
            'filename': safe_name,
            'scope': 'builtin',
            **traits,
        }

    @staticmethod
    def _parse_astf_metadata(content):
        metadata = None
        for line in content.splitlines():
            if line.startswith('# TREX_WEB_ASTF_META:'):
                try:
                    metadata = json.loads(line.split(':', 1)[1].strip())
                except json.JSONDecodeError:
                    metadata = None
                break

        extracted = {
            'profile_name': None,
            'default_host': None,
            'ip_offset': None,
            'client_range': [None, None],
            'server_range': [None, None],
            'astf_cps': None,
            'flows': []
        }

        class_match = re.search(r'class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(object\):', content)
        if class_match:
            extracted['profile_name'] = class_match.group(1)

        host_match = re.search(r'#\s*默认\s*Host\s*:\s*(.+)', content)
        if host_match:
            extracted['default_host'] = host_match.group(1).strip()

        offset_match = re.search(r"ASTFIPGenGlobal\s*\(.*?ip_offset\s*=\s*[\"']([^\"']+)[\"']", content, re.S)
        if offset_match:
            extracted['ip_offset'] = offset_match.group(1)

        ranges = re.findall(r"ASTFIPGenDist\s*\(.*?ip_range\s*=\s*\[\s*[\"']([^\"']+)[\"']\s*,\s*[\"']([^\"']+)[\"']\s*\]", content, re.S)
        if len(ranges) >= 1:
            extracted['client_range'] = [ranges[0][0], ranges[0][1]]
        if len(ranges) >= 2:
            extracted['server_range'] = [ranges[1][0], ranges[1][1]]

        cps_matches = [float(value) for value in re.findall(r'ASTFTCPClientTemplate\s*\(.*?cps\s*=\s*([0-9]+(?:\.[0-9]+)?)', content, re.S)]
        if cps_matches:
            extracted['astf_cps'] = round(sum(cps_matches), 6)

        if metadata:
            extracted.update({
                'profile_name': metadata.get('profile_name') or extracted['profile_name'],
                'default_host': metadata.get('default_host') or extracted['default_host'],
                'ip_offset': metadata.get('ip_offset') or extracted['ip_offset'],
                'client_range': metadata.get('client_range') or extracted['client_range'],
                'server_range': metadata.get('server_range') or extracted['server_range'],
                'astf_cps': metadata.get('astf_cps') if metadata.get('astf_cps') is not None else extracted['astf_cps'],
                'flows': metadata.get('flows') or []
            })

        return extracted

    @staticmethod
    def load_astf_profile(username, filename, customize_only=False):
        profile_path, safe_name, scope, ref_name = TRexManager._resolve_astf_profile_path(username, filename, customize_only=customize_only)
        if not os.path.exists(profile_path):
            raise FileNotFoundError(f'ASTF 配置文件不存在: {filename}')
        content = Path(profile_path).read_text()
        metadata = TRexManager._parse_astf_metadata(content)
        return {
            'filename': safe_name,
            'ref_name': ref_name,
            'scope': scope,
            'content': content,
            'metadata': metadata
        }

    @staticmethod
    def save_astf_profile(username, filename, content):
        profile_path, safe_name, scope, ref_name = TRexManager._resolve_astf_profile_path(username, filename, customize_only=True)
        os.makedirs(os.path.dirname(profile_path), exist_ok=True)
        compile(content, profile_path, 'exec')
        Path(profile_path).write_text(content)
        return {
            'filename': safe_name,
            'ref_name': ref_name,
            'scope': scope
        }


    @staticmethod
    def delete_astf_profile(username, filename):
        profile_path, safe_name, scope, ref_name = TRexManager._resolve_astf_profile_path(username, filename, customize_only=True)
        if scope != 'customize':
            raise ValueError('只允许删除自定义 ASTF 配置文件')
        if not os.path.exists(profile_path):
            raise FileNotFoundError(f'ASTF 配置文件不存在: {filename}')
        os.remove(profile_path)
        return {
            'filename': safe_name,
            'ref_name': ref_name,
            'scope': scope
        }

    @staticmethod
    def _prepare_run_params(mode, duration, multiplier=None, config_file=None, **extra_params):
        params = {
            'mode': mode,
            'duration': duration,
        }
        if config_file:
            params['config_file'] = config_file
        if multiplier not in (None, ''):
            params['multiplier'] = multiplier

        if mode == 'replay':
            if extra_params.get('av_num') not in (None, ''):
                params['av_num'] = extra_params['av_num']
            if extra_params.get('ips_num') not in (None, ''):
                params['ips_num'] = extra_params['ips_num']
            if extra_params.get('cps') not in (None, ''):
                params['cps'] = extra_params['cps']
            for k in ('client_start_ip', 'client_end_ip', 'server_start_ip', 'server_end_ip', 'server_ip', 'client_ip'):
                if extra_params.get(k):
                    params[k] = extra_params[k]
        elif mode == 're2pcap':
            if extra_params.get('download_url'):
                params['download_url'] = extra_params['download_url']
            if extra_params.get('cps'):
                params['cps'] = extra_params['cps']
            if extra_params.get('server_ip'):
                params['server_ip'] = extra_params['server_ip']
            if extra_params.get('client_ip'):
                params['client_ip'] = extra_params['client_ip']
            if extra_params.get('pcap_count'):
                params['pcap_count'] = extra_params['pcap_count']
        elif mode == 'astf':
            if extra_params.get('astf_cps'):
                params['astf_cps'] = extra_params['astf_cps']
            if extra_params.get('ip_offset'):
                params['ip_offset'] = extra_params['ip_offset']
            if extra_params.get('client_start_ip'):
                params['client_start_ip'] = extra_params['client_start_ip']
            if extra_params.get('client_end_ip'):
                params['client_end_ip'] = extra_params['client_end_ip']
            if extra_params.get('server_start_ip'):
                params['server_start_ip'] = extra_params['server_start_ip']
            if extra_params.get('server_end_ip'):
                params['server_end_ip'] = extra_params['server_end_ip']
        elif mode == 'stl':
            if extra_params.get('stl_rate_mode'):
                params['stl_rate_mode'] = extra_params['stl_rate_mode']
            if extra_params.get('stl_rate_value'):
                params['stl_rate_value'] = extra_params['stl_rate_value']
            for k in ('client_start_ip', 'client_end_ip', 'server_start_ip', 'server_end_ip'):
                if extra_params.get(k):
                    params[k] = extra_params[k]

        return params

    @staticmethod
    def _decode_task_run_params(task):
        run_params = task.get('run_params')
        if not run_params:
            task['run_params'] = {}
            return task

        if isinstance(run_params, str):
            try:
                task['run_params'] = json.loads(run_params)
            except json.JSONDecodeError:
                task['run_params'] = {'raw': run_params}
        return task

    @staticmethod
    def _build_astf_runtime_profile(username, source_path, overrides):
        client_start = TRexManager._normalize_astf_value(overrides.get('client_start_ip'))
        client_end = TRexManager._normalize_astf_value(overrides.get('client_end_ip'))
        server_start = TRexManager._normalize_astf_value(overrides.get('server_start_ip'))
        server_end = TRexManager._normalize_astf_value(overrides.get('server_end_ip'))
        astf_cps = TRexManager._normalize_astf_value(overrides.get('astf_cps'))
        ip_offset = TRexManager._normalize_astf_value(overrides.get('ip_offset'))

        if not any([client_start, client_end, server_start, server_end, astf_cps, ip_offset]):
            return source_path, False

        if bool(client_start) != bool(client_end):
            raise ValueError('客户端 IP 范围需要同时填写起始和结束地址')
        if bool(server_start) != bool(server_end):
            raise ValueError('服务端 IP 范围需要同时填写起始和结束地址')

        content = Path(source_path).read_text(encoding='utf-8', errors='replace')
        metadata = TRexManager._parse_astf_metadata(content)
        runtime_overrides = {}

        if client_start and client_end:
            client_start, client_end = TRexManager._validate_ip_range(client_start, client_end, '客户端')
            metadata['client_range'] = [client_start, client_end]
            runtime_overrides['client_range'] = [client_start, client_end]

        if server_start and server_end:
            server_start, server_end = TRexManager._validate_ip_range(server_start, server_end, '服务端')
            metadata['server_range'] = [server_start, server_end]
            runtime_overrides['server_range'] = [server_start, server_end]

        if ip_offset:
            ip_offset = TRexManager._validate_ip_address(ip_offset, 'IP Offset')
            metadata['ip_offset'] = ip_offset
            runtime_overrides['ip_offset'] = ip_offset

        if astf_cps:
            try:
                cps_value = float(astf_cps)
            except ValueError as exc:
                raise ValueError(f'ASTF CPS 格式不正确: {astf_cps}') from exc
            if cps_value <= 0:
                raise ValueError('ASTF CPS 必须大于 0')
            metadata['astf_cps'] = cps_value
            runtime_overrides['astf_cps'] = cps_value

        meta_line = '# TREX_WEB_ASTF_META: ' + json.dumps(metadata, ensure_ascii=False)
        meta_marker = '# TREX_WEB_ASTF_META:'
        marker_idx = content.find(meta_marker)
        if marker_idx != -1:
            newline_idx = content.find('\n', marker_idx)
            remainder = content[newline_idx:] if newline_idx != -1 else ''
            content = content[:marker_idx] + meta_line + remainder
        else:
            content = meta_line + '\n' + content

        wrapper_block = f'''

# --- TRex Web Runtime ASTF Overrides ---
import inspect as _trex_web_inspect
from trex.astf.api import (
    ASTFIPGen as _TrexWebASTFIPGen,
    ASTFIPGenDist as _TrexWebASTFIPGenDist,
    ASTFIPGenGlobal as _TrexWebASTFIPGenGlobal,
)

_TREX_WEB_RUNTIME_OVERRIDES = {json.dumps(runtime_overrides, ensure_ascii=False)}
_TREX_WEB_ORIG_REGISTER = register


class _TrexWebAstfProfileWrapper(object):
    def __init__(self, orig_prof):
        self._orig = orig_prof

    def get_profile(self, tunables=None, **kwargs):
        orig_fn = self._orig.get_profile
        sig = _trex_web_inspect.signature(orig_fn)
        params = sig.parameters
        has_kwargs = any(p.kind == _trex_web_inspect.Parameter.VAR_KEYWORD for p in params.values())
        call_kwargs = dict(kwargs)
        if 'tunables' in params or has_kwargs:
            call_kwargs['tunables'] = [] if tunables is None else tunables
        else:
            call_kwargs.pop('tunables', None)

        if not params:
            profile = orig_fn()
        else:
            filtered = {{k: v for k, v in call_kwargs.items() if k in params or has_kwargs}}
            profile = orig_fn(**filtered)

        if profile is None:
            return None

        ov = _TREX_WEB_RUNTIME_OVERRIDES
        templates = getattr(profile, 'templates', None) or []
        port_counts = {{}}
        for _tpl in templates:
            _st = _tpl.fields.get('server_template')
            _assoc = _st.fields.get('assoc') if _st else None
            _port = getattr(_assoc, 'port', None)
            if _port is not None:
                port_counts[_port] = port_counts.get(_port, 0) + 1

        c_override = ov.get('client_range')
        s_override = ov.get('server_range')
        offset_override = ov.get('ip_offset')

        for tpl in templates:
            ct = tpl.fields.get('client_template')
            if not ct:
                continue
            old_gen = ct.fields.get('ip_gen')
            old_c = old_gen.fields.get('dist_client') if old_gen else None
            old_s = old_gen.fields.get('dist_server') if old_gen else None
            old_g = old_gen.fields.get('glob') if old_gen else None

            c_range = list(c_override) if c_override else ([old_c.ip_start, old_c.ip_end] if old_c else ['16.0.0.1', '16.0.0.255'])
            s_range = list(s_override) if s_override else ([old_s.ip_start, old_s.ip_end] if old_s else ['48.0.0.1', '48.0.255.255'])
            c_dist_mode = (getattr(old_c, 'distribution', None) or 'seq') if old_c else 'seq'
            s_dist_mode = (getattr(old_s, 'distribution', None) or 'seq') if old_s else 'seq'
            c_per_core = old_c.fields.get('per_core_distribution') if old_c and hasattr(old_c, 'fields') else None
            s_per_core = old_s.fields.get('per_core_distribution') if old_s and hasattr(old_s, 'fields') else None

            new_c = _TrexWebASTFIPGenDist(ip_range=c_range, distribution=c_dist_mode, per_core_distribution=c_per_core)
            new_s = _TrexWebASTFIPGenDist(ip_range=s_range, distribution=s_dist_mode, per_core_distribution=s_per_core)
            if offset_override:
                s_offset = old_g.fields.get('ip_offset_server') if old_g and hasattr(old_g, 'fields') else None
                new_g = _TrexWebASTFIPGenGlobal(ip_offset=offset_override, ip_offset_server=s_offset)
            elif old_g is not None:
                new_g = old_g
            else:
                new_g = _TrexWebASTFIPGenGlobal()

            ct.fields['ip_gen'] = _TrexWebASTFIPGen(glob=new_g, dist_client=new_c, dist_server=new_s)

            if s_override:
                st = tpl.fields.get('server_template')
                assoc = st.fields.get('assoc') if st else None
                rules = assoc.fields.get('rules', []) if assoc and hasattr(assoc, 'fields') else []
                assoc_port = getattr(assoc, 'port', None)
                if port_counts.get(assoc_port, 1) == 1:
                    for rule in rules:
                        if hasattr(rule, 'fields') and ('ip_start' in rule.fields or 'ip_end' in rule.fields):
                            rule.fields['ip_start'] = s_override[0]
                            rule.fields['ip_end'] = s_override[1]

        if ov.get('astf_cps') is not None and templates:
            target_cps = float(ov['astf_cps'])
            base_total = sum(
                float((t.fields.get('client_template').fields.get('cps') or 0))
                for t in templates
                if t.fields.get('client_template')
            )
            for tpl in templates:
                ct = tpl.fields.get('client_template')
                if not ct:
                    continue
                if base_total > 0:
                    cur = float(ct.fields.get('cps') or 0)
                    ct.fields['cps'] = round(max(cur * (target_cps / base_total), 0.000001), 6)
                else:
                    ct.fields['cps'] = round(max(target_cps / len(templates), 0.000001), 6)

        for tpl in templates:
            for side_key in ('client_template', 'server_template'):
                side_tpl = tpl.fields.get(side_key)
                prog = getattr(side_tpl, 'program', None) if side_tpl else None
                cmds = prog.fields.get('commands') if prog and hasattr(prog, 'fields') else None
                if not isinstance(cmds, list):
                    continue
                sanitized_cmds = []
                for cmd in cmds:
                    cfields = getattr(cmd, 'fields', None)
                    if isinstance(cfields, dict) and cfields.get('name') == 'delay' and 'usec' in cfields:
                        try:
                            raw_usec = float(cfields['usec'])
                        except Exception:
                            raw_usec = 0.0
                        if raw_usec <= 0:
                            continue
                        cfields['usec'] = max(1, int(round(raw_usec)))
                    sanitized_cmds.append(cmd)
                prog.fields['commands'] = sanitized_cmds

        if hasattr(profile, 'clear_cache'):
            profile.clear_cache()
        return profile


def register():
    return _TrexWebAstfProfileWrapper(_TREX_WEB_ORIG_REGISTER())
'''

        content = content.rstrip() + '\n' + wrapper_block
        target_dir = TRexManager._get_astf_root_dir(username)
        fd, temp_path = tempfile.mkstemp(prefix='runtime_', suffix='.py', dir=target_dir)
        os.close(fd)
        Path(temp_path).write_text(content, encoding='utf-8')
        return temp_path, True

    @staticmethod
    def _register_temp_profile(task_id, temp_path):
        if not temp_path:
            return
        with TRexManager._temp_profiles_lock:
            TRexManager._temp_profiles[task_id] = temp_path

    @staticmethod
    def _cleanup_temp_profile(task_id):
        with TRexManager._temp_profiles_lock:
            temp_path = TRexManager._temp_profiles.pop(task_id, None)

        if temp_path and os.path.exists(temp_path):
            try:
                if os.path.isdir(temp_path):
                    shutil.rmtree(temp_path)
                else:
                    os.remove(temp_path)
            except Exception as e:
                logger.warning(f'删除临时 ASTF 配置失败(task_id={task_id}): {e}')

    @staticmethod
    def _download_re2pcap_archive(download_url, target_path, username=None):
        request = urllib.request.Request(
            download_url,
            headers={'User-Agent': 'trex_web/re2pcap'}
        )
        with urllib.request.urlopen(request, timeout=120) as response, open(target_path, 'wb') as output:
            total_size = response.headers.get('Content-Length')
            total_size = int(total_size) if total_size and str(total_size).isdigit() else None
            downloaded = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                downloaded += len(chunk)
                if username:
                    extra = {'downloaded_bytes': downloaded}
                    if total_size:
                        extra['total_bytes'] = total_size
                        extra['percent'] = round((downloaded / total_size) * 100, 1)
                        message = f'正在下载压缩包... {extra["percent"]}%'
                    else:
                        message = f'正在下载压缩包... {downloaded // 1024} KB'
                    TRexManager.set_startup_progress(username, 'downloading', message, extra)

    @staticmethod
    def _extract_re2pcap_archive(archive_path, extract_dir):
        if zipfile.is_zipfile(archive_path):
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(extract_dir)
            return

        if tarfile.is_tarfile(archive_path):
            with tarfile.open(archive_path) as archive:
                archive.extractall(extract_dir)
            return

        raise ValueError('下载文件不是受支持的压缩包格式，仅支持 zip / tar / tar.gz / tgz')

    @staticmethod
    def _render_re2pcap_profile(profile_path, pcap_dir):
        content = f'''import os
import sys
from trex.astf.api import *


def _clean(value):
    return str(value).strip().strip('\"').strip("'")


def _parse_pairs(argv):
    params = {{}}
    for item in argv:
        raw = str(item).strip()
        if not raw:
            continue
        fragments = [segment.strip() for segment in raw.split(',') if segment.strip()]
        for fragment in fragments:
            if '=' not in fragment:
                continue
            key, value = fragment.split('=', 1)
            params[key.lstrip('-')] = _clean(value)
    return params


def _load_params(tunables):
    if isinstance(tunables, dict):
        return {{str(key): _clean(value) for key, value in tunables.items() if value is not None}}
    if isinstance(tunables, list):
        return _parse_pairs(tunables)
    return _parse_pairs(sys.argv[1:])


class RE2PCAPProfile:
    def get_profile(self, tunables=None, **kwargs):
        params = _load_params(tunables)
        pcap_dir = params.get('pcap_dir', {pcap_dir!r})
        cps = float(params.get('cps', '1'))
        server_ip = params.get('server_ip', '1.1.1.1 1.1.1.2').split()
        client_ip = params.get('client_ip', '2.2.2.1 2.2.2.2').split()

        pcap_files = sorted(
            os.path.join(root, name)
            for root, _, files in os.walk(pcap_dir)
            for name in files
            if name.endswith(('.pcap', '.cap'))
        )
        if not pcap_files:
            raise ValueError(f'No pcap files found under {{pcap_dir}}')

        ip_gen = ASTFIPGen(
            dist_server=ASTFIPGenDist(ip_range=server_ip, distribution='seq'),
            dist_client=ASTFIPGenDist(ip_range=client_ip, distribution='seq')
        )
        cap_list = [ASTFCapInfo(file=pcap, cps=cps) for pcap in pcap_files]
        return ASTFProfile(default_ip_gen=ip_gen, cap_list=cap_list)


def register():
    return RE2PCAPProfile()
'''
        Path(profile_path).write_text(content)

    @staticmethod
    def _build_re2pcap_runtime(username, overrides):
        download_url = str(overrides.get('download_url') or '').strip()
        cps = str(overrides.get('cps') or '').strip()
        server_ip = str(overrides.get('server_ip') or '').strip()
        client_ip = str(overrides.get('client_ip') or '').strip()

        if not download_url:
            raise ValueError('RE2PCAP 下载链接不能为空')
        if not cps:
            raise ValueError('RE2PCAP 每秒会话数不能为空')
        try:
            cps_value = float(cps)
        except ValueError as exc:
            raise ValueError(f'RE2PCAP 每秒会话数格式不正确: {cps}') from exc
        if cps_value <= 0:
            raise ValueError('RE2PCAP 每秒会话数必须大于 0')

        if not server_ip:
            raise ValueError('RE2PCAP 服务端 IP 范围不能为空')
        if not client_ip:
            raise ValueError('RE2PCAP 客户端 IP 范围不能为空')

        server_parts = server_ip.split()
        client_parts = client_ip.split()
        if len(server_parts) != 2:
            raise ValueError('RE2PCAP 服务端 IP 范围格式不正确，应为: 起始IP 结束IP')
        if len(client_parts) != 2:
            raise ValueError('RE2PCAP 客户端 IP 范围格式不正确，应为: 起始IP 结束IP')

        server_ip = ' '.join([
            TRexManager._validate_ip_address(server_parts[0], '服务端起始 IP'),
            TRexManager._validate_ip_address(server_parts[1], '服务端结束 IP')
        ])
        client_ip = ' '.join([
            TRexManager._validate_ip_address(client_parts[0], '客户端起始 IP'),
            TRexManager._validate_ip_address(client_parts[1], '客户端结束 IP')
        ])

        job_root = os.path.join(f'/home/{username}/trex', 're2pcap_jobs')
        os.makedirs(job_root, exist_ok=True)
        TRexManager.set_startup_progress(username, 'preparing', '正在准备 RE2PCAP 工作目录...')
        job_dir = tempfile.mkdtemp(prefix='re2pcap_', dir=job_root)
        extract_dir = os.path.join(job_dir, 'pcaps')
        os.makedirs(extract_dir, exist_ok=True)

        parsed_url = urllib.parse.urlparse(download_url)
        archive_name = os.path.basename(parsed_url.path) or 'payload.zip'
        archive_path = os.path.join(job_dir, archive_name)

        TRexManager.set_startup_progress(username, 'downloading', '开始下载压缩包...')
        TRexManager._download_re2pcap_archive(download_url, archive_path, username=username)
        TRexManager.set_startup_progress(username, 'extracting', '下载完成，开始解压压缩包...')
        TRexManager._extract_re2pcap_archive(archive_path, extract_dir)
        TRexManager.set_startup_progress(username, 'scanning', '解压完成，正在扫描 pcap 文件...')

        pcap_files = sorted(
            str(path) for path in Path(extract_dir).rglob('*')
            if path.is_file() and path.suffix.lower() in ('.pcap', '.cap')
        )
        if not pcap_files:
            raise ValueError('RE2PCAP 解压完成，但压缩包内未找到 pcap/cap 文件')

        profile_path = os.path.join(job_dir, 're2pcap_runtime.py')
        TRexManager.set_startup_progress(username, 'building_profile', f'共发现 {len(pcap_files)} 个 pcap 文件，正在生成运行配置...')
        TRexManager._render_re2pcap_profile(profile_path, extract_dir)
        return profile_path, job_dir, len(pcap_files), {
            'download_url': download_url,
            'cps': str(cps_value),
            'server_ip': server_ip,
            'client_ip': client_ip,
        }

    @staticmethod
    def _safe_float(value, default=0.0):
        """将统计值安全转换为浮点数"""
        try:
            if value is None:
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _safe_int(value, default=0):
        """将统计值安全转换为整数"""
        try:
            if value is None:
                return default
            return int(float(value))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _sum_traffic_fields(stats_block, fields):
        """汇总指定字段，兼容缺失键"""
        return sum(TRexManager._safe_int(stats_block.get(field, 0)) for field in fields)

    @staticmethod
    def _parse_text_metric(value_text, kind='rate'):
        """将 TRex 文本统计转换为数值"""
        if not value_text:
            return None

        normalized = ' '.join(value_text.strip().split())
        match = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?)(?:([bB]ps|b/sec|pps|cps))', normalized, re.IGNORECASE)
        if not match:
            return None

        value = float(match.group(1))
        prefix = (match.group(2) or '').upper()
        multiplier = {
            '': 1,
            'K': 1_000,
            'M': 1_000_000,
            'G': 1_000_000_000,
            'T': 1_000_000_000_000,
        }.get(prefix, 1)
        return value * multiplier

    @staticmethod
    def _update_live_stats(task_id, updates):
        """更新任务实时统计缓存与历史时序曲线"""
        now_ts = time.time()
        now_label = datetime.now().strftime('%H:%M:%S')
        with TRexManager._live_stats_lock:
            current = TRexManager._live_stats.get(task_id, {
                'tx_bps': 0.0,
                'tx_bps_l1': 0.0,
                'rx_bps': 0.0,
                'rx_bps_l1': 0.0,
                'tx_pps': 0.0,
                'rx_pps': 0.0,
                'tx_cps': 0.0,
                'cpu_util': 0.0,
                'rx_cpu_util': 0.0,
                'queue_full': 0,
                'drop_rate_bps': 0.0,
                'active_flows': 0,
                'open_flows': 0,
                'socket_util': 0.0,
                'opackets': 0,
                'ipackets': 0,
                'obytes': 0,
                'ibytes': 0,
                'traffic': {'client': {'tx_bytes': 0, 'rx_bytes': 0}, 'server': {'tx_bytes': 0, 'rx_bytes': 0}},
                'mbuf_sockets': [],
                'ports': [],
                'updated_at': datetime.now().isoformat(),
            })
            current.update({k: v for k, v in updates.items() if v is not None})
            current['updated_at'] = datetime.now().isoformat()
            TRexManager._live_stats[task_id] = current

            hist = TRexManager._stats_history.get(task_id)
            if hist is None:
                hist = deque(maxlen=180)
                TRexManager._stats_history[task_id] = hist

            last_ts = TRexManager._last_history_ts.get(task_id, 0.0)
            has_signal = any([
                current.get('tx_bps_l1') or current.get('tx_bps'),
                current.get('rx_bps_l1') or current.get('rx_bps'),
                current.get('tx_pps'),
                current.get('rx_pps'),
                current.get('opackets'),
            ])
            if (len(hist) == 0 and has_signal) or (now_ts - last_ts >= 1.5 and (updates or has_signal)):
                TRexManager._last_history_ts[task_id] = now_ts
                hist.append({
                    'time': now_label,
                    'ts': round(now_ts, 2),
                    'tx_bps': float(current.get('tx_bps') or 0.0),
                    'tx_bps_l1': float(current.get('tx_bps_l1') or current.get('tx_bps') or 0.0),
                    'rx_bps': float(current.get('rx_bps') or 0.0),
                    'rx_bps_l1': float(current.get('rx_bps_l1') or current.get('rx_bps') or 0.0),
                    'tx_pps': float(current.get('tx_pps') or 0.0),
                    'rx_pps': float(current.get('rx_pps') or 0.0),
                    'tx_cps': float(current.get('tx_cps') or 0.0),
                    'drop_rate_bps': float(current.get('drop_rate_bps') or 0.0),
                    'cpu_util': float(current.get('cpu_util') or 0.0),
                    'active_flows': int(current.get('active_flows') or 0),
                    'queue_full': int(current.get('queue_full') or 0),
                })

    @staticmethod
    def _update_text_port_counters(task_id, field, values):
        """根据 TRex 文本表按口累计计数器推算单口收发速率并填充 ports"""
        now_ts = time.time()
        with TRexManager._live_stats_lock:
            cache = TRexManager._port_counters_cache.setdefault(task_id, {
                'ports': {},
                'prev': {},
                'prev_ts': {},
            })
            prev_vals = cache['prev'].get(field)
            prev_ts = cache['prev_ts'].get(field)
            dt = (now_ts - prev_ts) if prev_ts else 0.0

            ports_map = cache['ports']
            for idx, val in enumerate(values):
                entry = ports_map.setdefault(idx, {
                    'port_id': idx,
                    'name': f'端口 {idx}',
                    'link': 'UP',
                    'tx_bps': 0.0,
                    'tx_bps_l1': 0.0,
                    'rx_bps': 0.0,
                    'rx_bps_l1': 0.0,
                    'tx_pps': 0.0,
                    'rx_pps': 0.0,
                    'opackets': 0,
                    'ipackets': 0,
                    'obytes': 0,
                    'ibytes': 0,
                })
                entry[field] = val
                if prev_vals and idx < len(prev_vals) and dt >= 0.3:
                    delta = max(0, val - prev_vals[idx])
                    rate = delta / dt
                    if field == 'opackets':
                        entry['tx_pps'] = round(rate, 2)
                    elif field == 'ipackets':
                        entry['rx_pps'] = round(rate, 2)
                    elif field == 'obytes':
                        bps = round(rate * 8.0, 2)
                        entry['tx_bps'] = bps
                        entry['tx_bps_l1'] = bps
                    elif field == 'ibytes':
                        bps = round(rate * 8.0, 2)
                        entry['rx_bps'] = bps
                        entry['rx_bps_l1'] = bps

            cache['prev'][field] = list(values)
            cache['prev_ts'][field] = now_ts
            ordered_ports = [dict(ports_map[i]) for i in sorted(ports_map.keys())]
            total_rx_pps = sum(p.get('rx_pps', 0.0) for p in ordered_ports) if field == 'ipackets' and prev_vals and dt >= 0.3 else None
            return ordered_ports, total_rx_pps

    @staticmethod
    def _parse_output_line(task_id, line):
        """解析 TRex batch 输出中的关键统计行"""
        stripped = ' '.join(line.strip().split())
        if not stripped:
            return

        if stripped.startswith('TREX_WEB_STATS '):
            try:
                payload = json.loads(stripped[len('TREX_WEB_STATS '):])
            except json.JSONDecodeError as exc:
                logger.warning(f'解析 STL 统计 JSON 失败(task_id={task_id}): {exc}')
                return

            total = payload.get('total') or {}
            global_stats = payload.get('global') or {}
            ports = payload.get('ports') or []
            updates = {
                'tx_bps': total.get('tx_bps'),
                'tx_bps_l1': total.get('tx_bps_l1'),
                'rx_bps': total.get('rx_bps'),
                'rx_bps_l1': total.get('rx_bps_l1'),
                'tx_pps': total.get('tx_pps'),
                'rx_pps': total.get('rx_pps'),
                'tx_cps': global_stats.get('tx_cps'),
                'cpu_util': global_stats.get('cpu_util'),
                'rx_cpu_util': global_stats.get('rx_cpu_util'),
                'queue_full': global_stats.get('queue_full'),
                'drop_rate_bps': global_stats.get('rx_drop_bps'),
                'active_flows': global_stats.get('active_flows'),
                'open_flows': global_stats.get('open_flows'),
                'socket_util': global_stats.get('socket_util'),
                'opackets': total.get('opackets'),
                'ipackets': total.get('ipackets'),
                'obytes': total.get('obytes'),
                'ibytes': total.get('ibytes'),
                'ports': ports,
            }
            TRexManager._update_live_stats(task_id, updates)
            return

        lower = stripped.lower()
        updates = {}

        if 'cpu utilization' in lower:
            match = re.search(r'cpu utilization\s*:\s*([0-9]+(?:\.[0-9]+)?)', lower)
            if match:
                updates['cpu_util'] = float(match.group(1))
        elif lower.startswith('total-tx'):
            tx_bps = TRexManager._parse_text_metric(stripped)
            updates['tx_bps'] = tx_bps
            updates['tx_bps_l1'] = tx_bps
        elif lower.startswith('total-rx'):
            rx_bps = TRexManager._parse_text_metric(stripped)
            updates['rx_bps'] = rx_bps
            updates['rx_bps_l1'] = rx_bps
        elif lower.startswith('total-pps'):
            updates['tx_pps'] = TRexManager._parse_text_metric(stripped, kind='pps')
        elif lower.startswith('total-cps'):
            updates['tx_cps'] = TRexManager._parse_text_metric(stripped, kind='cps')
        elif lower.startswith('drop-rate'):
            updates['drop_rate_bps'] = TRexManager._parse_text_metric(stripped)
        elif lower.startswith('active-flows'):
            match = re.search(r'active-flows\s*:\s*(\d+).*socket-util\s*:\s*([0-9]+(?:\.[0-9]+)?)', lower)
            if match:
                updates['active_flows'] = int(match.group(1))
                updates['socket_util'] = float(match.group(2))
        elif lower.startswith('open-flows'):
            match = re.search(r'open-flows\s*:\s*(\d+)', lower)
            if match:
                updates['open_flows'] = int(match.group(1))
        elif lower.startswith('total_queue_full'):
            match = re.search(r'total_queue_full\s*:\s*([0-9][0-9,]*)', lower)
            if match:
                updates['queue_full'] = int(match.group(1).replace(',', ''))
        elif lower.startswith(('opackets', 'ipackets', 'obytes', 'ibytes')):
            field = lower.split(' ', 1)[0]
            values = [
                int(value.replace(',', ''))
                for value in re.findall(r'\|\s*([0-9][0-9,]*)', stripped)
            ]
            if values:
                updates[field] = sum(values)
                ordered_ports, rx_pps_calc = TRexManager._update_text_port_counters(task_id, field, values)
                updates['ports'] = ordered_ports
                if rx_pps_calc is not None:
                    updates['rx_pps'] = rx_pps_calc

        if updates:
            TRexManager._update_live_stats(task_id, updates)

    @staticmethod
    def _capture_process_output(task_id, pipe, pipe_name):
        """持续读取 TRex 进程输出并提取统计"""
        try:
            for raw_line in iter(pipe.readline, b''):
                if not raw_line:
                    break
                line = raw_line.decode('utf-8', errors='replace').strip()
                if not line:
                    continue
                if not line.startswith('TREX_WEB_STATS '):
                    TRexManager._append_task_log(task_id, f'[{pipe_name}] {line}')
                TRexManager._parse_output_line(task_id, line)
        except Exception as e:
            logger.warning(f'读取 TRex 输出失败(task_id={task_id}, pipe={pipe_name}): {e}')
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    @staticmethod
    def get_live_stats(task):
        """获取当前或已保留的 TRex 统计快照"""
        if not task:
            return None, None

        task_id = task.get('id')
        with TRexManager._live_stats_lock:
            if task.get('status') == 'running':
                stats = TRexManager._live_stats.get(task_id)
                if not stats:
                    return None, '等待 t-rex-64 输出实时统计...'
                return dict(stats), None
            finished = TRexManager._finished_stats.get(task_id)
            return (dict(finished), None) if finished else (None, None)

    @staticmethod
    def get_stats_history(task_id):
        """获取任务统计历史时序点"""
        with TRexManager._live_stats_lock:
            hist = TRexManager._stats_history.get(task_id)
            return list(hist) if hist else []

    @staticmethod
    def reconcile_running_tasks():
        """检查所有标记为 running 的任务 PID，清理已退出的残留状态"""
        stale_ids = []
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id, pid, end_time FROM trex_tasks WHERE status = "running"')
            rows = cursor.fetchall()
        now = datetime.now()
        for tid, pid, end_time_str in rows:
            if not pid or not TRexManager.is_process_running(pid):
                stale_ids.append((tid, 'completed'))
                continue
            if end_time_str:
                try:
                    if now > datetime.fromisoformat(end_time_str):
                        TRexManager.stop_task_by_id(tid)
                except ValueError:
                    pass
        for tid, st in stale_ids:
            TRexManager.update_task_status(tid, st)

    @staticmethod
    def get_task_by_id(task_id):
        """根据 ID 获取单个任务详情"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, username, mode, config_file, duration, multiplier,
                       run_params, start_time, end_time, status, pid, created_at, error_message
                FROM trex_tasks
                WHERE id = ?
            ''', (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            columns = [d[0] for d in cursor.description]
            task = TRexManager._decode_task_run_params(dict(zip(columns, row)))

        if task['status'] == 'running' and task.get('pid'):
            if not TRexManager.is_process_running(task['pid']):
                TRexManager.update_task_status(task['id'], 'completed')
                task['status'] = 'completed'
        return task

    @staticmethod
    def query_tasks(
        username,
        is_admin=False,
        scope='all',
        status_filter='all',
        mode_filter='all',
        keyword='',
        filter_username=None,
        only_mine=False,
        page=1,
        page_size=15,
    ):
        """查询当前任务与历史任务（支持权限隔离、多条件筛选与分页）"""
        TRexManager.reconcile_running_tasks()
        page = max(1, int(page or 1))
        page_size = max(1, min(100, int(page_size or 15)))
        scope = (scope or 'all').strip().lower()
        status_filter = (status_filter or 'all').strip().lower()
        mode_filter = (mode_filter or 'all').strip().lower()
        keyword = (keyword or '').strip()

        base_clauses = []
        base_params = []
        if not is_admin or only_mine:
            base_clauses.append('username = ?')
            base_params.append(username)
        elif filter_username and filter_username != 'all':
            base_clauses.append('username = ?')
            base_params.append(filter_username)

        base_where = ('WHERE ' + ' AND '.join(base_clauses)) if base_clauses else ''

        clauses = list(base_clauses)
        params = list(base_params)
        if scope == 'running':
            clauses.append("status = 'running'")
        elif scope == 'history':
            clauses.append("status != 'running'")

        if status_filter and status_filter != 'all':
            clauses.append('status = ?')
            params.append(status_filter)

        if mode_filter and mode_filter != 'all':
            clauses.append('LOWER(mode) = ?')
            params.append(mode_filter)

        if keyword:
            like = f'%{keyword}%'
            clauses.append('(CAST(id AS TEXT) LIKE ? OR config_file LIKE ? OR username LIKE ? OR mode LIKE ? OR COALESCE(run_params, "") LIKE ?)')
            params.extend([like, like, like, like, like])

        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()

            running_where = (base_where + " AND status = 'running'") if base_where else "WHERE status = 'running'"
            cursor.execute(f'''
                SELECT id, username, mode, config_file, duration, multiplier,
                       run_params, start_time, end_time, status, pid, created_at, error_message
                FROM trex_tasks
                {running_where}
                ORDER BY id DESC
            ''', base_params)
            cols = [d[0] for d in cursor.description]
            running_tasks = [TRexManager._decode_task_run_params(dict(zip(cols, r))) for r in cursor.fetchall()]

            history_where = (base_where + " AND status != 'running'") if base_where else "WHERE status != 'running'"
            cursor.execute(f'SELECT COUNT(*) FROM trex_tasks {history_where}', base_params)
            history_count = cursor.fetchone()[0]

            cursor.execute(f'SELECT COUNT(*) FROM trex_tasks {where_sql}', params)
            total_count = cursor.fetchone()[0]
            total_pages = max(1, (total_count + page_size - 1) // page_size)
            offset = (page - 1) * page_size

            cursor.execute(f'''
                SELECT id, username, mode, config_file, duration, multiplier,
                       run_params, start_time, end_time, status, pid, created_at, error_message
                FROM trex_tasks
                {where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
            ''', params + [page_size, offset])
            cols = [d[0] for d in cursor.description]
            tasks = [TRexManager._decode_task_run_params(dict(zip(cols, r))) for r in cursor.fetchall()]

        for t in running_tasks:
            stats, _ = TRexManager.get_live_stats(t)
            t['live_stats'] = stats
        for t in tasks:
            if t['status'] == 'running':
                stats, _ = TRexManager.get_live_stats(t)
                t['live_stats'] = stats

        return {
            'running_tasks': running_tasks,
            'tasks': tasks,
            'running_count': len(running_tasks),
            'history_count': history_count,
            'total_count': total_count,
            'total_pages': total_pages,
            'current_page': page,
            'page_size': page_size,
        }

    @staticmethod
    def get_config_files(username, mode, scope='all'):
        """获取配置文件列表"""
        try:
            if mode == 'stl':
                user_trex_dir = f'/home/{username}/trex'
                mode_dir = os.path.join(user_trex_dir, mode)
                if not os.path.exists(mode_dir):
                    return []
                files = sorted(file for file in os.listdir(mode_dir) if file.endswith('.py'))
                return [TRexManager._build_stl_file_entry(username, file) for file in files]

            if mode != 'astf':
                user_trex_dir = f'/home/{username}/trex'
                mode_dir = os.path.join(user_trex_dir, mode)
                if not os.path.exists(mode_dir):
                    return []
                return sorted(file for file in os.listdir(mode_dir) if file.endswith('.py'))

            astf_root = TRexManager._get_astf_root_dir(username)
            customize_dir = TRexManager._get_astf_customize_dir(username)
            items = []

            if scope in ('all', 'builtin') and os.path.exists(astf_root):
                for file in sorted(os.listdir(astf_root)):
                    file_path = os.path.join(astf_root, file)
                    if os.path.isdir(file_path) or not file.endswith('.py') or file.startswith('runtime_'):
                        continue
                    items.append(TRexManager._build_astf_file_entry('builtin', file))

            if scope in ('all', 'customize') and os.path.exists(customize_dir):
                for file in sorted(os.listdir(customize_dir)):
                    file_path = os.path.join(customize_dir, file)
                    if os.path.isdir(file_path) or not file.endswith('.py') or file.startswith('runtime_'):
                        continue
                    items.append(TRexManager._build_astf_file_entry('customize', file))

            return items
        except Exception as e:
            logger.error(f"获取配置文件失败: {e}")
            return []

    @staticmethod
    def get_all_tasks(page=1, page_size=10, status_filter=None):
        """获取所有用户的任务(管理员专用) - 支持分页"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            
            # 构建查询条件
            where_clause = ""
            params = []
            if status_filter and status_filter != 'all':
                where_clause = "WHERE status = ?"
                params.append(status_filter)
            
            # 获取总记录数
            count_sql = f'SELECT COUNT(*) FROM trex_tasks {where_clause}'
            cursor.execute(count_sql, params)
            total_count = cursor.fetchone()[0]
            
            # 计算总页数
            total_pages = (total_count + page_size - 1) // page_size
            
            # 获取分页数据
            offset = (page - 1) * page_size
            query_sql = f'''
                SELECT id, username, mode, config_file, duration, multiplier,
                       run_params, start_time, end_time, status, pid, created_at, error_message
                FROM trex_tasks 
                {where_clause}
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            '''
            cursor.execute(query_sql, params + [page_size, offset])
            
            rows = cursor.fetchall()
            columns = [description[0] for description in cursor.description]
            tasks = [TRexManager._decode_task_run_params(dict(zip(columns, row))) for row in rows]

            # 检查任务实际状态
            for task in tasks:
                if task['status'] == 'running' and task['pid']:
                    if not TRexManager.is_process_running(task['pid']):
                        TRexManager.update_task_status(task['id'], 'completed')
                        task['status'] = 'completed'

            return {
                'tasks': tasks,
                'total_count': total_count,
                'total_pages': total_pages,
                'current_page': page,
                'page_size': page_size
            }

    @staticmethod
    def stop_task_by_admin(task_id, admin_username):
        """管理员停止指定任务"""
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT username, pid, mode, config_file 
                    FROM trex_tasks 
                    WHERE id = ? AND status = "running"
                ''', (task_id,))
                result = cursor.fetchone()

                if not result:
                    return False, "任务不存在或已停止"

                username, pid, mode, config_file = result

                with TRexManager._stop_requested_lock:
                    TRexManager._stop_requested_tasks.add(task_id)

                # 杀死进程组
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                    time.sleep(1)
                    if TRexManager.is_process_running(pid):
                        os.killpg(os.getpgid(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass

                # 更新数据库状态
                TRexManager.update_task_status(task_id, 'stopped')

                # 记录管理员操作日志
                logger.info(
                    f"管理员 {admin_username} 停止了用户 {username} 的任务 - 任务ID: {task_id}, 模式: {mode}, 配置: {config_file}, PID: {pid}")

                return True, f"已停止用户 {username} 的任务"

        except Exception as e:
            logger.error(f"管理员停止任务失败: {e}")
            return False, str(e)

    @staticmethod
    def get_running_tasks_count():
        """获取运行中的任务数量"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM trex_tasks WHERE status = "running"')
            return cursor.fetchone()[0]

    @staticmethod
    def get_current_task(username):
        """获取用户当前任务"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM trex_tasks 
                WHERE username = ? AND status = 'running'
                ORDER BY created_at DESC LIMIT 1
            ''', (username,))

            row = cursor.fetchone()
            if not row:
                return None

            columns = [description[0] for description in cursor.description]
            task = TRexManager._decode_task_run_params(dict(zip(columns, row)))

            # 检查任务是否真的在运行
            if task['pid'] and not TRexManager.is_process_running(task['pid']):
                # 进程已经结束,更新状态
                TRexManager.update_task_status(task['id'], 'completed')
                return None

            # 检查是否超时
            end_time = datetime.fromisoformat(task['end_time'])
            if datetime.now() > end_time:
                TRexManager.stop_task_by_id(task['id'])
                return None

            return task

    @staticmethod
    def _build_stl_multiplier(multiplier, extra_params):
        rate_mode = (extra_params.get('stl_rate_mode') or '').strip().lower()
        rate_value = str(extra_params.get('stl_rate_value') or '').strip()

        if not rate_mode or rate_mode == 'multiplier':
            selected = rate_value if rate_value else multiplier
            return '1' if selected in (None, '') else str(selected)

        if not rate_value:
            raise ValueError('STL 速率值不能为空')

        normalized = rate_value.lower().replace(' ' , '')
        if rate_mode == 'percentage':
            return normalized if normalized.endswith('%') else f"{normalized}%"
        if rate_mode == 'pps':
            return normalized if normalized.endswith('pps') else f"{normalized}pps"
        if rate_mode in ('bps_l1', 'bps_l2'):
            if normalized.endswith('bps'):
                return normalized
            return f"{normalized}bps"

        raise ValueError(f"不支持的 STL 速率模式: {rate_mode}")

    @staticmethod
    def _should_force_single_core(cfg_path):
        try:
            data = yaml.safe_load(Path(cfg_path).read_text(encoding='utf-8'))
            if not isinstance(data, list) or not data:
                return False
            entry = data[0]
            if int(entry.get('port_bandwidth_gb') or 10) <= 1:
                return True
            interfaces = entry.get('interfaces') or []
            inventory, _ = load_or_refresh_inventory()
            for iface in interfaces:
                pci = str(iface).strip()
                if pci.startswith('0000:'):
                    pci = pci[5:]
                rec = inventory.get(pci)
                if rec and (rec.get('kernel_driver') == 'igb' or int(rec.get('speed_gb') or 10) <= 1):
                    return True
        except Exception:
            pass
        return False

    @staticmethod
    def start_task(username, mode, duration, multiplier=None, config_file=None, **extra_params):
        """启动 TRex 任务"""
        temp_profile_path = None
        task_id = None
        task_multiplier = multiplier
        try:
            TRexManager.set_startup_progress(username, 'validating', '正在检查当前任务状态...')
            # 检查是否已有运行中的任务
            current_task = TRexManager.get_current_task(username)
            if current_task:
                return False, "用户已有运行中的任务,请先停止现有任务"

            # 构建命令
            user_trex_dir = f'/home/{username}/trex'
            if mode == 'replay':
                TRexManager._normalize_replay_ip_params(extra_params)
                config_path = REPLY_CONFIG
            elif mode == 're2pcap':
                config_path, temp_profile_path, pcap_count, re2pcap_params = TRexManager._build_re2pcap_runtime(username, extra_params)
                extra_params.update(re2pcap_params)
                extra_params['pcap_count'] = pcap_count
            else:
                if mode == 'stl':
                    TRexManager._normalize_stl_ip_params(extra_params)
                config_path = os.path.join(user_trex_dir, mode, config_file)
            cfg_path = f'/home/{username}/trex_cfg.yaml'

            if not os.path.isdir(user_trex_dir):
                process_manager.create_user_environment(username)

            if not os.path.exists(config_path):
                return False, f"配置文件不存在: {config_file}"

            if not os.path.exists(cfg_path):
                return False, f"TRex 配置文件不存在: trex_cfg.yaml，请先选择并绑定网口"

            TRexManager.set_startup_progress(username, 'preparing_nics', '正在自检大页内存与网卡 DPDK 绑定状态...')
            ensure_cfg_ports_ready(cfg_path)

            TRexManager.set_startup_progress(username, 'building_command', '网卡就绪，正在生成启动命令...')

            if mode == 'astf':
                config_path, created_temp = TRexManager._build_astf_runtime_profile(username, config_path, extra_params)
                if created_temp:
                    temp_profile_path = config_path

            if mode == 'replay':
                cmd = [
                    './t-rex-64',
                    '--astf',
                    '--cfg', cfg_path,
                    '--no-watchdog',
                    '-f', config_path,
                    '-d', str(duration)
                ]

                # 构建回放包参数
                params = []
                if extra_params.get('av_num') not in (None, ''):
                    params.append(f"av_num={extra_params['av_num']}")
                if extra_params.get('ips_num') not in (None, ''):
                    params.append(f"ips_num={extra_params['ips_num']}")
                if extra_params.get('cps') not in (None, ''):
                    params.append(f"cps={extra_params['cps']}")
                if extra_params.get('server_ip'):
                    params.append(f'server_ip="{extra_params["server_ip"]}"')
                if extra_params.get('client_ip'):
                    params.append(f'client_ip="{extra_params["client_ip"]}"')

                if params:
                    cmd.extend(['-t', ','.join(params)])
                    logger.info(f'cmd:{cmd}')
            elif mode == 're2pcap':
                cmd = [
                    './t-rex-64',
                    '--astf',
                    '--cfg', cfg_path,
                    '-f', config_path,
                    '-m', '1',
                    '-d', str(duration),
                    '--no-watchdog'
                ]

                params = [
                    f'pcap_dir="{os.path.join(temp_profile_path, "pcaps")}"',
                    f'cps={extra_params["cps"]}',
                    f'server_ip="{extra_params["server_ip"]}"',
                    f'client_ip="{extra_params["client_ip"]}"'
                ]
                cmd.extend(['-t', ','.join(params)])
                logger.info(f'cmd:{cmd}')
            else:
                if mode == 'stl':
                    final_multiplier = TRexManager._build_stl_multiplier(multiplier, extra_params)
                    cmd = [
                        sys.executable or 'python3',
                        STL_RUNTIME_RUNNER,
                        '--trex-dir', user_trex_dir,
                        '--cfg', cfg_path,
                        '--profile', config_path,
                        '--duration', str(duration),
                        '--mult', str(final_multiplier),
                    ]
                    if extra_params.get('client_start_ip'):
                        cmd.extend(['--client-start-ip', extra_params['client_start_ip']])
                    if extra_params.get('client_end_ip'):
                        cmd.extend(['--client-end-ip', extra_params['client_end_ip']])
                    if extra_params.get('server_start_ip'):
                        cmd.extend(['--server-start-ip', extra_params['server_start_ip']])
                    if extra_params.get('server_end_ip'):
                        cmd.extend(['--server-end-ip', extra_params['server_end_ip']])
                else:
                    task_multiplier = multiplier if multiplier not in (None, '') else 1
                    cmd = [
                        './t-rex-64',
                        f'--{mode}',
                        '-f', config_path,
                        '-d', str(duration),
                        '--cfg', cfg_path,
                        '--no-watchdog'
                    ]
                    cmd.extend(['-m', str(task_multiplier)])

            if mode in ('replay', 're2pcap', 'astf') and TRexManager._should_force_single_core(cfg_path):
                if '-c' not in cmd:
                    cmd.extend(['-c', '1'])

            TRexManager.set_startup_progress(username, 'starting_process', '启动命令已生成，正在启动 TRex 进程...')
            child_env = os.environ.copy()
            child_env['PYTHON3'] = sys.executable or 'python3'
            process = subprocess.Popen(
                cmd,
                cwd=user_trex_dir,
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                preexec_fn=os.setsid
            )

            start_time = datetime.now()
            end_time = start_time + timedelta(seconds=duration)
            if mode == 'replay':
                display_config_file = 'REPLAY_MODE'
            elif mode == 're2pcap':
                display_config_file = 'RE2PCAP_MODE'
            else:
                display_config_file = config_file
            run_params = json.dumps(
                TRexManager._prepare_run_params(mode, duration, task_multiplier, display_config_file, **extra_params),
                ensure_ascii=False
            )
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO trex_tasks (username, mode, config_file, duration, multiplier, run_params,
                                          start_time, end_time, status, pid)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'running', ?)
                ''', (username, mode, display_config_file, duration, task_multiplier, run_params,
                      start_time, end_time, process.pid))
                conn.commit()
                task_id = cursor.lastrowid

            if temp_profile_path:
                TRexManager._register_temp_profile(task_id, temp_profile_path)

            TRexManager._update_live_stats(task_id, {})

            stdout_thread = threading.Thread(
                target=TRexManager._capture_process_output,
                args=(task_id, process.stdout, 'stdout'),
                daemon=True
            )
            stderr_thread = threading.Thread(
                target=TRexManager._capture_process_output,
                args=(task_id, process.stderr, 'stderr'),
                daemon=True
            )
            stdout_thread.start()
            stderr_thread.start()

            monitor_thread = threading.Thread(
                target=TRexManager.monitor_task,
                args=(task_id, process, duration),
                daemon=True
            )
            monitor_thread.start()

            TRexManager.set_startup_progress(username, 'completed', f'任务启动成功，PID: {process.pid}')
            logger.info(f"TRex 任务启动成功 - 用户: {username}, 模式: {mode}, PID: {process.pid}")
            return True, f"任务启动成功,PID: {process.pid}"

        except Exception as e:
            TRexManager.set_startup_progress(username, 'failed', f'启动失败: {e}')
            if task_id is not None:
                TRexManager._cleanup_temp_profile(task_id)
            elif temp_profile_path and os.path.exists(temp_profile_path):
                try:
                    if os.path.isdir(temp_profile_path):
                        shutil.rmtree(temp_profile_path)
                    else:
                        os.remove(temp_profile_path)
                except Exception:
                    pass
            logger.error(f"启动 TRex 任务失败: {e}")
            return False, str(e)

    @staticmethod
    def stop_task(username):
        """停止用户的当前任务"""
        current_task = TRexManager.get_current_task(username)
        if not current_task:
            return False, "没有运行中的任务"

        return TRexManager.stop_task_by_id(current_task['id'])

    @staticmethod
    def stop_task_by_id(task_id):
        """根据任务 ID 停止任务"""
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT pid FROM trex_tasks WHERE id = ? AND status = "running"', (task_id,))
                result = cursor.fetchone()

                if not result:
                    return False, "任务不存在或已停止"

                pid = result[0]
                with TRexManager._stop_requested_lock:
                    TRexManager._stop_requested_tasks.add(task_id)

                # 杀死进程组
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                    time.sleep(1)
                    if TRexManager.is_process_running(pid):
                        os.killpg(os.getpgid(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass  # 进程already gone

                # 更新数据库状态
                TRexManager.update_task_status(task_id, 'stopped')

                logger.info(f"TRex 任务已停止 - 任务ID: {task_id}, PID: {pid}")
                return True, "任务已停止"

        except Exception as e:
            logger.error(f"停止任务失败: {e}")
            return False, str(e)

    @staticmethod
    def monitor_task(task_id, process, duration):
        """监控任务状态"""
        try:
            # 等待进程结束或超时
            start_time = time.time()
            while time.time() - start_time < duration:
                return_code = process.poll()
                if return_code is not None:
                    # 进程已结束
                    time.sleep(0.2)
                    with TRexManager._stop_requested_lock:
                        user_stopped = task_id in TRexManager._stop_requested_tasks
                        TRexManager._stop_requested_tasks.discard(task_id)

                    if return_code == 0:
                        TRexManager.update_task_status(task_id, 'completed')
                        logger.info(f"TRex 任务完成 - 任务ID: {task_id}")
                    elif user_stopped:
                        TRexManager.update_task_status(task_id, 'stopped')
                        logger.info(f"TRex 任务已停止 - 任务ID: {task_id}, returncode: {return_code}")
                    else:
                        err_msg = TRexManager._diagnose_error(TRexManager.get_task_logs(task_id))
                        TRexManager.update_task_status(task_id, 'failed', error_message=err_msg)
                        logger.error(f"TRex 任务异常退出 - 任务ID: {task_id}, returncode: {return_code}, error: {err_msg}")
                    return

                time.sleep(1)

            # 超时,停止任务
            TRexManager.stop_task_by_id(task_id)
            logger.info(f"TRex 任务超时停止 - 任务ID: {task_id}")

        except Exception as e:
            logger.error(f"监控任务失败: {e}")

    @staticmethod
    def update_task_status(task_id, status, error_message=None):
        """更新任务状态"""
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                if error_message is not None:
                    cursor.execute(
                        'UPDATE trex_tasks SET status = ?, error_message = ? WHERE id = ?',
                        (status, error_message, task_id)
                    )
                else:
                    cursor.execute(
                        'UPDATE trex_tasks SET status = ? WHERE id = ?',
                        (status, task_id)
                    )
                conn.commit()

            if status != 'running':
                with TRexManager._live_stats_lock:
                    TRexManager._port_counters_cache.pop(task_id, None)
                    TRexManager._last_history_ts.pop(task_id, None)
                    live = TRexManager._live_stats.pop(task_id, None)
                    if live:
                        TRexManager._finished_stats[task_id] = live
                        while len(TRexManager._finished_stats) > 30:
                            oldest = next(iter(TRexManager._finished_stats))
                            TRexManager._finished_stats.pop(oldest, None)
                    while len(TRexManager._stats_history) > 35:
                        oldest_h = None
                        for tid in TRexManager._stats_history:
                            if tid not in TRexManager._live_stats:
                                oldest_h = tid
                                break
                        if oldest_h is None:
                            break
                        TRexManager._stats_history.pop(oldest_h, None)
                TRexManager._cleanup_temp_profile(task_id)
        except Exception as e:
            logger.error(f"更新任务状态失败: {e}")

    @staticmethod
    def is_process_running(pid):
        """检查进程是否在运行"""
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
