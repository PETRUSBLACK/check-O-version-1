"""Salon business rules. Views stay thin; everything that matters is here."""
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.products.models import InventoryMovement, Product

from .models import (
    ActivityEntry, DailyClose, Expense, ExpenseCategory, Job, JobLine, JobPayment, JobStatus, LineKind, PaymentMethod,
    FrontDesk, SalonProfile, Service, Staff, StaffCommission, StaffPayout,
)

LAGOS = dt_timezone(timedelta(hours=1))
CENT = Decimal("0.01")


class SalonError(ValueError):
    """A problem the person at the till can fix. The message is shown to them."""


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def salon_profile(business) -> SalonProfile:
    profile, _ = SalonProfile.objects.get_or_create(business=business)
    return profile


def commission_percent(staff: Staff, service: Service | None) -> Decimal:
    """The specific rate for this service, else the staff member's default, else 0."""
    rates = {r.service_id: r.percent for r in StaffCommission.objects.filter(staff=staff)}
    if service is not None and service.pk in rates:
        return Decimal(rates[service.pk])
    return Decimal(rates.get(None, Decimal("0")))


def lagos_day_bounds(day: date):
    start = datetime(day.year, day.month, day.day, tzinfo=LAGOS)
    return start, start + timedelta(days=1)


def today_lagos() -> date:
    return timezone.now().astimezone(LAGOS).date()


@transaction.atomic
def record_job(*, salon, user, lines, payments, customer_name="", customer_phone="", note="") -> Job:
    """
    Record one visit.

    lines:    [{"service": <Service>, "staff": <Staff>, "unit_price": optional, "quantity": 1}
               or {"product": "Hair cream", "unit_price": 3500, "quantity": 1, "staff": optional}
               or {"catalog_product": <Product>, "quantity": 2, "staff": optional, "unit_price": optional}]

    A catalog_product line is a real item from the shop's catalogue: the sale takes it off the
    same stock the online shop sells from, and the shop is told if that leaves it running low.
    payments: [{"method": "cash", "amount": 10000, "reference": ""}]

    The payments must add up to exactly the total, so nothing is left unaccounted for.
    """
    if not lines:
        raise SalonError("Add at least one service or product.")
    if not payments:
        raise SalonError("Say how the customer paid.")

    profile = salon_profile(salon)
    built, total = [], Decimal("0.00")
    stock_taken = []  # (product, quantity), written to the stock log once the job exists

    for raw in lines:
        qty = int(raw.get("quantity") or 1)
        if qty < 1:
            raise SalonError("Quantity must be at least 1.")
        extra = {}
        staff = raw.get("staff")
        if staff is not None and staff.salon_id != salon.pk:
            raise SalonError("That staff member belongs to a different salon.")
        if staff is not None and not staff.is_active:
            raise SalonError(f"{staff.name} is no longer active.")

        service = raw.get("service")
        catalog = raw.get("catalog_product")
        if catalog is not None:
            product = take_stock(salon, catalog, qty)
            stock_taken.append((product, qty))
            unit = money(raw.get("unit_price") if raw.get("unit_price") is not None else product.price)
            percent = Decimal(staff.product_commission_percent) if staff else Decimal("0")
            kind, description = LineKind.PRODUCT, product.name
            service = None
            extra = dict(catalog_product=product, cost_amount=money(Decimal(product.cost_price) * qty))
        elif service is not None:
            if service.salon_id != salon.pk:
                raise SalonError("That service belongs to a different salon.")
            if staff is None:
                raise SalonError(f"Choose who did {service.name}.")
            unit = money(raw.get("unit_price") if raw.get("unit_price") is not None else service.price)
            percent = commission_percent(staff, service)
            kind, description = LineKind.SERVICE, service.name
        else:
            name = (raw.get("product") or "").strip()
            if not name:
                raise SalonError("A product line needs a name.")
            if raw.get("unit_price") is None:
                raise SalonError(f"Enter the price of {name}.")
            unit = money(raw["unit_price"])
            percent = Decimal(staff.product_commission_percent) if staff else Decimal("0")
            kind, description = LineKind.PRODUCT, name

        if unit < 0:
            raise SalonError("A price cannot be negative.")
        line_total = money(unit * qty)
        built.append(dict(
            kind=kind, service=service, staff=staff, description=description, unit_price=unit, quantity=qty,
            line_total=line_total, commission_percent=percent, commission_amount=money(line_total * percent / 100),
            **extra,
        ))
        total += line_total

    paid, clean = Decimal("0.00"), []
    for p in payments:
        method = p.get("method")
        if method not in PaymentMethod.values:
            raise SalonError("Payment must be cash, transfer or card.")
        if method == PaymentMethod.CASH and not profile.cash_allowed:
            raise SalonError("This salon does not accept cash at the till. Use transfer or card.")
        amount = money(p.get("amount") or 0)
        if amount <= 0:
            raise SalonError("Each payment must be more than zero.")
        paid += amount
        clean.append(dict(method=method, amount=amount, reference=(p.get("reference") or "").strip()))

    if paid != money(total):
        raise SalonError(f"The payments add up to ₦{paid:,.2f} but the total is ₦{money(total):,.2f}.")

    job = Job.objects.create(
        salon=salon, recorded_by=user, customer_name=customer_name.strip(), customer_phone=customer_phone.strip(),
        note=note.strip(), total=money(total),
    )
    JobLine.objects.bulk_create([JobLine(job=job, **b) for b in built])
    JobPayment.objects.bulk_create([JobPayment(job=job, **c) for c in clean])
    for product, qty in stock_taken:
        InventoryMovement.objects.create(
            product=product, movement_type=InventoryMovement.STOCK_OUT, quantity=qty, note=f"Till sale {str(job.pk)[:8]}",
        )
    if stock_taken:
        # After the sale is safely saved, tell the owner if anything has just run low.
        transaction.on_commit(lambda: tell_owner_if_low(salon))
    return job


