"""
Universal Menu Import API:
1. Multi-Provider Vision Router (Groq -> OpenRouter -> Gemini -> Local Ollama)
   using stdlib `urllib` (0 heavy packages, 0% Vercel CPU, automatic fallback).
2. Zero-API Pasted JSON mode (`raw_json` from any free AI chat).
3. Offline CSV / Text Paste parser.
4. Atomic Commit saving Categories + Items + FR/AR Translations + `Media` + `ItemMedia`.
"""

import csv
import io
import json
import os
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

from django.core.validators import URLValidator
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsVenueOwner
from apps.core.views import TenantContextMixin
from apps.media_assets.models import Media

from .models import (
    Category,
    CategoryTranslation,
    Item,
    ItemMedia,
    ItemTranslation,
    Menu,
)

ALLOWED_IMPORT_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}

MAX_BASE64_CHARS = 5_600_000  # ~4.1 MB decoded binary safety cap

EXTRACTION_PROMPT = """You are extracting a café or restaurant menu from a photo or PDF.
Return ONLY valid JSON with this exact structure (no markdown fences, no commentary):
{
  "categories": [
    {
      "name_fr": "Category name in French (or original Latin text)",
      "name_ar": "Category name in Arabic if present or translated cleanly, else empty string",
      "items": [
        {
          "name_fr": "Dish name in French/Latin",
          "name_ar": "Dish name in Arabic if present, else empty string",
          "price": "24.00",
          "description_fr": "Short description or ingredients if visible, else empty string",
          "labels": ["hot"]
        }
      ]
    }
  ]
}
Rules:
- Parse numeric prices cleanly (e.g. "24 DT" -> "24.00", "$7.99" -> "7.99", "7,5" -> "7.50"). If a price is missing, use "0.00".
- Ignore decorative banners, phone numbers, and delivery footers.
- Keep `labels` to short lowercase tags like "hot", "cold", "vegan", "spicy", "signature" (or []).
"""


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return cleaned


def _normalize_price(raw_price: str | int | float) -> str:
    cleaned = (
        str(raw_price)
        .upper()
        .replace("DT", "")
        .replace("TND", "")
        .replace("د.ت", "")
        .replace("$", "")
        .replace("€", "")
        .replace(",", ".")
        .strip()
    )
    try:
        return f"{max(Decimal('0.00'), Decimal(cleaned)):.2f}"
    except InvalidOperation:
        return "0.00"


def _normalize_categories(raw_categories: list) -> list[dict]:
    normalized: list[dict] = []
    for cat in raw_categories:
        if not isinstance(cat, dict):
            continue
        items_out = []
        for it in cat.get("items", []):
            if not isinstance(it, dict):
                continue
            name_fr = str(it.get("name_fr", "") or "").strip()
            name_ar = str(it.get("name_ar", "") or "").strip()
            if not name_fr and not name_ar:
                continue
            items_out.append(
                {
                    "name_fr": name_fr,
                    "name_ar": name_ar,
                    "price": _normalize_price(it.get("price", "0.00")),
                    "description_fr": str(it.get("description_fr", "") or "").strip(),
                    "labels": [
                        str(lbl).strip().lower()
                        for lbl in (it.get("labels") or [])
                        if str(lbl).strip()
                    ],
                    "image_url": str(it.get("image_url", "") or "").strip(),
                }
            )
        if items_out:
            normalized.append(
                {
                    "name_fr": str(cat.get("name_fr", "") or "").strip() or "Menu",
                    "name_ar": str(cat.get("name_ar", "") or "").strip(),
                    "items": items_out,
                }
            )
    return normalized


def parse_pasted_json_menu(raw_json: str) -> list[dict]:
    """Parse & normalize JSON pasted from free ChatGPT / Gemini / Claude web."""
    try:
        parsed = json.loads(_strip_json_fences(raw_json))
    except json.JSONDecodeError as exc:
        raise serializers.ValidationError(
            {"detail": f"JSON invalide: {exc.msg} (ligne {exc.lineno})."}
        ) from exc

    raw_categories = parsed.get("categories") if isinstance(parsed, dict) else parsed
    if not isinstance(raw_categories, list):
        raise serializers.ValidationError(
            {"detail": "Le JSON doit contenir une liste `categories`."}
        )
    categories = _normalize_categories(raw_categories)
    if not categories:
        raise serializers.ValidationError(
            {"detail": "Aucun plat valide trouvé dans le JSON collé."}
        )
    return categories


