import sqlite3
from threading import local
from config import Config
from money import round_money, to_decimal


_thread_local = local()


def set_db_path(path):
    _thread_local.db_path = path


def get_db_path():
    return getattr(_thread_local, 'db_path', None) or Config.DATABASE_PATH


def get_db():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


class CategoryRepository:
    @staticmethod
    def init_table():
        conn = get_db()
        conn.execute('''
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                icon TEXT,
                color TEXT
            )
        ''')
        for name, icon, color in Config.DEFAULT_CATEGORIES:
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

    @staticmethod
    def get_all():
        conn = get_db()
        rows = conn.execute(
            'SELECT * FROM categories ORDER BY id'
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    @staticmethod
    def get_all_with_count():
        conn = get_db()
        rows = conn.execute('''
            SELECT c.*,
                   (SELECT COUNT(*) FROM expenses e WHERE e.category_id = c.id) as expense_count
            FROM categories c
            ORDER BY c.id
        ''').fetchall()
        conn.close()
        return [dict(row) for row in rows]

    @staticmethod
    def get_by_id(category_id):
        conn = get_db()
        row = conn.execute(
            'SELECT * FROM categories WHERE id = ?', (category_id,)
        ).fetchone()
        conn.close()
        return dict(row) if row else None

    @staticmethod
    def get_by_name(name):
        conn = get_db()
        row = conn.execute(
            'SELECT * FROM categories WHERE name = ?', (name,)
        ).fetchone()
        conn.close()
        return dict(row) if row else None

    @staticmethod
    def add(name, icon='📦', color='secondary'):
        conn = get_db()
        cursor = conn.execute(
            'INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)',
            (name, icon, color)
        )
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        return CategoryRepository.get_by_id(new_id)

    @staticmethod
    def delete(category_id):
        conn = get_db()
        conn.execute('DELETE FROM categories WHERE id = ?', (category_id,))
        conn.commit()
        conn.close()

    @staticmethod
    def count_expenses(category_id):
        conn = get_db()
        row = conn.execute(
            'SELECT COUNT(*) as cnt FROM expenses WHERE category_id = ?',
            (category_id,)
        ).fetchone()
        conn.close()
        return row['cnt'] if row else 0

    @staticmethod
    def migrate_expenses(from_id, to_id):
        conn = get_db()
        conn.execute(
            'UPDATE expenses SET category_id = ? WHERE category_id = ?',
            (to_id, from_id)
        )
        count = conn.total_changes
        conn.commit()
        conn.close()
        return count

    @staticmethod
    def migrate_budgets(from_id, to_id):
        conn = get_db()
        conn.execute(
            'UPDATE budgets SET category_id = ? WHERE category_id = ?',
            (to_id, from_id)
        )
        count = conn.total_changes
        conn.commit()
        conn.close()
        return count


class ExpenseRepository:
    @staticmethod
    def init_table():
        conn = get_db()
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
        conn.commit()
        conn.close()

    @staticmethod
    def get_latest(limit=50):
        conn = get_db()
        rows = conn.execute('''
            SELECT e.*, c.name as category_name, c.icon as category_icon, c.color as category_color
            FROM expenses e
            LEFT JOIN categories c ON e.category_id = c.id
            ORDER BY e.spent_at DESC
            LIMIT ?
        ''', (limit,)).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    @staticmethod
    def get_by_id(expense_id):
        conn = get_db()
        row = conn.execute('''
            SELECT e.*, c.name as category_name
            FROM expenses e
            LEFT JOIN categories c ON e.category_id = c.id
            WHERE e.id = ?
        ''', (expense_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    @staticmethod
    def add(amount, category_id, note, spent_at):
        amount_val = float(round_money(amount))
        conn = get_db()
        cursor = conn.execute(
            'INSERT INTO expenses (amount, category_id, note, spent_at) VALUES (?, ?, ?, ?)',
            (amount_val, category_id, note, spent_at)
        )
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        return ExpenseRepository.get_by_id(new_id)

    @staticmethod
    def delete(expense_id):
        conn = get_db()
        conn.execute('DELETE FROM expenses WHERE id = ?', (expense_id,))
        conn.commit()
        conn.close()

    @staticmethod
    def get_distinct_months():
        conn = get_db()
        rows = conn.execute('''
            SELECT DISTINCT substr(spent_at, 1, 7) as month
            FROM expenses
            ORDER BY month DESC
        ''').fetchall()
        conn.close()
        return [row['month'] for row in rows]

    @staticmethod
    def get_monthly_summary_by_category(month):
        conn = get_db()
        rows = conn.execute('''
            SELECT category_id, SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
            GROUP BY category_id
            ORDER BY total DESC
        ''', (month,)).fetchall()
        conn.close()
        result = {}
        for row in rows:
            result[row['category_id']] = round_money(row['total'])
        return result

    @staticmethod
    def get_monthly_total(month):
        conn = get_db()
        row = conn.execute('''
            SELECT SUM(amount) as total
            FROM expenses
            WHERE substr(spent_at, 1, 7) = ?
        ''', (month,)).fetchone()
        conn.close()
        return round_money(row['total']) if row and row['total'] else to_decimal(0)

    @staticmethod
    def get_trend(months_list):
        conn = get_db()
        result = []
        for month in months_list:
            row = conn.execute('''
                SELECT SUM(amount) as total
                FROM expenses
                WHERE substr(spent_at, 1, 7) = ?
            ''', (month,)).fetchone()
            total = round_money(row['total']) if row and row['total'] else to_decimal(0)
            result.append({'month': month, 'total': total})
        conn.close()
        return result

    @staticmethod
    def bulk_insert(expense_list):
        conn = get_db()
        count = 0
        for exp in expense_list:
            amount_val = float(round_money(exp['amount']))
            conn.execute(
                'INSERT INTO expenses (amount, category_id, note, spent_at) VALUES (?, ?, ?, ?)',
                (amount_val, exp['category_id'], exp['note'], exp['spent_at'])
            )
            count += 1
        conn.commit()
        conn.close()
        return count


class BudgetRepository:
    @staticmethod
    def init_table():
        conn = get_db()
        conn.execute('''
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                limit_amount REAL NOT NULL,
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        ''')
        conn.commit()
        conn.close()

    @staticmethod
    def get_by_month(month):
        conn = get_db()
        rows = conn.execute('''
            SELECT category_id, limit_amount
            FROM budgets
            WHERE month = ?
        ''', (month,)).fetchall()
        conn.close()
        result = {}
        for row in rows:
            result[row['category_id']] = round_money(row['limit_amount'])
        return result

    @staticmethod
    def get_by_category_and_month(category_id, month):
        conn = get_db()
        row = conn.execute('''
            SELECT * FROM budgets
            WHERE category_id = ? AND month = ?
        ''', (category_id, month)).fetchone()
        conn.close()
        if row:
            d = dict(row)
            d['limit_amount'] = round_money(d['limit_amount'])
            return d
        return None

    @staticmethod
    def upsert(category_id, month, limit_amount):
        limit_val = float(round_money(limit_amount))
        conn = get_db()
        existing = conn.execute(
            'SELECT id FROM budgets WHERE category_id = ? AND month = ?',
            (category_id, month)
        ).fetchone()
        if existing:
            conn.execute(
                'UPDATE budgets SET limit_amount = ? WHERE id = ?',
                (limit_val, existing['id'])
            )
        else:
            conn.execute(
                'INSERT INTO budgets (category_id, month, limit_amount) VALUES (?, ?, ?)',
                (category_id, month, limit_val)
            )
        conn.commit()
        conn.close()

    @staticmethod
    def get_distinct_months():
        conn = get_db()
        rows = conn.execute('''
            SELECT DISTINCT month FROM budgets ORDER BY month DESC
        ''').fetchall()
        conn.close()
        return [row['month'] for row in rows]
