import csv
import io
from datetime import datetime, timedelta

from config import Config
from money import (
    round_money, format_money, sum_money,
    subtract_money, greater_than, is_positive, to_decimal, money_percentage
)
from repository import (
    CategoryRepository, ExpenseRepository, BudgetRepository
)


class DateTimeService:
    @staticmethod
    def local_now():
        return datetime.now()

    @staticmethod
    def local_to_iso(dt):
        return dt.isoformat(timespec='minutes')

    @staticmethod
    def iso_to_local(s):
        return datetime.fromisoformat(s)

    @staticmethod
    def format_display(s):
        dt = DateTimeService.iso_to_local(s)
        return dt.strftime('%Y-%m-%d %H:%M')

    @staticmethod
    def get_month(s):
        dt = DateTimeService.iso_to_local(s)
        return dt.strftime('%Y-%m')

    @staticmethod
    def current_month():
        return DateTimeService.local_now().strftime('%Y-%m')

    @staticmethod
    def parse_datetime(s):
        if not s:
            return None
        try:
            return datetime.fromisoformat(s)
        except ValueError:
            return None

    @staticmethod
    def parse_date(s):
        if not s:
            return None
        try:
            if 'T' in s or ' ' in s:
                if ' ' in s:
                    s = s.replace(' ', 'T')
                return datetime.fromisoformat(s)
            else:
                dt = datetime.strptime(s, '%Y-%m-%d')
                return dt.replace(hour=0, minute=0)
        except ValueError:
            return None

    @staticmethod
    def last_n_months(n=6):
        current = DateTimeService.local_now().replace(day=1)
        result = []
        for i in range(n - 1, -1, -1):
            offset_month = current.month - 1 - i
            year_offset = offset_month // 12
            month = (offset_month % 12) + 1
            year = current.year + year_offset
            result.append(datetime(year, month, 1).strftime('%Y-%m'))
        return result


class CategoryService:
    @staticmethod
    def get_all():
        return CategoryRepository.get_all()

    @staticmethod
    def get_all_with_count():
        return CategoryRepository.get_all_with_count()

    @staticmethod
    def get_by_id(category_id):
        return CategoryRepository.get_by_id(category_id)

    @staticmethod
    def get_by_name(name):
        return CategoryRepository.get_by_name(name)

    @staticmethod
    def get_name_map():
        cats = CategoryRepository.get_all()
        return {c['name']: c['id'] for c in cats}

    @staticmethod
    def get_id_map():
        cats = CategoryRepository.get_all()
        return {c['id']: c for c in cats}

    @staticmethod
    def add(name, icon='📦', color='secondary'):
        if not name or not name.strip():
            raise ValueError('分类名称不能为空')

        valid_colors = [
            'primary', 'secondary', 'success', 'danger', 'warning', 'info', 'dark'
        ]
        if color not in valid_colors:
            color = 'secondary'

        existing = CategoryRepository.get_by_name(name.strip())
        if existing:
            raise ValueError('分类名称已存在')

        return CategoryRepository.add(name.strip(), icon, color)

    @staticmethod
    def delete(category_id, new_category_id=None):
        cat = CategoryRepository.get_by_id(category_id)
        if not cat:
            raise ValueError('分类不存在')

        expense_count = CategoryRepository.count_expenses(category_id)

        if expense_count > 0:
            if not new_category_id:
                raise ValueError(f'该分类下有 {expense_count} 条记录，需要选择迁移目标分类')

            if new_category_id == category_id:
                raise ValueError('不能迁移到同一个分类')

            target = CategoryRepository.get_by_id(new_category_id)
            if not target:
                raise ValueError('目标分类不存在')

            CategoryRepository.migrate_expenses(category_id, new_category_id)
            CategoryRepository.migrate_budgets(category_id, new_category_id)

        CategoryRepository.delete(category_id)
        return cat


