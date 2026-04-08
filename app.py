"""
飞书卡片消息 Web 服务
"""
import json
import os
import hashlib
import time
import base64
import secrets
import threading
from flask import Flask, request, jsonify, render_template, redirect, session, make_response
import pymysql
import requests
import schedule

app = Flask(__name__)
app.secret_key = "feishu_card_session_2024"  # 固定的Session密钥
CONFIG_FILE = 'config.json'
SESSION_FILE = 'session.json'

# ==================== 配置管理 ====================

def load_config():
    """加载配置"""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"app_id": "", "app_secret": "", "verification_token": "", "encrypt_key": "", "domain": "", "db_host": "localhost", "db_port": 3306, "db_user": "feishu", "db_password": "", "db_name": "feishu_card"}

def save_config(config):
    """保存配置"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

# ==================== 会话管理 ====================

def load_session():
    """加载会话数据"""
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_session(data):
    """保存会话数据"""
    with open(SESSION_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def is_logged_in():
    """检查是否已登录 - 同时检查Flask session和session.json文件"""
    # 优先检查Flask session
    if session.get('logged_in') and session.get('open_id'):
        return True
    # 备选：检查session.json文件，并同步所有字段到Flask session
    session_data = load_session()
    if session_data and session_data.get('open_id'):
        session['logged_in'] = True
        session['open_id'] = session_data.get('open_id')
        session['name'] = session_data.get('name', '')
        session['avatar_url'] = session_data.get('avatar_url', '')
        session['is_admin'] = session_data.get('is_admin', 0)
        return True
    return False

# ==================== 飞书 OAuth ====================

def get_feishu_oauth_url(redirect_uri):
    """获取飞书OAuth授权URL"""
    config = load_config()
    app_id = config.get('app_id', '')
    
    # 飞书OAuth授权页面
    base_url = "https://open.feishu.cn/open-apis/authen/v1/authorize"
    params = f"app_id={app_id}&redirect_uri={requests.utils.quote(redirect_uri)}&state=feishu_login"
    return f"{base_url}?{params}"

def get_user_info_by_code(code, app_id, app_secret, redirect_uri):
    """通过code获取用户信息"""
    url = "https://open.feishu.cn/open-apis/authen/v2/oauth/token"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    data = {
        "grant_type": "authorization_code",
        "client_id": app_id,
        "client_secret": app_secret,
        "code": code,
        "redirect_uri": redirect_uri
    }
    
    print(f"开始OAuth: code={code[:10]}..., redirect_uri={redirect_uri}")
    
    try:
        resp = requests.post(url, headers=headers, json=data, timeout=10)
        result = resp.json()
        print(f"OAuth token响应: {result}")
        
        if result.get("code") == 0:
            access_token = result.get("access_token") or result.get("data", {}).get("access_token")
            print(f"获取到access_token: {access_token[:20] if access_token else None}...")
            if access_token:
                # 获取用户信息
                return get_user_info(access_token)
        else:
            print(f"OAuth错误: code={result.get('code')}, msg={result.get('msg')}")
    except Exception as e:
        print(f"获取用户信息失败: {e}")
    return None

def get_user_info(access_token):
    """获取飞书用户信息"""
    url = "https://open.feishu.cn/open-apis/authen/v1/user_info"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        result = resp.json()
        print(f"用户信息响应: {result}")
        
        if result.get("code") == 0:
            return result.get("data", {})
    except Exception as e:
        print(f"获取用户信息失败: {e}")
    return None

# ==================== 飞书 API ====================

def get_tenant_access_token(app_id, app_secret):
    """获取 tenant_access_token"""
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    data = {"app_id": app_id, "app_secret": app_secret}
    
    try:
        resp = requests.post(url, headers=headers, json=data, timeout=10)
        result = resp.json()
        if result.get("code") == 0:
            return result.get("tenant_access_token")
    except Exception as e:
        print(f"获取 token 失败: {e}")
    return None

def get_department_list(token, department_id="0"):
    """获取部门列表"""
    url = "https://open.feishu.cn/open-apis/contact/v3/departments"
    params = {
        "department_id": department_id,
        "page_size": 100
    }
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        result = resp.json()
        if result.get("code") == 0:
            return result.get("data", {}).get("items", [])
    except Exception as e:
        print(f"获取部门列表失败: {e}")
    return []

def get_all_user_ids(token, page_size=100):
    """获取所有用户的ID列表"""
    url = "https://open.feishu.cn/open-apis/contact/v3/users"
    params = {
        "page_size": page_size,
        "page_token": "",
        "user_id_type": "open_id"
    }
    headers = {"Authorization": f"Bearer {token}"}
    
    user_ids = []
    while True:
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=10)
            result = resp.json()
            if result.get("code") == 0:
                data = result.get("data", {})
                items = data.get("items", [])
                for item in items:
                    user_ids.append(item.get('open_id', ''))
                # 检查是否还有更多
                page_token = data.get("page_token")
                if not page_token or not items:
                    break
                params["page_token"] = page_token
            else:
                print(f"获取用户ID列表失败: {result}")
                break
        except Exception as e:
            print(f"获取用户ID列表失败: {e}")
            break
    return user_ids

def batch_get_users(token, user_ids):
    """批量获取用户详细信息（每次最多50个）"""
    all_users = []
    headers = {"Authorization": f"Bearer {token}"}
    
    # 每批50个 - 用GET请求，参数重复传递
    for i in range(0, len(user_ids), 50):
        batch = user_ids[i:i+50]
        
        # 构建重复参数: user_ids=xxx&user_ids=xxx&...
        params = [("user_ids", uid) for uid in batch]
        params.append(("user_id_type", "open_id"))
        
        url = "https://open.feishu.cn/open-apis/contact/v3/users/batch"
        
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            result = resp.json()
            if result.get("code") == 0:
                items = result.get("data", {}).get("items", [])
                all_users.extend(items)
                print(f"批量获取用户: {i//50 + 1}批次, 获取{len(items)}个")
            else:
                print(f"批量获取用户失败: {result}")
        except Exception as e:
            print(f"批量获取用户失败: {e}")
    
    return all_users

def get_all_users(token):
    """获取所有用户详细信息"""
    print("1. 获取所有用户ID...")
    user_ids = get_all_user_ids(token)
    print(f"   共有 {len(user_ids)} 个用户")
    
    if not user_ids:
        return []
    
    print("2. 批量获取用户详细信息...")
    users = batch_get_users(token, user_ids)
    print(f"   获取到 {len(users)} 个用户详情")
    
    return users

def get_user_detail(token, user_id):
    """获取用户详细信息"""
    url = f"https://open.feishu.cn/open-apis/contact/v3/users/{user_id}"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        result = resp.json()
        if result.get("code") == 0:
            return result.get("data", {})
    except Exception as e:
        print(f"获取用户详情失败: {e}")
    return None

def save_employee_to_db(user_data):
    """保存员工信息到数据库"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        # 提取用户信息
        user_id = user_data.get('user_id', '')
        open_id = user_data.get('open_id', '')
        union_id = user_data.get('union_id', '')
        name = user_data.get('name', '')
        english_name = user_data.get('english_name', '')
        
        # 头像
        avatar = user_data.get('avatar', {})
        avatar_url = avatar.get('avatar_origin', avatar.get('avatar_640', ''))
        avatar_thumb = avatar.get('avatar_72', '')
        avatar_middle = avatar.get('avatar_240', '')
        
        # 邮箱和手机
        email = user_data.get('email', '')
        mobile = user_data.get('mobile', '')
        
        # 状态 - 新版API返回status是对象
        user_status = user_data.get('status', {})
        if isinstance(user_status, dict):
            # 新版格式: {"is_activated": True, "is_exited": False, ...}
            if user_status.get('is_resigned') or user_status.get('is_exited'):
                status = 2  # 已离职
            elif user_status.get('is_activated') == False:
                status = 0  # 未激活
            else:
                status = 1  # 正常
        else:
            # 旧版格式
            status_map = {'active': 1, 'inactive': 0, 'dimitted': 2}
            status = status_map.get(str(user_status), 1)
        
        # 部门 - 处理orders和departments两种格式
        department_ids = []
        department_names = []
        # 新格式 orders
        for order in user_data.get('orders', []):
            if isinstance(order, dict):
                dept_id = order.get('department_id', '')
                if dept_id:
                    department_ids.append(dept_id)
        # 旧格式 departments (如果orders没有)
        if not department_ids:
            for d in user_data.get('departments', []):
                if isinstance(d, dict):
                    department_ids.append(d.get('open_department_id', ''))
                    department_names.append(d.get('name', ''))
        
        # 职位
        job_title = user_data.get('job_title', '')
        
        # 上级
        leader_user_id = user_data.get('leader_user_id', '')
        
        # 入职时间 - 可能是时间戳需要转换
        join_time = user_data.get('join_time', '')
        if join_time and isinstance(join_time, int):
            import datetime
            join_time = datetime.datetime.fromtimestamp(join_time).strftime('%Y-%m-%d %H:%M:%S')
        
        # 是否管理员
        is_tenant_manager = 1 if user_data.get('is_tenant_manager', False) else 0
        
        # 员工类型
        employee_type = user_data.get('employee_type', '')
        
        sql = """
            INSERT INTO employees (user_id, open_id, union_id, name, english_name, avatar_url, avatar_thumb, avatar_middle, 
                                   email, mobile, status, department_ids, department_names, job_title, leader_user_id, 
                                   join_time, is_tenant_manager, employee_type)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                union_id = VALUES(union_id),
                name = VALUES(name),
                english_name = VALUES(english_name),
                avatar_url = VALUES(avatar_url),
                avatar_thumb = VALUES(avatar_thumb),
                avatar_middle = VALUES(avatar_middle),
                email = VALUES(email),
                mobile = VALUES(mobile),
                status = VALUES(status),
                department_ids = VALUES(department_ids),
                department_names = VALUES(department_names),
                job_title = VALUES(job_title),
                leader_user_id = VALUES(leader_user_id),
                join_time = VALUES(join_time),
                is_tenant_manager = VALUES(is_tenant_manager),
                employee_type = VALUES(employee_type),
                last_sync_time = NOW()
        """
        cursor.execute(sql, (
            user_id, open_id, union_id, name, english_name, avatar_url, avatar_thumb, avatar_middle,
            email, mobile, status, 
            json.dumps(department_ids, ensure_ascii=False),
            json.dumps(department_names, ensure_ascii=False),
            job_title, leader_user_id, join_time, is_tenant_manager, employee_type
        ))
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"保存员工信息失败: {e}")
        if conn:
            conn.close()
        return False

def sync_all_employees():
    """同步所有员工信息"""
    config = load_config()
    app_id = config.get("app_id")
    app_secret = config.get("app_secret")
    
    if not app_id or not app_secret:
        return {"code": 1, "msg": "请先配置飞书应用信息"}
    
    # 获取token
    token = get_tenant_access_token(app_id, app_secret)
    if not token:
        return {"code": 1, "msg": "获取access_token失败"}
    
    # 直接获取所有用户
    print("开始同步员工信息...")
    all_users = get_all_users(token)
    
    # 保存到数据库
    success_count = 0
    for user in all_users:
        if save_employee_to_db(user):
            success_count += 1
    
    print(f"同步完成: 共{len(all_users)}个用户，成功保存{success_count}个")
    return {"code": 0, "msg": f"同步完成: 共{len(all_users)}个用户，成功保存{success_count}个"}

# ==================== 群管理 ====================

def get_chat_list(token, page_size=100):
    """获取群列表"""
    url = "https://open.feishu.cn/open-apis/im/v1/chats"
    params = {
        "page_size": page_size,
        "page_token": "",
        "sort_type": "ByCreateTimeAsc"
    }
    headers = {"Authorization": f"Bearer {token}"}
    
    chats = []
    while True:
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=10)
            result = resp.json()
            if result.get("code") == 0:
                data = result.get("data", {})
                items = data.get("items", [])
                chats.extend(items)
                # 检查是否还有更多
                page_token = data.get("page_token")
                if not page_token or not items:
                    break
                params["page_token"] = page_token
            else:
                print(f"获取群列表失败: {result}")
                break
        except Exception as e:
            print(f"获取群列表失败: {e}")
            break
    return chats

