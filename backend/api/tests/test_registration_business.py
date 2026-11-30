"""Business-bound registration codes: the admin issues a code for one
business with a fixed role; the signup joins that business with that
role and the account stays inactive until an admin approves it.
Platform codes (no business) keep the self-serve activation flow."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, BusinessMembership, RegistrationCode
from ..services.accounts import get_security_profile

GOOD_PASSWORD = 'Str0ng!Pass'


class MailCapture:
    def __enter__(self):
        self.sent = []

        def record(email, code, purpose):
            self.sent.append({'email': email, 'code': code, 'purpose': purpose})
            return True

        self.patcher = patch(
            'api.services.accounts.send_one_time_code', side_effect=record,
        )
        self.patcher.start()
        return self

    def __exit__(self, *exc):
        self.patcher.stop()

    def code_for(self, purpose):
        for item in self.sent:
            if item['purpose'] == purpose:
                return item['code']
        return None


class BusinessBoundCodeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            username='admin', email='admin@example.com',
            password='<redacted>',
        )
        self.business = Business.objects.create(
            name='فروشگاه تست', template_key='retail',
        )
        BusinessMembership.objects.create(
            user=self.admin, business=self.business, role='owner',
        )
        captcha_patcher = patch('api.captcha.verify_challenge', return_value=True)
        captcha_patcher.start()
        self.addCleanup(captcha_patcher.stop)

    def generate(self, **kwargs):
        self.client.force_authenticate(self.admin)
        response = self.client.post('/api/registration-codes/', kwargs)
        self.client.force_authenticate(None)
        return response

    def register(self, code, username='seller1', email='s1@example.com'):
        return self.client.post('/api/registration/register/', {
            'code': code, 'username': username, 'email': email,
            'password': GOOD_PASSWORD, 'captcha_id': 'x', 'captcha_answer': 'y',
        })

    def test_business_bound_signup_waits_for_admin_approval(self):
        response = self.generate(
            count=1, business=self.business.id, role='seller',
        )
        self.assertEqual(response.status_code, 201, response.content)
        code = response.data['codes'][0]
        stored = RegistrationCode.objects.get()
        self.assertEqual(stored.business, self.business)
        self.assertEqual(stored.role, 'seller')

        checked = self.client.post('/api/registration/check-code/', {'code': code})
        self.assertEqual(checked.status_code, 200)
        self.assertEqual(checked.data['business_name'], 'فروشگاه تست')
        self.assertEqual(checked.data['role_display'], 'فروشنده')

        with MailCapture() as mail:
            registered = self.register(code)
            self.assertEqual(registered.status_code, 201, registered.content)
            user = User.objects.get(username='seller1')
            self.assertFalse(user.is_active)
            membership = BusinessMembership.objects.get(
                user=user, business=self.business,
            )
            self.assertEqual(membership.role, 'seller')
            self.assertTrue(membership.is_default)

            verified = self.client.post('/api/registration/verify-email/', {
                'username': 'seller1', 'code': mail.code_for('verify_email'),
            })
            self.assertEqual(verified.status_code, 200, verified.content)
            self.assertTrue(verified.data['pending_approval'])
        user.refresh_from_db()
        # Email verified, but NOT active: the admin must approve first.
        self.assertTrue(get_security_profile(user).email_verified)
        self.assertFalse(user.is_active)
        login = self.client.post('/api/token/', {
            'username': 'seller1', 'password': GOOD_PASSWORD,
        })
        self.assertEqual(login.status_code, 401)

        # Admin approval in User Management = flipping is_active.
        self.client.force_authenticate(self.admin)
        approved = self.client.patch(
            f'/api/users/{user.id}/', {'is_active': True},
        )
        self.assertIn(approved.status_code, (200, 204), approved.content)
        self.client.force_authenticate(None)
        login = self.client.post('/api/token/', {
            'username': 'seller1', 'password': GOOD_PASSWORD,
        })
        self.assertEqual(login.status_code, 200, login.content)

    def test_role_must_fit_the_business_trade(self):
        # A service business has no warehouse role in its presets.
        service = Business.objects.create(
            name='تعمیرگاه', template_key='services_repair',
        )
        response = self.generate(count=1, business=service.id, role='warehouse')
        self.assertEqual(response.status_code, 400, response.content)
        # A role without a business is meaningless.
        response = self.generate(count=1, role='seller')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(RegistrationCode.objects.count(), 0)

    def test_member_candidates_exclude_existing_members(self):
        User.objects.create_user(username='outsider', password='<redacted>')
        self.client.force_authenticate(self.admin)
        response = self.client.get(
            f'/api/businesses/{self.business.id}/member-candidates/',
        )
        self.assertEqual(response.status_code, 200, response.content)
        usernames = [row['username'] for row in response.data]
        self.assertIn('outsider', usernames)
        self.assertNotIn('admin', usernames)  # already a member (owner)
