from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsVenueMember
from apps.core.views import PublicVenueMixin, TenantContextMixin

from .models import Order
from .serializers import OrderCreateSerializer, OrderReadSerializer

ALLOWED_ORDER_TRANSITIONS: dict[str, set[str]] = {
    Order.Status.PENDING: {Order.Status.CONFIRMED, Order.Status.CANCELLED},
    Order.Status.CONFIRMED: {Order.Status.PREPARING, Order.Status.CANCELLED},
    Order.Status.PREPARING: {Order.Status.READY, Order.Status.CANCELLED},
    Order.Status.READY: {Order.Status.SERVED},
    Order.Status.SERVED: set(),
    Order.Status.CANCELLED: set(),
}


class PublicOrderCreateView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/orders/

    Creates a table order with strict server-side pricing inside `tenant_db_context`.
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        serializer = OrderCreateSerializer(
            data=request.data,
            context={"venue": venue, "request": request},
        )
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        return Response(
            OrderReadSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


class PublicOrderDetailView(PublicVenueMixin, APIView):
    """GET /api/public/venues/<slug>/orders/<uuid:order_id>/ — live customer order status."""

    def get(self, request, slug: str, order_id):
        venue = self.get_public_venue()
        order = (
            Order.objects.for_venue(venue.id)
            .prefetch_related("order_items")
            .filter(id=order_id)
            .first()
        )
        if order is None:
            return Response(
                {"detail": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(OrderReadSerializer(order).data)


class OrderViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Kitchen & staff order screen with validated state transitions."""

    permission_classes = [IsVenueMember]
    queryset = Order.objects.prefetch_related("order_items").order_by("-created_at")
    serializer_class = OrderReadSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        if status_filter in Order.Status.values:
            qs = qs.filter(status=status_filter)
        return qs

    @action(detail=True, methods=["patch"], url_path="status")
    def update_status(self, request, venue_id=None, pk=None):
        order = self.get_object()
        next_status = request.data.get("status")
        if next_status not in Order.Status.values:
            return Response(
                {"status": "Invalid order status."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed = ALLOWED_ORDER_TRANSITIONS.get(order.status, set())
        if next_status not in allowed:
            return Response(
                {
                    "detail": (
                        f"Cannot transition order from '{order.status}' to '{next_status}'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.status = next_status
        order.save(update_fields=["status", "updated_at"])
        return Response(OrderReadSerializer(order).data)
