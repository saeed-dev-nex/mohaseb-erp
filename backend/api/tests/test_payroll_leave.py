"""Payroll × leave integration — approved unpaid leave deducts from
days_worked automatically (safe default: paid leave and unapproved
requests never deduct, attendance gaps never deduct)."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.jalali import jalali_month_bounds
from api.models import Business, LeaveRequest, Staff


class PayslipLeaveTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='leave-admin', password='<redacted>',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'مرخصی تست', 'template_key': 'general', 'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='مرخصی تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.staff = Staff.objects.create(name='سارا محمدی')
        profile = self.client.post(
            '/api/employment-profiles/',
            {
                'staff': self.staff.id, 'personnel_code': '2001',
                'national_id': '0012345679', 'insurance_number': '87654321',
                'bank_iban': 'IR060570000000000000000002',
                'base_salary': 30_000_000, 'housing_allowance': 0,
                'food_allowance': 0, 'child_allowance_each': 0,
                'children_count': 0, 'is_insured': False,
            },
            format='json', **self.headers,
        )
        assert profile.status_code == 201, profile.content
        # Farvardin 1405: 31-day month, full-month default is 30.
        self.month_start, self.next_month_start = jalali_month_bounds(1405, 1)

    def _leave(self, start_offset, length, leave_type='unpaid', status='approved'):
        start = self.month_start + timedelta(days=start_offset)
        return LeaveRequest.objects.create(
            business=self.business, staff=self.staff,
            leave_type=leave_type, status=status,
            start_date=start, end_date=start + timedelta(days=length - 1),
        )

    def _generate_slip(self):
        created = self.client.post(
            '/api/payroll-periods/', {'year': 1405, 'month': 1},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        generated = self.client.post(
            f"/api/payroll-periods/{created.data['id']}/generate/", {},
            format='json', **self.headers,
        )
        assert generated.status_code == 200, generated.content
        slips = self.client.get(
            f"/api/payroll-periods/{created.data['id']}/payslips/", **self.headers,
        )
        assert slips.status_code == 200, slips.content
        return slips.data[0]

    def _patch_slip(self, slip_id, **fields):
        patched = self.client.patch(
            f'/api/payslips/{slip_id}/', fields, format='json', **self.headers,
        )
        assert patched.status_code == 200, patched.content
        return patched.data

    def test_approved_unpaid_leave_deducts_at_generation(self):
        self._leave(start_offset=5, length=5)
        slip = self._generate_slip()
        self.assertEqual(slip['unpaid_leave_days'], 5)
        self.assertEqual(slip['days_worked'], 25)
        # Base pay prorates with the deducted days: 30M × 25/30.
        self.assertEqual(Decimal(slip['base_pay']), Decimal(25_000_000))

    def test_paid_and_unapproved_leave_never_deduct(self):
        self._leave(start_offset=2, length=4, leave_type='annual')
        self._leave(start_offset=10, length=3, leave_type='sick')
        self._leave(start_offset=15, length=3, status='pending')
        self._leave(start_offset=20, length=2, status='rejected')
        slip = self._generate_slip()
        self.assertEqual(slip['unpaid_leave_days'], 0)
        self.assertEqual(slip['days_worked'], 30)

    def test_leave_spanning_month_boundary_counts_in_month_days_only(self):
        # 5-day leave starting 3 days before the month: only 2 days fall
        # inside Farvardin.
        start = self.month_start - timedelta(days=3)
        LeaveRequest.objects.create(
            business=self.business, staff=self.staff,
            leave_type='unpaid', status='approved',
            start_date=start, end_date=start + timedelta(days=4),
        )
        slip = self._generate_slip()
        self.assertEqual(slip['unpaid_leave_days'], 2)
        self.assertEqual(slip['days_worked'], 28)

    def test_overlapping_unpaid_requests_count_once(self):
        self._leave(start_offset=5, length=3)
        self._leave(start_offset=6, length=3)
        slip = self._generate_slip()
        self.assertEqual(slip['unpaid_leave_days'], 4)
        self.assertEqual(slip['days_worked'], 26)

    def test_later_approval_deducts_and_revocation_restores(self):
        slip = self._generate_slip()
        self.assertEqual(slip['days_worked'], 30)
        leave = self._leave(start_offset=3, length=4)
        updated = self._patch_slip(slip['id'], overtime_hours='0')
        self.assertEqual(updated['unpaid_leave_days'], 4)
        self.assertEqual(updated['days_worked'], 26)
        leave.status = 'pending'
        leave.save(update_fields=['status'])
        restored = self._patch_slip(slip['id'], overtime_hours='0')
        self.assertEqual(restored['unpaid_leave_days'], 0)
        self.assertEqual(restored['days_worked'], 30)

    def test_manual_days_worked_edit_survives_recalculation(self):
        self._leave(start_offset=5, length=5)
        slip = self._generate_slip()
        self.assertEqual(slip['days_worked'], 25)
        edited = self._patch_slip(slip['id'], days_worked=20)
        self.assertEqual(edited['days_worked'], 20)
        self.assertEqual(edited['unpaid_leave_days'], 5)
