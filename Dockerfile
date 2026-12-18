FROM ubuntu:24.04

LABEL org.opencontainers.image.title="trex-web" \
      org.opencontainers.image.description="TRex Web All-in-One (Vue3 Pixel UI + Python 3.9 + TRex v3.06 + PCAP Samples)" \
      org.opencontainers.image.version="1.0"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    TREX_WEB_PORT=5050 \
    TREX_HOME=/app/trex \
    TREX_WEB_PCAP_PATH=/app/pcap_path \
    PYTHON3=/app/venv/bin/python \
    TZ=Asia/Shanghai \
    PATH="/app/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

# 1. 配置国内 HTTP 镜像先安装 ca-certificates 与 DPDK / TRex 运行依赖
RUN rm -f /etc/apt/sources.list.d/ubuntu.sources \
    && printf "deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ noble main restricted universe multiverse\n\
deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ noble-updates main restricted universe multiverse\n\
deb http://mirrors.tuna.tsinghua.edu.cn/ubuntu/ noble-security main restricted universe multiverse\n" > /etc/apt/sources.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        bash \
        iproute2 \
        ethtool \
        pciutils \
        iptables \
        kmod \
        procps \
        util-linux \
        net-tools \
        iputils-ping \
        libarchive13t64 \
        libnuma1 \
        libpcap0.8t64 \
        libstdc++6 \
        zlib1g \
        libxml2 \
        libicu74 \
        tzdata \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo "Asia/Shanghai" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

# 2. 安装 Python 3.9（TRex v3.06 控制面内置 scapy-2.4.3 必需）
RUN apt-get update \
    && apt-get install -y --no-install-recommends software-properties-common gnupg \
    && add-apt-repository -y ppa:deadsnakes/ppa \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        python3.9 \
        python3.9-venv \
        python3.9-distutils \
    && ln -sf /usr/bin/python3.9 /usr/local/bin/python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 3. 创建 Python 3.9 虚拟环境并安装 Web 依赖
COPY requirements.txt /app/requirements.txt
RUN python3.9 -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r /app/requirements.txt

# 4. 内置 TRex v3.06 运行包
COPY trex /app/trex
RUN mkdir -p /app/trex/astf/customize \
    && chmod +x /app/trex/t-rex-64 /app/trex/_t-rex-64 /app/trex/_t-rex-64-o \
                /app/trex/dpdk_setup_ports.py /app/trex/dpdk_nic_bind.py /app/trex/find_python.sh || true

# 5. 内置完整 PCAP 样本库（av / ips / test）
COPY pcap_path /app/pcap_path

# 6. 内置完整 Web 后端、配置文件及预构建 Vue 3 像素风前端
COPY frontend/dist /app/frontend/dist
COPY static /app/static
COPY templates /app/templates
COPY docs /app/docs
COPY trex_cfg /app/trex_cfg
COPY conf/config.py conf/config.example.py /app/conf/
COPY utils /app/utils
COPY app.py README.md start.sh install.sh docker-entrypoint.sh /app/

RUN sed -i 's/\r$//' /app/*.sh \
    && chmod +x /app/docker-entrypoint.sh /app/start.sh /app/install.sh \
    && mkdir -p /app/dbs /app/logs /app/pcap_path/av /app/pcap_path/ips

EXPOSE 5050

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${TREX_WEB_PORT:-5050}/api/auth/videos >/dev/null || exit 1

ENTRYPOINT ["/app/docker-entrypoint.sh"]
