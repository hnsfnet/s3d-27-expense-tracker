import sqlite3
import os
import shutil
from decimal import Decimal, ROUND_HALF_UP

DATABASE = 'expenses.db'

DEFAULT_CATEGORIES = [
    ('餐饮', '🍜', 'danger'),
    ('交通', '🚗', 'info'),
    ('购物', '🛒', 'warning'),
    ('娱乐', '🎮', 'success'),
    ('住房', '🏠', 'secondary'),
    ('其他', '📦', 'secondary')
]


def round_money(value):
    return float(Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def migrate():
    if not os.path.exists(DATABASE):
        print('数据库文件不存在，无需迁移')
        return

    backup_file = DATABASE + '.backup'
    if not os.path.exists(backup_file):
        shutil.copy2(DATABASE, backup_file)
        print(f'已创建备份：{backup_file}')

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row[0] for row in cursor.fetchall()]
    print(f'当前表：{tables}')

    has_old_expenses = 'expenses' in tables
    has_old_budgets = 'budgets' in tables
    has_categories = 'categories' in tables

    if not has_categories:
        print('创建 categories 表...')
        cursor.execute('''
            CREATE TABLE categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                icon TEXT,
                color TEXT
            )
        ''')
        for name, icon, color in DEFAULT_CATEGORIES:
            cursor.execute(
                'INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)',
                (name, icon, color)
            )
        conn.commit()

    cursor.execute('SELECT * FROM categories ORDER BY id')
    cat_rows = cursor.fetchall()
    cat_name_to_id = {row[1]: row[0] for row in cat_rows}
    print(f'分类映射：{cat_name_to_id}')

    old_expenses = []
    if has_old_expenses:
        cursor.execute('PRAGMA table_info(expenses)')
        cols = {row[1]: row[0] for row in cursor.fetchall()}
        print(f'expenses 表列：{cols}')

        if 'category' in cols and 'category_id' not in cols:
            print('发现旧版 expenses 表，开始迁移支出数据...')
            cursor.execute('SELECT id, amount, category, note, spent_at FROM expenses')
            old_expenses = cursor.fetchall()
            print(f'找到 {len(old_expenses)} 条旧支出记录')

    old_budgets = []
    if has_old_budgets:
        cursor.execute('PRAGMA table_info(budgets)')
        cols = {row[1]: row[0] for row in cursor.fetchall()}
        print(f'budgets 表列：{cols}')

        if 'category' in cols and 'category_id' not in cols:
            print('发现旧版 budgets 表，开始迁移预算数据...')
            cursor.execute('SELECT id, category, month, limit_amount FROM budgets')
            old_budgets = cursor.fetchall()
            print(f'找到 {len(old_budgets)} 条旧预算记录')

    if old_expenses or old_budgets:
        print('重建表结构...')

        cursor.execute('DROP TABLE IF EXISTS expenses_new')
        cursor.execute('''
            CREATE TABLE expenses_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                category_id INTEGER NOT NULL,
                note TEXT,
                spent_at TEXT NOT NULL,
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        ''')

        for old_id, amount, category_name, note, spent_at in old_expenses:
            amount = round_money(amount)
            category_id = cat_name_to_id.get(category_name)
            if not category_id:
                category_id = cat_name_to_id.get('其他')
                print(f'  记录 #{old_id}：未知分类「{category_name}」，迁移到「其他」')
            cursor.execute(
                'INSERT INTO expenses_new (id, amount, category_id, note, spent_at) VALUES (?, ?, ?, ?, ?)',
                (old_id, amount, category_id, note, spent_at)
            )

        cursor.execute('DROP TABLE IF EXISTS expenses')
        cursor.execute('ALTER TABLE expenses_new RENAME TO expenses')
        print(f'支出数据迁移完成：{len(old_expenses)} 条')

        cursor.execute('DROP TABLE IF EXISTS budgets_new')
        cursor.execute('''
            CREATE TABLE budgets_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                limit_amount REAL NOT NULL,
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        ''')

        for old_id, category_name, month, limit_amount in old_budgets:
            limit_amount = round_money(limit_amount)
            category_id = cat_name_to_id.get(category_name)
            if category_id:
                cursor.execute(
                    'INSERT INTO budgets_new (id, category_id, month, limit_amount) VALUES (?, ?, ?, ?)',
                    (old_id, category_id, month, limit_amount)
                )

        cursor.execute('DROP TABLE IF EXISTS budgets')
        cursor.execute('ALTER TABLE budgets_new RENAME TO budgets')
        print(f'预算数据迁移完成：{len(old_budgets)} 条')

        conn.commit()
    else:
        if has_old_expenses:
            cursor.execute('PRAGMA table_info(expenses)')
            cols = {row[1]: row[0] for row in cursor.fetchall()}
            if 'category_id' in cols:
                print('expenses 表已是最新结构，修复金额精度...')
                cursor.execute('SELECT id, amount FROM expenses')
                rows = cursor.fetchall()
                for row in rows:
                    old_id, amount = row
                    new_amount = round_money(amount)
                    if abs(amount - new_amount) > 0.0001:
                        cursor.execute(
                            'UPDATE expenses SET amount = ? WHERE id = ?',
                            (new_amount, old_id)
                        )
                conn.commit()
                print(f'已修复 {len(rows)} 条记录的金额精度')

        if has_old_budgets:
            cursor.execute('PRAGMA table_info(budgets)')
            cols = {row[1]: row[0] for row in cursor.fetchall()}
            if 'category_id' in cols:
                print('budgets 表已是最新结构，修复金额精度...')
                cursor.execute('SELECT id, limit_amount FROM budgets')
                rows = cursor.fetchall()
                for row in rows:
                    old_id, amount = row
                    new_amount = round_money(amount)
                    if abs(amount - new_amount) > 0.0001:
                        cursor.execute(
                            'UPDATE budgets SET limit_amount = ? WHERE id = ?',
                            (new_amount, old_id)
                        )
                conn.commit()
                print(f'已修复 {len(rows)} 条记录的金额精度')

    print()
    print('修复时区问题（将 UTC 时间转换为本地时间）...')
    cursor.execute('SELECT id, spent_at FROM expenses')
    rows = cursor.fetchall()
    fixed_count = 0
    import datetime
    from datetime import timedelta

    for old_id, spent_at in rows:
        if not spent_at:
            continue
        try:
            dt = datetime.datetime.fromisoformat(spent_at)
            if dt.tzinfo is None:
                if spent_at.endswith('Z') or 'T' in spent_at:
                    try:
                        dt_utc = datetime.datetime.fromisoformat(spent_at.replace('Z', '+00:00'))
                        local_offset = timedelta(hours=8)
                        dt_local = dt_utc + local_offset
                        new_spent_at = dt_local.strftime('%Y-%m-%dT%H:%M')
                        if new_spent_at != spent_at:
                            cursor.execute(
                                'UPDATE expenses SET spent_at = ? WHERE id = ?',
                                (new_spent_at, old_id)
                            )
                            fixed_count += 1
                    except ValueError:
                        pass
        except ValueError:
            continue

    if fixed_count > 0:
        conn.commit()
    print(f'已修复 {fixed_count} 条记录的时区问题')

    conn.close()
    print()
    print('✅ 迁移完成！')


if __name__ == '__main__':
    migrate()
