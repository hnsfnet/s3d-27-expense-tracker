from decimal import Decimal

import pytest

from services import ExpenseService, BudgetService, CsvService
from repository import ExpenseRepository, BudgetRepository
from money import to_decimal


class TestExpenseServiceMonthlySummary:
    def test_multiple_categories_summary_correct(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        transport = sample_categories['交通']

        ExpenseRepository.add(to_decimal('12.50'), food['id'], '', '2026-06-01T12:00')
        ExpenseRepository.add(to_decimal('7.50'), food['id'], '', '2026-06-15T08:00')
        ExpenseRepository.add(to_decimal('35.00'), transport['id'], '', '2026-06-10T09:00')
        ExpenseRepository.add(to_decimal('100.00'), food['id'], '', '2026-05-20T12:00')

        result = ExpenseService.get_monthly_summary('2026-06')
        summary_data = result['summary_data']

        food_data = next(d for d in summary_data if d['category'] == '餐饮')
        transport_data = next(d for d in summary_data if d['category'] == '交通')

        assert food_data['total'] == Decimal('20.00')
        assert food_data['total_display'] == '20.00'
        assert transport_data['total'] == Decimal('35.00')
        assert result['monthly_total'] == Decimal('55.00')
        assert result['monthly_total_display'] == '55.00'

    def test_empty_month_returns_empty(self, temp_db):
        result = ExpenseService.get_monthly_summary('1999-01')
        assert result['monthly_total'] == Decimal('0.00')
        for item in result['summary_data']:
            assert item['total'] == Decimal('0.00')

    def test_amount_precision_in_summary(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        for amt in ['0.10', '0.20', '0.30']:
            ExpenseRepository.add(to_decimal(amt), food['id'], '', '2026-06-10T12:00')

        result = ExpenseService.get_monthly_summary('2026-06')
        food_data = next(d for d in result['summary_data'] if d['category'] == '餐饮')
        assert food_data['total'] == Decimal('0.60')
        assert str(food_data['total']) == '0.60'
        assert result['monthly_total'] == Decimal('0.60')

    def test_budget_remaining_and_over_flag(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        BudgetRepository.upsert(food['id'], '2026-06', to_decimal('50.00'))

        ExpenseRepository.add(to_decimal('30.00'), food['id'], '', '2026-06-01T12:00')
        result = ExpenseService.get_monthly_summary('2026-06')
        food_data = next(d for d in result['summary_data'] if d['category'] == '餐饮')
        assert food_data['remaining'] == Decimal('20.00')
        assert food_data['over_budget'] is False


class TestBudgetServiceOverBudget:
    def _setup_category(self, sample_categories, name='餐饮'):
        return sample_categories[name]['id']

    def test_not_over_when_under_budget(self, temp_db, sample_categories):
        food_id = self._setup_category(sample_categories)
        BudgetRepository.upsert(food_id, '2026-06', to_decimal('100.00'))
        ExpenseRepository.add(to_decimal('50.00'), food_id, '', '2026-06-01T12:00')

        result = BudgetService.check_over_budget('2026-06', food_id)
        assert result['is_over'] is False
        assert result['remaining'] == Decimal('50.00')

    def test_not_over_when_exactly_equal(self, temp_db, sample_categories):
        food_id = self._setup_category(sample_categories)
        BudgetRepository.upsert(food_id, '2026-06', to_decimal('100.00'))
        ExpenseRepository.add(to_decimal('50.00'), food_id, '', '2026-06-01T12:00')
        ExpenseRepository.add(to_decimal('50.00'), food_id, '', '2026-06-02T12:00')

        result = BudgetService.check_over_budget('2026-06', food_id)
        assert result['is_over'] is False
        assert result['remaining'] == Decimal('0.00')

    def test_over_when_exceeds_budget(self, temp_db, sample_categories):
        food_id = self._setup_category(sample_categories)
        BudgetRepository.upsert(food_id, '2026-06', to_decimal('100.00'))
        ExpenseRepository.add(to_decimal('150.00'), food_id, '', '2026-06-01T12:00')

        result = BudgetService.check_over_budget('2026-06', food_id)
        assert result['is_over'] is True
        assert result['remaining'] == Decimal('-50.00')

    def test_no_budget_never_over(self, temp_db, sample_categories):
        food_id = self._setup_category(sample_categories)
        ExpenseRepository.add(to_decimal('9999.00'), food_id, '', '2026-06-01T12:00')

        result = BudgetService.check_over_budget('2026-06', food_id)
        assert result['is_over'] is False

    def test_save_and_get_budget_month(self, temp_db, sample_categories):
        food_id = sample_categories['餐饮']['id']
        transport_id = sample_categories['交通']['id']

        budgets_input = {
            food_id: to_decimal('1500.00'),
            transport_id: to_decimal('400.00'),
        }
        BudgetService.save_month('2026-06', budgets_input)

        saved = BudgetService.get_by_month('2026-06')
        saved_map = {b['category_id']: b['limit_amount'] for b in saved}
        assert saved_map[food_id] == Decimal('1500.00')
        assert saved_map[transport_id] == Decimal('400.00')


class TestCsvServiceImport:
    def test_valid_csv_import_correctly(self, temp_db, sample_categories):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026-06-01,12.50,餐饮,午餐\n"
            "2026-06-02,35.00,交通,打车\n"
            "2026-06-03,299,购物,买衣服\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 3
        assert result['skip_count'] == 0
        assert result['skip_reasons'] == []

        summary = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        food = sample_categories['餐饮']
        transport = sample_categories['交通']
        shopping = sample_categories['购物']
        assert summary[food['id']] == Decimal('12.50')
        assert summary[transport['id']] == Decimal('35.00')
        assert summary[shopping['id']] == Decimal('299.00')

    def test_invalid_amount_skipped(self, temp_db):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026-06-01,abc,餐饮,午餐\n"
            "2026-06-01,-5,餐饮,负数\n"
            "2026-06-02,35.00,交通,打车\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 1
        assert result['skip_count'] == 2
        assert any('金额无效' in r for r in result['skip_reasons'])

    def test_invalid_date_skipped(self, temp_db, sample_categories):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026/06/01,12.50,餐饮,午餐\n"
            "not-a-date,35.00,交通,打车\n"
            "2026-06-03,10,购物,买东西\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 1
        assert result['skip_count'] == 2
        assert any('日期格式不正确' in r for r in result['skip_reasons'])

    def test_invalid_category_skipped(self, temp_db, sample_categories):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026-06-01,12.50,不存在的分类,午餐\n"
            "2026-06-02,35.00,餐饮,午餐\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 1
        assert result['skip_count'] == 1
        assert any('分类无效' in r for r in result['skip_reasons'])

    def test_amount_precision_in_csv(self, temp_db, sample_categories):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026-06-01,0.1,餐饮,\n"
            "2026-06-01,0.2,餐饮,\n"
            "2026-06-01,0.3,餐饮,\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 3

        summary = ExpenseRepository.get_monthly_summary_by_category('2026-06')
        food = sample_categories['餐饮']
        assert summary[food['id']] == Decimal('0.60')
        assert str(summary[food['id']]) == '0.60'

    def test_empty_csv_raises(self):
        with pytest.raises(ValueError, match='CSV 文件为空'):
            CsvService.import_from_file('')

    def test_missing_columns_raises(self):
        with pytest.raises(ValueError, match='缺少必要的列'):
            CsvService.import_from_file("随便,什么,列\n1,2,3\n")

    def test_mixed_row_valid_and_invalid(self, temp_db):
        csv_content = (
            "日期,金额,分类,备注\n"
            "2026-06-01,12.50,餐饮,午餐\n"
            "2026-06-01,abc,餐饮,bad\n"
            "2026-06-02,20.00,交通,\n"
            "bad-date,10.00,购物,x\n"
        )
        result = CsvService.import_from_file(csv_content)
        assert result['success_count'] == 2
        assert result['skip_count'] == 2


class TestExpenseServiceCrud:
    def test_add_valid_expense(self, temp_db, sample_categories):
        food = sample_categories['餐饮']
        exp = ExpenseService.add('19.99', food['id'], '测试', '2026-06-22T08:00')
        assert exp['amount'] == Decimal('19.99')
        assert exp['category_name'] == '餐饮'

    def test_add_invalid_amount_raises(self, temp_db, sample_categories):
        food_id = sample_categories['餐饮']['id']
        with pytest.raises(ValueError, match='有效的金额'):
            ExpenseService.add('abc', food_id, '', None)
        with pytest.raises(ValueError, match='有效的金额'):
            ExpenseService.add('-5', food_id, '', None)

    def test_add_invalid_category_raises(self, temp_db):
        with pytest.raises(ValueError, match='有效的分类'):
            ExpenseService.add('10', 99999, '', None)

    def test_add_invalid_date_raises(self, temp_db, sample_categories):
        food_id = sample_categories['餐饮']['id']
        with pytest.raises(ValueError, match='时间格式不正确'):
            ExpenseService.add('10', food_id, '', 'not-a-date')

    def test_delete_existing(self, temp_db, sample_expenses):
        eid = sample_expenses['food_lunch']['id']
        deleted = ExpenseService.delete(eid)
        assert deleted is not None
        assert ExpenseService.get_by_id(eid) is None

    def test_delete_not_found_raises(self, temp_db):
        with pytest.raises(ValueError, match='记录不存在'):
            ExpenseService.delete(99999)
