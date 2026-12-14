"""Low-token AI & 0-token preset design editor for specific websites (business & restaurant)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from typing import Any

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
VALID_BIOLINK_TEMPLATES = {"aurora", "minimal", "modern", "creative", "professional"}
VALID_BIOLINK_FONTS = {"sans", "serif", "modern"}
VALID_BIOLINK_BUTTONS = {"pill", "rounded", "sharp"}

BIOLINK_PRESETS: dict[str, dict[str, Any]] = {
    "sidi_bou": {
        "label": "Sidi Bou Saïd",
        "patch": {
            "template": "aurora",
            "primary_color": "#0284C7",
            "background_color": "#F4F9FF",
            "font_family": "sans",
            "button_style": "pill",
            "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/35/Sidi_Bou_Said_Tunisia.jpg/1280px-Sidi_Bou_Said_Tunisia.jpg",
        },
    },
    "carthage_gold": {
        "label": "Carthage Luxe Or",
        "patch": {
            "template": "modern",
            "primary_color": "#D4AF37",
            "background_color": "#0E0E11",
            "font_family": "modern",
            "button_style": "rounded",
            "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/45/A_small_cup_of_coffee.JPG/1280px-A_small_cup_of_coffee.JPG",
        },
    },
    "jasmin_rose": {
        "label": "Jasmin & Beauté",
        "patch": {
            "template": "creative",
            "primary_color": "#E11D48",
            "background_color": "#FFF7F5",
            "font_family": "serif",
            "button_style": "pill",
            "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/70/Jasmine_flowers_in_Tunisia.jpg/1280px-Jasmine_flowers_in_Tunisia.jpg",
        },
    },
    "medina_warm": {
        "label": "Médina Terracotta",
        "patch": {
            "template": "aurora",
            "primary_color": "#9A3412",
            "background_color": "#FAF4EE",
            "font_family": "serif",
            "button_style": "pill",
            "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/87/Tunis_Medina_door.jpg/1280px-Tunis_Medina_door.jpg",
        },
    },
    "lac_tech": {
        "label": "Berges du Lac Pro",
        "patch": {
            "template": "professional",
            "primary_color": "#1D4ED8",
            "background_color": "#F4F7FB",
            "font_family": "modern",
            "button_style": "rounded",
            "cover_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e5/Tunis_skyline.jpg/1280px-Tunis_skyline.jpg",
        },
    },
}

RESTAURANT_PRESETS: dict[str, dict[str, Any]] = {
    "sidi_bou": {
        "label": "Sidi Bou Saïd",
        "patch": {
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
            "hero_image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/35/Sidi_Bou_Said_Tunisia.jpg/1280px-Sidi_Bou_Said_Tunisia.jpg",
        },
    },
    "carthage_gold": {
        "label": "Carthage Luxe Or",
        "patch": {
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
            "hero_image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/45/A_small_cup_of_coffee.JPG/1280px-A_small_cup_of_coffee.JPG",
        },
    },
    "jasmin_rose": {
        "label": "Jasmin & Brunch",
        "patch": {
            "hub_style": "boutique",
            "card_radius": "pill",
            "header_style": "light",
            "bg": "#FFF8F6",
            "surface": "#FFEFE9",
            "card": "#FFFFFF",
            "text": "#2A151B",
            "muted": "#7A5B63",
            "accent": "#E11D48",
            "accent_hover": "#BE123C",
            "accent_soft": "#FFE4E6",
            "border": "#F5D0D6",
            "header_from": "#FFFFFF",
            "header_to": "#FFF1F2",
            "header_text": "#2A151B",
        },
    },
    "medina_warm": {
        "label": "Médina Terracotta",
        "patch": {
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
            "hero_image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/87/Tunis_Medina_door.jpg/1280px-Tunis_Medina_door.jpg",
        },
    },
    "lac_tech": {
        "label": "Berges du Lac Pro",
        "patch": {
            "hub_style": "bistro_fresh",
            "card_radius": "rounded",
            "header_style": "dark",
            "bg": "#F4F9FF",
            "surface": "#E8F2FF",
            "card": "#FFFFFF",
            "text": "#0F172A",
            "muted": "#475569",
            "accent": "#1D4ED8",
            "accent_hover": "#1E40AF",
            "accent_soft": "#DBEAFE",
            "border": "#D8EAFE",
            "header_from": "#1E3A8A",
            "header_to": "#2563EB",
            "header_text": "#FFFFFF",
        },
    },
}

const BIOLINK_EDIT_PROMPT = """You are an award-winning Dribbble UI/UX & brand designer specializing in Tunisian & Mediterranean mobile storefronts.
Craft an editorial, high-contrast, conversion-focused design patch. Return ONLY a compact JSON object with ONLY the fields to update:
Allowed keys:
- "template": "aurora" | "minimal" | "modern" | "creative" | "professional"
- "primary_color": "#RRGGBB" (bold, refined Dribbble accent—avoid muddy defaults)
- "background_color": "#RRGGBB" (clean off-white e.g. #FAF8F5/#F5F7FA or deep obsidian #0E0E11)
- "font_family": "sans" | "serif" | "modern" ("serif" for luxury/beauty/craft, "modern" for tech/agency/lounge)
- "button_style": "pill" | "rounded" | "sharp"
- "tagline": crisp, memorable French tagline (max 65 chars)
- "about": warm, trustworthy French bio tailored to Tunisia/local clients (max 180 chars)
- "cta_label": action-driven French CTA e.g. "Réserver sur WhatsApp" (max 32 chars)
Keep WCAG contrast >= 4.5:1. No markdown, JSON only."""

RESTAURANT_EDIT_PROMPT = """You are a senior Tunisian hospitality brand designer.
Return ONLY a compact JSON patch containing ONLY the fields to update for this restaurant hub:
Allowed keys:
- "hub_style": "mediterranean" | "boutique" | "dark_lounge" | "bistro_fresh"
- "card_radius": "pill" | "soft" | "sharp"
- "header_style": "light" | "dark"
- "bg": "#RRGGBB", "surface": "#RRGGBB", "card": "#RRGGBB", "text": "#RRGGBB", "muted": "#RRGGBB"
- "accent": "#RRGGBB", "accent_hover": "#RRGGBB", "accent_soft": "#RRGGBB", "border": "#RRGGBB"
- "header_from": "#RRGGBB", "header_to": "#RRGGBB", "header_text": "#RRGGBB"
- "tagline_fr": warm Tunisian hospitality French tagline (max 80 chars)
- "tagline_ar": natural Tunisian/Arabic hospitality tagline (max 80 chars)
Keep high contrast between text/bg and header_text/header_from. No markdown, JSON only."""


def _relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(hex1: str, hex2: str) -> float:
    l1, l2 = _relative_luminance(hex1), _relative_luminance(hex2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _safe_hex(val: Any) -> str | None:
    s = str(val or "").strip()
    return s if HEX_COLOR_RE.match(s) else None


def match_zero_token_preset(
    instruction: str,
    preset_id: str | None,
    is_business: bool,
) -> dict[str, Any] | None:
    presets = BIOLINK_PRESETS if is_business else RESTAURANT_PRESETS
    if preset_id and preset_id in presets:
        return dict(presets[preset_id]["patch"])

    text = instruction.strip().lower()
    if not text or len(text) > 75:
        return None

    # Skip fast-path when user explicitly asks for custom text/copywriting
    if any(w in text for w in ("texte", "bio", "description", "slogan", "cta", "bouton", "nom", "adapte")):
        return None

    if any(w in text for w in ("noir", "sombre", "dark", "luxe", "gold", "or", "carthage")):
        return dict(presets["carthage_gold"]["patch"])
    if any(w in text for w in ("sidi", "mer", "plage", "azur", "bleu", "méditerran", "mediter")):
        return dict(presets["sidi_bou"]["patch"])
    if any(w in text for w in ("beauté", "beaute", "rose", "mode", "salon", "coiffure", "jasmin")):
        return dict(presets["jasmin_rose"]["patch"])
    if any(w in text for w in ("chaud", "chaleureux", "médina", "medina", "terracotta", "café", "cafe")):
        return dict(presets["medina_warm"]["patch"])
    if any(w in text for w in ("tech", "pro", "moderne", "clinique", "agence", "lac", "minimal", "blanc")):
        return dict(presets["lac_tech"]["patch"])
    return None


def sanitize_biolink_patch(raw: Any, current_bg: str = "#FFFFFF") -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    patch: dict[str, Any] = {}
    tpl = str(raw.get("template") or "").strip().lower()
    if tpl in VALID_BIOLINK_TEMPLATES:
        patch["template"] = tpl

    font = str(raw.get("font_family") or "").strip().lower()
    if font in VALID_BIOLINK_FONTS:
        patch["font_family"] = font

    btn = str(raw.get("button_style") or "").strip().lower()
    if btn in VALID_BIOLINK_BUTTONS:
        patch["button_style"] = btn

    bg = _safe_hex(raw.get("background_color"))
    if bg:
        patch["background_color"] = bg
    effective_bg = patch.get("background_color") or (_safe_hex(current_bg) or "#FFFFFF")

    primary = _safe_hex(raw.get("primary_color"))
    if primary:
        if contrast_ratio(primary, effective_bg) < 2.2:
            primary = "#F59E0B" if _relative_luminance(effective_bg) < 0.35 else "#1E1310"
        patch["primary_color"] = primary

    for field, max_len in (("tagline", 160), ("about", 320), ("cta_label", 48)):
        val = str(raw.get(field) or "").strip()
        if val:
            patch[field] = val[:max_len]

    cover = str(raw.get("cover_url") or "").strip()
    if cover.startswith("https://") or cover.startswith("/media/") or cover.startswith("/api/media/"):
        patch["cover_url"] = cover[:500]

    return patch


def call_compact_patch_ai(system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
    """Call configured free LLM chain with low max_tokens for JSON patch."""
    from .design_views import _extract_json_object

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile"),
                        "temperature": 0.5,
                        "max_tokens": 350,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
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
                        "temperature": 0.5,
                        "max_tokens": 350,
                        "messages": [
                            {"role": "system", "content": system_prompt},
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
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.5,
                            "maxOutputTokens": 350,
                        },
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parsed = _extract_json_object(data["candidates"][0]["content"]["parts"][0]["text"])
            if parsed:
                return parsed
        except Exception:
            pass

    return None


def make_design_cache_key(venue_id: str, instruction: str, current_snapshot: dict[str, Any]) -> str:
    payload = json.dumps(
        {"i": instruction.strip().lower(), "c": current_snapshot},
        sort_keys=True,
        ensure_ascii=False,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return f"ai:design:edit:{venue_id}:{digest}"
