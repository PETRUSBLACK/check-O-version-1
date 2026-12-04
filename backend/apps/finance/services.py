"""
The rules for Check-O's money. Views and the admin only call these.

Everything that moves money is safe to run twice: the nightly settlement,
the hooks on order changes and the backfill each check what has already been
done before doing it.
"""

import logging
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    EarningState,
    FinanceSettings,
    LedgerAdjustment,
    OrderEarning,
    Settlement,
    SettlementStatus,
    VendorFinance,
)

logger = logging.getLogger(__name__)

LAGOS = dt_timezone(timedelta(hours=1))  # West Africa Time, no daylight saving
CENT = Decimal("0.01")

# Orders in these states have been paid for and are not finished yet.
_IN_PROGRESS = ("paid", "processing", "packaging", "shipped", "ready_for_pickup")
_FINISHED = ("delivered", "collected")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def lagos_today(now=None) -> date:
    return (now or timezone.now()).astimezone(LAGOS).date()


def vendor_finance(business) -> VendorFinance:
    obj, _ = VendorFinance.objects.get_or_create(business=business)
    return obj


# ─── Commission ───────────────────────────────────────────────────────────────

def commission_free_until(business, profile=None, conf=None):
    profile = profile or vendor_finance(business)
    conf = conf or FinanceSettings.load()
    if profile.commission_free_until:
        return profile.commission_free_until
    if conf.commission_free_days and business.verified_at:
        return business.verified_at + timedelta(days=conf.commission_free_days)
    return None


def commission_for(business, goods_total, when=None):
    """
    (percent, amount) of commission on `goods_total`.

    Zero during the shop's free period, and for a shop whose own rate is 0.
    Otherwise the percentage, but never less than the minimum commission (and
    never more than the goods themselves).
    """
    when = when or timezone.now()
    conf = FinanceSettings.load()
    profile = vendor_finance(business)
    goods_total = money(goods_total)

    free_until = commission_free_until(business, profile, conf)
    if free_until and when < free_until:
        return Decimal("0.00"), Decimal("0.00")

    percent = profile.commission_percent if profile.commission_percent is not None else conf.commission_percent
    if percent <= 0:
        return Decimal("0.00"), Decimal("0.00")

    amount = money(goods_total * percent / Decimal("100"))
    amount = max(amount, min(conf.minimum_commission, goods_total))
    return money(percent), money(amount)


def estimate_paystack_fee(total) -> Decimal:
    """A guide, from the rates in the money settings. Not what Paystack actually charged."""
    conf = FinanceSettings.load()
    total = money(total)
    fee = total * conf.paystack_fee_percent / Decimal("100")
    if total >= conf.paystack_flat_waived_below:
        fee += conf.paystack_fee_flat
    return money(min(fee, conf.paystack_fee_cap))


# ─── Alerts to the owner ──────────────────────────────────────────────────────

def _alert_owner(title: str, body: str, event_type: str, payload: dict) -> None:
    """Tell Check-O's staff, in the app's bell and optionally by email. Never raises."""
    try:
        from apps.notifications.services.notification_service import notify
        from apps.users.models import User

        # A savepoint, so a failed alert cannot spoil the money change it is about.
        with transaction.atomic():
            for staff in User.objects.filter(is_staff=True, is_active=True):
                notify(user=staff, title=title, body=body, event_type=event_type, payload=payload)
    except Exception:  # noqa: BLE001
        logger.exception("owner_alert_failed title=%s", title)

    try:
        address = FinanceSettings.load().owner_alert_email
        if address:
            from django.core.mail import send_mail

            send_mail(title, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), [address], fail_silently=True)
    except Exception:  # noqa: BLE001
        logger.exception("owner_alert_email_failed title=%s", title)


# ─── Order hooks ──────────────────────────────────────────────────────────────

