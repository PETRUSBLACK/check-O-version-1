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
