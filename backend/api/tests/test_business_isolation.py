"""Businesses are fully independent: no list count, stat, dashboard
figure or reminder may include another business's records. (The
invoice stats action used to count the whole database, so a fresh
business showed «۱» for an invoice that only existed elsewhere.)"""

import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from ..models import (
    Business, BusinessMembership, Cheque, Customer, Expense,
    ExpenseCategory, Invoice,
)


class BusinessIsolationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser('boss', password='x')
        self.client.force_authenticate(self.admin)
        self.a = Business.objects.create(name='الف', template_key='supermarket')
        self.b = Business.objects.create(name='ب', template_key='supermarket')
        for biz in (self.a, self.b):
            BusinessMembership.objects.create(user=self.admin, business=biz, role='owner')
        self.ha = {'HTTP_X_BUSINESS_ID': str(self.a.id)}
        self.hb = {'HTTP_X_BUSINESS_ID': str(self.b.id)}

        # Everything lives in business B only.
        self.customer_b = Customer.objects.create(name='مشتری ب', business=self.b)
        self.invoice_b = Invoice.objects.create(
            customer=self.customer_b, business=self.b, status='pending',
            total_amount=Decimal('500000'),
            due_date=timezone.localdate() - datetime.timedelta(days=2),
        )
        category = ExpenseCategory.objects.create(name='اجاره', business=self.b)
        Expense.objects.create(
            business=self.b, category=category, amount=Decimal('700000'),
            date=timezone.localdate(),
        )
        Cheque.objects.create(
            customer=self.customer_b, cheque_number='999', bank_name='ملی',
            amount=Decimal('100000'), due_date=timezone.localdate(), status='pending',
        )

    def test_invoice_stats_scoped_to_selected_business(self):
        ra = self.client.get('/api/invoices/stats/', **self.ha)
        self.assertEqual(ra.data['all'], 0, ra.data)
        rb = self.client.get('/api/invoices/stats/', **self.hb)
        self.assertEqual(rb.data['all'], 1, rb.data)

    def test_invoice_list_count_scoped(self):
        def count_of(data):
            return data['count'] if isinstance(data, dict) else len(data)

        ra = self.client.get('/api/invoices/', **self.ha)
        self.assertEqual(count_of(ra.data), 0, ra.data)
        rb = self.client.get('/api/invoices/', **self.hb)
        self.assertEqual(count_of(rb.data), 1, rb.data)

    def test_dashboard_stats_scoped(self):
        ra = self.client.get('/api/dashboard/stats/', **self.ha)
        self.assertEqual(ra.data['total_invoices'], 0, ra.data)
        self.assertEqual(int(ra.data['total_expenses']), 0, ra.data)
        self.assertEqual(ra.data['total_customers'], 0, ra.data)
        rb = self.client.get('/api/dashboard/stats/', **self.hb)
        self.assertEqual(rb.data['total_invoices'], 1, rb.data)
        self.assertEqual(int(rb.data['total_expenses']), 700000, rb.data)

    def test_cheque_list_scoped_via_customer(self):
        ra = self.client.get('/api/cheques/', **self.ha)
        rows_a = ra.data['results'] if isinstance(ra.data, dict) else ra.data
        self.assertEqual(len(rows_a), 0, ra.data)
        rb = self.client.get('/api/cheques/', **self.hb)
        rows_b = rb.data['results'] if isinstance(rb.data, dict) else rb.data
        self.assertEqual(len(rows_b), 1, rb.data)

    def test_reminders_scoped(self):
        ra = self.client.get('/api/dashboard/reminders/', **self.ha)
        self.assertEqual(len(ra.data['overdue_invoices']), 0, ra.data)
        rb = self.client.get('/api/dashboard/reminders/', **self.hb)
        self.assertEqual(len(rb.data['overdue_invoices']), 1, rb.data)


class OpeningStockTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser('stockboss', password='x')
        self.client.force_authenticate(self.admin)
        self.biz = Business.objects.create(name='انبار تست', template_key='supermarket')
        BusinessMembership.objects.create(user=self.admin, business=self.biz, role='owner')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.biz.id)}

    def test_create_product_with_opening_stock(self):
        r = self.client.post(
            '/api/products/',
            {
                'name': 'برنج', 'unit': 'کیلوگرم', 'sale_price': '900000',
                'opening_stock': '40', 'opening_unit_cost': '600000',
            },
            format='json', **self.headers,
        )
        self.assertEqual(r.status_code, 201, r.content)
        from ..models import Product, StockMovement

        product = Product.objects.get(pk=r.data['id'])
        movement = StockMovement.objects.get(product=product)
        self.assertEqual(movement.kind, 'in_opening')
        self.assertEqual(movement.quantity, Decimal('40'))
        self.assertEqual(int(product.average_cost), 600000)
        listing = self.client.get('/api/products/', **self.headers)
        row = [p for p in listing.data if p['id'] == product.id][0]
        self.assertEqual(Decimal(str(row['current_stock'])), Decimal('40'))

    def test_create_product_without_opening_stock_has_no_movement(self):
        r = self.client.post(
            '/api/products/',
            {'name': 'چای', 'unit': 'عدد', 'sale_price': '1000'},
            format='json', **self.headers,
        )
        self.assertEqual(r.status_code, 201, r.content)
        from ..models import Product, StockMovement

        product = Product.objects.get(pk=r.data['id'])
        self.assertFalse(StockMovement.objects.filter(product=product).exists())
