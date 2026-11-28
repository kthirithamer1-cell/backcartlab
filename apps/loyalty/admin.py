from django.contrib import admin

from .models import Customer, ItemRating, LoyaltyProgram, Reward, Visit

admin.site.register(Customer)
admin.site.register(LoyaltyProgram)
admin.site.register(Visit)
admin.site.register(Reward)
admin.site.register(ItemRating)
