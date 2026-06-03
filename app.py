# app.py - 罗非鱼养殖管理系统（全功能，无 pandas/matplotlib）
from flask import Flask, render_template_string, request, redirect, url_for, session, abort
import sqlite3
import hashlib
from datetime import datetime, timedelta
import os

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this'

# ---------- 数据库初始化 ----------
def init_db():
    conn = sqlite3.connect('fish_farm.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS parent (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pond_no TEXT, male_count INTEGER, female_count INTEGER,
        release_date DATE, death_count INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS seedling (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        record_date DATE, pond_no TEXT, seedling_count INTEGER,
        total_daily INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS nursing (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pond_no TEXT, release_date DATE, release_count INTEGER,
        release_weight REAL, stage TEXT, feed_type TEXT,
        feed_amount REAL, nursing_days INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS cages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cage_no TEXT, area TEXT, location TEXT,
        first_release_date DATE, first_release_count INTEGER,
        first_release_weight REAL, batch TEXT, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS stocking (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cage_no TEXT, stocking_date DATE, species TEXT,
        quantity INTEGER, size REAL, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS feeding (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cage_no TEXT, feed_date DATE, feed_type TEXT,
        feed_amount_pack REAL, feed_amount_kg REAL,
        conversion_rate REAL, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS water_quality (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cage_no TEXT, record_date TEXT, temperature REAL,
        oxygen REAL, ph REAL, ammonia_nitrogen REAL,
        status TEXT, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS harvest (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cage_no TEXT, harvest_date DATE, output_kg REAL,
        average_weight REAL, total_stocking INTEGER, remark TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS cost_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        feed_price REAL, fry_price REAL, labor_month REAL,
        electricity_month REAL, other_month REAL, update_time DATE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE, password TEXT, role TEXT,
        real_name TEXT, created_time DATE)''')
    # 初始化默认成本参数和用户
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

def get_db():
    return sqlite3.connect('fish_farm.db')

def login_required(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

def check_permission(action):
    role = session.get('role', '')
    perms = {
        'admin': {'edit': True, 'delete': True, 'export': True, 'backup': True},
        'technician': {'edit': True, 'delete': False, 'export': True, 'backup': False},
        'finance': {'edit': False, 'delete': False, 'export': True, 'backup': False}
    }
    return perms.get(role, {}).get(action, False)

BASE_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=yes">
    <title>渔场管理系统</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background: #E6F2F8; font-family: 'Segoe UI', sans-serif; }
        .navbar-brand { font-weight: bold; color: #1E3A8A; }
        .card { border-radius: 16px; margin-bottom: 20px; }
        .card-header { background-color: #1E3A8A; color: white; }
        .btn-primary { background-color: #3B82F6; border-radius: 30px; }
        @media (max-width: 768px) {
            .btn { font-size: 0.8rem; }
            .table td, .table th { font-size: 0.8rem; }
        }
    </style>
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-light bg-white shadow-sm">
    <div class="container">
        <a class="navbar-brand" href="/">🐟 罗非鱼智慧渔场</a>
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

# ---------- 登录 / 首页 ----------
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
            return render_page('<div class="alert alert-danger">用户名或密码错误</div>')
    return render_page('''
        <div class="row justify-content-center mt-5">
            <div class="col-md-4">
                <div class="card"><div class="card-header">用户登录</div><div class="card-body">
                    <form method="post">
                        <div class="mb-3"><label>用户名</label><input type="text" name="username" class="form-control" required></div>
                        <div class="mb-3"><label>密码</label><input type="password" name="password" class="form-control" required></div>
                        <button type="submit" class="btn btn-primary w-100">登录</button>
                    </form>
                    <div class="mt-3 text-muted">默认: admin/admin123 (管理员) | tech/tech123 (技术员) | finance/fin123 (财务)</div>
                </div>
            </div>
        </div>
    ''')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_page('<div class="alert alert-success">欢迎使用渔场管理系统</div>')

# ---------- 通用列表渲染辅助 ----------
def table_template(title, add_url, columns, rows, edit_permission, delete_permission):
    th = ''.join(f'<th>{c}</th>' for c in columns)
    td = ''
    for r in rows:
        td += '<tr>'
        for v in r:
            td += f'<td>{v if v is not None else ""}</td>'
        if delete_permission:
            td += f'<td><a href="{add_url}/delete/{r[0]}" class="btn btn-sm btn-danger" onclick="return confirm(\'确定删除？\')">删除</a></td>'
        td += '</tr>'
    edit_button = f'<a href="{add_url}/add" class="btn btn-primary mb-3">+ 新增</a>' if edit_permission else ''
    return f'''
    <div class="card"><div class="card-header">{title}</div><div class="card-body">
    {edit_button}
    <div class="table-responsive"><table class="table table-striped"><thead><tr>{th}{'<th>操作</th>' if delete_permission else ''}</tr></thead><tbody>{td}</tbody></table>
    </div></div></div>
    '''

# ---------- 亲本 ----------
@app.route('/parent')
@login_required
def parent_list():
    conn = get_db()
    rows = conn.execute("SELECT id, pond_no, male_count, female_count, release_date, death_count, remark FROM parent ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('亲本管理', '/parent', ['ID','塘号','公鱼','母鱼','投放日期','死亡','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/parent/add', methods=['GET','POST'])
@login_required
def parent_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO parent (pond_no, male_count, female_count, release_date, death_count, remark) VALUES (?,?,?,?,?,?)",
                     (request.form['pond_no'], int(request.form['male_count']), int(request.form['female_count']),
                      request.form['release_date'], int(request.form['death_count']), request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('parent_list'))
    return render_page(f'''
    <div class="card"><div class="card-header">新增亲本</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>塘号</label><input name="pond_no" class="form-control" required></div>
    <div class="mb-2"><label>公鱼数</label><input name="male_count" class="form-control" type="number" value="0"></div>
    <div class="mb-2"><label>母鱼数</label><input name="female_count" class="form-control" type="number" value="0"></div>
    <div class="mb-2"><label>投放日期</label><input name="release_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>死亡数</label><input name="death_count" class="form-control" type="number" value="0"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/parent/delete/<int:id>')
@login_required
def parent_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM parent WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('parent_list'))

# ---------- 出苗 ----------
@app.route('/seedling')
@login_required
def seedling_list():
    conn = get_db()
    rows = conn.execute("SELECT id, pond_no, record_date, seedling_count, total_daily, remark FROM seedling ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('出苗记录', '/seedling', ['ID','池塘号','记录日期','出苗数量','日累计','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/seedling/add', methods=['GET','POST'])
@login_required
def seedling_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO seedling (record_date, pond_no, seedling_count, total_daily, remark) VALUES (?,?,?,?,?)",
                     (request.form['record_date'], request.form['pond_no'], int(request.form['seedling_count']),
                      int(request.form['total_daily']), request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('seedling_list'))
    return render_page(f'''
    <div class="card"><div class="card-header">新增出苗记录</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>池塘号</label><input name="pond_no" class="form-control" required></div>
    <div class="mb-2"><label>记录日期</label><input name="record_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>出苗数量</label><input name="seedling_count" class="form-control" type="number" required></div>
    <div class="mb-2"><label>日累计</label><input name="total_daily" class="form-control" type="number" value="0"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/seedling/delete/<int:id>')
@login_required
def seedling_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM seedling WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('seedling_list'))

# ---------- 标粗 ----------
@app.route('/nursing')
@login_required
def nursing_list():
    conn = get_db()
    rows = conn.execute("SELECT id, pond_no, release_date, release_count, release_weight, stage, feed_type, feed_amount, nursing_days, remark FROM nursing ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('标粗管理', '/nursing', ['ID','池塘号','投放日期','投放数量','投放均重','阶段','饲料类型','投喂量','标粗天数','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/nursing/add', methods=['GET','POST'])
@login_required
def nursing_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO nursing (pond_no, release_date, release_count, release_weight, stage, feed_type, feed_amount, nursing_days, remark) VALUES (?,?,?,?,?,?,?,?,?)",
                     (request.form['pond_no'], request.form['release_date'], int(request.form['release_count']),
                      float(request.form['release_weight']) if request.form['release_weight'] else None,
                      request.form['stage'], request.form['feed_type'],
                      float(request.form['feed_amount']) if request.form['feed_amount'] else None,
                      int(request.form['nursing_days']) if request.form['nursing_days'] else None,
                      request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('nursing_list'))
    return render_page(f'''
    <div class="card"><div class="card-header">新增标粗记录</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>池塘号</label><input name="pond_no" class="form-control" required></div>
    <div class="mb-2"><label>投放日期</label><input name="release_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>投放数量</label><input name="release_count" class="form-control" type="number" required></div>
    <div class="mb-2"><label>投放均重(g)</label><input name="release_weight" class="form-control" step="any"></div>
    <div class="mb-2"><label>阶段</label><input name="stage" class="form-control"></div>
    <div class="mb-2"><label>饲料类型</label><input name="feed_type" class="form-control"></div>
    <div class="mb-2"><label>投喂量(kg)</label><input name="feed_amount" class="form-control" step="any"></div>
    <div class="mb-2"><label>标粗天数</label><input name="nursing_days" class="form-control" type="number"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/nursing/delete/<int:id>')
@login_required
def nursing_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM nursing WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('nursing_list'))

# ---------- 网箱 ----------
@app.route('/cage')
@login_required
def cage_list():
    conn = get_db()
    rows = conn.execute("SELECT id, cage_no, area, location, first_release_date, first_release_count, first_release_weight, batch, remark FROM cages ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('网箱管理', '/cage', ['ID','网箱编号','面积','位置','首次放苗日期','首次数量','首次均重','批次','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/cage/add', methods=['GET','POST'])
@login_required
def cage_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO cages (cage_no, area, location, first_release_date, first_release_count, first_release_weight, batch, remark) VALUES (?,?,?,?,?,?,?,?)",
                     (request.form['cage_no'], request.form['area'], request.form['location'],
                      request.form['first_release_date'],
                      int(request.form['first_release_count']) if request.form['first_release_count'] else None,
                      float(request.form['first_release_weight']) if request.form['first_release_weight'] else None,
                      request.form['batch'], request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('cage_list'))
    return render_page(f'''
    <div class="card"><div class="card-header">新增网箱</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>网箱编号</label><input name="cage_no" class="form-control" required></div>
    <div class="mb-2"><label>面积(m²)</label><input name="area" class="form-control"></div>
    <div class="mb-2"><label>位置</label><input name="location" class="form-control"></div>
    <div class="mb-2"><label>首次放苗日期</label><input name="first_release_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>首次放苗数量</label><input name="first_release_count" class="form-control" type="number"></div>
    <div class="mb-2"><label>首次放苗均重(g)</label><input name="first_release_weight" class="form-control" step="any"></div>
    <div class="mb-2"><label>批次</label><input name="batch" class="form-control"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/cage/delete/<int:id>')
@login_required
def cage_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM cages WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('cage_list'))

# ---------- 放苗 ----------
@app.route('/stocking')
@login_required
def stocking_list():
    conn = get_db()
    rows = conn.execute("SELECT id, cage_no, stocking_date, species, quantity, size, remark FROM stocking ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('放苗管理', '/stocking', ['ID','网箱','放苗日期','品种','数量','规格(g)','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/stocking/add', methods=['GET','POST'])
@login_required
def stocking_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO stocking (cage_no, stocking_date, species, quantity, size, remark) VALUES (?,?,?,?,?,?)",
                     (request.form['cage_no'], request.form['stocking_date'], request.form['species'],
                      int(request.form['quantity']),
                      float(request.form['size']) if request.form['size'] else None,
                      request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('stocking_list'))
    conn = get_db()
    cages = [r[0] for r in conn.execute("SELECT cage_no FROM cages").fetchall()]
    conn.close()
    options = ''.join(f'<option>{c}</option>' for c in cages)
    return render_page(f'''
    <div class="card"><div class="card-header">新增放苗</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
    <div class="mb-2"><label>放苗日期</label><input name="stocking_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>品种</label><input name="species" class="form-control" value="罗非鱼"></div>
    <div class="mb-2"><label>数量(尾)</label><input name="quantity" class="form-control" type="number" required></div>
    <div class="mb-2"><label>规格(g/尾)</label><input name="size" class="form-control" step="any"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/stocking/delete/<int:id>')
@login_required
def stocking_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM stocking WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('stocking_list'))

# ---------- 投喂 ----------
@app.route('/feeding')
@login_required
def feeding_list():
    conn = get_db()
    rows = conn.execute("SELECT id, cage_no, feed_date, feed_type, feed_amount_pack, feed_amount_kg, conversion_rate, remark FROM feeding ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('投喂管理', '/feeding', ['ID','网箱','投喂日期','饲料类型','投喂包数','投喂总量(kg)','FCR','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/feeding/add', methods=['GET','POST'])
@login_required
def feeding_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        conn.execute("INSERT INTO feeding (cage_no, feed_date, feed_type, feed_amount_pack, feed_amount_kg, conversion_rate, remark) VALUES (?,?,?,?,?,?,?)",
                     (request.form['cage_no'], request.form['feed_date'], request.form['feed_type'],
                      float(request.form['feed_amount_pack']) if request.form['feed_amount_pack'] else None,
                      float(request.form['feed_amount_kg']) if request.form['feed_amount_kg'] else None,
                      float(request.form['conversion_rate']) if request.form['conversion_rate'] else None,
                      request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('feeding_list'))
    conn = get_db()
    cages = [r[0] for r in conn.execute("SELECT cage_no FROM cages").fetchall()]
    conn.close()
    options = ''.join(f'<option>{c}</option>' for c in cages)
    return render_page(f'''
    <div class="card"><div class="card-header">新增投喂</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
    <div class="mb-2"><label>投喂日期</label><input name="feed_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>饲料类型</label><input name="feed_type" class="form-control"></div>
    <div class="mb-2"><label>投喂包数</label><input name="feed_amount_pack" class="form-control" step="any"></div>
    <div class="mb-2"><label>投喂总量(kg)</label><input name="feed_amount_kg" class="form-control" step="any"></div>
    <div class="mb-2"><label>FCR</label><input name="conversion_rate" class="form-control" step="any"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/feeding/delete/<int:id>')
@login_required
def feeding_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM feeding WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('feeding_list'))

# ---------- 水质 ----------
@app.route('/water')
@login_required
def water_list():
    conn = get_db()
    rows = conn.execute("SELECT id, cage_no, record_date, temperature, oxygen, ph, ammonia_nitrogen, status, remark FROM water_quality ORDER BY id DESC").fetchall()
    conn.close()
    return render_page(table_template('水质监测', '/water', ['ID','网箱','记录时间','水温','溶氧','pH','氨氮','状态','备注'], rows, check_permission('edit'), check_permission('delete')))

@app.route('/water/add', methods=['GET','POST'])
@login_required
def water_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        temp = request.form['temperature']
        oxy = request.form['oxygen']
        if oxy and float(oxy) < 3:
            status = '溶氧过低'
        elif temp and (float(temp) < 26 or float(temp) > 30):
            status = '水温异常'
        else:
            status = '正常'
        conn = get_db()
        conn.execute("INSERT INTO water_quality (cage_no, record_date, temperature, oxygen, ph, ammonia_nitrogen, status, remark) VALUES (?,?,?,?,?,?,?,?)",
                     (request.form['cage_no'], request.form['record_date'],
                      float(temp) if temp else None,
                      float(oxy) if oxy else None,
                      float(request.form['ph']) if request.form['ph'] else None,
                      float(request.form['ammonia_nitrogen']) if request.form['ammonia_nitrogen'] else None,
                      status, request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('water_list'))
    conn = get_db()
    cages = [r[0] for r in conn.execute("SELECT cage_no FROM cages").fetchall()]
    conn.close()
    options = ''.join(f'<option>{c}</option>' for c in cages)
    now_dt = datetime.now().strftime("%Y-%m-%dT%H:%M")
    return render_page(f'''
    <div class="card"><div class="card-header">新增水质记录</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
    <div class="mb-2"><label>记录时间</label><input name="record_date" class="form-control" type="datetime-local" value="{now_dt}"></div>
    <div class="mb-2"><label>水温(℃)</label><input name="temperature" class="form-control" step="any"></div>
    <div class="mb-2"><label>溶氧(mg/L)</label><input name="oxygen" class="form-control" step="any"></div>
    <div class="mb-2"><label>pH值</label><input name="ph" class="form-control" step="any"></div>
    <div class="mb-2"><label>氨氮(mg/L)</label><input name="ammonia_nitrogen" class="form-control" step="any"></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/water/delete/<int:id>')
@login_required
def water_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM water_quality WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('water_list'))

# ---------- 收获 ----------
@app.route('/harvest')
@login_required
def harvest_list():
    conn = get_db()
    rows = conn.execute("SELECT id, cage_no, harvest_date, output_kg, average_weight, total_stocking, remark FROM harvest ORDER BY id DESC").fetchall()
    conn.close()
    new_rows = []
    for r in rows:
        survival = ((r[4] and r[3]/r[4]) / r[5] * 100) if r[4] and r[5] else 0
        new_rows.append((r[0], r[1], r[2], r[3], r[4], r[5], f"{survival:.1f}" if survival else "", r[6]))
    return render_page(table_template('收获管理', '/harvest', ['ID','网箱','收获日期','收获重量(kg)','平均体重(kg)','总放苗','成活率%','备注'], new_rows, check_permission('edit'), check_permission('delete')))

@app.route('/harvest/add', methods=['GET','POST'])
@login_required
def harvest_add():
    if not check_permission('edit'): abort(403)
    if request.method == 'POST':
        conn = get_db()
        cage = request.form['cage_no']
        total_stocked = conn.execute("SELECT SUM(quantity) FROM stocking WHERE cage_no=?", (cage,)).fetchone()[0] or 0
        if total_stocked == 0:
            return render_page('<div class="alert alert-danger">该网箱没有放苗记录，请先录入放苗数据</div>')
        conn.execute("INSERT INTO harvest (cage_no, harvest_date, output_kg, average_weight, total_stocking, remark) VALUES (?,?,?,?,?,?)",
                     (cage, request.form['harvest_date'], float(request.form['output_kg']),
                      float(request.form['average_weight']), total_stocked, request.form['remark']))
        conn.commit()
        conn.close()
        return redirect(url_for('harvest_list'))
    conn = get_db()
    cages = [r[0] for r in conn.execute("SELECT cage_no FROM cages").fetchall()]
    conn.close()
    options = ''.join(f'<option>{c}</option>' for c in cages)
    return render_page(f'''
    <div class="card"><div class="card-header">新增收获</div><div class="card-body">
    <form method="post"><div class="mb-2"><label>网箱</label><select name="cage_no" class="form-control">{options}</select></div>
    <div class="mb-2"><label>收获日期</label><input name="harvest_date" class="form-control" type="date" value="{datetime.now().strftime("%Y-%m-%d")}"></div>
    <div class="mb-2"><label>收获重量(kg)</label><input name="output_kg" class="form-control" step="any" required></div>
    <div class="mb-2"><label>平均出塘体重(kg/尾)</label><input name="average_weight" class="form-control" step="any" required></div>
    <div class="mb-2"><label>备注</label><textarea name="remark" class="form-control"></textarea></div>
    <button type="submit" class="btn btn-primary">保存</button></form></div></div>
    ''')

@app.route('/harvest/delete/<int:id>')
@login_required
def harvest_delete(id):
    if not check_permission('delete'): abort(403)
    conn = get_db()
    conn.execute("DELETE FROM harvest WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('harvest_list'))

# ---------- 启动 ----------
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)