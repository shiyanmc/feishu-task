# 飞书任务管理系统 - 宝塔面板部署指南

> 适用版本：宝塔面板 8.x / 9.x（Linux）  
> 系统要求：CentOS 7+ / Ubuntu 20.04+ / Debian 11+  
> 项目位置：`/www/wwwroot/feishu/`（示例）

---

## 一、环境准备

### 1.1 安装宝塔面板

如果还未安装宝塔，执行官方安装命令：

**CentOS：**
```bash
yum install -y wget && wget -O install.sh https://download.bt.cn/install/install_6.0.sh && sh install.sh
```

**Ubuntu/Debian：**
```bash
wget -O install.sh https://download.bt.cn/install/install_6.0.sh && bash install.sh
```

安装完成后，记录面板地址、用户名和密码。

---

### 1.2 安装软件

登录宝塔面板，在「软件商店」中安装以下软件：

| 软件 | 版本 | 说明 |
|------|------|------|
| Nginx | 最新版 | 反向代理 + SSL |
| MySQL | 8.0 | 数据库 |
| PHP | 8.0 | 可不装，纯用 Python |
| python项目管理器 | 最新 | 管理 Python 版本和虚拟环境 |

> 如果没有「python项目管理器」，可在「软件商店」搜索安装。

---

## 二、创建数据库

### 2.1 新建数据库

在宝塔面板 → 「数据库」→ 添加数据库：

| 配置项 | 值 |
|--------|-----|
| 数据库名 | `feishu_card` |
| 用户名 | `feishu` |
| 密码 | `Feishu@2024`（建议使用强密码） |
| 编码 | `utf8mb4` |

### 2.2 导入数据表

在 phpMyAdmin 或宝塔数据库管理中执行以下 SQL 创建所需表：

```sql
-- 任务表
CREATE TABLE IF NOT EXISTS tasks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    task_no VARCHAR(32) NOT NULL UNIQUE,
    title VARCHAR(255) DEFAULT '',
    task_type VARCHAR(50) DEFAULT '',
    description TEXT,
    priority INT DEFAULT 3 COMMENT '1=最高 2=高 3=普通 4=低',
    status INT DEFAULT 1 COMMENT '1=待执行 2=进行中 3=待审核 4=已完成',
    assignee_id VARCHAR(255) DEFAULT '' COMMENT '逗号分隔多执行人',
    assignee_name VARCHAR(255) DEFAULT '',
    reviewer_id VARCHAR(255) DEFAULT '' COMMENT '逗号分隔多审核人',
    reviewer_name VARCHAR(255) DEFAULT '',
    due_date DATE DEFAULT NULL,
    due_time TIME DEFAULT NULL,
    remind_at DATETIME DEFAULT NULL,
    remark TEXT,
    review_status INT DEFAULT 0 COMMENT '0=待审核 1=通过 2=驳回',
    review_remark TEXT,
    reviewed_at DATETIME DEFAULT NULL,
    created_by VARCHAR(64) DEFAULT '',
    created_by_name VARCHAR(255) DEFAULT '',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    completed_at DATETIME DEFAULT NULL,
    last_remind_at DATETIME DEFAULT NULL,
    repeat_type VARCHAR(20) DEFAULT NULL COMMENT 'daily/weekly/monthly',
    repeat_interval INT DEFAULT 1,
    repeat_end_date DATE DEFAULT NULL,
    INDEX idx_assignee (assignee_id(64)),
    INDEX idx_reviewer (reviewer_id(64)),
    INDEX idx_status (status),
    INDEX idx_due_date (due_date),
    INDEX idx_completed_at (completed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    open_id VARCHAR(64) NOT NULL UNIQUE,
    union_id VARCHAR(64) DEFAULT '',
    name VARCHAR(128) DEFAULT '',
    avatar_url VARCHAR(512) DEFAULT '',
    email VARCHAR(128) DEFAULT '',
    mobile VARCHAR(32) DEFAULT '',
    status TINYINT DEFAULT 1 COMMENT '1=正常 0=禁用',
    admin TINYINT DEFAULT 0 COMMENT '0=普通用户 1=管理员',
    last_login_time DATETIME DEFAULT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_open_id (open_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 群成员表
CREATE TABLE IF NOT EXISTS group_members (
    id INT AUTO_INCREMENT PRIMARY KEY,
    chat_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(64) DEFAULT '',
    open_id VARCHAR(64) DEFAULT '',
    union_id VARCHAR(64) DEFAULT '',
    name VARCHAR(128) DEFAULT '',
    english_name VARCHAR(128) DEFAULT '',
    avatar_url VARCHAR(512) DEFAULT '',
    email VARCHAR(128) DEFAULT '',
    mobile VARCHAR(32) DEFAULT '',
    role VARCHAR(32) DEFAULT '',
    join_time DATETIME DEFAULT NULL,
    last_sync_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_chat_id (chat_id),
    INDEX idx_open_id (open_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 任务审核记录表
CREATE TABLE IF NOT EXISTS task_reviews (
    id INT AUTO_INCREMENT PRIMARY KEY,
    task_id INT NOT NULL,
    reviewer_id VARCHAR(64) DEFAULT '',
    reviewer_name VARCHAR(255) DEFAULT '',
    action INT COMMENT '1=通过 2=驳回',
    remark TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_task_id (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 任务完成记录表（多执行人独立完成）
CREATE TABLE IF NOT EXISTS task_completions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    task_id INT NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    user_name VARCHAR(255) DEFAULT '',
    completed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_task_user (task_id, user_id),
    INDEX idx_task_id (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

---

## 三、上传项目文件

### 3.1 创建目录

在 SSH 或宝塔终端中执行：

```bash
mkdir -p /www/wwwroot/feishu
```

### 3.2 上传文件

将项目所有文件上传到 `/www/wwwroot/feishu/`，确保目录结构如下：

```
/www/wwwroot/feishu/
├── app.py
├── config.json
├── requirements.txt
└── templates/
    ├── home.html
    ├── tasks.html
    ├── new_task.html
    ├── stats.html
    ├── employees.html
    ├── admin.html
    └── login.html