@transaction.atomic
def void_job(*, job: Job, user, reason: str) -> Job:
    """Cancel a recorded job. It stays on record, marked void, and no longer counts."""
    reason = (reason or "").strip()
    if not reason:
        raise SalonError("Say why the job is being voided.")
    job = Job.objects.select_for_update().get(pk=job.pk)
    if job.status == JobStatus.VOID:
        raise SalonError("That job is already voided.")
    job.status = JobStatus.VOID
    job.voided_at = timezone.now()
    job.voided_by = user
    job.void_reason = reason
    job.save(update_fields=["status", "voided_at", "voided_by", "void_reason", "updated_at"])
    returned = return_stock(job)
    log_activity(job.salon, user, "sale_voided", f"₦{job.total:,.2f} sale voided: {reason}" + (f" ({returned} items back in stock)" if returned else ""))
    return job


def day_summary(salon, day: date | None = None) -> dict:
    """Takings for one Lagos day: by payment method and by staff member. Voided jobs are left out."""
    day = day or today_lagos()
    start, end = lagos_day_bounds(day)
    jobs = Job.objects.filter(salon=salon, status=JobStatus.DONE, created_at__gte=start, created_at__lt=end)

    by_method = {m: Decimal("0.00") for m in PaymentMethod.values}
    for row in JobPayment.objects.filter(job__in=jobs).values("method").annotate(t=Sum("amount")):
        by_method[row["method"]] = money(row["t"])

    staff_rows = []
    lines = JobLine.objects.filter(job__in=jobs, staff__isnull=False)
    for row in (
        lines.values("staff_id", "staff__name")
        .annotate(sales=Sum("line_total"), commission=Sum("commission_amount"))
        .order_by("staff__name")
    ):
        staff_rows.append({
            "staff": str(row["staff_id"]), "name": row["staff__name"],
            "sales": money(row["sales"]), "commission": money(row["commission"]),
        })

    total = money(jobs.aggregate(t=Sum("total"))["t"] or 0)
    commission = money(sum((r["commission"] for r in staff_rows), Decimal("0")))
    return {
        "date": day.isoformat(),
        "jobs": jobs.count(),
        "total": total,
        "by_method": by_method,
        "commission_owed_to_staff": commission,
        "salon_keeps": money(total - commission),
        "staff": staff_rows,
    }


