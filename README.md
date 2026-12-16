# TRex Web

TRex Web 是一个基于 **Flask + Socket.IO** 后端与 **Vue 3 + TypeScript + Tailwind CSS（16-bit Pixel Art 像素风控制台）** 前端的 Cisco TRex 可视化网络流量测试平台。

仓库已内置预构建前端产物（`frontend/dist/`）、零硬编码自适应配置（`conf/config.py`）与一键启动/安装脚本，在全新 Linux 主机上只需 `git clone` 即可直接运行（无需预先安装 Node.js 或手动修改配置文件）。

---

## 一键部署与启动（开箱即用）

> 运行环境要求：Linux（推荐 Ubuntu / Debian / CentOS / Rocky）、Python 3.9+；如需操作网口 DPDK 绑定与 `iptables`，请以 `root` 权限运行。

### 方式一：克隆后直接前台运行

```bash
git clone https://github.com/wylgogogo/trex-web.git
cd trex-web
sudo bash start.sh
```

### 方式二：安装为 `systemd` 后台服务（开机自启）

```bash
git clone https://github.com/wylgogogo/trex-web.git
cd trex-web
sudo bash install.sh
```

启动后浏览器访问：

- **访问地址**：`http://<服务器IP>:5050`
- **默认管理员账号**：`venus` / `venus`（首次启动自动初始化 SQLite 数据库与随机 Session 密钥）

---

## 环境变量说明（全部可选，开箱均有默认值）

| 变量名 | 说明 | 默认值 |
| --- | --- | --- |
| `TREX_WEB_PORT` | Web 服务监听端口 | `5050` |
| `TREX_HOME` | TRex 安装目录（含 `t-rex-64`），留空则自动搜索 `/home/tmp/trex`、`/opt/trex*`、`/usr/local/trex*` 等常见路径 | 自动识别 |
| `TREX_WEB_PCAP_PATH` | 回放模式（`REPLAY`）读取 `av/`、`ips/` 样本的根目录 | `./pcap_path` |
| `TREX_WEB_MGMT_IFACES` | 额外受保护的管理网口（逗号分隔，除默认路由与当前 SSH 口外额外排除） | 自动识别默认路由口 |
| `TREX_WEB_MGMT_PCIS` | 额外受保护的管理口 PCI 地址（逗号分隔） | 自动识别 |

如需持久化自定义覆盖，可参考 `conf/config.example.py` 新建 `conf/config_local.py`（已被 `.gitignore` 忽略）。

---

## 核心功能

- **一键网口绑定与 DPDK 环境自愈**
  - 首次进入全新主机时，自动扫描主机物理网卡并安全排除管理口，自动生成默认机箱面板视图（也可由管理员拖拽编排布局与光口/电口/双向配对、`ethtool -p` 闪灯定位）
  - 自动配置 HugePages、加载 `vfio-pci` / `uio_pci_generic`、自动写入 NetworkManager 隔离规则（`unmanaged`）并完成 10G/1G 网卡绑定
- **三段式网口配置工作台**
  - **TRex 网口面板**：16-bit 仿真前面板选口、悬停硬件探测、支持「释放我的网口」「清空选择」「生成配置」
  - **配置生成**：支持 L2 透明桥接、L3 自动 ARP 路由（内置常用路由预设）、L3 静态 MAC 路由、VLAN、CPU 核数与协议栈模式
  - **当前配置**：查看已选/已绑网口硬件详情、`trex_cfg.yaml` 预览、对端设备（DUT）路由配置参考及管理员全网口占用管理
- **TRex 多模式打流与实时监控**
  - 支持 **STL**（持续型、突发型与 PCAP `loop_count=0` 循环持续发流）、**ASTF**、**REPLAY** 与 **RE2PCAP**
  - ECharts 双轴实时带宽/PPS 趋势图、L1/PPS/CPS/丢包/CPU/队列仪表卡、单口收发对比表及进程日志
  - 右上角全局悬浮像素通知（3 秒自动消失，支持点击 `×` 关闭）
- **ASTF 流量编排与运维工具**
  - HTTP / DNS / MySQL / Redis / PostgreSQL / SMTP / FTP / SIP / POP3 / IMAP / RTSP 协议流编排与 Python 源码预览
  - 双路 PTY Web 终端、主机 `iptables` 规则管理、管理员任务监控强停、Markdown 操作文档在线编辑与发布

---

## 前端二次开发（可选）

如需修改 Vue 3 前端界面，可在开发机执行：

```bash
cd frontend
npm install
npm run build
```

构建产物会生成在 `frontend/dist/`，提交后目标机无需 Node.js 即可直接使用。
