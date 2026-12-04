"""
Check-O's money, in the admin.

    Money → Vendor overview     one line per shop: owed, waiting, paid, payment counts
    Money → Payout batches      tonight's payouts. Tick them, mark them paid, export for your bank
    Money → Order earnings      every paid order and what it is worth
    Money → Shop money settings commission override, monthly fee, bank details
    Money → Money settings      the default commission, minimum, free period
"""

import csv
from decimal import Decimal

from django.contrib import admin, messages
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils.html import format_html

from apps.businesses.models import Business
from apps.payments.models import Payment, PaymentStatus

from .models import (
    EarningState,
    FinanceSettings,
    LedgerAdjustment,
    OrderEarning,
    Settlement,
    SettlementStatus,
    VendorFinance,
)
from .services import mark_settlement_paid, money, sync_pending_bank_details, vendor_summary


def naira(value) -> str:
    return f"₦{Decimal(value or 0):,.2f}"


# ─── Settings ─────────────────────────────────────────────────────────────────

@admin.register(FinanceSettings)
class FinanceSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not FinanceSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VendorFinance)
class VendorFinanceAdmin(admin.ModelAdmin):
    list_display = ("business", "commission_percent", "monthly_fee", "bank_name", "account_number", "bank_ok")
    search_fields = ("business__name", "account_name", "account_number")
    raw_id_fields = ("business",)

    @admin.display(boolean=True, description="Bank details set")
    def bank_ok(self, obj):
        return obj.has_bank_details

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        sync_pending_bank_details(obj.business)


# ─── Earnings and adjustments ─────────────────────────────────────────────────

@admin.register(OrderEarning)
class OrderEarningAdmin(admin.ModelAdmin):
    list_display = (
        "order", "business", "state", "goods_amount", "commission", "delivery", "owed_to_shop",
        "paystack_guess", "we_keep", "paid_at", "payable_at",
    )
    list_filter = ("state", "business")
    search_fields = ("order__id", "business__name")
    date_hierarchy = "paid_at"
    list_select_related = ("order", "business")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    @admin.display(description="Goods")
    def goods_amount(self, obj):
        return naira(obj.goods_total)

    @admin.display(description="Our commission")
    def commission(self, obj):
        return naira(obj.commission_amount)

    @admin.display(description="Delivery fee")
    def delivery(self, obj):
        return naira(obj.delivery_fee)

    @admin.display(description="Owed to shop")
    def owed_to_shop(self, obj):
        return naira(obj.vendor_amount)

    @admin.display(description="Paystack fee (guess)")
    def paystack_guess(self, obj):
        return naira(obj.paystack_fee_estimate)

    @admin.display(description="We keep (after Paystack)")
    def we_keep(self, obj):
        return naira(obj.checko_net)


@admin.register(LedgerAdjustment)
class LedgerAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("business", "amount", "reason", "order", "settlement", "created_at")
    list_filter = ("reason",)
    raw_id_fields = ("order", "settlement", "business")


# ─── Payout batches ───────────────────────────────────────────────────────────

