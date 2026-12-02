from django.contrib import admin

from .models import (
    BusinessProfile,
    ProfileEvent,
    ProfileGalleryItem,
    ProfileLink,
    ProfileOffer,
)

admin.site.register(BusinessProfile)
admin.site.register(ProfileLink)
admin.site.register(ProfileGalleryItem)
admin.site.register(ProfileOffer)
admin.site.register(ProfileEvent)
