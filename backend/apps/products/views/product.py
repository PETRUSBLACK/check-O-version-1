from drf_spectacular.utils import extend_schema, extend_schema_view
from django.db.models import Avg, Count, Prefetch, Q
from rest_framework import permissions, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.businesses.models import Business
from apps.businesses.choices import BusinessStatus
from core.permissions import IsVendorOrAdmin
from apps.products.models import Product, ProductImage
from apps.products.serializers import ProductSerializer
from apps.products.services.catalog import create_product



@extend_schema_view(
    list=extend_schema(tags=["products"], summary="List products (public sees active from approved shops only)"),
    retrieve=extend_schema(tags=["products"], summary="Get product detail"),
    create=extend_schema(tags=["products"], summary="Create a product (vendor only, business must be approved)"),
    update=extend_schema(tags=["products"], summary="Update a product (vendor — own products only)"),
    partial_update=extend_schema(tags=["products"], summary="Partially update a product"),
    destroy=extend_schema(tags=["products"], summary="Delete a product (vendor — own products only)"),
)
class ProductViewSet(viewsets.ModelViewSet):
    """CRUD: Product catalog management."""
    serializer_class = ProductSerializer
    filterset_fields = ("business", "is_active")
    search_fields = ("name", "description")
    ordering_fields = ("price", "created_at", "name", "shop_rating")
    # Newest first unless the shopper chooses a sort. Without any order, page 2 of a
    # long list can repeat or skip products. "id" breaks ties so the order is stable.
    ordering = ("-created_at", "id")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [permissions.IsAuthenticated(), IsVendorOrAdmin()]
        return [permissions.AllowAny()]

    def get_queryset(self):
        qs = (
            Product.objects.select_related("business", "business__location")
            .prefetch_related(Prefetch("images", queryset=ProductImage.objects.filter(is_active=True)))
            # The shop's average review, so a shopper can compare shops by price AND rating.
            .annotate(
                shop_rating=Avg("business__ratings__score"),
                shop_rating_count=Count("business__ratings", distinct=True),
            )
        )
        qs = self._narrow(qs)
        user = self.request.user
        if user.is_authenticated and (user.is_staff or getattr(user, "role", None) == "admin"):
            return qs.all()
        if user.is_authenticated and getattr(user, "role", None) == "vendor":
            # Their own catalogue (including drafts) plus everything a shopper can see —
            # a vendor is also a customer and must be able to browse other shops.
            ids = Business.objects.filter(owner=user).values_list("id", flat=True)
            return qs.filter(
                Q(business_id__in=ids) | Q(is_active=True, business__status="approved")
            ).distinct()
        return qs.filter(is_active=True, business__status="approved")

    def _narrow(self, qs):
        """
        ?city=Lagos      only products from shops in that city
        ?min_rating=4    only shops whose average review is at least that
        Both are optional, and ignored if they make no sense.
        """
        params = self.request.query_params
        city = params.get("city", "").strip()
        if city:
            qs = qs.filter(business__location__city__iexact=city)
        try:
            minimum = float(params.get("min_rating", ""))
        except ValueError:
            minimum = None
        if minimum:
            qs = qs.filter(shop_rating__gte=minimum)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        business = serializer.validated_data["business"]
        if not request.user.is_staff and getattr(request.user, "role", None) != "admin":
            if business.owner_id != request.user.id:
                raise PermissionDenied("Not your business.")
            # This used to demand an APPROVED business, which deadlocked every new
            # shop on the planet: a shop cannot be submitted for review until it
            # has a product (missing_before_review), cannot be approved until it
            # is submitted, and could not add a product until it was approved. A
            # vendor who signed up had no way out, and nothing in the interface
            # explained why.
            #
            # A draft shop building its catalogue is the intended behaviour — see
            # the docstring in apps/businesses/services/registration.py, which has
            # said so since the approval flow was written. Unapproved shops stay
            # invisible to shoppers through get_queryset, so nothing leaks.
            #
            # Suspended is the one status that still refuses: a shop Check-O has
            # taken down should not be quietly restocking.
            if business.status == BusinessStatus.SUSPENDED:
                return Response(
                    {"detail": "This shop is paused. Get in touch with Check-O to sort it out."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        product = create_product(
            business=business,
            category=serializer.validated_data.get("category"),
            name=serializer.validated_data["name"],
            description=serializer.validated_data.get("description", ""),
            price=serializer.validated_data["price"],
            stock=serializer.validated_data.get("stock", 0),
            is_active=serializer.validated_data.get("is_active", True),
        )
        # A shop that sets aside stock for Check-O should be able to say so while
        # adding the product, rather than saving and then editing it again.
        allocation = serializer.validated_data.get("smartmall_allocation")
        if allocation is not None:
            product.smartmall_allocation = allocation
            product.save(update_fields=["smartmall_allocation", "updated_at"])
        output = self.get_serializer(product)
        return Response(output.data, status=status.HTTP_201_CREATED, headers=self.get_success_headers(output.data))

    def perform_update(self, serializer):
        product = self.get_object()
        user = self.request.user
        if not user.is_staff and getattr(user, "role", None) != "admin":
            if product.business.owner_id != user.id:
                raise PermissionDenied("Not your product.")
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user
        if not user.is_staff and getattr(user, "role", None) != "admin":
            if instance.business.owner_id != user.id:
                raise PermissionDenied("Not your product.")
        instance.delete()