```

可通过以下方式上传：
- 宝塔文件管理器 → 上传
- SCP 命令：`scp -r ./feishu/* root@服务器IP:/www/wwwroot/feishu/`

---

## 四、安装 Python 环境

### 4.1 使用 Python 项目管理器

在宝塔「软件商店」→「Python项目管理器」：

1. 点击「添加项目」
2. 项目类型选择「Python」
3. 项目路径：`/www/wwwroot/feishu`
4. Python 版本：选择 `3.11` 或 `3.12`
5. 框架：留空
6. 启动方式：`python app.py`
7. 端口：`5000`

### 4.2 安装依赖

在项目详情页，点击「依赖管理」→「添加依赖」，安装：

```
Flask>=2.3.0
requests>=2.31.0
pymysql>=1.1.0
schedule>=1.2.0
```

或者在项目终端中执行：

```bash
cd /www/wwwroot/feishu
pip install -r requirements.txt
```

> 如果没有 requirements.txt，手动执行：
> ```bash
> pip install Flask requests pymysql schedule
> ```

---

## 五、修改配置文件

### 5.1 编辑 config.json

在宝塔文件管理器中编辑 `/www/wwwroot/feishu/config.json`，填入你的飞书应用配置：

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
    "db_password": "Feishu@2024",
    "db_name": "feishu_card"
}
```

### 5.2 配置数据库密码

确保 `config.json` 中的数据库密码与第 2.1 节创建的密码一致。

---

## 六、配置反向代理（Nginx）

### 6.1 创建站点

在宝塔「网站」→「添加站点」：

| 配置项 | 值 |
|--------|-----|
| 域名 | `feishu.yourdomain.com`（你的域名） |
| 根目录 | `/www/wwwroot/feishu` |
| FTP | 不创建 |
| 数据库 | 不创建 |
| PHP版本 | 纯静态（选"不放PHP"或"关联工程"） |

### 6.2 配置反向代理

站点创建完成后，点击站点设置 → 「反向代理」→ 「添加反向代理」：

| 配置项 | 值 |
|--------|-----|
| 代理名称 | `feishu-api` |
| 目标URL | `http://127.0.0.1:5000` |
| 发送域名 | `$host` |

### 6.3 配置静态文件（可选）

在站点设置 → 「默认文档」中，将 `index.html` 排在最前。

由于项目使用 Flask 路由，前端页面由 Flask 渲染，Nginx 只需代理 API 请求到 5000 端口即可。

---

## 七、配置 SSL 证书

### 7.1 申请 Let's Encrypt 证书

在宝塔「网站」→ 点击站点 → 「SSL」：

1. 选择「Let's Encrypt」→ 「申请证书」
2. 勾选域名：`feishu.yourdomain.com`
3. 开启「自动续期」
4. 点击「申请」

### 7.2 强制 HTTPS

申请成功后，开启「强制HTTPS」。

---

## 八、开放防火墙端口

### 8.1 宝塔防火墙

在宝塔「安全」中，确保以下端口开放：

| 端口 | 协议 | 说明 |
|------|------|------|
| 22 | TCP | SSH |
| 80 | TCP | HTTP |
| 443 | TCP | HTTPS |
| 5000 | TCP | Flask（仅本地访问）|

### 8.2 云服务器防火墙

在云服务器控制台（腾讯云/阿里云等）开放 80 和 443 端口。

---

## 九、启动项目

### 9.1 在 Python 项目管理器中启动

在宝塔「Python项目管理器」中找到 feishu 项目：

1. 点击「启动」
2. 查看日志确认启动成功

### 9.2 访问测试

打开浏览器访问：`https://feishu.yourdomain.com`

应能看到飞书登录页面。

---

## 十、配置系统服务（systemd）

为了让项目开机自启，在服务器执行：

```bash
cat > /etc/systemd/system/feishu-card.service << 'EOF'
[Unit]
Description=Feishu Card Web Service
After=network.target mysqld.service

[Service]
Type=simple
WorkingDirectory=/www/wwwroot/feishu
ExecStart=/usr/bin/python3 /www/wwwroot/feishu/app.py
Restart=always
RestartSec=5
User=root

[Install]
WantedBy=multi-user.target
EOF
```

然后执行：

```bash
systemctl daemon-reload
systemctl enable feishu-card
systemctl start feishu-card
systemctl status feishu-card
```

---

## 十一、配置飞书应用

### 11.1 设置应用凭证

在飞书开放平台（https://open.feishu.cn/app）找到你的应用，填写：

**重定向URL：**
```
https://feishu.yourdomain.com/oauth/callback
```

### 11.2 配置事件订阅

**请求地址（公网可访问）：**
```
https://feishu.yourdomain.com/webhook/feishu
```

订阅以下事件：
- `im.message.receive_v1` - 接收消息
- `card.action.trigger` - 卡片按钮点击
- `attendance.user_flow.created_v1` - 打卡事件
- `attendance.user_task.updated_v1` - 排班变更

### 11.3 配置权限

确保应用有以下权限：
- `docx` - 文档
- `im:message` - 消息
- `im:message.p2p_msg:readonly` - 读取单聊消息
- `im:message.group_at_msg:readonly` - 读取群聊@消息
- `calendar` - 日历（可选）
- `task` - 任务（可选）

---

## 十二、验证部署

### 12.1 检查服务状态

```bash
# systemd 服务状态
systemctl status feishu-card

# Python 进程
ps aux | grep app.py

# 日志
journalctl -u feishu-card -n 50
```

### 12.2 检查端口

```bash
# 确认 5000 端口在监听
ss -tlnp | grep 5000

# 确认 Nginx 代理正常
curl -I http://127.0.0.1:5000
```

### 12.3 飞书登录测试

1. 访问 `https://feishu.yourdomain.com`
2. 点击「使用飞书登录」
3. 确认能跳转到飞书授权页面
4. 授权后能进入首页

---

## 十三、常见问题

### Q1：502 Bad Gateway

检查：
1. Flask 是否在运行：`systemctl status feishu-card`
2. Nginx 反向代理配置是否正确
3. 5000 端口是否被占用：`lsof -i:5000`

### Q2：数据库连接失败

检查：
1. MySQL 是否运行：`systemctl status mysqld`
2. config.json 中的数据库账号密码是否正确
3. 数据库用户是否有远程访问权限

### Q3：飞书回调无法接收

检查：
1. 公网能否访问：`curl https://feishu.yourdomain.com/webhook/feishu`
2. 飞书开放平台配置的 URL 是否正确
3. 防火墙 443 端口是否开放

### Q4：登录后没有管理员权限

1. 在数据库中手动设置管理员：
   ```sql
   UPDATE users SET admin = 1 WHERE open_id = '你的open_id';
   ```

---

## 十四、日常维护

### 常用命令

```bash
# 重启服务
systemctl restart feishu-card

# 查看日志
journalctl -u feishu-card -f

# 查看 webhook 日志
tail -f /www/wwwroot/feishu/webhook.log
```

### 备份

```bash
# 备份数据库
mysqldump -u feishu -pFeishu@2024 feishu_card > /backup/feishu_card_$(date +%Y%m%d).sql

# 备份项目文件
tar -czf /backup/feishu_$(date +%Y%m%d).tar.gz /www/wwwroot/feishu
```

---

> 部署完成后，建议定期查看日志监控运行状态。有问题可查看 `/www/wwwroot/feishu/webhook.log` 和 `journalctl -u feishu-card` 排查。
