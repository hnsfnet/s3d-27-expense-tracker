from decimal import Decimal

from repository import ExpenseRepository, BudgetRepository
from money import round_money, to_decimal


class TestExpenseRepository:
    def test_add_and_get_by_id(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        expense = ExpenseRepository.add(
            Decimal('19.99'), food['id'], '测试精度', '2026-06-22T08:00'
        )
        assert expense is not None
        assert expense['id'] is not None

        fetched = ExpenseRepository.get_by_id(expense['id'])
        assert fetched is not None
        assert fetched['category_id'] == food['id']
        assert fetched['category_name'] == '餐饮'
        assert fetched['note'] == '测试精度'
        assert fetched['spent_at'] == '2026-06-22T08:00'
        assert round_money(fetched['amount']) == Decimal('19.99')

    def test_delete_then_get_returns_none(self, temp_db, sample_expenses):
        eid = sample_expenses['food_lunch']['id']
        assert ExpenseRepository.get_by_id(eid) is not None

        ExpenseRepository.delete(eid)
        assert ExpenseRepository.get_by_id(eid) is None

    def test_get_latest_and_monthly_summary_only_returns_correct_month(
        self, temp_db, sample_expenses, sample_categories
    ):
        food = sample_categories['餐饮']
        transport = sample_categories['交通']

        summary_june = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        assert food['id'] in summary_june
        assert transport['id'] in summary_june
        assert summary_june[food['id']] == Decimal('20.00')
        assert summary_june[transport['id']] == Decimal('35.00')

        summary_may = ExpenseRepository.get_monthly_summary_by_category('2026-05')
        shopping = sample_categories['购物']
        assert shopping['id'] in summary_may
        assert food['id'] not in summary_may
        assert summary_may[shopping['id']] == Decimal('299.00')

        latest = ExpenseRepository.get_latest(limit=100)
        months = set(r['spent_at'][:7] for r in latest)
        assert '2026-06' in months
        assert '2026-05' in months

    def test_get_monthly_summary_filters_by_category(self, temp_db, sample_expenses, sample_categories):
        summary = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        assert len(summary) == 2
        food = sample_categories['餐饮']
        transport = sample_categories['交通']
        assert set(summary.keys()) == {food['id'], transport['id']}

    def test_amount_precision_not_lost(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        for amt in ['0.10', '0.20', '0.30']:
            ExpenseRepository.add(Decimal(amt), food['id'], '', '2026-06-10T12:00')

        summary = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        total = summary[food['id']]
        assert total == Decimal('0.60')
        assert str(total) == '0.60'

    def test_bulk_insert(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        data = [
            {'amount': Decimal('1.11'), 'category_id': food['id'], 'note': 'a', 'spent_at': '2026-06-01T01:00'},
            {'amount': Decimal('2.22'), 'category_id': food['id'], 'note': 'b', 'spent_at': '2026-06-02T02:00'},
            {'amount': Decimal('3.33'), 'category_id': food['id'], 'note': 'c', 'spent_at': '2026-06-03T03:00'},
        ]
        count = ExpenseRepository.bulk_insert(data)
        assert count == 3

        summary = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        assert summary[food['id']] == Decimal('6.66')


class TestBudgetRepository:
    def test_set_and_get_budget(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        BudgetRepository.upsert(food['id'], '2026-06', Decimal('2000.00'))

        result = BudgetRepository.get_by_month('2026-06')
        assert food['id'] in result
        assert result[food['id']] == Decimal('2000.00')

        specific = BudgetRepository.get_by_category_and_month(food['id'], '2026-06')
        assert specific is not None
        assert specific['limit_amount'] == Decimal('2000.00')
        assert specific['category_id'] == food['id']
        assert specific['month'] == '2026-06'

    def test_same_category_month_overwrites_not_duplicates(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        BudgetRepository.upsert(food['id'], '2026-06', Decimal('1000.00'))
        BudgetRepository.upsert(food['id'], '2026-06', Decimal('3000.00'))

        result = BudgetRepository.get_by_month('2026-06')
        assert len(result) == 1
        assert result[food['id']] == Decimal('3000.00')

        specific = BudgetRepository.get_by_category_and_month(food['id'], '2026-06')
        assert specific['limit_amount'] == Decimal('3000.00')

    def test_empty_month_returns_empty_dict(self, temp_db):
        result = BudgetRepository.get_by_month('1999-01')
        assert result == {}

    def test_non_existent_category_returns_none(self, temp_db):
        result = BudgetRepository.get_by_category_and_month(99999, '2026-06')
        assert result is None

    def test_multiple_categories_separate(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        transport = sample_categories['交通']
        BudgetRepository.upsert(food['id'], '2026-06', Decimal('2000.00'))
        BudgetRepository.upsert(transport['id'], '2026-06', Decimal('500.00'))

        result = BudgetRepository.get_by_month('2026-06')
        assert len(result) == 2
        assert result[food['id']] == Decimal('2000.00')
        assert result[transport['id']] == Decimal('500.00')

        BudgetRepository.upsert(food['id'], '2026-07', Decimal('2500.00'))
        june = BudgetRepository.get_by_month('2026-06')
        july = BudgetRepository.get_by_month('2026-07')
        assert transport['id'] in june
        assert transport['id'] not in july
