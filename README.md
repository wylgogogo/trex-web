# TRex Web

> 原作者：**wylgogogo** | 开源协议：[MIT License (Non-Commercial & Attribution)](LICENSE) — 允许学习与非商业二次开发，必须保留原作者 `wylgogogo` 标识，**禁止任何商业用途**。

TRex Web 是一个基于 **Flask + Socket.IO** 后端与 **Vue 3 + TypeScript + Tailwind CSS（16-bit Pixel Art 像素风控制台）** 前端的 Cisco TRex 可视化网络流量测试平台。

仓库已内置预构建前端产物（`frontend/dist/`）、零硬编码自适应配置（`conf/config.py`）、Docker All-in-One 容器配置与一键启动/安装脚本，支持 **Docker 一键开箱部署**（推荐）或源码 `git clone` 直接运行（无需预先安装 Node.js 或手动修改配置文件）。

---

## Docker 镜像地址

- **Docker Hub 仓库**：`https://hub.docker.com/r/wylgogogo/trex_web`
- **All-in-One 镜像地址**：`wylgogogo/trex_web:v26.12.24`

> 该镜像已完整内置 **Python 3.9 + TRex v3.06 + PCAP 样本库 + 预构建像素风前端 + 最新网站图标与多网卡识别规则**，拉取后即可直接运行。

---

## 一键部署与启动（开箱即用）

> 运行环境要求：Linux（推荐 Ubuntu / Debian / CentOS / Rocky）；源码运行需 Python 3.9+；如需操作网口 DPDK 绑定与 `iptables`，请以 `root` 权限或 Docker `--privileged` 模式运行。

### 方式一：Docker 部署（推荐，开箱即用）

#### 1. 拉取镜像并直接使用 `docker run` 启动

```bash
docker pull wylgogogo/trex_web:v26.12.24

docker run -d \
  --name trex-web \
  --restart unless-stopped \
  --privileged \
  --net=host \
  --pid=host \
  -e TREX_WEB_PORT=5050 \
  -e TREX_HOME=/app/trex \
  -e TREX_WEB_PCAP_PATH=/app/pcap_path \
  -v /dev:/dev \
  -v /sys:/sys \
  -v /lib/modules:/lib/modules:ro \
  -v trex_web_dbs:/app/dbs \
  -v trex_web_logs:/app/logs \
  -v trex_web_conf:/app/conf \
  wylgogogo/trex_web:v26.12.24
```

#### 2. 或通过本仓库的 `docker compose` / 一键脚本启动

```bash
git clone https://github.com/wylgogogo/trex-web.git
cd trex-web

# 使用 Docker Compose
docker compose up -d

# 或运行一键脚本（可通过 TREX_WEB_PORT=5051 指定端口）
bash docker-run.sh
```

> 说明：`--privileged`、`--net=host`、`--pid=host` 以及 `/dev`、`/sys`、`/lib/modules` 挂载用于容器内加载内核驱动、管理 HugePages 与绑定 DPDK 网口；`trex_web_dbs`、`trex_web_logs`、`trex_web_conf` 三个命名卷用于持久化用户数据、任务记录与网口配置。

### 方式二：源码克隆后直接前台运行

```bash
git clone https://github.com/wylgogogo/trex-web.git
cd trex-web
sudo bash start.sh
```

### 方式三：安装为 `systemd` 后台服务（开机自启）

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
  - 首次进入全新主机时，自动扫描主机物理网卡并安全排除管理口，内置 Intel I350 / 82574L / 82599ES / XL710 / X710 等多型号网卡识别，自动生成默认机箱面板视图（也可由管理员拖拽编排布局与光口/电口/双向配对、`ethtool -p` 闪灯定位）
  - 自动配置 HugePages、加载 `vfio-pci` / `uio_pci_generic`、自动写入 NetworkManager 隔离规则（`unmanaged`）并完成 10G/1G 网卡绑定；兼容容器化场景下的 L2 MAC 自动探测与 L3 路由配置生成
- **三段式网口配置工作台**
  - **TRex 网口面板**：16-bit 仿真前面板选口、悬停硬件探测、支持「释放我的网口」「清空选择」「生成配置」
  - **配置生成**：支持 L2 透明桥接、L3 自动 ARP 路由（内置常用路由预设）、L3 静态 MAC 路由、VLAN、CPU 核数与协议栈模式
  - **当前配置**：查看已选/已绑网口硬件详情、`trex_cfg.yaml` 预览、对端设备（DUT）路由配置参考及管理员全网口占用管理
- **TRex 多模式打流与实时监控**
  - 支持 **STL**（持续型、突发型与 PCAP `loop_count=0` 循环持续发流，并支持自定义源/目的 IP 段覆盖）、**ASTF**（支持自定义客户端/服务端 IP 范围、CPS 与倍率覆盖）、**REPLAY** 与 **RE2PCAP**
  - ECharts 双轴实时带宽/PPS 趋势图、L1/PPS/CPS/丢包/CPU/队列仪表卡、单口收发对比表及进程日志
  - 右上角全局悬浮像素通知（3 秒自动消失，支持点击 `×` 关闭）
