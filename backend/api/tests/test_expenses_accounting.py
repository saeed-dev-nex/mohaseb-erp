"""Expenses reach the general ledger automatically (item 2 rebuild).

An expense recorded for a business posts Dr <category account> /
Cr cash(1101)/bank(1102)/other-payables(2102) by payment method;
edits re-post, deletes remove the journal, categories are
business-scoped with ledger-mapped defaults seeded on first use,
and legacy business-less expenses stay unposted.
"""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, Expense, ExpenseCategory, JournalEntry


class ExpenseAccountingTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='exp-admin', password='<redacted>' + '-pass-12345',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'هزینه تست', 'template_key': 'retail',
             'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='هزینه تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}

    def _lines(self, entry_id):
        from api.models import JournalLine

        return {
            line.account.code: (line.debit, line.credit)
            for line in JournalLine.objects.filter(entry_id=entry_id)
        }

    def _create(self, **overrides):
        payload = {
            'title': 'اجاره ماهانه',
            'amount': 5000000,
            'date': '2026-04-05',
            'payment_method': 'bank',
        }
        payload.update(overrides)
        created = self.client.post(
            '/api/expenses/', payload, format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        return created.data

    def test_categories_seeded_with_account_mapping(self):
        response = self.client.get(
            '/api/expense-categories/', **self.headers,
        )
        assert response.status_code == 200, response.content
        rows = response.data['results'] if isinstance(
            response.data, dict,
        ) else response.data
        names = {row['name']: row['account_code'] for row in rows}
        assert names.get('اجاره و محل کار') == '5202'
        assert names.get('قبوض و انرژی') == '5203'
        assert names.get('تبلیغات و بازاریابی') == '5204'
        # Seeding happens once — a second list must not duplicate.
        again = self.client.get('/api/expense-categories/', **self.headers)
        rows2 = again.data['results'] if isinstance(
            again.data, dict,
        ) else again.data
        assert len(rows2) == len(rows)

    def test_create_posts_journal_bank_and_category_account(self):
        cats = self.client.get('/api/expense-categories/', **self.headers)
        rows = cats.data['results'] if isinstance(cats.data, dict) else cats.data
        rent = next(r for r in rows if r['name'] == 'اجاره و محل کار')
        data = self._create(category=rent['id'])
        assert data['journal_entry'] is not None
        assert data['business'] == self.business.id
        lines = self._lines(data['journal_entry'])
        assert lines['5202'][0] == 5000000  # debit rent expense
        assert lines['1102'][1] == 5000000  # credit bank

    def test_cash_and_credit_methods_credit_the_right_accounts(self):
        cash = self._create(title='خرید نقدی', payment_method='cash')
        assert self._lines(cash['journal_entry'])['1101'][1] == 5000000
        credit = self._create(title='خرید نسیه', payment_method='credit')
        lines = self._lines(credit['journal_entry'])
        assert lines['2102'][1] == 5000000
        # No category chosen → default expense account 5206.
        assert lines['5206'][0] == 5000000

    def test_update_reposts_and_delete_removes_journal(self):
        data = self._create()
        entry_id = data['journal_entry']
        updated = self.client.patch(
            f"/api/expenses/{data['id']}/",
            {'amount': 7000000, 'payment_method': 'cash'},
            format='json', **self.headers,
        )
        assert updated.status_code == 200, updated.content
        assert updated.data['journal_entry'] != entry_id
        assert not JournalEntry.objects.filter(id=entry_id).exists()
        lines = self._lines(updated.data['journal_entry'])
        assert lines['5206'][0] == 7000000
        assert lines['1101'][1] == 7000000
        new_entry = updated.data['journal_entry']
        deleted = self.client.delete(
            f"/api/expenses/{data['id']}/", **self.headers,
        )
        assert deleted.status_code == 204, deleted.content
        assert not JournalEntry.objects.filter(id=new_entry).exists()
        assert not Expense.objects.filter(id=data['id']).exists()

    def test_business_scoping_hides_other_business_expenses(self):
        mine = self._create()
        other = Business.objects.create(name='کسب‌وکار دیگر')
        Expense.objects.create(
            business=other, title='هزینه بیگانه', amount=100,
            date='2026-04-05',
        )
        listed = self.client.get('/api/expenses/', **self.headers)
        rows = listed.data['results'] if isinstance(
            listed.data, dict,
        ) else listed.data
        ids = {row['id'] for row in rows}
        assert mine['id'] in ids
        assert len(ids) == 1

    def test_category_from_another_business_is_rejected(self):
        other = Business.objects.create(name='کسب‌وکار سوم')
        foreign = ExpenseCategory.objects.create(
            business=other, name='دسته بیگانه', account_code='5202',
        )
        response = self.client.post(
            '/api/expenses/',
            {
                'title': 'هزینه با دسته بیگانه', 'amount': 1000,
                'date': '2026-04-05', 'category': foreign.id,
            },
            format='json', **self.headers,
        )
        assert response.status_code == 400, response.content
