"""
Salon API, for the salon's owner only.

Not even a platform admin can read a salon's takings through this API: a salon's
staff pay and takings are private to that salon.
"""
from datetime import date

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.businesses.models import Business
from apps.products.models import Product
from core.permissions import IsVendorOrAdmin

from rest_framework.permissions import BasePermission

from .models import ActivityEntry, DailyClose, Expense, FrontDesk, Job, Service, Staff, StaffCommission, StaffPayout
from .serializers import (
    ActivitySerializer, CloseInSerializer, CloseOutSerializer, CommissionsSerializer, ExpenseInSerializer,
    ExpenseOutSerializer, JobInSerializer, JobOutSerializer, LoginInSerializer, PayoutOutSerializer,
    PayStaffSerializer, ProfileSerializer, ServiceSerializer, StaffSerializer, CountSerializer, RestockSerializer,
    StaffSellSerializer, StockLimitsSerializer, DeskJobOutSerializer, DeskSellSerializer, FrontDeskCreateSerializer,
    FrontDeskLoginSerializer, FrontDeskOutSerializer,
)
from .services import (
    SalonError, add_expense, close_day, close_preview, count_stock, day_summary, give_staff_login, lagos_day_bounds,
    log_activity, low_stock_count, pay_staff, record_job, report, restock, salon_profile, set_stock_limits,
    staff_dashboard, staff_overview, stock_list, stock_row, today_lagos, void_expense, void_job, create_frontdesk,
    desk_overview, remove_frontdesk, reset_frontdesk_login,
)


def _salon_for(request):
    """The salon the signed-in owner runs. If they own several, ?business=<id> picks one."""
    shops = Business.objects.filter(owner=request.user)
    wanted = request.query_params.get("business") or (request.data.get("business") if hasattr(request.data, "get") else None)
    if wanted:
        shops = shops.filter(pk=wanted)
    return shops.order_by("created_at").first()


class SalonView(APIView):
    permission_classes = [IsAuthenticated, IsVendorOrAdmin]

    def dispatch(self, request, *args, **kwargs):
        self._no_salon = Response({"detail": "You have no shop yet."}, status=status.HTTP_404_NOT_FOUND)
        return super().dispatch(request, *args, **kwargs)

    def salon(self, request):
        return _salon_for(request)


def _day(request):
    raw = request.query_params.get("date")
    if not raw:
        return today_lagos()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise SalonError("Dates look like 2026-12-04.")


