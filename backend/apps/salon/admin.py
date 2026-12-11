"""
Platform admin view of the salon module.

Read-only on purpose: a salon's takings and staff pay belong to the salon. Support
staff can look when helping an owner, but jobs cannot be edited or deleted here.
"""
from django.contrib import admin

from .models import FrontDesk, Job, JobLine, JobPayment, SalonProfile, Service, Staff, StaffCommission


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class LineInline(admin.TabularInline):
    model = JobLine
    extra = 0
    can_delete = False
    readonly_fields = ("kind", "description", "catalog_product", "staff", "unit_price", "quantity", "line_total", "commission_percent", "commission_amount", "cost_amount")
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


class PaymentInline(admin.TabularInline):
    model = JobPayment
    extra = 0
    can_delete = False
    readonly_fields = ("method", "amount", "reference")
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Job)
class JobAdmin(ReadOnly):
    list_display = ("created_at", "salon", "total", "status", "customer_name")
    list_filter = ("status", "salon")
    inlines = [LineInline, PaymentInline]


@admin.register(SalonProfile)
class SalonProfileAdmin(ReadOnly):
    list_display = ("business", "cash_allowed", "bank_name", "account_number")


@admin.register(Staff)
class StaffAdmin(ReadOnly):
    list_display = ("name", "salon", "role", "is_active")


@admin.register(Service)
class ServiceAdmin(ReadOnly):
    list_display = ("name", "salon", "price", "duration_minutes", "is_active")


@admin.register(StaffCommission)
class StaffCommissionAdmin(ReadOnly):
    list_display = ("staff", "service", "percent")


from .models import ActivityEntry, DailyClose, Expense, StaffPayout  # noqa: E402


@admin.register(Expense)
class ExpenseAdmin(ReadOnly):
    list_display = ("spent_on", "salon", "category", "amount", "method", "status")
    list_filter = ("status", "category", "salon")


@admin.register(StaffPayout)
class StaffPayoutAdmin(ReadOnly):
    list_display = ("created_at", "salon", "staff", "amount", "method")
    list_filter = ("salon",)


@admin.register(DailyClose)
class DailyCloseAdmin(ReadOnly):
    list_display = ("day", "salon", "expected_cash", "counted_cash", "difference")
    list_filter = ("salon",)


@admin.register(ActivityEntry)
class ActivityEntryAdmin(ReadOnly):
    list_display = ("created_at", "salon", "user", "action", "detail")
    list_filter = ("action", "salon")


@admin.register(FrontDesk)
class FrontDeskAdmin(ReadOnly):
    list_display = ("name", "salon", "is_active")
