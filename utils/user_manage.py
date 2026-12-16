import os
import sqlite3
import hashlib
from utils.log import logger
from utils.func import process_manager,validate_rule_data
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, 'dbs', 'users.db')

class UserManager:
    """用户管理类"""

    @staticmethod
    def init_database():
        """初始化数据库"""
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()

            # 用户表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_admin BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP
                )
            ''')

            # TRex 任务表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS trex_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    config_file TEXT NOT NULL,
                    duration INTEGER NOT NULL,
                    multiplier REAL,
                    run_params TEXT,
                    start_time TIMESTAMP NOT NULL,
                    end_time TIMESTAMP NOT NULL,
                    status TEXT NOT NULL DEFAULT 'running',
                    pid INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (username) REFERENCES users (username)
                )
            ''')
            cursor.execute('PRAGMA table_info(trex_tasks)')
            trex_task_columns = {row[1] for row in cursor.fetchall()}
            if 'run_params' not in trex_task_columns:
                cursor.execute('ALTER TABLE trex_tasks ADD COLUMN run_params TEXT')
            if 'error_message' not in trex_task_columns:
                cursor.execute('ALTER TABLE trex_tasks ADD COLUMN error_message TEXT')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS port_allocations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    port1 TEXT NOT NULL,
                    port2 TEXT NOT NULL,
                    username TEXT NOT NULL,
                    allocated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (username) REFERENCES users (username)
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS iptables_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chain TEXT NOT NULL,
                    target TEXT NOT NULL,
                    protocol TEXT,
                    source TEXT,
                    destination TEXT,
                    port TEXT,
                    description TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    created_by TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (created_by) REFERENCES users (username)
                )
            ''')
            # 创建默认管理员
            cursor.execute('SELECT * FROM users WHERE username = ?', ('venus',))
            if not cursor.fetchone():
                password_hash = hashlib.sha256('venus'.encode()).hexdigest()
                cursor.execute(
                    'INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)',
                    ('venus', password_hash, 1)
                )
                logger.info("创建默认管理员账户 venus")

            conn.commit()

    @staticmethod
    def hash_password(password):
        """密码哈希"""
        return hashlib.sha256(password.encode()).hexdigest()

    @staticmethod
    def verify_user(username, password):
        """验证用户"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT password_hash FROM users WHERE username = ?', (username,))
            user = cursor.fetchone()

            if user and UserManager.hash_password(password) == user[0]:
                # 更新最后登录时间
                cursor.execute(
                    'UPDATE users SET last_login = ? WHERE username = ?',
                    (datetime.now(), username)
                )
                conn.commit()
                return True
            return False

    @staticmethod
    def is_admin(username):
        """检查是否为管理员"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT is_admin FROM users WHERE username = ?', (username,))
            result = cursor.fetchone()
            return result and result[0] == 1

    @staticmethod
    def create_user(username, password):
        """创建用户"""
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                password_hash = UserManager.hash_password(password)
                cursor.execute(
                    'INSERT INTO users (username, password_hash) VALUES (?, ?)',
                    (username, password_hash)
                )
                conn.commit()

                # 创建用户环境
                if process_manager.create_user_environment(username):
                    return True, "注册成功"
                else:
                    # 回滚
                    cursor.execute('DELETE FROM users WHERE username = ?', (username,))
                    conn.commit()
                    return False, "创建用户目录失败"

        except sqlite3.IntegrityError:
            return False, "用户名已存在"
        except Exception as e:
            logger.error(f"创建用户失败: {e}")
            return False, str(e)