# ─── Stock ────────────────────────────────────────────────────────────────────

def take_stock(salon, product: Product, qty: int) -> Product:
    """
    Lock a catalogue product and take `qty` units off it for a till sale.
    Walk-in sales come off the shelf count. If part of the stock is set aside for the online
    shop, that portion can never be more than what is actually on the shelf.
    """
    product = Product.objects.select_for_update().get(pk=product.pk)
    if product.business_id != salon.pk:
        raise SalonError("That product belongs to a different shop.")
    if not product.is_active:
        raise SalonError(f"{product.name} is switched off. Switch it on before selling it.")
    if qty > product.stock:
        left = "none left" if product.stock == 0 else f"only {product.stock} left"
        raise SalonError(f"{product.name}: {left}. You are trying to sell {qty}.")
    product.stock -= qty
    fields = ["stock", "updated_at"]
    if product.smartmall_allocation is not None and product.smartmall_allocation > product.stock:
        product.smartmall_allocation = product.stock
        fields.append("smartmall_allocation")
    product.save(update_fields=fields)
    return product


def return_stock(job: Job) -> int:
    """Put the units of a voided sale back on the shelf, once. Returns how many units went back."""
    units = 0
    lines = JobLine.objects.select_for_update().filter(job=job, catalog_product__isnull=False, restocked=False)
    for line in lines:
        product = Product.objects.select_for_update().get(pk=line.catalog_product_id)
        product.stock += line.quantity
        product.save(update_fields=["stock", "updated_at"])
        InventoryMovement.objects.create(
            product=product, movement_type=InventoryMovement.STOCK_IN, quantity=line.quantity,
            note=f"Sale {str(job.pk)[:8]} voided",
        )
        line.restocked = True
        line.save(update_fields=["restocked", "updated_at"])
        units += line.quantity
    return units


def tell_owner_if_low(salon) -> None:
    """Send the owner the usual low-stock message if a sale has just taken something to its limit."""
    try:
        from apps.products.services.low_stock import check_low_stock

        check_low_stock(business=salon)
    except Exception:  # noqa: BLE001 - a failed message must never undo or block a sale
        pass


def stock_row(product: Product, *, with_cost: bool) -> dict:
    available = product.available_stock
    row = {
        "id": str(product.pk), "name": product.name, "sku": product.sku or "", "price": money(product.price),
        "stock": product.stock, "available": available, "low_stock_threshold": product.low_stock_threshold,
        "is_low": available <= product.low_stock_threshold, "is_active": product.is_active,
    }
    if with_cost:
        row["cost_price"] = money(product.cost_price)
    return row


def stock_list(salon, *, search: str = "", only_low: bool = False, with_cost: bool = True, only_active: bool = True) -> list:
    products = Product.objects.filter(business=salon)
    if only_active:
        products = products.filter(is_active=True)
    if search.strip():
        products = products.filter(name__icontains=search.strip())
    rows = [stock_row(p, with_cost=with_cost) for p in products.order_by("name")]
    if only_low:
        rows = [r for r in rows if r["is_low"]]
    return rows


def low_stock_count(salon) -> int:
    return sum(1 for r in stock_list(salon, only_low=True, with_cost=False))


def _owned_product(salon, product_id) -> Product:
    product = Product.objects.select_for_update().filter(pk=product_id, business=salon).first()
    if product is None:
        raise SalonError("That product is not in this shop.")
    return product


