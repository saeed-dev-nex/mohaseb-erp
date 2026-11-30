"""Restaurant POS: tables, one-open-order-per-table, pay → paid invoice
with sale posting (revenue journal + product stock/COGS), cancel rules.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, Customer, Product, Service
from ..services.inventory import current_stock

User = get_user_model()


class PosTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='pos-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'رستوران تست', 'template_key': 'restaurant', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='رستوران تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.menu_item = Service.objects.create(
            business=self.business, title='چلوکباب کوبیده', default_main_price=50000,
        )
        self.supplier = Customer.objects.create(
            business=self.business, name='تأمین‌کننده تست', party_role='supplier',
        )
        created = self.client.post(
            '/api/products/',
            {'code': 'D-1', 'name': 'نوشابه', 'unit': 'عدد', 'sale_price': 8000},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        self.drink = Product.objects.get(code='D-1', business=self.business)
        self._buy_drinks(20, 3000)

    def _buy_drinks(self, quantity, unit_price):
        fy = self.business.current_fiscal_year
        payload = {
            'supplier': self.supplier.id,
            'date': (fy.start_date + timedelta(days=3)).isoformat(),
            'lines': [{'product': self.drink.id, 'quantity': quantity, 'unit_price': unit_price}],
        }
        created = self.client.post('/api/purchases/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        posted = self.client.post(
            f"/api/purchases/{created.data['id']}/post/", {}, format='json', **self.headers,
        )
        assert posted.status_code == 200, posted.content

    def _table(self, name='میز ۱'):
        created = self.client.post(
            '/api/pos-tables/', {'name': name, 'capacity': 4},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        return created.data

    def _order(self, table_id, lines=None, **extra):
        payload = {
            'table': table_id,
            'order_type': 'dine_in',
            'lines': lines if lines is not None else [
                {'service': self.menu_item.id, 'title': 'چلوکباب کوبیده', 'quantity': 2, 'unit_price': 50000},
                {'product': self.drink.id, 'title': 'نوشابه', 'quantity': 3, 'unit_price': 8000},
            ],
            **extra,
        }
        return self.client.post('/api/pos-orders/', payload, format='json', **self.headers)

    def test_table_crud_and_duplicate_name_rejected(self):
        table = self._table()
        self.assertIsNone(table['open_order_total'])
        duplicate = self.client.post(
            '/api/pos-tables/', {'name': 'میز ۱'}, format='json', **self.headers,
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_one_open_order_per_table(self):
        table = self._table()
        first = self._order(table['id'])
        assert first.status_code == 201, first.content
        second = self._order(table['id'])
        self.assertEqual(second.status_code, 400)

    def test_pay_creates_paid_invoice_and_posts_sale(self):
        table = self._table()
        order = self._order(table['id'], discount=4000)
        assert order.status_code == 201, order.content
        self.assertEqual(Decimal(order.data['subtotal']), Decimal(124000))
        self.assertEqual(Decimal(order.data['total']), Decimal(120000))

        tables = self.client.get('/api/pos-tables/', **self.headers)
        self.assertEqual(Decimal(tables.data[0]['open_order_total']), Decimal(120000))

        paid = self.client.post(
            f"/api/pos-orders/{order.data['id']}/pay/", {}, format='json', **self.headers,
        )
        assert paid.status_code == 200, paid.content
        self.assertEqual(paid.data['status'], 'paid')
        self.assertTrue(paid.data['invoice_number'])

        from ..models import Invoice

        invoice = Invoice.objects.get(id=paid.data['invoice'])
        self.assertEqual(invoice.status, 'paid')
        self.assertTrue(invoice.inventory_posted)
        self.assertIsNotNone(invoice.sales_journal_id)
        self.assertEqual(invoice.custom_fields.get('table_no'), 'میز ۱')
        # Product line deducted from stock (20 bought, 3 sold).
        self.assertEqual(current_stock(self.drink), Decimal(17))

        tables = self.client.get('/api/pos-tables/', **self.headers)
        self.assertIsNone(tables.data[0]['open_order_total'])

        again = self.client.post(
            f"/api/pos-orders/{order.data['id']}/pay/", {}, format='json', **self.headers,
        )
        self.assertEqual(again.status_code, 400)

    def test_cancel_open_order_and_pay_cancelled_rejected(self):
        table = self._table()
        order = self._order(table['id'])
        assert order.status_code == 201, order.content
        cancelled = self.client.post(
            f"/api/pos-orders/{order.data['id']}/cancel/", {}, format='json', **self.headers,
        )
        assert cancelled.status_code == 200, cancelled.content
        self.assertEqual(cancelled.data['status'], 'cancelled')
        paid = self.client.post(
            f"/api/pos-orders/{order.data['id']}/pay/", {}, format='json', **self.headers,
        )
        self.assertEqual(paid.status_code, 400)

    def test_pay_empty_order_rejected(self):
        table = self._table()
        order = self._order(table['id'], lines=[])
        assert order.status_code == 201, order.content
        paid = self.client.post(
            f"/api/pos-orders/{order.data['id']}/pay/", {}, format='json', **self.headers,
        )
        self.assertEqual(paid.status_code, 400)
