"""HR: shifts, leave workflow (profile gate, date validation, approve
rules), and attendance (worked minutes, one record per staff per day).
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Business, EmploymentProfile, Staff

User = get_user_model()


class HrTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='hr-admin', password='<redacted>' + '-pass-12345')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'منابع انسانی تست', 'template_key': 'manufacturing', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='منابع انسانی تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.staff = Staff.objects.create(name='کارمند تست')
        self.outsider = Staff.objects.create(name='شخص بیرونی')
        EmploymentProfile.objects.create(
            business=self.business, staff=self.staff, base_salary=100_000_000,
        )

    def _shift(self, name='شیفت صبح'):
        return self.client.post(
            '/api/hr/shifts/',
            {'name': name, 'start_time': '08:00', 'end_time': '16:00'},
            format='json', **self.headers,
        )

    def _leave(self, staff=None, start='2026-04-10', end='2026-04-12', **extra):
        payload = {
            'staff': (staff or self.staff).id,
            'leave_type': 'annual',
            'start_date': start,
            'end_date': end,
            **extra,
        }
        return self.client.post('/api/hr/leave-requests/', payload, format='json', **self.headers)

    def test_shift_crud_and_duplicate_name(self):
        created = self._shift()
        assert created.status_code == 201, created.content
        duplicate = self._shift()
        self.assertEqual(duplicate.status_code, 400)

    def test_leave_requires_employment_profile(self):
        rejected = self._leave(staff=self.outsider)
        self.assertEqual(rejected.status_code, 400)
        created = self._leave()
        assert created.status_code == 201, created.content
        self.assertEqual(created.data['days'], 3)
        self.assertEqual(created.data['status'], 'pending')

    def test_leave_date_validation(self):
        bad = self._leave(start='2026-04-12', end='2026-04-10')
        self.assertEqual(bad.status_code, 400)

    def test_leave_approval_workflow(self):
        created = self._leave()
        leave_id = created.data['id']
        approved = self.client.post(
            f'/api/hr/leave-requests/{leave_id}/approve/', {}, format='json', **self.headers,
        )
        assert approved.status_code == 200, approved.content
        self.assertEqual(approved.data['status'], 'approved')
        self.assertEqual(approved.data['decided_by'], self.admin.id)

        again = self.client.post(
            f'/api/hr/leave-requests/{leave_id}/approve/', {}, format='json', **self.headers,
        )
        self.assertEqual(again.status_code, 400)

        edit = self.client.patch(
            f'/api/hr/leave-requests/{leave_id}/',
            {'reason': 'تلاش برای ویرایش'}, format='json', **self.headers,
        )
        self.assertEqual(edit.status_code, 400)

    def test_attendance_worked_minutes_and_daily_uniqueness(self):
        shift = self._shift().data
        payload = {
            'staff': self.staff.id,
            'date': '2026-04-10',
            'check_in': '08:00',
            'check_out': '16:30',
            'shift': shift['id'],
        }
        created = self.client.post('/api/hr/attendance/', payload, format='json', **self.headers)
        assert created.status_code == 201, created.content
        self.assertEqual(created.data['worked_minutes'], 510)

        duplicate = self.client.post('/api/hr/attendance/', payload, format='json', **self.headers)
        self.assertEqual(duplicate.status_code, 400)

        outsider = self.client.post(
            '/api/hr/attendance/',
            {'staff': self.outsider.id, 'date': '2026-04-10'},
            format='json', **self.headers,
        )
        self.assertEqual(outsider.status_code, 400)
