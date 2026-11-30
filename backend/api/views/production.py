"""Manufacturing endpoints (تولید): BOMs and production orders.

Gated by the inventory module — production is an inventory-domain
function (components out, finished goods in). Drafts move nothing;
completing an order is what consumes stock.
"""

from django.db import transaction
from django.db.models import Max
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import BillOfMaterials, ProductionOrder
from ..serializers import BillOfMaterialsSerializer, ProductionOrderSerializer
from ..services.accounting import retry_on_number_conflict
from ..services.inventory import get_default_warehouse
from ..services.production import cancel_production_order, complete_production_order
from .accounting import _require_business, _require_fiscal_year_open, _require_write
from .common import HasBusinessModuleAccess


class BillOfMaterialsViewSet(viewsets.ModelViewSet):
    serializer_class = BillOfMaterialsSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'inventory'
    pagination_class = None

    def get_queryset(self):
        business = _require_business(self.request)
        return business.boms.select_related('product').prefetch_related('lines__component')

    def _validate_relations(self, business, data, partial=False):
        from ..models import Product

        product_id = data.get('product')
        if product_id:
            product = Product.objects.filter(id=product_id).first()
            if product is not None and product.business_id != business.id:
                raise ValidationError({'product': 'محصول متعلق به این کسب‌وکار نیست.'})
        for line in data.get('lines') or []:
            component_id = line.get('component') if isinstance(line, dict) else None
            if component_id:
                component = Product.objects.filter(id=component_id).first()
                if component is not None and component.business_id != business.id:
                    raise ValidationError({'lines': 'جزء انتخاب‌شده متعلق به این کسب‌وکار نیست.'})

    def create(self, request, *args, **kwargs):
        business = _require_business(request)
        _require_write(request, business)
        self._validate_relations(business, request.data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data.get('product')
        if product is not None and business.boms.filter(product=product).exists():
            raise ValidationError({'product': 'برای این محصول قبلاً فرمول ساخت ثبت شده است.'})
        serializer.save(business=business)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        bom = self.get_object()
        _require_write(request, bom.business)
        self._validate_relations(bom.business, request.data)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        bom = self.get_object()
        _require_write(request, bom.business)
        return super().destroy(request, *args, **kwargs)


class ProductionOrderViewSet(viewsets.ModelViewSet):
    serializer_class = ProductionOrderSerializer
    permission_classes = [IsAuthenticated, HasBusinessModuleAccess]
    module_name = 'inventory'

    def get_queryset(self):
        business = _require_business(self.request)
        return (
            business.production_orders
            .select_related('product', 'warehouse', 'fiscal_year', 'bom')
            .prefetch_related('consumptions__component')
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        business = _require_business(request)
        _require_write(request, business)
        from .accounting import _resolve_fiscal_year

        fiscal_year = _resolve_fiscal_year(business, request.data.get('fiscal_year'))
        _require_fiscal_year_open(fiscal_year)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order_date = serializer.validated_data.get('date')
        if order_date and not (fiscal_year.start_date <= order_date <= fiscal_year.end_date):
            raise ValidationError({'date': 'تاریخ دستور تولید باید داخل بازهٔ سال مالی انتخاب‌شده باشد.'})
        product = serializer.validated_data.get('product')
        if product is not None and product.business_id != business.id:
            raise ValidationError({'product': 'محصول متعلق به این کسب‌وکار نیست.'})
        bom = serializer.validated_data.get('bom')
        if bom is None:
            bom = business.boms.filter(product=product, is_active=True).first()
        elif bom.business_id != business.id:
            raise ValidationError({'bom': 'فرمول ساخت متعلق به این کسب‌وکار نیست.'})
        warehouse = serializer.validated_data.get('warehouse')
        if warehouse is None:
            warehouse = get_default_warehouse(business)
        elif warehouse.business_id != business.id:
            raise ValidationError({'warehouse': 'انبار متعلق به این کسب‌وکار نیست.'})

        def _save():
            last = (
                ProductionOrder.objects.filter(business=business, fiscal_year=fiscal_year)
                .aggregate(value=Max('number'))['value'] or 0
            )
            return serializer.save(
                business=business, fiscal_year=fiscal_year, bom=bom,
                warehouse=warehouse, number=last + 1, created_by=request.user,
            )

        order = retry_on_number_conflict(_save)
        return Response(
            self.get_serializer(order).data, status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        order = self.get_object()
        _require_write(request, order.business)
        if order.status != 'draft':
            raise ValidationError('فقط دستور تولید پیش‌نویس قابل ویرایش است.')
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        _require_write(request, order.business)
        if order.status == 'completed':
            raise ValidationError('دستور تولید تکمیل‌شده حذف نمی‌شود؛ ابتدا آن را لغو کنید.')
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='complete')
    def complete(self, request, pk=None):
        order = self.get_object()
        _require_write(request, order.business)
        # Production writes no journal, so the closed-year guard in
        # create_posted_entry never fires — enforce the lock here.
        _require_fiscal_year_open(order.fiscal_year)
        try:
            complete_production_order(order, user=request.user)
        except ValueError as exc:
            raise ValidationError(str(exc))
        order = self.get_queryset().get(id=order.id)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        order = self.get_object()
        _require_write(request, order.business)
        _require_fiscal_year_open(order.fiscal_year)
        try:
            cancel_production_order(order)
        except ValueError as exc:
            raise ValidationError(str(exc))
        order = self.get_queryset().get(id=order.id)
        return Response(self.get_serializer(order).data)
