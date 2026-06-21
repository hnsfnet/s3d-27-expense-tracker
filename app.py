import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = 'expense-tracker-secret-key'

DATABASE = 'expenses.db'

CATEGORIES = ['餐饮', '交通', '购物', '娱乐', '住房', '其他']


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

        for row in rows:
            summary_data.append({
                'category': row['category'],
                'total': float(row['total'])
            })
            monthly_total += float(row['total'])

    conn.close()

    return render_template('summary.html',
                           months=[m['month'] for m in months],
                           selected_month=selected_month,
                           summary_data=summary_data,
                           monthly_total=monthly_total)


if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
