# 坦桑尼亚你鲜有限公司 · 罗非鱼全流程生态渔场管理系统（Web 最终稳定版）
import sqlite3
import os
import shutil
from datetime import datetime, timedelta
import hashlib
import pandas as pd
from flask import Flask, render_template_string, request, redirect, url_for, session
from functools import wraps
import matplotlib.pyplot as plt
import io
import base64

app = Flask(__name__)
app.secret_key = 'your_secret_key_change_me'
app.config['SESSION_PERMANENT'] = False

# ------------------------- 数据库初始化 -------------------------
def init_db():
    conn = sqlite3.connect('fish_farm.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS parent (id INTEGER PRIMARY KEY AUTOINCREMENT, pond_no TEXT NOT NULL, male_count INTEGER, female_count INTEGER, release_date DATE, death_count INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS seedling (id INTEGER PRIMARY KEY AUTOINCREMENT, record_date DATE NOT NULL, pond_no TEXT NOT NULL, seedling_count INTEGER, total_daily INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS nursing (id INTEGER PRIMARY KEY AUTOINCREMENT, pond_no TEXT NOT NULL, release_date DATE, release_count INTEGER, release_weight REAL, stage TEXT, feed_type TEXT, feed_amount REAL, nursing_days INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS cages (id INTEGER PRIMARY KEY AUTOINCREMENT, cage_no TEXT NOT NULL, area TEXT, location TEXT, first_release_date DATE, first_release_count INTEGER, first_release_weight REAL, batch TEXT, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS stocking (id INTEGER PRIMARY KEY AUTOINCREMENT, cage_no TEXT NOT NULL, stocking_date DATE, species TEXT, quantity INTEGER, size REAL, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS feeding (id INTEGER PRIMARY KEY AUTOINCREMENT, cage_no TEXT NOT NULL, feed_date DATE, feed_type TEXT, feed_amount_pack REAL, feed_amount_kg REAL, conversion_rate REAL, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS water_quality (id INTEGER PRIMARY KEY AUTOINCREMENT, cage_no TEXT NOT NULL, record_date TEXT, temperature REAL, oxygen REAL, ph REAL, ammonia_nitrogen REAL, status TEXT, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS harvest (id INTEGER PRIMARY KEY AUTOINCREMENT, cage_no TEXT NOT NULL, harvest_date DATE, output_kg REAL, average_weight REAL, total_stocking INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS cost_settings (id INTEGER PRIMARY KEY AUTOINCREMENT, feed_price REAL DEFAULT 0, fry_price REAL DEFAULT 0, labor_month REAL DEFAULT 0, electricity_month REAL DEFAULT 0, other_month REAL DEFAULT 0, update_time DATE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, real_name TEXT, created_time DATE)''')
    c.execute("SELECT COUNT(*) FROM cost_settings")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO cost_settings (feed_price, fry_price, labor_month, electricity_month, other_month, update_time) VALUES (0,0,0,0,0,?)", (datetime.now().strftime("%Y-%m-%d"),))
    def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
    c.execute("SELECT COUNT(*) FROM users WHERE username='admin'")
    if c.fetchone()[0] == 0:
        default_users = [
            ('admin', hash_pw('admin123'), 'admin', '系统管理员'),
            ('tech', hash_pw('tech123'), 'technician', '技术员'),
            ('finance', hash_pw('fin123'), 'finance', '财务人员')
        ]
        c.executemany("INSERT INTO users (username, password, role, real_name, created_time) VALUES (?,?,?,?,?)",
                      [(u, p, r, n, datetime.now().strftime("%Y-%m-%d")) for u, p, r, n in default_users])
    conn.commit()
    conn.close()

init_db()

# ------------------------- 辅助函数 -------------------------
def get_db():
    return sqlite3.connect('fish_farm.db')

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def check_permission(action):
    role = session.get('role', '')
    perms = {
        'admin': {'edit': True, 'delete': True, 'export': True, 'backup': True},
        'technician': {'edit': True, 'delete': False, 'export': True, 'backup': False},
        'finance': {'edit': False, 'delete': False, 'export': True, 'backup': False}
    }
    return perms.get(role, {}).get(action, False)

