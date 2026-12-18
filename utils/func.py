import glob
import os
import pty
import subprocess
import threading
import time
import signal
from utils.log import logger
from conf.config import BASE_DIR, TEMP_DIR, TREX_HOME


class LocalProcessManager:
    """本地进程管理器 - 替代SSH连接"""

    def __init__(self):
        self.sessions = {}
        self.user_websocket_map = {}
        self.session_lock = threading.Lock()
        self.fd_write_locks = {}

    def _get_fd_lock(self, fd):
        with self.session_lock:
            lock = self.fd_write_locks.get(fd)
            if lock is None:
                lock = threading.Lock()
                self.fd_write_locks[fd] = lock
            return lock

    def create_shell_process(self, user_dir="/home", username="", clear_screen=True):
        """创建本地shell进程"""
        try:
            master_fd, slave_fd = pty.openpty()

            env = os.environ.copy()
            env['TERM'] = 'xterm-256color'
            env['COLUMNS'] = '120'
            env['LINES'] = '30'
            env['HOME'] = user_dir
            env['PWD'] = user_dir
            env['USER'] = username
            env['COLORTERM'] = 'truecolor'
            env['FORCE_COLOR'] = '1'
            env['CLICOLOR'] = '1'
            env['CLICOLOR_FORCE'] = '1'
            env['PS1'] = f'{username}@{user_dir}:$ '

            process = subprocess.Popen(
                ['/bin/bash', '--login'],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                env=env,
                cwd=user_dir,
                preexec_fn=os.setsid,
                close_fds=True
            )

            os.close(slave_fd)

            import fcntl
            fcntl.fcntl(master_fd, fcntl.F_SETFL, os.O_NONBLOCK)

            time.sleep(0.2)
            os.write(master_fd, f'export PS1="{username}@{user_dir}:$ "\n'.encode())
            os.write(master_fd, b'export LS_COLORS="di=01;34:ln=01;36:so=01;35:pi=01;33:ex=01;32:bd=01;33:cd=01;33:"\n')
            os.write(master_fd, b'alias ls="ls --color=auto"\n')
            os.write(master_fd, b'alias ll="ls -la --color=auto"\n')
            if user_dir != "/":
                os.write(master_fd, f'cd {user_dir}\n'.encode())

            if clear_screen:
                os.write(master_fd, b'clear\n')

            time.sleep(0.1)
            os.write(master_fd, b'\n')
            time.sleep(0.2)

            try:
                os.read(master_fd, 1024)
            except OSError:
                pass

            logger.info(f"本地Shell进程创建成功 - 用户: {username}, 目录: {user_dir}, PID: {process.pid}")
            return process, master_fd

        except Exception as e:
            logger.error(f"创建本地Shell进程失败: {e}")
            return None, None

    def execute_command(self, command, timeout=10):
        """执行单个命令并返回结果"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False
            )

            return {
                'success': result.returncode == 0,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'exit_status': result.returncode
            }

        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'stdout': '',
                'stderr': f'命令超时 ({timeout}s)',
                'exit_status': -1
            }
        except Exception as e:
            logger.error(f"执行命令失败 [{command}]: {e}")
            return {
                'success': False,
                'stdout': '',
                'stderr': str(e),
                'exit_status': -1
            }

    @staticmethod
    def find_trex_template_dir():
        """自动定位主机上已安装的 TRex 目录（包含 t-rex-64）"""
        candidates = []
        if TREX_HOME:
            candidates.append(TREX_HOME)
        candidates.append(os.path.join(BASE_DIR, 'trex'))
        if TEMP_DIR:
            candidates.append(os.path.join(TEMP_DIR, 'trex'))
        for pattern in (
            '/opt/trex*',
            '/opt/trex/*',
            '/usr/local/trex*',
            '/root/trex*',
            '/home/*/trex*',
            '/home/*/trex_v*',
        ):
            candidates.extend(sorted(glob.glob(pattern)))

        for cand in candidates:
            if cand and os.path.isdir(cand) and os.path.isfile(os.path.join(cand, 't-rex-64')):
                return cand
        return None

    def create_user_environment(self, username):
        """为用户创建独立工作目录与 TRex 运行目录"""
        user_dir = f'/home/{username}'
        trex_dir = f'/home/{username}/trex'

        if not os.path.isdir(user_dir):
            self.execute_command(f'mkdir -p {user_dir}', timeout=15)

        if os.path.isdir(trex_dir) and os.path.isfile(os.path.join(trex_dir, 't-rex-64')):
            return True

        source_trex = self.find_trex_template_dir()
        if not source_trex:
            logger.warning(f"未在本机找到 TRex 安装目录 (t-rex-64)，已先为用户 {username} 创建主目录 {user_dir}；安装 TRex 后可配置 TREX_HOME")
            return False

        commands = [
            f'mkdir -p {user_dir}',
            f'cp -a "{source_trex}" "{trex_dir}" 2>/dev/null || true',
            f'chmod -R 755 "{user_dir}"',
        ]
        if username != 'venus':
            commands.append(f'chown -R {username}:{username} "{user_dir}" 2>/dev/null || true')

        for cmd in commands:
            self.execute_command(cmd, timeout=60)

        if not os.path.isdir(trex_dir):
            logger.error(f"创建用户 TRex 环境失败: {trex_dir}")
            return False

        logger.info(f"成功为用户 {username} 创建环境（源 TRex: {source_trex}）")
        return True

    def add_session(self, username, session_data):
        """添加会话"""
        with self.session_lock:
            self.sessions[username] = session_data

    def mark_output_forwarder_started(self, username, channel_idx):
        """标记输出转发器已启动，避免同一终端重复读取"""
        with self.session_lock:
            session = self.sessions.get(username)
            if not session:
                return False

            key = f'forwarder{channel_idx}_running'
            if session.get(key):
                return False

            session[key] = True
            return True

    def mark_output_forwarder_stopped(self, username, channel_idx):
        """标记输出转发器已停止"""
        with self.session_lock:
            session = self.sessions.get(username)
            if session:
                session[f'forwarder{channel_idx}_running'] = False

    def is_output_forwarder_running(self, username, channel_idx):
        """检查输出转发器是否运行中"""
        with self.session_lock:
            session = self.sessions.get(username)
            if not session:
                return False
            return bool(session.get(f'forwarder{channel_idx}_running'))

    def get_session(self, username):
        """获取会话"""
        with self.session_lock:
            return self.sessions.get(username)

    def remove_session(self, username):
        """移除会话"""
        with self.session_lock:
            if username in self.sessions:
                session = self.sessions[username]
                for key in ['process1', 'process2']:
                    if key in session:
                        try:
                            process = session[key]
                            if process.poll() is None:
                                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                                time.sleep(0.1)
                                if process.poll() is None:
                                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                        except Exception as e:
                            logger.error(f"终止进程失败: {e}")

                for key in ['fd1', 'fd2']:
                    if key in session:
                        fd = session[key]
                        self.fd_write_locks.pop(fd, None)
                        try:
                            os.close(fd)
                        except Exception:
                            pass

                del self.sessions[username]
                logger.info(f"用户 {username} 会话已清理")

    def update_websocket_mapping(self, username, sid):
        """更新 WebSocket 映射"""
        with self.session_lock:
            self.user_websocket_map[username] = sid

    def get_websocket_sid(self, username):
        """获取用户的 WebSocket SID"""
        with self.session_lock:
            return self.user_websocket_map.get(username)

    def cleanup(self):
        """清理所有资源"""
        for username in list(self.sessions.keys()):
            self.remove_session(username)
        with self.session_lock:
            self.user_websocket_map.clear()

    def is_process_alive(self, process):
        """检查进程是否存活"""
        return process and process.poll() is None

    def write_to_process(self, fd, data):
        """向进程写入数据（加锁避免 eventlet 并发写同一 fd 报错）"""
        lock = self._get_fd_lock(fd)
        try:
            with lock:
                os.write(fd, data.encode('utf-8'))
            return True
        except Exception as e:
            logger.error(f"写入进程失败: {e}")
            return False

    def read_from_process(self, fd, size=4096):
        """从进程读取数据"""
        try:
            return os.read(fd, size).decode('utf-8', errors='replace')
        except OSError as e:
            if e.errno == 11:
                return ""
            raise e


def validate_rule_data(rule_data):
    """验证规则数据"""
    import re

    port = rule_data.get('port', '').strip()
    protocol = rule_data.get('protocol', '')

    if port:
        if protocol == 'icmp':
            return 'ICMP协议不支持端口设置'

        port_pattern = r'^(\d+(-\d+)?)(,\d+(-\d+)?)*$'
        if not re.match(port_pattern, port):
            return '端口格式错误，正确格式如：80, 443, 22:25'

        for p in port.split(','):
            if '-' in p or ':' in p:
                start, end = re.split('[-:]', p)
                if not (1 <= int(start) <= 65535 and 1 <= int(end) <= 65535):
                    return '端口号必须在1-65535范围内'
            else:
                if not (1 <= int(p) <= 65535):
                    return '端口号必须在1-65535范围内'

    def validate_ip_or_cidr(ip_str):
        if not ip_str or ip_str == 'any':
            return True

        cidr_pattern = r'^(\d{1,3}\.){3}\d{1,3}(\/\d{1,2})?$'
        if not re.match(cidr_pattern, ip_str):
            return False

        parts = ip_str.split('/')
        ip = parts[0]

        ip_parts = ip.split('.')
        for part in ip_parts:
            if not (0 <= int(part) <= 255):
                return False

        if len(parts) > 1:
            mask = int(parts[1])
            if not (0 <= mask <= 32):
                return False

        return True

    source = rule_data.get('source', '').strip()
    if source and not validate_ip_or_cidr(source):
        return '源地址格式错误，请输入有效的IP地址或CIDR格式'

    destination = rule_data.get('destination', '').strip()
    if destination and not validate_ip_or_cidr(destination):
        return '目标地址格式错误，请输入有效的IP地址或CIDR格式'

    return None


process_manager = LocalProcessManager()
