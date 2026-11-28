"""Idempotent seed command for default ScanQR subscription Plans and SiteThemes."""

from decimal import Decimal

from django.core.management.base import BaseCommand

from apps.core.models import Plan, SiteTheme

DEFAULT_PLANS = [
    {
        "code": "starter",
        "name": "Starter",
        "price_monthly": Decimal("149.00"),
        "max_venues": 1,
        "features": {
            "menu": True,
            "one_page_site": True,
            "qr_nfc": True,
            "guest_wifi": True,
        },
    },
    {
        "code": "business",
        "name": "Business",
        "price_monthly": Decimal("299.00"),
        "max_venues": 1,
        "features": {
            "menu": True,
            "one_page_site": True,
            "qr_nfc": True,
            "guest_wifi": True,
            "loyalty_points": True,
            "qr_marketing": True,
            "private_feedback": True,
            "analytics": True,
        },
    },
    {
        "code": "premium",
        "name": "Premium",
        "price_monthly": Decimal("499.00"),
        "max_venues": 3,
        "features": {
            "menu": True,
            "one_page_site": True,
            "qr_nfc": True,
            "guest_wifi": True,
            "loyalty_points": True,
            "referrals": True,
            "qr_marketing": True,
            "private_feedback": True,
            "table_ordering": True,
            "kitchen_screen": True,
            "advanced_insights": True,
        },
    },
]

DEFAULT_THEMES = [
    {
        "code": "theme_1",
        "name": "Theme 1",
        "config": {
            "description": "Design moderne blanc pur & corail, grille 2 colonnes, fiche plat & panier épuré.",
            "badge": "Recommandé",
            "bg": "#FFFFFF",
            "surface": "#F8F8FA",
            "card": "#FFFFFF",
            "text": "#18181B",
            "muted": "#8E8E93",
            "accent": "#F25C43",
            "accent_hover": "#DC472E",
            "accent_soft": "#FFF2F0",
            "border": "#F0F0F4",
            "header_bg": "#FFFFFF",
            "header_text": "#18181B",
            "header_style": "light",
            "layout": "grid",
            "font_ar": "Cairo",
        },
    },
    {
        "code": "fresh_bistro",
        "name": "Fresh Bistro",
        "config": {
            "description": "Blanc lumineux & corail moderne, grille 2 colonnes — idéal restaurants & cafés tendance.",
            "badge": "",
            "bg": "#F9FAFB",
            "surface": "#F3F4F6",
            "card": "#FFFFFF",
            "text": "#18181B",
            "muted": "#6B7280",
            "accent": "#F25C43",
            "accent_hover": "#DC472E",
            "accent_soft": "#FFF1EE",
            "border": "#ECEEF2",
            "header_bg": "#FFFFFF",
            "header_text": "#18181B",
            "header_style": "light",
            "layout": "grid",
            "font_ar": "Cairo",
        },
    },
    {
        "code": "classic",
        "name": "Médina Warm",
        "config": {
            "description": "Crème chaud, expresso & bordeaux — parfait pour salons de thé & restaurants traditionnels.",
            "badge": "",
            "bg": "#FAF4EE",
            "surface": "#F4EAE1",
            "card": "#FFFFFF",
            "text": "#1E1310",
            "muted": "#6D5952",
            "accent": "#6E1122",
            "accent_hover": "#570D1B",
            "accent_soft": "#F9EBEF",
            "border": "#E8DCD1",
            "header_bg": "#1E1310",
            "header_text": "#FDF9F5",
            "header_style": "dark",
            "layout": "list",
            "font_ar": "Cairo",
        },
    },
    {
        "code": "sidi_bou",
        "name": "Sidi Bou Saïd",
        "config": {
            "description": "Blanc pur & bleu méditerranéen — idéal cafés vue mer, terrasses & rooftops.",
            "badge": "",
            "bg": "#F7FAFF",
            "surface": "#EBF2FE",
            "card": "#FFFFFF",
            "text": "#0F172A",
            "muted": "#475569",
            "accent": "#1D4ED8",
            "accent_hover": "#1E40AF",
            "accent_soft": "#EFF6FF",
            "border": "#DBEAFE",
            "header_bg": "#1D4ED8",
            "header_text": "#FFFFFF",
            "header_style": "dark",
            "layout": "grid",
            "font_ar": "Cairo",
        },
    },
    {
        "code": "espresso_dark",
        "name": "Espresso Night",
        "config": {
            "description": "Noir charbon & or ambré — conçu pour coffee shops, lounges & soirées.",
            "badge": "",
            "bg": "#111113",
            "surface": "#1C1C20",
            "card": "#18181B",
            "text": "#FAFAFA",
            "muted": "#A1A1AA",
            "accent": "#F59E0B",
            "accent_hover": "#D97706",
            "accent_soft": "#2A2212",
            "border": "#27272A",
            "header_bg": "#18181B",
            "header_text": "#FAFAFA",
            "header_style": "dark",
            "layout": "grid",
            "font_ar": "Cairo",
        },
    },
    {
        "code": "garden_olive",
        "name": "Garden Olive",
        "config": {
            "description": "Lin doux, vert olive & terracotta — idéal pâtisseries, brunchs & jardins.",
            "badge": "",
            "bg": "#F6F7F2",
            "surface": "#ECEFE5",
            "card": "#FFFFFF",
            "text": "#1D2A24",
            "muted": "#5C6B63",
            "accent": "#2F5D50",
            "accent_hover": "#23473D",
            "accent_soft": "#E7F1ED",
            "border": "#DCE2D5",
            "header_bg": "#FFFFFF",
            "header_text": "#1D2A24",
            "header_style": "light",
            "layout": "grid",
            "font_ar": "Cairo",
        },
    },
]


class Command(BaseCommand):
    help = "Seed default Plans and SiteThemes idempotently."

    def handle(self, *args, **options):
        for plan_data in DEFAULT_PLANS:
            Plan.objects.update_or_create(
                code=plan_data["code"],
                defaults={
                    "name": plan_data["name"],
                    "price_monthly": plan_data["price_monthly"],
                    "max_venues": plan_data["max_venues"],
                    "features": plan_data["features"],
                },
            )
        for theme_data in DEFAULT_THEMES:
            SiteTheme.objects.update_or_create(
                code=theme_data["code"],
                defaults={
                    "name": theme_data["name"],
                    "config": theme_data["config"],
                },
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(DEFAULT_PLANS)} plans and {len(DEFAULT_THEMES)} themes."
            )
        )