class ExpenseService:
    @staticmethod
    def get_latest(limit=None):
        if limit is None:
            limit = Config.EXPENSES_PER_PAGE

        rows = ExpenseRepository.get_latest(limit)
        result = []
        total = to_decimal(0)

        for row in rows:
            amount = round_money(row['amount'])
            result.append({
                'id': row['id'],
                'amount': amount,
                'amount_display': format_money(amount),
                'category_id': row['category_id'],
                'category_name': row['category_name'],
                'category_icon': row['category_icon'],
                'category_color': row['category_color'],
                'note': row['note'],
                'spent_at': row['spent_at'],
                'spent_at_display': DateTimeService.format_display(row['spent_at']),
            })
            total += to_decimal(amount)

        return {
            'expenses': result,
            'total': round_money(total),
            'total_display': format_money(total),
        }

    @staticmethod
    def get_by_id(expense_id):
        row = ExpenseRepository.get_by_id(expense_id)
        if not row:
            return None
        amount = round_money(row['amount'])
        result = dict(row)
        result['amount'] = amount
        result['amount_display'] = format_money(amount)
        return result

    @staticmethod
    def add(amount, category_id, note='', spent_at_str=None):
        try:
            amount_dec = round_money(amount)
            if not is_positive(amount_dec):
                raise ValueError('金额必须大于0')
        except (ValueError, TypeError):
            raise ValueError('请输入有效的金额')

        cat = CategoryRepository.get_by_id(category_id)
        if not cat:
            raise ValueError('请选择有效的分类')

        if spent_at_str:
            dt = DateTimeService.parse_datetime(spent_at_str)
            if not dt:
                raise ValueError('时间格式不正确')
        else:
            dt = DateTimeService.local_now()

        spent_at_iso = DateTimeService.local_to_iso(dt)
        expense = ExpenseRepository.add(amount_dec, category_id, note, spent_at_iso)
        return {
            **expense,
            'amount': round_money(expense['amount']),
            'amount_display': format_money(expense['amount']),
        }

    @staticmethod
    def delete(expense_id):
        expense = ExpenseRepository.get_by_id(expense_id)
        if not expense:
            raise ValueError('记录不存在')

        ExpenseRepository.delete(expense_id)
        return {
            **expense,
            'amount': round_money(expense['amount']),
            'amount_display': format_money(expense['amount']),
        }

    @staticmethod
    def get_distinct_months():
        return ExpenseRepository.get_distinct_months()

    @staticmethod
    def get_monthly_summary(month):
        cat_id_map = CategoryService.get_id_map()
        expense_map = ExpenseRepository.get_monthly_summary_by_category(month)
        budget_map = BudgetRepository.get_by_month(month)

        summary_data = []
        monthly_total = to_decimal(0)

        for cat_id, cat_info in cat_id_map.items():
            cat_name = cat_info['name']
            total = expense_map.get(cat_id, to_decimal(0))
            budget = budget_map.get(cat_id, Config.get_default_budget(cat_name))
            remaining = subtract_money(budget, total)
            over_budget = greater_than(total, budget) and greater_than(budget, 0)

            summary_data.append({
                'category_id': cat_id,
                'category': cat_name,
                'icon': cat_info['icon'],
                'color': cat_info['color'],
                'total': total,
                'total_display': format_money(total),
                'budget': budget,
                'budget_display': format_money(budget),
                'remaining': remaining,
                'remaining_display': format_money(remaining),
                'over_budget': over_budget,
                'percentage': money_percentage(total, budget) if greater_than(budget, 0) else to_decimal(0),
            })
            monthly_total += to_decimal(total)

        summary_data.sort(key=lambda x: x['total'], reverse=True)

        return {
            'summary_data': summary_data,
            'monthly_total': round_money(monthly_total),
            'monthly_total_display': format_money(monthly_total),
        }

    @staticmethod
    def get_trend(months_list=None):
        if months_list is None:
            months_list = DateTimeService.last_n_months(6)
        return ExpenseRepository.get_trend(months_list)


class BudgetService:
    @staticmethod
    def get_by_month(month):
        cat_id_map = CategoryService.get_id_map()
        budget_map = BudgetRepository.get_by_month(month)

        result = []
        for cat_id, cat_info in cat_id_map.items():
            cat_name = cat_info['name']
            limit_amount = budget_map.get(cat_id, Config.get_default_budget(cat_name))
            result.append({
                'category_id': cat_id,
                'category': cat_name,
                'icon': cat_info['icon'],
                'color': cat_info['color'],
                'limit_amount': limit_amount,
                'limit_amount_display': format_money(limit_amount),
            })
        return result

    @staticmethod
    def save_month(month, budgets):
        cat_id_map = CategoryService.get_id_map()

        for cat_id, limit_amount in budgets.items():
            if cat_id not in cat_id_map:
                continue

            try:
                amount = round_money(limit_amount)
                if greater_than(0, amount):
                    amount = to_decimal(0)
            except ValueError:
                amount = to_decimal(0)

            BudgetRepository.upsert(cat_id, month, amount)

    @staticmethod
    def get_distinct_months():
        months = BudgetRepository.get_distinct_months()
        current = DateTimeService.current_month()
        if current not in months:
            months.insert(0, current)
        return months

    @staticmethod
    def check_over_budget(month, category_id):
        expense_map = ExpenseRepository.get_monthly_summary_by_category(month)
        budget_map = BudgetRepository.get_by_month(month)

        total = expense_map.get(category_id, to_decimal(0))
        budget = budget_map.get(category_id, to_decimal(0))

        if not greater_than(budget, 0):
            return {
                'is_over': False,
                'total': total,
                'budget': budget,
                'remaining': to_decimal(0),
            }

        return {
            'is_over': greater_than(total, budget),
            'total': total,
            'budget': budget,
            'remaining': subtract_money(budget, total),
        }


class CsvService:
    @staticmethod
    def import_from_file(file_content):
        reader = csv.reader(io.StringIO(file_content))
        rows = list(reader)

        if not rows:
            raise ValueError('CSV 文件为空')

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
            raise ValueError('CSV 文件缺少必要的列（日期、金额、分类）')

        cat_name_map = CategoryService.get_name_map()

        valid_expenses = []
        skip_count = 0
        skip_reasons = []

        for i, row in enumerate(rows[1:], start=2):
            if len(row) < max(date_idx, amount_idx, category_idx) + 1:
                skip_count += 1
                skip_reasons.append(f'第{i}行：列数不足')
                continue

            try:
                amount_val = round_money(row[amount_idx].strip())
                if not is_positive(amount_val):
                    raise ValueError()
            except (ValueError, IndexError):
                skip_count += 1
                val = row[amount_idx] if amount_idx < len(row) else '缺失'
                skip_reasons.append(f'第{i}行：金额无效 ({val})')
                continue

            date_str = row[date_idx].strip()
            dt = DateTimeService.parse_date(date_str)
            if not dt:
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

            spent_at = DateTimeService.local_to_iso(dt)
            valid_expenses.append({
                'amount': amount_val,
                'category_id': category_id,
                'note': note,
                'spent_at': spent_at,
            })

        success_count = ExpenseRepository.bulk_insert(valid_expenses)

        return {
            'success_count': success_count,
            'skip_count': skip_count,
            'skip_reasons': skip_reasons,
        }