def parse_csv_menu(csv_text: str) -> list[dict]:
    """
    Parse simple CSV/text rows into normalized draft categories.
    Auto-detects `;` (French Excel) or `,` delimiter.
    """
    categories_map: dict[str, dict] = {}
    cleaned_text = csv_text.strip()
    first_line = cleaned_text.splitlines()[0] if cleaned_text else ""
    delimiter = (
        ";"
        if first_line.count(";") >= first_line.count(",") and ";" in first_line
        else ","
    )
    reader = csv.reader(
        io.StringIO(cleaned_text), delimiter=delimiter, skipinitialspace=True
    )

    for idx, row in enumerate(reader):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        if idx == 0 and cells[0].lower() in {"category", "categorie", "catégorie", "قسم"}:
            continue

        cat_name = cells[0] if len(cells) > 0 and cells[0] else "Menu"
        name_fr = cells[1] if len(cells) > 1 else ""
        if not name_fr:
            continue

        if len(cells) == 3:
            name_ar = ""
            raw_price = cells[2]
            desc_fr = ""
        else:
            name_ar = cells[2] if len(cells) > 2 else ""
            raw_price = cells[3] if len(cells) > 3 else "0"
            desc_fr = cells[4] if len(cells) > 4 else ""

        price_str = _normalize_price(raw_price)

        if cat_name not in categories_map:
            categories_map[cat_name] = {
                "name_fr": cat_name,
                "name_ar": "",
                "items": [],
            }
        categories_map[cat_name]["items"].append(
            {
                "name_fr": name_fr,
                "name_ar": name_ar,
                "price": price_str,
                "description_fr": desc_fr,
                "labels": [],
                "image_url": "",
            }
        )

    return list(categories_map.values())