def get_chat_detail(token, chat_id):
    """获取群详情"""
    url = f"https://open.feishu.cn/open-apis/im/v1/chats/{chat_id}"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        result = resp.json()
        if result.get("code") == 0:
            return result.get("data", {})
    except Exception as e:
        print(f"获取群详情失败: {e}")
    return None

def save_group_to_db(chat_data):
    """保存群信息到数据库"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        chat_id = chat_data.get('chat_id', '')
        name = chat_data.get('name', '')
        avatar = chat_data.get('avatar', '')
        description = chat_data.get('description', '')
        
        # 群主信息
        owner_id_type = chat_data.get('owner_id_type', '')
        owner_id = chat_data.get('owner_id', '')
        
        owner_open_id = chat_data.get('owner_id_type') == 'open_id' and chat_data.get('owner_id', '')
        owner_user_id = chat_data.get('owner_id_type') == 'user_id' and chat_data.get('owner_id', '')
        
        external = 1 if chat_data.get('external') else 0
        chat_status = chat_data.get('chat_status', chat_data.get('status', ''))
        status = 1 if chat_status == 'ACTIVE' or chat_status == 'normal' else 0
        
        member_count = chat_data.get('member_count', 0)
        admin_ids = chat_data.get('admin_ids', [])
        bot_ids = chat_data.get('bot_ids', [])
        
        sql = """
            INSERT INTO groups (chat_id, name, avatar, description, owner_id_type, owner_id, external, status, 
                               member_count, admin_ids, bot_ids)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                avatar = VALUES(avatar),
                description = VALUES(description),
                owner_id_type = VALUES(owner_id_type),
                owner_id = VALUES(owner_id),
                external = VALUES(external),
                status = VALUES(status),
                member_count = VALUES(member_count),
                admin_ids = VALUES(admin_ids),
                bot_ids = VALUES(bot_ids),
                last_sync_time = NOW()
        """
        cursor.execute(sql, (
            chat_id, name, avatar, description, owner_id_type, owner_id,
            external, status, member_count,
            json.dumps(admin_ids, ensure_ascii=False),
            json.dumps(bot_ids, ensure_ascii=False)
        ))
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"保存群信息失败: {e}")
        if conn:
            conn.close()
        return False

def sync_all_groups():
    """同步所有群信息"""
    config = load_config()
    app_id = config.get("app_id")
    app_secret = config.get("app_secret")
    
    if not app_id or not app_secret:
        return {"code": 1, "msg": "请先配置飞书应用信息"}
    
    # 获取token
    token = get_tenant_access_token(app_id, app_secret)
    if not token:
        return {"code": 1, "msg": "获取access_token失败"}
    
    print("开始同步群信息...")
    chats = get_chat_list(token)
    print(f"获取到 {len(chats)} 个群")
    
    # 保存到数据库
    success_count = 0
    for chat in chats:
        chat_id = chat.get('chat_id', '')
        if chat_id:
            # 获取群详情
            detail = get_chat_detail(token, chat_id)
            if detail:
                # 确保chat_id在详情中
                detail['chat_id'] = chat_id
                if save_group_to_db(detail):
                    success_count += 1
    
    print(f"同步完成: 共{len(chats)}个群，成功保存{success_count}个")
    return {"code": 0, "msg": f"同步完成: 共{len(chats)}个群，成功保存{success_count}个"}

# ==================== 群成员管理 ====================

def get_chat_members(token, chat_id, page_size=100):
    """获取群成员列表"""
    url = f"https://open.feishu.cn/open-apis/im/v1/chats/{chat_id}/members"
    params = {
        "page_size": page_size,
        "page_token": ""
    }
    headers = {"Authorization": f"Bearer {token}"}
    
    members = []
    while True:
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=10)
            result = resp.json()
            if result.get("code") == 0:
                data = result.get("data", {})
                items = data.get("items", [])
                members.extend(items)
                # 检查是否还有更多
                page_token = data.get("page_token")
                if not page_token or not items:
                    break
                params["page_token"] = page_token
            else:
                print(f"获取群成员失败: {result}")
                break
        except Exception as e:
            print(f"获取群成员失败: {e}")
            break
    return members

def save_group_member_to_db(chat_id, member_data):
    """保存群成员信息到数据库"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        # 兼容新版API: member_id + member_id_type
        member_id = member_data.get('member_id', '')
        member_id_type = member_data.get('member_id_type', 'open_id')
        
        # 根据member_id_type确定open_id或user_id
        if member_id_type == 'open_id':
            open_id = member_id
            user_id = ''
        elif member_id_type == 'user_id':
            open_id = ''
            user_id = member_id
        else:
            open_id = member_id
            user_id = ''
        
        union_id = member_data.get('union_id', '')
        name = member_data.get('name', '')
        english_name = member_data.get('en_name', '')
        
        # 头像
        avatar = member_data.get('avatar', {})
        avatar_url = avatar.get('avatar_origin', '')
        
        # 联系方式
        email = member_data.get('email', '')
        mobile = member_data.get('mobile', '')
        
        # 角色
        role = member_data.get('role', 'member')
        
        # 入群时间 - 可能是时间戳或空
        join_time = member_data.get('join_time', '')
        if join_time and isinstance(join_time, int):
            import datetime
            join_time = datetime.datetime.fromtimestamp(join_time).strftime('%Y-%m-%d %H:%M:%S')
        elif not join_time:
            join_time = None
        
        sql = """
            INSERT INTO group_members (chat_id, user_id, open_id, union_id, name, english_name, avatar_url, 
                                       email, mobile, role, join_time)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                user_id = VALUES(user_id),
                union_id = VALUES(union_id),
                name = VALUES(name),
                english_name = VALUES(english_name),
                avatar_url = VALUES(avatar_url),
                email = VALUES(email),
                mobile = VALUES(mobile),
                role = VALUES(role),
                join_time = VALUES(join_time),
                last_sync_time = NOW()
        """
        cursor.execute(sql, (
            chat_id, user_id, open_id, union_id, name, english_name, avatar_url,
            email, mobile, role, join_time
        ))
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"保存群成员失败: {e}")
        if conn:
            conn.close()
        return False

def sync_all_group_members():
    """同步所有群成员信息"""
    config = load_config()
    app_id = config.get("app_id")
    app_secret = config.get("app_secret")
    
    if not app_id or not app_secret:
        return {"code": 1, "msg": "请先配置飞书应用信息"}
    
    # 获取token
    token = get_tenant_access_token(app_id, app_secret)
    if not token:
        return {"code": 1, "msg": "获取access_token失败"}
    
    print("开始同步群成员信息...")
    
    # 直接从API获取所有群
    url = "https://open.feishu.cn/open-apis/im/v1/chats"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        resp = requests.get(url, headers=headers, params={"page_size": 100}, timeout=10)
        result = resp.json()
        chats = result.get("data", {}).get("items", [])
        print(f"获取到 {len(chats)} 个群")
    except Exception as e:
        print(f"获取群列表失败: {e}")
        chats = []
    
    total_members = 0
    for chat in chats:
        chat_id = chat.get('chat_id', '')
        if not chat_id:
            continue
        
        # 获取群成员
        members = get_chat_members(token, chat_id)
        print(f"群 {chat_id}: {len(members)} 个成员")
        
        for member in members:
            if save_group_member_to_db(chat_id, member):
                total_members += 1
    
    print(f"同步完成: 共保存 {total_members} 个群成员")
    return {"code": 0, "msg": f"同步完成: 共保存 {total_members} 个群成员"}

def send_card_message(open_id, card_template, token=None):
    """发送卡片消息"""
    config = load_config()
    app_id = config.get("app_id")
    app_secret = config.get("app_secret")
    
    if not app_id or not app_secret:
        return {"code": 1, "msg": "请先配置飞书应用信息"}
    
    # 获取 token
    if not token:
        token = get_tenant_access_token(app_id, app_secret)
        if not token:
            return {"code": 1, "msg": "获取 access_token 失败"}
    
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    params = {"receive_id_type": "open_id"}
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8"
    }
    
    content = json.dumps(card_template, ensure_ascii=False)
    data = {
        "receive_id": open_id,
        "msg_type": "interactive",
        "content": content
    }
    
    try:
        resp = requests.post(url, params=params, headers=headers, json=data, timeout=10)
        return resp.json()
    except Exception as e:
        return {"code": 1, "msg": str(e)}

# ==================== 路由 ====================

@app.route('/')
def index():
    """首页 - 检查登录状态"""
    if not is_logged_in():
        return redirect('/login')
    return redirect('/home')

@app.route('/home')
def home():
    """首页 - 已登录用户的工作台"""
    if not is_logged_in():
        return redirect('/login')
    
    # 始终从session.json读取（最可靠）
    session_data = load_session()
    if not session_data or not session_data.get('open_id'):
        # 备选：从Flask session获取
        if session.get('open_id'):
            session_data = {
                'name': session.get('name', ''),
                'avatar_url': session.get('avatar_url', ''),
                'open_id': session.get('open_id', ''),
                'is_admin': session.get('is_admin', 0)
            }
        else:
            return redirect('/login')
    
    login_user = {
        'name': session_data.get('name', ''),
        'avatar_url': session_data.get('avatar_url', ''),
        'open_id': session_data.get('open_id', ''),
        'is_admin': session_data.get('is_admin', 0)
    }
    
    return render_template('home.html', login_user=login_user)

@app.route('/login')
def login_page():
    """登录页"""
    # 如果已登录，直接跳转首页
    if is_logged_in():
        return redirect('/home')
    return render_template('login.html')

@app.route('/admin')
def admin():
    """配置管理页 - 需要登录且是管理员"""
    if not is_logged_in():
        return redirect('/login')
    
    # 检查是否是管理员
    session_data = load_session()
    is_admin = session_data.get('is_admin', 0) if session_data else 0
    if not is_admin:
        return "无权限访问", 403
    
    config = load_config()
    # 检查是否已配置飞书应用信息
    configured = bool(config.get('app_id') and config.get('app_secret'))
    login_user = {
        'name': session_data.get('name', ''),
        'avatar_url': session_data.get('avatar_url', ''),
        'open_id': session_data.get('open_id', ''),
        'is_admin': is_admin
    } if session_data else None
    return render_template('admin.html', config=config, configured=configured, login_user=login_user)

@app.route('/admin/save', methods=['POST'])
def admin_save():
    """保存配置"""
    data = request.json or {}
    domain = data.get('domain', '').strip().rstrip('/')
    config = {
        "app_id": data.get('app_id', '').strip(),
        "app_secret": data.get('app_secret', '').strip(),
        "verification_token": data.get('verification_token', '').strip(),
        "encrypt_key": data.get('encrypt_key', '').strip(),
        "domain": domain,
        "db_host": data.get('db_host', 'localhost').strip(),
        "db_port": data.get('db_port', 3306),
        "db_user": data.get('db_user', 'feishu').strip(),
        "db_password": data.get('db_password', '').strip(),
        "db_name": data.get('db_name', 'feishu_card').strip()
    }
    save_config(config)
    return jsonify({"code": 0, "msg": "保存成功"})

def test_db_connection(db_host, db_port, db_user, db_password, db_name):
    """测试数据库连接"""
    try:
        import pymysql
        conn = pymysql.connect(
            host=db_host,
            port=int(db_port),
            user=db_user,
            password=db_password,
            database=db_name,
            connect_timeout=5
        )
        conn.close()
        return True, "连接成功"
    except ImportError:
        # 尝试用 mysql.connector
        try:
            import mysql.connector
            conn = mysql.connector.connect(
                host=db_host,
                port=int(db_port),
                user=db_user,
                password=db_password,
                database=db_name,
                connection_timeout=5
            )
            conn.close()
            return True, "连接成功"
        except Exception as e:
            return False, str(e)
    except Exception as e:
        return False, str(e)

