"""Accounting reports must never dead-end on a missing fiscal year.

Regression (owner report): on an install whose business predates
fiscal-year auto-creation, EVERY accounting report — trial balance,
account ledger, statements — answered 400 «سال مالی جاری تعریف نشده
است» and the page only showed a generic error, leaving the whole
accounting section unusable. Resolution now falls back to the most
recent year, and auto-creates the default year when none exists.
"""

import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, BusinessMembership, FiscalYear
from ..services.accounting import create_posted_entry

User = get_user_model()

REPORT_URLS = (
    '/api/accounting/trial-balance/',
    '/api/accounting/income-statement/',
    '/api/accounting/balance-sheet/',
)


def _business(owner, name):
    business = Business.objects.create(name=name, template_key='retail')
    BusinessMembership.objects.create(
        business=business, user=owner, role='owner', is_default=True,
    )
    return business


class FiscalYearFallbackTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(username='fy-owner', password='x')
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_reports_auto_create_a_year_when_none_exists(self):
        business = _business(self.owner, 'بدون سال مالی')
        self.assertEqual(business.fiscal_years.count(), 0)
        for url in REPORT_URLS:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, (url, response.content))
        self.assertEqual(business.fiscal_years.count(), 1)
        self.assertIsNotNone(business.current_fiscal_year)

    def test_reports_fall_back_to_the_latest_year_when_none_is_current(self):
        business = _business(self.owner, 'سال غیرجاری')
        year = FiscalYear.objects.create(
            business=business, title='۱۴۰۳',
            start_date=datetime.date(2024, 3, 20),
            end_date=datetime.date(2025, 3, 19),
            is_current=False,
        )
        create_posted_entry(
            business, year.start_date, 'سند قدیمی',
            [('1101', 500, 0, None, ''), ('4101', 0, 500, None, '')],
        )
        response = self.client.get('/api/accounting/trial-balance/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['fiscal_year'], year.id)
        self.assertEqual(len(response.data['rows']), 2)

    def test_ledger_works_for_a_yearless_business(self):
        business = _business(self.owner, 'دفتر بدون سال')
        for url in REPORT_URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        account = business.accounts.first()
        if account is None:
            from ..services.accounting import seed_standard_chart

            seed_standard_chart(business)
            account = business.accounts.get(code='1101')
        response = self.client.get('/api/accounting/ledger/', {'account': account.id})
        self.assertEqual(response.status_code, 200, response.content)

    def test_unknown_explicit_year_still_400(self):
        _business(self.owner, 'صریح')
        response = self.client.get(
            '/api/accounting/trial-balance/', {'fiscal_year': 999999},
        )
        self.assertEqual(response.status_code, 400)
