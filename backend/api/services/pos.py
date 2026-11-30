"""Restaurant POS services: paying an open order.

Paying converts the order into a paid sales invoice and runs it
through the standard sale posting (revenue journal for every line,
stock + COGS for product lines), then links the invoice back to the
order. The table is freed implicitly — it simply has no open order
anymore.
"""

from django.db import transaction

from ..models import Invoice, InvoiceItem, InvoicePayment
from .inventory import post_payment, post_sale


@transaction.atomic
def pay_pos_order(order, user=None):
    """پرداخت سفارش صندوق: ساخت فاکتور فروش پرداخت‌شده + ثبت فروش."""
    if order.status == 'paid':
        raise ValueError('این سفارش قبلاً پرداخت شده است.')
    if order.status == 'cancelled':
        raise ValueError('سفارش لغوشده قابل پرداخت نیست.')
    lines = list(order.lines.all())
    if not lines:
        raise ValueError('سفارش قلمی ندارد.')

    table_name = order.table.name if order.table_id else ''
    description = f'فروش صندوق — {order.get_order_type_display()}'
    if table_name:
        description += f' — میز {table_name}'
    if order.note:
        description += f' — {order.note}'

    invoice = Invoice.objects.create(
        business=order.business,
        customer=None,
        status='paid',
        created_by=user,
        paid_by=user,
        total_amount=order.subtotal,
        discount=order.discount or 0,
        tax=0,
        description=description,
        custom_fields={
            'table_no': table_name,
            'order_type': order.get_order_type_display(),
        },
    )
    for line in lines:
        InvoiceItem.objects.create(
            invoice=invoice,
            service=line.service,
            product=line.product,
            service_title_snapshot=line.title,
            quantity=line.quantity,
            main_price=line.unit_price,
        )
    post_sale(invoice, user=user)
    # A counter sale is paid on the spot: record the cash receipt and
    # its journal (Dr صندوق, Cr دریافتنی‌ها) so the ledger settles.
    if invoice.final_amount > 0:
        payment = InvoicePayment.objects.create(
            invoice=invoice, amount=invoice.final_amount, method='cash',
            note='پرداخت صندوق رستوران', created_by=user,
        )
        post_payment(payment, user=user)
    order.invoice = invoice
    order.status = 'paid'
    order.save(update_fields=['invoice', 'status', 'updated_at'])
    return order


@transaction.atomic
def cancel_pos_order(order):
    """لغو سفارش باز صندوق."""
    if order.status == 'paid':
        raise ValueError('سفارش پرداخت‌شده قابل لغو نیست؛ فاکتور آن را از بخش فاکتورها برگردانید.')
    if order.status == 'cancelled':
        raise ValueError('این سفارش قبلاً لغو شده است.')
    order.status = 'cancelled'
    order.save(update_fields=['status', 'updated_at'])
    return order