def get_db_connection():
    """获取数据库连接"""
    config = load_config()
    try:
        import pymysql
        conn = pymysql.connect(
            host=config.get('db_host', 'localhost'),
            port=int(config.get('db_port', 3306)),
            user=config.get('db_user', 'feishu'),
            password=config.get('db_password', ''),
            database=config.get('db_name', 'feishu_card'),
            charset='utf8mb4',
            connect_timeout=5
        )
        return conn
    except Exception as e:
        print(f"数据库连接失败: {e}")
        return None

def save_user_to_db(user_info):
    """保存或更新用户信息到数据库"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO users (open_id, union_id, name, avatar_url, last_login_time)
            VALUES (%s, %s, %s, %s, NOW())
            ON DUPLICATE KEY UPDATE
                union_id = VALUES(union_id),
                name = VALUES(name),
                avatar_url = VALUES(avatar_url),
                last_login_time = VALUES(last_login_time),
                status = 1
        """
        cursor.execute(sql, (
            user_info.get('open_id', ''),
            user_info.get('union_id', ''),
            user_info.get('name', ''),
            user_info.get('avatar_url', '')
        ))
        conn.commit()
        cursor.close()
        conn.close()
        print(f"用户信息已保存到数据库: {user_info.get('name')} ({user_info.get('open_id')})")
        return True
    except Exception as e:
        print(f"保存用户信息失败: {e}")
        if conn:
            conn.close()
        return False

def save_card_to_db(msg_id, receive_open_id, receive_name, card_type, card_title, card_content, buttons):
    """保存卡片信息到数据库"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO cards (msg_id, receive_open_id, receive_name, card_type, card_title, card_content, buttons, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
        """
        cursor.execute(sql, (
            msg_id or '',
            receive_open_id,
            receive_name or '',
            card_type or 'test',
            card_title or '',
            card_content or '',
            json.dumps(buttons, ensure_ascii=False)
        ))
        conn.commit()
        card_id = cursor.lastrowid
        cursor.close()
        conn.close()
        print(f"卡片信息已保存到数据库, card_id={card_id}")
        return card_id
    except Exception as e:
        print(f"保存卡片信息失败: {e}")
        if conn:
            conn.close()
        return False

def update_card_click(msg_id, open_id, button_value, button_text):
    """更新卡片点击状态"""
    print(f"准备更新卡片点击: msg_id={msg_id}, open_id={open_id}, btn={button_value}")
    
    conn = get_db_connection()
    if not conn:
        print("数据库连接失败!")
        return False
    
    try:
        cursor = conn.cursor()
        click_record = json.dumps({
            "open_id": open_id,
            "value": button_value,
            "text": button_text,
            "time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, ensure_ascii=False)
        
        # 先根据msg_id查找，再更新
        sql = """
            UPDATE cards 
            SET click_record = %s, click_time = NOW(), status = 1
            WHERE msg_id = %s
        """
        cursor.execute(sql, (click_record, msg_id))
        
        # 如果没找到，尝试用receive_open_id
        if cursor.rowcount == 0:
            sql2 = """
                UPDATE cards 
                SET click_record = %s, click_time = NOW(), status = 1
                WHERE receive_open_id = %s AND status = 0
                ORDER BY id DESC LIMIT 1
            """
            cursor.execute(sql2, (click_record, open_id))
        
        conn.commit()
        print(f"更新结果: rowcount={cursor.rowcount}")
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"更新卡片点击记录失败: {e}")
        if conn:
            conn.close()
        return False
        cursor.execute(sql, (click_record, msg_id, open_id))
        conn.commit()
        cursor.close()
        conn.close()
        print(f"卡片点击记录已更新: {button_text}")
        return True
    except Exception as e:
        print(f"更新卡片点击记录失败: {e}")
        if conn:
            conn.close()
        return False

@app.route('/api/test_db', methods=['POST'])
def test_db():
    """测试数据库连接"""
    data = request.json or {}
    db_host = data.get('db_host', 'localhost').strip()
    db_port = data.get('db_port', 3306)
    db_user = data.get('db_user', '').strip()
    db_password = data.get('db_password', '').strip()
    db_name = data.get('db_name', '').strip()
    
    if not db_host or not db_user or not db_name:
        return jsonify({"code": 1, "msg": "请填写完整的数据库配置"})
    
    success, msg = test_db_connection(db_host, db_port, db_user, db_password, db_name)
    if success:
        return jsonify({"code": 0, "msg": "✅ " + msg})
    else:
        return jsonify({"code": 1, "msg": "❌ 连接失败: " + msg})

@app.route('/api/send_test_card', methods=['POST'])
def send_test_card():
    """发送测试卡片"""
    data = request.json or {}
    open_id = data.get('open_id', '').strip()
    
    if not open_id:
        return jsonify({"code": 1, "msg": "请输入用户 Open ID"})
    
    # 获取当前登录用户信息作为发送者
    session_data = load_session()
    sender_name = session_data.get('name', '系统') if session_data else '系统'
    
    # 按钮列表
    buttons = [
        {"text": "按钮1", "type": "primary", "value": {"action": "btn1"}},
        {"text": "按钮2", "type": "default", "value": {"action": "btn2"}}
    ]
    
    # 测试卡片模板
    card = {
        "header": {
            "title": {"tag": "plain_text", "content": "🧪 测试卡片"},
            "template": "blue"
        },
        "elements": [
            {"tag": "div", "text": {"tag": "plain_text", "content": "请点击下方按钮测试回调："}},
            {
                "tag": "column_set",
                "flex_mode": "flow",
                "columns": [
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "按钮1"}, "type": "primary", "value": {"action": "btn1"}}
                        ]
                    },
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "按钮2"}, "type": "default", "value": {"action": "btn2"}}
                        ]
                    }
                ]
            }
        ]
    }
    
    result = send_card_message(open_id, card)
    
    # 如果发送成功，保存到数据库
    if result.get("code") == 0:
        msg_id = result.get("data", {}).get("message_id", "")
        save_card_to_db(
            msg_id=msg_id,
            receive_open_id=open_id,
            receive_name="",
            card_type="test",
            card_title="🧪 测试卡片",
            card_content="请点击下方按钮测试回调：",
            buttons=buttons
        )
    
    return jsonify(result)

@app.route('/api/sync_employees', methods=['POST'])
def sync_employees():
    """同步企业员工信息"""
    result = sync_all_employees()
    return jsonify(result)

@app.route('/api/sync_groups', methods=['POST'])
def sync_groups():
    """同步群信息"""
    result = sync_all_groups()
    return jsonify(result)

@app.route('/api/sync_group_members', methods=['POST'])
def sync_group_members():
    """同步群成员信息"""
    result = sync_all_group_members()
    return jsonify(result)

import datetime
import os
import json
import base64
import hashlib
import hmac
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

WEBHOOK_LOG_FILE = '/root/www/feishu/webhook.log'

def log_webhook(data, headers, response_status=200):
    """记录回调日志"""
    try:
        with open(WEBHOOK_LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"状态码: {response_status}\n")
            f.write(f"请求头: {dict(headers)}\n")
            f.write(f"请求体: {json.dumps(data, ensure_ascii=False)}\n")
    except Exception as e:
        print(f"写日志失败: {e}")

def decrypt_data(encrypt_str, encrypt_key):
    """解密飞书加密数据"""
    try:
        # Base64 解码
        encrypted = base64.b64decode(encrypt_str)
        # AES 解密 (ECB 模式)
        cipher = AES.new(encrypt_key.encode('utf-8'), AES.MODE_ECB)
        decrypted = unpad(cipher.decrypt(encrypted), AES.block_size)
        return json.loads(decrypted.decode('utf-8'))
    except Exception as e:
        print(f"解密失败: {e}")
        return {}

@app.route('/webhook/feishu', methods=['GET', 'POST'])
def webhook_feishu():
    """飞书回调接口"""
    # GET 请求用于健康检查
    if request.method == 'GET':
        return jsonify({"status": "ok"})
    
    try:
        raw_data = request.json or {}
    except:
        log_webhook({}, dict(request.headers), 400)
        return jsonify({}), 200
    
    # 如果请求体加密，先解密
    if 'encrypt' in raw_data:
        config = load_config()
        encrypt_key = config.get('encrypt_key', '')
        if encrypt_key:
            data = decrypt_data(raw_data.get('encrypt', ''), encrypt_key)
            log_webhook(data, dict(request.headers), 200)
        else:
            data = {}
    else:
        data = raw_data
    
    # 记录所有请求
    log_webhook(data, dict(request.headers))
    
    # 先获取 header（用于正常回调）
    header = data.get('header', {})
    
    # ===== URL 验证（最优先处理）=====
    # 飞书在配置回调地址时，会发送 url_verification 事件进行验证
    # 飞书发送的格式: {"challenge": "xxx", "type": "url_verification", "token": "xxx"}
    # 此时不验证 token，直接返回 challenge
    event_type = data.get('type') or header.get('event_type', '')
    
    if event_type == 'url_verification':
        # challenge 可能在 header.challenge 或 body 顶层
        challenge = header.get('challenge', '') or data.get('challenge', '')
        print(f"收到 URL 验证请求, challenge={challenge}")
        
        # URL 验证时，token 从请求体中获取
        token_from_body = data.get('token', '')
        config = load_config()
        verification_token = config.get("verification_token", "")
        
        # 验证 token
        if verification_token and token_from_body != verification_token:
            print(f"URL验证 Token 验证失败: expect={verification_token}, got={token_from_body}")
            return jsonify({"code": 1, "msg": "验证失败"}), 401
        
        return jsonify({"challenge": challenge})
    
    # ===== 正常回调处理 =====
    # 从请求体获取 token（新版格式在 body 中）
    token = data.get('token', '')
    
    # 加载配置验证
    config = load_config()
    verification_token = config.get("verification_token", "")
    
    # 验证 token (卡片回调不验证)
    if verification_token and token != verification_token and event_type != 'card.action.trigger':
        print(f"Token 验证失败: expect={verification_token}, got={token}")
        return jsonify({}), 200  # 静默失败，不阻塞
    
    # 处理卡片回调 - 兼容新旧版 schema
    if event_type == 'card.action.trigger':
        print(">>>> 进入卡片回调处理")
        # 新版 schema 2.0: event.action.value
        event_data = data.get('event', {})
        action_data = event_data.get('action', {})
        value = action_data.get('value', {})
        tag = action_data.get('tag', '')
        
        # 兼容旧版: body 顶层
        if not value:
            value = data.get('value', {})
        if not tag:
            tag = data.get('tag', '')
        
        print(f">>>> 收到卡片回调: tag={tag}, value={value}")
        
        # 获取用户信息 - 兼容多种格式
        operator = event_data.get('operator', {})
        open_id = operator.get('open_id', '')
        if not open_id:
            open_id = data.get('open_id', '')
        
        # 获取消息ID - 兼容多种格式
        context = event_data.get('context', {})
        msg_id = context.get('open_message_id', '')
        if not msg_id:
            msg_id = data.get('open_message_id', '')
        
        print(f"卡片回调信息: open_id={open_id}, msg_id={msg_id}")
        
        # 检查是否是任务相关的卡片
        action = value.get('action', '') if isinstance(value, dict) else ''
        if action in ['postpone', 'complete', 'approve', 'reject']:
            # 调用任务处理函数
            return process_task_callback_simple(data)
        
        # 旧版测试卡片处理逻辑
        button_value = value.get('action', '') if isinstance(value, dict) else str(value)
        button_text = ""
        
        if tag == 'button':
            button_text = action_data.get('text', {}).get('content', button_value) if isinstance(action_data.get('text'), dict) else str(action_data)
        
        # 更新数据库点击记录
        update_card_click(msg_id, open_id, button_value, button_text)
        
        # 记录点击的按钮
        click_data = {"value": value, "time": datetime.datetime.now().strftime("%H:%M:%S")}
        try:
            with open('/root/www/feishu/last_click.json', 'w') as f:
                json.dump(click_data, f)
        except Exception as e:
            print(f"保存点击记录失败: {e}")
        
        # 测试卡片返回
        updated_card = {
            "header": {
                "title": {"tag": "plain_text", "content": f"✅ 已操作"},
                "template": "green"
            },
            "elements": [
                {"tag": "div", "text": {"tag": "plain_text", "content": f"你已点击: {button_text or button_value}"}},
                {
                    "tag": "column_set",
                    "flex_mode": "flow",
                    "columns": [
                        {
                            "tag": "column",
                            "width": "auto",
                            "weight": 1,
                            "vertical_align": "top",
                            "elements": [
                                {"tag": "button", "text": {"tag": "plain_text", "content": "按钮1"}, "type": "primary", "value": {"action": "btn1"}, "disabled": True}
                            ]
                        },
                        {
                            "tag": "column",
                            "width": "auto",
                            "weight": 1,
                            "vertical_align": "top",
                            "elements": [
                                {"tag": "button", "text": {"tag": "plain_text", "content": "按钮2"}, "type": "default", "value": {"action": "btn2"}, "disabled": True}
                            ]
                        }
                    ]
                }
            ]
        }
        
        return jsonify({
            "toast": {"type": "success", "content": f"你点击了: {button_text or button_value}"},
            "card": {"type": "raw", "data": updated_card}
        })
    
    return jsonify({})

