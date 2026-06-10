#!/bin/bash
# pstocks Docker 部署脚本
set -e

echo "🐳 pstocks — Docker 部署"
echo "========================="
echo ""

# Check docker
if ! command -v docker &> /dev/null; then
    echo "❌ 请先安装 Docker: https://docs.docker.com/engine/install/"
    exit 1
fi

# Check docker compose (v2)
if docker compose version &> /dev/null; then
    COMPOSE="docker compose"
elif command -v docker-compose &> /dev/null; then
    COMPOSE="docker-compose"
else
    echo "❌ 请安装 Docker Compose"
    exit 1
fi

echo "📦 构建镜像..."
$COMPOSE build

echo ""
echo "🚀 启动服务..."
$COMPOSE up -d

echo ""
echo "✅ 部署完成！"
echo ""
echo "   访问地址: http://localhost:5000"
echo ""
echo "   常用命令:"
echo "     查看日志:  $COMPOSE logs -f"
echo "     停止服务:  $COMPOSE down"
echo "     重启服务:  $COMPOSE restart"
echo "     查看状态:  $COMPOSE ps"
