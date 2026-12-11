"""
Salon tool: staff, services, commission rates and the till.

Deliberately separate from orders, payments and finance. Nothing here touches the
marketplace's money. A salon's takings are the salon's own; Check-O only keeps the
records.

Money rules worth knowing:
  * Commission is worked out on the SERVICE price only. Products sold at the till
    earn no commission unless the staff member has a product rate set.
  * The commission percentage and amount are copied onto each job line when the job
    is recorded. Changing a staff member's rate later never rewrites old jobs.
  * A job is never deleted. It can be voided with a reason, and stays on record.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models

from core.base_models import UUIDTimeStampedModel


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Cash"
    TRANSFER = "transfer", "Bank transfer"
    CARD = "card", "Card / POS"


class LineKind(models.TextChoices):
    SERVICE = "service", "Service"
    PRODUCT = "product", "Product"


class JobStatus(models.TextChoices):
    DONE = "done", "Recorded"
    VOID = "void", "Voided"


class SalonProfile(UUIDTimeStampedModel):
    """Per-salon settings. Created the first time the owner opens the salon tool."""

    business = models.OneToOneField("businesses.Business", on_delete=models.CASCADE, related_name="salon_profile")
    cash_allowed = models.BooleanField(
        default=True,
        help_text="Turn off to make the till accept only transfer and card.",
    )
    # Shown at the till so a customer can pay straight into the salon's own account.
    bank_name = models.CharField(max_length=80, blank=True)
    account_number = models.CharField(max_length=10, blank=True)
    account_name = models.CharField(max_length=120, blank=True)

    def __str__(self):
        return f"Salon settings · {self.business}"


class Staff(UUIDTimeStampedModel):
    salon = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="salon_staff")
    # Filled in when the staff member is given their own login (they then see only their own jobs).
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="salon_staff_profile",
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=60, blank=True, help_text="For example Stylist, Barber, Braider.")
    is_active = models.BooleanField(default=True)
    # Commission on products this person sells. 0 unless the owner chooses otherwise.
    product_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "Staff"

    def __str__(self):
        return self.name


class FrontDesk(UUIDTimeStampedModel):
    """
    A receptionist. She can ring up sales and choose who did the work, and nothing else:
    she cannot see commission or takings, change a price, or edit or void anything.
    """

    salon = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="salon_frontdesk")
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="salon_frontdesk_profile",
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "Front desk login"

    def __str__(self):
        return self.name


class Service(UUIDTimeStampedModel):
    salon = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="salon_services")
    name = models.CharField(max_length=120)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    duration_minutes = models.PositiveIntegerField(default=60)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return f"{self.name} · ₦{self.price}"


class StaffCommission(UUIDTimeStampedModel):
    """
    One commission rate. With a service it applies to that service only; with no
    service it is the staff member's default for every other service.
    """

    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="commissions")
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.CASCADE, related_name="commissions")
    percent = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["staff", "service"], name="one_rate_per_staff_and_service"),
            models.UniqueConstraint(
                fields=["staff"], condition=models.Q(service__isnull=True), name="one_default_rate_per_staff",
            ),
        ]

    def __str__(self):
        return f"{self.staff} · {self.service or 'default'} · {self.percent}%"


class Job(UUIDTimeStampedModel):
    """One customer's visit, recorded at the till."""

    salon = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="salon_jobs")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    customer_name = models.CharField(max_length=120, blank=True)
    customer_phone = models.CharField(max_length=30, blank=True)
    note = models.CharField(max_length=255, blank=True)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=10, choices=JobStatus.choices, default=JobStatus.DONE, db_index=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["salon", "created_at"])]

    def __str__(self):
        return f"Job {str(self.pk)[:8]} · ₦{self.total}"


class JobLine(UUIDTimeStampedModel):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=10, choices=LineKind.choices)
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    # A product from the shop's own catalogue, so the sale takes it off the same stock the
    # online shop uses. Empty for services and for free-text product lines.
    catalog_product = models.ForeignKey(
        "products.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    staff = models.ForeignKey(Staff, null=True, blank=True, on_delete=models.PROTECT, related_name="job_lines")
    description = models.CharField(max_length=160)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    # Copied at the time of the job, so later rate changes never rewrite history.
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    # What the goods cost the shop (cost price x quantity), copied at the time of the sale so
    # the profit report stays right even if the cost price is changed later.
    cost_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    # Set once the units of a voided sale have gone back on the shelf, so they return only once.
    restocked = models.BooleanField(default=False)

    class Meta:
        ordering = ("created_at",)


class JobPayment(UUIDTimeStampedModel):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=10, choices=PaymentMethod.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=120, blank=True, help_text="Transfer or POS reference, if any.")

    class Meta:
        ordering = ("created_at",)


class ExpenseCategory(models.TextChoices):
    RENT = "rent", "Rent"
    STOCK = "stock", "Stock and products"
    SUPPLIES = "supplies", "Supplies"
    POWER = "power", "Power and fuel"
    TRANSPORT = "transport", "Transport"
    OTHER = "other", "Other"


class Expense(UUIDTimeStampedModel):
    """Money the salon spent. Like sales, an expense is voided, never deleted."""

    salon = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="salon_expenses")
    spent_on = models.DateField(db_index=True)
    category = models.CharField(max_length=12, choices=ExpenseCategory.choices, default=ExpenseCategory.OTHER)
    description = models.CharField(max_length=160, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=JobStatus.choices, default=JobStatus.DONE, db_index=True)
    void_reason = models.CharField(max_length=255, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-spent_on", "-created_at")


class StaffPayout(UUIDTimeStampedModel):
    """Commission actually paid to a staff member. Owed = earned minus what is here."""

    salon = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="salon_payouts")
    staff = models.ForeignKey(Staff, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    note = models.CharField(max_length=255, blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)


class DailyClose(UUIDTimeStampedModel):
    """End of day: the cash the till expected against the cash actually counted."""

    salon = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="salon_closes")
    day = models.DateField()
    expected_cash = models.DecimalField(max_digits=12, decimal_places=2)
    counted_cash = models.DecimalField(max_digits=12, decimal_places=2)
    difference = models.DecimalField(max_digits=12, decimal_places=2, help_text="Counted minus expected. Negative means cash is missing.")
    note = models.CharField(max_length=255, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-day",)
        constraints = [models.UniqueConstraint(fields=["salon", "day"], name="one_close_per_salon_per_day")]


class ActivityEntry(UUIDTimeStampedModel):
    """A trail of what changed and who changed it. Entries are never edited or removed."""

    salon = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="salon_activity")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40, db_index=True)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name_plural = "Activity"
