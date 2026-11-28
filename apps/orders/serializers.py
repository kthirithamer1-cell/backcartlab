from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.menu.models import Item, ItemVariant

from .models import Order, OrderItem


class OrderItemReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "item_id",
            "variant_id",
            "name_snapshot",
            "unit_price",
            "quantity",
        ]
        read_only_fields = fields


class OrderReadSerializer(serializers.ModelSerializer):
    order_items = OrderItemReadSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "venue_id",
            "tag_id",
            "customer_id",
            "table_label",
            "status",
            "total",
            "order_items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class OrderItemInputSerializer(serializers.Serializer):
    """Client submits ONLY item/variant IDs and quantity — never prices."""

    item_id = serializers.UUIDField()
    variant_id = serializers.UUIDField(required=False, allow_null=True)
    quantity = serializers.IntegerField(min_value=1, max_value=99)


class OrderCreateSerializer(serializers.Serializer):
    """
    Creates an order with authoritative server-side pricing inside a DB transaction.
    Requires `venue` (verified Core.Venue instance) in serializer context.
    """

    tag_id = serializers.UUIDField(required=False, allow_null=True)
    table_label = serializers.CharField(max_length=64, required=False, allow_blank=True)
    items = OrderItemInputSerializer(many=True, min_length=1)

    def create(self, validated_data):
        venue = self.context["venue"]
        customer = self.context.get("customer")
        items_payload = validated_data["items"]

        with transaction.atomic():
            order = Order.objects.create(
                venue=venue,
                tag_id=validated_data.get("tag_id"),
                customer=customer,
                table_label=validated_data.get("table_label", ""),
                status=Order.Status.PENDING,
                total=Decimal("0.00"),
            )

            running_total = Decimal("0.00")
            order_items_to_create: list[OrderItem] = []

            for line in items_payload:
                item = (
                    Item.objects.for_venue(venue.id)
                    .prefetch_related("translations")
                    .filter(id=line["item_id"], is_available=True)
                    .first()
                )
                if item is None:
                    raise serializers.ValidationError(
                        f"Item {line['item_id']} is unavailable or does not belong to this venue."
                    )

                unit_price = item.price
                variant = None
                if line.get("variant_id"):
                    variant = ItemVariant.objects.for_venue(venue.id).filter(
                        id=line["variant_id"],
                        item=item,
                    ).first()
                    if variant is None:
                        raise serializers.ValidationError(
                            f"Variant {line['variant_id']} is invalid for item {item.id}."
                        )
                    unit_price = variant.price

                translation = (
                    item.translations.filter(lang=venue.default_lang).first()
                    or item.translations.first()
                )
                name_snapshot = translation.name if translation else str(item.id)
                quantity = line["quantity"]

                order_items_to_create.append(
                    OrderItem(
                        venue=venue,
                        order=order,
                        item=item,
                        variant=variant,
                        name_snapshot=name_snapshot,
                        unit_price=unit_price,
                        quantity=quantity,
                    )
                )
                running_total += unit_price * quantity

            OrderItem.objects.bulk_create(order_items_to_create)
            order.total = running_total
            order.save(update_fields=["total", "updated_at"])

        return order
