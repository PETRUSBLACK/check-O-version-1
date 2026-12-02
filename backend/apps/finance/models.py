"""
Check-O's money records.

Check-O is the middleman: the shopper pays Check-O once, and Check-O pays each
shop its share. These tables are the books for that.

    FinanceSettings   one row: the default commission and the Paystack fee guide
    VendorFinance     per shop: commission override, monthly fee, bank details
    OrderEarning      one row per paid order: what the shop is owed, and when
    LedgerAdjustment  money taken off a shop's next payout (refund after payout,
                      monthly fee)
    Settlement        one payout batch per shop per night

An order's money moves through three states:

    waiting   the shopper has paid, but the goods have not been collected or
              delivered yet. Check-O is holding the money; it is not yet owed.
    payable   collected or delivered. Check-O now owes the shop.
    settled   included in a nightly Settlement. Whether that settlement has been
              *paid* is recorded on the Settlement itself.

A cancelled or expired order is void: the shopper gets a refund and the shop is
owed nothing.
"""

from decimal import Decimal

from django.db import models

from core.models import UUIDTimeStampedModel


class FinanceSettings(models.Model):
    """A single row of platform-wide money settings, edited in the admin."""

    commission_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("5.00"),
        help_text="Check-O's cut of the goods total, in percent. Delivery fees are never charged commission.",
    )
    minimum_commission = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("100.00"),
        help_text="The least commission taken on one order, so tiny orders do not lose money to payment fees. "
                  "Never more than the goods total.",
    )
    commission_free_days = models.PositiveIntegerField(
        default=30,
        help_text="A newly approved shop pays no commission for this many days. 0 turns the free period off.",
    )
    # A guide for the admin pages only. The real fee is whatever Paystack charges;
    # check their pricing page and keep these in step with it.
    paystack_fee_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("1.50"))
    paystack_fee_flat = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("100.00"))
    paystack_flat_waived_below = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("2500.00"))
    paystack_fee_cap = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("2000.00"))
    owner_alert_email = models.EmailField(
        blank=True,
        help_text="Optional. Also email this address when a shopper pays and when an order is collected or delivered.",
    )

    class Meta:
        verbose_name = "Money settings"
        verbose_name_plural = "Money settings"

    def __str__(self) -> str:
        return "Money settings"

    def save(self, *args, **kwargs):
        self.pk = 1  # there is only ever one
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> "FinanceSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class VendorFinance(UUIDTimeStampedModel):
    business = models.OneToOneField(
        "businesses.Business", on_delete=models.CASCADE, related_name="finance",
    )
    commission_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        help_text="Leave empty to use the default. Set 0 for a shop that should pay no commission.",
    )
    commission_free_until = models.DateTimeField(
        null=True, blank=True,
        help_text="No commission before this moment. Leave empty to use the default free period "
                  "counted from the day the shop was approved.",
    )
    monthly_fee = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00"),
        help_text="Optional flat fee taken from the shop's first payout each month. 0 means none.",
    )
    last_monthly_fee_period = models.CharField(max_length=7, blank=True, editable=False)

    # Where Check-O pays the shop. Only the shop and Check-O's admins see these.
    bank_name = models.CharField(max_length=80, blank=True)
    account_number = models.CharField(max_length=20, blank=True)
    account_name = models.CharField(max_length=120, blank=True)

    class Meta:
        verbose_name = "Shop money settings"
        verbose_name_plural = "Shop money settings"

    def __str__(self) -> str:
        return f"Money settings for {self.business}"

    @property
    def has_bank_details(self) -> bool:
        return bool(self.bank_name and self.account_number and self.account_name)


class EarningState(models.TextChoices):
    WAITING = "waiting", "Waiting for collection or delivery"
    PAYABLE = "payable", "Payable (we owe the shop)"
    SETTLED = "settled", "In a payout batch"
    VOID = "void", "Void (cancelled or refunded)"


class SettlementStatus(models.TextChoices):
    PENDING = "pending", "To be paid"
    PAID = "paid", "Paid"


class Settlement(UUIDTimeStampedModel):
    """One night's payout to one shop."""

    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="settlements")
    settlement_date = models.DateField(help_text="The Lagos date of the midnight run that created it.")
    order_count = models.PositiveIntegerField(default=0)
    gross_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    adjustments_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"),
        help_text="Negative: refunds after payout and monthly fees taken off this payout.",
    )
    net_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"),
        help_text="What to transfer to the shop.",
    )
    status = models.CharField(max_length=10, choices=SettlementStatus.choices, default=SettlementStatus.PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)
    transfer_reference = models.CharField(max_length=120, blank=True, help_text="Your bank transfer reference.")

    # Copied at the time, so a later change of bank never rewrites history.
    bank_name = models.CharField(max_length=80, blank=True)
    account_number = models.CharField(max_length=20, blank=True)
    account_name = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-settlement_date", "business__name"]
        constraints = [
            models.UniqueConstraint(fields=["business", "settlement_date"], name="one_settlement_per_shop_per_day"),
        ]

    def __str__(self) -> str:
        return f"{self.business} · {self.settlement_date} · ₦{self.net_amount}"


class OrderEarning(UUIDTimeStampedModel):
    """What one paid order is worth to its shop."""

    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="earning")
    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="earnings")
    state = models.CharField(max_length=10, choices=EarningState.choices, default=EarningState.WAITING, db_index=True)

    goods_total = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    vendor_amount = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="Goods, minus commission, plus the delivery fee the shop charged. This is what we pay the shop.",
    )
    paystack_fee_estimate = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00"),
        help_text="A guess at Paystack's fee on this order, for your own books.",
    )

    paid_at = models.DateTimeField(null=True, blank=True)
    payable_at = models.DateTimeField(null=True, blank=True)
    settlement = models.ForeignKey(Settlement, on_delete=models.PROTECT, null=True, blank=True, related_name="earnings")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.business} · ₦{self.vendor_amount} · {self.state}"

    @property
    def checko_net(self) -> Decimal:
        """Check-O's commission after Paystack's (estimated) fee."""
        return self.commission_amount - self.paystack_fee_estimate


class LedgerAdjustment(UUIDTimeStampedModel):
    """A deduction from a shop's next payout. Amounts are negative."""

    REASON_REFUND = "refund_after_payout"
    REASON_MONTHLY_FEE = "monthly_fee"
    REASON_OTHER = "other"
    REASONS = [
        (REASON_REFUND, "Refund after the shop was paid"),
        (REASON_MONTHLY_FEE, "Monthly fee"),
        (REASON_OTHER, "Other"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="adjustments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=30, choices=REASONS, default=REASON_OTHER)
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, null=True, blank=True, related_name="adjustments")
    note = models.CharField(max_length=255, blank=True)
    settlement = models.ForeignKey(Settlement, on_delete=models.PROTECT, null=True, blank=True, related_name="adjustments")

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.business} · ₦{self.amount} · {self.reason}"
