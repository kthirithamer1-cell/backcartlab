"""AI-powered unique per-venue Welcome Hub & brand design generator (0 DT, zero migrations)."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Venue
from apps.core.permissions import IsVenueOwner
from apps.core.views import TenantContextMixin
from apps.site_builder.models import SiteSection, SiteSectionTranslation

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
VALID_HUB_STYLES = {"mediterranean", "boutique", "dark_lounge", "bistro_fresh"}
VALID_CARD_RADII = {"pill", "soft", "sharp"}
VALID_HEADER_STYLES = {"light", "dark"}

DEFAULT_DESIGN: dict[str, Any] = {
    "hub_style": "bistro_fresh",
    "card_radius": "pill",
    "header_style": "light",
    "bg": "#FFFFFF",
    "surface": "#F8F8FA",
    "card": "#FFFFFF",
    "text": "#18181B",
    "muted": "#6B7280",
    "accent": "#F25C43",
    "accent_hover": "#DC472E",
    "accent_soft": "#FFF2F0",
    "border": "#F0F0F4",
    "header_from": "#FFFFFF",
    "header_to": "#FFF6F4",
    "header_text": "#18181B",
    "tagline_fr": "Bienvenue — découvrez notre carte et nos offres.",
    "tagline_ar": "مرحباً بكم — اكتشفوا قائمتنا وعروضنا المميزة.",
    "hero_image_url": "",
    "hero_image_prompt": "warm mediterranean cafe interior aesthetic sunlight photography",
    "specialties": [
        {"emoji": "🍽️", "label_fr": "Cuisine fraîche", "label_ar": "أطباق طازجة"},
        {"emoji": "☕", "label_fr": "Cafés & boissons", "label_ar": "قهوة ومشروبات"},
    ],
}

DESIGN_SYSTEM_PROMPT = """You are a senior hospitality brand designer for cafés and restaurants in Tunisia & MENA.
Given a venue name and description, return ONLY a valid JSON object (no markdown fences, no commentary) designing a unique mobile Welcome Hub & menu theme:
{
  "hub_style": "mediterranean" | "boutique" | "dark_lounge" | "bistro_fresh",
  "card_radius": "pill" | "soft" | "sharp",
  "header_style": "light" | "dark",
  "bg": "#RRGGBB",
  "surface": "#RRGGBB",
  "card": "#RRGGBB",
  "text": "#RRGGBB",
  "muted": "#RRGGBB",
  "accent": "#RRGGBB",
  "accent_hover": "#RRGGBB",
  "accent_soft": "#RRGGBB",
  "border": "#RRGGBB",
  "header_from": "#RRGGBB",
  "header_to": "#RRGGBB",
  "header_text": "#RRGGBB",
  "tagline_fr": "Short warm French tagline (max 85 chars)",
  "tagline_ar": "Short natural Arabic tagline (max 85 chars)",
  "hero_image_prompt": "Short English editorial photography prompt (8-14 words) describing the interior/terrace atmosphere and signature food of this venue (no text, no logos)",
  "specialties": [
    {"emoji": "☕", "label_fr": "Short FR label", "label_ar": "Short AR label"}
  ]
}
Rules:
- Ensure high contrast between text and bg/card, and between header_text and header_from/header_to.
- Include 3 to 4 specialties matching what the venue actually serves.
- Make each venue feel visually distinctive (coastal blues, warm terracotta, olive garden, dark espresso gold, modern coral, etc.)."""


def _safe_hex(val: Any, fallback: str) -> str:
    s = str(val or "").strip()
    return s if HEX_COLOR_RE.match(s) else fallback


def sanitize_brand_design(raw: Any) -> dict[str, Any]:
    """Strictly validate and sanitize AI or owner-supplied brand design JSON."""
    if not isinstance(raw, dict):
        return dict(DEFAULT_DESIGN)

    hub_style = str(raw.get("hub_style") or "").strip().lower()
    if hub_style not in VALID_HUB_STYLES:
        hub_style = DEFAULT_DESIGN["hub_style"]

    card_radius = str(raw.get("card_radius") or "").strip().lower()
    if card_radius not in VALID_CARD_RADII:
        card_radius = DEFAULT_DESIGN["card_radius"]

    header_style = str(raw.get("header_style") or "").strip().lower()
    if header_style not in VALID_HEADER_STYLES:
        header_style = "dark" if hub_style == "dark_lounge" else "light"

    specs_in = raw.get("specialties")
    specialties: list[dict[str, str]] = []
    if isinstance(specs_in, list):
        for item in specs_in[:4]:
            if not isinstance(item, dict):
                continue
            label_fr = str(item.get("label_fr") or "").strip()[:36]
            label_ar = str(item.get("label_ar") or "").strip()[:36]
            emoji = str(item.get("emoji") or "✨").strip()[:4] or "✨"
            if label_fr or label_ar:
                specialties.append(
                    {
                        "emoji": emoji,
                        "label_fr": label_fr or label_ar,
                        "label_ar": label_ar or label_fr,
                    }
                )
    if not specialties:
        specialties = list(DEFAULT_DESIGN["specialties"])

    hero_url = str(raw.get("hero_image_url") or "").strip()
    if not (
        hero_url.startswith("https://")
        or hero_url.startswith("http://127.0.0.1")
        or hero_url.startswith("http://localhost")
        or hero_url.startswith("/media/")
        or hero_url.startswith("/api/media/")
    ):
        hero_url = ""

    menu_header_url = str(raw.get("menu_header_image_url") or "").strip()
    if not (
        menu_header_url.startswith("https://")
        or menu_header_url.startswith("http://127.0.0.1")
        or menu_header_url.startswith("http://localhost")
        or menu_header_url.startswith("/media/")
        or menu_header_url.startswith("/api/media/")
    ):
        menu_header_url = ""

    return {
        "hub_style": hub_style,
        "card_radius": card_radius,
        "header_style": header_style,
        "bg": _safe_hex(raw.get("bg"), DEFAULT_DESIGN["bg"]),
        "surface": _safe_hex(raw.get("surface"), DEFAULT_DESIGN["surface"]),
        "card": _safe_hex(raw.get("card"), DEFAULT_DESIGN["card"]),
        "text": _safe_hex(raw.get("text"), DEFAULT_DESIGN["text"]),
        "muted": _safe_hex(raw.get("muted"), DEFAULT_DESIGN["muted"]),
        "accent": _safe_hex(raw.get("accent"), DEFAULT_DESIGN["accent"]),
        "accent_hover": _safe_hex(raw.get("accent_hover"), DEFAULT_DESIGN["accent_hover"]),
        "accent_soft": _safe_hex(raw.get("accent_soft"), DEFAULT_DESIGN["accent_soft"]),
        "border": _safe_hex(raw.get("border"), DEFAULT_DESIGN["border"]),
        "header_from": _safe_hex(raw.get("header_from"), DEFAULT_DESIGN["header_from"]),
        "header_to": _safe_hex(raw.get("header_to"), DEFAULT_DESIGN["header_to"]),
        "header_text": _safe_hex(raw.get("header_text"), DEFAULT_DESIGN["header_text"]),
        "tagline_fr": str(raw.get("tagline_fr") or DEFAULT_DESIGN["tagline_fr"]).strip()[:120],
        "tagline_ar": str(raw.get("tagline_ar") or DEFAULT_DESIGN["tagline_ar"]).strip()[:120],
        "hero_image_url": hero_url[:600],
        "menu_header_image_url": menu_header_url[:600],
        "hero_image_prompt": str(
            raw.get("hero_image_prompt") or DEFAULT_DESIGN["hero_image_prompt"]
        ).strip()[:180],
        "specialties": specialties,
    }


def _heuristic_brand_design(venue_name: str, description: str) -> dict[str, Any]:
    """Deterministic, zero-cost fallback when AI providers are unavailable."""
    lower = f"{venue_name} {description}".lower()

    if any(w in lower for w in ("mer", "plage", "sidi bou", "marsa", "rooftop", "sea", "coast", "بحر", "شاطئ")):
        return sanitize_brand_design(
            {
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
                "tagline_fr": "Fraîcheur méditerranéenne & moments d'exception au bord de l'eau.",
                "tagline_ar": "أجواء متوسطية منعشة ولحظات لا تُنسى بإطلالة ساحرة.",
                "specialties": [
                    {"emoji": "🌊", "label_fr": "Ambiance vue mer", "label_ar": "إطلالة بحرية"},
                    {"emoji": "☕", "label_fr": "Cafés & brunchs", "label_ar": "قهوة وفطور"},
                    {"emoji": "🍹", "label_fr": "Cocktails frais", "label_ar": "عصائر طازجة"},
                ],
            }
        )

    if any(w in lower for w in ("lounge", "chicha", "shisha", "nuit", "night", "bar", "espresso", "noir", "شيشة", "سهرة")):
        return sanitize_brand_design(
            {
                "hub_style": "dark_lounge",
                "card_radius": "soft",
                "header_style": "dark",
                "bg": "#0E0E11",
                "surface": "#18181D",
                "card": "#151519",
                "text": "#FAFAFA",
                "muted": "#A1A1AA",
                "accent": "#F59E0B",
                "accent_hover": "#D97706",
                "accent_soft": "#2B2111",
                "border": "#27272E",
                "header_from": "#18181F",
                "header_to": "#0B0B0E",
                "header_text": "#FAFAFA",
                "tagline_fr": "Ambiance feutrée, cafés d'exception & soirées mémorables.",
                "tagline_ar": "أجواء راقية، قهوة مختصة وسهرات لا تُنسى.",
                "specialties": [
                    {"emoji": "☕", "label_fr": "Espresso & Spécialités", "label_ar": "قهوة مختصة"},
                    {"emoji": "✨", "label_fr": "Ambiance Lounge", "label_ar": "أجواء لاونج"},
                    {"emoji": "🍰", "label_fr": "Douceurs & Desserts", "label_ar": "حلويات فاخرة"},
                ],
            }
        )

    if any(w in lower for w in ("médina", "medina", "traditionnel", "couscous", "brik", "dar", "tunisien", "تقليدي", "كسكسي")):
        return sanitize_brand_design(
            {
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
                "tagline_fr": "L'authenticité tunisienne, des saveurs généreuses faites maison.",
                "tagline_ar": "أصالة المطبخ التونسي ونكهات تقليدية محضّرة بحب.",
                "specialties": [
                    {"emoji": "🍲", "label_fr": "Plats tunisiens", "label_ar": "أطباق تونسية"},
                    {"emoji": "🍵", "label_fr": "Thé aux pignons", "label_ar": "شاي بالبندق"},
                    {"emoji": "🥟", "label_fr": "Entrées maison", "label_ar": "مقبلات منزلية"},
                ],
            }
        )

    if any(w in lower for w in ("brunch", "pâtisserie", "patisserie", "crêpe", "crepe", "jardin", "garden", "healthy", "salade", "فطور", "حلويات")):
        return sanitize_brand_design(
            {
                "hub_style": "boutique",
                "card_radius": "pill",
                "header_style": "light",
                "bg": "#F7F8F4",
                "surface": "#ECEFE5",
                "card": "#FFFFFF",
                "text": "#1D2A24",
                "muted": "#5C6B63",
                "accent": "#2F5D50",
                "accent_hover": "#23473D",
                "accent_soft": "#E6F2EE",
                "border": "#DCE3D5",
                "header_from": "#FFFFFF",
                "header_to": "#F1F5EC",
                "header_text": "#1D2A24",
                "tagline_fr": "Douceurs artisanales, brunchs gourmands & instants de détente.",
                "tagline_ar": "فطور صباحي مميز، حلويات فاخرة ولحظات هادئة.",
                "specialties": [
                    {"emoji": "🥐", "label_fr": "Brunch & Viennoiserie", "label_ar": "فطور ومعجنات"},
                    {"emoji": "🥞", "label_fr": "Crêpes & Gaufres", "label_ar": "كريب ووافل"},
                    {"emoji": "🍵", "label_fr": "Boissons artisanales", "label_ar": "مشروبات طازجة"},
                ],
            }
        )

    return sanitize_brand_design(
        {
            **DEFAULT_DESIGN,
            "tagline_fr": f"Bienvenue chez {venue_name} — saveurs fraîches et service rapide.",
            "tagline_ar": f"مرحباً بكم في {venue_name} — أطباق طازجة وخدمة سريعة.",
            "specialties": [
                {"emoji": "🍕", "label_fr": "Spécialités maison", "label_ar": "أطباق خاصة"},
                {"emoji": "🍔", "label_fr": "Fait à la commande", "label_ar": "محضّر طازجاً"},
                {"emoji": "🥤", "label_fr": "Boissons fraîches", "label_ar": "مشروبات منعشة"},
            ],
        }
    )


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                obj = json.loads(match.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _call_text_ai_chain(user_prompt: str) -> dict[str, Any] | None:
    """Call configured free LLM chain (Groq -> OpenRouter -> Gemini) for tiny JSON design."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile"),
                        "temperature": 0.6,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": DESIGN_SYSTEM_PROMPT},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "Cartlab.siteMenuApp/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parsed = _extract_json_object(data["choices"][0]["message"]["content"])
            if parsed:
                return parsed
        except Exception:
            pass

    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        try:
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": os.getenv("OPENROUTER_TEXT_MODEL", "google/gemma-3-27b-it:free"),
                        "temperature": 0.6,
                        "messages": [
                            {"role": "system", "content": DESIGN_SYSTEM_PROMPT},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {openrouter_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "Cartlab.siteMenuApp/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parsed = _extract_json_object(data["choices"][0]["message"]["content"])
            if parsed:
                return parsed
        except Exception:
            pass

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                data=json.dumps(
                    {
                        "contents": [
                            {
                                "parts": [
                                    {"text": f"{DESIGN_SYSTEM_PROMPT}\n\n{user_prompt}"}
                                ]
                            }
                        ],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.6,
                        },
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parsed = _extract_json_object(
                data["candidates"][0]["content"]["parts"][0]["text"]
            )
            if parsed:
                return parsed
        except Exception:
            pass

    return None


def get_venue_brand_design(venue: Venue) -> dict[str, Any] | None:
    """Read per-venue AI brand design JSON (RLS-scoped, zero DB migrations)."""
    raw_body = (
        SiteSectionTranslation.objects.for_venue(venue.id)
        .filter(section__type=SiteSection.Type.MENU, lang="_brand")
        .values_list("body", flat=True)
        .first()
    )
    if not raw_body:
        return None
    try:
        parsed = json.loads(raw_body)
        return sanitize_brand_design(parsed) if isinstance(parsed, dict) else None
    except Exception:
        return None


def save_venue_brand_design(venue: Venue, design: dict[str, Any]) -> dict[str, Any]:
    clean = sanitize_brand_design(design)
    section, _ = SiteSection.objects.for_venue(venue.id).get_or_create(
        venue=venue,
        type=SiteSection.Type.MENU,
        defaults={"sort_order": 0, "is_visible": False},
    )
    SiteSectionTranslation.objects.update_or_create(
        venue=venue,
        section=section,
        lang="_brand",
        defaults={"title": "brand_design", "body": json.dumps(clean, ensure_ascii=False)},
    )
    from apps.core.bundle_views import invalidate_public_venue_cache

    invalidate_public_venue_cache(venue.slug)
    return clean


def clear_venue_brand_design(venue: Venue) -> None:
    SiteSectionTranslation.objects.for_venue(venue.id).filter(
        section__type=SiteSection.Type.MENU,
        lang="_brand",
    ).delete()
    from apps.core.bundle_views import invalidate_public_venue_cache

    invalidate_public_venue_cache(venue.slug)


def _build_hero_image_candidates(
    venue_name: str, description: str, design: dict[str, Any]
) -> list[str]:
    """Build instant high-design atmospheric hero cover image options via Serper Google Images."""
    prompt = (
        design.get("hero_image_prompt")
        or f"{description[:120]} cafe restaurant interior aesthetic photography"
    )
    candidates: list[str] = []

    # 1. Google Images via Serper (instant high-res real hospitality photography)
    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    if serper_key:
        try:
            req = urllib.request.Request(
                "https://google.serper.dev/images",
                data=json.dumps(
                    {"q": f"{prompt} interior aesthetic", "num": 8}
                ).encode("utf-8"),
                headers={
                    "X-API-KEY": serper_key,
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (compatible; Cartlab.siteMenuApp/1.0)",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for img in data.get("images") or []:
                url = (img.get("imageUrl") or img.get("thumbnailUrl") or "").strip()
                if url.startswith("https://") and len(url) <= 580 and url not in candidates:
                    candidates.append(url)
                if len(candidates) >= 5:
                    break
        except Exception:
            pass

    # 2. Fallback: Wikimedia Commons atmospheric cafe/restaurant photos (100% free, fast)
    if len(candidates) < 3:
        hub_style = design.get("hub_style", "bistro_fresh")
        wiki_q = {
            "mediterranean": "Sidi Bou Said cafe terrace",
            "dark_lounge": "espresso coffee bar dark interior",
            "boutique": "cafe brunch croissants coffee table",
        }.get(hub_style, "modern restaurant cafe interior")
        try:
            params = urllib.parse.urlencode(
                {
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": "6",
                    "gsrsearch": wiki_q,
                    "gsrlimit": "6",
                    "prop": "imageinfo",
                    "iiprop": "url|mime",
                    "iiurlwidth": "1200",
                    "format": "json",
                }
            )
            req = urllib.request.Request(
                f"https://commons.wikimedia.org/w/api.php?{params}",
                headers={
                    "User-Agent": "Cartlab.siteMenuApp/1.0 (https://Cartlab.site.tn; contact@Cartlab.site.tn)"
                },
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for page in ((data.get("query") or {}).get("pages") or {}).values():
                info = (page.get("imageinfo") or [None])[0]
                if not info:
                    continue
                mime = (info.get("mime") or "").lower()
                if mime not in {"image/jpeg", "image/png", "image/webp"}:
                    continue
                url = (info.get("thumburl") or info.get("url") or "").strip()
                if url.startswith("https://") and url not in candidates:
                    candidates.append(url)
                if len(candidates) >= 5:
                    break
        except Exception:
            pass

    return candidates[:5]


class VenueAiDesignGenerateView(TenantContextMixin, APIView):
    """POST /api/venues/<venue_id>/ai-design/generate/"""

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        description = str(request.data.get("description") or "").strip()
        apply_now = bool(request.data.get("apply", False))
        if len(description) < 8:
            return Response(
                {
                    "detail": "Décrivez votre établissement en quelques mots (ambiance, spécialités...)."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_prompt = (
            f"Venue name: {self.venue.name}\n"
            f"Description & what they serve: {description[:600]}"
        )
        ai_raw = _call_text_ai_chain(user_prompt)
        design = (
            sanitize_brand_design(ai_raw)
            if ai_raw is not None
            else _heuristic_brand_design(self.venue.name, description)
        )

        hero_candidates = _build_hero_image_candidates(
            self.venue.name, description, design
        )
        if not design.get("hero_image_url") and hero_candidates:
            design["hero_image_url"] = hero_candidates[0]

        if apply_now:
            design = save_venue_brand_design(self.venue, design)

        return Response(
            {"design": design, "hero_candidates": hero_candidates},
            status=status.HTTP_200_OK,
        )


class VenueBrandDesignView(TenantContextMixin, APIView):
    """PUT/DELETE /api/venues/<venue_id>/brand-design/"""

    permission_classes = [IsVenueOwner]

    def put(self, request, venue_id=None):
        design_in = request.data.get("design") or request.data
        saved = save_venue_brand_design(self.venue, design_in)
        return Response({"design": saved}, status=status.HTTP_200_OK)

    def delete(self, request, venue_id=None):
        clear_venue_brand_design(self.venue)
        return Response(status=status.HTTP_204_NO_CONTENT)


class VenueAiDesignEditView(TenantContextMixin, APIView):
    """
    POST /api/venues/<uuid:venue_id>/ai-design/edit/
    Low-token AI & 0-token preset incremental design editor for a specific website
    (supports both `business` mini-sites and `restaurant` hubs).
    """

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        from django.core.cache import cache

        from apps.biolink.models import BusinessProfile
        from apps.biolink.views import get_or_create_profile, invalidate_public_profile_cache

        from .design_edit import (
            BIOLINK_EDIT_PROMPT,
            RESTAURANT_EDIT_PROMPT,
            call_compact_patch_ai,
            make_design_cache_key,
            match_zero_token_preset,
            sanitize_biolink_patch,
        )

        instruction = str(request.data.get("instruction") or "").strip()[:300]
        preset_id = str(request.data.get("preset") or "").strip() or None
        raw_patch = request.data.get("patch")
        apply_now = bool(request.data.get("apply", False))

        if not instruction and not preset_id and not isinstance(raw_patch, dict):
            return Response(
                {"detail": "Indiquez une instruction ou choisissez un style rapide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_business = self.venue.business_type == Venue.BusinessType.BUSINESS

        if is_business:
            profile = get_or_create_profile(self.venue)
            current = {
                "template": profile.template,
                "primary_color": profile.primary_color,
                "background_color": profile.background_color,
                "font_family": profile.font_family,
                "button_style": profile.button_style,
                "tagline": profile.tagline,
                "about": profile.about,
                "cta_label": profile.cta_label,
                "cover_url": profile.cover_url,
            }
        else:
            current = get_venue_brand_design(self.venue) or dict(DEFAULT_DESIGN)

        source = "preset"
        if isinstance(raw_patch, dict) and raw_patch:
            if is_business:
                patch = sanitize_biolink_patch(
                    raw_patch, current.get("background_color", "#FFFFFF")
                )
            else:
                merged = sanitize_brand_design({**current, **raw_patch})
                patch = {k: v for k, v in merged.items() if current.get(k) != v}
            source = "ai"
        else:
            patch = match_zero_token_preset(instruction, preset_id, is_business)

        if patch is None:
            cache_key = make_design_cache_key(str(self.venue_id), instruction, current)
            cached_patch = cache.get(cache_key)
            if isinstance(cached_patch, dict):
                patch = cached_patch
                source = "cache"
            else:
                rl_key = f"ai:design:rl:{self.venue_id}"
                hits = cache.get(rl_key, 0)
                if hits >= 15:
                    return Response(
                        {"detail": "Limite horaire IA atteinte (15/h). Utilisez un style rapide."},
                        status=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                cache.set(rl_key, hits + 1, timeout=3600)

                compact_prompt = (
                    f"Site: {self.venue.name} ({self.venue.business_type})\n"
                    f"Current: {json.dumps(current, ensure_ascii=False)}\n"
                    f"Request: {instruction}"
                )
                ai_raw = call_compact_patch_ai(
                    BIOLINK_EDIT_PROMPT if is_business else RESTAURANT_EDIT_PROMPT,
                    compact_prompt,
                )
                if is_business:
                    patch = sanitize_biolink_patch(
                        ai_raw, current.get("background_color", "#FFFFFF")
                    )
                else:
                    if ai_raw:
                        merged = sanitize_brand_design({**current, **ai_raw})
                        patch = {k: v for k, v in merged.items() if current.get(k) != v}
                    else:
                        patch = {}
                if not patch:
                    patch = match_zero_token_preset("moderne", None, is_business) or {}
                    source = "preset"
                else:
                    source = "ai"
                    cache.set(cache_key, patch, timeout=600)

        preview = {**current, **patch}

        banner_candidates: list[str] = []
        if not apply_now or source == "ai":
            banner_candidates = _build_hero_image_candidates(
                self.venue.name,
                instruction or self.venue.name,
                preview if not is_business else {"hub_style": "mediterranean"},
            )

        if apply_now and patch:
            cache.set(f"ai:design:undo:{self.venue_id}", current, timeout=3600)
            if is_business:
                for field, value in patch.items():
                    if hasattr(profile, field):
                        setattr(profile, field, value)
                profile.save()
                invalidate_public_profile_cache(self.venue.slug)
            else:
                save_venue_brand_design(self.venue, preview)

        return Response(
            {
                "business_type": self.venue.business_type,
                "source": source,
                "patch": patch,
                "preview": preview,
                "previous": current,
                "banner_candidates": banner_candidates,
                "applied": apply_now,
            },
            status=status.HTTP_200_OK,
        )


class VenueAiDesignUndoView(TenantContextMixin, APIView):
    """POST /api/venues/<uuid:venue_id>/ai-design/undo/ — 1-click revert."""

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        from django.core.cache import cache

        from apps.biolink.views import get_or_create_profile, invalidate_public_profile_cache

        previous = cache.get(f"ai:design:undo:{self.venue_id}")
        if not isinstance(previous, dict):
            return Response(
                {"detail": "Aucune modification précédente à restaurer."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if self.venue.business_type == Venue.BusinessType.BUSINESS:
            profile = get_or_create_profile(self.venue)
            for field, value in previous.items():
                if hasattr(profile, field):
                    setattr(profile, field, value)
            profile.save()
            invalidate_public_profile_cache(self.venue.slug)
        else:
            save_venue_brand_design(self.venue, previous)

        cache.delete(f"ai:design:undo:{self.venue_id}")
        return Response(
            {"detail": "Design précédent restauré.", "design": previous},
            status=status.HTTP_200_OK,
        )
