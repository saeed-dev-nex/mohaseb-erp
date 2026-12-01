"""Per-business money unit (تومان / ریال).

The unit denominates every stored amount of the business: entry and
display happen in it directly (no thousands-entry, no ×10 display
conversion). It is chosen at creation and locked once the business
holds financial records. The مؤدیان export is Rial-denominated, so
it converts only for Toman businesses.
"""

import datetime
import io
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from ..models import Business, Customer, Invoice, InvoiceItem, Service

User = get_user_model()


class BusinessCurrencyUnitTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='cur-admin', password='x')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _create_business(self, name, unit=None):
        payload = {'name': name, 'template_key': 'retail', 'person_type': 'legal'}
        if unit:
            payload['currency_unit'] = unit
        response = self.client.post('/api/businesses/', payload, format='json')
        assert response.status_code == 201, response.content
        return response

    def test_unit_defaults_to_toman_and_can_be_chosen_at_creation(self):
        self.assertEqual(self._create_business('پیش‌فرض').data['currency_unit'], 'toman')
        self.assertEqual(self._create_business('ریالی', 'rial').data['currency_unit'], 'rial')

    def test_unit_change_allowed_before_any_financial_record(self):
        created = self._create_business('تازه')
        business_id = created.data['id']
        response = self.client.patch(
            f'/api/businesses/{business_id}/', {'currency_unit': 'rial'}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['currency_unit'], 'rial')

    def test_unit_change_locked_after_an_invoice_exists(self):
        created = self._create_business('دارای سند')
        business = Business.objects.get(id=created.data['id'])
        customer = Customer.objects.create(business=business, name='مشتری')
        Invoice.objects.create(
            business=business, customer=customer,
            total_amount=Decimal(1000), tax=Decimal(0), status='paid',
            date=timezone.make_aware(datetime.datetime(2026, 4, 10, 10, 0)),
        )
        response = self.client.patch(
            f'/api/businesses/{business.id}/', {'currency_unit': 'rial'}, format='json',
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('currency_unit', response.data)
        business.refresh_from_db()
        self.assertEqual(business.currency_unit, 'toman')


class MoadianExportUnitTests(TestCase):
    """The export follows the business's unit: Toman → ×10, Rial → as-is."""

    def setUp(self):
        self.admin = User.objects.create_superuser(username='cur-tax', password='x')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _export_unit_price(self, unit):
        name = f'خروجی {unit}'
        response = self.client.post(
            '/api/businesses/',
            {'name': name, 'template_key': 'retail', 'person_type': 'legal',
             'currency_unit': unit},
            format='json',
        )
        assert response.status_code == 201, response.content
        business = Business.objects.get(name=name)
        headers = {'HTTP_X_BUSINESS_ID': str(business.id)}
        customer = Customer.objects.create(
            business=business, name='مشتری', national_id='1234567890',
        )
        invoice = Invoice.objects.create(
            business=business, customer=customer,
            total_amount=Decimal(2_000_000), tax=Decimal(10), status='paid',
            date=timezone.make_aware(datetime.datetime(2026, 4, 10, 10, 0)),
        )
        service = Service.objects.create(business=business, title='خدمت')
        InvoiceItem.objects.create(
            invoice=invoice, service=service, quantity=2,
            main_price=Decimal(1_000_000),
        )
        queued = self.client.post(
            '/api/moadian-submissions/queue/', {'invoice': invoice.id},
            format='json', **headers,
        )
        assert queued.status_code == 201, queued.content
        response = self.client.get(
            '/api/moadian-submissions/export-excel/', **headers,
        )
        assert response.status_code == 200, response.content
        rows = list(
            load_workbook(io.BytesIO(response.content))['صورتحساب‌ها']
            .iter_rows(values_only=True)
        )
        return rows[1][15]  # unit-price column

    def test_toman_business_exports_times_ten(self):
        self.assertEqual(self._export_unit_price('toman'), 10_000_000)

    def test_rial_business_exports_amounts_unchanged(self):
        self.assertEqual(self._export_unit_price('rial'), 1_000_000)
