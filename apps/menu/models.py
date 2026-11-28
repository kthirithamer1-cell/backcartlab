from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.core.tenancy import TenantModel


class Menu(TenantModel):
    name = models.CharField(max_length=160)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "menus"
        indexes = [
            models.Index(fields=["venue", "is_active"], name="idx_menus_venue_active"),
        ]

    def __str__(self) -> str:
        return self.name


class Category(TenantModel):
    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name="categories")
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "categories"
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "menu", "sort_order"],
                name="idx_categories_venue_menu",
            ),
        ]


class CategoryTranslation(TenantModel):
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="translations",
    )
    lang = models.CharField(max_length=10)
    name = models.CharField(max_length=160)

    class Meta:
        db_table = "category_translations"
        constraints = [
            models.UniqueConstraint(
                fields=["category", "lang"],
                name="uq_category_translations_cat_lang",
            )
        ]


class Item(TenantModel):
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="items",
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    labels = ArrayField(
        models.CharField(max_length=40),
        default=list,
        blank=True,
    )

    class Meta:
        db_table = "items"
        indexes = [
            models.Index(
                fields=["venue", "category", "is_available"],
                name="idx_items_venue_cat_avail",
            ),
        ]


class ItemTranslation(TenantModel):
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name="translations",
    )
    lang = models.CharField(max_length=10)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    ingredients = models.TextField(blank=True, default="")

    class Meta:
        db_table = "item_translations"
        constraints = [
            models.UniqueConstraint(
                fields=["item", "lang"],
                name="uq_item_translations_item_lang",
            )
        ]


class ItemMedia(TenantModel):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="item_media")
    media = models.ForeignKey(
        "media_assets.Media",
        on_delete=models.CASCADE,
        related_name="item_links",
    )
    is_primary = models.BooleanField(default=False)

    class Meta:
        db_table = "item_media"
        constraints = [
            models.UniqueConstraint(
                fields=["item", "media"],
                name="uq_item_media_item_media",
            )
        ]


class ItemVariant(TenantModel):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="variants")
    price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "item_variants"
        indexes = [
            models.Index(fields=["venue", "item"], name="idx_item_variants_venue_item"),
        ]


class ItemVariantTranslation(TenantModel):
    variant = models.ForeignKey(
        ItemVariant,
        on_delete=models.CASCADE,
        related_name="translations",
    )
    lang = models.CharField(max_length=10)
    name = models.CharField(max_length=120)

    class Meta:
        db_table = "item_variant_translations"
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "lang"],
                name="uq_variant_trans_var_lang",
            )
        ]
