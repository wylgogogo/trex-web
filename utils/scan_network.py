#!/usr/bin/env python3
"""
Ubuntu网线连接检测工具
检测哪些物理网口插了网线
"""

import os
import subprocess
import json
from pathlib import Path

class EthernetDetector:
    def __init__(self):
        self.interfaces = {}
    
    def get_network_interfaces(self):
        """获取所有网络接口"""
        try:
            # 使用ip命令获取网络接口信息
            result = subprocess.run(['ip', '-j', 'link'], 
                                  capture_output=True, text=True, check=True)
            interfaces = json.loads(result.stdout)
            
            ethernet_interfaces = []
            for iface in interfaces:
                # 过滤出以太网接口（通常以eth、eno、enp、ens开头）
                ifname = iface['ifname']
                if (ifname.startswith(('eth', 'eno', 'enp', 'ens')) and 
                    'loopback' not in iface.get('flags', [])):
                    ethernet_interfaces.append(iface)
            
            return ethernet_interfaces
        except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
            print(f"获取网络接口失败: {e}")
            return []
    
    def check_cable_connection(self, interface_name):
        """检查指定接口是否插了网线"""
        try:
            # 方法1: 检查carrier状态 (最直接的方法)
            carrier_path = f"/sys/class/net/{interface_name}/carrier"
            if os.path.exists(carrier_path):
                with open(carrier_path, 'r') as f:
                    carrier = f.read().strip()
                    if carrier == '1':
                        return True, "已连接网线"
            
            # 方法2: 检查operstate状态
            operstate_path = f"/sys/class/net/{interface_name}/operstate"
            if os.path.exists(operstate_path):
                with open(operstate_path, 'r') as f:
                    operstate = f.read().strip()
                    if operstate == 'up':
                        return True, "接口已启用且连接"
                    elif operstate == 'down':
                        return False, "接口未连接或已禁用"
            
            return False, "无法检测连接状态"
            
        except Exception as e:
            return False, f"检测失败: {e}"
    
    def get_interface_speed(self, interface_name):
        """获取接口速度"""
        try:
            speed_path = f"/sys/class/net/{interface_name}/speed"
            if os.path.exists(speed_path):
                with open(speed_path, 'r') as f:
                    speed = f.read().strip()
                    if speed != '-1':
                        return f"{speed} Mbps"
            return "未知"
        except:
            return "未知"
    
    def get_interface_duplex(self, interface_name):
        """获取接口双工模式"""
        try:
            duplex_path = f"/sys/class/net/{interface_name}/duplex"
            if os.path.exists(duplex_path):
                with open(duplex_path, 'r') as f:
                    duplex = f.read().strip()
                    return duplex
            return "未知"
        except:
            return "未知"
    
    def get_mac_address(self, interface_name):
        """获取MAC地址"""
        try:
            address_path = f"/sys/class/net/{interface_name}/address"
            if os.path.exists(address_path):
                with open(address_path, 'r') as f:
                    return f.read().strip()
            return "未知"
        except:
            return "未知"
    
    def check_ethtool_info(self, interface_name):
        """使用ethtool获取更详细的连接信息"""
        try:
            result = subprocess.run(['ethtool', interface_name], 
                                  capture_output=True, text=True)
            if result.returncode == 0:
                output = result.stdout
                link_detected = "Link detected: yes" in output
                speed_info = ""
                duplex_info = ""
                
                for line in output.split('\n'):
                    if 'Speed:' in line:
                        speed_info = line.strip()
                    elif 'Duplex:' in line:
                        duplex_info = line.strip()
                
                return link_detected, speed_info, duplex_info
            return False, "", ""
        except FileNotFoundError:
            return None, "ethtool未安装", ""
        except Exception as e:
            return None, f"ethtool错误: {e}", ""
    
    def scan_ethernet_connections(self):
        """扫描所有以太网连接"""
        print("=" * 60)
        print("Ubuntu 网线连接检测工具")
        print("=" * 60)
        
        interfaces = self.get_network_interfaces()
        if not interfaces:
            print("未找到以太网接口")
            return
        
        connected_count = 0
        total_count = len(interfaces)
        
        for iface in interfaces:
            interface_name = iface['ifname']
            print(f"\n接口: {interface_name}")
            print("-" * 40)
            
            # 获取基本信息
            mac = self.get_mac_address(interface_name)
            print(f"MAC地址: {mac}")
            
            # 检查连接状态
            is_connected, status = self.check_cable_connection(interface_name)
            print(f"连接状态: {status}")
            
            if is_connected:
                connected_count += 1
                print("网线已连接")
                
                # 获取详细信息
                speed = self.get_interface_speed(interface_name)
                duplex = self.get_interface_duplex(interface_name)
                print(f"链路速度: {speed}")
                print(f"双工模式: {duplex}")
                
                # 使用ethtool获取更多信息
                link_detected, speed_info, duplex_info = self.check_ethtool_info(interface_name)
                if link_detected is not None:
                    if speed_info:
                        print(f"详细速度: {speed_info}")
                    if duplex_info:
                        print(f"详细双工: {duplex_info}")
            else:
                print("❌ 未连接网线")
        
        print("\n" + "=" * 60)
        print(f"扫描完成: {connected_count}/{total_count} 个接口已连接网线")
        print("=" * 60)
    
    def monitor_connections(self, interval=5):
        """持续监控网线连接状态"""
        import time
        
        print(f"开始监控网线连接状态 (每{interval}秒检查一次, Ctrl+C退出)")
        
        try:
            while True:
                os.system('clear')  # 清屏
                self.scan_ethernet_connections()
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\n监控已停止")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Ubuntu网线连接检测工具')
    parser.add_argument('-m', '--monitor', action='store_true', 
                       help='持续监控模式')
    parser.add_argument('-i', '--interval', type=int, default=5,
                       help='监控间隔时间(秒), 默认5秒')
    
    args = parser.parse_args()
    
    detector = EthernetDetector()
    
    if args.monitor:
        detector.monitor_connections(args.interval)
    else:
        detector.scan_ethernet_connections()

if __name__ == "__main__":
    # 检查是否有root权限（某些功能可能需要）
    if os.geteuid() != 0:
        print("提示: 某些功能可能需要root权限才能正常工作")
        print("建议使用: sudo python3 此脚本")
        print()
    
    main()
