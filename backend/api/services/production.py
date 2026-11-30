"""Manufacturing services (تولید): completing and cancelling orders.

Completing an order consumes the BOM components from the order's
warehouse at their current weighted-average cost and produces the
finished product at the summed material cost per unit. The conversion
is value-preserving inside موجودی کالا (۱۱۰۵), so — unlike purchases
and sales — it writes no journal entry. Cancelling a completed order
removes its movements and consumption rows and recomputes the
affected averages, mirroring unpost_purchase.
"""

from decimal import Decimal

from django.db import transaction

from .inventory import (
    ensure_stock_available, get_default_warehouse, recompute_average_cost,
)


@transaction.atomic
def complete_production_order(order, user=None):
    """تکمیل دستور تولید: مصرف اجزا + ورود محصول نهایی به انبار."""
    from ..models import ProductionConsumption, StockMovement

    if order.status == 'completed':
        raise ValueError('این دستور تولید قبلاً تکمیل شده است.')
    if order.status == 'cancelled':
        raise ValueError('دستور تولید لغوشده قابل تکمیل نیست.')
    bom = order.bom
    if bom is None or not bom.is_active:
        raise ValueError('برای این دستور، فرمول ساخت فعال مشخص نشده است.')
    lines = list(bom.lines.select_related('component'))
    if not lines:
        raise ValueError('فرمول ساخت هیچ جزئی ندارد.')

    warehouse = order.warehouse or get_default_warehouse(order.business)

    # Validate availability for every component before moving anything.
    required = []
    for line in lines:
        needed = line.quantity * order.quantity
        ensure_stock_available(order.business, line.component, warehouse, needed)
        required.append((line.component, needed))

    unit_material_cost = Decimal(0)
    for component, needed in required:
        unit_cost = component.average_cost or Decimal(0)
        unit_material_cost += (needed * unit_cost) / order.quantity
        ProductionConsumption.objects.create(
            order=order, component=component, quantity=needed, unit_cost=unit_cost,
        )
        StockMovement.objects.create(
            business=order.business, product=component, warehouse=warehouse,
            kind='out_production', quantity=needed, unit_cost=unit_cost,
            source_type='production', source_id=order.id,
            date=order.date, created_by=user,
            note=f'مصرف تولید — دستور {order.number}',
        )
    unit_material_cost = unit_material_cost.quantize(Decimal('1'))

    StockMovement.objects.create(
        business=order.business, product=order.product, warehouse=warehouse,
        kind='in_production', quantity=order.quantity,
        unit_cost=unit_material_cost,
        source_type='production', source_id=order.id,
        date=order.date, created_by=user,
        note=f'تولید — دستور {order.number}',
    )
    order.unit_material_cost = unit_material_cost
    order.status = 'completed'
    order.save(update_fields=['unit_material_cost', 'status', 'updated_at'])
    recompute_average_cost(order.product)
    return order


@transaction.atomic
def cancel_production_order(order):
    """لغو دستور تولید؛ دستور تکمیل‌شده: حذف گردش‌ها و مصرف‌ها و بازحساب میانگین‌ها."""
    from ..models import StockMovement

    if order.status == 'cancelled':
        raise ValueError('این دستور تولید قبلاً لغو شده است.')
    if order.status == 'completed':
        affected = {order.product_id}
        affected.update(order.consumptions.values_list('component_id', flat=True))
        StockMovement.objects.filter(
            source_type='production', source_id=order.id,
        ).delete()
        order.consumptions.all().delete()
        order.unit_material_cost = Decimal(0)
        from ..models import Product

        for product in Product.objects.filter(id__in=affected):
            recompute_average_cost(product)
    order.status = 'cancelled'
    order.save(update_fields=['unit_material_cost', 'status', 'updated_at'])
    return order