# ------------------------- 基础模板（花括号已双写避免冲突） -------------------------
BASE_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=yes">
    <title>坦桑尼亚你鲜有限公司 · 渔场管理系统</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/css/all.min.css">
    <style>
        body {{ background: linear-gradient(135deg, #E6F2F8 0%, #D1E2F0 100%); font-family: 'Segoe UI', '微软雅黑', sans-serif; }}
        .navbar-brand {{ font-weight: bold; color: #1E3A8A !important; }}
        .card {{ border-radius: 16px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); margin-bottom: 20px; border: none; }}
        .card-header {{ background-color: #1E3A8A; color: white; border-radius: 16px 16px 0 0 !important; padding: 12px 20px; font-weight: bold; }}
        .btn-primary {{ background-color: #3B82F6; border: none; border-radius: 30px; padding: 6px 16px; }}
        .btn-primary:hover {{ background-color: #2563EB; }}
        .table thead {{ background-color: #1E3A8A; color: white; }}
        @media (max-width: 768px) {{
            .card-header {{ font-size: 1rem; }}
            .btn {{ font-size: 0.8rem; }}
            .table td, .table th {{ padding: 0.5rem; font-size: 0.8rem; }}
        }}
    </style>
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-light bg-white shadow-sm">
    <div class="container">
        <a class="navbar-brand" href="/"><i class="fas fa-fish"></i> 罗非鱼智慧渔场</a>
        <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav">
            <span class="navbar-toggler-icon"></span>
        </button>
        <div class="collapse navbar-collapse" id="navbarNav">
            <ul class="navbar-nav ms-auto">
                <li class="nav-item"><a class="nav-link" href="/">首页</a></li>
                <li class="nav-item"><a class="nav-link" href="/parent">亲本</a></li>
                <li class="nav-item"><a class="nav-link" href="/seedling">出苗</a></li>
                <li class="nav-item"><a class="nav-link" href="/nursing">标粗</a></li>
                <li class="nav-item"><a class="nav-link" href="/cage">网箱</a></li>
                <li class="nav-item"><a class="nav-link" href="/stocking">放苗</a></li>
                <li class="nav-item"><a class="nav-link" href="/feeding">投喂</a></li>
                <li class="nav-item"><a class="nav-link" href="/water">水质</a></li>
                <li class="nav-item"><a class="nav-link" href="/harvest">收获</a></li>
                <li class="nav-item"><a class="nav-link" href="/chart">图表</a></li>
                <li class="nav-item"><a class="nav-link" href="/profit">成本利润</a></li>
                <li class="nav-item"><a class="nav-link" href="/backup">备份</a></li>
                <li class="nav-item"><a class="nav-link" href="/import_export">导入导出</a></li>
                <li class="nav-item"><a class="nav-link" href="/logout">退出</a></li>
            </ul>
        </div>
    </div>
</nav>
<div class="container mt-4">
    {content}
</div>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
'''

def render_page(content):
    return render_template_string(BASE_HTML.format(content=content))

# ------------------------- 登录 -------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        hashed = hashlib.sha256(password.encode()).hexdigest()
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id, username, role, real_name FROM users WHERE username=? AND password=?", (username, hashed))
        user = cur.fetchone()
        conn.close()
        if user:
            session['user_id'] = user[0]
            session['username'] = user[1]
            session['role'] = user[2]
            session['real_name'] = user[3]
            return redirect(url_for('index'))
        else:
            content = '''
            <div class="row justify-content-center mt-5">
                <div class="col-md-4">
                    <div class="card">
                        <div class="card-header">用户登录</div>
                        <div class="card-body">
                            <form method="post">
                                <div class="mb-3"><label>用户名</label><input type="text" name="username" class="form-control" required></div>
                                <div class="mb-3"><label>密码</label><input type="password" name="password" class="form-control" required></div>
                                <button type="submit" class="btn btn-primary w-100">登录</button>
                            </form>
                            <div class="mt-3 text-danger text-center">用户名或密码错误</div>
                        </div>
                    </div>
                </div>
            </div>
            '''
            return render_page(content)
    content = '''
    <div class="row justify-content-center mt-5">
        <div class="col-md-4">
            <div class="card">
                <div class="card-header">用户登录</div>
                <div class="card-body">
                    <form method="post">
                        <div class="mb-3"><label>用户名</label><input type="text" name="username" class="form-control" required></div>
                        <div class="mb-3"><label>密码</label><input type="password" name="password" class="form-control" required></div>
                        <button type="submit" class="btn btn-primary w-100">登录</button>
                    </form>
                    <div class="mt-3 text-muted text-center">默认: admin/admin123 (管理员) | tech/tech123 (技术员) | finance/fin123 (财务)</div>
                </div>
            </div>
        </div>
    </div>
    '''
    return render_page(content)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ------------------------- 首页 -------------------------
@app.route('/')
@login_required
def index():
    conn = get_db()
    cur = conn.cursor()
    warnings = []
    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    cur.execute("""
        SELECT w.cage_no, w.record_date, w.status
        FROM water_quality w
        INNER JOIN (SELECT cage_no, MAX(record_date) as max_date FROM water_quality WHERE record_date >= ? GROUP BY cage_no) latest
        ON w.cage_no = latest.cage_no AND w.record_date = latest.max_date
        WHERE w.status != '正常'
    """, (seven_days_ago,))
    for row in cur.fetchall():
        warnings.append(f"⚠️ 水质异常: {row[0]} ({row[1]}) {row[2]}")
    three_days_ago = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    cur.execute("SELECT DISTINCT cage_no FROM stocking")
    for (cage,) in cur.fetchall():
        cur.execute("SELECT COUNT(*) FROM feeding WHERE cage_no=? AND feed_date >= ?", (cage, three_days_ago))
        if cur.fetchone()[0] == 0:
            warnings.append(f"🍽️ 投喂提醒: {cage} 近3天无投喂")
    conn.close()
    warning_html = '<br>'.join(warnings) if warnings else '✅ 当前无异常预警'
    content = f'''
    <div class="card">
        <div class="card-header"><i class="fas fa-home"></i> 欢迎系统</div>
        <div class="card-body text-center">
            <h2>坦桑尼亚你鲜有限公司</h2>
            <p class="lead">罗非鱼全流程生态渔场管理系统</p>
            <p>当前用户: {session['real_name']} ({session['role']})</p>
            <div class="alert alert-warning"><strong>⚠️ 实时预警中心</strong><br>{warning_html}</div>
            <div class="row mt-4">
                <div class="col-md-3 mb-2"><a href="/cage" class="btn btn-primary w-100"><i class="fas fa-box"></i> 网箱管理</a></div>
                <div class="col-md-3 mb-2"><a href="/water" class="btn btn-primary w-100"><i class="fas fa-tint"></i> 水质记录</a></div>
                <div class="col-md-3 mb-2"><a href="/profit" class="btn btn-primary w-100"><i class="fas fa-chart-line"></i> 利润分析</a></div>
                <div class="col-md-3 mb-2"><a href="/backup" class="btn btn-primary w-100"><i class="fas fa-database"></i> 备份恢复</a></div>
            </div>
        </div>
    </div>
    '''
    return render_page(content)
# ------------------------- 亲本管理 -------------------------
@app.route('/parent')
@login_required
def parent_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, pond_no, male_count, female_count, release_date, death_count, remark FROM parent ORDER BY release_date DESC")
    rows = cur.fetchall()
    conn.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5]}</td><td>{r[6]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/parent/delete/{r[0]}" class="btn btn-sm btn-danger" onclick="return confirm(\'确定删除？\')">删除</a></td>'
        table_rows += '</tr>'
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增亲本</button>
        <div class="modal fade" id="addModal" tabindex="-1">
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header bg-primary text-white"><h5>新增亲本</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
                    <form method="post" action="/parent/add">
                        <div class="modal-body">
                            <div class="mb-2"><label>塘号</label><input name="pond_no" class="form-control" required></div>
                            <div class="mb-2"><label>公鱼数</label><input name="male_count" class="form-control" type="number" value="0"></div>
                            <div class="mb-2"><label>母鱼数</label><input name="female_count" class="form-control" type="number" value="0"></div>
                            <div class="mb-2"><label>投放日期</label><input name="release_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
                            <div class="mb-2"><label>死亡数</label><input name="death_count" class="form-control" type="number" value="0"></div>
                            <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
                        </div>
                        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div>
                    </form>
                </div>
            </div>
        </div>
        '''
    content = f'''
    <div class="card">
        <div class="card-header"><i class="fas fa-fish"></i> 亲本管理</div>
        <div class="card-body">
            {add_modal}
            <div class="table-responsive">
                <table class="table table-striped">
                    <thead><tr><th>ID</th><th>塘号</th><th>公鱼</th><th>母鱼</th><th>投放日期</th><th>死亡</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead>
                    <tbody>{table_rows}</tbody>
                </table>
            </div>
        </div>
    </div>
    '''
    return render_page(content)

@app.route('/parent/add', methods=['POST'])
@login_required
def parent_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO parent (pond_no, male_count, female_count, release_date, death_count, remark) VALUES (?,?,?,?,?,?)",
                (request.form['pond_no'], int(request.form['male_count']), int(request.form['female_count']),
                 request.form['release_date'], int(request.form['death_count']), request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('parent_list'))

@app.route('/parent/delete/<int:id>')
@login_required
def parent_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM parent WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('parent_list'))

# ------------------------- 出苗记录 -------------------------
@app.route('/seedling')
@login_required
def seedling_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, pond_no, record_date, seedling_count, total_daily, remark FROM seedling ORDER BY record_date DESC")
    rows = cur.fetchall()
    conn.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/seedling/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增记录</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增出苗记录</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/seedling/add"><div class="modal-body"><div class="mb-2"><label>池塘号</label><input name="pond_no" class="form-control" required></div>
        <div class="mb-2"><label>记录日期</label><input name="record_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>出苗数量</label><input name="seedling_count" class="form-control" type="number" required></div>
        <div class="mb-2"><label>日累计</label><input name="total_daily" class="form-control" type="number" value="0"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-seedling"></i> 出苗记录</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>池塘号</th><th>记录日期</th><th>出苗数量</th><th>日累计</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/seedling/add', methods=['POST'])
@login_required
def seedling_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO seedling (record_date, pond_no, seedling_count, total_daily, remark) VALUES (?,?,?,?,?)",
                (request.form['record_date'], request.form['pond_no'], int(request.form['seedling_count']), int(request.form['total_daily']), request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('seedling_list'))

@app.route('/seedling/delete/<int:id>')
@login_required
def seedling_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM seedling WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('seedling_list'))

# ------------------------- 标粗管理 -------------------------
@app.route('/nursing')
@login_required
def nursing_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, pond_no, release_date, release_count, release_weight, stage, feed_type, feed_amount, nursing_days, remark FROM nursing ORDER BY release_date DESC")
    rows = cur.fetchall()
    conn.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4] if r[4] else ""}</td><td>{r[5]}</td><td>{r[6]}</td><td>{r[7] if r[7] else ""}</td><td>{r[8] if r[8] else ""}</td><td>{r[9]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/nursing/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增记录</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog modal-lg"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增标粗记录</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/nursing/add"><div class="modal-body"><div class="row"><div class="col-md-6"><div class="mb-2"><label>池塘号</label><input name="pond_no" class="form-control" required></div>
        <div class="mb-2"><label>投放日期</label><input name="release_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>投放数量(尾)</label><input name="release_count" class="form-control" type="number" required></div>
        <div class="mb-2"><label>投放均重(g)</label><input name="release_weight" class="form-control" step="any"></div>
        <div class="mb-2"><label>阶段</label><input name="stage" class="form-control"></div></div>
        <div class="col-md-6"><div class="mb-2"><label>饲料类型</label><input name="feed_type" class="form-control"></div>
        <div class="mb-2"><label>总投喂量(kg)</label><input name="feed_amount" class="form-control" step="any"></div>
        <div class="mb-2"><label>标粗天数</label><input name="nursing_days" class="form-control" type="number"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-chart-line"></i> 标粗管理</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>池塘号</th><th>投放日期</th><th>投放数量</th><th>投放均重(g)</th><th>阶段</th><th>饲料类型</th><th>投喂量(kg)</th><th>标粗天数</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/nursing/add', methods=['POST'])
@login_required
def nursing_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""INSERT INTO nursing (pond_no, release_date, release_count, release_weight, stage, feed_type, feed_amount, nursing_days, remark)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (request.form['pond_no'], request.form['release_date'], int(request.form['release_count']),
                 float(request.form['release_weight']) if request.form['release_weight'] else None,
                 request.form['stage'], request.form['feed_type'],
                 float(request.form['feed_amount']) if request.form['feed_amount'] else None,
                 int(request.form['nursing_days']) if request.form['nursing_days'] else None,
                 request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('nursing_list'))

@app.route('/nursing/delete/<int:id>')
@login_required
def nursing_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM nursing WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('nursing_list'))

# ------------------------- 网箱管理 -------------------------
@app.route('/cage')
@login_required
def cage_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cage_no, area, location, first_release_date, first_release_count, first_release_weight, batch, remark FROM cages ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2] or ""}</td><td>{r[3] or ""}</td><td>{r[4] or ""}</td><td>{r[5] or ""}</td><td>{r[6] or ""}</td><td>{r[7] or ""}</td><td>{r[8] or ""}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/cage/delete/{r[0]}" class="btn btn-sm btn-danger" onclick="return confirm(\'确定删除？将级联删除相关数据\')">删除</a></td>'
        table_rows += '</tr>'
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增网箱</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增网箱</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/cage/add"><div class="modal-body"><div class="mb-2"><label>网箱编号</label><input name="cage_no" class="form-control" required></div>
        <div class="mb-2"><label>面积(m²)</label><input name="area" class="form-control"></div><div class="mb-2"><label>位置</label><input name="location" class="form-control"></div>
        <div class="mb-2"><label>首次放苗日期</label><input name="first_release_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>首次放苗数量</label><input name="first_release_count" class="form-control" type="number"></div>
        <div class="mb-2"><label>首次放苗均重(g)</label><input name="first_release_weight" class="form-control" step="any"></div>
        <div class="mb-2"><label>批次</label><input name="batch" class="form-control"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-box"></i> 网箱管理</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>网箱编号</th><th>面积</th><th>位置</th><th>首次放苗日期</th><th>首次数量</th><th>首次均重(g)</th><th>批次</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/cage/add', methods=['POST'])
@login_required
def cage_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    first_count = request.form['first_release_count']
    first_weight = request.form['first_release_weight']
    cur.execute("""INSERT INTO cages (cage_no, area, location, first_release_date, first_release_count, first_release_weight, batch, remark)
                VALUES (?,?,?,?,?,?,?,?)""",
                (request.form['cage_no'], request.form['area'], request.form['location'],
                 request.form['first_release_date'],
                 int(first_count) if first_count else None,
                 float(first_weight) if first_weight else None,
                 request.form['batch'], request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('cage_list'))

@app.route('/cage/delete/<int:id>')
@login_required
def cage_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM stocking WHERE cage_no = (SELECT cage_no FROM cages WHERE id=?)", (id,))
    cur.execute("DELETE FROM feeding WHERE cage_no = (SELECT cage_no FROM cages WHERE id=?)", (id,))
    cur.execute("DELETE FROM water_quality WHERE cage_no = (SELECT cage_no FROM cages WHERE id=?)", (id,))
    cur.execute("DELETE FROM harvest WHERE cage_no = (SELECT cage_no FROM cages WHERE id=?)", (id,))
    cur.execute("DELETE FROM cages WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('cage_list'))

# ------------------------- 放苗管理 -------------------------
@app.route('/stocking')
@login_required
def stocking_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cage_no, stocking_date, species, quantity, size, remark FROM stocking ORDER BY stocking_date DESC")
    rows = cur.fetchall()
    conn.close()
    conn2 = get_db()
    cages = [r[0] for r in conn2.execute("SELECT cage_no FROM cages ORDER BY cage_no").fetchall()]
    conn2.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5] if r[5] else ""}</td><td>{r[6]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/stocking/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    options = ''.join(f'<option>{c}</option>' for c in cages)
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增放苗</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增放苗</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/stocking/add"><div class="modal-body"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
        <div class="mb-2"><label>放苗日期</label><input name="stocking_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>品种</label><input name="species" class="form-control" value="罗非鱼"></div>
        <div class="mb-2"><label>数量(尾)</label><input name="quantity" class="form-control" type="number" required></div>
        <div class="mb-2"><label>规格(g/尾)</label><input name="size" class="form-control" step="any"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-fish"></i> 放苗管理</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>网箱</th><th>放苗日期</th><th>品种</th><th>数量</th><th>规格(g)</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/stocking/add', methods=['POST'])
@login_required
def stocking_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    size = request.form['size']
    cur.execute("INSERT INTO stocking (cage_no, stocking_date, species, quantity, size, remark) VALUES (?,?,?,?,?,?)",
                (request.form['cage_no'], request.form['stocking_date'], request.form['species'],
                 int(request.form['quantity']), float(size) if size else None, request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('stocking_list'))

@app.route('/stocking/delete/<int:id>')
@login_required
def stocking_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM stocking WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('stocking_list'))

# ------------------------- 投喂管理 -------------------------
@app.route('/feeding')
@login_required
def feeding_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cage_no, feed_date, feed_type, feed_amount_pack, feed_amount_kg, conversion_rate, remark FROM feeding ORDER BY feed_date DESC")
    rows = cur.fetchall()
    conn.close()
    conn2 = get_db()
    cages = [r[0] for r in conn2.execute("SELECT cage_no FROM cages ORDER BY cage_no").fetchall()]
    conn2.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4] if r[4] else ""}</td><td>{r[5] if r[5] else ""}</td><td>{r[6] if r[6] else ""}</td><td>{r[7]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/feeding/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    options = ''.join(f'<option>{c}</option>' for c in cages)
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增投喂</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增投喂</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/feeding/add"><div class="modal-body"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
        <div class="mb-2"><label>投喂日期</label><input name="feed_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>饲料类型</label><input name="feed_type" class="form-control"></div>
        <div class="mb-2"><label>投喂包数</label><input id="packs" name="feed_amount_pack" class="form-control" step="any"></div>
        <div class="mb-2"><label>单包重量(kg)</label><input id="pack_w" name="pack_weight" class="form-control" step="any" value="20"></div>
        <div class="mb-2"><label>投喂总量(kg)</label><input id="total" name="feed_amount_kg" class="form-control" step="any"></div>
        <div class="mb-2"><label>FCR</label><input name="conversion_rate" class="form-control" step="any"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        <script>function calcTotal(){{ let p=parseFloat(document.getElementById('packs').value)||0; let w=parseFloat(document.getElementById('pack_w').value)||0; document.getElementById('total').value=(p*w).toFixed(2); }} document.getElementById('packs').addEventListener('input',calcTotal); document.getElementById('pack_w').addEventListener('input',calcTotal);</script>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-utensils"></i> 投喂管理</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>网箱</th><th>投喂日期</th><th>饲料类型</th><th>投喂包数</th><th>投喂总量(kg)</th><th>FCR</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/feeding/add', methods=['POST'])
@login_required
def feeding_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    packs = request.form['feed_amount_pack']
    total = request.form['feed_amount_kg']
    fcr = request.form['conversion_rate']
    cur.execute("INSERT INTO feeding (cage_no, feed_date, feed_type, feed_amount_pack, feed_amount_kg, conversion_rate, remark) VALUES (?,?,?,?,?,?,?)",
                (request.form['cage_no'], request.form['feed_date'], request.form['feed_type'],
                 float(packs) if packs else None,
                 float(total) if total else None,
                 float(fcr) if fcr else None,
                 request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('feeding_list'))

@app.route('/feeding/delete/<int:id>')
@login_required
def feeding_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM feeding WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('feeding_list'))

# ------------------------- 水质监测 -------------------------
@app.route('/water')
@login_required
def water_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cage_no, record_date, temperature, oxygen, ph, ammonia_nitrogen, status, remark FROM water_quality ORDER BY record_date DESC")
    rows = cur.fetchall()
    conn.close()
    conn2 = get_db()
    cages = [r[0] for r in conn2.execute("SELECT cage_no FROM cages ORDER BY cage_no").fetchall()]
    conn2.close()
    table_rows = ''
    for r in rows:
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3] if r[3] else ""}</td><td>{r[4] if r[4] else ""}</td><td>{r[5] if r[5] else ""}</td><td>{r[6] if r[6] else ""}</td><td>{r[7]}</td><td>{r[8]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/water/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    options = ''.join(f'<option>{c}</option>' for c in cages)
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增记录</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增水质记录</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/water/add"><div class="modal-body"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
        <div class="mb-2"><label>记录时间</label><input name="record_date" class="form-control" type="datetime-local" value="{datetime.now().strftime('%Y-%m-%dT%H:%M')}"></div>
        <div class="mb-2"><label>水温(℃)</label><input name="temperature" class="form-control" step="any"></div>
        <div class="mb-2"><label>溶氧(mg/L)</label><input name="oxygen" class="form-control" step="any"></div>
        <div class="mb-2"><label>pH值</label><input name="ph" class="form-control" step="any"></div>
        <div class="mb-2"><label>氨氮(mg/L)</label><input name="ammonia_nitrogen" class="form-control" step="any"></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-tint"></i> 水质监测</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>网箱</th><th>记录时间</th><th>水温(℃)</th><th>溶氧(mg/L)</th><th>pH</th><th>氨氮</th><th>状态</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/water/add', methods=['POST'])
@login_required
def water_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    temp = request.form['temperature']
    oxy = request.form['oxygen']
    if oxy and float(oxy) < 3:
        status = '溶氧过低'
    elif temp and (float(temp) < 26 or float(temp) > 30):
        status = '水温异常'
    else:
        status = '正常'
    cur.execute("INSERT INTO water_quality (cage_no, record_date, temperature, oxygen, ph, ammonia_nitrogen, status, remark) VALUES (?,?,?,?,?,?,?,?)",
                (request.form['cage_no'], request.form['record_date'],
                 float(temp) if temp else None,
                 float(oxy) if oxy else None,
                 float(request.form['ph']) if request.form['ph'] else None,
                 float(request.form['ammonia_nitrogen']) if request.form['ammonia_nitrogen'] else None,
                 status, request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('water_list'))

@app.route('/water/delete/<int:id>')
@login_required
def water_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM water_quality WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('water_list'))

# ------------------------- 收获管理 -------------------------
@app.route('/harvest')
@login_required
def harvest_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cage_no, harvest_date, output_kg, average_weight, total_stocking, remark FROM harvest ORDER BY harvest_date DESC")
    rows = cur.fetchall()
    conn.close()
    conn2 = get_db()
    cages = [r[0] for r in conn2.execute("SELECT cage_no FROM cages ORDER BY cage_no").fetchall()]
    conn2.close()
    table_rows = ''
    for r in rows:
        survival = ( (r[4] and r[3]/r[4]) / r[5] * 100 ) if r[4] and r[5] else 0
        survival_str = f"{survival:.1f}" if survival else ""
        table_rows += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3] if r[3] else ""}</td><td>{r[4] if r[4] else ""}</td><td>{r[5] if r[5] else ""}</td><td>{survival_str}</td><td>{r[6]}</td>'
        if check_permission('delete'):
            table_rows += f'<td><a href="/harvest/delete/{r[0]}" class="btn btn-sm btn-danger">删除</a></td>'
        table_rows += '</tr>'
    options = ''.join(f'<option>{c}</option>' for c in cages)
    add_modal = ''
    if check_permission('edit'):
        add_modal = f'''
        <button class="btn btn-primary mb-3" data-bs-toggle="modal" data-bs-target="#addModal">+ 新增收获</button>
        <div class="modal fade" id="addModal"><div class="modal-dialog"><div class="modal-content"><div class="modal-header bg-primary text-white"><h5>新增收获</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
        <form method="post" action="/harvest/add"><div class="modal-body"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
        <div class="mb-2"><label>收获日期</label><input name="harvest_date" class="form-control" type="date" value="{datetime.now().strftime('%Y-%m-%d')}"></div>
        <div class="mb-2"><label>收获重量(kg)</label><input name="output_kg" class="form-control" step="any" required></div>
        <div class="mb-2"><label>平均出塘体重(kg/尾)</label><input name="average_weight" class="form-control" step="any" required></div>
        <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div></div>
        <div class="modal-footer"><button type="submit" class="btn btn-primary">保存</button></div></form></div></div></div>
        '''
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-trophy"></i> 收获管理</div><div class="card-body">{add_modal}<div class="table-responsive"><table class="table table-striped"><thead><tr><th>ID</th><th>网箱</th><th>收获日期</th><th>收获重量(kg)</th><th>平均体重(kg)</th><th>总放苗</th><th>成活率%</th><th>备注</th>{'<th>操作</th>' if check_permission('delete') else ''}</tr></thead><tbody>{table_rows}</tbody></table></div></div></div>
    '''
    return render_page(content)

@app.route('/harvest/add', methods=['POST'])
@login_required
def harvest_add():
    if not check_permission('edit'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cage = request.form['cage_no']
    cur.execute("SELECT SUM(quantity) FROM stocking WHERE cage_no=?", (cage,))
    total_stocked = cur.fetchone()[0] or 0
    if total_stocked == 0:
        conn.close()
        return "该网箱没有放苗记录，请先录入放苗数据", 400
    cur.execute("INSERT INTO harvest (cage_no, harvest_date, output_kg, average_weight, total_stocking, remark) VALUES (?,?,?,?,?,?)",
                (cage, request.form['harvest_date'], float(request.form['output_kg']), float(request.form['average_weight']), total_stocked, request.form['remark']))
    conn.commit()
    conn.close()
    return redirect(url_for('harvest_list'))

@app.route('/harvest/delete/<int:id>')
@login_required
def harvest_delete(id):
    if not check_permission('delete'): return "权限不足", 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM harvest WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('harvest_list'))

# ------------------------- 图表分析 -------------------------
@app.route('/chart')
@login_required
def chart():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT cage_no FROM cages LIMIT 1")
    default_cage = cur.fetchone()
    cage = default_cage[0] if default_cage else ''
    days = 7
    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    df = pd.read_sql("SELECT record_date, temperature, oxygen FROM water_quality WHERE cage_no=? AND record_date >= ? ORDER BY record_date ASC", conn, params=(cage, start_date)) if cage else pd.DataFrame()
    conn.close()
    img_data = None
    if not df.empty:
        plt.figure(figsize=(10,4))
        plt.plot(df['record_date'], df['temperature'], marker='o', label='水温 (℃)', color='#3B82F6')
        plt.plot(df['record_date'], df['oxygen'], marker='s', label='溶氧 (mg/L)', color='#FF6B6B')
        plt.legend()
        plt.title(f'{cage} 近{days}天水质趋势')
        plt.grid(True)
        buf = io.BytesIO()
        plt.savefig(buf, format='png')
        buf.seek(0)
        img_data = base64.b64encode(buf.getvalue()).decode()
        plt.close()
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-chart-line"></i> 图表分析</div><div class="card-body">
        <p>当前显示网箱: {cage} 近7天水质趋势</p>
        {f'<img src="data:image/png;base64,{img_data}" class="img-fluid">' if img_data else '<div class="alert alert-warning">暂无水质数据</div>'}
        <hr><p>更多图表（FCR对比、成活率对比）可后续扩展，或直接查看成本利润页面。</p>
    </div></div>
    '''
    return render_page(content)

# ------------------------- 成本利润 -------------------------
@app.route('/profit')
@login_required
def profit():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT feed_price, fry_price, labor_month, electricity_month, other_month FROM cost_settings ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    feed_price, fry_price, labor_month, elec_month, other_month = row if row else (0,0,0,0,0)
    df_harvest = pd.read_sql("SELECT strftime('%Y-%m', harvest_date) as month, SUM(output_kg) as total_output FROM harvest GROUP BY month ORDER BY month", conn)
    if df_harvest.empty:
        conn.close()
        return render_page('<div class="alert alert-warning">暂无收获数据</div>')
    df_feed = pd.read_sql("SELECT strftime('%Y-%m', feed_date) as month, SUM(feed_amount_kg) as total_feed FROM feeding GROUP BY month", conn)
    df_fry = pd.read_sql("SELECT strftime('%Y-%m', stocking_date) as month, SUM(quantity) as total_fry FROM stocking GROUP BY month", conn)
    conn.close()
    df = df_harvest.merge(df_feed, on='month', how='left').fillna(0)
    df = df.merge(df_fry, on='month', how='left').fillna(0)
    df['饲料成本'] = df['total_feed'] * feed_price
    df['苗种成本'] = df['total_fry'] * fry_price
    month_count = len(df)
    df['人工成本'] = labor_month / month_count
    df['水电成本'] = elec_month / month_count
    df['其他成本'] = other_month / month_count
    df['总成本'] = df['饲料成本'] + df['苗种成本'] + df['人工成本'] + df['水电成本'] + df['其他成本']
    df['总收入'] = df['total_output'] * 12
    df['净利润'] = df['总收入'] - df['总成本']
    df['单斤成本'] = df['总成本'] / df['total_output'] / 2
    plt.figure(figsize=(10,4))
    plt.plot(df['month'], df['净利润'], marker='o', color='#22C55E')
    plt.title('月度利润趋势')
    plt.grid(True)
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    profit_img = base64.b64encode(buf.getvalue()).decode()
    plt.close()
    table_rows = ''.join(f'<tr><td>{r.month}</td><td>{r.total_output:.0f}</td><td>{r["总收入"]:.0f}</td><td>{r["总成本"]:.0f}</td><td>{r["净利润"]:.0f}</td><td>{r["单斤成本"]:.2f}</td></tr>' for _, r in df.iterrows())
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-chart-pie"></i> 成本利润分析</div><div class="card-body">
        <div class="mb-4"><h6>成本参数</h6><p>饲料单价: {feed_price} 元/kg | 鱼苗单价: {fry_price} 元/尾 | 人工月薪: {labor_month} 元 | 水电月均: {elec_month} 元 | 其他: {other_month} 元</p></div>
        <img src="data:image/png;base64,{profit_img}" class="img-fluid mb-4">
        <div class="table-responsive"><table class="table table-striped"><thead><tr><th>月份</th><th>总产出(kg)</th><th>总收入(元)</th><th>总成本(元)</th><th>净利润(元)</th><th>单斤成本(元)</th></tr></thead><tbody>{table_rows}</tbody></table></div>
    </div></div>
    '''
    return render_page(content)

# ------------------------- 备份恢复 -------------------------
@app.route('/backup')
@login_required
def backup_page():
    if not check_permission('backup'):
        return "权限不足", 403
    content = '''
    <div class="card"><div class="card-header"><i class="fas fa-database"></i> 数据备份恢复</div><div class="card-body">
        <form method="post" action="/backup/do_backup"><button type="submit" class="btn btn-primary">一键备份</button></form>
        <hr>
        <form method="post" action="/backup/restore" enctype="multipart/form-data"><div class="mb-2"><label>选择备份文件</label><input type="file" name="backup_file" class="form-control" accept=".db"></div><button type="submit" class="btn btn-warning">恢复数据库</button></form>
    </div></div>
    '''
    return render_page(content)

@app.route('/backup/do_backup', methods=['POST'])
@login_required
def do_backup():
    if not check_permission('backup'): return "权限不足", 403
    backup_dir = 'backups'
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(backup_dir, f"fish_farm_backup_{timestamp}.db")
    shutil.copy2('fish_farm.db', backup_file)
    return f"备份成功: {backup_file} <a href='/backup'>返回</a>"

@app.route('/backup/restore', methods=['POST'])
@login_required
def restore():
    if not check_permission('backup'): return "权限不足", 403
    file = request.files['backup_file']
    if file:
        file.save('fish_farm.db')
        return "恢复成功，请重新登录 <a href='/logout'>重新登录</a>"
    return "未选择文件", 400

# ------------------------- 导入导出 -------------------------
@app.route('/import_export')
@login_required
def import_export():
    if not check_permission('export'):
        return "权限不足", 403
    tables = [('parent','亲本'),('seedling','出苗'),('nursing','标粗'),('cages','网箱'),('stocking','放苗'),('feeding','投喂'),('water_quality','水质'),('harvest','收获')]
    checkboxes = ''.join(f'<div class="col-md-3"><div class="form-check"><input class="form-check-input" type="checkbox" name="tables" value="{tb}" id="{tb}"><label class="form-check-label" for="{tb}">{name}</label></div></div>' for tb, name in tables)
    content = f'''
    <div class="card"><div class="card-header"><i class="fas fa-file-excel"></i> 数据导入导出</div><div class="card-body">
        <h5>Excel导入</h5><form method="post" action="/import_excel" enctype="multipart/form-data"><input type="file" name="excel_file" class="form-control mb-2" accept=".xlsx,.xls"><button type="submit" class="btn btn-primary">导入</button></form>
        <hr><h5>导出CSV</h5><form method="post" action="/export_csv"><div class="row">{checkboxes}</div><button type="submit" class="btn btn-primary mt-3">导出选中</button></form>
    </div></div>
    '''
    return render_page(content)

@app.route('/import_excel', methods=['POST'])
@login_required
def import_excel():
    if not check_permission('edit'): return "权限不足", 403
    file = request.files['excel_file']
    if file:
        df = pd.read_excel(file)
        conn = get_db()
        df.to_sql('tmp_import', conn, if_exists='replace', index=False)
        conn.close()
        return "导入成功（请确保Excel列名与数据库字段匹配）<a href='/import_export'>返回</a>"
    return "请选择文件", 400

@app.route('/export_csv', methods=['POST'])
@login_required
def export_csv():
    if not check_permission('export'): return "权限不足", 403
    tables = request.form.getlist('tables')
    if not tables:
        return "未选择表", 400
    from io import StringIO
    output = StringIO()
    for tb in tables:
        conn = get_db()
        df = pd.read_sql(f"SELECT * FROM {tb}", conn)
        conn.close()
        df.to_csv(output, index=False)
        output.write('\n\n')
    response = app.response_class(
        response=output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment;filename=export.csv'}
    )
    return response

# ------------------------- 启动 -------------------------
if __name__ == '__main__':
    import threading
    import webbrowser
    import socket
    local_ip = socket.gethostbyname(socket.gethostname())
    print("="*50)
    print("坦桑尼亚你鲜有限公司 · 罗非鱼渔场管理系统")
    print(f"本地访问: http://127.0.0.1:5000")
    print(f"局域网访问: http://{local_ip}:5000 (手机/平板输入此地址)")
    print("请确保手机与电脑在同一Wi-Fi下")
    print("="*50)
    # 延迟1秒打开浏览器，确保服务已启动
    threading.Timer(1, lambda: webbrowser.open('http://127.0.0.1:5000')).start()
    app.run(host='0.0.0.0', port=5000, debug=False)