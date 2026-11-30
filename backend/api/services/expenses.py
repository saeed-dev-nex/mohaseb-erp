"""Expense posting (هزینه‌ها): expenses reach the general ledger.

Recording an expense used to stop at the expense table — the books
only saw it if the accountant re-keyed it as a manual journal. Now
every business expense posts automatically:

- debit  the category's expense account (52xx; default 5206)
- credit صندوق 1101 for cash, بانک‌ها 1102 for bank/card/cheque,
  or سایر پرداختنی‌ها 2102 when bought on credit (نسیه)

Edits re-post and deletes remove the journal, mirroring invoice
payments. Business-less legacy expenses have no ledger and are
skipped silently.
"""

from decimal import Decimal

from .accounting import create_posted_entry

CASH_ACCOUNT = '1101'
BANK_ACCOUNT = '1102'
OTHER_PAYABLES_ACCOUNT = '2102'
DEFAULT_EXPENSE_ACCOUNT = '5206'

_CREDIT_BY_METHOD = {
    'cash': CASH_ACCOUNT,
    'bank': BANK_ACCOUNT,
    'cheque': BANK_ACCOUNT,
    'credit': OTHER_PAYABLES_ACCOUNT,
}

# (name, icon, account_code) — seeded once per business so a real
# business starts with a usable, ledger-mapped category set.
DEFAULT_CATEGORIES = [
    ('اجاره و محل کار', '🏢', '5202'),
    ('قبوض و انرژی', '💡', '5203'),
    ('تبلیغات و بازاریابی', '📣', '5204'),
    ('ملزومات و مواد مصرفی', '🧴', '5206'),
    ('تعمیرات و نگهداری', '🔧', '5206'),
    ('ایاب‌وذهاب و حمل‌ونقل', '🚗', '5206'),
    ('پذیرایی و رفاهی', '☕', '5206'),
    ('بیمه', '🛡️', '5206'),
    ('خدمات حرفه‌ای', '⚖️', '5206'),
    ('سایر هزینه‌ها', '📁', '5206'),
]


def ensure_default_categories(business):
    """Seed the default expense categories for a business (once)."""
    from ..models import ExpenseCategory

    if business is None:
        return
    if ExpenseCategory.objects.filter(business=business).exists():
        return
    ExpenseCategory.objects.bulk_create([
        ExpenseCategory(
            business=business, name=name, icon=icon, account_code=code,
        )
        for name, icon, code in DEFAULT_CATEGORIES
    ])


def expense_account_code(expense):
    """The GL expense account for an expense (category-mapped)."""
    from ..accounting_chart import STANDARD_CHART

    code = (expense.category.account_code or '').strip() if expense.category_id else ''
    valid = {row[0] for row in STANDARD_CHART}
    return code if code in valid else DEFAULT_EXPENSE_ACCOUNT


def post_expense(expense):
    """ثبت سند هزینه: بدهکار حساب هزینه، بستانکار صندوق/بانک/پرداختنی."""
    if expense.journal_entry_id:
        raise ValueError('سند این هزینه قبلاً ثبت شده است.')
    if expense.business_id is None:
        return expense
    credit_account = _CREDIT_BY_METHOD.get(
        expense.payment_method, BANK_ACCOUNT,
    )
    expense.journal_entry = create_posted_entry(
        expense.business, expense.date,
        f'هزینه — {expense.title}',
        [
            (
                expense_account_code(expense), Decimal(expense.amount),
                Decimal(0), None,
                expense.category.name if expense.category_id else 'هزینه',
            ),
            (
                credit_account, Decimal(0), Decimal(expense.amount), None,
                expense.get_payment_method_display(),
            ),
        ],
        reference=f'EXP-{expense.id}',
    )
    expense.save(update_fields=['journal_entry'])
    return expense


def unpost_expense(expense):
    """حذف سند هزینه (هنگام ویرایش یا حذف هزینه)."""
    if expense.journal_entry_id:
        expense.journal_entry.delete()
        expense.journal_entry = None
        expense.save(update_fields=['journal_entry'])
    return expense
