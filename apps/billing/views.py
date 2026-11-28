from rest_framework import viewsets

from apps.core.permissions import IsVenueOwner
from apps.core.views import TenantContextMixin

from .models import Invoice, Payment, Subscription
from .serializers import InvoiceSerializer, PaymentSerializer, SubscriptionSerializer


class SubscriptionViewSet(TenantContextMixin, viewsets.ReadOnlyModelViewSet):
    """Venue owners can view their subscriptions; Platform Admin manages them."""

    permission_classes = [IsVenueOwner]
    queryset = Subscription.objects.select_related("plan").order_by("-created_at")
    serializer_class = SubscriptionSerializer


class InvoiceViewSet(TenantContextMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsVenueOwner]
    queryset = Invoice.objects.select_related("subscription").order_by("-created_at")
    serializer_class = InvoiceSerializer


class PaymentViewSet(TenantContextMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsVenueOwner]
    queryset = Payment.objects.select_related("invoice", "received_by").order_by(
        "-created_at"
    )
    serializer_class = PaymentSerializer
