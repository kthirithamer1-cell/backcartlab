"""Seed 10 realistic Tunisian showcase accounts across cafés, restaurants, boutiques & services."""

from __future__ import annotations

import secrets
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.biolink.models import BusinessProfile, ProfileLink, ProfileOffer
from apps.core.design_views import save_venue_brand_design
from apps.core.models import Plan, SiteTheme, User, Venue, VenueMember
from apps.core.tenancy import platform_admin_db_context, tenant_db_context
from apps.loyalty.models import LoyaltyProgram, LoyaltyRewardTier
from apps.menu.models import (
    Category,
    CategoryTranslation,
    Item,
    ItemTranslation,
    Menu,
)
from apps.site_builder.models import VenueLink, VenueWifi
from apps.tracking.models import Tag

SHOWCASE_ACCOUNTS: list[dict] = [
    # --- 3 Cafés / Restaurants ---
    {
        "slug": "cafe-sidi-bou",
        "name": "Café des Arts",
        "business_type": "restaurant",
        "phone": "+21620000101",
        "email": "demo-cafe@cartlab.site",
        "wifi_ssid": "CafeDesArts_Guest",
        "brand_design": {
            "hub_style": "mediterranean",
            "card_radius": "pill",
            "header_style": "dark",
            "bg": "#F4F9FF",
            "surface": "#E8F2FF",
            "card": "#FFFFFF",
            "text": "#0F172A",
            "muted": "#475569",
            "accent": "#0284C7",
            "accent_hover": "#0369A1",
            "accent_soft": "#E0F2FE",
            "border": "#D8EAFE",
            "header_from": "#0369A1",
            "header_to": "#0EA5E9",
            "header_text": "#FFFFFF",
            "tagline_fr": "Vue mer à Sidi Bou Saïd · Thé aux pignons & douceurs tunisiennes.",
            "tagline_ar": "إطلالة ساحرة في سيدي بوسعيد · شاي بالبندق وحلويات تقليدية.",
            "hero_image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/35/Sidi_Bou_Said_Tunisia.jpg/1280px-Sidi_Bou_Said_Tunisia.jpg",
            "specialties": [
                {"emoji": "🍵", "label_fr": "Thé aux pignons", "label_ar": "شاي بالبندق"},
                {"emoji": "☕", "label_fr": "Café turc", "label_ar": "قهوة عربي"},
                {"emoji": "🍩", "label_fr": "Bambalouni chaud", "label_ar": "بمبالوني ساخن"},
            ],
        },
        "menu_items": [
            ("Boissons Chaudes", "Thé vert aux pignons", "4.50"),
            ("Boissons Chaudes", "Café turc à l'ancienne", "3.50"),
            ("Douceurs", "Bambalouni traditionnel", "3.00"),
            ("Jus Frais", "Citronnade fraîche maison", "5.00"),
        ],
        "rewards": [("Thé aux pignons offert", 100), ("Duo Café + Bambalouni", 200)],
    },
    {
        "slug": "dar-el-medina",
        "name": "Dar El Médina",
        "business_type": "restaurant",
        "phone": "+21620000102",
        "email": "demo-medina@cartlab.site",
        "wifi_ssid": "DarMedina_WiFi",
        "brand_design": {
            "hub_style": "mediterranean",
            "card_radius": "soft",
            "header_style": "dark",
            "bg": "#FAF4EE",
            "surface": "#F3E8DD",
            "card": "#FFFFFF",
            "text": "#1E1310",
            "muted": "#6D5952",
            "accent": "#9A3412",
            "accent_hover": "#7C2D12",
            "accent_soft": "#FFEDD5",
            "border": "#E8D9CA",
            "header_from": "#291813",
            "header_to": "#6E1122",
            "header_text": "#FDF9F5",
            "tagline_fr": "Cuisine tunisienne authentique au cœur de la Médina de Tunis.",
            "tagline_ar": "مطبخ تونسي أصيل في قلب المدينة العتيقة.",
            "hero_image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/87/Tunis_Medina_door.jpg/1280px-Tunis_Medina_door.jpg",
            "specialties": [
                {"emoji": "🍲", "label_fr": "Couscous maison", "label_ar": "كسكسي بالعلوش"},
                {"emoji": "🥟", "label_fr": "Brik croustillant", "label_ar": "بريك مقرمش"},
            ],
        },
        "menu_items": [
            ("Entrées", "Brik à l'œuf et au thon", "6.50"),
            ("Plats Tunisiens", "Couscous agneau traditionnel", "24.00"),
            ("Grillades", "Méchoui royal maison", "28.00"),
        ],
        "rewards": [("Brik ou entrée offerte", 120), ("Remise 15 DT sur l'addition", 300)],
    },
    {
        "slug": "carthage-lounge",
        "name": "Carthage Noir Lounge",
        "business_type": "restaurant",
        "phone": "+21620000103",
        "email": "demo-lounge@cartlab.site",
        "wifi_ssid": "CarthageLounge_VIP",
        "brand_design": {
            "hub_style": "dark_lounge",
            "card_radius": "soft",
            "header_style": "dark",
            "bg": "#0E0E11",
            "surface": "#18181D",
            "card": "#151519",
            "text": "#FAFAFA",
            "muted": "#A1A1AA",
            "accent": "#D4AF37",
            "accent_hover": "#B59024",
            "accent_soft": "#2B2411",
            "border": "#27272E",
            "header_from": "#18181F",
            "header_to": "#0B0B0E",
            "header_text": "#FAFAFA",
            "tagline_fr": "Soirées feutrées, cafés de spécialité & desserts signature.",
            "tagline_ar": "سهرات راقية، قهوة مختصة وحلويات فاخرة.",
            "specialties": [
                {"emoji": "☕", "label_fr": "Espresso Bar", "label_ar": "قهوة مختصة"},
                {"emoji": "🍰", "label_fr": "Desserts Chef", "label_ar": "حلويات فاخرة"},
            ],
        },
        "menu_items": [
            ("Coffee Bar", "Caramel Macchiato Signature", "7.50"),
            ("Mocktails", "Mojito Passion Carthage", "11.00"),
            ("Desserts", "Tiramisu Maison", "12.00"),
        ],
        "rewards": [("Café signature offert", 100), ("Mocktail VIP offert", 220)],
    },
    # --- 7 Mini-Websites / Boutiques ---
    {
        "slug": "maison-jasmin",
        "name": "Maison Jasmin Boutique",
        "business_type": "business",
        "phone": "+21620000104",
        "email": "demo-boutique@cartlab.site",
        "niche": "fashion",
        "template": "creative",
        "primary_color": "#E11D48",
        "background_color": "#FFF7F5",
        "font_family": "serif",
        "button_style": "pill",
        "tagline": "Prêt-à-porter féminin & accessoires chic à La Marsa.",
        "about": "Collections limitées, tissus fluides et pièces artisanales tunisiennes livrées partout en Tunisie.",
        "cta_label": "Commander sur WhatsApp",
        "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/70/Jasmine_flowers_in_Tunisia.jpg/1280px-Jasmine_flowers_in_Tunisia.jpg",
        "offers": [
            ("Robe Lin Méditerranée", "Coupe fluide, fabriquée en Tunisie", "145.00"),
            ("Sac Cuir Artisanal", "Cuir véritable cousu main", "180.00"),
            ("Foulard Soie Jasmin", "Édition limitée printemps-été", "55.00"),
        ],
        "rewards": [("Bon d'achat 20 DT", 150), ("Accessoire offert", 250)],
    },
    {
        "slug": "atelier-barber",
        "name": "Atelier Barber & Care",
        "business_type": "business",
        "phone": "+21620000105",
        "email": "demo-barber@cartlab.site",
        "niche": "barber",
        "template": "modern",
        "primary_color": "#D4AF37",
        "background_color": "#0E0E11",
        "font_family": "modern",
        "button_style": "rounded",
        "tagline": "Coupes précises, taille de barbe & soins homme VIP.",
        "about": "Votre salon masculin haut de gamme au Lac 2. Réservez votre créneau en 1 clic.",
        "cta_label": "Réserver mon créneau",
        "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/45/A_small_cup_of_coffee.JPG/1280px-A_small_cup_of_coffee.JPG",
        "offers": [
            ("Coupe + Barbe Signature", "Shampoing, coupe ciseaux & serviette chaude", "35.00"),
            ("Soin Visage Charbon", "Nettoyage profond & hydratation", "45.00"),
            ("Pack VIP Complet", "Coupe, barbe, soin & coiffage", "65.00"),
        ],
        "rewards": [("Taille de barbe offerte", 100), ("Coupe VIP offerte", 220)],
    },
    {
        "slug": "bella-glow",
        "name": "Bella Glow Studio",
        "business_type": "business",
        "phone": "+21620000106",
        "email": "demo-beauty@cartlab.site",
        "niche": "beauty",
        "template": "creative",
        "primary_color": "#DB2777",
        "background_color": "#FFF5F8",
        "font_family": "serif",
        "button_style": "pill",
        "tagline": "Institut de beauté, onglerie & soins du visage à Menzah 6.",
        "about": "Prenez soin de vous dans une atmosphère douce et chaleureuse avec nos esthéticiennes certifiées.",
        "cta_label": "Prendre rendez-vous",
        "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/70/Jasmine_flowers_in_Tunisia.jpg/1280px-Jasmine_flowers_in_Tunisia.jpg",
        "offers": [
            ("Manucure Gel & Vernis", "Tenue 3 semaines + soin cuticules", "45.00"),
            ("Soin Éclat Hydrafacial", "Peau lumineuse dès la 1ère séance", "120.00"),
            ("Brushing & Soin Kératine", "Brillance intense et douceur", "55.00"),
        ],
        "rewards": [("Pose vernis offerte", 120), ("Soin visage -30%", 250)],
    },
    {
        "slug": "clinique-sourire",
        "name": "Cabinet Dr. Amine — Sourire",
        "business_type": "business",
        "phone": "+21620000107",
        "email": "demo-clinic@cartlab.site",
        "niche": "clinic",
        "template": "professional",
        "primary_color": "#0284C7",
        "background_color": "#F4F9FF",
        "font_family": "modern",
        "button_style": "rounded",
        "tagline": "Soins dentaires modernes, esthétique & suivi personnalisé.",
        "about": "Équipement dernière génération au Centre Urbain Nord. Prise de rendez-vous rapide par WhatsApp.",
        "cta_label": "Prendre RDV WhatsApp",
        "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/35/Sidi_Bou_Said_Tunisia.jpg/1280px-Sidi_Bou_Said_Tunisia.jpg",
        "offers": [
            ("Bilan & Détartrage Complet", "Ultrasons + polissage dentaire", "90.00"),
            ("Blanchiment Dentaire LED", "Résultat visible en 1 séance", "350.00"),
            ("Consultation Orthodontie", "Devis personnalisé et scanner 3D", "60.00"),
        ],
        "rewards": [("Kit hygiène dentaire offert", 100), ("Bilan annuel offert", 250)],
    },
    {
        "slug": "lella-bahia",
        "name": "Pâtisserie Lella Bahia",
        "business_type": "business",
        "phone": "+21620000108",
        "email": "demo-bakery@cartlab.site",
        "niche": "bakery",
        "template": "aurora",
        "primary_color": "#9A3412",
        "background_color": "#FAF4EE",
        "font_family": "serif",
        "button_style": "pill",
        "tagline": "Pâtisseries fines tunisiennes aux amandes & pistaches.",
        "about": "Savoir-faire artisanal transmis depuis 3 générations pour vos fêtes, mariages et cadeaux.",
        "cta_label": "Commander un coffret",
        "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/87/Tunis_Medina_door.jpg/1280px-Tunis_Medina_door.jpg",
        "offers": [
            ("Coffret Baklawa Pistache 1kg", "Pâte fine dorée et pistaches torréfiées", "95.00"),
            ("Assortiment Kaak Warka & Samsa", "Boîte dégustation 500g", "48.00"),
            ("Makroudh Kairouan Authentique", "Aux dattes Deglet Nour & miel", "28.00"),
        ],
        "rewards": [("Boîte dégustation 250g", 120), ("Coffret Fête -20%", 250)],
    },
    {
        "slug": "tunisia-tech",
        "name": "Tunisia Tech Store",
        "business_type": "business",
        "phone": "+21620000109",
        "email": "demo-tech@cartlab.site",
        "niche": "retail",
        "template": "minimal",
        "primary_color": "#1D4ED8",
        "background_color": "#FFFFFF",
        "font_family": "modern",
        "button_style": "rounded",
        "tagline": "Smartphones, accessoires originaux & réparation express.",
        "about": "Garantie officielle et livraison 24h sur le Grand Tunis et toute la Tunisie.",
        "cta_label": "Voir le stock sur WhatsApp",
        "cover_url": "",
        "offers": [
            ("Chargeur Rapide USB-C 45W", "Original garanti 12 mois", "69.00"),
            ("Écouteurs Sans Fil ANC", "Réduction de bruit active · 30h autonomie", "159.00"),
            ("Pack Protection Verre + Coque", "Pose offerte en boutique", "39.00"),
        ],
        "rewards": [("Verre trempé posé offert", 80), ("Bon d'achat 25 DT", 200)],
    },
    {
        "slug": "pulse-fitness",
        "name": "Pulse Fitness Club",
        "business_type": "business",
        "phone": "+21620000110",
        "email": "demo-fitness@cartlab.site",
        "niche": "fitness",
        "template": "modern",
        "primary_color": "#F97316",
        "background_color": "#111113",
        "font_family": "modern",
        "button_style": "sharp",
        "tagline": "Musculation, Cross-Training & Coaching personnalisé.",
        "about": "Ouvert 7j/7 de 06h à 23h à Ennasr. Première séance d'essai offerte !",
        "cta_label": "Réserver ma séance d'essai",
        "cover_url": "",
        "offers": [
            ("Abonnement Mensuel Illimité", "Accès plateau + cours collectifs", "110.00"),
            ("Séance Coaching Privé", "Programme sur mesure 1h", "50.00"),
            ("Pack Trimestre + Bilan InBody", "Suivi complet sur 3 mois", "290.00"),
        ],
        "rewards": [("Boisson protéinée offerte", 80), ("1 semaine d'accès offerte", 200)],
    },
]


