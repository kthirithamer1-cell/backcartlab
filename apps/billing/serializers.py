from rest_framework import serializers

from .models import Invoice, Payment, Subscription


class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = [
            "id",
            "venue_id",
            "plan_id",
            "status",
            "current_period_end",
            "created_at",
        ]
        read_only_fields = fields


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = [
            "id",
            "venue_id",
            "subscription_id",
            "invoice_no",
            "amount",
            "status",
            "created_at",
        ]
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    """Cash payments are recorded strictly by Platform Admin (`received_by`)."""

    class Meta:
        model = Payment
        fields = [
            "id",
            "venue_id",
            "invoice_id",
            "amount",
            "method",
            "receipt_no",
            "received_by_id",
            "created_at",
        ]
        read_only_fields = fields
