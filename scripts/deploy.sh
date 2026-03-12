#!/bin/bash

# OpenClawDistributed 一键部署脚本
# 适用于 Ubuntu/Debian 服务器

set -e

echo "=========================================="
echo "  OpenClawDistributed 部署脚本"
echo "=========================================="

# 1. 安装 Docker
if ! command -v docker &> /dev/null; then
    echo "[1/6] 安装 Docker..."
    curl -fsSL https://get.docker.com -o get-docker.sh
    sh get-docker.sh
    rm get-docker.sh
    systemctl enable docker
    systemctl start docker
else
    echo "[1/6] Docker 已安装 ✓"
fi

# 2. 安装 Docker Compose
if ! command -v docker-compose &> /dev/null; then
    echo "[2/6] 安装 Docker Compose..."
    curl -L "https://github.com/docker/compose/releases/download/v2.24.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
else
    echo "[2/6] Docker Compose 已安装 ✓"
fi

# 3. 创建项目目录
echo "[3/6] 创建项目目录..."
mkdir -p ~/openclaw
cd ~/openclaw

# 4. 如果是首次部署，克隆项目
if [ ! -d ".git" ]; then
    echo "[4/6] 克隆项目代码..."
    echo "请提供 Git 仓库地址，或手动上传项目文件"
    echo "项目目录: ~/openclaw"
    echo ""
    echo "请将项目文件复制到 ~/openclaw 目录后，按回车继续..."
    read
else
    echo "[4/6] 项目已存在 ✓"
fi

# 5. 配置环境变量
echo "[5/6] 配置环境变量..."
if [ ! -f cloud/.env ]; then
    cp cloud/.env.example cloud/.env
    echo "已创建 cloud/.env，请编辑配置"
fi

# 显示配置说明
echo ""
echo "=========================================="
echo "  请配置以下环境变量:"
echo "=========================================="
echo ""
echo "编辑: nano ~/openclaw/cloud/.env"
echo ""
echo "必需配置:"
echo "  AGENT_API_KEY=your_secure_random_key"
echo ""
echo "可选配置 (需要 LLM 功能):"
echo "  LLM_API_KEY=sk-xxx"
echo ""
echo "可选配置 (需要 Matrix Bot):"
echo "  MATRIX_HOMESERVER=https://matrix.example.com"
echo "  MATRIX_BOT_USER=@bot:matrix.example.com"
echo "  MATRIX_BOT_PASSWORD=xxx"
echo "  MATRIX_ROOM_ID=!xxx:matrix.example.com"
echo ""
echo "=========================================="

# 6. 启动服务
echo "[6/6] 启动服务..."
cd ~/openclaw
docker-compose -f docker-compose.dev.yml up -d --build

echo ""
echo "=========================================="
echo "  部署完成!"
echo "=========================================="
echo ""
echo "服务状态:"
docker-compose -f docker-compose.dev.yml ps
echo ""
echo "访问地址:"
echo "  云端 API: http://$(curl -s ifconfig.me):8000"
echo "  本地 GUI: http://$(curl -s ifconfig.me):8080"
echo ""
echo "查看日志:"
echo "  docker-compose -f docker-compose.dev.yml logs -f"
echo ""
