"""Accounting endpoints must not strand a member on a 400 just because
the browser sent no usable X-Business-Id header (cleared/stale local
storage): a default membership — or a single membership — is an
unambiguous accounting context. Ambiguous cases keep the 400."""

import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, BusinessMembership, FiscalYear

URLS = ('/api/accounts/', '/api/journal-entries/')


def make_business(name):
    return Business.objects.create(name=name, template_key='supermarket')


class AccountingBusinessFallbackTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('member', password='x')
        self.client.force_authenticate(self.user)

    def test_default_membership_resolves_without_header(self):
        biz = make_business('اصلی')
        other = make_business('دیگر')
        BusinessMembership.objects.create(user=self.user, business=biz, role='owner', is_default=True)
        BusinessMembership.objects.create(user=self.user, business=other, role='manager')
        for url in URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_single_membership_resolves_without_header(self):
        biz = make_business('تنها')
        BusinessMembership.objects.create(user=self.user, business=biz, role='accountant')
        for url in URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_stale_header_falls_back_to_default(self):
        biz = make_business('اصلی')
        BusinessMembership.objects.create(user=self.user, business=biz, role='owner', is_default=True)
        for url in URLS:
            r = self.client.get(url, HTTP_X_BUSINESS_ID='999999')
            self.assertEqual(r.status_code, 200, url)

    def test_ambiguous_memberships_still_400(self):
        BusinessMembership.objects.create(user=self.user, business=make_business('الف'), role='owner')
        BusinessMembership.objects.create(user=self.user, business=make_business('ب'), role='owner')
        for url in URLS:
            self.assertEqual(self.client.get(url).status_code, 400, url)

    def test_non_member_still_400(self):
        make_business('غریبه')
        for url in URLS:
            self.assertEqual(self.client.get(url).status_code, 400, url)

    def test_trial_balance_uses_fallback_and_current_year(self):
        biz = make_business('اصلی')
        BusinessMembership.objects.create(user=self.user, business=biz, role='owner', is_default=True)
        FiscalYear.objects.create(
            business=biz, title='۱۴۰۵',
            start_date=datetime.date(2026, 3, 21), end_date=datetime.date(2027, 3, 20),
            is_current=True,
        )
        r = self.client.get('/api/accounting/trial-balance/')
        self.assertEqual(r.status_code, 200)