class Command(BaseCommand):
    help = "Create 10 realistic Tunisian showcase accounts across cafés, restaurants, and mini-website niches."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="CartlabDemo2026!",
            help="Password assigned to newly created demo accounts.",
        )

    def handle(self, *args, **options):
        password: str = options["password"]

        with platform_admin_db_context():
            plan, _ = Plan.objects.get_or_create(
                code="pro",
                defaults={
                    "name": "Pro",
                    "price_monthly": Decimal("49.00"),
                    "max_venues": 5,
                    "features": {"loyalty": True, "biolink": True},
                },
            )
            theme, _ = SiteTheme.objects.get_or_create(
                code="classic",
                defaults={"name": "Médina Warm", "config": {}},
            )

        created_count = 0
        for spec in SHOWCASE_ACCOUNTS:
            with platform_admin_db_context():
                user, user_created = User.objects.get_or_create(
                    phone_e164=spec["phone"],
                    defaults={"email": spec["email"], "is_active": True},
                )
                if user_created:
                    user.set_password(password)
                    user.save(update_fields=["password"])

                venue, venue_created = Venue.objects.get_or_create(
                    slug=spec["slug"],
                    defaults={
                        "name": spec["name"],
                        "business_type": spec["business_type"],
                        "default_lang": "fr",
                        "theme": theme,
                        "plan": plan,
                        "status": Venue.Status.ACTIVE,
                    },
                )
                VenueMember.objects.get_or_create(
                    venue=venue,
                    user=user,
                    defaults={"role": VenueMember.Role.OWNER},
                )

            with tenant_db_context(venue.id):
                with transaction.atomic():
                    prog, _ = LoyaltyProgram.objects.get_or_create(
                        venue=venue,
                        defaults={
                            "is_active": True,
                            "mode": LoyaltyProgram.Mode.POINTS,
                            "points_per_visit": 10,
                            "points_per_purchase": 20,
                            "points_per_referral": 30,
                            "points_per_follow": 10,
                            "points_per_google_review": 15,
                        },
                    )
                    if not LoyaltyRewardTier.objects.for_venue(venue.id).exists():
                        for idx, (title_fr, cost) in enumerate(spec["rewards"]):
                            LoyaltyRewardTier.objects.create(
                                venue=venue,
                                title_fr=title_fr,
                                points_cost=cost,
                                sort_order=idx,
                                is_active=True,
                            )

                    if not Tag.objects.for_venue(venue.id).exists():
                        Tag.objects.create(
                            venue=venue,
                            code=f"DEMO-{secrets.token_hex(3).upper()}",
                            kind=Tag.Kind.QR,
                            table_label="Comptoir",
                        )

                    if spec["business_type"] == "restaurant":
                        save_venue_brand_design(venue, spec["brand_design"])
                        if spec.get("wifi_ssid"):
                            VenueWifi.objects.get_or_create(
                                venue=venue,
                                defaults={
                                    "ssid": spec["wifi_ssid"],
                                    "password": "",
                                    "security": VenueWifi.Security.NOPASS,
                                },
                            )
                        if not VenueLink.objects.for_venue(venue.id).exists():
                            VenueLink.objects.create(
                                venue=venue,
                                kind=VenueLink.Kind.INSTAGRAM,
                                url=f"https://instagram.com/{spec['slug']}",
                                sort_order=0,
                            )
                            VenueLink.objects.create(
                                venue=venue,
                                kind=VenueLink.Kind.GOOGLE_REVIEW,
                                url="https://maps.google.com",
                                sort_order=1,
                            )
                        if not Menu.objects.for_venue(venue.id).exists():
                            menu = Menu.objects.create(venue=venue, is_active=True)
                            cats: dict[str, Category] = {}
                            for c_idx, (cat_name, item_name, price) in enumerate(
                                spec["menu_items"]
                            ):
                                if cat_name not in cats:
                                    cat = Category.objects.create(
                                        venue=venue, menu=menu, sort_order=len(cats)
                                    )
                                    CategoryTranslation.objects.create(
                                        venue=venue,
                                        category=cat,
                                        lang="fr",
                                        name=cat_name,
                                    )
                                    cats[cat_name] = cat
                                item = Item.objects.create(
                                    venue=venue,
                                    category=cats[cat_name],
                                    price=Decimal(price),
                                    is_available=True,
                                    is_featured=(c_idx == 0),
                                )
                                ItemTranslation.objects.create(
                                    venue=venue,
                                    item=item,
                                    lang="fr",
                                    name=item_name,
                                    description="Préparé sur place avec des ingrédients frais.",
                                )
                    else:
                        BusinessProfile.objects.update_or_create(
                            venue=venue,
                            defaults={
                                "display_name": spec["name"],
                                "tagline": spec["tagline"],
                                "about": spec["about"],
                                "template": spec["template"],
                                "primary_color": spec["primary_color"],
                                "background_color": spec["background_color"],
                                "font_family": spec["font_family"],
                                "button_style": spec["button_style"],
                                "business_niche": spec["niche"],
                                "phone": spec["phone"],
                                "whatsapp": spec["phone"],
                                "email": spec["email"],
                                "cta_label": spec["cta_label"],
                                "cover_url": spec["cover_url"],
                                "show_offers": True,
                                "show_loyalty": True,
                                "show_hours": True,
                                "show_location": True,
                            },
                        )
                        if not ProfileLink.objects.for_venue(venue.id).exists():
                            ProfileLink.objects.create(
                                venue=venue,
                                platform=ProfileLink.Platform.INSTAGRAM,
                                label="Suivez-nous sur Instagram",
                                url=f"https://instagram.com/{spec['slug']}",
                                sort_order=0,
                            )
                            ProfileLink.objects.create(
                                venue=venue,
                                platform=ProfileLink.Platform.FACEBOOK,
                                label="Notre page Facebook",
                                url=f"https://facebook.com/{spec['slug']}",
                                sort_order=1,
                            )
                            ProfileLink.objects.create(
                                venue=venue,
                                platform=ProfileLink.Platform.MAPS,
                                label="Avis Google Maps",
                                url="https://maps.google.com",
                                sort_order=2,
                            )
                        if not ProfileOffer.objects.for_venue(venue.id).exists():
                            for o_idx, (title, desc, price) in enumerate(spec["offers"]):
                                ProfileOffer.objects.create(
                                    venue=venue,
                                    title=title,
                                    description=desc,
                                    price=Decimal(price),
                                    sort_order=o_idx,
                                    is_available=True,
                                )

            if venue_created:
                created_count += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"[OK] {spec['name']} ({spec['business_type']}) -> /{spec['slug']} | {spec['email']}"
                )
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done! {len(SHOWCASE_ACCOUNTS)} showcase accounts ready ({created_count} newly created). Password: {password}"
            )
        )
