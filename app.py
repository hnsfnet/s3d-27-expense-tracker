import csv
import io
import sqlite3
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = 'expense-tracker-secret-key'

DATABASE = 'expenses.db'

DEFAULT_CATEGORIES = [
    ('餐饮', '🍜', 'danger'),
    ('交通', '🚗', 'info'),
    ('购物', '🛒', 'warning'),
    ('娱乐', '🎮', 'success'),
    ('住房', '🏠', 'secondary'),
    ('其他', '📦', 'secondary')
]

DEFAULT_BUDGETS = {
    '餐饮': 2000,
    '交通': 500,
    '购物': 1000,
    '娱乐': 300,
    '住房': 3000,
    '其他': 200
}


def round_money(value):
    return float(Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            icon TEXT,
            color TEXT
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            category_id INTEGER NOT NULL,
            note TEXT,
            spent_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            month TEXT NOT NULL,
            limit_amount REAL NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    ''')

    for name, icon, color in DEFAULT_CATEGORIES:
        existing = conn.execute(
            'SELECT id FROM categories WHERE name = ?', (name,)
        ).fetchone()
        if not existing:
            conn.execute(
                'INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)',
                (name, icon, color)
            )

    conn.commit()
    conn.close()


def get_categories():
    conn = get_db()
    rows = conn.execute('SELECT * FROM categories ORDER BY id').fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_category_names():
    cats = get_categories()
    return [c['name'] for c in cats]


def get_category_map():
    cats = get_categories()
    return {c['name']: c['id'] for c in cats}


def get_category_id_map():
    cats = get_categories()
    return {c['id']: c for c in cats}


def local_now():
    return datetime.now()


def local_to_iso(dt):
    return dt.isoformat(timespec='minutes')


def iso_to_local(s):
    return datetime.fromisoformat(s)


def format_date_display(s):
    dt = iso_to_local(s)
    return dt.strftime('%Y-%m-%d %H:%M')


def get_month(s):
    dt = iso_to_local(s)
    return dt.strftime('%Y-%m')


@app.route('/')
def index():
    conn = get_db()
    rows = conn.execute('''
        SELECT e.*, c.name as category_name, c.icon as category_icon, c.color as category_color
        FROM expenses e
        LEFT JOIN categories c ON e.category_id = c.id
        ORDER BY e.spent_at DESC
        LIMIT 50
    ''').fetchall()

    expenses = []
    total = Decimal('0')
    for row in rows:
        amount = round_money(row['amount'])
        expenses.append({
            'id': row['id'],
            'amount': amount,
            'category_id': row['category_id'],
            'category_name': row['category_name'],
            'category_icon': row['category_icon'],
            'category_color': row['category_color'],
            'note': row['note'],
            'spent_at': row['spent_at'],
            'spent_at_display': format_date_display(row['spent_at'])
        })
        total += Decimal(str(amount))

    conn.close()

    return render_template('index.html',
                           expenses=expenses,
                           categories=get_categories(),
                           total=round_money(total),
                           now=local_now().strftime('%Y-%m-%dT%H:%M'))


@app.route('/add', methods=['POST'])
def add_expense():
    amount_raw = request.form.get('amount')
    category_id = request.form.get('category', type=int)
    note = request.form.get('note', '').strip()
    spent_at = request.form.get('spent_at')

    cat_id_map = get_category_id_map()
    if not category_id or category_id not in cat_id_map:
        flash('请选择有效的分类', 'danger')
        return redirect(url_for('index'))

    try:
        amount = round_money(float(amount_raw))
        if amount <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        flash('请输入有效的金额', 'danger')
        return redirect(url_for('index'))

    if not spent_at:
        dt = local_now()
    else:
        try:
            dt = datetime.fromisoformat(spent_at)
        except ValueError:
            flash('时间格式不正确', 'danger')
            return redirect(url_for('index'))

    spent_at_iso = local_to_iso(dt)

    conn = get_db()
    conn.execute(
        'INSERT INTO expenses (amount, category_id, note, spent_at) VALUES (?, ?, ?, ?)',
        (amount, category_id, note, spent_at_iso)
    )
    conn.commit()
    conn.close()

    cat_name = cat_id_map[category_id]['name']
    flash(f'已添加：¥{amount:.2f} - {cat_name}', 'success')
    return redirect(url_for('index'))


@app.route('/delete/<int:expense_id>', methods=['POST'])
def delete_expense(expense_id):
    conn = get_db()
    expense = conn.execute('''
        SELECT e.*, c.name as category_name
        FROM expenses e
        LEFT JOIN categories c ON e.category_id = c.id
        WHERE e.id = ?
    ''', (expense_id,)).fetchone()

    if expense:
        conn.execute('DELETE FROM expenses WHERE id = ?', (expense_id,))
        conn.commit()
        amount = round_money(expense['amount'])
        flash(f'已删除：¥{amount:.2f} - {expense["category_name"]}', 'success')
    else:
        flash('记录不存在', 'danger')

    conn.close()
    return redirect(url_for('index'))


@app.route('/summary')
def summary():
    conn = get_db()
    cat_id_map = get_category_id_map()

    distinct_months = conn.execute('''
        SELECT DISTINCT substr(spent_at, 1, 7) as month
        FROM expenses
        ORDER BY month DESC
    ''').fetchall()
    all_month_list = [row['month'] for row in distinct_months]

    selected_month = request.args.get('month')
    if not selected_month and all_month_list:
        selected_month = all_month_list[0]
    if not selected_month:
        selected_month = local_now().strftime('%Y-%m')

    summary_data = []
    monthly_total = Decimal('0')

    if selected_month:
        expense_rows = conn.execute('''
            SELECT category_id, SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
            GROUP BY category_id
        ''', (selected_month,)).fetchall()

        expense_map = {row['category_id']: round_money(row['total']) for row in expense_rows}

        budget_rows = conn.execute('''
            SELECT category_id, limit_amount
            FROM budgets
            WHERE month = ?
        ''', (selected_month,)).fetchall()
        budget_map = {row['category_id']: round_money(row['limit_amount']) for row in budget_rows}

        for cat_id, cat_info in cat_id_map.items():
            cat_name = cat_info['name']
            total = expense_map.get(cat_id, 0.0)
            budget = budget_map.get(cat_id, DEFAULT_BUDGETS.get(cat_name, 0.0))
            remaining = round_money(budget - total)
            summary_data.append({
                'category_id': cat_id,
                'category': cat_name,
                'icon': cat_info['icon'],
                'color': cat_info['color'],
                'total': total,
                'budget': budget,
                'remaining': remaining,
                'over_budget': total > budget and budget > 0
            })
            monthly_total += Decimal(str(total))

        summary_data.sort(key=lambda x: x['total'], reverse=True)
        monthly_total = round_money(monthly_total)

    current = local_now().replace(day=1)
    last_6_months = []
    for i in range(5, -1, -1):
        offset_month = current.month - 1 - i
        year_offset = offset_month // 12
        month = (offset_month % 12) + 1
        year = current.year + year_offset
        m = datetime(year, month, 1)
        last_6_months.append(m.strftime('%Y-%m'))

    trend_data = []
    for m in last_6_months:
        row = conn.execute('''
            SELECT SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
        ''', (m,)).fetchone()
        total = round_money(row['total']) if row['total'] else 0.0
        trend_data.append({'month': m, 'total': total})

    conn.close()

    return render_template('summary.html',
                           months=all_month_list,
                           selected_month=selected_month,
                           summary_data=summary_data,
                           monthly_total=monthly_total,
                           trend_data=trend_data)


@app.route('/budget', methods=['GET', 'POST'])
def budget():
    conn = get_db()
    cat_id_map = get_category_id_map()

    selected_month = request.args.get('month')
    if not selected_month:
        selected_month = local_now().strftime('%Y-%m')

    if request.method == 'POST':
        for cat_id, cat_info in cat_id_map.items():
            cat_name = cat_info['name']
            limit_str = request.form.get(f'budget_{cat_id}', '0')
            try:
                limit_amount = round_money(float(limit_str))
                if limit_amount < 0:
                    limit_amount = 0.0
            except ValueError:
                limit_amount = 0.0

            existing = conn.execute(
                'SELECT id FROM budgets WHERE category_id = ? AND month = ?',
                (cat_id, selected_month)
            ).fetchone()

            if existing:
                conn.execute(
                    'UPDATE budgets SET limit_amount = ? WHERE id = ?',
                    (limit_amount, existing['id'])
                )
            else:
                conn.execute(
                    'INSERT INTO budgets (category_id, month, limit_amount) VALUES (?, ?, ?)',
                    (cat_id, selected_month, limit_amount)
                )

        conn.commit()
        flash('预算已保存！', 'success')
        return redirect(url_for('budget', month=selected_month))

    budget_rows = conn.execute('''
        SELECT category_id, limit_amount
        FROM budgets
        WHERE month = ?
    ''', (selected_month,)).fetchall()
    budget_map = {row['category_id']: round_money(row['limit_amount']) for row in budget_rows}

    budget_data = []
    for cat_id, cat_info in cat_id_map.items():
        cat_name = cat_info['name']
        budget_data.append({
            'category_id': cat_id,
            'category': cat_name,
            'icon': cat_info['icon'],
            'color': cat_info['color'],
            'limit_amount': budget_map.get(cat_id, DEFAULT_BUDGETS.get(cat_name, 0.0))
        })

    all_months = conn.execute('''
        SELECT DISTINCT month FROM budgets ORDER BY month DESC
    ''').fetchall()
    all_month_list = [m['month'] for m in all_months]

    current_month = local_now().strftime('%Y-%m')
    if current_month not in all_month_list:
        all_month_list.insert(0, current_month)

    conn.close()

    return render_template('budget.html',
                           months=all_month_list,
                           selected_month=selected_month,
                           budget_data=budget_data)


@app.route('/import', methods=['GET', 'POST'])
def import_csv():
    cat_name_map = get_category_map()

    if request.method == 'POST':
        file = request.files.get('csv_file')
        if not file or file.filename == '':
            flash('请选择要上传的 CSV 文件', 'danger')
            return redirect(url_for('import_csv'))

        if not file.filename.lower().endswith('.csv'):
            flash('请上传 CSV 格式的文件', 'danger')
            return redirect(url_for('import_csv'))

        content = file.read().decode('utf-8-sig')
        reader = csv.reader(io.StringIO(content))

        rows = list(reader)
        if not rows:
            flash('CSV 文件为空', 'danger')
            return redirect(url_for('import_csv'))

        header = [h.strip() for h in rows[0]]
        date_idx = None
        amount_idx = None
        category_idx = None
        note_idx = None

        for i, col in enumerate(header):
            col_lower = col.lower()
            if '日期' in col or 'date' in col_lower:
                date_idx = i
            elif '金额' in col or 'amount' in col_lower:
                amount_idx = i
            elif '分类' in col or '类别' in col or 'category' in col_lower:
                category_idx = i
            elif '备注' in col or '说明' in col or 'note' in col_lower or 'memo' in col_lower:
                note_idx = i

        if date_idx is None or amount_idx is None or category_idx is None:
            flash('CSV 文件缺少必要的列（日期、金额、分类）', 'danger')
            return redirect(url_for('import_csv'))

        conn = get_db()
        success_count = 0
        skip_count = 0
        skip_reasons = []

        for i, row in enumerate(rows[1:], start=2):
            if len(row) < max(date_idx, amount_idx, category_idx) + 1:
                skip_count += 1
                skip_reasons.append(f'第{i}行：列数不足')
                continue

            try:
                amount = round_money(float(row[amount_idx].strip()))
                if amount <= 0:
                    raise ValueError('金额必须大于0')
            except (ValueError, IndexError):
                skip_count += 1
                val = row[amount_idx] if amount_idx < len(row) else '缺失'
                skip_reasons.append(f'第{i}行：金额无效 ({val})')
                continue

            date_str = row[date_idx].strip()
            try:
                if 'T' in date_str or ' ' in date_str:
                    if ' ' in date_str:
                        date_str = date_str.replace(' ', 'T')
                    dt = datetime.fromisoformat(date_str)
                else:
                    dt = datetime.strptime(date_str, '%Y-%m-%d')
                    dt = dt.replace(hour=0, minute=0)
                spent_at = local_to_iso(dt)
            except ValueError:
                skip_count += 1
                skip_reasons.append(f'第{i}行：日期格式不正确 ({date_str})')
                continue

            category_name = row[category_idx].strip()
            if category_name not in cat_name_map:
                skip_count += 1
                skip_reasons.append(f'第{i}行：分类无效 ({category_name})')
                continue
            category_id = cat_name_map[category_name]

            note = ''
            if note_idx is not None and note_idx < len(row):
                note = row[note_idx].strip()

            conn.execute(
                'INSERT INTO expenses (amount, category_id, note, spent_at) VALUES (?, ?, ?, ?)',
                (amount, category_id, note, spent_at)
            )
            success_count += 1

        conn.commit()
        conn.close()

        flash(f'导入完成：成功 {success_count} 条，跳过 {skip_count} 条',
              'success' if success_count > 0 else 'warning')

        if skip_reasons:
            flash('跳过原因：' + '；'.join(skip_reasons[:10]) +
                  ('...' if len(skip_reasons) > 10 else ''), 'info')

        return redirect(url_for('import_csv'))

    return render_template('import.html')


@app.route('/categories', methods=['GET'])
def categories_manage():
    conn = get_db()
    cats = conn.execute(
        'SELECT c.*, (SELECT COUNT(*) FROM expenses e WHERE e.category_id = c.id) as expense_count '
        'FROM categories c ORDER BY c.id'
    ).fetchall()
    conn.close()
    return render_template('categories.html', categories=cats)


@app.route('/categories/add', methods=['POST'])
def category_add():
    name = request.form.get('name', '').strip()
    icon = request.form.get('icon', '📦').strip() or '📦'
    color = request.form.get('color', 'secondary').strip() or 'secondary'

    if not name:
        flash('分类名称不能为空', 'danger')
        return redirect(url_for('categories_manage'))

    valid_colors = ['primary', 'secondary', 'success', 'danger', 'warning', 'info', 'dark']
    if color not in valid_colors:
        color = 'secondary'

    conn = get_db()
    existing = conn.execute('SELECT id FROM categories WHERE name = ?', (name,)).fetchone()
    if existing:
        conn.close()
        flash('分类名称已存在', 'danger')
        return redirect(url_for('categories_manage'))

    conn.execute(
        'INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)',
        (name, icon, color)
    )
    conn.commit()
    conn.close()

    flash(f'已添加分类：{name}', 'success')
    return redirect(url_for('categories_manage'))


@app.route('/categories/delete/<int:cat_id>', methods=['POST'])
def category_delete(cat_id):
    conn = get_db()

    cat = conn.execute('SELECT * FROM categories WHERE id = ?', (cat_id,)).fetchone()
    if not cat:
        conn.close()
        flash('分类不存在', 'danger')
        return redirect(url_for('categories_manage'))

    expense_count = conn.execute(
        'SELECT COUNT(*) as cnt FROM expenses WHERE category_id = ?',
        (cat_id,)
    ).fetchone()['cnt']

    if expense_count > 0:
        new_cat_id = request.form.get('new_category_id', type=int)

        if not new_cat_id:
            valid_cats = conn.execute(
                'SELECT * FROM categories WHERE id != ? ORDER BY id',
                (cat_id,)
            ).fetchall()
            conn.close()
            return render_template('category_migrate.html',
                                   old_category=cat,
                                   expense_count=expense_count,
                                   categories=valid_cats)

        if new_cat_id == cat_id:
            conn.close()
            flash('不能迁移到同一个分类', 'danger')
            return redirect(url_for('categories_manage'))

        new_cat = conn.execute(
            'SELECT * FROM categories WHERE id = ?', (new_cat_id,)
        ).fetchone()
        if not new_cat:
            conn.close()
            flash('目标分类不存在', 'danger')
            return redirect(url_for('categories_manage'))

        conn.execute(
            'UPDATE expenses SET category_id = ? WHERE category_id = ?',
            (new_cat_id, cat_id)
        )
        conn.execute(
            'UPDATE budgets SET category_id = ? WHERE category_id = ?',
            (new_cat_id, cat_id)
        )
        flash(f'已将 {expense_count} 条记录迁移到「{new_cat["name"]}」', 'info')

    conn.execute('DELETE FROM categories WHERE id = ?', (cat_id,))
    conn.commit()
    conn.close()

    flash(f'已删除分类：{cat["name"]}', 'success')
    return redirect(url_for('categories_manage'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