@app.route('/api/last_click', methods=['GET'])
def get_last_click():
    """获取最后点击的按钮"""
    try:
        with open('/root/www/feishu/last_click.json', 'r') as f:
            data = json.load(f)
        return jsonify({"code": 0, "data": data})
    except:
        return jsonify({"code": 1, "msg": "暂无点击"})

# ==================== 登录相关路由 ====================

@app.route('/login/start')
def login_start():
    """开始登录 - 跳转到飞书OAuth"""
    config = load_config()
    if not config.get('app_id') or not config.get('app_secret'):
        return "请先配置飞书应用信息", 400
    
    # 构建回调URL（强制使用https）
    callback_url = 'https://' + request.host + '/oauth/callback'
    oauth_url = get_feishu_oauth_url(callback_url)
    print(f"OAuth授权URL: {oauth_url}")
    
    return redirect(oauth_url)

@app.route('/oauth/callback')
def oauth_callback():
    """飞书OAuth回调"""
    code = request.args.get('code')
    state = request.args.get('state')
    
    if not code:
        return "授权失败：未获取到code", 400
    
    config = load_config()
    app_id = config.get('app_id', '')
    app_secret = config.get('app_secret', '')
    
    if not app_id or not app_secret:
        return "请先配置飞书应用信息", 400
    
    # 用code换取用户信息
    callback_url = 'https://' + request.host + '/oauth/callback'
    user_info = get_user_info_by_code(code, app_id, app_secret, callback_url)
    
    if user_info and user_info.get('open_id'):
        # 保存用户到数据库
        save_user_to_db(user_info)
        
        # 获取用户的管理员状态
        conn = get_db_connection()
        is_admin = 0
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT admin FROM users WHERE open_id = %s", (user_info.get('open_id'),))
                row = cursor.fetchone()
                if row:
                    is_admin = row[0] or 0
                cursor.close()
                conn.close()
            except:
                pass
        
        # 保存登录状态
        session_data = {
            'open_id': user_info.get('open_id'),
            'name': user_info.get('name', ''),
            'union_id': user_info.get('union_id', ''),
            'avatar_url': user_info.get('avatar_url', ''),
            'login_time': time.strftime('%Y-%m-%d %H:%M:%S'),
            'is_admin': is_admin
        }
        save_session(session_data)
        session['logged_in'] = True
        session['open_id'] = user_info.get('open_id')
        session['name'] = user_info.get('name', '')
        session['avatar_url'] = user_info.get('avatar_url', '')
        session['login_time'] = time.strftime('%Y-%m-%d %H:%M:%S')
        session['is_admin'] = is_admin
        
        print(f"用户登录成功: {user_info.get('name')} ({user_info.get('open_id')}), is_admin={is_admin}")
        return redirect('/home')
    else:
        return "获取用户信息失败", 400

@app.route('/logout')
def logout():
    """退出登录"""
    session.clear()
    # 清除session文件
    if os.path.exists(SESSION_FILE):
        os.remove(SESSION_FILE)
    return redirect('/login')

@app.route('/api/session_info')
def get_session_info():
    """获取当前登录状态 - 直接从session.json读取确保一致性"""
    session_data = load_session()
    if session_data and session_data.get('open_id'):
        # 直接返回session.json中的数据
        return jsonify({
            "code": 0,
            "logged_in": True,
            "user": {
                "open_id": session_data.get('open_id'),
                "name": session_data.get('name', ''),
                "avatar_url": session_data.get('avatar_url', ''),
                "login_time": session_data.get('login_time', ''),
                "is_admin": session_data.get('is_admin', 0)
            }
        })
    return jsonify({"code": 0, "logged_in": False})

# ==================== 统计报表 ====================

@app.route('/stats')
def stats_page():
    """任务统计报表页"""
    if not is_logged_in():
        return redirect('/login')
    if session.get('open_id'):
        login_user = {
            'name': session.get('name', ''),
            'avatar_url': session.get('avatar_url', ''),
            'open_id': session.get('open_id', ''),
            'is_admin': session.get('is_admin', 0)
        }
    else:
        session_data = load_session()
        login_user = {
            'name': session_data.get('name', ''),
            'avatar_url': session_data.get('avatar_url', ''),
            'open_id': session_data.get('open_id', ''),
            'is_admin': session_data.get('is_admin', 0)
        } if session_data else None
    return render_template('stats.html', login_user=login_user)

@app.route('/employees')
def employees_page():
    """员工管理页"""
    if not is_logged_in():
        return redirect('/login')
    session_data = load_session()
    if not session_data.get('is_admin'):
        return "无权限访问", 403
    if session.get('open_id'):
        login_user = {
            'name': session.get('name', ''),
            'avatar_url': session.get('avatar_url', ''),
            'open_id': session.get('open_id', ''),
            'is_admin': session.get('is_admin', 0)
        }
    else:
        login_user = {
            'name': session_data.get('name', ''),
            'avatar_url': session_data.get('avatar_url', ''),
            'open_id': session_data.get('open_id', ''),
            'is_admin': session_data.get('is_admin', 0)
        } if session_data else None
    return render_template('employees.html', login_user=login_user)

# ==================== 任务管理 ====================

@app.route('/tasks')
def tasks_page():
    """任务列表页"""
    if not is_logged_in():
        return redirect('/login')
    if session.get('open_id'):
        login_user = {
            'name': session.get('name', ''),
            'avatar_url': session.get('avatar_url', ''),
            'open_id': session.get('open_id', '')
        }
    else:
        session_data = load_session()
        login_user = {
            'name': session_data.get('name', ''),
            'avatar_url': session_data.get('avatar_url', ''),
            'open_id': session_data.get('open_id', '')
        } if session_data else None
    return render_template('tasks.html', login_user=login_user)

@app.route('/tasks/new')
def new_task_page():
    """新建任务页"""
    if not is_logged_in():
        return redirect('/login')
    if session.get('open_id'):
        login_user = {
            'name': session.get('name', ''),
            'avatar_url': session.get('avatar_url', ''),
            'open_id': session.get('open_id', '')
        }
    else:
        session_data = load_session()
        login_user = {
            'name': session_data.get('name', ''),
            'avatar_url': session_data.get('avatar_url', ''),
            'open_id': session_data.get('open_id', '')
        } if session_data else None
    return render_template('new_task.html', login_user=login_user)

