from django.contrib import admin

from .models import EngagementEvent, Scan, Tag

admin.site.register(Tag)
admin.site.register(Scan)
admin.site.register(EngagementEvent)
