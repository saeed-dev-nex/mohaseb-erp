"""Restaurant POS endpoints (صندوق رستوران): tables + open orders.

Gated by the invoices module — a paid POS order *is* a sales invoice.
Only open orders can be edited; paying/cancelling goes through the
pos service so stock and journals stay consistent.
"""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import PosOrder, RestaurantTable
from ..serializers import PosOrderSerializer, RestaurantTableSerializer
from ..services.pos import cancel_pos_order, pay_pos_order
from .accounting import _require_business, _require_write
from .common import HasBusinessModuleAccess


class RestaurantTableViewSet(viewsets.ModelViewSet):
    serializer_class = RestaurantTableSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'invoices'
    pagination_class = None

    def get_queryset(self):
        business = _require_business(self.request)
        return business.restaurant_tables.all()

    def create(self, request, *args, **kwargs):
        business = _require_business(request)
        _require_write(request, business)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if business.restaurant_tables.filter(name=serializer.validated_data.get('name')).exists():
            raise ValidationError({'name': 'میزی با این نام قبلاً ثبت شده است.'})
        serializer.save(business=business)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        table = self.get_object()
        _require_write(request, table.business)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        table = self.get_object()
        _require_write(request, table.business)
        return super().destroy(request, *args, **kwargs)


class PosOrderViewSet(viewsets.ModelViewSet):
    serializer_class = PosOrderSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'invoices'

    def get_queryset(self):
        business = _require_business(self.request)
        queryset = (
            business.pos_orders
            .select_related('table', 'invoice', 'fiscal_year')
            .prefetch_related('lines')
        )
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        return queryset

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        business = _require_business(request)
        _require_write(request, business)
        from .accounting import _resolve_fiscal_year

        fiscal_year = _resolve_fiscal_year(business, request.data.get('fiscal_year'))
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        table = serializer.validated_data.get('table')
        if table is not None:
            if table.business_id != business.id:
                raise ValidationError({'table': 'میز متعلق به این کسب‌وکار نیست.'})
            if business.pos_orders.filter(table=table, status='open').exists():
                raise ValidationError({'table': 'این میز سفارش باز دارد؛ ابتدا آن را تسویه یا لغو کنید.'})
        for line in serializer.validated_data.get('lines') or []:
            for key in ('service', 'product'):
                ref = line.get(key)
                if ref is not None and getattr(ref, 'business_id', business.id) not in (None, business.id):
                    raise ValidationError({'lines': 'قلم انتخاب‌شده متعلق به این کسب‌وکار نیست.'})
        order = serializer.save(
            business=business, fiscal_year=fiscal_year, opened_by=request.user,
        )
        return Response(
            self.get_serializer(order).data, status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        order = self.get_object()
        _require_write(request, order.business)
        if order.status != 'open':
            raise ValidationError('فقط سفارش باز قابل ویرایش است.')
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        _require_write(request, order.business)
        if order.status == 'paid':
            raise ValidationError('سفارش پرداخت‌شده حذف نمی‌شود.')
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='pay')
    def pay(self, request, pk=None):
        order = self.get_object()
        _require_write(request, order.business)
        try:
            pay_pos_order(order, user=request.user)
        except ValueError as exc:
            raise ValidationError(str(exc))
        order = self.get_queryset().get(id=order.id)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        order = self.get_object()
        _require_write(request, order.business)
        try:
            cancel_pos_order(order)
        except ValueError as exc:
            raise ValidationError(str(exc))
        order = self.get_queryset().get(id=order.id)
        return Response(self.get_serializer(order).data)