class ProfileView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        return Response(ProfileSerializer(salon_profile(salon)).data)

    def patch(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        profile = salon_profile(salon)
        before = (profile.cash_allowed, profile.bank_name, profile.account_number, profile.account_name)
        ser = ProfileSerializer(profile, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        after = (profile.cash_allowed, profile.bank_name, profile.account_number, profile.account_name)
        if before[0] != after[0]:
            log_activity(salon, request.user, "cash_setting", f"Cash at the till turned {'on' if after[0] else 'off'}")
        if before[1:] != after[1:]:
            log_activity(salon, request.user, "till_account_changed", "The account shown at the till was changed")
        return Response(ser.data)


class StaffListView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        rows = Staff.objects.filter(salon=salon)
        if request.query_params.get("all") != "1":
            rows = rows.filter(is_active=True)
        return Response(StaffSerializer(rows, many=True).data)

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = StaffSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(salon=salon)
        log_activity(salon, request.user, "staff_added", f"Added {ser.data['name']}")
        return Response(ser.data, status=status.HTTP_201_CREATED)


class StaffDetailView(SalonView):
    def _get(self, request, pk):
        salon = self.salon(request)
        return get_object_or_404(Staff, pk=pk, salon=salon) if salon else None

    def patch(self, request, pk):
        staff = self._get(request, pk)
        if not staff:
            return self._no_salon
        ser = StaffSerializer(staff, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        """Staff are never erased, because their old jobs must keep their name. They are switched off."""
        staff = self._get(request, pk)
        if not staff:
            return self._no_salon
        staff.is_active = False
        staff.save(update_fields=["is_active", "updated_at"])
        if staff.user_id:  # a removed person can no longer sign in
            staff.user.is_active = False
            staff.user.save(update_fields=["is_active"])
        log_activity(staff.salon, request.user, "staff_removed", f"Removed {staff.name}")
        return Response(status=status.HTTP_204_NO_CONTENT)


class StaffCommissionView(SalonView):
    def _shape(self, staff):
        rates = list(StaffCommission.objects.filter(staff=staff).select_related("service"))
        default = next((r.percent for r in rates if r.service_id is None), 0)
        return {
            "default_percent": str(default),
            "services": [
                {"service": str(r.service_id), "service_name": r.service.name, "percent": str(r.percent)}
                for r in rates if r.service_id
            ],
        }

    def get(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        return Response(self._shape(get_object_or_404(Staff, pk=pk, salon=salon)))

    def put(self, request, pk):
        """Replace this person's rates: one default, plus any per-service rates."""
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        staff = get_object_or_404(Staff, pk=pk, salon=salon)
        ser = CommissionsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        wanted = {s["service"]: s["percent"] for s in data.get("services", [])}
        owned = set(Service.objects.filter(salon=salon, pk__in=wanted).values_list("pk", flat=True))
        if set(wanted) - owned:
            return Response({"detail": "One of those services is not in this salon."}, status=status.HTTP_400_BAD_REQUEST)
        StaffCommission.objects.filter(staff=staff).delete()
        StaffCommission.objects.create(staff=staff, service=None, percent=data["default_percent"])
        StaffCommission.objects.bulk_create(
            [StaffCommission(staff=staff, service_id=sid, percent=pct) for sid, pct in wanted.items()]
        )
        log_activity(salon, request.user, "rates_changed", f"Commission rates changed for {staff.name} (usual {data['default_percent']}%)")
        return Response(self._shape(staff))


class ServiceListView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        rows = Service.objects.filter(salon=salon)
        if request.query_params.get("all") != "1":
            rows = rows.filter(is_active=True)
        return Response(ServiceSerializer(rows, many=True).data)

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = ServiceSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(salon=salon)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class ServiceDetailView(SalonView):
    def _get(self, request, pk):
        salon = self.salon(request)
        return get_object_or_404(Service, pk=pk, salon=salon) if salon else None

    def patch(self, request, pk):
        service = self._get(request, pk)
        if not service:
            return self._no_salon
        old_price = service.price
        ser = ServiceSerializer(service, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        if service.price != old_price:
            log_activity(service.salon, request.user, "price_changed", f"{service.name}: ₦{old_price:,.2f} to ₦{service.price:,.2f}")
        return Response(ser.data)

    def delete(self, request, pk):
        service = self._get(request, pk)
        if not service:
            return self._no_salon
        service.is_active = False
        service.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class JobListView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        try:
            day = _day(request)
        except SalonError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        start, end = lagos_day_bounds(day)
        jobs = (
            Job.objects.filter(salon=salon, created_at__gte=start, created_at__lt=end)
            .prefetch_related("lines__staff", "payments")
        )
        return Response(JobOutSerializer(jobs, many=True).data)

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = JobInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        lines = []
        for raw in data["lines"]:
            line = {"quantity": raw.get("quantity", 1)}
            if "unit_price" in raw:
                line["unit_price"] = raw["unit_price"]
            if "service" in raw:
                line["service"] = Service.objects.filter(pk=raw["service"], salon=salon).first()
                if line["service"] is None:
                    return Response({"detail": "That service is not in this salon."}, status=status.HTTP_400_BAD_REQUEST)
            if "product" in raw:
                line["product"] = raw["product"]
            if "catalog_product" in raw:
                line["catalog_product"] = Product.objects.filter(pk=raw["catalog_product"], business=salon).first()
                if line["catalog_product"] is None:
                    return Response({"detail": "That product is not in this shop."}, status=status.HTTP_400_BAD_REQUEST)
            if "staff" in raw:
                line["staff"] = Staff.objects.filter(pk=raw["staff"], salon=salon).first()
                if line["staff"] is None:
                    return Response({"detail": "That staff member is not in this salon."}, status=status.HTTP_400_BAD_REQUEST)
            lines.append(line)

        try:
            job = record_job(
                salon=salon, user=request.user, lines=lines, payments=list(data["payments"]),
                customer_name=data["customer_name"], customer_phone=data["customer_phone"], note=data["note"],
            )
        except SalonError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        job = Job.objects.prefetch_related("lines__staff", "payments").get(pk=job.pk)
        return Response(JobOutSerializer(job).data, status=status.HTTP_201_CREATED)


class JobVoidView(SalonView):
    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        job = get_object_or_404(Job, pk=pk, salon=salon)
        try:
            job = void_job(job=job, user=request.user, reason=request.data.get("reason", ""))
        except SalonError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        job = Job.objects.prefetch_related("lines__staff", "payments").get(pk=job.pk)
        return Response(JobOutSerializer(job).data)


class SummaryView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        try:
            day = _day(request)
        except SalonError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({**day_summary(salon, day), "low_stock": low_stock_count(salon)})


# ─── Phase 2: daily close, pay, expenses, report, activity ────────────────────

def _bad(exc):
    return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def _range(request):
    def one(name):
        raw = request.query_params.get(name)
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError:
            raise SalonError("Dates look like 2026-12-04.")
    return one("from"), one("to")


class CloseView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        try:
            day = _day(request)
        except SalonError as exc:
            return _bad(exc)
        recent = DailyClose.objects.filter(salon=salon)[:14]
        return Response({**close_preview(salon, day), "recent": CloseOutSerializer(recent, many=True).data})

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = CloseInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        try:
            close = close_day(salon=salon, user=request.user, day=data.get("date"), counted_cash=data["counted_cash"], note=data["note"])
        except SalonError as exc:
            return _bad(exc)
        return Response(CloseOutSerializer(close).data, status=status.HTTP_201_CREATED)


class ExpenseListView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        try:
            start, end = _range(request)
        except SalonError as exc:
            return _bad(exc)
        end = end or today_lagos()
        start = start or end.replace(day=1)
        rows = Expense.objects.filter(salon=salon, spent_on__gte=start, spent_on__lte=end)
        return Response(ExpenseOutSerializer(rows, many=True).data)

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = ExpenseInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            expense = add_expense(
                salon=salon, user=request.user, amount=d["amount"], category=d["category"], description=d["description"],
                method=d["method"], spent_on=d.get("spent_on"),
            )
        except SalonError as exc:
            return _bad(exc)
        return Response(ExpenseOutSerializer(expense).data, status=status.HTTP_201_CREATED)


class ExpenseVoidView(SalonView):
    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        expense = get_object_or_404(Expense, pk=pk, salon=salon)
        try:
            expense = void_expense(expense=expense, user=request.user, reason=request.data.get("reason", ""))
        except SalonError as exc:
            return _bad(exc)
        return Response(ExpenseOutSerializer(expense).data)


class PayView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        recent = StaffPayout.objects.filter(salon=salon).select_related("staff")[:30]
        return Response({**staff_overview(salon), "payouts": PayoutOutSerializer(recent, many=True).data})

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = PayStaffSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        staff = Staff.objects.filter(pk=d["staff"], salon=salon).first()
        if staff is None:
            return Response({"detail": "That staff member is not in this salon."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            payout = pay_staff(salon=salon, staff=staff, amount=d["amount"], method=d["method"], note=d["note"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response(PayoutOutSerializer(payout).data, status=status.HTTP_201_CREATED)


class ReportView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        try:
            start, end = _range(request)
            return Response(report(salon, start, end))
        except SalonError as exc:
            return _bad(exc)


class ActivityView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        rows = ActivityEntry.objects.filter(salon=salon).select_related("user")[:100]
        return Response(ActivitySerializer(rows, many=True).data)


# ─── Stock: what is on the shelf, restocks and counts ─────────────────────────

class StockListView(SalonView):
    """The shop's products with their stock. ?q= searches by name, ?low=1 shows only what is running low."""

    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        rows = stock_list(
            salon, search=request.query_params.get("q", ""), only_low=request.query_params.get("low") == "1",
            only_active=request.query_params.get("all") != "1",
        )
        return Response(rows)


class StockDetailView(SalonView):
    def patch(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = StockLimitsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            product = set_stock_limits(salon=salon, product_id=pk, user=request.user, **ser.validated_data)
        except SalonError as exc:
            return _bad(exc)
        return Response(stock_row(product, with_cost=True))


class StockRestockView(SalonView):
    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = RestockSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            product = restock(salon=salon, product_id=pk, quantity=ser.validated_data["quantity"], note=ser.validated_data["note"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response(stock_row(product, with_cost=True))


class StockCountView(SalonView):
    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = CountSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            product = count_stock(salon=salon, product_id=pk, counted=ser.validated_data["counted"], reason=ser.validated_data["reason"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response(stock_row(product, with_cost=True))


# ─── Front desk logins (the owner manages them) ───────────────────────────────

class FrontDeskListView(SalonView):
    def get(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        rows = FrontDesk.objects.filter(salon=salon, is_active=True).select_related("user")
        return Response(FrontDeskOutSerializer(rows, many=True).data)

    def post(self, request):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        ser = FrontDeskCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            desk = create_frontdesk(salon=salon, name=d["name"], phone=d["phone"], email=d["email"], password=d["password"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response(FrontDeskOutSerializer(desk).data, status=status.HTTP_201_CREATED)


class FrontDeskDetailView(SalonView):
    def delete(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        desk = get_object_or_404(FrontDesk, pk=pk, salon=salon)
        remove_frontdesk(salon=salon, desk=desk, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FrontDeskLoginView(SalonView):
    """Reset a receptionist's email or password."""

    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        desk = get_object_or_404(FrontDesk, pk=pk, salon=salon)
        ser = FrontDeskLoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            desk = reset_frontdesk_login(salon=salon, desk=desk, email=ser.validated_data["email"], password=ser.validated_data["password"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response(FrontDeskOutSerializer(desk).data)


# ─── Phase 3: staff logins ────────────────────────────────────────────────────

class StaffLoginView(SalonView):
    """The owner gives a staff member a login (POST), or checks whether they have one (GET)."""

    def get(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        staff = get_object_or_404(Staff, pk=pk, salon=salon)
        return Response({"has_login": bool(staff.user_id), "email": staff.user.email if staff.user_id else ""})

    def post(self, request, pk):
        salon = self.salon(request)
        if not salon:
            return self._no_salon
        staff = get_object_or_404(Staff, pk=pk, salon=salon, is_active=True)
        ser = LoginInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            staff = give_staff_login(salon=salon, staff=staff, email=ser.validated_data["email"], password=ser.validated_data["password"], user=request.user)
        except SalonError as exc:
            return _bad(exc)
        return Response({"has_login": True, "email": staff.user.email}, status=status.HTTP_201_CREATED)


class IsSalonStaff(BasePermission):
    """A signed-in staff member with an active staff record."""

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and getattr(u, "role", None) == "salon_staff"):
            return False
        return Staff.objects.filter(user=u, is_active=True).exists()


class MyDashboardView(APIView):
    """What a staff member may see: their own jobs, commission and balance. Nothing else."""

    permission_classes = [IsAuthenticated, IsSalonStaff]

    def get(self, request):
        staff = Staff.objects.select_related("salon").get(user=request.user, is_active=True)
        return Response(staff_dashboard(staff))


class MyCatalogView(APIView):
    """The products a staff member may sell, with price and stock but never the shop's cost price."""

    permission_classes = [IsAuthenticated, IsSalonStaff]

    def get(self, request):
        staff = Staff.objects.select_related("salon").get(user=request.user, is_active=True)
        rows = stock_list(staff.salon, search=request.query_params.get("q", ""), with_cost=False)
        return Response(rows)


class MySellView(APIView):
    """
    A staff member rings up a sale. It is recorded against them, at the catalogue price,
    for catalogue products only. They cannot change prices, void sales or touch stock counts.
    """

    permission_classes = [IsAuthenticated, IsSalonStaff]

    def post(self, request):
        staff = Staff.objects.select_related("salon").get(user=request.user, is_active=True)
        salon = staff.salon
        ser = StaffSellSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        lines = []
        for raw in data["lines"]:
            product = Product.objects.filter(pk=raw["catalog_product"], business=salon).first()
            if product is None:
                return Response({"detail": "That product is not in this shop."}, status=status.HTTP_400_BAD_REQUEST)
            lines.append({"catalog_product": product, "quantity": raw["quantity"], "staff": staff})
        try:
            job = record_job(
                salon=salon, user=request.user, lines=lines, payments=list(data["payments"]),
                customer_name=data["customer_name"], customer_phone=data["customer_phone"],
            )
        except SalonError as exc:
            return _bad(exc)
        job = Job.objects.prefetch_related("lines__staff", "payments").get(pk=job.pk)
        return Response(JobOutSerializer(job).data, status=status.HTTP_201_CREATED)


# ─── The front desk: sell, and nothing more ───────────────────────────────────

class IsFrontDesk(BasePermission):
    """A signed-in receptionist with an active front desk record."""

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and getattr(u, "role", None) == "salon_frontdesk"):
            return False
        return FrontDesk.objects.filter(user=u, is_active=True).exists()


class DeskView(APIView):
    permission_classes = [IsAuthenticated, IsFrontDesk]

    def desk(self, request) -> FrontDesk:
        return FrontDesk.objects.select_related("salon", "user").get(user=request.user, is_active=True)


class DeskHomeView(DeskView):
    def get(self, request):
        return Response(desk_overview(self.desk(request)))


class DeskStaffView(DeskView):
    """Who can be chosen for a job. Names and roles only; never commission."""

    def get(self, request):
        rows = Staff.objects.filter(salon=self.desk(request).salon, is_active=True)
        return Response([{"id": str(s.pk), "name": s.name, "role": s.role} for s in rows])


class DeskServicesView(DeskView):
    def get(self, request):
        rows = Service.objects.filter(salon=self.desk(request).salon, is_active=True)
        return Response([{"id": str(s.pk), "name": s.name, "price": s.price, "duration_minutes": s.duration_minutes} for s in rows])


class DeskCatalogView(DeskView):
    def get(self, request):
        return Response(stock_list(self.desk(request).salon, search=request.query_params.get("q", ""), with_cost=False))


class DeskSellView(DeskView):
    """Ring up a sale at the listed prices. The receptionist cannot change a price, void or edit."""

    def post(self, request):
        desk = self.desk(request)
        salon = desk.salon
        ser = DeskSellSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        lines = []
        for raw in data["lines"]:
            line = {"quantity": raw["quantity"]}
            if "staff" in raw:
                line["staff"] = Staff.objects.filter(pk=raw["staff"], salon=salon, is_active=True).first()
                if line["staff"] is None:
                    return Response({"detail": "That staff member is not at this shop."}, status=status.HTTP_400_BAD_REQUEST)
            if "service" in raw:
                line["service"] = Service.objects.filter(pk=raw["service"], salon=salon, is_active=True).first()
                if line["service"] is None:
                    return Response({"detail": "That service is not offered here."}, status=status.HTTP_400_BAD_REQUEST)
            elif "catalog_product" in raw:
                line["catalog_product"] = Product.objects.filter(pk=raw["catalog_product"], business=salon).first()
                if line["catalog_product"] is None:
                    return Response({"detail": "That product is not in this shop."}, status=status.HTTP_400_BAD_REQUEST)
            else:
                return Response({"detail": "Each line needs a service or a product."}, status=status.HTTP_400_BAD_REQUEST)
            lines.append(line)
        try:
            job = record_job(
                salon=salon, user=request.user, lines=lines, payments=list(data["payments"]),
                customer_name=data["customer_name"], customer_phone=data["customer_phone"],
            )
        except SalonError as exc:
            return _bad(exc)
        job = Job.objects.prefetch_related("lines__staff", "payments").get(pk=job.pk)
        return Response(DeskJobOutSerializer(job).data, status=status.HTTP_201_CREATED)


class DeskSalesView(DeskView):
    """The sales this receptionist rang up today. Read only."""

    def get(self, request):
        desk = self.desk(request)
        start, end = lagos_day_bounds(today_lagos())
        jobs = (
            Job.objects.filter(salon=desk.salon, recorded_by=request.user, created_at__gte=start, created_at__lt=end)
            .prefetch_related("lines__staff", "payments")
        )
        return Response(DeskJobOutSerializer(jobs, many=True).data)
