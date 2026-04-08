#!/bin/bash
#
# 飞书任务管理系统 - 一键部署脚本（宝塔面板 + systemd）
#
# 用法：
#   1. 上传项目到 /www/wwwroot/feishu/
#   2. 修改下方 CONFIG 区域四个参数
#   3. 服务器执行: bash /www/wwwroot/feishu/deploy.sh
#
# ================================================================
# CONFIG - 部署前必须修改这四个参数
# ================================================================
APP_ID="cli_xxxxxxxxxxxxxx"                     # 飞书应用 App ID
APP_SECRET="xxxxxxxxxxxxxxxxxxxxxxxx"            # 飞书应用 App Secret
VERIFICATION_TOKEN="xxxxxxxxxxxxxxxx"             # 飞书事件订阅 Verification Token
DOMAIN="https://feishu.yourdomain.com"          # 你的访问地址（带 https://）

DB_NAME="feishu_card"
DB_USER="feishu"
DB_PASS="your_db_password_here"

PROJECT_DIR="/www/wwwroot/feishu"
# ================================================================

set -e

echo "=========================================="
echo "  飞书任务管理系统 - 一键部署脚本"
echo "=========================================="
echo ""

# 颜色
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

ok()   { echo -e "  ${GREEN}✅${NC} $1"; }
skip() { echo -e "  ${YELLOW}⏭️${NC} $1"; }
fail() { echo -e "  ${RED}❌${NC} $1"; }

# ================================================================
# 0. 检查 root 权限
# ================================================================
echo "[检查] root 权限..."
if [ "$EUID" -ne 0 ]; then
    echo "[错误] 请用 root 执行: sudo bash $0"
    exit 1
fi
ok "root 权限确认"

# ================================================================
# 0. 检查项目目录
# ================================================================
echo "[检查] 项目目录..."
if [ ! -f "$PROJECT_DIR/app.py" ]; then
    echo "[错误] 找不到 app.py，请确认项目已上传到 $PROJECT_DIR"
    exit 1
fi
ok "项目目录正常: $PROJECT_DIR"

# ================================================================
# 1. 安装 / 检测 Python3
# ================================================================
echo ""
echo "[1/7] Python3 环境..."
if command -v python3 &>/dev/null; then
    PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
    ok "Python3 已安装: $PYTHON_VERSION"
else
    echo "  安装 Python3..."
    apt-get update -qq
    apt-get install -y python3 python3-pip > /dev/null 2>&1
    ok "Python3 安装完成"
fi

# ================================================================
# 2. 安装 / 检测 Python 依赖
# ================================================================
echo ""
echo "[2/7] Python 依赖包..."
MISSING_DEPS=""
for pkg in Flask requests pymysql schedule pycryptodome; do
    if python3 -c "import $pkg" 2>/dev/null; then
        ok "$pkg 已安装"
    else
        MISSING_DEPS="$MISSING_DEPS $pkg"
    fi
done

if [ -n "$MISSING_DEPS" ]; then
    echo "  安装缺失的依赖包: $MISSING_DEPS"
    pip3 install --quiet $MISSING_DEPS
    ok "依赖安装完成"
else
    skip "所有依赖已满足，跳过安装"
fi

# ================================================================
# 3. 创建 / 检测数据库
# ================================================================
echo ""
echo "[3/7] 数据库..."
if ! command -v mysql &>/dev/null; then
    echo "[错误] MySQL 未安装，请在宝塔面板安装 MySQL 后重试"
    exit 1
fi
ok "MySQL 已安装"

# 导入表结构（使用 config.json 中的账号）
echo "  导入数据表结构（用户已在宝塔创建）..."
mysql ${DB_USER} -p"${DB_PASS}" ${DB_NAME} < ${PROJECT_DIR}/database_schema.sql 2>/dev/null && {
    ok "表结构导入成功"
} || {
    # 尝试无密码或 root
    mysql -u root --skip-password ${DB_NAME} < ${PROJECT_DIR}/database_schema.sql 2>/dev/null && {
        ok "表结构导入成功（root无密码）"
    } || {
        mysql -u root -p"${DB_PASS}" ${DB_NAME} < ${PROJECT_DIR}/database_schema.sql 2>/dev/null && {
            ok "表结构导入成功（root密码）"
        } || {
            skip "自动导入失败，请在 phpMyAdmin 手动导入 database_schema.sql"
        }
    }
}

# 测试数据库连接
echo "  测试数据库连接..."
mysql ${DB_USER} -p"${DB_PASS}" -e "SELECT 1;" ${DB_NAME} > /dev/null 2>&1 && ok "数据库连接成功" || fail "数据库连接失败，请检查 config.json 中的 db_user / db_password / db_name"

# ================================================================
# 4. 写入 config.json
# ================================================================
echo ""
echo "[4/7] 配置文件..."
if [ -s "$PROJECT_DIR/config.json" ] && grep -q "app_id" "$PROJECT_DIR/config.json" 2>/dev/null; then
    skip "config.json 已存在且有内容，跳过写入"
    echo "      如需重新配置请先删除: rm $PROJECT_DIR/config.json"
else
    echo "  写入 config.json..."
    cat > ${PROJECT_DIR}/config.json << EOF
{
    "app_id": "${APP_ID}",
    "app_secret": "${APP_SECRET}",
    "verification_token": "${VERIFICATION_TOKEN}",
    "encrypt_key": "",
    "domain": "${DOMAIN}",
    "db_host": "localhost",
    "db_port": 3306,
    "db_user": "${DB_USER}",
    "db_password": "${DB_PASS}",
    "db_name": "${DB_NAME}"
}
EOF
    ok "config.json 写入完成"
