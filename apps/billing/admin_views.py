"""Platform Admin cash-only billing views (Subscriptions, Invoices, Payments)."""

from django.db import transaction
from django.db.models import Sum
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.admin_views import PlatformAdminMixin
from apps.core.models import Venue

from .models import Invoice, Payment, Subscription


class AdminSubscriptionSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id",
            "venue",
            "venue_name",
            "plan",
            "plan_name",
            "status",
            "current_period_end",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminInvoiceSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "venue",
            "venue_name",
            "subscription",
            "invoice_no",
            "amount",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminPaymentSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    invoice_no = serializers.CharField(source="invoice.invoice_no", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "venue",
            "venue_name",
            "invoice",
            "invoice_no",
            "amount",
            "method",
            "receipt_no",
            "received_by",
            "created_at",
        ]
        read_only_fields = ["id", "venue", "method", "received_by", "created_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Payment amount must be positive.")
        return value


class AdminSubscriptionViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = Subscription.objects.select_related("venue", "plan").order_by("-created_at")
    serializer_class = AdminSubscriptionSerializer


class AdminInvoiceViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related("venue", "subscription").order_by(
        "-created_at"
    )
    serializer_class = AdminInvoiceSerializer

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        invoice = self.get_object()
        if invoice.status == Invoice.Status.PAID:
            return Response(
                {"detail": "Cannot void an already paid invoice."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice.status = Invoice.Status.VOID
        invoice.save(update_fields=["status", "updated_at"])
        return Response(AdminInvoiceSerializer(invoice).data)


class AdminPaymentViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    """
    Records cash-only payments received by a Platform Admin.
    Automatically transitions the linked invoice to `paid` once total payments
    cover `invoice.amount`.
    """

    queryset = Payment.objects.select_related("venue", "invoice", "received_by").order_by(
        "-created_at"
    )
    serializer_class = AdminPaymentSerializer
    http_method_names = ["get", "post", "head", "options"]  # Append-only audit trail!

    def perform_create(self, serializer):
        with transaction.atomic():
            invoice = Invoice.objects.select_for_update().get(
                pk=serializer.validated_data["invoice"].pk
            )
            if invoice.status == Invoice.Status.VOID:
                raise serializers.ValidationError(
                    {"invoice": "Cannot record payment against a void invoice."}
                )

            serializer.save(
                venue=invoice.venue,
                method=Payment.Method.CASH,
                received_by=self.request.user,
            )

            total_paid = (
                Payment.objects.filter(invoice=invoice).aggregate(total=Sum("amount"))[
                    "total"
                ]
                or 0
            )
            if total_paid >= invoice.amount and invoice.status != Invoice.Status.PAID:
                invoice.status = Invoice.Status.PAID
                invoice.save(update_fields=["status", "updated_at"])
                if invoice.venue.status == Venue.Status.PENDING:
                    invoice.venue.status = Venue.Status.ACTIVE
                    invoice.venue.save(update_fields=["status", "updated_at"])
