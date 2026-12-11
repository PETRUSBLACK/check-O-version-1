from rest_framework import serializers

from .models import Job, JobLine, JobPayment, SalonProfile, Service, Staff


class ProfileSerializer(serializers.ModelSerializer):
    account_number = serializers.RegexField(
        r"^\d{10}$", required=False, allow_blank=True,
        error_messages={"invalid": "A Nigerian account number has 10 digits."},
    )

    class Meta:
        model = SalonProfile
        fields = ("cash_allowed", "bank_name", "account_number", "account_name")


class StaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = Staff
        fields = ("id", "name", "phone", "role", "is_active", "product_commission_percent")
        read_only_fields = ("id",)


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ("id", "name", "price", "duration_minutes", "is_active")
        read_only_fields = ("id",)

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("A price cannot be negative.")
        return value


class RateSerializer(serializers.Serializer):
    service = serializers.UUIDField()
    percent = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)


class CommissionsSerializer(serializers.Serializer):
    default_percent = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)
    services = RateSerializer(many=True, required=False)


class LineInSerializer(serializers.Serializer):
    service = serializers.UUIDField(required=False)
    product = serializers.CharField(required=False, max_length=160)
    catalog_product = serializers.UUIDField(required=False)
    staff = serializers.UUIDField(required=False)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    quantity = serializers.IntegerField(required=False, min_value=1, default=1)


class PaymentInSerializer(serializers.Serializer):
    method = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)


class JobInSerializer(serializers.Serializer):
    customer_name = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    customer_phone = serializers.CharField(required=False, allow_blank=True, max_length=30, default="")
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")
    lines = LineInSerializer(many=True)
    payments = PaymentInSerializer(many=True)


class LineOutSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.name", default=None)

    class Meta:
        model = JobLine
        fields = (
            "id", "kind", "description", "staff", "staff_name", "unit_price", "quantity", "line_total",
            "commission_percent", "commission_amount",
        )


class PaymentOutSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobPayment
        fields = ("method", "amount", "reference")


class JobOutSerializer(serializers.ModelSerializer):
    lines = LineOutSerializer(many=True)
    payments = PaymentOutSerializer(many=True)

    class Meta:
        model = Job
        fields = (
            "id", "created_at", "customer_name", "customer_phone", "note", "total", "status",
            "void_reason", "voided_at", "lines", "payments",
        )


# ─── Phase 2 and 3 ────────────────────────────────────────────────────────────

from .models import ActivityEntry, DailyClose, Expense, StaffPayout  # noqa: E402


class ExpenseInSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    category = serializers.CharField()
    description = serializers.CharField(required=False, allow_blank=True, max_length=160, default="")
    method = serializers.CharField(required=False, default="cash")
    spent_on = serializers.DateField(required=False)


class ExpenseOutSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = ("id", "spent_on", "category", "description", "amount", "method", "status", "void_reason")


class PayStaffSerializer(serializers.Serializer):
    staff = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    method = serializers.CharField(required=False, default="cash")
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


class PayoutOutSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.name")

    class Meta:
        model = StaffPayout
        fields = ("id", "created_at", "staff", "staff_name", "amount", "method", "note")


class CloseInSerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    counted_cash = serializers.DecimalField(max_digits=12, decimal_places=2)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


class CloseOutSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyClose
        fields = ("id", "day", "expected_cash", "counted_cash", "difference", "note")


class ActivitySerializer(serializers.ModelSerializer):
    who = serializers.SerializerMethodField()

    class Meta:
        model = ActivityEntry
        fields = ("id", "created_at", "action", "detail", "who")

    def get_who(self, obj):
        if not obj.user:
            return ""
        full = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return full or obj.user.email


class LoginInSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, write_only=True)


class RestockSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")


class CountSerializer(serializers.Serializer):
    counted = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")


class StockLimitsSerializer(serializers.Serializer):
    low_stock_threshold = serializers.IntegerField(min_value=0, required=False)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)


class StaffSellSerializer(serializers.Serializer):
    """A staff member's sale: catalogue items only, at the catalogue price."""

    class SellLine(serializers.Serializer):
        catalog_product = serializers.UUIDField()
        quantity = serializers.IntegerField(min_value=1, default=1)

    customer_name = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    customer_phone = serializers.CharField(required=False, allow_blank=True, max_length=30, default="")
    lines = SellLine(many=True)
    payments = PaymentInSerializer(many=True)


class FrontDeskCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=30, default="")
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, max_length=128, write_only=True)


class FrontDeskLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, max_length=128, write_only=True)


class FrontDeskOutSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    phone = serializers.CharField()
    is_active = serializers.BooleanField()
    email = serializers.SerializerMethodField()

    def get_email(self, obj):
        return obj.user.email if obj.user_id else ""


class DeskSellSerializer(serializers.Serializer):
    """A receptionist's sale. There is no price field: she can only sell at the listed price."""

    class DeskLine(serializers.Serializer):
        service = serializers.UUIDField(required=False)
        catalog_product = serializers.UUIDField(required=False)
        staff = serializers.UUIDField(required=False)
        quantity = serializers.IntegerField(min_value=1, default=1)

    customer_name = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    customer_phone = serializers.CharField(required=False, allow_blank=True, max_length=30, default="")
    lines = DeskLine(many=True)
    payments = PaymentInSerializer(many=True)


class DeskLineOutSerializer(serializers.ModelSerializer):
    """A sale line as the front desk sees it: no commission."""

    staff_name = serializers.CharField(source="staff.name", default=None)

    class Meta:
        model = JobLine
        fields = ("id", "kind", "description", "staff_name", "unit_price", "quantity", "line_total")


class DeskJobOutSerializer(serializers.ModelSerializer):
    lines = DeskLineOutSerializer(many=True)
    payments = PaymentOutSerializer(many=True)

    class Meta:
        model = Job
        fields = ("id", "created_at", "customer_name", "total", "status", "lines", "payments")