def convert_datetime(obj):
    """转换datetime对象为字符串"""
    if obj is None:
        return None
    if isinstance(obj, datetime.datetime):
        return obj.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(obj, datetime.date):
        return obj.strftime('%Y-%m-%d')
    if isinstance(obj, datetime.timedelta):
        return str(obj)
    return obj

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    """获取任务列表"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("""
            SELECT * FROM tasks 
            ORDER BY 
                CASE WHEN status = 4 THEN 1 ELSE 0 END,  -- 未完成的排前面
                FIELD(priority, 1, 2, 3, 4),              -- 按优先级
                COALESCE(due_date, '2099-12-31') ASC,    -- 临近截止的排前面
                created_at DESC
            LIMIT 100
        """)
        tasks = cursor.fetchall()
        cursor.close()
        conn.close()
        # 转换datetime为字符串
        tasks = [{k: convert_datetime(v) for k, v in task.items()} for task in tasks]
        return jsonify({"code": 0, "data": tasks})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/my_tasks', methods=['GET'])
def get_my_tasks():
    """获取当前用户相关的任务（进行中+待审核）"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    open_id = session_data.get('open_id', '')
    
    if not open_id:
        return jsonify({"code": 1, "msg": "未获取到用户信息"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        # 获取当前用户相关的任务：执行人(待执行+进行中)或审核人(待审核)
        # 使用 FIND_IN_SET 支持多执行人/多审核人
        cursor.execute("""
            SELECT t.*, 
                (SELECT COUNT(*) FROM task_completions tc WHERE tc.task_id = t.id) as completed_count,
                (SELECT COUNT(*) FROM task_completions tc WHERE tc.task_id = t.id AND tc.user_id = %s) as my_completed
            FROM tasks t
            WHERE (FIND_IN_SET(%s, t.assignee_id) > 0 AND t.status IN (1, 2))
            OR (FIND_IN_SET(%s, t.reviewer_id) > 0 AND t.status = 3 AND t.review_status = 0)
            ORDER BY 
                CASE WHEN t.status = 4 THEN 1 ELSE 0 END,
                FIELD(t.priority, 1, 2, 3, 4),
                COALESCE(t.due_date, '2099-12-31') ASC,
                t.created_at DESC
            LIMIT 20
        """, (open_id, open_id, open_id))
        tasks = cursor.fetchall()
        cursor.close()
        conn.close()
        
        # 转换datetime为字符串
        tasks = [{k: convert_datetime(v) for k, v in task.items()} for task in tasks]
        
        # 分类：待执行 / 进行中 / 待审核
        pending = [t for t in tasks if t.get('status') == 1]
        in_progress = [t for t in tasks if t.get('status') == 2]
        pending_review = [t for t in tasks if t.get('status') == 3]
        
        return jsonify({
            "code": 0, 
            "data": {
                "pending": pending,
                "in_progress": in_progress,
                "pending_review": pending_review
            }
        })
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/task_stats', methods=['GET'])
def get_task_stats():
    """获取任务统计报表"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        
        # 1. 总览统计
        cursor.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status = 2 THEN 1 ELSE 0 END) as in_progress,
                SUM(CASE WHEN status = 3 AND review_status = 0 THEN 1 ELSE 0 END) as pending_review,
                SUM(CASE WHEN status = 4 AND review_status = 1 THEN 1 ELSE 0 END) as completed,
                SUM(CASE WHEN review_status = 2 THEN 1 ELSE 0 END) as rejected
            FROM tasks
        """)
        overview = cursor.fetchone()
        
        # 2. 按优先级统计
        cursor.execute("""
            SELECT priority, COUNT(*) as count
            FROM tasks WHERE status != 4
            GROUP BY priority ORDER BY priority
        """)
        by_priority = cursor.fetchall()
        
        # 3. 按任务类型统计
        cursor.execute("""
            SELECT task_type, COUNT(*) as count
            FROM tasks WHERE task_type != ''
            GROUP BY task_type ORDER BY count DESC LIMIT 10
        """)
        by_type = cursor.fetchall()
        
        # 4. 执行人任务统计（拆分多执行人，取前10）
        cursor.execute("""
            SELECT assignee_id, assignee_name, status, review_status
            FROM tasks WHERE assignee_name != ''
        """)
        all_tasks_for_assignee = cursor.fetchall()
        
        # 拆分统计
        assignee_stats = {}
        for row in all_tasks_for_assignee:
            names = [n.strip() for n in (row['assignee_name'] or '').split(',') if n.strip()]
            ids = [i.strip() for i in (row['assignee_id'] or '').split(',') if i.strip()]
            task_status = row['status']
            task_completed = 1 if (task_status == 4 and row['review_status'] == 1) else 0
            
            for i, name in enumerate(names):
                if not name:
                    continue
                uid = ids[i] if i < len(ids) else ''
                if name not in assignee_stats:
                    assignee_stats[name] = {'uid': uid, 'count': 0, 'completed': 0}
                assignee_stats[name]['count'] += 1
                assignee_stats[name]['completed'] += task_completed
        
        # 排序取前10
        sorted_assignees = sorted(assignee_stats.items(), key=lambda x: x[1]['count'], reverse=True)[:10]
        by_assignee = [{'assignee_name': name, 'uid': v['uid'], 'count': v['count'], 'completed': v['completed']} 
                       for name, v in sorted_assignees]
        
        # 5. 逾期任务（已过截止日期且未完成）
        cursor.execute("""
            SELECT COUNT(*) as count FROM tasks
            WHERE due_date IS NOT NULL
            AND due_date < CURDATE()
            AND status NOT IN (3, 4)
        """)
        overdue = cursor.fetchone()
        
        # 6. 近7天新建任务数
        cursor.execute("""
            SELECT COUNT(*) as count FROM tasks
            WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
        """)
        created_7d = cursor.fetchone()
        
        # 7. 近7天完成任务数
        cursor.execute("""
            SELECT COUNT(*) as count FROM tasks
            WHERE completed_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
            AND review_status = 1
        """)
        completed_7d = cursor.fetchone()
        
        # 8. 待审核任务列表（详情）
        cursor.execute("""
            SELECT t.id, t.task_no, t.title, t.assignee_name, t.due_date,
                TIMESTAMPDIFF(HOUR, t.completed_at, NOW()) as wait_hours
            FROM tasks t
            WHERE t.status = 3 AND t.review_status = 0
            ORDER BY t.completed_at ASC LIMIT 20
        """)
        pending_review_list = [{k: convert_datetime(v) for k, v in r.items()} for r in cursor.fetchall()]
        
        # 9. 逾期任务列表（详情）
        cursor.execute("""
            SELECT t.id, t.task_no, t.title, t.assignee_name, t.due_date, t.priority
            FROM tasks t
            WHERE t.due_date IS NOT NULL
            AND t.due_date < CURDATE()
            AND t.status NOT IN (3, 4)
            ORDER BY t.due_date ASC LIMIT 20
        """)
        overdue_list = [{k: convert_datetime(v) for k, v in r.items()} for r in cursor.fetchall()]
        
        # 10. 每日任务创建/完成趋势（近30天）
        cursor.execute("""
            SELECT 
                DATE(created_at) as date,
                COUNT(*) as created
            FROM tasks
            WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            GROUP BY DATE(created_at)
            ORDER BY date
        """)
        trend_created = cursor.fetchall()
        
        cursor.execute("""
            SELECT 
                DATE(completed_at) as date,
                COUNT(*) as completed
            FROM tasks
            WHERE completed_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            AND review_status = 1
            GROUP BY DATE(completed_at)
            ORDER BY date
        """)
        trend_completed = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
        # 计算完成率
        total = overview['total'] or 0
        completed = overview['completed'] or 0
        completion_rate = round(completed / total * 100, 1) if total > 0 else 0
        
        return jsonify({
            "code": 0,
            "data": {
                "overview": overview,
                "by_priority": by_priority,
                "by_type": by_type,
                "by_assignee": by_assignee,
                "overdue_count": overdue['count'] if overdue else 0,
                "created_7d": created_7d['count'] if created_7d else 0,
                "completed_7d": completed_7d['count'] if completed_7d else 0,
                "completion_rate": completion_rate,
                "pending_review_list": pending_review_list,
                "overdue_list": overdue_list,
                "trend_created": [{k: str(v) for k, v in r.items()} for r in trend_created],
                "trend_completed": [{k: str(v) for k, v in r.items()} for r in trend_completed]
            }
        })
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks', methods=['POST'])
def create_task():
    """创建任务"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    data = request.json or {}
    session_data = load_session()
    
    # 生成任务编号
    import random
    task_no = f"TK{datetime.datetime.now().strftime('%Y%m%d')}{random.randint(100, 999)}"
    
    # 处理日期时间
    due_date = data.get('due_date') or None
    due_time = data.get('due_time') or None
    remind_at = data.get('remind_at') or None
    repeat_type = data.get('repeat_type') or None
    repeat_interval = int(data.get('repeat_interval', 1))
    repeat_end_date = data.get('repeat_end_date') or None
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO tasks (task_no, title, task_type, description, priority, status,
                assignee_id, assignee_name, reviewer_id, reviewer_name, due_date, due_time, 
                remind_at, remark, created_by, created_by_name, repeat_type, repeat_interval, 
                repeat_end_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(sql, (
            task_no, data.get('title', ''), data.get('task_type', ''), 
            data.get('description', ''), int(data.get('priority', 3)), 1,
            data.get('assignee_id', ''), data.get('assignee_name', ''),
            data.get('reviewer_id', ''), data.get('reviewer_name', ''),
            due_date, due_time, remind_at, data.get('remark', ''),
            session_data.get('open_id', ''), session_data.get('name', ''),
            repeat_type, repeat_interval, repeat_end_date
        ))
        conn.commit()
        task_id = cursor.lastrowid
        
        # 发送任务卡片给执行人
        task_data = {
            'id': task_id,
            'task_no': task_no,
            'title': data.get('title', ''),
            'task_type': data.get('task_type', ''),
            'description': data.get('description', ''),
            'due_date': due_date,
            'due_time': due_time,
            'priority': int(data.get('priority', 3)),
            'assignee_id': data.get('assignee_id', ''),
            'assignee_name': data.get('assignee_name', ''),
            'reviewer_id': data.get('reviewer_id', ''),
            'reviewer_name': data.get('reviewer_name', ''),
            'remark': data.get('remark', '')
        }
        
        # 不再创建时发卡，改为提醒时间发送
        # send_task_card(task_data)
        
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "msg": "创建成功", "task_id": task_id, "task_no": task_no})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks/<int:task_id>', methods=['GET'])
def get_task(task_id):
    """获取单个任务详情"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("""
            SELECT t.*, 
                (SELECT COUNT(*) FROM task_completions tc WHERE tc.task_id = t.id) as completed_count
            FROM tasks t 
            WHERE t.id = %s
        """, (task_id,))
        task = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if task:
            task = {k: convert_datetime(v) for k, v in task.items()}
            return jsonify({"code": 0, "data": task})
        else:
            return jsonify({"code": 1, "msg": "任务不存在"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def update_task(task_id):
    """更新任务"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    data = request.json or {}
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        sql = """
            UPDATE tasks SET 
                status = %s, description = %s, remark = %s, updated_at = NOW()
            WHERE id = %s
        """
        cursor.execute(sql, (
            data.get('status'), data.get('description', ''), 
            data.get('remark', ''), task_id
        ))
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "msg": "更新成功"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def delete_task(task_id):
    """删除任务"""
    if task_id is None:
        return jsonify({"code": 1, "msg": "无效的任务ID"})
    
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"code": 0, "msg": "删除成功"})
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks/<int:task_id>/review', methods=['POST'])
def review_task(task_id):
    """审核任务"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    data = request.json or {}
    action = data.get('action', 1)  # 1=通过 2=驳回
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        if action == 1:
            # 通过审核
            sql = """
                UPDATE tasks SET 
                    review_status = 1, review_remark = %s, reviewed_at = NOW(),
                    status = 3, updated_at = NOW()
                WHERE id = %s
            """
        else:
            # 驳回
            sql = """
                UPDATE tasks SET 
                    review_status = 2, review_remark = %s, reviewed_at = NOW(),
                    status = 2, updated_at = NOW()
                WHERE id = %s
            """
        cursor.execute(sql, (data.get('remark', ''), task_id))
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "msg": "审核完成"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/employees', methods=['GET'])
def get_employees():
    """获取员工列表（从group_members）"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("""
            SELECT DISTINCT open_id, name, avatar_url 
            FROM group_members 
            WHERE open_id IS NOT NULL AND open_id != ''
            ORDER BY name ASC
            LIMIT 100
        """)
        employees = cursor.fetchall()
        cursor.close()
        conn.close()
        return jsonify({"code": 0, "data": employees})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

# ==================== 员工管理 ====================

@app.route('/api/admin/employees', methods=['GET'])
def get_admin_employees():
    """获取所有员工列表（含任务统计、登录状态）"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    if not session_data.get('is_admin'):
        return jsonify({"code": 1, "msg": "无权限"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        
        # 获取所有员工
        cursor.execute("""
            SELECT u.id, u.open_id, u.name, u.avatar_url, u.admin, u.last_login_time, u.created_at,
                (SELECT COUNT(*) FROM tasks t WHERE t.assignee_id LIKE CONCAT('%%', u.open_id, '%%') AND t.status IN (1, 2)) as in_progress_count,
                (SELECT COUNT(*) FROM tasks t WHERE t.assignee_id LIKE CONCAT('%%', u.open_id, '%%') AND t.status = 4 AND t.review_status = 1) as completed_count,
                (SELECT COUNT(*) FROM tasks t WHERE t.assignee_id LIKE CONCAT('%%', u.open_id, '%%') AND t.due_date < CURDATE() AND t.status NOT IN (3, 4)) as overdue_count,
                (SELECT MAX(gm.last_sync_time) FROM group_members gm WHERE gm.open_id = u.open_id) as last_sync_time
            FROM users u
            ORDER BY u.admin DESC, u.name ASC
        """)
        employees = cursor.fetchall()
        
        # 获取最后同步时间（群成员）
        cursor.execute("SELECT MAX(last_sync_time) as last_sync FROM group_members")
        last_sync = cursor.fetchone()
        
        # 处理 datetime 转换
        employees = [{k: convert_datetime(v) for k, v in emp.items()} for emp in employees]
        
        cursor.close()
        conn.close()
        
        return jsonify({
            "code": 0, 
            "data": {
                "employees": employees,
                "last_sync_time": convert_datetime(last_sync['last_sync']) if last_sync else None
            }
        })
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/admin/employees/<int:emp_id>/admin', methods=['PUT'])
def set_employee_admin(emp_id):
    """设置/取消管理员"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    if not session_data.get('is_admin'):
        return jsonify({"code": 1, "msg": "无权限"})
    
    data = request.json or {}
    is_admin = data.get('admin', 0)
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET admin = %s, updated_at = NOW() WHERE id = %s", (is_admin, emp_id))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"code": 0, "msg": "设置成功"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/admin/employees/<int:emp_id>/tasks', methods=['GET'])
def get_employee_tasks(emp_id):
    """获取员工的任务列表"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    if not session_data.get('is_admin'):
        return jsonify({"code": 1, "msg": "无权限"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        # 获取员工信息
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT open_id, name FROM users WHERE id = %s", (emp_id,))
        emp = cursor.fetchone()
        if not emp:
            return jsonify({"code": 1, "msg": "员工不存在"})
        
        open_id = emp['open_id']
        
        # 获取该员工的任务
        cursor.execute("""
            SELECT t.id, t.task_no, t.title, t.status, t.priority, t.due_date, 
                t.review_status, t.created_at, t.completed_at,
                (SELECT COUNT(*) FROM task_completions tc WHERE tc.task_id = t.id) as completed_count,
                (SELECT COUNT(*) FROM task_completions tc WHERE tc.task_id = t.id AND tc.user_id = %s) as my_completed
            FROM tasks t
            WHERE t.assignee_id LIKE CONCAT('%%', %s, '%%')
            ORDER BY t.status ASC, t.due_date ASC
            LIMIT 50
        """, (open_id, open_id))
        tasks = cursor.fetchall()
        tasks = [{k: convert_datetime(v) for k, v in t.items()} for t in tasks]
        
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "data": {"employee": emp, "tasks": tasks}})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/admin/employees/<int:emp_id>/transfer', methods=['POST'])
def transfer_employee_tasks(emp_id):
    """转移员工的任务给其他人"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    if not session_data.get('is_admin'):
        return jsonify({"code": 1, "msg": "无权限"})
    
    data = request.json or {}
    target_open_id = data.get('target_open_id', '').strip()
    target_name = data.get('target_name', '').strip()
    
    if not target_open_id:
        return jsonify({"code": 1, "msg": "请选择接手人"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        
        # 获取原员工信息
        cursor.execute("SELECT open_id, name FROM users WHERE id = %s", (emp_id,))
        emp = cursor.fetchone()
        if not emp:
            return jsonify({"code": 1, "msg": "员工不存在"})
        
        old_open_id = emp['open_id']
        old_name = emp['name']
        old_assignee_id = emp['open_id']
        
        # 找出所有包含该员工的 assignee_id（可能是逗号分隔多人的）
        cursor.execute("""
            SELECT id, assignee_id, assignee_name FROM tasks 
            WHERE assignee_id LIKE CONCAT('%%', %s, '%%')
            AND status IN (1, 2)
        """, (old_open_id,))
        tasks_to_transfer = cursor.fetchall()
        
        transferred = 0
        for task in tasks_to_transfer:
            assignee_ids = [a.strip() for a in task['assignee_id'].split(',') if a.strip()]
            assignee_names = [n.strip() for n in task['assignee_name'].split(',') if n.strip()]
            
            # 替换
            new_assignee_ids = []
            new_assignee_names = []
            for i, oid in enumerate(assignee_ids):
                if oid == old_open_id:
                    new_assignee_ids.append(target_open_id)
                    new_assignee_names.append(target_name)
                else:
                    new_assignee_ids.append(oid)
                    if i < len(assignee_names):
                        new_assignee_names.append(assignee_names[i])
            
            cursor.execute("""
                UPDATE tasks SET assignee_id = %s, assignee_name = %s, updated_at = NOW()
                WHERE id = %s
            """, (','.join(new_assignee_ids), ','.join(new_assignee_names), task['id']))
            transferred += 1
        
        # 清空该员工的完成记录
        cursor.execute("DELETE FROM task_completions WHERE user_id = %s", (old_open_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "msg": f"已转移 {transferred} 个任务给 {target_name}"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/admin/employees/<int:emp_id>', methods=['DELETE'])
def delete_employee(emp_id):
    """删除员工（仅移除映射，保留任务记录）"""
    if not is_logged_in():
        return jsonify({"code": 1, "msg": "未登录"})
    
    session_data = load_session()
    if not session_data.get('is_admin'):
        return jsonify({"code": 1, "msg": "无权限"})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = %s", (emp_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"code": 0, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

# ==================== 循环任务自动创建 ====================

def create_next_repeat_task(completed_task, cursor):
    """审核通过后，自动创建下一次循环任务"""
    repeat_type = completed_task.get('repeat_type')
    if not repeat_type:
        return None
    
    repeat_interval = completed_task.get('repeat_interval', 1)
    repeat_end_date = completed_task.get('repeat_end_date')
    
    # 计算新的截止日期
    current_due_date = completed_task.get('due_date')
    if not current_due_date:
        return None
    
    import datetime as dt
    try:
        due_dt = dt.datetime.strptime(str(current_due_date), '%Y-%m-%d')
    except:
        return None
    
    # 检查是否超过结束日期
    if repeat_end_date:
        try:
            end_dt = dt.datetime.strptime(str(repeat_end_date), '%Y-%m-%d')
            if due_dt >= end_dt:
                # 已达到结束日期，不再创建
                return None
        except:
            pass
    
    # 根据repeat_type计算下次日期
    if repeat_type == 'daily':
        next_due_dt = due_dt + dt.timedelta(days=repeat_interval)
    elif repeat_type == 'weekly':
        next_due_dt = due_dt + dt.timedelta(weeks=repeat_interval)
    elif repeat_type == 'monthly':
        # 按月计算
        next_month = due_dt.month + repeat_interval
        next_year = due_dt.year + (next_month - 1) // 12
        next_month = (next_month - 1) % 12 + 1
        # 处理该月没有31号的情况
        import calendar
        last_day = calendar.monthrange(next_year, next_month)[1]
        next_day = min(due_dt.day, last_day)
        next_due_dt = dt.datetime(next_year, next_month, next_day)
    else:
        return None
    
    next_due_date = next_due_dt.strftime('%Y-%m-%d')
    
    # 计算新的提醒时间（默认截止日早上8点）
    next_remind_dt = next_due_dt.replace(hour=8, minute=0, second=0)
    next_remind_at = next_remind_dt.strftime('%Y-%m-%d %H:%M:%S')
    
    # 生成新任务编号
    import random
    new_task_no = f"TK{next_due_dt.strftime('%Y%m%d')}{random.randint(100, 999)}"
    
    # 插入新任务
    sql = """
        INSERT INTO tasks (task_no, title, task_type, description, priority, status,
            assignee_id, assignee_name, reviewer_id, reviewer_name, due_date, due_time, 
            remind_at, remark, created_by, created_by_name, repeat_type, repeat_interval, 
            repeat_end_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    cursor.execute(sql, (
        new_task_no,
        completed_task.get('title', ''),
        completed_task.get('task_type', ''),
        completed_task.get('description', ''),
        completed_task.get('priority', 3),
        1,  # status = 待执行
        completed_task.get('assignee_id', ''),
        completed_task.get('assignee_name', ''),
        completed_task.get('reviewer_id', ''),
        completed_task.get('reviewer_name', ''),
        next_due_date,
        completed_task.get('due_time', ''),
        next_remind_at,
        completed_task.get('remark', ''),
        completed_task.get('created_by', ''),
        completed_task.get('created_by_name', ''),
        repeat_type,
        repeat_interval,
        repeat_end_date
    ))
    new_task_id = cursor.lastrowid
    print(f"循环任务自动创建成功: {new_task_no}, 下次截止日期: {next_due_date}")
    return new_task_id

# ==================== 任务回调处理 ====================

def process_task_callback_simple(data):
    """从webhook调用的任务卡片处理（简化版）"""
    event_data = data.get('event', {})
    action_data = event_data.get('action', {})
    value = action_data.get('value', {})
    
    action = value.get('action', '')
    task_id = value.get('task_id')
    
    if not task_id:
        return jsonify({"toast": {"type": "error", "content": "无任务ID"}})
    
    conn = get_db_connection()
    if not conn:
        return jsonify({"toast": {"type": "error", "content": "数据库连接失败"}})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
        task = cursor.fetchone()
        
        if not task:
            return jsonify({"toast": {"type": "error", "content": "任务不存在"}})
        
        task_title = task.get('title', '')
        task_no = task.get('task_no', '')
        
        if action == 'postpone':
            # 推迟执行 - 状态改为进行中，只更新数据库不更新卡片
            cursor.execute("UPDATE tasks SET status = 2, updated_at = NOW() WHERE id = %s", (task_id,))
            conn.commit()
            
            return jsonify({
                "toast": {"type": "success", "content": "已推迟执行"}
            })
        
        elif action == 'complete':
            # 获取当前操作人信息
            operator = event_data.get('operator', {})
            user_id = operator.get('open_id', '')
            user_name = operator.get('name', '')
            
            if not user_id:
                return jsonify({"toast": {"type": "error", "content": "无法获取用户信息"}})
            
            assignee_ids = task.get('assignee_id', '')
            assignee_list = [aid.strip() for aid in assignee_ids.split(',') if aid.strip()]
            
            # 检查此人是否在执行人列表中
            if user_id not in assignee_list:
                return jsonify({"toast": {"type": "error", "content": "您不是该任务的执行人"}})
            
            # 检查是否已经完成过
            cursor.execute("SELECT * FROM task_completions WHERE task_id = %s AND user_id = %s", (task_id, user_id))
            if cursor.fetchone():
                return jsonify({"toast": {"type": "error", "content": "您已完成过该任务"}})
            
            # 记录完成状态
            cursor.execute("INSERT INTO task_completions (task_id, user_id, user_name) VALUES (%s, %s, %s)", (task_id, user_id, user_name))
            
            # 检查完成进度
            cursor.execute("SELECT COUNT(*) as cnt FROM task_completions WHERE task_id = %s", (task_id,))
            completed_count = cursor.fetchone()['cnt']
            total_count = len(assignee_list)
            
            # 获取所有执行人姓名用于显示
            assignee_names = task.get('assignee_name', '')
            
            if completed_count >= total_count:
                # 全部完成 - 状态改为待审核，发送审核卡片
                cursor.execute("UPDATE tasks SET status = 3, updated_at = NOW(), completed_at = NOW() WHERE id = %s", (task_id,))
                conn.commit()
                
                # 重新获取任务信息发送审核卡片
                cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
                task = cursor.fetchone()
                send_review_card(task)
                
                updated_card = {
                    "header": {
                        "title": {"tag": "plain_text", "content": f"✅ 已完成：{task_title}"},
                        "template": "green"
                    },
                    "elements": [
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"任务编号：{task_no}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"执行人：{assignee_names}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"完成进度：{completed_count}/{total_count}（全部完成）"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": "状态：已提交审核"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"审核人：{task.get('reviewer_name', '')}"}}
                    ]
                }
                
                return jsonify({
                    "toast": {"type": "success", "content": f"全部完成，已提交审核"},
                    "card": {"type": "raw", "data": updated_card}
                })
            else:
                # 部分完成 - 保持进行中状态
                conn.commit()
                
                updated_card = {
                    "header": {
                        "title": {"tag": "plain_text", "content": f"✅ 已完成：{task_title}"},
                        "template": "green"
                    },
                    "elements": [
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"任务编号：{task_no}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"执行人：{assignee_names}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"完成进度：{completed_count}/{total_count}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": "状态：等待其他人完成"}}
                    ]
                }
                
                return jsonify({
                    "toast": {"type": "success", "content": f"已完成（{completed_count}/{total_count}），等待其他人完成"},
                    "card": {"type": "raw", "data": updated_card}
                })
        
        elif action in ['approve', 'reject']:
            # 审核通过/驳回
            action_result = 1 if action == 'approve' else 2
            
            # 获取审核人信息
            operator = event_data.get('operator', {})
            reviewer_open_id = operator.get('open_id', '')
            reviewer_name = operator.get('name', '')
            
            # 获取驳回原因
            review_remark = value.get('remark', '') or ''
            
            # 保存审核记录
            cursor.execute("""
                INSERT INTO task_reviews (task_id, reviewer_id, reviewer_name, action, remark)
                VALUES (%s, %s, %s, %s, %s)
            """, (task_id, reviewer_open_id, reviewer_name, action_result, review_remark))
            
            if action == 'approve':
                cursor.execute("UPDATE tasks SET review_status = 1, reviewed_at = NOW(), status = 4, updated_at = NOW() WHERE id = %s", (task_id,))
                conn.commit()
                # 自动创建下一次循环任务
                create_next_repeat_task(task, cursor)
                conn.commit()
            else:
                # 驳回：清空审核信息，状态改为进行中（继续执行），并发送通知卡片给执行人
                # 清空审核信息：review_status=0, review_remark='', reviewed_at=NULL
                # 同时清空完成记录，让所有人重新做
                cursor.execute("DELETE FROM task_completions WHERE task_id = %s", (task_id,))
                cursor.execute("""
                    UPDATE tasks SET 
                        review_status = 0, 
                        review_remark = '', 
                        reviewed_at = NULL, 
                        status = 2, 
                        updated_at = NOW() 
                    WHERE id = %s
                """, (task_id,))
                conn.commit()
                
                # 重新获取任务信息，发送驳回通知
                cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
                task_for_notify = cursor.fetchone()
                if task_for_notify:
                    send_reject_card(task_for_notify, reviewer_name, review_remark)
            
            action_text = "通过" if action == 'approve' else "驳回"
            
            # 获取任务描述
            task_description = task.get('description', '') or ''
            
            if action == 'approve':
                # 审核通过：显示任务标题和内容
                updated_card = {
                    "header": {
                        "title": {"tag": "plain_text", "content": f"✅ 审核通过：{task_title}"},
                        "template": "green"
                    },
                    "elements": [
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"📝 任务内容：{task_description[:200]}"}}
                    ]
                }
            else:
                # 审核驳回
                updated_card = {
                    "header": {
                        "title": {"tag": "plain_text", "content": f"❌ 审核驳回：{task_title}"},
                        "template": "red"
                    },
                    "elements": [
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"任务编号：{task_no}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"审核结果：{action_text}"}},
                        {"tag": "div", "text": {"tag": "plain_text", "content": f"驳回原因：{review_remark or '无'}"}}
                    ]
                }
            
            return jsonify({
                "toast": {"type": "success", "content": f"审核{action_text}成功"},
                "card": {"type": "raw", "data": updated_card}
            })
        
        cursor.close()
        conn.close()
        return jsonify({"toast": {"type": "success", "content": "处理成功"}})
        
    except Exception as e:
        print(f"处理任务回调失败: {e}")
        return jsonify({"toast": {"type": "error", "content": str(e)}})

