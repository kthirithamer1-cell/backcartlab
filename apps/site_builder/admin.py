from django.contrib import admin

from .models import (
    OpeningHour,
    SectionMedia,
    SiteSection,
    SiteSectionTranslation,
    VenueLink,
    VenueLocation,
    VenueWifi,
)

admin.site.register(SiteSection)
admin.site.register(SiteSectionTranslation)
admin.site.register(SectionMedia)
admin.site.register(VenueLink)
admin.site.register(VenueLocation)
admin.site.register(OpeningHour)
admin.site.register(VenueWifi)
