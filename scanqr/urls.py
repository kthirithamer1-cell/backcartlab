"""URL configuration for ScanQR API & Platform Admin."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from apps.billing.admin_views import (
    AdminInvoiceViewSet,
    AdminPaymentViewSet,
    AdminSubscriptionViewSet,
)
from apps.billing.views import InvoiceViewSet, PaymentViewSet, SubscriptionViewSet
from apps.biolink.views import (
    BusinessProfileView,
    ProfileAnalyticsView,
    ProfileGalleryViewSet,
    ProfileLinkViewSet,
    ProfileOfferViewSet,
    PublicProfileDetailView,
    PublicProfileTrackView,
    PublicShowcaseView,
)
from apps.core.admin_views import (
    AdminAuditFeedView,
    AdminOverviewView,
    AdminPlanViewSet,
    AdminSiteThemeViewSet,
    AdminUserViewSet,
    AdminVenueViewSet,
)
from apps.core.auth_views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    RegisterView,
)
from apps.core.otp_views import (
    EmailChangeConfirmView,
    EmailChangeRequestView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
)

from apps.core.bundle_views import PublicVenueBundleView
from apps.core.design_views import (
    VenueAiDesignEditView,
    VenueAiDesignGenerateView,
    VenueAiDesignUndoView,
    VenueBrandDesignView,
)
from apps.core.team_views import (
    PublicInvitationAcceptView,
    PublicInvitationDetailView,
    TeamAuditLogListView,
    VenueInvitationViewSet,
    VenueMemberSecurityViewSet,
)
from apps.core.views import (
    HealthCheckView,
    MyVenuesListView,
    PublicPlanListView,
    PublicThemeListView,
    PublicVenueDetailView,
    VenueDetailView,
)
from apps.loyalty.public_views import (
    PublicCustomerIdentifyView,
    PublicItemRatingView,
    PublicPointsRequestView,
    PublicPrivateFeedbackView,
    PublicRatingsSummaryView,
    PublicVisitRequestView,
)
from apps.loyalty.views import (
    CustomerViewSet,
    ItemRatingViewSet,
    LoyaltyProgramView,
    LoyaltyRewardTierViewSet,
    LoyaltyWizardSuggestView,
    PointsTransactionViewSet,
    PrivateFeedbackViewSet,
    RewardViewSet,
    VisitViewSet,
)
from apps.media_assets.views import MediaViewSet
from apps.menu.import_views import MenuImportCommitView, MenuImportExtractView
from apps.menu.views import (
    CategoryViewSet,
    ItemVariantViewSet,
    ItemViewSet,
    MenuViewSet,
    PublicVenueMenuView,
)
from apps.orders.views import OrderViewSet, PublicOrderCreateView, PublicOrderDetailView
from apps.site_builder.views import (
    OpeningHourViewSet,
    PublicVenueSiteView,
    SiteSectionViewSet,
    VenueLinkViewSet,
    VenueLocationView,
    VenueWifiView,
)
from apps.tracking.views import (
    PublicEngagementEventView,
    PublicTagScanView,
    TagViewSet,
    VenueNotificationsView,
    VenueResultsSummaryView,
    VenueStatsView,
    resolve_tag,
)

# Tenant-scoped owner/staff dashboard router
venue_router = DefaultRouter()
venue_router.register("members", VenueMemberSecurityViewSet, basename="venue-members")
venue_router.register("invitations", VenueInvitationViewSet, basename="venue-invitations")
venue_router.register("media", MediaViewSet, basename="venue-media")
venue_router.register("menus", MenuViewSet, basename="venue-menus")
venue_router.register("categories", CategoryViewSet, basename="venue-categories")
venue_router.register("items", ItemViewSet, basename="venue-items")
venue_router.register("item-variants", ItemVariantViewSet, basename="venue-item-variants")
venue_router.register("sections", SiteSectionViewSet, basename="venue-sections")
venue_router.register("links", VenueLinkViewSet, basename="venue-links")
venue_router.register("opening-hours", OpeningHourViewSet, basename="venue-opening-hours")
venue_router.register("tags", TagViewSet, basename="venue-tags")
venue_router.register("customers", CustomerViewSet, basename="venue-customers")
venue_router.register("reward-tiers", LoyaltyRewardTierViewSet, basename="venue-reward-tiers")
venue_router.register(
    "points-transactions",
    PointsTransactionViewSet,
    basename="venue-points-transactions",
)
venue_router.register("feedback", PrivateFeedbackViewSet, basename="venue-feedback")
venue_router.register("visits", VisitViewSet, basename="venue-visits")
venue_router.register("rewards", RewardViewSet, basename="venue-rewards")
venue_router.register("ratings", ItemRatingViewSet, basename="venue-ratings")
venue_router.register("orders", OrderViewSet, basename="venue-orders")
venue_router.register("subscriptions", SubscriptionViewSet, basename="venue-subscriptions")
venue_router.register("invoices", InvoiceViewSet, basename="venue-invoices")
venue_router.register("payments", PaymentViewSet, basename="venue-payments")
venue_router.register("profile-links", ProfileLinkViewSet, basename="venue-profile-links")
venue_router.register("profile-gallery", ProfileGalleryViewSet, basename="venue-profile-gallery")
venue_router.register("profile-offers", ProfileOfferViewSet, basename="venue-profile-offers")

# Platform Admin API router (strictly IsPlatformAdmin)
platform_admin_router = DefaultRouter()
platform_admin_router.register("plans", AdminPlanViewSet, basename="admin-plans")
platform_admin_router.register("themes", AdminSiteThemeViewSet, basename="admin-themes")
platform_admin_router.register("venues", AdminVenueViewSet, basename="admin-venues")
platform_admin_router.register("users", AdminUserViewSet, basename="admin-users")
platform_admin_router.register(
    "subscriptions", AdminSubscriptionViewSet, basename="admin-subscriptions"
)
platform_admin_router.register(
    "invoices", AdminInvoiceViewSet, basename="admin-invoices"
)
platform_admin_router.register(
    "payments", AdminPaymentViewSet, basename="admin-payments"
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="api-health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema"),
        name="api-docs",
    ),
    # --- Auth & Account ---
    path("api/auth/register/", RegisterView.as_view(), name="auth-register"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="auth-token-refresh"),
    path("api/auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("api/auth/me/", MeView.as_view(), name="auth-me"),
    path(
        "api/auth/change-password/",
        ChangePasswordView.as_view(),
        name="auth-change-password",
    ),
    path(
        "api/auth/password-reset/request/",
        PasswordResetRequestView.as_view(),
        name="auth-password-reset-request",
    ),
    path(
        "api/auth/password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path(
        "api/auth/email-change/request/",
        EmailChangeRequestView.as_view(),
        name="auth-email-change-request",
    ),
    path(
        "api/auth/email-change/confirm/",
        EmailChangeConfirmView.as_view(),
        name="auth-email-change-confirm",
    ),
    # --- Public endpoints ([slug].yourdomain.com & /t/[code]) ---
    path("api/public/plans/", PublicPlanListView.as_view(), name="public-plans"),
    path("api/public/themes/", PublicThemeListView.as_view(), name="public-themes"),
    path(
        "api/public/showcase/",
        PublicShowcaseView.as_view(),
        name="public-showcase",
    ),
    path(
        "api/public/tags/<str:code>/scan/",
        PublicTagScanView.as_view(),
        name="public-tag-scan",
    ),
    path("go/<str:code>/", resolve_tag, name="resolve-tag"),
    path(
        "api/public/p/<slug:slug>/",
        PublicProfileDetailView.as_view(),
        name="public-biolink-detail",
    ),
    path(
        "api/public/p/<slug:slug>/track/",
        PublicProfileTrackView.as_view(),
        name="public-biolink-track",
    ),
    path(
        "api/public/invitations/<str:token>/",
        PublicInvitationDetailView.as_view(),
        name="public-invitation-detail",
    ),
    path(
        "api/public/invitations/<str:token>/accept/",
        PublicInvitationAcceptView.as_view(),
        name="public-invitation-accept",
    ),
    path(
        "api/public/venues/<slug:slug>/",
        PublicVenueDetailView.as_view(),
        name="public-venue-detail",
    ),
    path(
        "api/public/venues/<slug:slug>/bundle/",
        PublicVenueBundleView.as_view(),
        name="public-venue-bundle",
    ),
    path(
        "api/public/venues/<slug:slug>/menu/",
        PublicVenueMenuView.as_view(),
        name="public-venue-menu",
    ),
    path(
        "api/public/venues/<slug:slug>/site/",
        PublicVenueSiteView.as_view(),
        name="public-venue-site",
    ),
    path(
        "api/public/venues/<slug:slug>/events/",
        PublicEngagementEventView.as_view(),
        name="public-venue-events",
    ),
    path(
        "api/public/venues/<slug:slug>/customers/identify/",
        PublicCustomerIdentifyView.as_view(),
        name="public-customer-identify",
    ),
    path(
        "api/public/venues/<slug:slug>/visits/request/",
        PublicVisitRequestView.as_view(),
        name="public-visit-request",
    ),
    path(
        "api/public/venues/<slug:slug>/loyalty/request/",
        PublicPointsRequestView.as_view(),
        name="public-loyalty-points-request",
    ),
    path(
        "api/public/venues/<slug:slug>/feedback/",
        PublicPrivateFeedbackView.as_view(),
        name="public-private-feedback",
    ),
    path(
        "api/public/venues/<slug:slug>/ratings/",
        PublicItemRatingView.as_view(),
        name="public-item-rating",
    ),
    path(
        "api/public/venues/<slug:slug>/ratings/summary/",
        PublicRatingsSummaryView.as_view(),
        name="public-ratings-summary",
    ),
    path(
        "api/public/venues/<slug:slug>/orders/",
        PublicOrderCreateView.as_view(),
        name="public-venue-order-create",
    ),
    path(
        "api/public/venues/<slug:slug>/orders/<uuid:order_id>/",
        PublicOrderDetailView.as_view(),
        name="public-venue-order-detail",
    ),
    # --- Authenticated Owner / Staff Dashboard endpoints ---
    path("api/me/venues/", MyVenuesListView.as_view(), name="me-venues"),
    path(
        "api/venues/<uuid:venue_id>/",
        VenueDetailView.as_view(),
        name="venue-detail",
    ),
    path(
        "api/venues/<uuid:venue_id>/ai-design/generate/",
        VenueAiDesignGenerateView.as_view(),
        name="venue-ai-design-generate",
    ),
    path(
        "api/venues/<uuid:venue_id>/ai-design/edit/",
        VenueAiDesignEditView.as_view(),
        name="venue-ai-design-edit",
    ),
    path(
        "api/venues/<uuid:venue_id>/ai-design/undo/",
        VenueAiDesignUndoView.as_view(),
        name="venue-ai-design-undo",
    ),
    path(
        "api/venues/<uuid:venue_id>/brand-design/",
        VenueBrandDesignView.as_view(),
        name="venue-brand-design",
    ),
    path(
        "api/venues/<uuid:venue_id>/location/",
        VenueLocationView.as_view(),
        name="venue-location",
    ),
    path(
        "api/venues/<uuid:venue_id>/wifi/",
        VenueWifiView.as_view(),
        name="venue-wifi",
    ),
    path(
        "api/venues/<uuid:venue_id>/loyalty-program/",
        LoyaltyProgramView.as_view(),
        name="venue-loyalty-program",
    ),
    path(
        "api/venues/<uuid:venue_id>/loyalty/wizard-suggest/",
        LoyaltyWizardSuggestView.as_view(),
        name="venue-loyalty-wizard-suggest",
    ),
    path(
        "api/venues/<uuid:venue_id>/stats/",
        VenueStatsView.as_view(),
        name="venue-stats",
    ),
    path(
        "api/venues/<uuid:venue_id>/results-summary/",
        VenueResultsSummaryView.as_view(),
        name="venue-results-summary",
    ),
    path(
        "api/venues/<uuid:venue_id>/notifications/",
        VenueNotificationsView.as_view(),
        name="venue-notifications",
    ),
    path(
        "api/venues/<uuid:venue_id>/team-audit/",
        TeamAuditLogListView.as_view(),
        name="venue-team-audit",
    ),
    path(
        "api/venues/<uuid:venue_id>/profile/",
        BusinessProfileView.as_view(),
        name="venue-biolink-profile",
    ),
    path(
        "api/venues/<uuid:venue_id>/profile-analytics/",
        ProfileAnalyticsView.as_view(),
        name="venue-biolink-analytics",
    ),
    path(
        "api/venues/<uuid:venue_id>/menu/import/extract/",
        MenuImportExtractView.as_view(),
        name="venue-menu-import-extract",
    ),
    path(
        "api/venues/<uuid:venue_id>/menu/import/commit/",
        MenuImportCommitView.as_view(),
        name="venue-menu-import-commit",
    ),
    path("api/venues/<uuid:venue_id>/", include(venue_router.urls)),
    # --- Platform Admin API ---
    path("api/admin/overview/", AdminOverviewView.as_view(), name="admin-overview"),
    path("api/admin/audit-logs/", AdminAuditFeedView.as_view(), name="admin-audit-logs"),
    path("api/admin/", include(platform_admin_router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
