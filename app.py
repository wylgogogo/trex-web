import random
import uuid

import eventlet
eventlet.monkey_patch()
import os
import json
import sqlite3
import threading
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify,send_file,Response,send_from_directory
from flask_socketio import SocketIO, emit

try:
    from flask_docs import ApiDoc
except ImportError:
    ApiDoc = None
from utils.log import logger
from utils.func import process_manager,validate_rule_data
import conf.config as _app_cfg
from conf.config import HOST, USERNAME, PASSWORD, KEYS, TEMP_DIR, PCAP_PATH, REPLY_CONFIG, TREX_CFG_DIR
PORT = int(getattr(_app_cfg, 'PORT', os.environ.get('TREX_WEB_PORT', '5050')))
from utils.trex_manage import TRexManager
from utils.user_manage import UserManager
from utils.iptable_manage import IptablesManager
from utils import nic_manager
from utils.trex_cfg_builder import build_trex_cfg_yaml, parse_existing_cfg, ROUTE_PRESETS


app = Flask(__name__)
app.secret_key = KEYS or os.urandom(24)
socketio = SocketIO(app,
                    async_mode='eventlet',
                    cors_allowed_origins="*",
                    ping_timeout=60,
                    ping_interval=25)

app.config['API_DOC_ENABLE'] = True
app.config['API_DOC_URL_PREFIX'] = '/docs/api'
app.config['API_DOC_PASSWORD_SHA2'] = ''
app.config['API_DOC_MEMBER'] = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']

if ApiDoc:
    ApiDoc(
        app,
        title='TRex Web API 文档',
        version='1.0.0',
        description='TRex Web 控制台接口文档'
    )
else:
    logger.warning('flask-docs 未安装，API 文档页面不可用。请先安装 flask-docs。')


def refresh_api_doc_members():
    members = sorted({
        rule.endpoint.split('.')[0]
        for rule in app.url_map.iter_rules()
        if rule.endpoint != 'static' and not rule.endpoint.startswith('api_doc.')
    })
    app.config['API_DOC_MEMBER'] = members

# 数据库路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIST_DIR = os.path.join(BASE_DIR, 'frontend', 'dist')


def serve_spa_or_template(template_name, **ctx):
    index_file = os.path.join(FRONTEND_DIST_DIR, 'index.html')
    if os.path.exists(index_file):
        return send_file(index_file)
    return render_template(template_name, **ctx)


def _get_port_allocations_snapshot():
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT port1, port2, username, allocated_at FROM port_allocations')
        rows = cursor.fetchall()
    port_map = {}
    allocation_list = []
    for port1, port2, username_alloc, allocated_at in rows:
        port_map[port1] = {'username': username_alloc, 'allocated_at': allocated_at, 'pair': port2}
        port_map[port2] = {'username': username_alloc, 'allocated_at': allocated_at, 'pair': port1}
        allocation_list.append({
            'port1': port1,
            'port2': port2,
            'username': username_alloc,
            'allocated_at': allocated_at,
        })
    return port_map, allocation_list
DOCS_DIR = os.path.join(BASE_DIR, 'docs')
DOC_PUBLISHED_PATH = os.path.join(DOCS_DIR, 'trex_usage.md')
DOC_DRAFT_PATH = os.path.join(DOCS_DIR, 'trex_usage.draft.md')
DOC_UPLOAD_DIR = os.path.join(app.static_folder, 'docs_uploads')


def ensure_doc_storage():
    os.makedirs(DOCS_DIR, exist_ok=True)
    os.makedirs(DOC_UPLOAD_DIR, exist_ok=True)


def read_doc_file(path, fallback=''):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return fallback

db_path = os.path.join(BASE_DIR, 'dbs', 'users.db')

# 检测是否为本地部署
IS_LOCAL_DEPLOYMENT = HOST in ['localhost', '127.0.0.1', '0.0.0.0']


def forward_process_output(sid, channel_idx, username, socketio, eventlet):
    """转发本地进程输出到前端"""
    if not process_manager.mark_output_forwarder_started(username, channel_idx):
        logger.info(f"用户 {username} 的终端 {channel_idx} 输出转发已存在，跳过重复启动")
        return

    max_retries = 3
    retry_count = 0

    try:
        while retry_count < max_retries:
            session_data = process_manager.get_session(username)
            if not session_data:
                logger.info(f"用户 {username} 会话已结束")
                break

            # 检查 WebSocket 连接
            current_sid = process_manager.get_websocket_sid(username)
            if current_sid and current_sid != sid:
                sid = current_sid

            process = session_data.get(f'process{channel_idx}')
            fd = session_data.get(f'fd{channel_idx}')

            if process is None or fd is None:
                logger.error(f"进程 {channel_idx} 不可用")
                break

            try:
                # 检查进程是否存活
                if not process_manager.is_process_alive(process):
                    raise Exception("进程已终止")

                # 读取输出
                output = process_manager.read_from_process(fd)
                if output:
                    socketio.emit(f'output{channel_idx}', output, to=sid)

                eventlet.sleep(0.01)
                retry_count = 0  # 重置重试计数

            except Exception as e:
                logger.error(f"进程 {channel_idx} 输出错误: {e}")
                retry_count += 1

                if retry_count < max_retries:
                    socketio.emit(
                        f'output{channel_idx}',
                        f'\r\n[进程中断，重试 {retry_count}/{max_retries}...]\r\n',
                        to=sid
                    )

                    # 尝试重建进程
                    user_dir = session_data.get('user_dir', f'/home/{username}')
                    process, fd = process_manager.create_shell_process(user_dir, username, False)

                    if process and fd:
                        session_data[f'process{channel_idx}'] = process
                        session_data[f'fd{channel_idx}'] = fd
                        socketio.emit(f'output{channel_idx}', '\r\n[进程重建成功]\r\n', to=sid)
                        logger.info(f"进程 {channel_idx} 重建成功")

                        # 发送换行符触发prompt显示
                        try:
                            process_manager.write_to_process(fd, '\n')
                        except:
                            pass
                    else:
                        eventlet.sleep(2)
                else:
                    socketio.emit(
                        f'output{channel_idx}',
                        '\r\n[进程失败，请刷新页面]\r\n',
                        to=sid
                    )
                    break
    finally:
        process_manager.mark_output_forwarder_stopped(username, channel_idx)