# ==================== 定时任务调度器 ====================

def run_schedule_scheduler():
    """运行定时任务调度器（后台线程）"""
    def job():
        """定时发送任务提醒"""
        try:
            with app.app_context():
                conn = get_db_connection()
                if not conn:
                    return
                try:
                    cursor = conn.cursor(pymysql.cursors.DictCursor)
                    # 查找需要提醒的任务（提醒时间已过且未完成）
                    cursor.execute("""
                        SELECT * FROM tasks 
                        WHERE remind_at IS NOT NULL 
                        AND remind_at <= NOW()
                        AND status IN (1, 2)
                        AND (last_remind_at IS NULL OR last_remind_at < DATE_SUB(NOW(), INTERVAL 1 DAY))
                        LIMIT 20
                    """)
                    tasks = cursor.fetchall()
                    
                    for task in tasks:
                        result = send_task_reminder(task)
                        if result.get('code') == 0:
                            cursor.execute("UPDATE tasks SET last_remind_at = NOW() WHERE id = %s", (task['id'],))
                            conn.commit()
                            print(f"发送任务提醒成功: {task.get('title')}")
                finally:
                    cursor.close()
                    conn.close()
        except Exception as e:
            print(f"定时发送提醒失败: {e}")
    
    # 每隔1分钟检查一次，到达任务提醒时间则发送
    schedule.every(1).minutes.do(job)
    
    # ==================== 每日任务汇总推送（下午6点）====================
    def send_daily_summary():
        """发送每日任务汇总给所有管理员"""
        try:
            with app.app_context():
                conn = get_db_connection()
                if not conn:
                    return
                try:
                    cursor = conn.cursor(pymysql.cursors.DictCursor)
                    
                    # 今日日期
                    today = datetime.datetime.now().strftime('%Y-%m-%d')
                    tomorrow = (datetime.datetime.now() + datetime.timedelta(days=1)).strftime('%Y-%m-%d')
                    
                    # 1. 今日概况
                    cursor.execute("""
                        SELECT COUNT(*) as total,
                            SUM(CASE WHEN DATE(created_at) = CURDATE() THEN 1 ELSE 0 END) as created_today,
                            SUM(CASE WHEN DATE(completed_at) = CURDATE() AND review_status = 1 THEN 1 ELSE 0 END) as completed_today,
                            SUM(CASE WHEN status = 3 AND review_status = 0 THEN 1 ELSE 0 END) as pending_review,
                            SUM(CASE WHEN due_date < CURDATE() AND status NOT IN (3, 4) THEN 1 ELSE 0 END) as overdue
                        FROM tasks
                    """)
                    overview = cursor.fetchone()
                    
                    # 2. 今日已完成任务清单
                    cursor.execute("""
                        SELECT task_no, title, assignee_name, reviewer_name
                        FROM tasks
                        WHERE DATE(completed_at) = CURDATE() AND review_status = 1
                        ORDER BY completed_at DESC LIMIT 20
                    """)
                    completed_today = cursor.fetchall()
                    
                    # 3. 执行人今日完成数/进行中数
                    cursor.execute("""
                        SELECT assignee_name,
                            SUM(CASE WHEN DATE(completed_at) = CURDATE() AND review_status = 1 THEN 1 ELSE 0 END) as completed_today,
                            SUM(CASE WHEN status IN (1, 2) THEN 1 ELSE 0 END) as in_progress
                        FROM tasks WHERE assignee_name != '' AND assignee_name IS NOT NULL
                        GROUP BY assignee_name
                        ORDER BY completed_today DESC LIMIT 10
                    """)
                    assignee_stats = cursor.fetchall()
                    
                    # 4. 逾期任务清单
                    cursor.execute("""
                        SELECT task_no, title, assignee_name, due_date
                        FROM tasks
                        WHERE due_date < CURDATE() AND status NOT IN (3, 4)
                        ORDER BY due_date ASC LIMIT 10
                    """)
                    overdue_list = cursor.fetchall()
                    
                    # 5. 待审核任务（超过2小时的）
                    cursor.execute("""
                        SELECT task_no, title, assignee_name,
                            TIMESTAMPDIFF(HOUR, completed_at, NOW()) as wait_hours
                        FROM tasks
                        WHERE status = 3 AND review_status = 0
                        AND TIMESTAMPDIFF(HOUR, completed_at, NOW()) >= 2
                        ORDER BY completed_at ASC LIMIT 10
                    """)
                    pending_review_list = cursor.fetchall()
                    
                    # 6. 明日到期任务
                    cursor.execute("""
                        SELECT task_no, title, assignee_name, due_date
                        FROM tasks
                        WHERE due_date = DATE_ADD(CURDATE(), INTERVAL 1 DAY)
                        AND status NOT IN (3, 4)
                        ORDER BY due_date ASC LIMIT 10
                    """)
                    tomorrow_list = cursor.fetchall()
                    
                    # 7. 获取所有管理员用户
                    cursor.execute("SELECT open_id FROM users WHERE admin = 1")
                    admins = cursor.fetchall()
                    
                    cursor.close()
                    conn.close()
                    
                    # 构建卡片
                    card = {
                        "header": {
                            "title": {"tag": "plain_text", "content": f"📊 每日任务汇总 {today}"},
                            "template": "blue"
                        },
                        "elements": [
                            {"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"📈 今日概况"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"• 新建任务：{overview['created_today'] or 0}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"• 完成任务：{overview['completed_today'] or 0}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"• 当前待审核：{overview['pending_review'] or 0}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"• 当前逾期：{overview['overdue'] or 0}"}},
                        ]
                    }
                    
                    # 今日已完成任务
                    if completed_today:
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}})
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": f"✅ 今日已完成（{len(completed_today)}）"}})
                        for t in completed_today[:10]:
                            card["elements"].append({
                                "tag": "div",
                                "text": {"tag": "plain_text", "content": f"• {t['title'] or t['task_no']}｜{t['assignee_name']}"}
                            })
                    
                    # 执行人进度
                    if assignee_stats:
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}})
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "👥 执行人进度"}})
                        for a in assignee_stats[:5]:
                            ct = a['completed_today'] or 0
                            ip = a['in_progress'] or 0
                            card["elements"].append({
                                "tag": "div",
                                "text": {"tag": "plain_text", "content": f"• {a['assignee_name']}：今日完成 {ct} / 进行中 {ip}"}
                            })
                    
                    # 需要关注
                    if overdue_list or pending_review_list:
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}})
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "⚠️ 需要关注"}})
                        if overdue_list:
                            for t in overdue_list[:5]:
                                card["elements"].append({
                                    "tag": "div",
                                    "text": {"tag": "plain_text", "content": f"🔴 逾期：{t['title'] or t['task_no']}（{t['assignee_name']}）截止{t['due_date']}"}
                                })
                        if pending_review_list:
                            for t in pending_review_list[:5]:
                                card["elements"].append({
                                    "tag": "div",
                                    "text": {"tag": "plain_text", "content": f"🟡 待审核：{t['title'] or t['task_no']}（{t['assignee_name']}）已等{t['wait_hours']}小时"}
                                })
                    
                    # 明日到期
                    if tomorrow_list:
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}})
                        card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": f"📋 明日到期（{len(tomorrow_list)}）"}})
                        for t in tomorrow_list[:5]:
                            card["elements"].append({
                                "tag": "div",
                                "text": {"tag": "plain_text", "content": f"• {t['title'] or t['task_no']}｜{t['assignee_name']}"}
                            })
                    
                    card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "━━━━━━━━━━━━━━━━"}})
                    card["elements"].append({"tag": "div", "text": {"tag": "plain_text", "content": "📍 由系统每日18:00自动推送"}})
                    
                    # 发送给每个管理员
                    for admin in admins:
                        open_id = admin['open_id']
                        if open_id:
                            result = send_card_message(open_id, card)
                            print(f"发送日报给管理员 {open_id}: {result.get('msg', '')}")
                    
                finally:
                    cursor.close()
                    conn.close()
        except Exception as e:
            print(f"发送每日汇总失败: {e}")
    
    # 每天下午6点发送日报
    schedule.every().day.at("18:00").do(send_daily_summary)
    
    print("定时任务调度器已启动（每分钟检查提醒 + 每天18:00发送日报）")
    
    while True:
        schedule.run_pending()
        time.sleep(30)

