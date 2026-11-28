from django.contrib import admin

from .models import Invoice, Payment, Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("venue", "plan", "status", "current_period_end")
    list_filter = ("status", "plan")
    search_fields = ("venue__slug", "venue__name")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_no", "venue", "amount", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("invoice_no", "venue__slug")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("receipt_no", "invoice", "venue", "amount", "method", "received_by", "created_at")
    list_filter = ("method",)
    search_fields = ("receipt_no", "invoice__invoice_no", "venue__slug")
    readonly_fields = ("created_at",)
