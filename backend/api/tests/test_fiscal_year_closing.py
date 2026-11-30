"""Fiscal-year closing: closing entry, lock enforcement, reopen.

Same scenario as the financial-statements tests: capital ۱٬۰۰۰٬۰۰۰,
credit sale ۵۰۰٬۰۰۰, COGS ۲۰۰٬۰۰۰, rent ۱۰۰٬۰۰۰ → profit ۲۰۰٬۰۰۰.
Closing must zero the income/expense accounts into retained earnings
(۳۱۰۲), keep the balance sheet balanced, and lock the year against
new/edited/posted journal entries until it is reopened.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, JournalEntry

User = get_user_model()


class FiscalYearClosingTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='fy-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'بستن سال مالی تست', 'template_key': 'retail', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='بستن سال مالی تست')
        self.fiscal_year = self.business.current_fiscal_year
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        accounts = self.client.get('/api/accounts/', **self.headers)
        self.by_code = {row['code']: row['id'] for row in accounts.data}

    def _entry(self, debit_code, credit_code, amount, day_offset, post=True):
        payload = {
            'date': (self.fiscal_year.start_date + timedelta(days=day_offset)).isoformat(),
            'description': 'سند تست بستن',
            'fiscal_year': self.fiscal_year.id,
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
        self._entry('1101', '3101', 1_000_000, 1)
        self._entry('1103', '4101', 500_000, 2)
        self._entry('5101', '1105', 200_000, 3)
        self._entry('5202', '1101', 100_000, 4)

    def _close(self):
        return self.client.post(
            f'/api/businesses/{self.business.id}/fiscal-years/{self.fiscal_year.id}/close/',
            {}, format='json',
        )

    def _reopen(self):
        return self.client.post(
            f'/api/businesses/{self.business.id}/fiscal-years/{self.fiscal_year.id}/reopen/',
            {}, format='json',
        )

    def test_close_zeroes_profit_and_loss_into_retained_earnings(self):
        self._seed_scenario()
        response = self._close()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.data['is_closed'])
        self.assertIsNotNone(response.data['closing_entry'])
        self.assertEqual(int(response.data['net_profit']), 200_000)

        income = self.client.get(
            '/api/accounting/income-statement/', {'fiscal_year': self.fiscal_year.id}, **self.headers
        ).data
        self.assertEqual(int(income['total_income']), 0)
        self.assertEqual(int(income['total_expenses']), 0)
        self.assertEqual(int(income['net_profit']), 0)

        sheet = self.client.get(
            '/api/accounting/balance-sheet/', {'fiscal_year': self.fiscal_year.id}, **self.headers
        ).data
        equity_rows = {
            row['code']: int(row['amount'])
            for section in sheet['equity_sections'] for row in section['rows']
        }
        self.assertEqual(equity_rows['3102'], 200_000)  # سود انباشته
        self.assertEqual(int(sheet['total_assets']), 1_200_000)
        self.assertEqual(int(sheet['total_equity']), 1_200_000)
        self.assertTrue(sheet['is_balanced'])

    def test_closed_year_rejects_new_and_posted_entries(self):
        draft_id = self._entry('5206', '1101', 50_000, 5, post=False)
        self._seed_scenario()
        self.assertEqual(self._close().status_code, 200)

        payload = {
            'date': (self.fiscal_year.start_date + timedelta(days=6)).isoformat(),
            'description': 'سند در سال بسته',
            'fiscal_year': self.fiscal_year.id,
            'lines': [
                {'account': self.by_code['5206'], 'debit': 1000, 'credit': 0},
                {'account': self.by_code['1101'], 'debit': 0, 'credit': 1000},
            ],
        }
        created = self.client.post('/api/journal-entries/', payload, format='json', **self.headers)
        self.assertEqual(created.status_code, 400, created.content)

        posted = self.client.post(
            f'/api/journal-entries/{draft_id}/post/', {}, format='json', **self.headers
        )
        self.assertEqual(posted.status_code, 400, posted.content)

    def test_double_close_rejected_and_reopen_restores(self):
        self._seed_scenario()
        self.assertEqual(self._close().status_code, 200)
        second = self._close()
        self.assertEqual(second.status_code, 400, second.content)

        reopened = self._reopen()
        self.assertEqual(reopened.status_code, 200, reopened.content)
        self.assertFalse(reopened.data['is_closed'])
        self.assertEqual(reopened.data['removed_closing_entries'], 1)
        self.assertFalse(
            JournalEntry.objects.filter(fiscal_year=self.fiscal_year, reference='fiscal-year-closing').exists()
        )
        income = self.client.get(
            '/api/accounting/income-statement/', {'fiscal_year': self.fiscal_year.id}, **self.headers
        ).data
        self.assertEqual(int(income['net_profit']), 200_000)

        # and the year can be closed again afterwards
        self.assertEqual(self._close().status_code, 200)

    def test_close_empty_year_marks_closed_without_entry(self):
        response = self._close()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.data['is_closed'])
        self.assertIsNone(response.data['closing_entry'])
        self.assertEqual(int(response.data['net_profit']), 0)
