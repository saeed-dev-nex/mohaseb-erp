"""Human-resources endpoints (منابع انسانی): shifts, leave, attendance.

Gated by the payroll module — HR records live next to contracts and
payslips. Leave has an approval workflow (pending → approved/rejected);
only pending requests can be edited or deleted by their creator flow.
"""

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import AttendanceRecord, LeaveRequest, WorkShift
from ..serializers import (
    AttendanceRecordSerializer, LeaveRequestSerializer, WorkShiftSerializer,
)
from .accounting import _require_business, _require_write
from .common import HasBusinessModuleAccess


def _require_employed(business, staff):
    """HR records attach only to staff employed by this business."""
    if staff is not None and not business.employment_profiles.filter(staff=staff).exists():
        raise ValidationError({
            'staff': 'برای این شخص در این کسب‌وکار پروفایل استخدامی ثبت نشده است؛ ابتدا از بخش حقوق و دستمزد پروفایل بسازید.',
        })


class WorkShiftViewSet(viewsets.ModelViewSet):
    serializer_class = WorkShiftSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'payroll'
    pagination_class = None

    def get_queryset(self):
        return _require_business(self.request).work_shifts.all()

    def perform_create(self, serializer):
        business = _require_business(self.request)
        _require_write(self.request, business)
        if business.work_shifts.filter(name=serializer.validated_data.get('name')).exists():
            raise ValidationError({'name': 'شیفتی با این نام قبلاً ثبت شده است.'})
        serializer.save(business=business)

    def perform_update(self, serializer):
        _require_write(self.request, serializer.instance.business)
        serializer.save()

    def perform_destroy(self, instance):
        _require_write(self.request, instance.business)
        instance.delete()


class LeaveRequestViewSet(viewsets.ModelViewSet):
    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'payroll'

    def get_queryset(self):
        business = _require_business(self.request)
        queryset = business.leave_requests.select_related('staff', 'decided_by')
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        staff_id = self.request.query_params.get('staff')
        if staff_id:
            queryset = queryset.filter(staff_id=staff_id)
        return queryset

    def perform_create(self, serializer):
        business = _require_business(self.request)
        _require_write(self.request, business)
        _require_employed(business, serializer.validated_data.get('staff'))
        serializer.save(business=business)

    def perform_update(self, serializer):
        instance = serializer.instance
        _require_write(self.request, instance.business)
        if instance.status != 'pending':
            raise ValidationError('درخواست بررسی‌شده قابل ویرایش نیست.')
        _require_employed(instance.business, serializer.validated_data.get('staff', instance.staff))
        serializer.save()

    def perform_destroy(self, instance):
        _require_write(self.request, instance.business)
        if instance.status != 'pending':
            raise ValidationError('درخواست بررسی‌شده حذف نمی‌شود.')
        instance.delete()

    def _decide(self, request, new_status):
        leave = self.get_object()
        _require_write(request, leave.business)
        if leave.status != 'pending':
            raise ValidationError('این درخواست قبلاً بررسی شده است.')
        leave.status = new_status
        leave.decided_by = request.user
        leave.save(update_fields=['status', 'decided_by', 'updated_at'])
        return Response(self.get_serializer(leave).data)

    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, pk=None):
        return self._decide(request, 'approved')

    @action(detail=True, methods=['post'], url_path='reject')
    def reject(self, request, pk=None):
        return self._decide(request, 'rejected')


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    serializer_class = AttendanceRecordSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'payroll'

    def get_queryset(self):
        business = _require_business(self.request)
        queryset = business.attendance_records.select_related('staff', 'shift')
        staff_id = self.request.query_params.get('staff')
        if staff_id:
            queryset = queryset.filter(staff_id=staff_id)
        date_from = self.request.query_params.get('from')
        if date_from:
            queryset = queryset.filter(date__gte=date_from)
        date_to = self.request.query_params.get('to')
        if date_to:
            queryset = queryset.filter(date__lte=date_to)
        return queryset

    def perform_create(self, serializer):
        business = _require_business(self.request)
        _require_write(self.request, business)
        _require_employed(business, serializer.validated_data.get('staff'))
        shift = serializer.validated_data.get('shift')
        if shift is not None and shift.business_id != business.id:
            raise ValidationError({'shift': 'شیفت متعلق به این کسب‌وکار نیست.'})
        if business.attendance_records.filter(
            staff=serializer.validated_data.get('staff'),
            date=serializer.validated_data.get('date'),
        ).exists():
            raise ValidationError({'date': 'برای این شخص در این تاریخ قبلاً رکورد حضور ثبت شده است.'})
        serializer.save(business=business)

    def perform_update(self, serializer):
        _require_write(self.request, serializer.instance.business)
        serializer.save()

    def perform_destroy(self, instance):
        _require_write(self.request, instance.business)
        instance.delete()