def start_schedule_scheduler():
    """启动定时任务调度器（后台线程）"""
    scheduler_thread = threading.Thread(target=run_schedule_scheduler, daemon=True)
    scheduler_thread.start()
    print(f"定时任务调度器线程已启动，线程ID: {scheduler_thread.name}")

# ==================== 任务提醒 ====================

def send_task_card(task):
    """发送新任务卡片给执行人（创建任务时触发）"""
    assignee_id = task.get('assignee_id')
    if not assignee_id:
        print(f"发送任务卡片失败：无执行人, task_id={task.get('id')}")
        return {"code": 1, "msg": "无执行人"}
    
    task_no = task.get('task_no', '')
    title = task.get('title', '')
    due_date = task.get('due_date', '') or ''
    due_time = task.get('due_time', '') or ''
    task_type = task.get('task_type', '') or '普通'
    description = task.get('description', '') or '无'
    remark = task.get('remark', '') or '无'
    priority = task.get('priority', 3)
    
    # 根据优先级选择颜色
    template = "red" if priority == 1 else ("orange" if priority == 2 else "blue")
    
    card = {
        "header": {
            "title": {"tag": "plain_text", "content": f"📋 新任务：{title}"},
            "template": template
        },
        "elements": [
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📌 任务编号：{task_no}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📝 任务类型：{task_type}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📝 任务描述：{description[:100]}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"⏰ 截止时间：{due_date} {due_time}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📎 备注：{remark[:100]}"}},
            {
                "tag": "column_set",
                "flex_mode": "flow",
                "columns": [
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "⏰ 推迟执行"}, "type": "default", "value": {"action": "postpone", "task_id": task.get('id')}, "disabled": False}
                        ]
                    },
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 已完成"}, "type": "primary", "value": {"action": "complete", "task_id": task.get('id')}, "disabled": False}
                        ]
                    }
                ]
            }
        ]
    }
    
    result = send_card_message(assignee_id, card)
    print(f"发送新任务卡片: task_id={task.get('id')}, assignee={assignee_id}, result={result}")
    return result