def _call_openai_compatible_vision(
    endpoint: str,
    api_key: str,
    model: str,
    image_base64: str,
    mime_type: str,
) -> list[dict]:
    """Call OpenAI-compatible Vision API (Groq, OpenRouter, or Ollama)."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{image_base64}"
                        },
                    },
                ],
            }
        ],
    }

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    text_out = raw["choices"][0]["message"]["content"]
    return parse_pasted_json_menu(text_out)


def _call_gemini_vision(
    api_key: str, model: str, image_base64: str, mime_type: str
) -> list[dict]:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": EXTRACTION_PROMPT},
                    {"inlineData": {"mimeType": mime_type, "data": image_base64}},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    text_out = raw["candidates"][0]["content"]["parts"][0]["text"]
    return parse_pasted_json_menu(text_out)


def extract_menu_with_vision_chain(
    image_base64: str, mime_type: str
) -> tuple[str, list[dict]]:
    """
    Tries configured Vision providers in order (Groq -> OpenRouter -> Gemini -> Ollama),
    automatically falling back if one hits a free quota (HTTP 429) or error.
    """
    providers: list[tuple[str, callable]] = []

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key and mime_type != "application/pdf":
        groq_model = os.getenv(
            "GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"
        ).strip()
        providers.append(
            (
                "groq",
                lambda: _call_openai_compatible_vision(
                    "https://api.groq.com/openai/v1/chat/completions",
                    groq_key,
                    groq_model,
                    image_base64,
                    mime_type,
                ),
            )
        )

    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if openrouter_key and mime_type != "application/pdf":
        or_model = os.getenv(
            "OPENROUTER_VISION_MODEL", "google/gemma-3-27b-it:free"
        ).strip()
        providers.append(
            (
                "openrouter",
                lambda: _call_openai_compatible_vision(
                    "https://openrouter.ai/api/v1/chat/completions",
                    openrouter_key,
                    or_model,
                    image_base64,
                    mime_type,
                ),
            )
        )

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        providers.append(
            (
                "gemini",
                lambda: _call_gemini_vision(
                    gemini_key, gemini_model, image_base64, mime_type
                ),
            )
        )

    ollama_url = os.getenv("OLLAMA_URL", "").strip().rstrip("/")
    if ollama_url and mime_type != "application/pdf":
        ollama_model = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl").strip()
        providers.append(
            (
                "ollama",
                lambda: _call_openai_compatible_vision(
                    f"{ollama_url}/v1/chat/completions",
                    "",
                    ollama_model,
                    image_base64,
                    mime_type,
                ),
            )
        )

    if not providers:
        raise serializers.ValidationError(
            {
                "detail": (
                    "L'extraction IA n'est pas encore activée. "
                    "Utilisez l'onglet « Coller le texte » en attendant."
                )
            }
        )

    for _name, fn in providers:
        try:
            categories = fn()
            return "ai", categories
        except Exception:
            continue

    raise serializers.ValidationError(
        {
            "detail": (
                "L'IA n'a pas pu lire cette image pour le moment. "
                "Essayez une photo plus nette ou utilisez l'onglet « Coller le texte »."
            )
        }
    )


class DraftItemSerializer(serializers.Serializer):
    name_fr = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    name_ar = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.00")
    )
    description_fr = serializers.CharField(required=False, allow_blank=True, default="")
    labels = serializers.ListField(
        child=serializers.CharField(max_length=40),
        required=False,
        default=list,
    )
    image_url = serializers.CharField(
        max_length=1024,
        required=False,
        allow_blank=True,
        default="",
    )

    def validate_image_url(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        # Accept our own uploaded/saved relative media paths
        if cleaned.startswith(("/media/", "/api/media/", "venues/")):
            if ".." in cleaned:
                raise serializers.ValidationError("Chemin média invalide.")
            return cleaned
        # Otherwise require a safe http(s) URL
        URLValidator(schemes=["http", "https"])(cleaned)
        return cleaned

    def validate(self, attrs):
        if not attrs.get("name_fr", "").strip() and not attrs.get("name_ar", "").strip():
            raise serializers.ValidationError(
                "Each item needs at least name_fr or name_ar."
            )
        return attrs


class DraftCategorySerializer(serializers.Serializer):
    name_fr = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    name_ar = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    items = DraftItemSerializer(many=True, min_length=1)


class MenuImportCommitSerializer(serializers.Serializer):
    menu_name = serializers.CharField(
        max_length=160, required=False, default="Menu Principal"
    )
    categories = DraftCategorySerializer(many=True, min_length=1)


class MenuImportExtractView(TenantContextMixin, APIView):
    """
    POST /api/venues/<venue_id>/menu/import/extract/

    Supports:
    - `csv_text`: instant offline text/CSV paste
    - `image_base64` + `mime_type`: AI photo/PDF extraction
    """

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        csv_text = request.data.get("csv_text")
        if csv_text and isinstance(csv_text, str):
            categories = parse_csv_menu(csv_text)
            if not categories:
                return Response(
                    {"detail": "Aucune ligne valide détectée dans le texte."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response({"source": "text", "categories": categories})

        image_base64 = request.data.get("image_base64")
        mime_type = str(request.data.get("mime_type", "")).lower().strip()
        if not image_base64 or mime_type not in ALLOWED_IMPORT_MIME_TYPES:
            return Response(
                {
                    "detail": (
                        "Fournissez un texte ou une photo/PDF valide (JPG, PNG, WebP, PDF)."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(image_base64) > MAX_BASE64_CHARS:
            return Response(
                {"detail": "Fichier trop volumineux (max 4 Mo après compression)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        source, categories = extract_menu_with_vision_chain(image_base64, mime_type)
        return Response({"source": source, "categories": categories})


class MenuImportCommitView(TenantContextMixin, APIView):
    """
    POST /api/venues/<venue_id>/menu/import/commit/

    Atomically saves an owner-reviewed draft menu (categories + items + FR/AR translations + primary Media).
    """

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        ser = MenuImportCommitSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        with transaction.atomic():
            menu = Menu.objects.for_venue(self.venue_id).filter(is_active=True).first()
            if menu is None:
                menu = Menu.objects.create(
                    venue=self.venue,
                    name=data.get("menu_name") or "Menu Principal",
                    is_active=True,
                )

            existing_cat_count = Category.objects.for_venue(self.venue_id).count()
            categories_created = 0
            items_created = 0

            for idx, cat_data in enumerate(data["categories"], start=1):
                cat = Category.objects.create(
                    venue=self.venue,
                    menu=menu,
                    sort_order=existing_cat_count + idx,
                )
                categories_created += 1

                if cat_data.get("name_fr", "").strip():
                    CategoryTranslation.objects.create(
                        venue=self.venue,
                        category=cat,
                        lang="fr",
                        name=cat_data["name_fr"].strip(),
                    )
                if cat_data.get("name_ar", "").strip():
                    CategoryTranslation.objects.create(
                        venue=self.venue,
                        category=cat,
                        lang="ar",
                        name=cat_data["name_ar"].strip(),
                    )

                for item_data in cat_data["items"]:
                    item = Item.objects.create(
                        venue=self.venue,
                        category=cat,
                        price=item_data["price"],
                        is_available=True,
                        is_featured=False,
                        labels=[
                            lbl.strip().lower()
                            for lbl in item_data.get("labels", [])
                            if lbl.strip()
                        ],
                    )
                    items_created += 1

                    if item_data.get("name_fr", "").strip():
                        ItemTranslation.objects.create(
                            venue=self.venue,
                            item=item,
                            lang="fr",
                            name=item_data["name_fr"].strip(),
                            description=item_data.get("description_fr", "").strip(),
                        )
                    if item_data.get("name_ar", "").strip():
                        ItemTranslation.objects.create(
                            venue=self.venue,
                            item=item,
                            lang="ar",
                            name=item_data["name_ar"].strip(),
                            description=item_data.get("description_fr", "").strip(),
                        )

                    image_url = item_data.get("image_url", "").strip()
                    if image_url:
                        media = Media.objects.create(
                            venue=self.venue,
                            kind=Media.Kind.IMAGE,
                            storage_key=image_url,
                            thumb_key=image_url,
                            alt_text={
                                "fr": item_data.get("name_fr", ""),
                                "ar": item_data.get("name_ar", ""),
                            },
                        )
                        ItemMedia.objects.create(
                            venue=self.venue,
                            item=item,
                            media=media,
                            is_primary=True,
                        )

        from apps.core.bundle_views import invalidate_public_venue_cache

        invalidate_public_venue_cache(self.venue.slug)

        return Response(
            {
                "menu_id": str(menu.id),
                "categories_created": categories_created,
                "items_created": items_created,
            },
            status=status.HTTP_201_CREATED,
        )