def _build_earning(order, state, announce=True):
    business = order.business
    goods = money(order.total - order.delivery_fee)
    delivery = money(order.delivery_fee)
    paid_at = order.paid_at or timezone.now()
    percent, commission = commission_for(business, goods, when=paid_at)
    earning = OrderEarning.objects.create(
        order=order,
        business=business,
        state=state,
        goods_total=goods,
        delivery_fee=delivery,
        commission_percent=percent,
        commission_amount=commission,
        vendor_amount=money(goods - commission + delivery),
        paystack_fee_estimate=estimate_paystack_fee(order.total),
        paid_at=paid_at,
        payable_at=timezone.now() if state == EarningState.PAYABLE else None,
    )
    if announce:
        _alert_owner(
            title="Payment received",
            body=f"{business.name}: order of ₦{order.total:,.2f} has been paid.",
            event_type="finance.payment_received",
            payload={"order_id": str(order.pk), "business_id": str(business.pk)},
        )
    return earning


def record_paid(order) -> OrderEarning | None:
    """An order has just been paid. Start its earning, waiting for collection or delivery."""
    if not order.business_id:
        return None
    existing = OrderEarning.objects.filter(order=order).first()
    if existing:
        return existing
    return _build_earning(order, EarningState.WAITING)


@transaction.atomic
def mark_payable(order) -> OrderEarning | None:
    """The order was collected or delivered. Check-O now owes the shop."""
    if not order.business_id:
        return None
    earning = OrderEarning.objects.select_for_update(of=("self",)).filter(order=order).first()
    if earning is None:
        earning = _build_earning(order, EarningState.PAYABLE, announce=False)
    elif earning.state == EarningState.WAITING:
        earning.state = EarningState.PAYABLE
        earning.payable_at = timezone.now()
        earning.save(update_fields=["state", "payable_at", "updated_at"])
    else:
        return earning
    verb = "collected" if order.fulfilment_type == "pickup" else "delivered"
    _alert_owner(
        title=f"Order {verb}",
        body=f"{order.business.name}: ₦{earning.vendor_amount:,.2f} is now payable to the shop.",
        event_type="finance.order_completed",
        payload={"order_id": str(order.pk), "business_id": str(order.business_id)},
    )
    return earning


@transaction.atomic
def void_earning(order) -> None:
    """The order was cancelled or expired, and the shopper is being refunded."""
    earning = OrderEarning.objects.select_for_update(of=("self",)).filter(order=order).first()
    if earning is None:
        return
    if earning.state in (EarningState.WAITING, EarningState.PAYABLE):
        earning.state = EarningState.VOID
        earning.save(update_fields=["state", "updated_at"])
        return
    if earning.state == EarningState.SETTLED:
        # The shop was already put in a payout batch. Take the money back from the next one.
        LedgerAdjustment.objects.get_or_create(
            business=earning.business,
            order=order,
            reason=LedgerAdjustment.REASON_REFUND,
            defaults={
                "amount": -earning.vendor_amount,
                "note": "Order refunded after the shop was included in a payout.",
            },
        )


# ─── The nightly settlement ───────────────────────────────────────────────────

def backfill_earnings() -> int:
    """
    Make sure every paid order has an earning, and every finished one is payable.

    The hooks on order changes do this as it happens. This catches anything they
    missed, and orders that were paid before this feature existed. It sends no
    alerts, because none of it is news.
    """
    from apps.orders.models import Order

    created = 0
    missing = Order.objects.filter(
        earning__isnull=True, business__isnull=False, status__in=_IN_PROGRESS + _FINISHED,
    ).select_related("business")
    for order in missing:
        state = EarningState.PAYABLE if order.status in _FINISHED else EarningState.WAITING
        with transaction.atomic():
            _build_earning(order, state, announce=False)
        created += 1

    stuck = OrderEarning.objects.filter(
        state=EarningState.WAITING, order__status__in=_FINISHED,
    )
    for earning in stuck:
        earning.state = EarningState.PAYABLE
        earning.payable_at = timezone.now()
        earning.save(update_fields=["state", "payable_at", "updated_at"])
        created += 1
    return created


