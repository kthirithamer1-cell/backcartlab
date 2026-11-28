from django.contrib import admin

from .models import Plan, SiteTheme, User, Venue, VenueMember


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "price_monthly", "max_venues")
    search_fields = ("code", "name")


@admin.register(SiteTheme)
class SiteThemeAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "plan", "theme", "status", "default_lang", "created_at")
    list_filter = ("status", "plan", "default_lang")
    search_fields = ("name", "slug")


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("phone_e164", "email", "is_platform_admin", "is_active", "created_at")
    list_filter = ("is_platform_admin", "is_active")
    search_fields = ("phone_e164", "email")
    exclude = ("password",)


@admin.register(VenueMember)
class VenueMemberAdmin(admin.ModelAdmin):
    list_display = ("venue", "user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("venue__slug", "user__phone_e164", "user__email")