@transaction.atomic
def restock(*, salon, product_id, quantity: int, note: str, user) -> Product:
    """Goods arrived: add them to the stock."""
    product = _owned_product(salon, product_id)
    quantity = int(quantity or 0)
    if quantity < 1:
        raise SalonError("Enter how many came in. It must be at least 1.")
    product.stock += quantity
    product.save(update_fields=["stock", "updated_at"])
    InventoryMovement.objects.create(product=product, movement_type=InventoryMovement.STOCK_IN, quantity=quantity, note=(note or "Restock").strip()[:200])
    log_activity(salon, user, "stock_in", f"{product.name}: {quantity} added, now {product.stock}")
    return product


@transaction.atomic
def count_stock(*, salon, product_id, counted: int, reason: str, user) -> Product:
    """A stock count: the shelf holds `counted`, whatever the system said. A difference needs a reason."""
    product = _owned_product(salon, product_id)
    if counted is None or int(counted) < 0:
        raise SalonError("Enter the number you counted. It cannot be negative.")
    counted = int(counted)
    difference = counted - product.stock
    reason = (reason or "").strip()
    if difference != 0 and not reason:
        raise SalonError(f"The shelf has {abs(difference)} {'fewer' if difference < 0 else 'more'} than the system says. Say why.")
    before = product.stock
    product.stock = counted
    fields = ["stock", "updated_at"]
    if product.smartmall_allocation is not None and product.smartmall_allocation > counted:
        product.smartmall_allocation = counted
        fields.append("smartmall_allocation")
    product.save(update_fields=fields)
    if difference != 0:
        InventoryMovement.objects.create(product=product, movement_type=InventoryMovement.ADJUSTMENT, quantity=difference, note=reason[:200])
        log_activity(salon, user, "stock_counted", f"{product.name}: counted {counted}, system had {before} ({reason})")
        transaction.on_commit(lambda: tell_owner_if_low(salon))
    return product


@transaction.atomic
def set_stock_limits(*, salon, product_id, low_stock_threshold=None, cost_price=None, price=None, user) -> Product:
    product = _owned_product(salon, product_id)
    fields = ["updated_at"]
    old_price = product.price
    if price is not None:
        new_price = money(price)
        if new_price < 0:
            raise SalonError("The price cannot be negative.")
        product.price = new_price
        fields.append("price")
    if low_stock_threshold is not None:
        if int(low_stock_threshold) < 0:
            raise SalonError("The warning level cannot be negative.")
        product.low_stock_threshold = int(low_stock_threshold)
        product.low_stock_notified_at = None  # let the next fall speak again against the new level
        fields += ["low_stock_threshold", "low_stock_notified_at"]
    if cost_price is not None:
        cost = money(cost_price)
        if cost < 0:
            raise SalonError("The cost price cannot be negative.")
        product.cost_price = cost
        fields.append("cost_price")
    product.save(update_fields=fields)
    if price is not None and product.price != old_price:
        log_activity(salon, user, "price_changed", f"{product.name}: ₦{old_price:,.2f} to ₦{product.price:,.2f}")
    log_activity(salon, user, "stock_limits", f"{product.name}: warning level {product.low_stock_threshold}, cost ₦{product.cost_price:,.2f}")
    transaction.on_commit(lambda: tell_owner_if_low(salon))
    return product


# ─── Activity trail ───────────────────────────────────────────────────────────

def log_activity(salon, user, action: str, detail: str = "") -> None:
    """Record what happened and who did it. Never raises: the trail must not stop real work."""
    try:
        ActivityEntry.objects.create(salon=salon, user=user if getattr(user, "pk", None) else None, action=action, detail=detail[:255])
    except Exception:  # pragma: no cover - defensive
        pass


# ─── Staff earnings and pay ───────────────────────────────────────────────────

