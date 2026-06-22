import os
from decimal import Decimal


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'expense-tracker-secret-key')
    DATABASE_PATH = os.environ.get('DATABASE_PATH', 'expenses.db')
    TIMEZONE = os.environ.get('TIMEZONE', 'Asia/Shanghai')
    PORT = int(os.environ.get('PORT', 5000))
    DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

    DEFAULT_CATEGORIES = [
        ('餐饮', '🍜', 'danger'),
        ('交通', '🚗', 'info'),
        ('购物', '🛒', 'warning'),
        ('娱乐', '🎮', 'success'),
        ('住房', '🏠', 'secondary'),
        ('其他', '📦', 'secondary'),
    ]

    DEFAULT_BUDGETS = {
        '餐饮': Decimal('2000'),
        '交通': Decimal('500'),
        '购物': Decimal('1000'),
        '娱乐': Decimal('300'),
        '住房': Decimal('3000'),
        '其他': Decimal('200'),
    }

    EXPENSES_PER_PAGE = 50

    @classmethod
    def get_default_budget(cls, category_name):
        return cls.DEFAULT_BUDGETS.get(category_name, Decimal('0'))
