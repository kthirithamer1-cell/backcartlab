"""Layer 1 Unit Tests: Menu CSV/Text parser, Pasted JSON normalizer & Image URL security."""

import pytest
from rest_framework import serializers

from apps.menu.import_views import (
    MenuImportCommitSerializer,
    parse_csv_menu,
    parse_pasted_json_menu,
)

pytestmark = pytest.mark.unit


def test_parse_csv_menu_handles_headers_arabic_and_dt_prices():
    raw = """
    Catégorie, Nom FR, Nom AR, Prix, Description
    Plats, Couscous au poisson, كسكسي بالحوت, 24 DT, Poisson frais
    Plats, Ojja merguez, عجة مرقاز, "18,50 د.ت", Sauce épicée
    Boissons, Espresso, 4.50
    """
    categories = parse_csv_menu(raw)
    assert len(categories) == 2
    assert categories[0]["name_fr"] == "Plats"
    assert len(categories[0]["items"]) == 2
    assert categories[0]["items"][0]["price"] == "24.00"
    assert categories[0]["items"][0]["name_ar"] == "كسكسي بالحوت"
    assert categories[0]["items"][1]["price"] == "18.50"
    assert categories[1]["name_fr"] == "Boissons"
    assert categories[1]["items"][0]["price"] == "4.50"


def test_parse_pasted_json_menu_strips_fences_and_normalizes_dollar_prices():
    fenced = """```json
    {
      "categories": [
        {
          "name_fr": "Breakfast",
          "items": [
            {"name_fr": "Smoothie", "price": "$2.39", "description_fr": "Mango Pineapple"}
          ]
        }
      ]
    }
    ```"""
    categories = parse_pasted_json_menu(fenced)
    assert len(categories) == 1
    assert categories[0]["items"][0]["price"] == "2.39"


def test_parse_pasted_json_rejects_invalid_json():
    with pytest.raises(serializers.ValidationError):
        parse_pasted_json_menu("{not valid json")


def test_menu_import_commit_serializer_rejects_negative_price_and_xss_image_url():
    bad_price = MenuImportCommitSerializer(
        data={
            "categories": [
                {
                    "name_fr": "Plats",
                    "items": [{"name_fr": "", "name_ar": "", "price": "-5.00"}],
                }
            ]
        }
    )
    assert not bad_price.is_valid()

    bad_img = MenuImportCommitSerializer(
        data={
            "categories": [
                {
                    "name_fr": "Plats",
                    "items": [
                        {
                            "name_fr": "Burger",
                            "price": "15.00",
                            "image_url": "javascript:alert(1)",
                        }
                    ],
                }
            ]
        }
    )
    assert not bad_img.is_valid()

    good = MenuImportCommitSerializer(
        data={
            "categories": [
                {
                    "name_fr": "Plats",
                    "items": [
                        {
                            "name_fr": "Burger",
                            "price": "15.00",
                            "image_url": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=400",
                        }
                    ],
                }
            ]
        }
    )
    assert good.is_valid(), good.errors
