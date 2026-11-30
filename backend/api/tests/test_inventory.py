"""ERP phase 2 — inventory, purchasing, auto-journals and the sales link."""

from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import (
    Business, BusinessMembership, Customer, JournalEntry, Product,
    StockMovement,
)


class InventoryTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='inv-admin', password='admin' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'انبار تست', 'template_key': 'retail', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='انبار تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.supplier = Customer.objects.create(
            business=self.business, name='تأمین‌کننده تست', party_role='supplier',
        )
        self.customer = Customer.objects.create(
            business=self.business, name='مشتری تست', party_role='customer',
        )
        created = self.client.post(
            '/api/products/',
            {'code': 'P-100', 'name': 'کالای تست', 'unit': 'عدد', 'sale_price': 5000},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        self.product = Product.objects.get(code='P-100', business=self.business)

    def _buy(self, quantity, unit_price, post=True):
        from datetime import timedelta

        fy = self.business.current_fiscal_year
        payload = {
            'supplier': self.supplier.id,
            'date': (fy.start_date + timedelta(days=5)).isoformat(),
            'lines': [{'product': self.product.id, 'quantity': quantity, 'unit_price': unit_price}],
        }
        created = self.client.post('/api/purchases/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        if post:
            posted = self.client.post(
                f"/api/purchases/{created.data['id']}/post/", {}, format='json', **self.headers,
            )
            assert posted.status_code == 200, posted.content
            return posted.data
        return created.data

    def _stock(self):
        self.product.refresh_from_db()
        return Product.objects.get(id=self.product.id).current_stock

    def test_generate_barcode_is_unique_sequential_ean13(self):
        from api.services.inventory import ean13_check_digit

        # Known EAN-13 vector: 400638133393 -> check digit 1.
        self.assertEqual(ean13_check_digit('400638133393'), '1')

        first = self.client.get(
            '/api/products/generate-barcode/', **self.headers,
        )
        self.assertEqual(first.status_code, 200, first.content)
        barcode = first.data['barcode']
        self.assertEqual(len(barcode), 13)
        self.assertTrue(barcode.startswith('200'))
        self.assertEqual(ean13_check_digit(barcode[:12]), barcode[12])

        created = self.client.post(
            '/api/products/',
            {'name': 'کالای بارکدی', 'barcode': barcode},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        second = self.client.get(
            '/api/products/generate-barcode/', **self.headers,
        )
        self.assertNotEqual(second.data['barcode'], barcode)
        self.assertEqual(
            int(second.data['barcode'][3:12]), int(barcode[3:12]) + 1,
        )

    def test_purchase_post_moves_stock_and_writes_journal(self):
        purchase = self._buy(10, 1000)
        self.assertEqual(purchase['status'], 'posted')
        self.assertEqual(self._stock(), Decimal('10'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.average_cost, Decimal('1000'))
        entry = JournalEntry.objects.get(id=purchase['journal_entry'])
        self.assertEqual(entry.status, 'posted')
        self.assertTrue(entry.is_balanced)
        self.assertEqual(entry.total_debit, Decimal('10000'))
        payable_line = entry.lines.get(credit=10000)
        self.assertEqual(payable_line.party_id, self.supplier.id)
        self.assertEqual(payable_line.account.code, '2101')

    def test_draft_purchase_moves_nothing(self):
        self._buy(7, 900, post=False)
        self.assertEqual(self._stock(), Decimal('0'))
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_weighted_average_cost(self):
        self._buy(10, 1000)
        self._buy(10, 2000)
        self.product.refresh_from_db()
        self.assertEqual(self.product.average_cost, Decimal('1500'))
        self.assertEqual(self._stock(), Decimal('20'))

    def test_unpost_purchase_reverses_everything(self):
        purchase = self._buy(10, 1000)
        self._buy(10, 3000)
        unposted = self.client.post(
            f"/api/purchases/{purchase['id']}/unpost/", {}, format='json', **self.headers,
        )
        self.assertEqual(unposted.status_code, 200, unposted.content)
        self.assertEqual(self._stock(), Decimal('10'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.average_cost, Decimal('3000'))
        self.assertFalse(JournalEntry.objects.filter(id=purchase['journal_entry']).exists())

    def test_purchase_numbers_increment(self):
        first = self._buy(1, 100, post=False)
        second = self._buy(1, 100, post=False)
        self.assertEqual((first['number'], second['number']), (1, 2))

    def test_sale_invoice_auto_posts_stock_and_journals(self):
        self._buy(10, 1000)
        payload = {
            'customer': self.customer.id,
            'business': self.business.id,
            'items': [
                {'product': self.product.id, 'service_title_snapshot': 'کالای تست',
                 'quantity': 2, 'main_price': 5000},
            ],
        }
        created = self.client.post('/api/invoices/', payload, format='json', **self.headers)
        self.assertEqual(created.status_code, 201, created.content)
        self.assertTrue(created.data['inventory_posted'])
        self.assertEqual(self._stock(), Decimal('8'))
        sales_entry = JournalEntry.objects.get(id=created.data['sales_journal'])
        self.assertEqual(sales_entry.total_debit, Decimal('10000'))
        self.assertEqual(
            sales_entry.lines.get(debit=10000).party_id, self.customer.id,
        )
        cogs_entry = JournalEntry.objects.get(id=created.data['cogs_journal'])
        self.assertEqual(cogs_entry.total_debit, Decimal('2000'))
        trial = self.client.get('/api/accounting/trial-balance/', **self.headers)
        self.assertTrue(trial.data['is_balanced'])

    def test_unpost_inventory_reverses_sale(self):
        self._buy(5, 1000)
        payload = {
            'customer': self.customer.id,
            'items': [
                {'product': self.product.id, 'service_title_snapshot': 'کالای تست',
                 'quantity': 1, 'main_price': 5000},
            ],
        }
        created = self.client.post('/api/invoices/', payload, format='json', **self.headers)
        self.assertEqual(created.status_code, 201, created.content)
        reversed_res = self.client.post(
            f"/api/invoices/{created.data['id']}/unpost-inventory/", {}, format='json', **self.headers,
        )
        self.assertEqual(reversed_res.status_code, 200, reversed_res.content)
        self.assertFalse(reversed_res.data['inventory_posted'])
        self.assertEqual(self._stock(), Decimal('5'))

    def test_kardex_running_balance(self):
        self._buy(10, 1000)
        adjust = self.client.post(
            '/api/inventory/adjust/',
            {'product': self.product.id, 'kind': 'out_adjust', 'quantity': '3', 'note': 'کسری انبارگردانی'},
            format='json', **self.headers,
        )
        self.assertEqual(adjust.status_code, 201, adjust.content)
        kardex = self.client.get('/api/inventory/kardex/', {'product': self.product.id}, **self.headers)
        self.assertEqual(kardex.status_code, 200, kardex.content)
        self.assertEqual(Decimal(str(kardex.data['current_stock'])), Decimal('7'))
        self.assertEqual(Decimal(str(kardex.data['rows'][-1]['balance'])), Decimal('7'))

    def test_operator_cannot_post_purchase(self):
        operator = User.objects.create_user(username='inv-op', password='op' + '-pass-12345')
        BusinessMembership.objects.create(user=operator, business=self.business, role='operator')
        purchase = self._buy(3, 100, post=False)
        self.client.force_authenticate(operator)
        posted = self.client.post(
            f"/api/purchases/{purchase['id']}/post/", {}, format='json', **self.headers,
        )
        self.assertEqual(posted.status_code, 403)


class ServiceRevenuePostingTests(TestCase):
    """Sales journaling must cover service lines too, and stay in sync.

    Regression coverage for the audit finding that a service-only
    invoice never reached the books (a service trade's accounting
    stayed empty), and that editing/deleting a posted invoice left
    stale journals and stock movements behind.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser(username='svc-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'تعمیرگاه تست', 'template_key': 'services_repair', 'person_type': 'individual'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='تعمیرگاه تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.customer = Customer.objects.create(
            business=self.business, name='مشتری خدماتی', party_role='customer',
        )
        from api.models import Service

        self.service = Service.objects.filter(business=self.business).first()
        assert self.service is not None

    def _service_invoice(self, quantity=2, price=70000):
        created = self.client.post(
            '/api/invoices/',
            {
                'customer': self.customer.id,
                'items': [
                    {'service': self.service.id, 'quantity': quantity, 'main_price': price},
                ],
            },
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        return created.data

    def test_service_only_invoice_posts_revenue_journal(self):
        data = self._service_invoice()
        self.assertTrue(data['inventory_posted'])
        entry = JournalEntry.objects.get(id=data['sales_journal'])
        self.assertEqual(entry.total_debit, Decimal('140000'))
        revenue_line = entry.lines.get(credit=140000)
        self.assertEqual(revenue_line.account.code, '4102')
        receivable_line = entry.lines.get(debit=140000)
        self.assertEqual(receivable_line.party_id, self.customer.id)
        # No stock side for a pure service sale.
        self.assertFalse(
            StockMovement.objects.filter(source_type='invoice', source_id=data['id']).exists()
        )
        self.assertIsNone(data['cogs_journal'])
        trial = self.client.get('/api/accounting/trial-balance/', **self.headers)
        self.assertTrue(trial.data['is_balanced'])

    def test_edit_posted_invoice_resyncs_journal(self):
        data = self._service_invoice()
        old_journal_id = data['sales_journal']
        updated = self.client.put(
            f"/api/invoices/{data['id']}/",
            {
                'customer': self.customer.id,
                'items': [
                    {'service': self.service.id, 'quantity': 1, 'main_price': 150000},
                ],
            },
            format='json', **self.headers,
        )
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertTrue(updated.data['inventory_posted'])
        self.assertNotEqual(updated.data['sales_journal'], old_journal_id)
        self.assertFalse(JournalEntry.objects.filter(id=old_journal_id).exists())
        entry = JournalEntry.objects.get(id=updated.data['sales_journal'])
        self.assertEqual(entry.total_debit, Decimal('150000'))

    def test_delete_posted_invoice_removes_journal(self):
        data = self._service_invoice()
        journal_id = data['sales_journal']
        deleted = self.client.delete(f"/api/invoices/{data['id']}/", **self.headers)
        self.assertEqual(deleted.status_code, 204, deleted.content)
        self.assertFalse(JournalEntry.objects.filter(id=journal_id).exists())


class InvoiceAccountingLinkTests(TestCase):
    """Invoices must fully reach the general ledger: the sales journal
    carries VAT/discount so the receivable equals the amount owed, and
    every receipt posts its own cash/bank journal. Draft and cancelled
    invoices carry no journals at all."""

    def setUp(self):
        self.admin = User.objects.create_superuser(username='acc-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'حسابداری تست', 'template_key': 'services_repair', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='حسابداری تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.customer = Customer.objects.create(
            business=self.business, name='مشتری حسابداری', party_role='customer',
        )
        from api.models import Service

        self.service = Service.objects.filter(business=self.business).first()
        assert self.service is not None

    def _invoice(self, amount=100000, **extra):
        payload = {
            'customer': self.customer.id,
            'items': [{'service': self.service.id, 'quantity': 1, 'main_price': amount}],
        }
        payload.update(extra)
        created = self.client.post('/api/invoices/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        return created.data

    def _lines(self, entry_id):
        from api.models import JournalLine

        return {
            line.account.code: (line.debit, line.credit, line.party_id)
            for line in JournalLine.objects.filter(entry_id=entry_id)
        }

    def test_sales_journal_carries_vat_and_discount(self):
        data = self._invoice(100000, tax=10, discount=5000)
        entry = JournalEntry.objects.get(id=data['sales_journal'])
        lines = self._lines(entry.id)
        # Receivable = 100000 + 10000 VAT − 5000 discount = 105000.
        self.assertEqual(lines['1103'], (Decimal(105000), Decimal(0), self.customer.id))
        self.assertEqual(lines['4102'][1], Decimal(100000))
        self.assertEqual(lines['2105'][1], Decimal(10000))
        self.assertEqual(lines['4103'][0], Decimal(5000))
        self.assertEqual(entry.total_debit, entry.total_credit)
        trial = self.client.get('/api/accounting/trial-balance/', **self.headers)
        self.assertTrue(trial.data['is_balanced'])

    def test_payment_posts_receipt_journal_and_settles_receivable(self):
        data = self._invoice(100000)
        first = self.client.post(
            f"/api/invoices/{data['id']}/payments/",
            {'amount': 40000, 'method': 'cash'}, format='json', **self.headers,
        )
        self.assertEqual(first.status_code, 201, first.content)
        self.assertIsNotNone(first.data['journal_entry'])
        lines = self._lines(first.data['journal_entry'])
        self.assertEqual(lines['1101'][0], Decimal(40000))
        self.assertEqual(lines['1103'], (Decimal(0), Decimal(40000), self.customer.id))

        second = self.client.post(
            f"/api/invoices/{data['id']}/payments/",
            {'amount': 60000, 'method': 'card'}, format='json', **self.headers,
        )
        self.assertEqual(second.status_code, 201, second.content)
        lines = self._lines(second.data['journal_entry'])
        self.assertEqual(lines['1102'][0], Decimal(60000))

        from api.models import JournalLine

        receivable = JournalLine.objects.filter(
            account__code='1103', party=self.customer,
        )
        debit = sum(line.debit for line in receivable)
        credit = sum(line.credit for line in receivable)
        self.assertEqual(debit - credit, Decimal(0))

        # Editing a payment re-derives its journal.
        edited = self.client.patch(
            f"/api/invoices/{data['id']}/payments/{first.data['id']}/",
            {'amount': 30000}, format='json', **self.headers,
        )
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertNotEqual(edited.data['journal_entry'], first.data['journal_entry'])
        self.assertFalse(JournalEntry.objects.filter(id=first.data['journal_entry']).exists())
        lines = self._lines(edited.data['journal_entry'])
        self.assertEqual(lines['1101'][0], Decimal(30000))

        # Deleting a payment removes its journal with it.
        removed = self.client.delete(
            f"/api/invoices/{data['id']}/payments/{second.data['id']}/",
            **self.headers,
        )
        self.assertEqual(removed.status_code, 204, removed.content)
        self.assertFalse(JournalEntry.objects.filter(id=second.data['journal_entry']).exists())

    def test_mark_paid_posts_receipt_journal(self):
        data = self._invoice(80000)
        paid = self.client.post(
            f"/api/invoices/{data['id']}/mark_paid/", {}, format='json', **self.headers,
        )
        self.assertEqual(paid.status_code, 200, paid.content)
        from api.models import InvoicePayment

        payment = InvoicePayment.objects.get(invoice_id=data['id'])
        self.assertIsNotNone(payment.journal_entry_id)
        lines = self._lines(payment.journal_entry_id)
        # mark-paid records method 'other' → settles into the bank.
        self.assertEqual(lines['1102'][0], Decimal(80000))
        self.assertEqual(lines['1103'][1], Decimal(80000))

    def test_cancel_posted_invoice_removes_its_journals(self):
        data = self._invoice(70000)
        journal_id = data['sales_journal']
        cancelled = self.client.patch(
            f"/api/invoices/{data['id']}/",
            {'status': 'cancelled'}, format='json', **self.headers,
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        self.assertFalse(cancelled.data['inventory_posted'])
        self.assertFalse(JournalEntry.objects.filter(id=journal_id).exists())

    def test_draft_invoice_posts_nothing_until_issued(self):
        data = self._invoice(50000, status='draft')
        self.assertFalse(data['inventory_posted'])
        self.assertIsNone(data['sales_journal'])
        issued = self.client.patch(
            f"/api/invoices/{data['id']}/",
            {'status': 'pending'}, format='json', **self.headers,
        )
        self.assertEqual(issued.status_code, 200, issued.content)
        self.assertTrue(issued.data['inventory_posted'])
        self.assertIsNotNone(issued.data['sales_journal'])
