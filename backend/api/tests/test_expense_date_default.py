"""Regression: creating an expense without an explicit date must succeed.

Expense.date is a DateField whose default used to be ``timezone.now``
(a datetime). The row was saved, but serializing the just-created
instance crashed with HTTP 500, so clients retried and duplicated the
expense. The default is now ``timezone.localdate``.
"""

import datetime

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APITestCase

from api.models import Expense


class ExpenseDateDefaultTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='expense-manager', password='<redacted>', is_staff=True
        )
        self.client.force_authenticate(self.user)

    def test_create_expense_without_date_returns_201_with_todays_date(self):
        response = self.client.post(
            '/api/expenses/', {'title': 'هزینه بدون تاریخ', 'amount': '15000'}, format='json'
        )
        self.assertEqual(response.status_code, 201, getattr(response, 'data', None))
        self.assertEqual(response.data['date'], timezone.localdate().isoformat())
        self.assertEqual(Expense.objects.count(), 1)

    def test_model_default_is_a_plain_date(self):
        expense = Expense.objects.create(title='پیش‌فرض مدل', amount=1000)
        self.assertIsInstance(expense.date, datetime.date)
        self.assertNotIsInstance(expense.date, datetime.datetime)
        self.assertEqual(expense.date, timezone.localdate())