class EarningInline(admin.TabularInline):
    model = OrderEarning
    extra = 0
    can_delete = False
    fields = ("order", "vendor_amount", "commission_amount", "delivery_fee", "payable_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Settlement)
class SettlementAdmin(admin.ModelAdmin):
    """
    Each night's payouts. To pay: send the money from your bank, then tick the
    batch, choose "Mark as paid", or open it and type the transfer reference.
    "Export for my bank" gives a spreadsheet of who to pay and how much.
    """

    list_display = (
        "settlement_date", "business", "order_count", "gross", "deductions", "to_transfer",
        "bank", "status", "transfer_reference",
    )
    list_filter = ("status", "settlement_date", "business")
    search_fields = ("business__name", "transfer_reference", "account_number")
    date_hierarchy = "settlement_date"
    inlines = [EarningInline]
    actions = ["mark_paid", "export_for_bank"]
    list_select_related = ("business",)
    readonly_fields = (
        "business", "settlement_date", "order_count", "gross_amount", "adjustments_total",
        "net_amount", "paid_at", "bank_name", "account_number", "account_name",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        # Bring unpaid batches up to date with any bank details added since.
        sync_pending_bank_details()
        return super().changelist_view(request, extra_context)

    @admin.display(description="Gross")
    def gross(self, obj):
        return naira(obj.gross_amount)

    @admin.display(description="Deductions")
    def deductions(self, obj):
        return naira(obj.adjustments_total)

    @admin.display(description="TO TRANSFER")
    def to_transfer(self, obj):
        return format_html("<b>{}</b>", naira(obj.net_amount))

    @admin.display(description="Pay to")
    def bank(self, obj):
        if not (obj.bank_name and obj.account_number):
            return format_html('<span style="color:#b00">Bank details missing</span>')
        return f"{obj.bank_name} · {obj.account_number} · {obj.account_name}"

    def save_model(self, request, obj, form, change):
        was_pending = False
        if change:
            was_pending = Settlement.objects.filter(pk=obj.pk, status=SettlementStatus.PENDING).exists()
        super().save_model(request, obj, form, change)
        if was_pending and obj.status == SettlementStatus.PAID:
            mark_settlement_paid(obj, obj.transfer_reference)

    @admin.action(description="Mark as paid (I have sent the money)")
    def mark_paid(self, request, queryset):
        done = 0
        for settlement in queryset.filter(status=SettlementStatus.PENDING):
            mark_settlement_paid(settlement)
            done += 1
        self.message_user(
            request,
            f"{done} batch(es) marked as paid and the shops told. Add the transfer reference on each if you want it on record.",
            messages.SUCCESS,
        )

    @admin.action(description="Export for my bank (spreadsheet)")
    def export_for_bank(self, request, queryset):
        sync_pending_bank_details()
        queryset = queryset.model.objects.filter(pk__in=queryset.values_list("pk", flat=True))
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="checko-payouts.csv"'
        writer = csv.writer(response)
        writer.writerow(["Shop", "Bank", "Account number", "Account name", "Amount (NGN)", "Narration"])
        for s in queryset.filter(status=SettlementStatus.PENDING):
            writer.writerow([
                s.business.name, s.bank_name, s.account_number, s.account_name,
                s.net_amount, f"Check-O payout {s.settlement_date}",
            ])
        return response


# ─── Vendor overview ──────────────────────────────────────────────────────────

class VendorOverview(Business):
    """The admin's one-line-per-shop view of money. Not a new table."""

    class Meta:
        proxy = True
        verbose_name = "Vendor overview"
        verbose_name_plural = "Vendor overview"


class VendorEarningInline(admin.TabularInline):
    model = OrderEarning
    fk_name = "business"
    extra = 0
    can_delete = False
    fields = ("order", "state", "goods_total", "commission_amount", "delivery_fee", "vendor_amount", "paid_at")
    readonly_fields = fields
    ordering = ("-paid_at",)
    verbose_name_plural = "Orders and what they are worth"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(VendorOverview)
class VendorOverviewAdmin(admin.ModelAdmin):
    list_display = (
        "name", "owner", "waiting", "payable", "to_pay_tonight", "paid_out",
        "payments_ok", "payments_pending", "payments_declined", "bank_ok",
    )
    search_fields = ("name", "owner__email")
    list_per_page = 50
    inlines = [VendorEarningInline]
    fields = ("name", "owner", "status")
    readonly_fields = ("name", "owner", "status")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("owner")

    def _summary(self, obj):
        return vendor_summary(obj)

    @admin.display(description="Waiting (not owed yet)")
    def waiting(self, obj):
        return naira(self._summary(obj)["waiting_for_collection"])

    @admin.display(description="Payable (we owe)")
    def payable(self, obj):
        return naira(self._summary(obj)["ready_to_be_paid"])

    @admin.display(description="In a batch to pay")
    def to_pay_tonight(self, obj):
        return naira(self._summary(obj)["payout_on_its_way"])

    @admin.display(description="Paid out so far")
    def paid_out(self, obj):
        return naira(self._summary(obj)["paid_out_total"])

    def _payments(self, obj, status):
        return (
            Payment.objects.filter(
                Q(order__business=obj) | Q(checkout_group__orders__business=obj), status=status
            ).distinct().count()
        )

    @admin.display(description="Payments successful")
    def payments_ok(self, obj):
        return self._payments(obj, PaymentStatus.SUCCESS)

    @admin.display(description="Payments pending")
    def payments_pending(self, obj):
        return self._payments(obj, PaymentStatus.PENDING)

    @admin.display(description="Payments declined")
    def payments_declined(self, obj):
        return self._payments(obj, PaymentStatus.FAILED)

    @admin.display(boolean=True, description="Bank details set")
    def bank_ok(self, obj):
        profile = VendorFinance.objects.filter(business=obj).first()
        return bool(profile and profile.has_bank_details)
