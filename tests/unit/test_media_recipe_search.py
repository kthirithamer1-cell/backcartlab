"""Unit tests for recipe-tagged food photo search & SSRF URL guard."""

from apps.media_assets.views import (
    _is_safe_public_https_url,
    build_recipe_search_query,
)


def test_build_recipe_search_query_adds_tunisienne_and_recette():
    assert build_recipe_search_query("Ojja merguez") == "Ojja merguez tunisienne recette"
    assert build_recipe_search_query("Brik à l'œuf") == "Brik à l'œuf tunisienne recette"


def test_build_recipe_search_query_adds_recette_for_general_dishes():
    assert build_recipe_search_query("Crêpe chocolat") == "Crêpe chocolat recette"
    assert build_recipe_search_query("Pizza margherita recette") == "Pizza margherita recette"
    assert build_recipe_search_query("Espresso", recipe_mode=False) == "Espresso"


def test_ssrf_guard_blocks_http_and_local_hosts():
    assert _is_safe_public_https_url("http://example.com/a.jpg") is False
    assert _is_safe_public_https_url("https://localhost/a.jpg") is False
    assert _is_safe_public_https_url("https://127.0.0.1/a.jpg") is False
    assert _is_safe_public_https_url("file:///etc/passwd") is False
