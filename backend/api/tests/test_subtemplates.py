"""Sub-templates (زیرقالب‌ها): per-trade personalisation of modules,
terminology, invoice profile and starter catalog."""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, Product, Service


class SubtemplateTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='sub-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _create(self, template_key, sub_key='', name='کسب‌وکار تست'):
        response = self.client.post(
            '/api/businesses/',
            {'name': name, 'template_key': template_key, 'subtemplate_key': sub_key,
             'person_type': 'individual'},
            format='json',
        )
        assert response.status_code == 201, response.content
        return response.data

    def test_templates_payload_lists_subtemplates_with_resolved_profiles(self):
        response = self.client.get('/api/business-templates/')
        assert response.status_code == 200, response.content
        by_key = {row['key']: row for row in response.data}
        retail_subs = {row['key']: row for row in by_key['retail']['subtemplates']}
        self.assertIn('supermarket', retail_subs)
        self.assertIn('electronics_mobile', retail_subs)
        # Retail never sees the mohaseb-pro service leftovers.
        self.assertFalse(by_key['retail']['invoice_profile']['quoted_amount'])
        self.assertFalse(by_key['retail']['invoice_profile']['commission'])
        self.assertFalse(by_key['retail']['invoice_profile']['payment_cards'])
        # Repair / government-counter trades do.
        repair = by_key['services_repair']['invoice_profile']
        self.assertTrue(repair['quoted_amount'])
        self.assertTrue(repair['commission'])
        self.assertTrue(repair['payment_cards'])

    def test_supermarket_business_seeds_its_own_catalog(self):
        data = self._create('retail', 'supermarket')
        self.assertEqual(data['subtemplate_title'], 'سوپرمارکت و هایپرمارکت')
        business = Business.objects.get(id=data['id'])
        names = set(Product.objects.filter(business=business).values_list('name', flat=True))
        self.assertIn('لبنیات', names)
        self.assertIn('تنقلات', names)

    def test_mobile_repair_profile_replaces_vehicle_with_device_fields(self):
        data = self._create('services_repair', 'mobile_repair')
        profile = data['invoice_profile']
        self.assertFalse(profile['vehicle'])
        extra_keys = [extra['key'] for extra in profile['extras']]
        self.assertIn('device_serial', extra_keys)
        self.assertIn('device_model', extra_keys)
        self.assertTrue(profile['quoted_amount'])
        business = Business.objects.get(id=data['id'])
        titles = set(Service.objects.filter(business=business).values_list('title', flat=True))
        self.assertIn('تعویض ال‌سی‌دی', titles)

    def test_service_only_subtemplate_drops_inventory_module(self):
        data = self._create('services_repair', 'electrical')
        self.assertNotIn('inventory', data['effective_modules'])
        # The generic template keeps it.
        generic = self._create('services_repair', '', name='خدمات عمومی تعمیرات')
        self.assertIn('inventory', generic['effective_modules'])
        # Education subtemplates carry their own terminology.
        language = self._create('education', 'language', name='آموزشگاه زبان')
        self.assertEqual(language['terminology']['customer'], 'زبان‌آموز / ولی')

    def test_pharmacy_is_a_product_trade(self):
        data = self._create('clinic', 'pharmacy')
        self.assertEqual(data['catalog_profile']['kind'], 'product')
        business = Business.objects.get(id=data['id'])
        names = set(Product.objects.filter(business=business).values_list('name', flat=True))
        self.assertIn('داروی نسخه‌ای', names)
        extra_keys = [extra['key'] for extra in data['invoice_profile']['extras']]
        self.assertIn('insurance', extra_keys)

    def test_subtemplate_must_belong_to_template(self):
        response = self.client.post(
            '/api/businesses/',
            {'name': 'نامعتبر', 'template_key': 'retail', 'subtemplate_key': 'mobile_repair',
             'person_type': 'individual'},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_gym_terminology_and_no_inventory(self):
        data = self._create('education', 'gym')
        self.assertEqual(data['terminology']['customer'], 'عضو')
        self.assertNotIn('inventory', data['effective_modules'])