def staff_balance(staff: Staff) -> dict:
    """What a staff member has earned, been paid, and is still owed. Voided jobs do not count."""
    earned = JobLine.objects.filter(staff=staff, job__status=JobStatus.DONE).aggregate(t=Sum("commission_amount"))["t"] or Decimal("0")
    paid = StaffPayout.objects.filter(staff=staff).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    return {"earned": money(earned), "paid": money(paid), "owed": money(Decimal(earned) - Decimal(paid))}


@transaction.atomic
def pay_staff(*, salon, staff: Staff, amount, method: str, note: str, user) -> StaffPayout:
    if staff.salon_id != salon.pk:
        raise SalonError("That staff member belongs to a different salon.")
    if method not in PaymentMethod.values:
        raise SalonError("Payment must be cash, transfer or card.")
    amount = money(amount or 0)
    if amount <= 0:
        raise SalonError("Enter an amount more than zero.")
    owed = staff_balance(staff)["owed"]
    if amount > owed:
        raise SalonError(f"{staff.name} is owed ₦{owed:,.2f}. You cannot pay more than that.")
    payout = StaffPayout.objects.create(salon=salon, staff=staff, amount=amount, method=method, note=note.strip(), paid_by=user)
    log_activity(salon, user, "staff_paid", f"Paid {staff.name} ₦{amount:,.2f} ({method})")
    return payout


def staff_overview(salon) -> dict:
    rows = []
    for staff in Staff.objects.filter(salon=salon, is_active=True):
        rows.append({"staff": str(staff.pk), "name": staff.name, **staff_balance(staff)})
    return {"staff": rows, "total_owed": money(sum((r["owed"] for r in rows), Decimal("0")))}


# ─── Expenses ─────────────────────────────────────────────────────────────────

@transaction.atomic
def add_expense(*, salon, user, amount, category: str, description: str, method: str, spent_on: date | None = None) -> Expense:
    spent_on = spent_on or today_lagos()
    if spent_on > today_lagos():
        raise SalonError("An expense cannot be dated in the future.")
    if category not in ExpenseCategory.values:
        raise SalonError("Choose a category for the expense.")
    if method not in PaymentMethod.values:
        raise SalonError("Choose how it was paid: cash, transfer or card.")
    amount = money(amount or 0)
    if amount <= 0:
        raise SalonError("Enter an amount more than zero.")
    expense = Expense.objects.create(
        salon=salon, spent_on=spent_on, category=category, description=description.strip(), amount=amount,
        method=method, recorded_by=user,
    )
    log_activity(salon, user, "expense_added", f"₦{amount:,.2f} {category}: {description.strip()}")
    return expense


@transaction.atomic
def void_expense(*, expense: Expense, user, reason: str) -> Expense:
    reason = (reason or "").strip()
    if not reason:
        raise SalonError("Say why the expense is being voided.")
    expense = Expense.objects.select_for_update().get(pk=expense.pk)
    if expense.status == JobStatus.VOID:
        raise SalonError("That expense is already voided.")
    expense.status = JobStatus.VOID
    expense.void_reason = reason
    expense.voided_at = timezone.now()
    expense.save(update_fields=["status", "void_reason", "voided_at", "updated_at"])
    log_activity(expense.salon, user, "expense_voided", f"₦{expense.amount:,.2f} expense voided: {reason}")
    return expense


# ─── Daily close ──────────────────────────────────────────────────────────────

