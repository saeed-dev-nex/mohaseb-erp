"""Accounting core services (ERP phase 1)."""

from decimal import Decimal

from django.db.models import Sum

from ..accounting_chart import STANDARD_CHART, level_for_code


def seed_standard_chart(business):
    """Create the standard chart of accounts for *business*.

    Idempotent by (business, code): existing accounts — including ones
    the user renamed — are left untouched. Returns counts.
    """
    from ..models import Account

    created = 0
    existing = 0
    by_code = {a.code: a for a in Account.objects.filter(business=business)}
    for code, title, parent_code, nature in STANDARD_CHART:
        if code in by_code:
            existing += 1
            continue
        parent = by_code.get(parent_code) if parent_code else None
        account = Account.objects.create(
            business=business,
            code=code,
            title=title,
            parent=parent,
            level=level_for_code(code, parent_code),
            nature=nature,
            is_system=True,
        )
        by_code[code] = account
        created += 1
    return {'created': created, 'existing': existing}


def trial_balance(business, fiscal_year):
    """تراز آزمایشی: per-account debit/credit sums over POSTED entries.

    Returns rows (only accounts with movement) plus grand totals; a
    correct ledger always has total_debit == total_credit.
    """
    from ..models import JournalLine

    aggregates = (
        JournalLine.objects.filter(
            entry__business=business,
            entry__fiscal_year=fiscal_year,
            entry__status='posted',
        )
        .values('account_id', 'account__code', 'account__title', 'account__nature')
        .annotate(total_debit=Sum('debit'), total_credit=Sum('credit'))
        .order_by('account__code')
    )
    rows = []
    total_debit = Decimal(0)
    total_credit = Decimal(0)
    for row in aggregates:
        debit = row['total_debit'] or Decimal(0)
        credit = row['total_credit'] or Decimal(0)
        balance = debit - credit
        rows.append({
            'account': row['account_id'],
            'code': row['account__code'],
            'title': row['account__title'],
            'nature': row['account__nature'],
            'total_debit': debit,
            'total_credit': credit,
            'balance_debit': balance if balance > 0 else Decimal(0),
            'balance_credit': -balance if balance < 0 else Decimal(0),
        })
        total_debit += debit
        total_credit += credit
    return {
        'business': business.id,
        'fiscal_year': fiscal_year.id,
        'rows': rows,
        'total_debit': total_debit,
        'total_credit': total_credit,
        'is_balanced': total_debit == total_credit,
    }


def account_ledger(business, fiscal_year, account):
    """دفتر معین یک حساب: posted lines with a running balance."""
    from ..models import JournalLine

    lines = (
        JournalLine.objects.filter(
            entry__business=business,
            entry__fiscal_year=fiscal_year,
            entry__status='posted',
            account=account,
        )
        .select_related('entry', 'party')
        .order_by('entry__date', 'entry__number', 'id')
    )
    rows = []
    running = Decimal(0)
    for line in lines:
        running += (line.debit or Decimal(0)) - (line.credit or Decimal(0))
        rows.append({
            'entry': line.entry_id,
            'entry_number': line.entry.number,
            'date': line.entry.date,
            'description': line.description or line.entry.description,
            'party_name': line.party.name if line.party else '',
            'debit': line.debit,
            'credit': line.credit,
            'balance': running,
        })
    return rows


def account_by_code(business, code):
    """Fetch one account by code, seeding the standard chart if absent."""
    from ..models import Account

    account = Account.objects.filter(business=business, code=code).first()
    if account is None:
        seed_standard_chart(business)
        account = Account.objects.filter(business=business, code=code).first()
    return account


# --- Financial statements (صورت‌های مالی) ---------------------------------
#
# Amounts are signed by the account's top-level chart group, not by the
# account's own nature, so contra accounts net correctly inside their
# section: accumulated depreciation (credit, group ۱) subtracts from
# assets, owner's drawings (debit, group ۳) subtract from equity, and
# sales returns (debit, group ۴) subtract from income.

_GROUP_SIGNS = {
    '1': +1,  # دارایی‌ها: debit − credit
    '2': -1,  # بدهی‌ها: credit − debit
    '3': -1,  # حقوق مالکانه: credit − debit
    '4': -1,  # درآمدها: credit − debit
    '5': +1,  # هزینه‌ها: debit − credit
}


def _posted_account_totals(business, fiscal_year):
    """Per-account debit/credit sums over POSTED entries (accounts with movement)."""
    from ..models import JournalLine

    aggregates = (
        JournalLine.objects.filter(
            entry__business=business,
            entry__fiscal_year=fiscal_year,
            entry__status='posted',
        )
        .values('account_id', 'account__code', 'account__title')
        .annotate(total_debit=Sum('debit'), total_credit=Sum('credit'))
        .order_by('account__code')
    )
    return [
        {
            'account': row['account_id'],
            'code': row['account__code'],
            'title': row['account__title'],
            'total_debit': row['total_debit'] or Decimal(0),
            'total_credit': row['total_credit'] or Decimal(0),
        }
        for row in aggregates
    ]