@socketio.on('connect')
def handle_connect():
    """处理 WebSocket 连接"""
    if 'username' not in session:
        emit('auth_required', {'message': '请先登录'})
        return False

    sid = request.sid
    username = session['username']

    # 检查现有会话
    existing_session = process_manager.get_session(username)
    if existing_session:
        # 复用现有连接
        process_manager.update_websocket_mapping(username, sid)

        # 发送刷新信号到进程
        for i in [1, 2]:
            fd = existing_session.get(f'fd{i}')
            if fd:
                try:
                    process_manager.write_to_process(fd, '\n')
                except:
                    pass

        emit('connection_success', {
            'username': username,
            'is_admin': existing_session.get('is_admin', False),
            'user_dir': existing_session.get('user_dir')
        })

        # 启动输出转发
        for i in [1, 2]:
            threading.Thread(
                target=forward_process_output,
                args=(sid, i, username, socketio, eventlet),
                daemon=True
            ).start()

        logger.info(f"用户 {username} 复用现有进程会话")
        return

    # 创建新会话
    is_admin = UserManager.is_admin(username)
    user_dir = '/' if is_admin else f'/home/{username}'

    if not is_admin and not os.path.isdir(user_dir):
        if process_manager.create_user_environment(username):
            logger.info(f"用户 {username} 目录不存在，已自动补建环境")
        else:
            emit('connection_error', {
                'message': '无法创建用户环境',
                'details': f'缺少目录: {user_dir}'
            })
            return False

    logger.info(f"创建新进程会话 - 用户: {username}, 管理员: {is_admin}")

    # 创建两个终端进程
    process1, fd1 = process_manager.create_shell_process(user_dir, username, True)
    process2, fd2 = process_manager.create_shell_process(user_dir, username, True)

    if not process1 or not process2:
        emit('connection_error', {
            'message': '无法创建终端进程',
            'details': '请检查系统状态'
        })
        return False

    # 保存会话
    session_data = {
        'process1': process1, 'fd1': fd1,
        'process2': process2, 'fd2': fd2,
        'username': username,
        'user_dir': user_dir,
        'is_admin': is_admin
    }

    process_manager.add_session(username, session_data)
    process_manager.update_websocket_mapping(username, sid)

    # 启动输出转发
    for i in [1, 2]:
        threading.Thread(
            target=forward_process_output,
            args=(sid, i, username, socketio, eventlet),
            daemon=True
        ).start()

    emit('connection_success', {
        'username': username,
        'is_admin': is_admin,
        'user_dir': user_dir
    })


@socketio.on('input1')
def handle_input1(data):
    """处理终端1输入"""
    handle_terminal_input(1, data)


@socketio.on('input2')
def handle_input2(data):
    """处理终端2输入"""
    handle_terminal_input(2, data)


def handle_terminal_input(channel_idx, data):
    """统一处理终端输入"""
    username = session.get('username')
    if not username:
        return

    session_data = process_manager.get_session(username)
    if not session_data:
        emit(f'output{channel_idx}', '\r\n[会话已断开]\r\n')
        return

    fd = session_data.get(f'fd{channel_idx}')
    process = session_data.get(f'process{channel_idx}')

    if not fd or not process_manager.is_process_alive(process):
        emit(f'output{channel_idx}', '\r\n[进程已终止]\r\n')
        return

    if not process_manager.write_to_process(fd, data):
        emit(f'output{channel_idx}', f'\r\n[发送失败]\r\n')


@socketio.on('disconnect')
def handle_disconnect():
    """处理断开连接"""
    sid = request.sid
    username = session.get('username')

    if username:
        current_sid = process_manager.get_websocket_sid(username)
        if current_sid == sid:
            # 只清除 WebSocket 映射，保留进程
            process_manager.update_websocket_mapping(username, None)
            logger.info(f"用户 {username} WebSocket 断开，进程保持")


# Flask 路由
@app.route("/")
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    is_admin = UserManager.is_admin(session['username'])
    return serve_spa_or_template("trex_control.html", username=session['username'], is_admin=is_admin)


@app.route("/terminal")
def terminal_page():
    if 'username' not in session:
        return redirect(url_for('login'))
    is_admin = UserManager.is_admin(session['username'])
    return serve_spa_or_template("terminal.html", username=session['username'], is_admin=is_admin)


@app.route("/login", methods=['GET', 'POST'])
def login():
    video_dir = os.path.join(app.static_folder, 'video')
    videos = [f for f in os.listdir(video_dir) if f.endswith('.mp4')]
    random_video = random.choice(videos) if videos else 'login.mp4'

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if UserManager.verify_user(username, password):
            session['username'] = username
            flash('登录成功！', 'success')
            return redirect(url_for('index'))
        else:
            flash('用户名或密码错误！', 'error')

    return serve_spa_or_template("login.html", video=random_video)


@app.route("/register", methods=['GET', 'POST'])
def register():
    video_dir = os.path.join(app.static_folder, 'video')
    videos = [f for f in os.listdir(video_dir) if f.endswith('.mp4')]
    random_video = random.choice(videos) if videos else 'login.mp4'

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            flash('两次输入的密码不一致！', 'error')
        elif len(password) < 6:
            flash('密码长度至少6位！', 'error')
        else:
            success, message = UserManager.create_user(username, password)
            if success:
                flash(message, 'success')
                return redirect(url_for('login'))
            else:
                flash(message, 'error')

    return serve_spa_or_template("register.html", video=random_video)



@app.route("/change_password", methods=['GET', 'POST'])
def change_password():
    video_dir = os.path.join(app.static_folder, 'video')
    videos = [f for f in os.listdir(video_dir) if f.endswith('.mp4')]
    random_video = random.choice(videos) if videos else 'login.mp4'

    if 'username' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        current_password = request.form['current_password']
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']

        if new_password != confirm_password:
            flash('两次输入的新密码不一致！', 'error')
        elif len(new_password) < 6:
            flash('新密码长度至少6位！', 'error')
        elif UserManager.verify_user(session['username'], current_password):
            # 更新密码
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                new_hash = UserManager.hash_password(new_password)
                cursor.execute(
                    'UPDATE users SET password_hash = ? WHERE username = ?',
                    (new_hash, session['username'])
                )
                conn.commit()
            flash('密码修改成功！', 'success')
        else:
            flash('当前密码错误！', 'error')
    is_admin = UserManager.is_admin(session['username'])
    return serve_spa_or_template("change_password.html", is_admin=is_admin, video=random_video)


@app.route("/logout")
def logout():
    username = session.pop('username', None)
    if username:
        # 可选：清理进程会话
        # process_manager.remove_session(username)
        pass
    flash('已退出登录', 'info')
    return redirect(url_for('login'))


@app.route('/network_config')
def get_network_config():
    if 'username' not in session:
        return redirect(url_for('login'))
    """获取网口配置"""
    try:
        config_path = os.path.join(BASE_DIR, 'conf', 'network_config.json')
        if not os.path.exists(config_path):
            return jsonify({
                'success': False,
                'error': '配置文件不存在'
            })
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        return jsonify({
            'success': True,
            'config': config
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'读取配置文件失败: {str(e)}'
        })