def close_preview(salon, day: date | None = None) -> dict:
    """What the drawer should hold at the end of the day, and how it is worked out."""
    day = day or today_lagos()
    start, end = lagos_day_bounds(day)
    cash_in = JobPayment.objects.filter(
        job__salon=salon, job__status=JobStatus.DONE, job__created_at__gte=start, job__created_at__lt=end,
        method=PaymentMethod.CASH,
    ).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    cash_expenses = Expense.objects.filter(
        salon=salon, status=JobStatus.DONE, spent_on=day, method=PaymentMethod.CASH,
    ).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    cash_staff = StaffPayout.objects.filter(
        salon=salon, method=PaymentMethod.CASH, created_at__gte=start, created_at__lt=end,
    ).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    expected = money(Decimal(cash_in) - Decimal(cash_expenses) - Decimal(cash_staff))

    summary = day_summary(salon, day)
    existing = DailyClose.objects.filter(salon=salon, day=day).first()
    return {
        "date": day.isoformat(),
        "cash_sales": money(cash_in),
        "cash_expenses": money(cash_expenses),
        "cash_paid_to_staff": money(cash_staff),
        "expected_cash": expected,
        # Transfers and card cannot be counted in a drawer, so list them to check against statements.
        "transfer_to_check": summary["by_method"]["transfer"],
        "card_to_check": summary["by_method"]["card"],
        "closed": None if existing is None else {
            "counted_cash": money(existing.counted_cash), "difference": money(existing.difference), "note": existing.note,
        },
    }


@transaction.atomic
def close_day(*, salon, user, day: date | None, counted_cash, note: str = "") -> DailyClose:
    day = day or today_lagos()
    if day > today_lagos():
        raise SalonError("You cannot close a day that has not happened yet.")
    counted = money(counted_cash if counted_cash is not None else -1)
    if counted < 0:
        raise SalonError("Enter the cash you counted. It cannot be negative.")
    expected = close_preview(salon, day)["expected_cash"]
    difference = money(counted - expected)
    note = (note or "").strip()
    if difference != 0 and not note:
        raise SalonError(f"The cash is {'short' if difference < 0 else 'over'} by ₦{abs(difference):,.2f}. Say why before closing.")
    close, _ = DailyClose.objects.update_or_create(
        salon=salon, day=day,
        defaults=dict(expected_cash=expected, counted_cash=counted, difference=difference, note=note, closed_by=user),
    )
    log_activity(salon, user, "day_closed", f"{day.isoformat()}: expected ₦{expected:,.2f}, counted ₦{counted:,.2f}, difference ₦{difference:,.2f}")
    return close


# ─── Report: takings, commission, expenses, profit ────────────────────────────

def month_start(day: date) -> date:
    return day.replace(day=1)


