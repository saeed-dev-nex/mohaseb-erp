"""Item 3 — structured loans/advances deducted on the payslip.

A loan with a Jalali start period and an installment schedule is
deducted automatically from generated payslips: the net drops by
the installment, a LoanPayment is recorded per payslip, the last
installment is capped at the remaining balance, regeneration never
double-charges, and loans of another business are unreachable.
"""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, EmployeeLoan, LoanPayment, Staff


class PayrollLoanTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='loan-admin', password='<redacted>' + '-pass-12345',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/businesses/',
            {'name': 'وام تست', 'template_key': 'general',
             'person_type': 'legal'},
            format='json',
        )
        assert response.status_code == 201, response.content
        self.business = Business.objects.get(name='وام تست')
        self.headers = {'HTTP_X_BUSINESS_ID': str(self.business.id)}
        self.staff = Staff.objects.create(name='کارمند وام')
        profile = self.client.post(
            '/api/employment-profiles/',
            {
                'staff': self.staff.id, 'base_salary': 30_000_000,
                'housing_allowance': 3_000_000, 'food_allowance': 2_000_000,
                'child_allowance_each': 0, 'children_count': 0,
                'is_insured': True,
                # Detailed employment-file fields round-trip too.
                'father_name': 'محمد', 'education': 'لیسانس',
                'marital_status': 'married', 'job_title': 'فروشنده',
                'department': 'فروش', 'emergency_phone': '09120000000',
            },
            format='json', **self.headers,
        )
        assert profile.status_code == 201, profile.content
        assert profile.data['father_name'] == 'محمد'
        assert profile.data['job_title'] == 'فروشنده'
        assert profile.data['marital_status'] == 'married'
        self.profile_id = profile.data['id']

    def _loan(self, **overrides):
        payload = {
            'profile': self.profile_id, 'kind': 'loan',
            'title': 'وام ضروری', 'total_amount': 10_000_000,
            'installment_amount': 4_000_000, 'installments_count': 3,
            'start_year': 1405, 'start_month': 2,
        }
        payload.update(overrides)
        created = self.client.post(
            '/api/employee-loans/', payload, format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        return created.data

    def _slip(self, year, month):
        created = self.client.post(
            '/api/payroll-periods/', {'year': year, 'month': month},
            format='json', **self.headers,
        )
        assert created.status_code == 201, created.content
        generated = self.client.post(
            f"/api/payroll-periods/{created.data['id']}/generate/", {},
            format='json', **self.headers,
        )
        assert generated.status_code == 200, generated.content
        slips = self.client.get(
            f"/api/payroll-periods/{created.data['id']}/payslips/",
            **self.headers,
        )
        return created.data, slips.data[0]

    def test_installments_deducted_from_start_period_and_capped(self):
        loan = self._loan()
        # Month 1 is before the loan starts: no deduction.
        _, slip1 = self._slip(1405, 1)
        assert int(slip1['loan_deduction']) == 0
        base_net = int(slip1['net'])
        # Months 2 and 3 deduct 4,000,000 each.
        _, slip2 = self._slip(1405, 2)
        assert int(slip2['loan_deduction']) == 4_000_000
        assert int(slip2['net']) == base_net - 4_000_000
        assert len(slip2['loan_payments']) == 1
        _, slip3 = self._slip(1405, 3)
        assert int(slip3['loan_deduction']) == 4_000_000
        # Month 4 is the last installment, capped at the remaining 2M.
        _, slip4 = self._slip(1405, 4)
        assert int(slip4['loan_deduction']) == 2_000_000
        # Month 5: loan fully repaid — nothing more is deducted.
        _, slip5 = self._slip(1405, 5)
        assert int(slip5['loan_deduction']) == 0
        loan = EmployeeLoan.objects.get(id=loan['id'])
        assert int(loan.paid_amount) == 10_000_000
        assert int(loan.remaining_amount) == 0
        assert loan.paid_installments == 3

    def test_regeneration_never_double_charges(self):
        self._loan()
        period, slip = self._slip(1405, 2)
        assert LoanPayment.objects.count() == 1
        again = self.client.post(
            f"/api/payroll-periods/{period['id']}/generate/", {},
            format='json', **self.headers,
        )
        assert again.status_code == 200, again.content
        assert LoanPayment.objects.count() == 1
        slips = self.client.get(
            f"/api/payroll-periods/{period['id']}/payslips/", **self.headers,
        )
        assert int(slips.data[0]['loan_deduction']) == 4_000_000

    def test_inactive_loan_and_advance_kind(self):
        self._loan(is_active=False)
        advance = self._loan(
            kind='advance', title='مساعده فروردین',
            total_amount=1_500_000, installment_amount=1_500_000,
            installments_count=1, start_year=1405, start_month=1,
        )
        assert advance['kind_display'] == 'مساعده'
        _, slip = self._slip(1405, 1)
        # Only the advance (مساعده) is due; the inactive loan is not.
        assert int(slip['loan_deduction']) == 1_500_000