def _charge_monthly_fees(now) -> None:
    period = now.astimezone(LAGOS).strftime("%Y-%m")
    for profile in VendorFinance.objects.filter(monthly_fee__gt=0).exclude(last_monthly_fee_period=period):
        with transaction.atomic():
            fresh = VendorFinance.objects.select_for_update().get(pk=profile.pk)
            if fresh.last_monthly_fee_period == period:
                continue
            LedgerAdjustment.objects.create(
                business=fresh.business,
                amount=-money(fresh.monthly_fee),
                reason=LedgerAdjustment.REASON_MONTHLY_FEE,
                note=f"Monthly fee for {period}",
            )
            fresh.last_monthly_fee_period = period
            fresh.save(update_fields=["last_monthly_fee_period", "updated_at"])


def _settle_business(business, today) -> Settlement | None:
    """One shop's payout for `today`. Returns None if there is nothing to pay or it already ran."""
    if Settlement.objects.filter(business=business, settlement_date=today).exists():
        return None  # this night's run already happened for this shop

    earnings = list(
        OrderEarning.objects.select_for_update(of=("self",)).filter(
            business=business, state=EarningState.PAYABLE, settlement__isnull=True,
        )
    )
    if not earnings:
        return None

    gross = money(sum((e.vendor_amount for e in earnings), Decimal("0")))
    remaining = gross
    applied = Decimal("0")

    adjustments = list(
        LedgerAdjustment.objects.select_for_update(of=("self",)).filter(
            business=business, settlement__isnull=True,
        ).order_by("created_at")
    )

    profile = vendor_finance(business)
    settlement = Settlement.objects.create(
        business=business,
        settlement_date=today,
        order_count=len(earnings),
        gross_amount=gross,
        bank_name=profile.bank_name,
        account_number=profile.account_number,
        account_name=profile.account_name,
    )

    for adj in adjustments:
        owed = -adj.amount  # positive number of naira to take back
        if owed <= 0:
            continue
        take = min(remaining, owed)
        if take <= 0:
            break  # nothing left to deduct from; the rest carries to the next payout
        if take < owed:
            # Only part fits. Settle that part, and carry the rest forward as a new adjustment.
            LedgerAdjustment.objects.create(
                business=business, amount=-(owed - take), reason=adj.reason, order=adj.order,
                note=(adj.note + " (carried forward)").strip(),
            )
            adj.amount = -take
        adj.settlement = settlement
        adj.save(update_fields=["amount", "settlement", "updated_at"])
        remaining -= take
        applied += take

    for earning in earnings:
        earning.state = EarningState.SETTLED
        earning.settlement = settlement
        earning.save(update_fields=["state", "settlement", "updated_at"])

    settlement.adjustments_total = -money(applied)
    settlement.net_amount = money(remaining)
    settlement.save(update_fields=["adjustments_total", "net_amount", "updated_at"])
    return settlement


def run_nightly_settlement(now=None) -> dict:
    """
    The midnight run: gather what each shop is owed into one payout batch.

    Only payable orders (collected or delivered) are included. Orders still
    waiting stay waiting. Safe to run twice in a night: a shop that already has
    tonight's settlement is skipped.
    """
    from apps.businesses.models import Business

    now = now or timezone.now()
    today = lagos_today(now)
    backfilled = backfill_earnings()
    _charge_monthly_fees(now)

    made = []
    business_ids = (
        OrderEarning.objects.filter(state=EarningState.PAYABLE, settlement__isnull=True)
        .values_list("business_id", flat=True).distinct()
    )
    for business in Business.objects.filter(pk__in=list(business_ids)):
        try:
            with transaction.atomic():
                settlement = _settle_business(business, today)
        except Exception:  # noqa: BLE001 — one shop's problem must not stop the others being paid
            logger.exception("settlement_failed business=%s", business.pk)
            continue
        if settlement:
            made.append(settlement)

    total = money(sum((s.net_amount for s in made), Decimal("0")))
    logger.info("task_nightly_settlement batches=%d total=%s backfilled=%d", len(made), total, backfilled)
    if made:
        _alert_owner(
            title="Midnight settlement ready",
            body=f"{len(made)} shop(s) to pay tonight, ₦{total:,.2f} in total. Open Money → Payout batches.",
            event_type="finance.settlement_ready",
            payload={"date": str(today), "batches": len(made)},
        )
    return {"batches": len(made), "total": str(total), "backfilled": backfilled}


