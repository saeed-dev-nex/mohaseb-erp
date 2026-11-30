"""Role-scoped writes follow the path→module map (_module_for_path).

Regression: /api/product-categories/ (and /api/employee-loans/,
/api/invoices/) were missing from the map, so _require_write could
not resolve a module for them and every non-owner/manager — even a
warehouse keeper whose role grants the inventory module — got 403
creating a product category (seen live: «خطا در ساخت دسته‌بندی»).
"""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, BusinessMembership


class WritePathModuleTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner1', password='<redacted>')
        self.business = Business.objects.create(
            name='سوپرمارکت تست', template_key='retail',
        )
        BusinessMembership.objects.create(
            user=self.owner, business=self.business, role='owner',
        )
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.client = APIClient()

    def _member(self, username, role):
        user = User.objects.create_user(username=username, password='<redacted>')
        BusinessMembership.objects.create(
            user=user, business=self.business, role=role,
        )
        return user

    def test_warehouse_role_can_create_category(self):
        keeper = self._member('keeper', 'warehouse')
        self.client.force_authenticate(keeper)
        response = self.client.post(
            '/api/product-categories/', {'name': 'نوشیدنی'},
            format='json', **self.headers,
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_seller_role_cannot_create_category(self):
        # The seller preset for goods trades has no inventory module.
        seller = self._member('seller', 'seller')
        self.client.force_authenticate(seller)
        response = self.client.post(
            '/api/product-categories/', {'name': 'نوشیدنی'},
            format='json', **self.headers,
        )
        self.assertEqual(response.status_code, 403, response.content)

    def test_warehouse_role_can_create_product_and_category_update(self):
        keeper = self._member('keeper2', 'warehouse')
        self.client.force_authenticate(keeper)
        created = self.client.post(
            '/api/product-categories/', {'name': 'خوراکی'},
            format='json', **self.headers,
        )
        self.assertEqual(created.status_code, 201, created.content)
        updated = self.client.patch(
            f"/api/product-categories/{created.data['id']}/",
            {'name': 'خوراکی و تنقلات'}, format='json', **self.headers,
        )
        self.assertEqual(updated.status_code, 200, updated.content)