@app.route("/network_ports")
def network_ports():
    if 'username' not in session:
        return redirect(url_for('login'))

    is_admin = UserManager.is_admin(session['username'])
    return serve_spa_or_template("network_ports.html", username=session['username'], is_admin=is_admin)


@app.route("/trex")
def trex_control():
    """TRex 控制页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    username = session['username']
    is_admin = UserManager.is_admin(username)

    return serve_spa_or_template("trex_control.html", username=username, is_admin=is_admin)


@app.route("/trex/tasks")
def trex_tasks_page():
    """TRex 任务中心页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    username = session['username']
    is_admin = UserManager.is_admin(username)
    return serve_spa_or_template("trex_control.html", username=username, is_admin=is_admin)


@app.route("/trex/astf-editor")
def astf_editor():
    """ASTF 配置文件编辑页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    username = session['username']
    is_admin = UserManager.is_admin(username)
    return serve_spa_or_template("astf_editor.html", username=username, is_admin=is_admin)


@app.route("/trex/docs")
def trex_docs():
    """TRex 使用文档页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    ensure_doc_storage()
    username = session['username']
    is_admin = UserManager.is_admin(username)
    markdown_content = read_doc_file(DOC_PUBLISHED_PATH, '# 使用文档\n\n文档文件不存在，请联系管理员补充。')
    draft_content = read_doc_file(DOC_DRAFT_PATH, markdown_content) if is_admin else ''

    return serve_spa_or_template("trex_docs.html", username=username, is_admin=is_admin, markdown_content=markdown_content, draft_content=draft_content)


@app.route("/trex/docs/content")
def get_trex_doc_content():
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    ensure_doc_storage()
    is_admin = UserManager.is_admin(session['username'])
    published = read_doc_file(DOC_PUBLISHED_PATH, '# 使用文档\n\n文档文件不存在，请联系管理员补充。')
    draft = read_doc_file(DOC_DRAFT_PATH, published) if is_admin else None
    return jsonify({'success': True, 'published': published, 'draft': draft})


@app.route("/trex/docs/content", methods=['POST'])
def save_trex_doc_content():
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})
    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '仅管理员可编辑文档'})

    ensure_doc_storage()
    try:
        data = request.get_json() or {}
        content = str(data.get('content') or '')
        action = str(data.get('action') or 'draft').strip().lower()
        if action not in ('draft', 'publish'):
            return jsonify({'success': False, 'error': '无效的保存动作'})

        with open(DOC_DRAFT_PATH, 'w', encoding='utf-8') as f:
            f.write(content)

        published = False
        message = '草稿已保存'
        if action == 'publish':
            with open(DOC_PUBLISHED_PATH, 'w', encoding='utf-8') as f:
                f.write(content)
            published = True
            message = '文档已发布'

        return jsonify({'success': True, 'message': message, 'published': published})
    except Exception as e:
        logger.error(f'保存使用文档失败: {e}')
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/docs/images", methods=['POST'])
def upload_trex_doc_image():
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})
    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '仅管理员可上传文档图片'})

    ensure_doc_storage()
    try:
        file = request.files.get('image')
        if not file or not file.filename:
            return jsonify({'success': False, 'error': '未接收到图片文件'})
        mimetype = (file.mimetype or '').lower()
        if not mimetype.startswith('image/'):
            return jsonify({'success': False, 'error': '仅支持图片上传'})

        ext = os.path.splitext(file.filename)[1].lower()
        if not ext:
            ext = {
                'image/png': '.png',
                'image/jpeg': '.jpg',
                'image/jpg': '.jpg',
                'image/gif': '.gif',
                'image/webp': '.webp',
            }.get(mimetype, '.png')
        filename = f"doc_{uuid.uuid4().hex}{ext}"
        save_path = os.path.join(DOC_UPLOAD_DIR, filename)
        file.save(save_path)
        image_url = url_for('static', filename=f'docs_uploads/{filename}')
        markdown = f'![image]({image_url})'
        return jsonify({'success': True, 'url': image_url, 'markdown': markdown})
    except Exception as e:
        logger.error(f'上传使用文档图片失败: {e}')
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/astf/profile")
def get_astf_profile():
    """读取 ASTF 配置文件内容"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        filename = request.args.get('filename')
        if not filename:
            return jsonify({'success': False, 'error': '缺少文件名'})

        profile = TRexManager.load_astf_profile(session['username'], filename)
        return jsonify({'success': True, **profile})
    except Exception as e:
        logger.error(f"读取 ASTF 配置文件失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/astf/profile", methods=['POST'])
def save_astf_profile():
    """保存 ASTF 配置文件"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        data = request.get_json()
        filename = data.get('filename')
        content = data.get('content')
        if not filename or not content:
            return jsonify({'success': False, 'error': '文件名和内容不能为空'})

        saved_profile = TRexManager.save_astf_profile(session['username'], filename, content)
        return jsonify({'success': True, **saved_profile, 'message': 'ASTF 配置文件已保存'})
    except Exception as e:
        logger.error(f"保存 ASTF 配置文件失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/astf/profile", methods=['DELETE'])
def delete_astf_profile():
    """删除自定义 ASTF 配置文件"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        filename = request.args.get('filename')
        if not filename:
            return jsonify({'success': False, 'error': '缺少文件名'})

        deleted_profile = TRexManager.delete_astf_profile(session['username'], filename)
        return jsonify({'success': True, **deleted_profile, 'message': 'ASTF 配置文件已删除'})
    except Exception as e:
        logger.error(f"删除 ASTF 配置文件失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/config-files/<mode>")
def get_config_files(mode):
    """获取配置文件列表"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if mode not in ['stl', 'astf']:
        return jsonify({'success': False, 'error': '无效的模式'})

    username = session['username']
    scope = request.args.get('scope', 'all')
    files = TRexManager.get_config_files(username, mode, scope=scope)

    return jsonify({
        'success': True,
        'files': files,
        'scope': scope
    })


