"""
Platform admin view of the salon module.

Read-only on purpose: a salon's takings and staff pay belong to the salon. Support
staff can look when helping an owner, but jobs cannot be edited or deleted here.
"""
from django.contrib import admin

from .models import Job, JobLine, JobPayment, SalonProfile, Service, Staff, StaffCommission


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
    readonly_fields = ("kind", "description", "staff", "unit_price", "quantity", "line_total", "commission_percent", "commission_amount")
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
