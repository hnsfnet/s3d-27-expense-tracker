import os
import tempfile
from decimal import Decimal
from unittest.mock import patch

import pytest

from repository import (
    set_db_path, get_db_path,
    CategoryRepository, ExpenseRepository, BudgetRepository,
)


@pytest.fixture
def temp_db():
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    old_path = get_db_path()
    set_db_path(path)
    try:
        CategoryRepository.init_table()
        ExpenseRepository.init_table()
        BudgetRepository.init_table()
        yield path
    finally:
        set_db_path(old_path)
        if os.path.exists(path):
            os.unlink(path)


@pytest.fixture
def sample_categories(temp_db):
    cats = CategoryRepository.get_all()
    cat_map = {c['name']: c for c in cats}
    return cat_map


@pytest.fixture
def sample_expenses(temp_db, sample_categories):
    food = sample_categories['餐饮']
    transport = sample_categories['交通']
    shopping = sample_categories['购物']

    e1 = ExpenseRepository.add(
        Decimal('12.50'), food['id'], '午餐', '2026-06-15T12:30'
    )
    e2 = ExpenseRepository.add(
        Decimal('35.00'), transport['id'], '打车', '2026-06-16T09:00'
    )
    e3 = ExpenseRepository.add(
        Decimal('7.50'), food['id'], '早餐', '2026-06-17T08:00'
    )
    e4 = ExpenseRepository.add(
        Decimal('299.00'), shopping['id'], '买衣服', '2026-05-20T14:00'
    )
    return {
        'food_lunch': e1,
        'transport_taxi': e2,
        'food_breakfast': e3,
        'shopping_may': e4,
    }


@pytest.fixture
def test_app(temp_db):
    from app import create_app
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture
def client(test_app):
    return test_app.test_client()
