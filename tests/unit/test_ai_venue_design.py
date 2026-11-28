"""Unit tests for AI brand design sanitization & heuristic fallback."""

from apps.core.design_views import (
    DEFAULT_DESIGN,
    _heuristic_brand_design,
    sanitize_brand_design,
)


def test_sanitize_brand_design_rejects_invalid_hex_and_xss():
    dirty = {
        "hub_style": "<script>alert(1)</script>",
        "card_radius": "invalid",
        "bg": "javascript:alert(1)",
        "accent": "#12AB34",
        "tagline_fr": "  Café vue mer  ",
        "specialties": [
            {"emoji": "🌊", "label_fr": "Vue mer", "label_ar": "إطلالة بحرية"},
        ],
    }
    clean = sanitize_brand_design(dirty)
    assert clean["hub_style"] == DEFAULT_DESIGN["hub_style"]
    assert clean["card_radius"] == DEFAULT_DESIGN["card_radius"]
    assert clean["bg"] == DEFAULT_DESIGN["bg"]
    assert clean["accent"] == "#12AB34"
    assert clean["tagline_fr"] == "Café vue mer"
    assert len(clean["specialties"]) == 1


def test_heuristic_brand_design_adapts_to_venue_vibe():
    seaside = _heuristic_brand_design("Café La Marsa", "Vue mer et brunchs")
    assert seaside["hub_style"] == "mediterranean"
    assert seaside["accent"] == "#0284C7"

    lounge = _heuristic_brand_design("Noir Lounge", "Chicha et espresso de nuit")
    assert lounge["hub_style"] == "dark_lounge"
    assert lounge["accent"] == "#F59E0B"
