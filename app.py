import csv
import io
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = 'expense-tracker-secret-key'

DATABASE = 'expenses.db'

CATEGORIES = ['餐饮', '交通', '购物', '娱乐', '住房', '其他']

DEFAULT_BUDGETS = {
    '餐饮': 2000,
    '交通': 500,
    '购物': 1000,
    '娱乐': 300,
    '住房': 3000,
    '其他': 200
}


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            note TEXT,
            spent_at TEXT NOT NULL
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            month TEXT NOT NULL,
            limit_amount REAL NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


@app.route('/')
def index():
    conn = get_db()
    expenses = conn.execute(
        'SELECT * FROM expenses ORDER BY spent_at DESC LIMIT 50'
    ).fetchall()
    conn.close()

    total = sum(float(row['amount']) for row in expenses)

    return render_template('index.html',
                           expenses=expenses,
                           categories=CATEGORIES,
                           total=total,
                           now=datetime.now().strftime('%Y-%m-%dT%H:%M'))


@app.route('/add', methods=['POST'])
def add_expense():
    amount = request.form.get('amount', type=float)
    category = request.form.get('category')
    note = request.form.get('note', '').strip()
    spent_at = request.form.get('spent_at')

    if not amount or amount <= 0:
        flash('请输入有效的金额', 'danger')
        return redirect(url_for('index'))

    if not category or category not in CATEGORIES:
        flash('请选择有效的分类', 'danger')
        return redirect(url_for('index'))

    if not spent_at:
        spent_at = datetime.now().isoformat(timespec='minutes')
    else:
        try:
            dt = datetime.fromisoformat(spent_at)
            spent_at = dt.isoformat(timespec='minutes')
        except ValueError:
            flash('时间格式不正确', 'danger')
            return redirect(url_for('index'))

    conn = get_db()
    conn.execute(
        'INSERT INTO expenses (amount, category, note, spent_at) VALUES (?, ?, ?, ?)',
        (amount, category, note, spent_at)
    )
    conn.commit()
    conn.close()

    flash(f'已添加：¥{amount:.2f} - {category}', 'success')
    return redirect(url_for('index'))


@app.route('/delete/<int:expense_id>', methods=['POST'])
def delete_expense(expense_id):
    conn = get_db()
    expense = conn.execute(
        'SELECT * FROM expenses WHERE id = ?',
        (expense_id,)
    ).fetchone()

    if expense:
        conn.execute('DELETE FROM expenses WHERE id = ?', (expense_id,))
        conn.commit()
        flash(f'已删除：¥{float(expense["amount"]):.2f} - {expense["category"]}', 'success')
    else:
        flash('记录不存在', 'danger')

    conn.close()
    return redirect(url_for('index'))


