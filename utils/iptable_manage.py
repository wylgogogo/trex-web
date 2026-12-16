import os
import sqlite3
import hashlib
from utils.log import logger
from utils.func import process_manager,validate_rule_data
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, 'dbs', 'users.db')

class IptablesManager:
    """iptables 规则管理器"""

    @staticmethod
    def get_all_rules():
        """获取所有规则"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, chain, target, protocol, source, destination, 
                       port, description, is_active, created_by, created_at
                FROM iptables_rules ORDER BY created_at DESC
            ''')
            rows = cursor.fetchall()
            columns = [description[0] for description in cursor.description]
            return [dict(zip(columns, row)) for row in rows]

    @staticmethod
    def add_rule(rule_data, username):
        """添加规则"""
        try:
            # 构建iptables命令
            cmd = IptablesManager.build_iptables_command(rule_data)

            # 执行iptables命令
            result = process_manager.execute_command(cmd)
            if not result['success']:
                return False, f"iptables命令执行失败: {result['stderr']}"

            # 保存到数据库
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO iptables_rules 
                    (chain, target, protocol, source, destination, port, description, created_by)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    rule_data['chain'], rule_data['target'], rule_data.get('protocol'),
                    rule_data.get('source'), rule_data.get('destination'),
                    rule_data.get('port'), rule_data.get('description'), username
                ))
                conn.commit()

            logger.info(f"iptables规则添加成功: {cmd}")
            return True, "规则添加成功"

        except Exception as e:
            logger.error(f"添加iptables规则失败: {e}")
            return False, str(e)

    @staticmethod
    def update_rule(rule_id, rule_data, username):
        """更新规则"""
        try:
            # 先删除旧规则
            old_rule = IptablesManager.get_rule_by_id(rule_id)
            if old_rule and old_rule['is_active']:
                delete_cmd = IptablesManager.build_delete_command(old_rule)
                process_manager.execute_command(delete_cmd)

            # 添加新规则
            if rule_data.get('is_active', True):
                cmd = IptablesManager.build_iptables_command(rule_data)
                result = process_manager.execute_command(cmd)
                if not result['success']:
                    return False, f"iptables命令执行失败: {result['stderr']}"

            # 更新数据库
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE iptables_rules 
                    SET chain=?, target=?, protocol=?, source=?, destination=?, 
                        port=?, description=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                ''', (
                    rule_data['chain'], rule_data['target'], rule_data.get('protocol'),
                    rule_data.get('source'), rule_data.get('destination'),
                    rule_data.get('port'), rule_data.get('description'), rule_id
                ))
                conn.commit()

            return True, "规则更新成功"

        except Exception as e:
            logger.error(f"更新iptables规则失败: {e}")
            return False, str(e)

    @staticmethod
    def delete_rule(rule_id):
        """删除规则"""
        try:
            rule = IptablesManager.get_rule_by_id(rule_id)
            if not rule:
                return False, "规则不存在"

            # 从iptables中删除
            if rule['is_active']:
                delete_cmd = IptablesManager.build_delete_command(rule)
                result = process_manager.execute_command(delete_cmd)
                if not result['success']:
                    logger.warning(f"删除iptables规则失败: {result['stderr']}")

            # 从数据库删除
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM iptables_rules WHERE id = ?', (rule_id,))
                conn.commit()

            return True, "规则删除成功"

        except Exception as e:
            logger.error(f"删除iptables规则失败: {e}")
            return False, str(e)

    @staticmethod
    def toggle_rule(rule_id, enable):
        """启用/禁用规则"""
        try:
            rule = IptablesManager.get_rule_by_id(rule_id)
            if not rule:
                return False, "规则不存在"

            if enable:
                # 启用规则
                cmd = IptablesManager.build_iptables_command(rule)
                result = process_manager.execute_command(cmd)
                if not result['success']:
                    return False, f"启用规则失败: {result['stderr']}"
            else:
                # 禁用规则
                delete_cmd = IptablesManager.build_delete_command(rule)
                result = process_manager.execute_command(delete_cmd)
                if not result['success']:
                    return False, f"禁用规则失败: {result['stderr']}"

            # 更新数据库状态
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE iptables_rules SET is_active = ? WHERE id = ?',
                    (enable, rule_id)
                )
                conn.commit()

            return True, f"规则已{'启用' if enable else '禁用'}"

        except Exception as e:
            logger.error(f"切换规则状态失败: {e}")
            return False, str(e)

    @staticmethod
    def get_rule_by_id(rule_id):
        """根据ID获取规则"""
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM iptables_rules WHERE id = ?', (rule_id,))
            row = cursor.fetchone()
            if row:
                columns = [description[0] for description in cursor.description]
                return dict(zip(columns, row))
            return None

    @staticmethod
    def build_iptables_command(rule_data):
        """构建iptables命令"""
        cmd = f"iptables -A {rule_data['chain']}"

        if rule_data.get('protocol'):
            cmd += f" -p {rule_data['protocol']}"

        if rule_data.get('source') and rule_data['source'] != 'any':
            cmd += f" -s {rule_data['source']}"

        if rule_data.get('destination') and rule_data['destination'] != 'any':
            cmd += f" -d {rule_data['destination']}"

        if rule_data.get('port') and rule_data.get('protocol') in ['tcp', 'udp']:
            cmd += f" --dport {rule_data['port']}"

        cmd += f" -j {rule_data['target']}"

        return cmd

    @staticmethod
    def build_delete_command(rule):
        """构建删除命令"""
        cmd = f"iptables -D {rule['chain']}"

        if rule.get('protocol'):
            cmd += f" -p {rule['protocol']}"

        if rule.get('source') and rule['source'] != 'any':
            cmd += f" -s {rule['source']}"

        if rule.get('destination') and rule['destination'] != 'any':
            cmd += f" -d {rule['destination']}"

        if rule.get('port') and rule.get('protocol') in ['tcp', 'udp']:
            cmd += f" --dport {rule['port']}"

        cmd += f" -j {rule['target']}"

        return cmd

    @staticmethod
    def apply_template(template_name, username):
        """应用预设模板"""
        templates = {
            'ssh_allow': {
                'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'tcp',
                'port': '22', 'description': 'Allow SSH access'
            },
            'web_allow': [
                {'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'tcp',
                 'port': '80', 'description': 'Allow HTTP'},
                {'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'tcp',
                 'port': '443', 'description': 'Allow HTTPS'}
            ],
            'ping_allow': {
                'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'icmp',
                'description': 'Allow PING'
            },
            'ftp_allow': {
                'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'tcp',
                'port': '21', 'description': 'Allow FTP'
            },
            'dns_allow': {
                'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'udp',
                'port': '53', 'description': 'Allow DNS'
            },
            'mysql_allow': {
                'chain': 'INPUT', 'target': 'ACCEPT', 'protocol': 'tcp',
                'port': '3306', 'description': 'Allow MySQL'
            }
        }

        if template_name not in templates:
            return False, "未知模板"

        try:
            template = templates[template_name]
            if isinstance(template, list):
                for rule in template:
                    success, message = IptablesManager.add_rule(rule, username)
                    if not success:
                        return False, message
            else:
                success, message = IptablesManager.add_rule(template, username)
                if not success:
                    return False, message

            return True, "模板应用成功"

        except Exception as e:
            return False, str(e)