def sync_pending_bank_details(business=None) -> int:
    """
    A batch copies the shop's bank details when it is made. If the shop adds or
    corrects them afterwards, batches still waiting to be paid are brought up to
    date, so the admin never has to pay a batch with a blank account. Paid
    batches are never touched: they stay as they were when the money was sent.
    Returns how many batches changed.
    """
    from .models import Settlement, SettlementStatus
    pending = Settlement.objects.filter(status=SettlementStatus.PENDING).select_related("business")
    if business is not None:
        pending = pending.filter(business=business)
    changed = 0
    for batch in pending:
        profile = VendorFinance.objects.filter(business_id=batch.business_id).first()
        if not (profile and profile.has_bank_details):
            continue
        wanted = (profile.bank_name, profile.account_number, profile.account_name)
        if (batch.bank_name, batch.account_number, batch.account_name) != wanted:
            batch.bank_name, batch.account_number, batch.account_name = wanted
            batch.save(update_fields=["bank_name", "account_number", "account_name", "updated_at"])
            changed += 1
    return changed


def mark_settlement_paid(settlement, reference: str = "") -> Settlement:
    """You have transferred the money. Record it, and tell the shop."""
    with transaction.atomic():
        fresh = Settlement.objects.select_for_update().get(pk=settlement.pk)
        if fresh.status == SettlementStatus.PAID:
            return fresh
        fresh.status = SettlementStatus.PAID
        fresh.paid_at = timezone.now()
        if reference:
            fresh.transfer_reference = reference
        fresh.save(update_fields=["status", "paid_at", "transfer_reference", "updated_at"])
    try:
        from apps.notifications.services.notification_service import notify

        notify(
            user=fresh.business.owner,
            title="Payment sent to you",
            body=f"₦{fresh.net_amount:,.2f} for {fresh.order_count} order(s) has been paid to your bank account.",
            event_type="finance.payout_paid",
            payload={"settlement_id": str(fresh.pk)},
        )
    except Exception:  # noqa: BLE001
        logger.exception("payout_notify_failed settlement=%s", fresh.pk)
    return fresh


# ─── What a shop sees ─────────────────────────────────────────────────────────

def vendor_summary(business) -> dict:
    zero = Decimal("0.00")

    def total(**filters):
        return money(OrderEarning.objects.filter(business=business, **filters).aggregate(s=Sum("vendor_amount"))["s"] or zero)

    ready = total(state=EarningState.PAYABLE)
    waiting = total(state=EarningState.WAITING)
    in_batch = money(
        Settlement.objects.filter(business=business, status=SettlementStatus.PENDING).aggregate(s=Sum("net_amount"))["s"] or zero
    )
    paid_out = money(
        Settlement.objects.filter(business=business, status=SettlementStatus.PAID).aggregate(s=Sum("net_amount"))["s"] or zero
    )
    pending_deductions = money(
        -(LedgerAdjustment.objects.filter(business=business, settlement__isnull=True).aggregate(s=Sum("amount"))["s"] or zero)
    )
    return {
        "ready_to_be_paid": ready,
        "waiting_for_collection": waiting,
        "payout_on_its_way": in_batch,
        "paid_out_total": paid_out,
        "pending_deductions": pending_deductions,
    }


def next_payout_at(now=None) -> datetime:
    """The coming midnight, Lagos time."""
    moment = (now or timezone.now()).astimezone(LAGOS)
    return (moment + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