def send_task_reminder(task):
    """发送任务提醒卡片给执行人（定时任务触发）"""
    assignee_ids = task.get('assignee_id', '')
    if not assignee_ids:
        return {"code": 1, "msg": "无执行人"}
    
    # 支持逗号分隔的多个执行人
    assignee_list = [aid.strip() for aid in assignee_ids.split(',') if aid.strip()]
    if not assignee_list:
        return {"code": 1, "msg": "无执行人"}
    
    task_no = task.get('task_no', '')
    title = task.get('title', '')
    due_date = task.get('due_date', '')
    due_time = task.get('due_time', '')
    task_type = task.get('task_type', '')
    assignee_name = task.get('assignee_name', '')
    
    # 构建卡片内容
    card = {
        "header": {
            "title": {"tag": "plain_text", "content": f"📋 任务提醒：{title}"},
            "template": "red" if task.get('priority') == 1 else "blue"
        },
        "elements": [
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📋 任务编号：{task_no}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"👤 执行人：{assignee_name}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📁 任务类型：{task_type}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"⏰ 截止时间：{due_date} {due_time if due_time else ''}"}},
            {
                "tag": "column_set",
                "flex_mode": "flow",
                "columns": [
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "⏰ 推迟执行"}, "type": "default", "value": {"action": "postpone", "task_id": task.get('id')}}
                        ]
                    },
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 已完成"}, "type": "primary", "value": {"action": "complete", "task_id": task.get('id')}}
                        ]
                    }
                ]
            }
        ]
    }
    
    # 给每个执行人都发送
    results = []
    for open_id in assignee_list:
        result = send_card_message(open_id, card)
        results.append(result)
    return {"code": 0, "results": results}

def send_reject_card(task, reviewer_name, remark):
    """发送驳回通知卡片给执行人"""
    assignee_ids = task.get('assignee_id', '')
    if not assignee_ids:
        return {"code": 1, "msg": "无执行人"}
    
    assignee_list = [aid.strip() for aid in assignee_ids.split(',') if aid.strip()]
    if not assignee_list:
        return {"code": 1, "msg": "无执行人"}
    
    title = task.get('title', '')
    description = task.get('description', '') or '无'
    
    card = {
        "header": {
            "title": {"tag": "plain_text", "content": f"❌ 任务被驳回：{title}"},
            "template": "red"
        },
        "elements": [
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📝 任务内容：{description[:200]}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"👤 驳回人：{reviewer_name}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📋 驳回原因：{remark}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": "请修改后重新提交审核"}},
            {
                "tag": "column_set",
                "flex_mode": "flow",
                "columns": [
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "⏰ 推迟执行"}, "type": "default", "value": {"action": "postpone", "task_id": task.get('id')}, "disabled": False}
                        ]
                    },
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 重新提交"}, "type": "primary", "value": {"action": "complete", "task_id": task.get('id')}, "disabled": False}
                        ]
                    }
                ]
            }
        ]
    }
    
    results = []
    for open_id in assignee_list:
        result = send_card_message(open_id, card)
        results.append(result)
    print(f"发送驳回通知给执行人: {assignee_list}, 结果: {results}")
    return {"code": 0, "results": results}

def send_review_card(task):
    """发送审核卡片给审核人"""
    reviewer_ids = task.get('reviewer_id', '')
    if not reviewer_ids:
        return {"code": 1, "msg": "无审核人"}
    
    reviewer_list = [rid.strip() for rid in reviewer_ids.split(',') if rid.strip()]
    if not reviewer_list:
        return {"code": 1, "msg": "无审核人"}
    
    task_no = task.get('task_no', '')
    title = task.get('title', '')
    assignee_name = task.get('assignee_name', '')
    description = task.get('description', '') or '无'
    remark = task.get('remark', '') or '无'
    
    card = {
        "header": {
            "title": {"tag": "plain_text", "content": f"📝 任务待审核：{title}"},
            "template": "green"
        },
        "elements": [
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📋 任务编号：{task_no}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"👤 执行人：{assignee_name}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📝 任务描述：{description[:100]}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": f"📎 执行备注：{remark[:100]}"}},
            {"tag": "div", "text": {"tag": "plain_text", "content": "请审核执行人的任务完成情况"}},
            {
                "tag": "column_set",
                "flex_mode": "flow",
                "columns": [
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 通过"}, "type": "primary", "value": {"action": "approve", "task_id": task.get('id')}, "disabled": False}
                        ]
                    },
                    {
                        "tag": "column",
                        "width": "auto",
                        "weight": 1,
                        "vertical_align": "top",
                        "elements": [
                            {"tag": "button", "text": {"tag": "plain_text", "content": "❌ 驳回"}, "type": "default", "value": {"action": "reject", "task_id": task.get('id')}, "disabled": False}
                        ]
                    }
                ]
            }
        ]
    }
    
    results = []
    for open_id in reviewer_list:
        result = send_card_message(open_id, card)
        results.append(result)
    return {"code": 0, "results": results}

@app.route('/api/tasks/send_reminders', methods=['POST'])
def send_task_reminders():
    """手动触发发送提醒（可由定时任务调用）"""
    conn = get_db_connection()
    if not conn:
        return jsonify({"code": 1, "msg": "数据库连接失败"})
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        # 查找需要提醒的任务（提醒时间已过且未完成）
        cursor.execute("""
            SELECT * FROM tasks 
            WHERE remind_at IS NOT NULL 
            AND remind_at <= NOW()
            AND status IN (1, 2)
            AND (last_remind_at IS NULL OR last_remind_at < DATE_SUB(NOW(), INTERVAL 1 DAY))
            LIMIT 20
        """)
        tasks = cursor.fetchall()
        
        sent_count = 0
        for task in tasks:
            result = send_task_reminder(task)
            if result.get('code') == 0:
                # 更新最后提醒时间
                cursor.execute("UPDATE tasks SET last_remind_at = NOW() WHERE id = %s", (task['id'],))
                conn.commit()
                sent_count += 1
        
        cursor.close()
        conn.close()
        
        return jsonify({"code": 0, "msg": f"已发送 {sent_count} 个提醒"})
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)})

@app.route('/api/tasks/process_callback', methods=['POST'])
def process_task_callback():
    """处理任务卡片的回调"""
    data = request.json or {}
    
    # 解析回调数据
    event_type = data.get('type') or data.get('header', {}).get('event_type', '')
    
    if event_type == 'card.action.trigger':
        event_data = data.get('event', {})
        action_data = event_data.get('action', {})
        value = action_data.get('value', {})
        
        action = value.get('action', '')
        task_id = value.get('task_id')
        
        if not task_id:
            return jsonify({"code": 1, "msg": "无任务ID"})
        
        conn = get_db_connection()
        if not conn:
            return jsonify({"code": 1, "msg": "数据库连接失败"})
        
        try:
            cursor = conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
            task = cursor.fetchone()
            
            if not task:
                return jsonify({"code": 1, "msg": "任务不存在"})
            
            if action == 'postpone':
                # 推迟执行 - 状态改为进行中，只更新数据库不更新卡片
                cursor.execute("UPDATE tasks SET status = 2, updated_at = NOW() WHERE id = %s", (task_id,))
                conn.commit()
                
                return jsonify({
                    "toast": {"type": "success", "content": "已推迟执行"}
                })
            
            elif action == 'complete':
                # 获取当前操作人信息
                operator = data.get('operator', {})
                user_id = operator.get('open_id', '')
                user_name = operator.get('name', '')
                
                if not user_id:
                    return jsonify({"code": 1, "msg": "无法获取用户信息"})
                
                assignee_ids = task.get('assignee_id', '')
                assignee_list = [aid.strip() for aid in assignee_ids.split(',') if aid.strip()]
                
                if user_id not in assignee_list:
                    return jsonify({"code": 1, "msg": "您不是该任务的执行人"})
                
                # 检查是否已经完成过
                cursor.execute("SELECT * FROM task_completions WHERE task_id = %s AND user_id = %s", (task_id, user_id))
                if cursor.fetchone():
                    return jsonify({"code": 1, "msg": "您已完成过该任务"})
                
                # 记录完成状态
                cursor.execute("INSERT INTO task_completions (task_id, user_id, user_name) VALUES (%s, %s, %s)", (task_id, user_id, user_name))
                
                # 检查完成进度
                cursor.execute("SELECT COUNT(*) as cnt FROM task_completions WHERE task_id = %s", (task_id,))
                completed_count = cursor.fetchone()['cnt']
                total_count = len(assignee_list)
                assignee_names = task.get('assignee_name', '')
                
                if completed_count >= total_count:
                    # 全部完成
                    cursor.execute("UPDATE tasks SET status = 3, updated_at = NOW(), completed_at = NOW() WHERE id = %s", (task_id,))
                    conn.commit()
                    
                    cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
                    task = cursor.fetchone()
                    send_review_card(task)
                    
                    updated_card = {
                        "header": {
                            "title": {"tag": "plain_text", "content": f"✅ 已完成：{task.get('title', '')}"},
                            "template": "green"
                        },
                        "elements": [
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"执行人：{assignee_names}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"完成进度：{completed_count}/{total_count}（全部完成）"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": "状态：已提交审核"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"审核人：{task.get('reviewer_name', '')}"}}
                        ]
                    }
                    return jsonify({"code": 0, "msg": "全部完成，已提交审核", "card": {"type": "raw", "data": updated_card}})
                else:
                    conn.commit()
                    updated_card = {
                        "header": {
                            "title": {"tag": "plain_text", "content": f"✅ 已完成：{task.get('title', '')}"},
                            "template": "green"
                        },
                        "elements": [
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"执行人：{assignee_names}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": f"完成进度：{completed_count}/{total_count}"}},
                            {"tag": "div", "text": {"tag": "plain_text", "content": "状态：等待其他人完成"}}
                        ]
                    }
                    return jsonify({"code": 0, "msg": f"已完成（{completed_count}/{total_count}），等待其他人", "card": {"type": "raw", "data": updated_card}})
            
            elif action in ['approve', 'reject']:
                # 审核通过/驳回
                action_result = 1 if action == 'approve' else 2
                
                # 获取驳回原因
                review_remark = value.get('remark', '') or ''
                
                # 保存审核记录
                cursor.execute("""
                    INSERT INTO task_reviews (task_id, reviewer_id, reviewer_name, action, remark)
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    task_id, 
                    data.get('operator', {}).get('open_id', ''),
                    data.get('operator', {}).get('name', ''),
                    action_result,
                    review_remark
                ))
                
                if action == 'approve':
                    cursor.execute("UPDATE tasks SET review_status = 1, reviewed_at = NOW(), status = 4, updated_at = NOW() WHERE id = %s", (task_id,))
                    conn.commit()
                    # 自动创建下一次循环任务
                    create_next_repeat_task(task, cursor)
                    conn.commit()
                else:
                    # 驳回：清空审核信息，状态改为进行中（继续执行），并发送通知卡片给执行人
                    # 同时清空完成记录，让所有人重新做
                    cursor.execute("DELETE FROM task_completions WHERE task_id = %s", (task_id,))
                    cursor.execute("""
                        UPDATE tasks SET 
                            review_status = 0, 
                            review_remark = '', 
                            reviewed_at = NULL, 
                            status = 2, 
                            updated_at = NOW() 
                        WHERE id = %s
                    """, (task_id,))
                    conn.commit()
                    
                    # 重新获取任务信息，发送驳回通知
                    cursor.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
                    task_for_notify = cursor.fetchone()
                    if task_for_notify:
                        reviewer_name = data.get('operator', {}).get('name', '审核人')
                        send_reject_card(task_for_notify, reviewer_name, review_remark)
                
                action_text = "通过" if action == 'approve' else "驳回"
                return jsonify({
                    "toast": {"type": "success", "content": f"审核{action_text}成功"}
                })
            
            cursor.close()
            conn.close()
            return jsonify({"code": 0, "msg": "处理成功"})
            
        except Exception as e:
            return jsonify({"code": 1, "msg": str(e)})
    
    return jsonify({"code": 0, "msg": "ok"})

if __name__ == '__main__':
    # 启动定时任务调度器（仅在主进程运行，避免debug模式下reloader导致重复执行）
    start_schedule_scheduler()
    print("🚀 服务启动: http://localhost:5000")
    print("📝 配置页面: http://localhost:5000/admin")
    app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
import json

def save_click(value):
    with open("/root/www/feishu/last_click.json", "w") as f:
        json.dump({"value": value, "time": datetime.datetime.now().strftime("%H:%M:%S")}, f)

def get_click():
    try:
        with open("/root/www/feishu/last_click.json", "r") as f:
            return json.load(f)
    except:
        return None

