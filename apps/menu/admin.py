from django.contrib import admin

from .models import (
    Category,
    CategoryTranslation,
    Item,
    ItemMedia,
    ItemTranslation,
    ItemVariant,
    ItemVariantTranslation,
    Menu,
)

admin.site.register(Menu)
admin.site.register(Category)
admin.site.register(CategoryTranslation)
admin.site.register(Item)
admin.site.register(ItemTranslation)
admin.site.register(ItemMedia)
admin.site.register(ItemVariant)
admin.site.register(ItemVariantTranslation)
