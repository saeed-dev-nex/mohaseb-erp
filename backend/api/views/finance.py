"""Expenses and cheques endpoints."""

from rest_framework import viewsets, status, filters
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import BasePermission, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from django.db.models import Sum, Count, Q, OuterRef, Subquery, DecimalField, Value, Case, When, F, ExpressionWrapper
from django.db.models.functions import Coalesce
from django.db import transaction, connection
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from datetime import timedelta, date
from django.http import JsonResponse, HttpResponse
from django.http import FileResponse
from django.core.paginator import Paginator, EmptyPage
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
import json, calendar, os, shutil
from zoneinfo import ZoneInfo

from ..models import (
    Customer, Service, Invoice, InvoiceEditRequest, InvoicePayment, AuditLog, Document,
    BusinessProfile, ExpenseCategory, Expense, Staff, VehicleType, BackupConfig,
    Cheque, InvoiceSettings, ChatMessage, ChatNotification, ChatPresence,
    WelcomeSettings, UserWelcomeMessage, WelcomeMessageShown, SocialNetwork
)
from ..serializers import (
    CustomerListSerializer, CustomerDetailSerializer,
    ServiceSerializer, InvoiceSerializer, DocumentSerializer,
    BusinessProfileSerializer, ExpenseCategorySerializer,
    ExpenseSerializer, StaffSerializer, VehicleTypeSerializer,
    UserSerializer, BackupConfigSerializer, InvoiceSettingsSerializer, ChequeSerializer, InvoicePaymentSerializer, AuditLogSerializer, ChatMessageSerializer, SocialNetworkSerializer
)
from ..audit import snapshot, record_audit, is_invoice_content_version
from ..pagination import OptionalPageNumberPagination




from .common import HasModuleAccess
from ..module_access import effective_modules
from ..business_context import legacy_scope_q, resolve_business
from ..services.expenses import (
    ensure_default_categories, post_expense, unpost_expense,
)

class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasModuleAccess]
    module_name = 'expenses'
    serializer_class = ExpenseCategorySerializer
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        business = resolve_business(self.request)
        if business is not None:
            if self.action == 'list':
                ensure_default_categories(business)
            return ExpenseCategory.objects.filter(
                Q(business=business) | Q(business__isnull=True)
            )
        return ExpenseCategory.objects.filter(
            legacy_scope_q(self.request.user)
            | Q(business__isnull=True)
        )

    def perform_create(self, serializer):
        serializer.save(business=resolve_business(self.request))
    pagination_class = OptionalPageNumberPagination

class ExpenseViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasModuleAccess]
    module_name = 'expenses'
    serializer_class = ExpenseSerializer
    pagination_class = OptionalPageNumberPagination

    @transaction.atomic
    def perform_create(self, serializer):
        from rest_framework.exceptions import ValidationError

        expense = serializer.save(business=resolve_business(self.request))
        try:
            post_expense(expense)
        except ValueError as exc:
            raise ValidationError(str(exc))
        record_audit(user=self.request.user, instance=expense, action='create', after=snapshot(expense))

    @transaction.atomic
    def perform_update(self, serializer):
        from rest_framework.exceptions import ValidationError

        before = snapshot(serializer.instance)
        expense = serializer.instance
        unpost_expense(expense)
        expense = serializer.save()
        try:
            post_expense(expense)
        except ValueError as exc:
            raise ValidationError(str(exc))
        record_audit(user=self.request.user, instance=expense, action='update', before=before, after=snapshot(expense))

    @transaction.atomic
    def perform_destroy(self, instance):
        before = snapshot(instance)
        record_audit(user=self.request.user, instance=instance, action='delete', before=before)
        unpost_expense(instance)
        instance.delete()

    def get_queryset(self):
        business = resolve_business(self.request)
        qs = Expense.objects.select_related('category').all()
        if business is not None:
            qs = qs.filter(business=business)
        else:
            qs = qs.filter(legacy_scope_q(self.request.user))
        cat = self.request.query_params.get('category', '')
        date_from = self.request.query_params.get('date_from', '')
        date_to = self.request.query_params.get('date_to', '')
        method = self.request.query_params.get('payment_method', '')
        if cat:
            qs = qs.filter(category_id=cat)
        if date_from:
            qs = qs.filter(date__gte=date_from)
        if date_to:
            qs = qs.filter(date__lte=date_to)
        if method:
            qs = qs.filter(payment_method=method)
        return qs

    def check_permissions(self, request):
        super().check_permissions(request)
        if self.action == 'summary' and 'reports' not in effective_modules(request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('دسترسی به ماژول گزارشات لازم است.')

    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Monthly expense summary"""
        date_from = request.query_params.get('date_from', '')
        date_to = request.query_params.get('date_to', '')
        qs = self.get_queryset()
        if date_from:
            qs = qs.filter(date__gte=date_from)
        if date_to:
            qs = qs.filter(date__lte=date_to)

        total = qs.aggregate(t=Sum('amount'))['t'] or 0
        by_category = list(
            qs.values('category__name', 'category__icon', 'category__color')
            .annotate(total=Sum('amount'), count=Count('id'))
            .order_by('-total')
        )
        return Response({
            'total': int(total),
            'by_category': by_category,
        })

class ChequeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasModuleAccess]
    module_name = 'cheques'
    serializer_class = ChequeSerializer
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        qs = Cheque.objects.select_related('customer').all()
        # Cheques carry no business column; they belong to the
        # business of their customer, and lists scope the same way
        # invoices do — one business's cheques never surface in
        # another's list.
        business = resolve_business(self.request)
        if business is not None:
            qs = qs.filter(customer__business=business)
        elif not self.request.user.is_superuser:
            from ..models import BusinessMembership

            member_ids = BusinessMembership.objects.filter(
                user=self.request.user,
            ).values('business_id')
            qs = qs.filter(
                Q(customer__business__isnull=True)
                | Q(customer__business_id__in=member_ids)
            )
        status_filter = self.request.query_params.get('status', '')
        type_filter = self.request.query_params.get('type', '')
        search = self.request.query_params.get('search', '')
        date_from = self.request.query_params.get('date_from', '')
        date_to = self.request.query_params.get('date_to', '')

        if status_filter:
            qs = qs.filter(status=status_filter)
        if type_filter:
            qs = qs.filter(type=type_filter)
        if search:
            qs = qs.filter(
                Q(cheque_number__icontains=search) |
                Q(bank_name__icontains=search) |
                Q(customer__name__icontains=search)
            )
        if date_from:
            qs = qs.filter(due_date__gte=date_from)
        if date_to:
            qs = qs.filter(due_date__lte=date_to)
        
        return qs
