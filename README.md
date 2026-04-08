# 飞书任务管理系统

基于飞书开放平台的企业任务管理机器人，支持卡片消息推送、任务指派、点击回调、统一登录等功能。

---

## 功能特性

- 📋 **任务管理** - 创建、派发、延期、完成任务
- 🤖 **机器人交互** - 卡片消息 + 按钮回调，无需进入系统即可操作
- 🔐 **SSO 统一登录** - 基于飞书 OAuth 自动认证
- 👥 **全员群同步** - 一键同步企业员工、群列表、群成员
- 📊 **数据看板** - 查看任务统计、员工任务进展
- 🛡️ **权限控制** - 管理员后台管理，普通用户仅查看

---

## 项目结构

```
feishu/
├── app.py                  # Flask 主应用
├── config.json             # 配置文件（不上传，请参考 config.json.example）
├── requirements.txt       # Python 依赖
├── deploy.sh              # 一键部署脚本
├── database_schema.sql    # 数据库表结构
├── templates/             # 前端页面模板
└── docs/                  # 部署文档
```

---

## 快速部署

### 环境要求

- 宝塔面板（Linux）
- Python 3.8+
- MySQL 5.7+ / MariaDB 10.3+
- Nginx
- 域名（已备案，配置 HTTPS）

### 部署步骤

**1. 上传项目到服务器**

```bash
scp -r ./feishu root@你的服务器IP:/www/wwwroot/
```

**2. 修改部署配置**

编辑 `deploy.sh` 顶部的 CONFIG 区域，填入你的信息：

```bash
APP_ID="cli_xxxxxxxxxxxxxx"
APP_SECRET="xxxxxxxxxxxxxxxx"
VERIFICATION_TOKEN="xxxxxxxxxxxxxxxx"
DOMAIN="https://feishu.yourdomain.com"
DB_NAME="feishu_card"
DB_USER="feishu"
DB_PASS="你的数据库密码"
```

**3. 一键部署**

```bash
bash /www/wwwroot/feishu/deploy.sh
```

**4. 配置飞书应用权限**

在 [飞书开放平台](https://open.feishu.cn/app) 找到你的应用，开通以下权限：

| 权限名称 | 权限标识 | 用途 |
|----------|----------|------|
| 发送消息 | `im:message` | 发送卡片消息 |
| 获取用户基本信息 | `contact:user.base:readonly` | 获取用户姓名 |
| 获取群信息 | `im:chat` | 获取群列表 |

**5. 配置事件订阅**

在飞书开放平台 → 事件与回调，添加订阅地址：

```
https://你的域名/webhook/feishu
```

订阅事件：
- `im.message.receive_v1`（接收消息）
- `card.action.trigger`（卡片按钮点击）

**6. 配置重定向 URL**

```
https://你的域名/oauth/callback
```

**7. 开启机器人能力**

应用 → 应用能力 → 机器人 → 开启

**8. 发布应用**

应用 → 版本管理与发布 → 创建版本 → 申请发布

管理员在 [飞书管理后台](https://www.feishu.cn/admin) 审批通过。

---

## 配置说明

部署前请复制 `config.json.example` 为 `config.json`，填入真实值：

```json
{
    "app_id": "cli_xxxxxxxxxxxxxx",
    "app_secret": "xxxxxxxxxxxxxxxxxxxxxxxx",
    "verification_token": "xxxxxxxxxxxxxxxx",
    "encrypt_key": "",
    "domain": "https://feishu.yourdomain.com",
    "db_host": "localhost",
    "db_port": 3306,
    "db_user": "feishu",
    "db_password": "你的数据库密码",
    "db_name": "feishu_card"
}
```

---

## 管理后台

部署完成后访问：`https://你的域名/admin`

功能模块：
- **飞书应用配置** - 修改 App ID / Secret / Token
- **数据库配置** - 修改数据库连接信息
- **发送测试卡片** - 验证消息发送是否正常
- **同步群列表** - 拉取飞书所有群信息
- **同步群成员** - 拉取所有群的成员数据
- **回调地址** - 查看 Webhook 和 OAuth 回调地址

### 设置管理员

登录后第一个用户不是管理员，需手动设置：

```sql
UPDATE users SET admin = 1 WHERE id = 1;
```

---

## 常用维护命令

```bash
# 重启服务
systemctl restart feishu-card

# 查看服务状态
systemctl status feishu-card

# 查看实时日志
journalctl -u feishu-card -f

# 查看应用日志
tail -f /www/wwwroot/feishu/app.log

# 停止服务
systemctl stop feishu-card
```

---

## 技术栈

- **后端**：Flask + MySQL/MariaDB
- **前端**：HTML + CSS + 原生 JavaScript
- **机器人**：飞书卡片消息 + Webhook 回调
- **部署**：systemd + Nginx + Let's Encrypt
- **协议**：飞书 OAuth 2.0 + 事件订阅

---

## License

MIT