def _sections_for_group(business, totals, group):
    """Bucket one chart group's signed balances into کل (level-۲) sections."""
    from ..models import Account

    sign = _GROUP_SIGNS[group]
    section_codes = sorted({row['code'][:2] for row in totals if row['code'].startswith(group)})
    titles = {
        account.code: account.title
        for account in Account.objects.filter(business=business, code__in=section_codes)
    }
    sections = []
    for section_code in section_codes:
        rows = [
            {
                'account': row['account'],
                'code': row['code'],
                'title': row['title'],
                'amount': sign * (row['total_debit'] - row['total_credit']),
            }
            for row in totals
            if row['code'].startswith(section_code)
        ]
        sections.append({
            'code': section_code,
            'title': titles.get(section_code, section_code),
            'rows': rows,
            'total': sum((row['amount'] for row in rows), Decimal(0)),
        })
    return sections


def income_statement(business, fiscal_year):
    """صورت سود و زیان: income (group ۴) vs expenses (group ۵), posted only."""
    totals = _posted_account_totals(business, fiscal_year)
    income_sections = _sections_for_group(business, totals, '4')
    expense_sections = _sections_for_group(business, totals, '5')
    total_income = sum((section['total'] for section in income_sections), Decimal(0))
    total_expenses = sum((section['total'] for section in expense_sections), Decimal(0))
    return {
        'business': business.id,
        'fiscal_year': fiscal_year.id,
        'income_sections': income_sections,
        'total_income': total_income,
        'expense_sections': expense_sections,
        'total_expenses': total_expenses,
        'net_profit': total_income - total_expenses,
    }


def balance_sheet(business, fiscal_year):
    """ترازنامه: assets (۱) = liabilities (۲) + equity (۳) + current profit.

    The current period's profit from the income statement is carried
    into equity as its own row, so a correct ledger always balances.
    """
    totals = _posted_account_totals(business, fiscal_year)
    asset_sections = _sections_for_group(business, totals, '1')
    liability_sections = _sections_for_group(business, totals, '2')
    equity_sections = _sections_for_group(business, totals, '3')
    net_profit = income_statement(business, fiscal_year)['net_profit']

    profit_row = {
        'account': None,
        'code': '',
        'title': 'سود (زیان) دورهٔ جاری',
        'amount': net_profit,
    }
    for section in equity_sections:
        if section['code'] == '31':
            section['rows'].append(profit_row)
            section['total'] += net_profit
            break
    else:
        equity_sections.append({
            'code': '31',
            'title': 'سرمایه و اندوخته‌ها',
            'rows': [profit_row],
            'total': net_profit,
        })
        equity_sections.sort(key=lambda section: section['code'])

    total_assets = sum((section['total'] for section in asset_sections), Decimal(0))
    total_liabilities = sum((section['total'] for section in liability_sections), Decimal(0))
    total_equity = sum((section['total'] for section in equity_sections), Decimal(0))
    return {
        'business': business.id,
        'fiscal_year': fiscal_year.id,
        'asset_sections': asset_sections,
        'total_assets': total_assets,
        'liability_sections': liability_sections,
        'total_liabilities': total_liabilities,
        'equity_sections': equity_sections,
        'current_period_profit': net_profit,
        'total_equity': total_equity,
        'is_balanced': total_assets == total_liabilities + total_equity,
    }


# --- Fiscal-year closing (بستن سال مالی) -----------------------------------

CLOSING_REFERENCE = 'fiscal-year-closing'
RETAINED_EARNINGS_CODE = '3102'


