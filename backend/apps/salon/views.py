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
from core.permissions import IsVendorOrAdmin

from .models import Job, Service, Staff, StaffCommission
from .serializers import (
    CommissionsSerializer, JobInSerializer, JobOutSerializer, ProfileSerializer, ServiceSerializer, StaffSerializer,
)
from .services import (
    SalonError, day_summary, lagos_day_bounds, record_job, salon_profile, today_lagos, void_job,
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
        ser = ProfileSerializer(salon_profile(salon), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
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
        ser = ServiceSerializer(service, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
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
        return Response(day_summary(salon, day))