@app.route("/trex/start-progress")
def get_trex_start_progress():
    """获取任务启动前置进度"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    username = session['username']
    progress = TRexManager.get_startup_progress(username)
    return jsonify({
        'success': True,
        'progress': progress
    })


@app.route("/trex/start", methods=['POST'])
def start_trex_task():
    """启动 TRex 任务"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        data = request.get_json()
        username = session['username']
        TRexManager.clear_startup_progress(username)

        mode = data.get('mode')
        config_file = data.get('config_file')
        duration = data.get('duration')
        multiplier = data.get('multiplier')
        astf_params = {
            'client_start_ip': data.get('client_start_ip'),
            'client_end_ip': data.get('client_end_ip'),
            'server_start_ip': data.get('server_start_ip'),
            'server_end_ip': data.get('server_end_ip'),
            'astf_cps': data.get('astf_cps'),
            'ip_offset': data.get('ip_offset')
        }
        stl_params = {
            'stl_rate_mode': data.get('stl_rate_mode'),
            'stl_rate_value': data.get('stl_rate_value'),
            'client_start_ip': data.get('client_start_ip'),
            'client_end_ip': data.get('client_end_ip'),
            'server_start_ip': data.get('server_start_ip'),
            'server_end_ip': data.get('server_end_ip'),
        }
        re2pcap_params = {
            'download_url': data.get('download_url'),
            'cps': data.get('cps'),
            'server_ip': data.get('server_ip'),
            'client_ip': data.get('client_ip')
        }

        if mode not in ['stl', 'astf', 'replay', 're2pcap']:
            return jsonify({'success': False, 'error': '无效的模式'})

        if mode in ['replay', 're2pcap']:
            if not all([mode, duration]):
                return jsonify({'success': False, 'error': '参数不完整'})
        else:
            if not all([mode,config_file, duration]):
                return jsonify({'success': False, 'error': '参数不完整'})


        if duration <= 0:
            return jsonify({'success': False, 'error': '运行时间必须大于0'})

        # 根据模式传递不同参数
        if mode == 'replay':
            # 回放包模式参数
            replay_params = {
                'av_num': data.get('av_num'),
                'ips_num': data.get('ips_num'),
                'cps': data.get('cps'),
                'client_start_ip': data.get('client_start_ip'),
                'client_end_ip': data.get('client_end_ip'),
                'server_start_ip': data.get('server_start_ip'),
                'server_end_ip': data.get('server_end_ip'),
                'server_ip': data.get('server_ip'),
                'client_ip': data.get('client_ip')
            }
            success, message = TRexManager.start_task(
                username, mode, duration,None, None, **replay_params
            )
        elif mode == 're2pcap':
            success, message = TRexManager.start_task(
                username, mode, duration, None, None, **re2pcap_params
            )
        else:
            # 其他模式根据模式传递补充参数
            if mode == 'astf':
                extra_params = astf_params
            elif mode == 'stl':
                extra_params = stl_params
            else:
                extra_params = {}
            success, message = TRexManager.start_task(
                username, mode, duration, multiplier, config_file, **extra_params
            )

        return jsonify({
            'success': success,
            'message': message if success else None,
            'error': message if not success else None
        })

    except Exception as e:
        if 'username' in session:
            TRexManager.set_startup_progress(session['username'], 'failed', f'启动失败: {e}')
        logger.error(f"启动 TRex 任务失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/stop", methods=['POST'])
def stop_trex_task():
    """停止 TRex 任务"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        username = session['username']
        success, message = TRexManager.stop_task(username)

        return jsonify({
            'success': success,
            'message': message if success else None,
            'error': message if not success else None
        })

    except Exception as e:
        logger.error(f"停止 TRex 任务失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/config-check")
def check_trex_config():
    """检查 TRex 配置文件是否存在"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        username = session['username']
        cfg_path = f'/home/{username}/trex_cfg.yaml'
        config_exists = os.path.exists(cfg_path)

        return jsonify({
            'success': True,
            'config_exists': config_exists,
            'config_path': cfg_path
        })

    except Exception as e:
        logger.error(f"检查 TRex 配置失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/status")
def get_trex_status():
    """获取 TRex 任务状态"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        username = session['username']
        task = TRexManager.get_current_task(username)
        live_stats = None
        live_stats_error = None

        recent_logs = []
        last_task = None
        stats_history = []
        if task and task.get('status') == 'running':
            live_stats, live_stats_error = TRexManager.get_live_stats(task)
            recent_logs = TRexManager.get_task_logs(task['id'])
            stats_history = TRexManager.get_stats_history(task['id'])
        else:
            last_task = TRexManager.get_last_finished_task(username)

        return jsonify({
            'success': True,
            'task': task,
            'live_stats': live_stats,
            'live_stats_error': live_stats_error,
            'stats_history': stats_history,
            'recent_logs': recent_logs,
            'last_task': last_task,
        })

    except Exception as e:
        logger.error(f"获取 TRex 状态失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/generate_config", methods=['POST'])
def generate_config():
    """生成配置文件"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        data = request.get_json()
        port1 = data.get('port1')
        port2 = data.get('port2')
        config_name = data.get('config_name')
        username = session['username']

        if not all([port1, port2, config_name]):
            return jsonify({'success': False, 'error': '参数不完整'})

        # 配置文件路径
        source_path = os.path.join(TREX_CFG_DIR, config_name)
        target_dir = f'/home/{username}'
        target_path = f'{target_dir}/trex_cfg.yaml'

        # 执行文件复制
        commands = [
            f'test -f {source_path}',
            f'mkdir -p {target_dir}',
            f'cp {source_path} {target_path}',
            f'chmod 644 {target_path}'
        ]

        for cmd in commands:
            result = process_manager.execute_command(cmd)
            if not result['success']:
                if 'test -f' in cmd:
                    return jsonify({'success': False, 'error': f'配置文件不存在: {config_name}'})
                else:
                    return jsonify({'success': False, 'error': f'执行失败: {result["stderr"]}'})

        logger.info(f"用户 {username} 生成配置文件: {target_path}")
        return jsonify({
            'success': True,
            'file_path': target_path,
            'config_name': config_name
        })

    except Exception as e:
        logger.error(f"生成配置文件失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/pcap_num", methods=['POST'])
def get_pcap_num():
    path = PCAP_PATH
    av_pcap_path_list = [os.path.join(path, "av", f) for f in os.listdir(os.path.join(path, "av"))]
    ips_pcap_path_list = [os.path.join(path, "ips", f) for f in os.listdir(os.path.join(path, "ips"))]
    return jsonify({'success': True, 'AV': len(av_pcap_path_list) ,'IPS': len(ips_pcap_path_list)})