@app.route('/summary')
def summary():
    conn = get_db()

    months = conn.execute('''
        SELECT DISTINCT substr(spent_at, 1, 7) as month
        FROM expenses
        ORDER BY month DESC
    ''').fetchall()

    selected_month = request.args.get('month')
    if not selected_month and months:
        selected_month = months[0]['month']

    if not selected_month:
        selected_month = datetime.now().strftime('%Y-%m')

    summary_data = []
    monthly_total = 0.0

    if selected_month:
        rows = conn.execute('''
            SELECT category, SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
            GROUP BY category
            ORDER BY total DESC
        ''', (selected_month,)).fetchall()

        expense_map = {row['category']: float(row['total']) for row in rows}

        budget_rows = conn.execute('''
            SELECT category, limit_amount
            FROM budgets
            WHERE month = ?
        ''', (selected_month,)).fetchall()
        budget_map = {row['category']: float(row['limit_amount']) for row in budget_rows}

        for cat in CATEGORIES:
            total = expense_map.get(cat, 0.0)
            budget = budget_map.get(cat, DEFAULT_BUDGETS.get(cat, 0.0))
            remaining = budget - total
            summary_data.append({
                'category': cat,
                'total': total,
                'budget': budget,
                'remaining': remaining,
                'over_budget': total > budget
            })
            monthly_total += total

        summary_data.sort(key=lambda x: x['total'], reverse=True)

    all_months = conn.execute('''
        SELECT DISTINCT substr(spent_at, 1, 7) as month
        FROM expenses
        ORDER BY month DESC
    ''').fetchall()
    all_month_list = [m['month'] for m in all_months]

    current = datetime.now().replace(day=1)
    last_6_months = []
    for i in range(5, -1, -1):
        m = current - timedelta(days=current.day) + timedelta(days=1)
        m = m.replace(month=((current.month - 1 - i) % 12) + 1,
                      year=current.year - (1 if current.month - 1 - i < 0 else 0))
        last_6_months.append(m.strftime('%Y-%m'))

    trend_data = []
    for m in last_6_months:
        row = conn.execute('''
            SELECT SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
        ''', (m,)).fetchone()
        total = float(row['total']) if row['total'] else 0.0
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

    selected_month = request.args.get('month')
    if not selected_month:
        selected_month = datetime.now().strftime('%Y-%m')

    if request.method == 'POST':
        for cat in CATEGORIES:
            limit_str = request.form.get(f'budget_{cat}', '0')
            try:
                limit_amount = float(limit_str)
                if limit_amount < 0:
                    limit_amount = 0.0
            except ValueError:
                limit_amount = 0.0

            existing = conn.execute(
                'SELECT id FROM budgets WHERE category = ? AND month = ?',
                (cat, selected_month)
            ).fetchone()

            if existing:
                conn.execute(
                    'UPDATE budgets SET limit_amount = ? WHERE id = ?',
                    (limit_amount, existing['id'])
                )
            else:
                conn.execute(
                    'INSERT INTO budgets (category, month, limit_amount) VALUES (?, ?, ?)',
                    (cat, selected_month, limit_amount)
                )

        conn.commit()
        flash('预算已保存！', 'success')
        return redirect(url_for('budget', month=selected_month))

    budget_rows = conn.execute('''
        SELECT category, limit_amount
        FROM budgets
        WHERE month = ?
    ''', (selected_month,)).fetchall()
    budget_map = {row['category']: float(row['limit_amount']) for row in budget_rows}

    budget_data = []
    for cat in CATEGORIES:
        budget_data.append({
            'category': cat,
            'limit_amount': budget_map.get(cat, DEFAULT_BUDGETS.get(cat, 0.0))
        })

    all_months = conn.execute('''
        SELECT DISTINCT month FROM budgets ORDER BY month DESC
    ''').fetchall()
    all_month_list = [m['month'] for m in all_months]

    current_month = datetime.now().strftime('%Y-%m')
    if current_month not in all_month_list:
        all_month_list.insert(0, current_month)

    conn.close()

    return render_template('budget.html',
                           months=all_month_list,
                           selected_month=selected_month,
                           budget_data=budget_data)


@app.route('/import', methods=['GET', 'POST'])
def import_csv():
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
                amount = float(row[amount_idx].strip())
                if amount <= 0:
                    raise ValueError('金额必须大于0')
            except (ValueError, IndexError) as e:
                skip_count += 1
                skip_reasons.append(f'第{i}行：金额无效 ({row[amount_idx] if amount_idx < len(row) else "缺失"})')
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
                spent_at = dt.isoformat(timespec='minutes')
            except ValueError:
                skip_count += 1
                skip_reasons.append(f'第{i}行：日期格式不正确 ({date_str})')
                continue

            category = row[category_idx].strip()
            if category not in CATEGORIES:
                skip_count += 1
                skip_reasons.append(f'第{i}行：分类无效 ({category})')
                continue

            note = ''
            if note_idx is not None and note_idx < len(row):
                note = row[note_idx].strip()

            conn.execute(
                'INSERT INTO expenses (amount, category, note, spent_at) VALUES (?, ?, ?, ?)',
                (amount, category, note, spent_at)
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


if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
