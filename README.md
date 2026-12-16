# TRex Web

TRex Web 是一个基于 **Flask + Socket.IO** 后端与 **Vue 3 + TypeScript + Tailwind CSS（16-bit Pixel Art 像素风控制台）** 前端的 Cisco TRex 可视化网络流量测试平台。

支持从网口硬件识别、机箱面板仿真绑定、DPDK 环境自愈、多模式打流（STL / ASTF / REPLAY / RE2PCAP）到实时流量遥测、双 Web 终端与防火墙管理的完整闭环流程。

## 核心功能

- **一键网口绑定与 DPDK 环境自愈**
  - 自动配置 HugePages、加载 `vfio-pci` / `uio_pci_generic`、自动生成 NetworkManager 隔离规则（`unmanaged`）并同步完成 10G/1G 网卡 DPDK 绑定
  - 支持多用户网口隔离占用分配与管理员一键重置（重新绑定 DPDK 或强制恢复内核驱动）
- **三段式网口配置与仿真机箱面板**
  - **TRex 网口面板**：16-bit 仿真前面板选口、悬停硬件探测、支持「释放我的网口」「清空选择」「生成配置」
  - **配置生成**：支持 L2 透明桥接、L3 自动 ARP 路由（内置常见路由预设）、L3 静态 MAC 路由、VLAN、CPU 核数与协议栈模式选择
  - **当前配置**：展示当前网口硬件参数、生成/生效的 `trex_cfg.yaml`、对端设备（DUT）路由配置参考及管理员全网口占用总表
  - **管理员布局编排**：支持一键识别测试网卡、拖拽摆放槽位顺序、区分光口/电口、自动配对与 `ethtool -p` 物理网口闪灯定位
- **TRex 多模式打流与实时监控**
  - 支持 **STL**（支持持续型、突发型与 PCAP `loop_count=0` 循环持续发流）、**ASTF**、**REPLAY** 与 **RE2PCAP**
  - 实时 ECharts 双轴带宽/PPS 趋势图、L1/PPS/CPS/丢包/CPU/队列仪表卡、单口收发对比表及进程日志查看
  - 右上角全局悬浮像素通知（3 秒自动消失，支持手动关闭）
- **ASTF 流量编排器**
  - 支持 HTTP / DNS / MySQL / Redis / PostgreSQL / SMTP / FTP / SIP / POP3 / IMAP / RTSP 等协议流可视化编排、权重饼图与 Python 源码实时预览
- **运维与安全工具**
  - 双路 PTY Web 终端（WebSocket）、主机 `iptables` 防火墙规则管理、管理员全局任务监控与强停、Markdown 操作文档在线编辑与发布

## 页面路由

- `/login` / `/register`：登录 / 注册（内置 H.264 动态背景视频）
- `/trex`：TRex 打流控制与实时流量监控
- `/network_ports`：网口配置（TRex 网口面板 / 配置生成 / 当前配置 + 管理员机箱布局编辑）
- `/trex/astf-editor`：ASTF 可视化流量编排器
- `/terminal`：双路 Web 终端
- `/trex/docs`：系统使用文档（支持管理员编辑与图片上传）
- `/trex/admin`：管理员任务管理
- `/iptables`：主机防火墙管理
- `/change_password`：修改密码

## 目录结构

```text
trex-web/
├── app.py                     Flask + Socket.IO 主入口与路由
├── requirements.txt           Python 基础依赖
├── trex_web.service           systemd 服务配置示例
├── conf/
│   ├── config.example.py      运行时配置模板（部署时复制为 conf/config.py）
│   └── network_config.json    仿真机箱前面板布局配置
├── utils/
│   ├── nic_manager.py         网卡识别、DPDK 绑定、HugePages/NM 环境自愈
│   ├── trex_cfg_builder.py    L2/L3 trex_cfg.yaml 构建与 DUT 路由推导
│   ├── trex_manage.py         TRex 任务生命周期管理与 ASTF/STL 模板处理
│   ├── stl_runtime_runner.py  STL 运行器与实时遥测采集
│   ├── user_manage.py         用户与管理员权限管理（SQLite）
│   ├── iptable_manage.py      iptables 规则管理
│   ├── func.py / scan_network.py / tools.py / log.py
├── frontend/                  Vue 3 + Vite + Tailwind CSS 前端源码
│   ├── package.json
│   └── src/
│       ├── components/        PixelBar / PixelLoader / PixelToastContainer
│       ├── composables/       useToast 全局悬浮通知
│       ├── layouts/           MainLayout 固定侧栏与顶部 HUD
│       ├── views/             各业务页面视图
│       └── styles/            全局 Pixel Art 样式系统
├── trex_cfg/                  TRex 回放与路由参考模板
├── docs/                      Markdown 使用文档
└── static/                    静态资源（端口示意图、登录背景视频等）
```

## 快速部署

1. **准备后端配置与 Python 环境**：

   ```bash
   cp conf/config.example.py conf/config.py
   # 按实际环境编辑 conf/config.py 中的 HOST、USERNAME、PASSWORD、KEYS 与 PCAP_PATH
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   pip install flask flask-socketio eventlet pyyaml pyroute2
   ```

2. **构建前端产物**：

   ```bash
   cd frontend
   npm install
   npm run build
   cd ..
   ```

3. **启动服务**：

   ```bash
   python3 app.py
   ```

   或配置 `trex_web.service` 通过 `systemd` 启动并访问 `http://<服务器IP>:5050`。