@app.route("/port_status")
def get_port_status():
    """获取所有网口占用状态"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        username = session['username']
        is_admin = UserManager.is_admin(username)  # 这行很重要！

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT port1, port2, username, allocated_at 
                FROM port_allocations
            ''')
            allocations = cursor.fetchall()

            # 构建占用映射
            port_map = {}
            allocation_list = []  # 给管理员用的列表

            for port1, port2, username_alloc, allocated_at in allocations:
                port_map[port1] = {'username': username_alloc, 'allocated_at': allocated_at, 'pair': port2}
                port_map[port2] = {'username': username_alloc, 'allocated_at': allocated_at, 'pair': port1}

                # 添加到列表（避免重复）
                allocation_list.append({
                    'port1': port1,
                    'port2': port2,
                    'username': username_alloc,
                    'allocated_at': allocated_at
                })

            return jsonify({
                'success': True,
                'allocations': port_map,
                'allocation_list': allocation_list if is_admin else [],
                'current_user': username,
                'is_admin': is_admin  # 确保这行存在！
            })
    except Exception as e:
        logger.error(f"获取网口状态失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/allocate_ports", methods=['POST'])
def allocate_ports():
    """占用网口对"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        data = request.get_json()
        port1 = data.get('port1')
        port2 = data.get('port2')
        username = session['username']

        if not all([port1, port2]):
            return jsonify({'success': False, 'error': '参数不完整'})

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()

            # 检查是否已被占用
            cursor.execute('''
                SELECT username FROM port_allocations 
                WHERE port1 IN (?, ?) OR port2 IN (?, ?)
            ''', (port1, port2, port1, port2))

            existing = cursor.fetchone()
            if existing:
                return jsonify({'success': False, 'error': f'网口已被用户 {existing[0]} 占用'})

            # 记录占用
            cursor.execute('''
                INSERT INTO port_allocations (port1, port2, username)
                VALUES (?, ?, ?)
            ''', (port1, port2, username))
            conn.commit()

            return jsonify({'success': True, 'message': '网口占用成功'})

    except Exception as e:
        logger.error(f"占用网口失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/release_ports", methods=['POST'])
