"""Financial statements: income statement (سود و زیان) and balance sheet (ترازنامه).

Scenario (posted entries only — a large draft entry must be ignored):
- capital:      صندوق ۱٬۰۰۰٬۰۰۰ بدهکار / سرمایه ۱٬۰۰۰٬۰۰۰ بستانکار
- credit sale:  دریافتنی ۵۰۰٬۰۰۰ / درآمد فروش کالا ۵۰۰٬۰۰۰
- COGS:         بهای تمام‌شده ۲۰۰٬۰۰۰ / موجودی کالا ۲۰۰٬۰۰۰
- rent:         اجاره ۱۰۰٬۰۰۰ / صندوق ۱۰۰٬۰۰۰
Expected: income ۵۰۰٬۰۰۰, expenses ۳۰۰٬۰۰۰, profit ۲۰۰٬۰۰۰;
assets ۹۰۰٬۰۰۰ + ۵۰۰٬۰۰۰ − ۲۰۰٬۰۰۰ = ۱٬۲۰۰٬۰۰۰ = equity (۱٬۰۰۰٬۰۰۰ + profit).
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business

User = get_user_model()


class FinancialStatementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='fs-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'صورت‌های مالی تست', 'template_key': 'retail', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='صورت‌های مالی تست')
        self.fiscal_year = self.business.current_fiscal_year
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        accounts = self.client.get('/api/accounts/', **self.headers)
        self.by_code = {row['code']: row['id'] for row in accounts.data}

    def _post_entry(self, debit_code, credit_code, amount, day_offset, post=True):
        payload = {
            'date': (self.fiscal_year.start_date + timedelta(days=day_offset)).isoformat(),
            'description': 'سند صورت‌های مالی',
            'lines': [
                {'account': self.by_code[debit_code], 'debit': amount, 'credit': 0},
                {'account': self.by_code[credit_code], 'debit': 0, 'credit': amount},
            ],
        }
        created = self.client.post('/api/journal-entries/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        if post:
            posted = self.client.post(
                f"/api/journal-entries/{created.data['id']}/post/", {}, format='json', **self.headers
            )
            assert posted.status_code == 200, posted.content
        return created.data['id']

    def _seed_scenario(self):
        self._post_entry('1101', '3101', 1_000_000, 1)    # سرمایه
        self._post_entry('1103', '4101', 500_000, 2)      # فروش نسیه
        self._post_entry('5101', '1105', 200_000, 3)      # بهای تمام‌شده
        self._post_entry('5202', '1101', 100_000, 4)      # اجاره
        self._post_entry('5206', '1101', 999_999, 5, post=False)  # پیش‌نویس — نباید شمرده شود

    def test_income_statement_totals(self):
        self._seed_scenario()
        response = self.client.get('/api/accounting/income-statement/', **self.headers)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.data
        self.assertEqual(int(data['total_income']), 500_000)
        self.assertEqual(int(data['total_expenses']), 300_000)
        self.assertEqual(int(data['net_profit']), 200_000)
        expense_by_code = {section['code']: int(section['total']) for section in data['expense_sections']}
        self.assertEqual(expense_by_code, {'51': 200_000, '52': 100_000})
        income_rows = [row for section in data['income_sections'] for row in section['rows']]
        self.assertEqual([row['code'] for row in income_rows], ['4101'])

    def test_balance_sheet_balances_with_current_profit_in_equity(self):
        self._seed_scenario()
        response = self.client.get('/api/accounting/balance-sheet/', **self.headers)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.data
        self.assertEqual(int(data['total_assets']), 1_200_000)
        self.assertEqual(int(data['total_liabilities']), 0)
        self.assertEqual(int(data['current_period_profit']), 200_000)
        self.assertEqual(int(data['total_equity']), 1_200_000)
        self.assertTrue(data['is_balanced'])
        asset_rows = {
            row['code']: int(row['amount'])
            for section in data['asset_sections'] for row in section['rows']
        }
        self.assertEqual(asset_rows['1101'], 900_000)   # صندوق
        self.assertEqual(asset_rows['1105'], -200_000)  # موجودی (بستانکار خالص)

    def test_statements_require_business_context(self):
        # A caller with no membership has no accounting context and
        # still gets the explicit 400 (a member's default/single
        # business resolves without the header — see
        # test_accounting_business_fallback).
        outsider = User.objects.create_user(username='outsider', password='x')
        self.client.force_authenticate(outsider)
        for url in ('/api/accounting/income-statement/', '/api/accounting/balance-sheet/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 400, url)

    def test_empty_year_reports_zeroes_and_balances(self):
        response = self.client.get('/api/accounting/balance-sheet/', **self.headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(int(response.data['total_assets']), 0)
        self.assertTrue(response.data['is_balanced'])
        income = self.client.get('/api/accounting/income-statement/', **self.headers)
        self.assertEqual(int(income.data['net_profit']), 0)