- **任务中心与历史参数一键复现**
  - 左侧独立「任务中心」模块展示当前运行任务与历史任务（支持按状态、模式、用户筛选）
  - 支持进入正在运行任务的详情图表与即时停流，支持将任意历史任务的打流参数与 IP 范围一键复制带入「TRex 打流控制」发起复测
- **ASTF 流量编排与运维工具**
  - HTTP / DNS / MySQL / Redis / PostgreSQL / SMTP / FTP / SIP / POP3 / IMAP / RTSP 协议流编排与 Python 源码预览
  - 双路 PTY Web 终端、主机 `iptables` 规则管理、管理员任务监控强停、Markdown 操作文档在线编辑与发布

---

## 界面预览与功能模块说明

### 1. 系统登录
采用 16-bit 像素风登录界面与自定义 TRex 像素 Logo，支持视频背景展示、账号登录鉴权与新用户注册。

![系统登录](docs/images/01-login.png)

### 2. TRex 打流控制
顶部展示已识别成对网口的快速「一键绑定」就绪引导；下方支持 **STL / ASTF / REPLAY / RE2PCAP** 四种模式参数配置（支持自定义客户端/服务端 IP 段与循环发流），右侧实时展示 L1 发送/接收带宽、PPS、CPS、丢包率、CPU 占用与 ECharts 双轴动态趋势图。

![TRex 打流控制](docs/images/02-trex-control.png)

### 3. 任务中心
集中展示当前运行中任务与历史打流任务，支持按状态、模式、用户和关键字快速筛选，点击运行中任务可进入实时图表详情与停止任务，点击历史任务的 `[ 复制 ]` 即可将完整打流参数与 IP 段直接回填到控制页一键复测。

![任务中心](docs/images/03-tasks.png)

### 4. 网口配置 — 仿真网口面板
顶部实时检测并展示 DPDK 大页内存、`vfio-pci` / `uio_pci` 驱动与 NetworkManager 隔离状态，支持「环境自愈」；下方通过 16-bit 仿真机箱面板自动区分 **SFP+ 光口** 与 **RJ45 电口**、链路通断与占用状态，并支持管理员拖拽编排机箱布局与网卡闪灯识别。

![网口配置-仿真网口面板](docs/images/04-network-panel.png)

### 5. 网口配置 — 转发模式与一键绑定
选中成对网口后可选择 **透明/桥接（L2）**、**路由（自动 ARP）** 或 **路由（静态 MAC）** 模式，内置常用双臂路由/核心压测/VLAN Trunk 预设，并支持自定义接口 IP、网关、VLAN ID、CPU 核数（`-c`）与协议栈模式，一键生成 `trex_cfg.yaml` 并完成绑定。

![网口配置-转发模式与一键绑定](docs/images/05-network-config.png)

### 6. ASTF 协议编排
内置 HTTP、DNS、MySQL、Redis、PostgreSQL、SMTP、FTP、SIP、POP3、IMAP、RTSP 等 11 类常用协议模板，支持多业务流组合配比可视化编排、全局 IP 池与总 CPS 饼图统计，右侧同步实时生成并预览可执行 Python 模板源码。

![ASTF 协议编排](docs/images/06-astf-editor.png)

### 7. Web 终端
基于 Socket.IO 与 PTY 的双路并发 Web 终端，无需额外 SSH 客户端即可直接在浏览器中排查主机网卡、hugepages 与 TRex 进程状态。

![Web 终端](docs/images/07-terminal.png)

### 8. 使用文档
内置详尽 Markdown 使用指南，涵盖首次起流步骤、STL 速率口径区别、ASTF/RE2PCAP 编排流程及常见故障排查，并支持管理员在线编辑发布文档内容。

![使用文档](docs/images/08-docs.png)

### 9. 任务管理（管理员）
面向管理员提供全局任务视图，汇总展示所有用户的运行中任务与历史任务，支持按状态筛选与强制停止异常或占用资源的任务。

![任务管理](docs/images/09-admin-tasks.png)

### 10. 主机防火墙（管理员）
提供可视化宿主机 `iptables` 规则管理界面，支持一键套用「放行 SSH / Web / Ping」常用模板、新增与启停规则以及规则导出备份与导入恢复。

![主机防火墙](docs/images/10-iptables.png)

---

## 前端二次开发（可选）

如需修改 Vue 3 前端界面，可在开发机执行：

```bash
cd frontend
npm install
npm run build
```

构建产物会生成在 `frontend/dist/`，提交后目标机无需 Node.js 即可直接使用。

---

## 开源协议（License）

本项目依据 [LICENSE](LICENSE)（基于 **MIT License** 并附加「**保留原作者标识**」与「**禁止商业用途**」条款）发布，`Copyright (c) 2026 wylgogogo`。

- **允许**：个人学习、技术研究、内部测试及非商业性质的修改与二次开发。
- **必须**：任何二次开发、衍生项目或再分发，均须在源码、文档或界面显著位置保留原作者标识 `wylgogogo` 及原仓库地址 `https://github.com/wylgogogo/trex-web`。
- **禁止**：未经原作者 `wylgogogo` 书面授权，禁止将本项目及其二次开发成果用于任何商业用途（包括但不限于出售、商业软件集成、商业化 SaaS/托管服务等）。
