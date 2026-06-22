from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

import pytest

from money import to_decimal


def _mock_expense(expense_id, amount='19.99', category_name='餐饮', note='测试'):
    return {
        'id': expense_id,
        'amount': to_decimal(amount),
        'amount_display': amount,
        'category_id': 1,
        'category_name': category_name,
        'category_icon': '🍜',
        'category_color': 'primary',
        'note': note,
        'spent_at': '2026-06-22T08:00',
        'spent_at_display': '2026-06-22 08:00',
    }


class TestAddExpenseRoute:
    def test_add_success_redirects(self, client):
        mock_exp = _mock_expense(1, '19.99', '餐饮')
        with patch('routes.ExpenseService.add', return_value=mock_exp) as mock_add:
            resp = client.post('/add', data={
                'amount': '19.99',
                'category': '1',
                'note': '测试',
                'spent_at': '2026-06-22T08:00',
            }, follow_redirects=False)

        assert resp.status_code == 302
        assert '/' in resp.headers['Location']
        mock_add.assert_called_once_with('19.99', 1, '测试', '2026-06-22T08:00')

    def test_add_amount_empty_returns_400(self, client):
        with patch('routes.ExpenseService.add') as mock_add:
            resp = client.post('/add', data={
                'amount': '',
                'category': '1',
                'note': '',
            })
        assert resp.status_code == 400
        mock_add.assert_not_called()

    def test_add_category_missing_returns_400(self, client):
        with patch('routes.ExpenseService.add') as mock_add:
            resp = client.post('/add', data={
                'amount': '10.00',
            })
        assert resp.status_code == 400
        mock_add.assert_not_called()

    def test_add_category_invalid_returns_400(self, client):
        with patch('routes.ExpenseService.add') as mock_add:
            resp = client.post('/add', data={
                'amount': '10.00',
                'category': 'not-an-int',
            })
        assert resp.status_code == 400
        mock_add.assert_not_called()

    def test_add_invalid_amount_value_returns_400(self, client):
        with patch(
            'routes.ExpenseService.add',
            side_effect=ValueError('请输入有效的金额')
        ) as mock_add:
            resp = client.post('/add', data={
                'amount': 'abc',
                'category': '1',
            })
        assert resp.status_code == 400
        mock_add.assert_called_once()


class TestDeleteExpenseRoute:
    def test_delete_existing_success(self, client):
        mock_exp = _mock_expense(42, '35.00', '交通', '打车')
        with patch('routes.ExpenseService.delete', return_value=mock_exp) as mock_del:
            resp = client.post('/delete/42', follow_redirects=False)

        assert resp.status_code == 302
        mock_del.assert_called_once_with(42)

    def test_delete_not_found_returns_404(self, client):
        with patch(
            'routes.ExpenseService.delete',
            side_effect=ValueError('记录不存在')
        ) as mock_del:
            resp = client.post('/delete/99999')

        assert resp.status_code == 404
        mock_del.assert_called_once_with(99999)


class TestSummaryRoute:
    def test_summary_with_data(self, client):
        months_data = ['2026-06', '2026-05']
        summary_result = {
            'summary_data': [
                {
                    'category_id': 1,
                    'category': '餐饮',
                    'icon': '🍜',
                    'color': 'primary',
                    'total': Decimal('20.00'),
                    'budget': Decimal('2000.00'),
                    'remaining': Decimal('1980.00'),
                    'over_budget': False,
                    'percentage': Decimal('1.0'),
                },
                {
                    'category_id': 2,
                    'category': '交通',
                    'icon': '🚗',
                    'color': 'info',
                    'total': Decimal('35.00'),
                    'budget': Decimal('500.00'),
                    'remaining': Decimal('465.00'),
                    'over_budget': False,
                    'percentage': Decimal('7.0'),
                },
            ],
            'monthly_total': Decimal('55.00'),
            'monthly_total_display': '55.00',
        }
        trend_data = [
            {'month': '2026-01', 'total': Decimal('0.00')},
            {'month': '2026-06', 'total': Decimal('55.00')},
        ]

        with patch('routes.ExpenseService.get_distinct_months', return_value=months_data), \
             patch('routes.ExpenseService.get_monthly_summary', return_value=summary_result) as mock_summary, \
             patch('routes.ExpenseService.get_trend', return_value=trend_data):
            resp = client.get('/summary?month=2026-06')

        assert resp.status_code == 200
        mock_summary.assert_called_once_with('2026-06')
        body = resp.get_data(as_text=True)
        assert '2026年06月' in body
        assert '55.00' in body

    def test_summary_empty_month_returns_no_data(self, client):
        months_data = ['2026-06']
        empty_summary = {
            'summary_data': [],
            'monthly_total': Decimal('0.00'),
            'monthly_total_display': '0.00',
        }
        trend_data = []

        with patch('routes.ExpenseService.get_distinct_months', return_value=months_data), \
             patch('routes.ExpenseService.get_monthly_summary', return_value=empty_summary) as mock_summary, \
             patch('routes.ExpenseService.get_trend', return_value=trend_data):
            resp = client.get('/summary?month=1999-01')

        assert resp.status_code == 200
        mock_summary.assert_called_once_with('1999-01')
        body = resp.get_data(as_text=True)
        assert '0.00' in body


class TestIndexRoute:
    def test_index_returns_200(self, client):
        latest_result = {
            'expenses': [
                _mock_expense(1, '12.50', '餐饮', '午餐'),
            ],
            'total': Decimal('12.50'),
            'total_display': '12.50',
        }
        categories = [
            {'id': 1, 'name': '餐饮', 'icon': '🍜', 'color': 'primary'},
        ]
        with patch('routes.ExpenseService.get_latest', return_value=latest_result), \
             patch('routes.CategoryService.get_all', return_value=categories), \
             patch('routes.DateTimeService.local_now') as mock_now:
            from datetime import datetime
            mock_now.return_value = datetime(2026, 6, 22, 8, 0)
            resp = client.get('/')

        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert '支出流水' in body
        assert '12.50' in body


class TestImportRoute:
    def test_import_get_page(self, client):
        resp = client.get('/import')
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert 'CSV' in body

    def test_import_success(self, client):
        csv_content = b'date,amount,category,note\n2026-06-01,10.00,\xe9\xa4\x90\xe9\xa5\xae,test\n'
        data = {
            'csv_file': (BytesIO(csv_content), 'test.csv'),
        }
        import_result = {
            'success_count': 1,
            'skip_count': 0,
            'skip_reasons': [],
        }
        with patch('routes.CsvService.import_from_file', return_value=import_result) as mock_import:
            resp = client.post(
                '/import',
                data=data,
                content_type='multipart/form-data',
                follow_redirects=False,
            )

        assert resp.status_code == 302
        mock_import.assert_called_once()

    def test_import_no_file_redirects(self, client):
        resp = client.post('/import', data={}, follow_redirects=False)
        assert resp.status_code == 302
