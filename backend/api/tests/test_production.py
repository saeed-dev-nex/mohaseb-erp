"""Manufacturing: BOM CRUD, production completion (stock + costing),
cancellation reversal, and the negative-stock guard.

Scenario: component A bought ۱۰۰ × ۱٬۰۰۰, component B bought ۵۰ × ۲٬۰۰۰.
BOM for finished product F: A×۲ + B×۱ → unit material cost ۴٬۰۰۰.
Producing ۱۰ units consumes A:۲۰ / B:۱۰ and stocks F:۱۰ at avg ۴٬۰۰۰.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, Customer, InventorySettings, Product
from ..services.inventory import current_stock

User = get_user_model()


class ProductionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='prod-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'تولیدی تست', 'template_key': 'manufacturing', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='تولیدی تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.supplier = Customer.objects.create(
            business=self.business, name='تأمین‌کننده تست', party_role='supplier',
        )
        self.comp_a = self._product('A-1', 'ماده الف')
        self.comp_b = self._product('B-1', 'ماده ب')
        self.finished = self._product('F-1', 'محصول نهایی')
        self._buy(self.comp_a, 100, 1000)
        self._buy(self.comp_b, 50, 2000)

    def _product(self, code, name):
        created = self.client.post(
            '/api/products/',
            {'code': code, 'name': name, 'unit': 'عدد', 'sale_price': 9000},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        return Product.objects.get(code=code, business=self.business)

    def _buy(self, product, quantity, unit_price):
        fy = self.business.current_fiscal_year
        payload = {
            'supplier': self.supplier.id,
            'date': (fy.start_date + timedelta(days=5)).isoformat(),
            'lines': [{'product': product.id, 'quantity': quantity, 'unit_price': unit_price}],
        }
        created = self.client.post('/api/purchases/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        posted = self.client.post(
            f"/api/purchases/{created.data['id']}/post/", {}, format='json', **self.headers,
        )
        assert posted.status_code == 200, posted.content

    def _make_bom(self):
        payload = {
            'product': self.finished.id,
            'lines': [
                {'component': self.comp_a.id, 'quantity': '2'},
                {'component': self.comp_b.id, 'quantity': '1'},
            ],
        }
        created = self.client.post('/api/boms/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        return created.data

    def _make_order(self, quantity='10'):
        fy = self.business.current_fiscal_year
        payload = {
            'product': self.finished.id,
            'quantity': quantity,
            'date': (fy.start_date + timedelta(days=10)).isoformat(),
        }
        created = self.client.post('/api/production-orders/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        return created.data

    def test_bom_create_and_duplicate_rejected(self):
        bom = self._make_bom()
        self.assertEqual(len(bom['lines']), 2)
        payload = {
            'product': self.finished.id,
            'lines': [{'component': self.comp_a.id, 'quantity': '1'}],
        }
        duplicate = self.client.post('/api/boms/', payload, format='json', **self.headers)
        self.assertEqual(duplicate.status_code, 400)

    def test_complete_consumes_components_and_stocks_finished(self):
        self._make_bom()
        order = self._make_order('10')
        self.assertIsNotNone(order['bom'])  # auto-picked the active BOM

        completed = self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        assert completed.status_code == 200, completed.content
        self.assertEqual(completed.data['status'], 'completed')
        self.assertEqual(Decimal(completed.data['unit_material_cost']), Decimal(4000))
        self.assertEqual(len(completed.data['consumptions']), 2)

        self.assertEqual(current_stock(self.comp_a), Decimal(80))
        self.assertEqual(current_stock(self.comp_b), Decimal(40))
        self.assertEqual(current_stock(self.finished), Decimal(10))
        self.finished.refresh_from_db()
        self.assertEqual(self.finished.average_cost, Decimal(4000))

        again = self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        self.assertEqual(again.status_code, 400)

    def test_cancel_completed_order_reverses_stock(self):
        self._make_bom()
        order = self._make_order('10')
        self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        cancelled = self.client.post(
            f"/api/production-orders/{order['id']}/cancel/", {}, format='json', **self.headers,
        )
        assert cancelled.status_code == 200, cancelled.content
        self.assertEqual(cancelled.data['status'], 'cancelled')
        self.assertEqual(current_stock(self.comp_a), Decimal(100))
        self.assertEqual(current_stock(self.comp_b), Decimal(50))
        self.assertEqual(current_stock(self.finished), Decimal(0))
        self.finished.refresh_from_db()
        self.assertEqual(self.finished.average_cost, Decimal(0))

    def test_complete_without_bom_rejected(self):
        order = self._make_order('5')
        completed = self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        self.assertEqual(completed.status_code, 400)
        self.assertEqual(current_stock(self.finished), Decimal(0))

    def test_negative_stock_guard_blocks_completion(self):
        settings_obj, _ = InventorySettings.objects.get_or_create(business=self.business)
        settings_obj.block_negative_stock = True
        settings_obj.save(update_fields=['block_negative_stock'])
        self._make_bom()
        order = self._make_order('1000')
        completed = self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        self.assertEqual(completed.status_code, 400)
        self.assertEqual(current_stock(self.comp_a), Decimal(100))

    def _close_year(self):
        fy = self.business.current_fiscal_year
        fy.is_closed = True
        fy.save(update_fields=['is_closed'])
        return fy

    def test_closed_year_blocks_create_complete_and_cancel(self):
        self._make_bom()
        order = self._make_order('10')
        completed_order = self._make_order('5')
        done = self.client.post(
            f"/api/production-orders/{completed_order['id']}/complete/", {}, format='json', **self.headers,
        )
        assert done.status_code == 200, done.content
        fy = self._close_year()

        created = self.client.post(
            '/api/production-orders/',
            {
                'product': self.finished.id, 'quantity': '1', 'fiscal_year': fy.id,
                'date': (fy.start_date + timedelta(days=20)).isoformat(),
            },
            format='json', **self.headers,
        )
        self.assertEqual(created.status_code, 400)

        completed = self.client.post(
            f"/api/production-orders/{order['id']}/complete/", {}, format='json', **self.headers,
        )
        self.assertEqual(completed.status_code, 400)
        self.assertEqual(current_stock(self.finished), Decimal(5))

        cancelled = self.client.post(
            f"/api/production-orders/{completed_order['id']}/cancel/", {}, format='json', **self.headers,
        )
        self.assertEqual(cancelled.status_code, 400)
        self.assertEqual(current_stock(self.finished), Decimal(5))

    def test_order_date_outside_fiscal_year_rejected(self):
        self._make_bom()
        fy = self.business.current_fiscal_year
        created = self.client.post(
            '/api/production-orders/',
            {
                'product': self.finished.id, 'quantity': '1',
                'date': (fy.start_date - timedelta(days=10)).isoformat(),
            },
            format='json', **self.headers,
        )
        self.assertEqual(created.status_code, 400)
