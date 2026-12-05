"""Salon business rules. Views stay thin; everything that matters is here."""
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    Job, JobLine, JobPayment, JobStatus, LineKind, PaymentMethod, SalonProfile, Service, Staff, StaffCommission,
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
               or {"product": "Hair cream", "unit_price": 3500, "quantity": 1, "staff": optional}]
    payments: [{"method": "cash", "amount": 10000, "reference": ""}]

    The payments must add up to exactly the total, so nothing is left unaccounted for.
    """
    if not lines:
        raise SalonError("Add at least one service or product.")
    if not payments:
        raise SalonError("Say how the customer paid.")

    profile = salon_profile(salon)
    built, total = [], Decimal("0.00")

    for raw in lines:
        qty = int(raw.get("quantity") or 1)
        if qty < 1:
            raise SalonError("Quantity must be at least 1.")
        staff = raw.get("staff")
        if staff is not None and staff.salon_id != salon.pk:
            raise SalonError("That staff member belongs to a different salon.")
        if staff is not None and not staff.is_active:
            raise SalonError(f"{staff.name} is no longer active.")

        service = raw.get("service")
        if service is not None:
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