def close_fiscal_year(business, fiscal_year):
    """Close a fiscal year: zero income/expense accounts into retained
    earnings (۳۱۰۲) with one posted closing entry, then lock the year.

    Returns {'closing_entry', 'net_profit'}; the closing entry is None
    when the year has no income/expense movement. Raises ValueError
    when the year is already closed.
    """
    from django.db import transaction

    if fiscal_year.business_id != business.id:
        raise ValueError('سال مالی متعلق به این کسب‌وکار نیست.')
    if fiscal_year.is_closed:
        raise ValueError('این سال مالی قبلاً بسته شده است.')

    with transaction.atomic():
        totals = _posted_account_totals(business, fiscal_year)
        lines_spec = []
        net_profit = Decimal(0)
        for row in totals:
            group = row['code'][0]
            if group not in ('4', '5'):
                continue
            amount = _GROUP_SIGNS[group] * (row['total_debit'] - row['total_credit'])
            if amount == 0:
                continue
            if group == '4':  # income: debit it back to zero
                debit, credit = (amount, Decimal(0)) if amount > 0 else (Decimal(0), -amount)
                net_profit += amount
            else:  # expense: credit it back to zero
                debit, credit = (Decimal(0), amount) if amount > 0 else (-amount, Decimal(0))
                net_profit -= amount
            lines_spec.append((row['code'], debit, credit, None, 'بستن حساب‌های سود و زیانی'))

        closing_entry = None
        if lines_spec:
            total_debit = sum(spec[1] for spec in lines_spec)
            total_credit = sum(spec[2] for spec in lines_spec)
            diff = total_debit - total_credit
            if diff > 0:
                lines_spec.append((RETAINED_EARNINGS_CODE, Decimal(0), diff, None, 'انتقال سود دوره به سود انباشته'))
            elif diff < 0:
                lines_spec.append((RETAINED_EARNINGS_CODE, -diff, Decimal(0), None, 'انتقال زیان دوره به سود انباشته'))
            closing_entry = create_posted_entry(
                business, fiscal_year.end_date, 'سند بستن سال مالی',
                lines_spec, reference=CLOSING_REFERENCE,
            )

        was_current = fiscal_year.is_current
        fiscal_year.is_closed = True
        fiscal_year.is_current = False
        fiscal_year.save(update_fields=['is_closed', 'is_current'])
        if was_current:
            next_year = (
                business.fiscal_years.filter(start_date__gt=fiscal_year.end_date, is_closed=False)
                .order_by('start_date')
                .first()
            )
            if next_year is not None:
                next_year.is_current = True
                next_year.save(update_fields=['is_current'])

    return {'closing_entry': closing_entry, 'net_profit': net_profit}


def reopen_fiscal_year(business, fiscal_year):
    """Reopen a closed year: remove its closing entry and unlock it."""
    from django.db import transaction

    from ..models import JournalEntry

    if fiscal_year.business_id != business.id:
        raise ValueError('سال مالی متعلق به این کسب‌وکار نیست.')
    if not fiscal_year.is_closed:
        raise ValueError('این سال مالی بسته نیست.')

    with transaction.atomic():
        closing_entries = JournalEntry.objects.filter(
            business=business, fiscal_year=fiscal_year, reference=CLOSING_REFERENCE,
        )
        removed = closing_entries.count()
        closing_entries.delete()
        fiscal_year.is_closed = False
        fiscal_year.save(update_fields=['is_closed'])
    return {'removed_closing_entries': removed}


def retry_on_number_conflict(factory, attempts=3):
    """Run ``factory()`` retrying the Max+1 numbering race.

    Document numbers are assigned as ``Max(number) + 1`` per business
    and fiscal year, guarded by a unique constraint. On PostgreSQL two
    operators saving at the same moment can read the same Max; the
    loser's insert raises IntegrityError. Each attempt runs in its own
    atomic block (a savepoint when nested), so a conflict rolls back
    cleanly and the number is recomputed on the next attempt.
    """
    from django.db import IntegrityError, transaction

    last_error = None
    for _ in range(attempts):
        try:
            with transaction.atomic():
                return factory()
        except IntegrityError as error:
            last_error = error
    raise last_error


def create_posted_entry(business, date, description, lines_spec, reference=''):
    """Create a journal entry and post it in one step (auto-journals).

    ``lines_spec`` items: (account_code, debit, credit, party, line_desc).
    The entry lands in the fiscal year containing ``date`` (falling back
    to the business's current year). Raises ValueError when the spec is
    unbalanced or an account code cannot be resolved.
    """
    from django.db import transaction
    from django.db.models import Max
    from django.utils import timezone

    from ..models import JournalEntry, JournalLine

    total_debit = sum(spec[1] for spec in lines_spec)
    total_credit = sum(spec[2] for spec in lines_spec)
    if total_debit != total_credit or total_debit <= 0:
        raise ValueError('سند خودکار تراز نیست.')
    fiscal_year = business.fiscal_years.filter(
        start_date__lte=date, end_date__gte=date,
    ).first() or business.current_fiscal_year
    if fiscal_year is None:
        raise ValueError('سال مالی برای ثبت سند یافت نشد.')
    if fiscal_year.is_closed:
        raise ValueError('سال مالی بسته شده است و سند خودکار در آن ثبت نمی‌شود.')
    def _create():
        last = (
            JournalEntry.objects.filter(business=business, fiscal_year=fiscal_year)
            .aggregate(value=Max('number'))['value'] or 0
        )
        entry = JournalEntry.objects.create(
            business=business, fiscal_year=fiscal_year, number=last + 1,
            date=date, description=description, reference=reference,
            status='posted', posted_at=timezone.now(),
        )
        for code, debit, credit, party, line_desc in lines_spec:
            account = account_by_code(business, code)
            if account is None:
                raise ValueError(f'حساب {code} در کدینگ یافت نشد.')
            JournalLine.objects.create(
                entry=entry, account=account, party=party,
                description=line_desc, debit=debit, credit=credit,
            )
        return entry

    return retry_on_number_conflict(_create)
