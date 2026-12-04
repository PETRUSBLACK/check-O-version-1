"""What a shop sees about its own money."""

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.businesses.models import Business
from core.permissions import IsVendorOrAdmin

from .models import EarningState, OrderEarning, Settlement
from .services import next_payout_at, sync_pending_bank_details, vendor_summary, vendor_finance

RECENT = 100


def _shop_for(request):
    """The shop the signed-in vendor owns. If they own several, ?business=<id> picks one."""
    shops = Business.objects.filter(owner=request.user)
    wanted = request.query_params.get("business") or request.data.get("business")
    if wanted:
        shops = shops.filter(pk=wanted)
    return shops.order_by("created_at").first()


class BankDetailsSerializer(serializers.Serializer):
    bank_name = serializers.CharField(max_length=80, allow_blank=False)
    account_number = serializers.RegexField(r"^\d{10}$", error_messages={"invalid": "A Nigerian account number has 10 digits."})
    account_name = serializers.CharField(max_length=120, allow_blank=False)


class VendorEarningsView(APIView):
    """GET /api/vendor/earnings/ — successful payments and what Check-O will pay the shop."""

    permission_classes = [IsAuthenticated, IsVendorOrAdmin]

    def get(self, request):
        shop = _shop_for(request)
        if not shop:
            return Response({"detail": "You have no shop yet."}, status=status.HTTP_404_NOT_FOUND)

        summary = vendor_summary(shop)
        earnings = (
            OrderEarning.objects.filter(business=shop)
            .exclude(state=EarningState.VOID)
            .select_related("order")
            .order_by("-paid_at", "-created_at")[:RECENT]
        )
        settlements = Settlement.objects.filter(business=shop).order_by("-settlement_date")[:30]
        profile = vendor_finance(shop)

        return Response({
            "business": {"id": str(shop.pk), "name": shop.name},
            "ready_to_be_paid": str(summary["ready_to_be_paid"]),
            "waiting_for_collection": str(summary["waiting_for_collection"]),
            "payout_on_its_way": str(summary["payout_on_its_way"]),
            "paid_out_total": str(summary["paid_out_total"]),
            "pending_deductions": str(summary["pending_deductions"]),
            "next_payout_at": next_payout_at().isoformat(),
            "bank_details_set": profile.has_bank_details,
            "items": [
                {
                    "order_id": str(e.order_id),
                    "state": e.state,
                    "order_status": e.order.status,
                    "goods_total": str(e.goods_total),
                    "commission": str(e.commission_amount),
                    "delivery_fee": str(e.delivery_fee),
                    "amount": str(e.vendor_amount),
                    "paid_at": e.paid_at.isoformat() if e.paid_at else None,
                }
                for e in earnings
            ],
            "settlements": [
                {
                    "id": str(s.pk),
                    "date": s.settlement_date.isoformat(),
                    "order_count": s.order_count,
                    "net_amount": str(s.net_amount),
                    "status": s.status,
                    "transfer_reference": s.transfer_reference,
                    "paid_at": s.paid_at.isoformat() if s.paid_at else None,
                }
                for s in settlements
            ],
        })


class VendorBankDetailsView(APIView):
    """GET/PUT /api/vendor/bank-details/ — where Check-O should pay the shop."""

    permission_classes = [IsAuthenticated, IsVendorOrAdmin]

    def _shape(self, profile):
        return {
            "bank_name": profile.bank_name,
            "account_number": profile.account_number,
            "account_name": profile.account_name,
            "complete": profile.has_bank_details,
        }

    def get(self, request):
        shop = _shop_for(request)
        if not shop:
            return Response({"detail": "You have no shop yet."}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._shape(vendor_finance(shop)))

    def put(self, request):
        shop = _shop_for(request)
        if not shop:
            return Response({"detail": "You have no shop yet."}, status=status.HTTP_404_NOT_FOUND)
        ser = BankDetailsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        profile = vendor_finance(shop)
        for field, value in ser.validated_data.items():
            setattr(profile, field, value.strip() if isinstance(value, str) else value)
        profile.save()
        sync_pending_bank_details(shop)
        return Response(self._shape(profile))