def release_ports():
    """释放网口对"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    try:
        username = session['username']

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM port_allocations 
                WHERE username = ?
            ''', (username,))
            conn.commit()

            return jsonify({'success': True, 'message': '网口释放成功'})

    except Exception as e:
        logger.error(f"释放网口失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/release_specific_ports", methods=['POST'])
def release_specific_ports():
    """管理员释放指定网口对"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    username = session['username']

    # 检查是否为管理员
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '无权限执行此操作'})

    try:
        data = request.get_json()
        port1 = data.get('port1')
        port2 = data.get('port2')

        if not all([port1, port2]):
            return jsonify({'success': False, 'error': '参数不完整'})

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM port_allocations 
                WHERE (port1 = ? AND port2 = ?) OR (port1 = ? AND port2 = ?)
            ''', (port1, port2, port2, port1))
            conn.commit()

            return jsonify({'success': True, 'message': '网口释放成功'})

    except Exception as e:
        logger.error(f"释放指定网口失败: {e}")
        return jsonify({'success': False, 'error': str(e)})

@app.route("/debug_admin")
def debug_admin():
    if 'username' not in session:
        return "未登录"
    username = session['username']
    is_admin = UserManager.is_admin(username)
    return f"用户: {username}, 管理员: {is_admin}"

# 或者具体的图片路由
@app.route('/li.jpg')
def get_li_image():
    return send_file(os.path.join(BASE_DIR, 'static', 'pic', 'li.jpg'), mimetype='image/jpeg')

@app.route('/el.jpg')
def get_el_image():
    return send_file(os.path.join(BASE_DIR, 'static', 'pic', 'el.jpg'), mimetype='image/jpeg')


@app.route("/iptables")
def iptables_management():
    """iptables管理页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    # 检查管理员权限
    if not UserManager.is_admin(session['username']):
        flash('需要管理员权限才能访问此功能', 'error')
        return redirect(url_for('index'))

    is_admin = True
    return serve_spa_or_template("iptables_management.html", username=session['username'], is_admin=is_admin)


@app.route("/iptables/rules")
def get_iptables_rules():
    """获取iptables规则列表"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        rules = IptablesManager.get_all_rules()
        return jsonify({'success': True, 'rules': rules})
    except Exception as e:
        logger.error(f"获取iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/add", methods=['POST'])
def add_iptables_rule():
    """添加iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        rule_data = request.get_json()
        username = session['username']

        # 添加后端验证
        validation_error = validate_rule_data(rule_data)
        if validation_error:
            return jsonify({'success': False, 'error': validation_error})

        success, message = IptablesManager.add_rule(rule_data, username)
        return jsonify({'success': success, 'message' if success else 'error': message})

    except Exception as e:
        logger.error(f"添加iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/edit", methods=['POST'])
def edit_iptables_rule():
    """编辑iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        data = request.get_json()
        rule_id = data.pop('rule_id')
        username = session['username']

        success, message = IptablesManager.update_rule(rule_id, data, username)
        return jsonify({'success': success, 'message' if success else 'error': message})

    except Exception as e:
        logger.error(f"编辑iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/delete", methods=['POST'])
def delete_iptables_rule():
    """删除iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        data = request.get_json()
        rule_id = data['rule_id']

        success, message = IptablesManager.delete_rule(rule_id)
        return jsonify({'success': success, 'message' if success else 'error': message})

    except Exception as e:
        logger.error(f"删除iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/toggle", methods=['POST'])
def toggle_iptables_rule():
    """启用/禁用iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        data = request.get_json()
        rule_id = data['rule_id']
        enable = data['enable']

        success, message = IptablesManager.toggle_rule(rule_id, enable)
        return jsonify({'success': success, 'message' if success else 'error': message})

    except Exception as e:
        logger.error(f"切换iptables规则状态失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/template", methods=['POST'])
def apply_iptables_template():
    """应用iptables模板"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        data = request.get_json()
        template_name = data['template']
        username = session['username']

        success, message = IptablesManager.apply_template(template_name, username)
        return jsonify({'success': success, 'message' if success else 'error': message})

    except Exception as e:
        logger.error(f"应用iptables模板失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/backup")
def backup_iptables_rules():
    """备份iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        # 从数据库导出规则
        
        
        rules = IptablesManager.get_all_rules()

        # 转换为JSON格式
        import json
        backup_data = {
            'version': '1.0',
            'export_time': datetime.now().isoformat(),
            'rules': rules
        }

        backup_json = json.dumps(backup_data, indent=2, ensure_ascii=False)
        filename = f'iptables_backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        return Response(
            backup_json,
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )

    except Exception as e:
        logger.error(f"备份iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/iptables/restore", methods=['POST'])
def restore_iptables_rules():
    """恢复iptables规则"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        if 'backup_file' not in request.files:
            return jsonify({'success': False, 'error': '未选择文件'})

        file = request.files['backup_file']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未选择文件'})

        # 读取文件内容
        import json
        try:
            file_content = file.read().decode('utf-8')
            backup_data = json.loads(file_content)
        except json.JSONDecodeError:
            return jsonify({'success': False, 'error': '备份文件格式错误'})

        if 'rules' not in backup_data:
            return jsonify({'success': False, 'error': '备份文件格式不正确'})

        username = session['username']

        # 清除现有规则（先从系统，再从数据库）
        existing_rules = IptablesManager.get_all_rules()
        for rule in existing_rules:
            if rule['is_active']:
                delete_cmd = IptablesManager.build_delete_command(rule)
                process_manager.execute_command(delete_cmd)

        # 清空数据库
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM iptables_rules')
            conn.commit()

        # 恢复规则
        success_count = 0
        for rule_data in backup_data['rules']:
            # 清理不需要的字段
            clean_rule = {
                'chain': rule_data['chain'],
                'target': rule_data['target'],
                'protocol': rule_data.get('protocol'),
                'source': rule_data.get('source'),
                'destination': rule_data.get('destination'),
                'port': rule_data.get('port'),
                'description': rule_data.get('description', '')
            }

            success, message = IptablesManager.add_rule(clean_rule, username)
            if success:
                success_count += 1
            else:
                logger.warning(f"恢复规则失败: {message}")

        return jsonify({
            'success': True,
            'message': f'成功恢复 {success_count}/{len(backup_data["rules"])} 条规则'
        })

    except Exception as e:
        logger.error(f"恢复iptables规则失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/admin")
def trex_admin():
    """TRex 管理员控制页面"""
    if 'username' not in session:
        return redirect(url_for('login'))

    if not UserManager.is_admin(session['username']):
        flash('需要管理员权限才能访问此功能', 'error')
        return redirect(url_for('trex_control'))

    is_admin = True
    return serve_spa_or_template("trex_admin.html", username=session['username'], is_admin=is_admin)


@app.route("/trex/admin/tasks")
def get_all_trex_tasks():
    """获取所有用户的TRex任务(管理员专用) - 支持分页"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        # 获取分页参数
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 10, type=int)
        status_filter = request.args.get('status', 'all', type=str)
        
        # 验证参数
        if page < 1:
            page = 1
        if page_size < 1 or page_size > 100:
            page_size = 10
        
        # 获取分页数据
        result = TRexManager.get_all_tasks(page=page, page_size=page_size, status_filter=status_filter)
        running_count = TRexManager.get_running_tasks_count()

        return jsonify({
            'success': True,
            'tasks': result['tasks'],
            'running_count': running_count,
            'total_count': result['total_count'],
            'total_pages': result['total_pages'],
            'current_page': result['current_page'],
            'page_size': result['page_size']
        })

    except Exception as e:
        logger.error(f"获取所有TRex任务失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/trex/admin/stop", methods=['POST'])
def admin_stop_trex_task():
    """管理员停止指定TRex任务"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'})

    if not UserManager.is_admin(session['username']):
        return jsonify({'success': False, 'error': '需要管理员权限'})

    try:
        data = request.get_json()
        task_id = data.get('task_id')
        admin_username = session['username']

        if not task_id:
            return jsonify({'success': False, 'error': '缺少任务ID'})

        success, message = TRexManager.stop_task_by_admin(task_id, admin_username)

        return jsonify({
            'success': success,
            'message': message if success else None,
            'error': message if not success else None
        })

    except Exception as e:
        logger.error(f"管理员停止TRex任务失败: {e}")
        return jsonify({'success': False, 'error': str(e)})


@app.route("/api/trex/tasks")
def api_list_trex_tasks():
    """获取当前任务与历史任务（支持筛选与权限控制）"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'}), 401

    try:
        username = session['username']
        is_admin = UserManager.is_admin(username)
        scope = request.args.get('scope', 'all', type=str)
        status_filter = request.args.get('status', 'all', type=str)
        mode_filter = request.args.get('mode', 'all', type=str)
        keyword = request.args.get('keyword', '', type=str)
        filter_username = request.args.get('username', '', type=str)
        only_mine = str(request.args.get('only_mine', 'false')).lower() in ('1', 'true', 'yes')
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 15, type=int)

        result = TRexManager.query_tasks(
            username=username,
            is_admin=is_admin,
            scope=scope,
            status_filter=status_filter,
            mode_filter=mode_filter,
            keyword=keyword,
            filter_username=filter_username,
            only_mine=only_mine,
            page=page,
            page_size=page_size,
        )
        return jsonify({'success': True, 'is_admin': is_admin, **result})
    except Exception as e:
        logger.error(f"查询任务列表失败: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route("/api/trex/tasks/<int:task_id>")
def api_get_trex_task_detail(task_id):
    """获取单个任务的详细监控图表、统计与参数"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'}), 401

    try:
        username = session['username']
        is_admin = UserManager.is_admin(username)
        task = TRexManager.get_task_by_id(task_id)
        if not task:
            return jsonify({'success': False, 'error': '任务不存在'}), 404
        if not is_admin and task.get('username') != username:
            return jsonify({'success': False, 'error': '无权查看其他用户的任务'}), 403

        live_stats, live_stats_error = TRexManager.get_live_stats(task)
        stats_history = TRexManager.get_stats_history(task_id)
        recent_logs = TRexManager.get_task_logs(task_id)
        can_stop = task.get('status') == 'running' and (is_admin or task.get('username') == username)

        return jsonify({
            'success': True,
            'task': task,
            'live_stats': live_stats,
            'live_stats_error': live_stats_error,
            'stats_history': stats_history,
            'recent_logs': recent_logs,
            'can_stop': can_stop,
        })
    except Exception as e:
        logger.error(f"获取任务详情失败(task_id={task_id}): {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route("/api/trex/tasks/<int:task_id>/stop", methods=['POST'])
def api_stop_trex_task_by_id(task_id):
    """停止指定任务（本人或管理员）"""
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'}), 401

    try:
        username = session['username']
        is_admin = UserManager.is_admin(username)
        task = TRexManager.get_task_by_id(task_id)
        if not task:
            return jsonify({'success': False, 'error': '任务不存在'}), 404
        if not is_admin and task.get('username') != username:
            return jsonify({'success': False, 'error': '无权停止其他用户的任务'}), 403

        if is_admin and task.get('username') != username:
            success, message = TRexManager.stop_task_by_admin(task_id, username)
        else:
            success, message = TRexManager.stop_task_by_id(task_id)

        return jsonify({
            'success': success,
            'message': message if success else None,
            'error': message if not success else None,
        })
    except Exception as e:
        logger.error(f"停止任务失败(task_id={task_id}): {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/docs')
def api_docs_redirect():
    if ApiDoc is None:
        return jsonify({
            'success': False,
            'error': 'flask-docs 未安装，请先执行: pip install flask-docs'
        }), 503
    return redirect('/docs/api/')


@app.route('/favicon.ico', methods=['GET'])
def favicon():
    return send_from_directory('static','logo.ico', mimetype='image/vnd.microsoft.icon')



@app.route('/assets/<path:filename>')
def frontend_assets(filename):
    assets_dir = os.path.join(FRONTEND_DIST_DIR, 'assets')
    return send_from_directory(assets_dir, filename)


@app.route('/api/auth/videos')
def api_auth_videos():
    video_dir = os.path.join(app.static_folder, 'video')
    videos = sorted(f for f in os.listdir(video_dir) if f.endswith('.mp4')) if os.path.isdir(video_dir) else []
    selected = random.choice(videos) if videos else 'login.mp4'
    return jsonify({'success': True, 'video': f'/static/video/{selected}'})


@app.route('/api/auth/me')
def api_auth_me():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'authenticated': False, 'error': '未登录'}), 401
    is_admin = UserManager.is_admin(username)
    cfg_path = f'/home/{username}/trex_cfg.yaml'
    cfg_summary = parse_existing_cfg(cfg_path)
    return jsonify({
        'success': True,
        'authenticated': True,
        'username': username,
        'is_admin': is_admin,
        'cfg_exists': os.path.exists(cfg_path),
        'cfg_summary': cfg_summary,
    })


@app.route('/api/auth/login', methods=['POST'])
def api_auth_login():
    data = request.get_json() or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    if not username or not password:
        return jsonify({'success': False, 'error': '用户名和密码不能为空'}), 400
    if UserManager.verify_user(username, password):
        session['username'] = username
        process_manager.create_user_environment(username)
        return jsonify({
            'success': True,
            'username': username,
            'is_admin': UserManager.is_admin(username),
        })
    return jsonify({'success': False, 'error': '用户名或密码错误'}), 401


@app.route('/api/auth/register', methods=['POST'])
def api_auth_register():
    data = request.get_json() or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    confirm_password = str(data.get('confirm_password') or '')
    if not username:
        return jsonify({'success': False, 'error': '用户名不能为空'}), 400
    if password != confirm_password:
        return jsonify({'success': False, 'error': '两次输入的密码不一致'}), 400
    if len(password) < 6:
        return jsonify({'success': False, 'error': '密码长度至少 6 位'}), 400
    success, message = UserManager.create_user(username, password)
    if success:
        return jsonify({'success': True, 'message': message})
    return jsonify({'success': False, 'error': message}), 400


@app.route('/api/auth/logout', methods=['POST'])
def api_auth_logout():
    session.pop('username', None)
    return jsonify({'success': True, 'message': '已退出登录'})


@app.route('/api/auth/change-password', methods=['POST'])
def api_auth_change_password():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    data = request.get_json() or {}
    current_password = str(data.get('current_password') or '')
    new_password = str(data.get('new_password') or '')
    confirm_password = str(data.get('confirm_password') or '')
    if new_password != confirm_password:
        return jsonify({'success': False, 'error': '两次输入的新密码不一致'}), 400
    if len(new_password) < 6:
        return jsonify({'success': False, 'error': '新密码长度至少 6 位'}), 400
    if not UserManager.verify_user(username, current_password):
        return jsonify({'success': False, 'error': '当前密码错误'}), 400
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE users SET password_hash = ? WHERE username = ?',
            (UserManager.hash_password(new_password), username)
        )
        conn.commit()
    return jsonify({'success': True, 'message': '密码修改成功'})


@app.route('/api/nics')
def api_nics():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    try:
        is_admin = UserManager.is_admin(username)
        port_map, allocation_list = _get_port_allocations_snapshot()
        nic_data = nic_manager.get_all_ports_status(allocations_map=port_map)

        user_ports = None
        for item in allocation_list:
            if item['username'] == username:
                user_ports = item
                break

        cfg_path = f'/home/{username}/trex_cfg.yaml'
        cfg_summary = parse_existing_cfg(cfg_path)

        return jsonify({
            'success': True,
            'current_user': username,
            'is_admin': is_admin,
            'chassis_name': nic_data.get('chassis_name', 'TRex 测试设备前面板'),
            'rows': nic_data['rows'],
            'ports': nic_data['ports'],
            'environment': nic_data['environment'],
            'allocations': port_map,
            'allocation_list': allocation_list if is_admin else [],
            'user_allocation': user_ports,
            'cfg_summary': cfg_summary,
            'route_presets': ROUTE_PRESETS,
        })
    except Exception as exc:
        logger.error(f'获取网卡状态失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/preview-cfg', methods=['POST'])
def api_nics_preview_cfg():
    if 'username' not in session:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    try:
        data = request.get_json() or {}
        port1 = data.get('port1')
        port2 = data.get('port2')
        net_mode = data.get('net_mode', 'l2')
        options = data.get('options') or {}
        if not port1 or not port2:
            return jsonify({'success': False, 'error': '请先选择成对网口'}), 400
        yaml_text, meta, dut_routes = build_trex_cfg_yaml(port1, port2, net_mode, options)
        return jsonify({
            'success': True,
            'yaml': yaml_text,
            'meta': meta,
            'dut_routes': dut_routes,
        })
    except Exception as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400


@app.route('/api/nics/prepare', methods=['POST'])
def api_nics_prepare():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401

    try:
        data = request.get_json() or {}
        port1 = data.get('port1')
        port2 = data.get('port2')
        net_mode = data.get('net_mode', 'l2')
        options = data.get('options') or {}

        if not port1 or not port2:
            return jsonify({'success': False, 'error': '请选择成对网口'}), 400

        if TRexManager.get_current_task(username):
            return jsonify({'success': False, 'error': '当前有正在运行的打流任务，请先停止后再切换网口配置'}), 400

        yaml_text, meta, dut_routes = build_trex_cfg_yaml(port1, port2, net_mode, options)

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT port1, port2, username FROM port_allocations WHERE port1 IN (?, ?) OR port2 IN (?, ?)',
                (port1, port2, port1, port2)
            )
            conflict = cursor.fetchone()
            if conflict and conflict[2] != username:
                return jsonify({'success': False, 'error': f'网口已被用户 {conflict[2]} 占用'}), 409

            cursor.execute('SELECT port1, port2 FROM port_allocations WHERE username = ?', (username,))
            old_allocs = cursor.fetchall()
            for old_p1, old_p2 in old_allocs:
                if {old_p1, old_p2} != {port1, port2}:
                    try:
                        nic_manager.restore_port_pair_to_kernel(old_p1, old_p2)
                    except Exception as exc:
                        logger.warning(f'释放旧网口恢复内核驱动失败 ({old_p1}, {old_p2}): {exc}')
                    cursor.execute('DELETE FROM port_allocations WHERE username = ? AND port1 = ? AND port2 = ?', (username, old_p1, old_p2))

            if not conflict:
                cursor.execute('INSERT INTO port_allocations (port1, port2, username) VALUES (?, ?, ?)', (port1, port2, username))
            conn.commit()

        try:
            prep_res = nic_manager.prepare_port_pair(port1, port2)
        except Exception as exc:
            with sqlite3.connect(db_path) as conn:
                conn.execute('DELETE FROM port_allocations WHERE username = ? AND port1 = ? AND port2 = ?', (username, port1, port2))
                conn.commit()
            return jsonify({'success': False, 'error': f'底层 DPDK 绑定失败: {exc}'}), 500

        process_manager.create_user_environment(username)
        target_dir = f'/home/{username}'
        os.makedirs(target_dir, exist_ok=True)
        cfg_path = os.path.join(target_dir, 'trex_cfg.yaml')
        with open(cfg_path, 'w', encoding='utf-8') as f:
            f.write(yaml_text)
        os.chmod(cfg_path, 0o644)

        logger.info(f'用户 {username} 一键配置并绑定网口 {port1}<->{port2} (mode={net_mode}, drv={prep_res["dpdk_driver"]})')
        return jsonify({
            'success': True,
            'message': f'网口 {port1} ↔ {port2} 已就绪（{prep_res["dpdk_driver"]}），可直接开始打流',
            'file_path': cfg_path,
            'dpdk_driver': prep_res['dpdk_driver'],
            'steps': prep_res['steps'],
            'environment': prep_res['environment'],
            'meta': meta,
            'dut_routes': dut_routes,
            'yaml': yaml_text,
        })
    except ValueError as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    except Exception as exc:
        logger.error(f'一键准备网口失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/release', methods=['POST'])
def api_nics_release():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    try:
        if TRexManager.get_current_task(username):
            return jsonify({'success': False, 'error': '请先停止当前运行的 TRex 任务再释放网口'}), 400

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT port1, port2 FROM port_allocations WHERE username = ?', (username,))
            rows = cursor.fetchall()
            cursor.execute('DELETE FROM port_allocations WHERE username = ?', (username,))
            conn.commit()

        steps = []
        for p1, p2 in rows:
            try:
                steps.extend(nic_manager.restore_port_pair_to_kernel(p1, p2))
            except Exception as exc:
                logger.warning(f'释放网口恢复内核驱动失败 ({p1}, {p2}): {exc}')
                steps.append(f'恢复 {p1}/{p2} 内核驱动警告: {exc}')

        return jsonify({'success': True, 'message': '网口已释放并恢复链路检测状态', 'steps': steps})
    except Exception as exc:
        logger.error(f'释放网口失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/admin/reset', methods=['POST'])
def api_nics_admin_reset():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        data = request.get_json() or {}
        port1 = data.get('port1')
        port2 = data.get('port2')
        action = data.get('action', 'kernel')
        if not port1 or not port2:
            return jsonify({'success': False, 'error': '缺少网口参数'}), 400

        with sqlite3.connect(db_path) as conn:
            conn.execute(
                'DELETE FROM port_allocations WHERE (port1 = ? AND port2 = ?) OR (port1 = ? AND port2 = ?)',
                (port1, port2, port2, port1)
            )
            conn.commit()

        if action == 'dpdk':
            res = nic_manager.prepare_port_pair(port1, port2)
            return jsonify({'success': True, 'message': f'{port1} ↔ {port2} 已重新绑定 DPDK ({res["dpdk_driver"]})', 'steps': res['steps']})

        steps = nic_manager.restore_port_pair_to_kernel(port1, port2)
        return jsonify({'success': True, 'message': f'{port1} ↔ {port2} 已强制释放并恢复内核驱动', 'steps': steps})
    except Exception as exc:
        logger.error(f'管理员重置网口失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/ensure-env', methods=['POST'])
def api_nics_ensure_env():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        env, steps = nic_manager.ensure_environment()
        return jsonify({'success': True, 'message': 'DPDK 环境检查与修复完成', 'environment': env, 'steps': steps})
    except Exception as exc:
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/discover', methods=['POST'])
def api_nics_discover():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        port_map, _ = _get_port_allocations_snapshot()
        result = nic_manager.discover_all_nics(allocations_map=port_map)
        return jsonify({'success': True, **result})
    except Exception as exc:
        logger.error(f'一键识别网卡失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/admin/config', methods=['POST'])
def api_nics_admin_config():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        payload = request.get_json() or {}
        port_map, allocation_list = _get_port_allocations_snapshot()
        result = nic_manager.save_admin_nic_config(payload, allocations_map=port_map)
        layout = result.pop('layout')
        return jsonify({
            'success': True,
            'message': '网卡映射、配对与管理口配置已保存并生效',
            **result,
            'chassis_name': layout.get('chassis_name'),
            'rows': layout['rows'],
            'ports': layout['ports'],
            'allocation_list': allocation_list,
        })
    except ValueError as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    except Exception as exc:
        logger.error(f'保存管理员网卡配置失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/layout', methods=['POST'])
def api_nics_save_layout():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        payload = request.get_json() or {}
        nic_manager.save_chassis_layout(payload)
        port_map, allocation_list = _get_port_allocations_snapshot()
        nic_data = nic_manager.get_all_ports_status(allocations_map=port_map)
        return jsonify({
            'success': True,
            'message': '仿真设备面板布局已保存并即时生效',
            'chassis_name': nic_data.get('chassis_name'),
            'rows': nic_data['rows'],
            'ports': nic_data['ports'],
            'allocation_list': allocation_list,
        })
    except ValueError as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    except Exception as exc:
        logger.error(f'保存机箱布局失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/nics/blink', methods=['POST'])
def api_nics_blink():
    username = session.get('username')
    if not username:
        return jsonify({'success': False, 'error': '用户未登录'}), 401
    if not UserManager.is_admin(username):
        return jsonify({'success': False, 'error': '需要管理员权限'}), 403
    try:
        data = request.get_json() or {}
        port = data.get('port')
        seconds = data.get('seconds', 5)
        if not port:
            return jsonify({'success': False, 'error': '请指定网口名或 PCI 地址'}), 400
        ok, message = nic_manager.blink_port_led(port, seconds=seconds)
        if ok:
            return jsonify({'success': True, 'message': message})
        return jsonify({'success': False, 'error': message}), 400
    except ValueError as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    except Exception as exc:
        logger.error(f'网口闪灯定位失败: {exc}')
        return jsonify({'success': False, 'error': str(exc)}), 500

refresh_api_doc_members()

if __name__ == '__main__':
    # 初始化
    ensure_doc_storage()
    os.makedirs(os.path.join(PCAP_PATH, 'av'), exist_ok=True)
    os.makedirs(os.path.join(PCAP_PATH, 'ips'), exist_ok=True)
    UserManager.init_database()
    import atexit

    atexit.register(process_manager.cleanup)
    if IS_LOCAL_DEPLOYMENT:
        logger.info("本地部署模式：使用本地进程替代SSH")
    else:
        logger.info("远程部署模式：使用SSH连接")
    socketio.run(app, host="0.0.0.0", port=PORT, debug=False)