fi

# ================================================================
# 5. 配置 systemd 服务
# ================================================================
echo ""
echo "[5/7] systemd 服务..."
if systemctl is-active --quiet feishu-card 2>/dev/null; then
    skip "feishu-card 服务已在运行，先停止..."
    systemctl stop feishu-card 2>/dev/null || true
fi

echo "  写入服务文件..."
cat > /etc/systemd/system/feishu-card.service << EOF
[Unit]
Description=Feishu Card Task Management Service
After=network.target mysql.service
Wants=mysql.service

[Service]
Type=simple
WorkingDirectory=${PROJECT_DIR}
ExecStart=/usr/bin/python3 ${PROJECT_DIR}/app.py
Restart=always
RestartSec=5
User=root
StandardOutput=append:${PROJECT_DIR}/app.log
StandardError=append:${PROJECT_DIR}/app.error.log

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable feishu-card
systemctl start feishu-card
sleep 2

if systemctl is-active --quiet feishu-card; then
    ok "feishu-card 服务启动成功"
else
    echo "  ⚠️  服务启动异常，查看原因:"
    systemctl status feishu-card --no-pager | tail -8
fi

# ================================================================
# 6. 配置 Nginx + SSL
# ================================================================
echo ""
echo "[6/7] Nginx + SSL..."

DOMAIN_HOST=$(echo $DOMAIN | sed 's|https://||' | sed 's|http://||' | cut -d'/' -f1)

# 检测 Nginx
if ! command -v nginx &>/dev/null; then
    echo "[错误] Nginx 未安装，请在宝塔面板安装 Nginx 后重试"
    exit 1
fi
ok "Nginx 已安装"

# 检测 SSL 证书是否已存在
CERT_DIR="/etc/letsencrypt/live/${DOMAIN_HOST}"
if [ -d "$CERT_DIR" ]; then
    skip "SSL 证书已存在，跳过申请"
else
    echo "  申请 Let's Encrypt 证书..."
    apt-get install -y -qq certbot python3-certbot-nginx > /dev/null 2>&1
    certbot --nginx -d ${DOMAIN_HOST} --non-interactive --agree-tos -m admin@${DOMAIN_HOST} --redirect > /dev/null 2>&1 || {
        echo "  ⚠️  证书申请失败，请手动在宝塔申请 SSL 证书"
    }
fi

# 写入 Nginx 配置（如果不存在或被删除）
NGINX_CONF="/etc/nginx/sites-available/feishu"
if [ -f "$NGINX_CONF" ]; then
    skip "Nginx 配置已存在，跳过写入"
else
    echo "  写入 Nginx 配置..."
    cat > ${NGINX_CONF} << EOF
server {
    listen 80;
    server_name ${DOMAIN_HOST};
    return 301 https://\$server_name\$request_uri;
}

server {
    listen 443 ssl http2;
    server_name ${DOMAIN_HOST};

    ssl_certificate /etc/letsencrypt/live/${DOMAIN_HOST}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN_HOST}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    access_log /var/log/nginx/feishu_access.log;
    error_log /var/log/nginx/feishu_error.log;
}
EOF
    ln -sf ${NGINX_CONF} /etc/nginx/sites-enabled/feishu
fi

nginx -t && systemctl reload nginx
ok "Nginx 配置完成"

# ================================================================
# 7. 开放防火墙
# ================================================================
echo ""
echo "[7/7] 防火墙..."
for PORT in 22 80 443; do
    if ufw status 2>/dev/null | grep -q "^Status: active"; then
        ufw allow ${PORT}/tcp > /dev/null 2>&1 && ok "ufw 开放 ${PORT}/tcp" || skip "ufw ${PORT} 已开放"
    else
        skip "ufw 未启用，跳过"
        break
    fi
done
ok "防火墙检查完成"

# ================================================================
# 8. 最终验证
# ================================================================
echo ""
echo "=========================================="
echo "  验证结果"
echo "=========================================="

check_item() {
    if $1; then
        ok "$2"
    else
        fail "$2"
    fi
}

check_item "systemctl is-active --quiet feishu-card" "feishu-card 服务"
check_item "ss -tlnp | grep -q 5000"                 "5000 端口监听中"
check_item "systemctl is-active --quiet nginx"       "Nginx 服务"
check_item "systemctl is-active --quiet mysql"       "MySQL 服务" || skip "MySQL 服务"

HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5000/ 2>/dev/null || echo "000")
if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "302" ]; then
    ok "Flask 应用响应正常 (HTTP $HTTP_CODE)"
else
    fail "Flask 应用未正常响应 (HTTP $HTTP_CODE)"
fi

echo ""
echo "=========================================="
echo "  部署完成！"
echo "=========================================="
echo ""
echo "  访问地址:  $DOMAIN"
echo "  管理页面:  $DOMAIN/admin"
echo ""
echo "  常用命令:"
echo "    重启服务:   systemctl restart feishu-card"
echo "    查看日志:   journalctl -u feishu-card -f"
echo "    查看应用日志: tail -f $PROJECT_DIR/app.log"
echo "    停止服务:   systemctl stop feishu-card"
echo ""
echo "  后续步骤:"
echo "    1. 确认云服务器安全组开放了 80 和 443 端口"
echo "    2. 飞书开放平台配置事件订阅:"
echo "       $DOMAIN/webhook/feishu"
echo "    3. 飞书开放平台配置重定向 URL:"
echo "       $DOMAIN/oauth/callback"
echo "    4. 登录后设置管理员（SQL）:"
echo "       UPDATE users SET admin=1 WHERE id=1;"
echo ""
