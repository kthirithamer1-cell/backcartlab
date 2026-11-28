from django.db import models

from apps.core.tenancy import TenantModel


class Subscription(TenantModel):
    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Past Due"
        CANCELLED = "cancelled", "Cancelled"

    plan = models.ForeignKey(
        "core.Plan",
        on_delete=models.PROTECT,
        db_column="plan_code",
        related_name="subscriptions",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    current_period_end = models.DateField()

    class Meta:
        db_table = "subscriptions"
        indexes = [
            models.Index(
                fields=["venue", "status"],
                name="idx_subscriptions_venue_status",
            ),
        ]


class Invoice(TenantModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        VOID = "void", "Void"

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices",
    )
    invoice_no = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UNPAID,
    )

    class Meta:
        db_table = "invoices"
        indexes = [
            models.Index(
                fields=["venue", "status"],
                name="idx_invoices_venue_status",
            ),
        ]


class Payment(TenantModel):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.CASH,
    )
    receipt_no = models.CharField(max_length=64, unique=True)
    received_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="received_payments",
    )

    class Meta:
        db_table = "payments"
        indexes = [
            models.Index(
                fields=["venue", "invoice"],
                name="idx_payments_venue_invoice",
            ),
        ]