def report(salon, start_day: date | None = None, end_day: date | None = None) -> dict:
    """Takings, commission, expenses and profit for a range of Lagos days (both ends included)."""
    end_day = end_day or today_lagos()
    start_day = start_day or month_start(end_day)
    if start_day > end_day:
        raise SalonError("The start date is after the end date.")
    if (end_day - start_day).days > 366:
        raise SalonError("Choose a range of one year or less.")
    start, _ = lagos_day_bounds(start_day)
    _, end = lagos_day_bounds(end_day)

    jobs = Job.objects.filter(salon=salon, status=JobStatus.DONE, created_at__gte=start, created_at__lt=end)
    lines = JobLine.objects.filter(job__in=jobs)

    takings = money(jobs.aggregate(t=Sum("total"))["t"] or 0)
    commission = money(lines.aggregate(t=Sum("commission_amount"))["t"] or 0)
    by_method = {m: Decimal("0.00") for m in PaymentMethod.values}
    for row in JobPayment.objects.filter(job__in=jobs).values("method").annotate(t=Sum("amount")):
        by_method[row["method"]] = money(row["t"])

    expenses = Expense.objects.filter(salon=salon, status=JobStatus.DONE, spent_on__gte=start_day, spent_on__lte=end_day)
    expense_total = money(expenses.aggregate(t=Sum("amount"))["t"] or 0)
    expense_rows = [
        {"category": r["category"], "total": money(r["t"])}
        for r in expenses.values("category").annotate(t=Sum("amount")).order_by("-t")
    ]

    staff_rows = [
        {"staff": str(r["staff_id"]), "name": r["staff__name"], "sales": money(r["sales"]), "commission": money(r["commission"])}
        for r in lines.filter(staff__isnull=False).values("staff_id", "staff__name")
        .annotate(sales=Sum("line_total"), commission=Sum("commission_amount")).order_by("-sales")
    ]
    service_rows = [
        {"name": r["description"], "count": r["n"], "revenue": money(r["revenue"])}
        for r in lines.filter(kind=LineKind.SERVICE).values("description")
        .annotate(n=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue")[:10]
    ]

    goods_cost = money(lines.aggregate(t=Sum("cost_amount"))["t"] or 0)
    product_rows = [
        {"name": r["description"], "count": r["n"], "revenue": money(r["revenue"])}
        for r in lines.filter(kind=LineKind.PRODUCT).values("description")
        .annotate(n=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue")[:10]
    ]

    salon_keeps = money(takings - commission)
    return {
        "from": start_day.isoformat(),
        "to": end_day.isoformat(),
        "sales": jobs.count(),
        "takings": takings,
        "by_method": by_method,
        "commission": commission,
        "salon_keeps": salon_keeps,
        "cost_of_goods": goods_cost,
        "expenses": expense_total,
        "profit": money(salon_keeps - goods_cost - expense_total),
        "expenses_by_category": expense_rows,
        "staff": staff_rows,
        "top_services": service_rows,
        "top_products": product_rows,
    }


# ─── Staff logins ─────────────────────────────────────────────────────────────

@transaction.atomic
def give_staff_login(*, salon, staff: Staff, email: str, password: str, user) -> Staff:
    """
    Create (or reset) the login a staff member uses to see their own jobs and commission.
    They can see nothing else: not other staff, not takings, not rates.
    """
    from apps.users.models import UserRole

    User = get_user_model()
    if staff.salon_id != salon.pk:
        raise SalonError("That staff member belongs to a different salon.")
    email = (email or "").strip().lower()
    if "@" not in email:
        raise SalonError("Enter a valid email address.")
    try:
        validate_password(password)
    except DjangoValidationError as exc:
        raise SalonError(" ".join(exc.messages))

    if staff.user_id:
        login = staff.user
        if login.email != email and User.objects.filter(email__iexact=email).exclude(pk=login.pk).exists():
            raise SalonError("Another account already uses that email.")
        login.email = email
        login.set_password(password)
        login.is_active = True
        login.save()
        log_activity(salon, user, "staff_login_reset", f"Login reset for {staff.name}")
        return staff

    if User.objects.filter(email__iexact=email).exists():
        raise SalonError("Another account already uses that email.")
    parts = staff.name.split(" ", 1)
    login = User.objects.create_user(
        email=email, password=password, role=UserRole.SALON_STAFF,
        first_name=parts[0], last_name=parts[1] if len(parts) > 1 else "",
    )
    staff.user = login
    staff.save(update_fields=["user", "updated_at"])
    log_activity(salon, user, "staff_login_created", f"Login created for {staff.name}")
    return staff


@transaction.atomic
def create_frontdesk(*, salon, name: str, phone: str, email: str, password: str, user) -> FrontDesk:
    """The owner gives a receptionist her own login. It is limited to the front desk screens."""
    from apps.users.models import UserRole

    User = get_user_model()
    name = (name or "").strip()
    if not name:
        raise SalonError("Enter the receptionist's name.")
    email = (email or "").strip().lower()
    if "@" not in email:
        raise SalonError("Enter a valid email address.")
    try:
        validate_password(password)
    except DjangoValidationError as exc:
        raise SalonError(" ".join(exc.messages))
    if User.objects.filter(email__iexact=email).exists():
        raise SalonError("Another account already uses that email.")
    parts = name.split(" ", 1)
    login = User.objects.create_user(
        email=email, password=password, role=UserRole.SALON_FRONTDESK,
        first_name=parts[0], last_name=parts[1] if len(parts) > 1 else "",
    )
    desk = FrontDesk.objects.create(salon=salon, user=login, name=name, phone=(phone or "").strip())
    log_activity(salon, user, "frontdesk_added", f"Front desk login created for {name}")
    return desk


@transaction.atomic
def reset_frontdesk_login(*, salon, desk: FrontDesk, email: str, password: str, user) -> FrontDesk:
    User = get_user_model()
    if desk.salon_id != salon.pk:
        raise SalonError("That person works at a different shop.")
    email = (email or "").strip().lower()
    if "@" not in email:
        raise SalonError("Enter a valid email address.")
    try:
        validate_password(password)
    except DjangoValidationError as exc:
        raise SalonError(" ".join(exc.messages))
    login = desk.user
    if login is None:
        raise SalonError("This person has no login. Add her again.")
    if login.email != email and User.objects.filter(email__iexact=email).exclude(pk=login.pk).exists():
        raise SalonError("Another account already uses that email.")
    login.email = email
    login.set_password(password)
    login.is_active = True
    login.save()
    desk.is_active = True
    desk.save(update_fields=["is_active", "updated_at"])
    log_activity(salon, user, "frontdesk_login_reset", f"Login reset for {desk.name}")
    return desk


@transaction.atomic
def remove_frontdesk(*, salon, desk: FrontDesk, user) -> None:
    """Switch a receptionist off. She can no longer sign in; the sales she recorded stay."""
    if desk.salon_id != salon.pk:
        raise SalonError("That person works at a different shop.")
    desk.is_active = False
    desk.save(update_fields=["is_active", "updated_at"])
    if desk.user_id:
        desk.user.is_active = False
        desk.user.save(update_fields=["is_active"])
    log_activity(salon, user, "frontdesk_removed", f"Front desk login removed for {desk.name}")


def desk_overview(desk: FrontDesk) -> dict:
    """What a receptionist sees on her home screen: her own sales today, and nothing about commission."""
    today = today_lagos()
    start, end = lagos_day_bounds(today)
    mine = Job.objects.filter(
        salon=desk.salon, recorded_by=desk.user, status=JobStatus.DONE, created_at__gte=start, created_at__lt=end,
    )
    return {
        "name": desk.name,
        "salon": desk.salon.name,
        "cash_allowed": salon_profile(desk.salon).cash_allowed,
        "today": {"sales": mine.count(), "total": money(mine.aggregate(t=Sum("total"))["t"] or 0)},
    }


def staff_dashboard(staff: Staff) -> dict:
    """Everything a staff member may see: their own jobs, commission, and what they are owed."""
    today = today_lagos()
    start, end = lagos_day_bounds(today)
    m_start, _ = lagos_day_bounds(month_start(today))

    mine = JobLine.objects.filter(staff=staff, job__status=JobStatus.DONE)
    today_lines = mine.filter(job__created_at__gte=start, job__created_at__lt=end)
    month_lines = mine.filter(job__created_at__gte=m_start, job__created_at__lt=end)

    def totals(qs):
        agg = qs.aggregate(sales=Sum("line_total"), commission=Sum("commission_amount"), n=Count("id"))
        return {"sales": money(agg["sales"] or 0), "commission": money(agg["commission"] or 0), "lines": agg["n"] or 0}

    recent = [
        {
            "id": str(l.pk), "when": l.job.created_at, "description": l.description, "quantity": l.quantity,
            "line_total": money(l.line_total), "commission_percent": l.commission_percent, "commission_amount": money(l.commission_amount),
        }
        for l in mine.select_related("job").order_by("-job__created_at")[:40]
    ]
    payouts = [
        {"id": str(p.pk), "when": p.created_at, "amount": money(p.amount), "method": p.method, "note": p.note}
        for p in StaffPayout.objects.filter(staff=staff).order_by("-created_at")[:20]
    ]
    return {
        "name": staff.name,
        "salon": staff.salon.name,
        "today": totals(today_lines),
        "this_month": totals(month_lines),
        "balance": staff_balance(staff),
        "recent": recent,
        "payouts": payouts,
    }
