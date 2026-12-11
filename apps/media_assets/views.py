import base64
import ipaddress
import json
import logging
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from django.conf import settings

logger = logging.getLogger("scanqr.media")
from django.db import transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.views import TenantContextMixin
from apps.menu.models import Item, ItemMedia

from .models import Media
from .serializers import MediaSerializer

ALLOWED_MIME_EXT = {
    "image/webp": "webp",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
}
MAX_UPLOAD_BYTES = 3 * 1024 * 1024  # 3 MB cap

TUNISIAN_DISH_KEYWORDS = {
    "brik",
    "ojja",
    "lablabi",
    "couscous",
    "makloub",
    "mlawi",
    "mechouia",
    "méchouia",
    "fricasse",
    "fricassé",
    "bambalouni",
    "kafteji",
    "chakchouka",
    "kamounia",
    "mloukhia",
    "chicha",
    "pignons",
    "zrir",
    "assida",
    "makroudh",
    "tajine",
    "chorba",
}


def build_recipe_search_query(raw_query: str, recipe_mode: bool = True) -> str:
    """Append 'recette' (and 'tunisienne' for Tunisian staples) for clean plated dish results."""
    clean = " ".join((raw_query or "").strip().split())
    if not clean:
        return ""
    if not recipe_mode:
        return clean
    lower = clean.lower()
    has_recipe_word = any(w in lower for w in ("recette", "recipe", "وصفة"))
    is_tunisian = any(kw in lower for kw in TUNISIAN_DISH_KEYWORDS)
    parts = [clean]
    if is_tunisian and "tunisi" not in lower:
        parts.append("tunisienne")
    if not has_recipe_word:
        parts.append("recette")
    return " ".join(parts)


def _is_safe_public_https_url(url: str) -> bool:
    """SSRF guard: allow only public HTTPS URLs (block private/loopback/link-local IPs)."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return False
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
            ):
                return False
        except ValueError:
            return False
    return True


def _download_remote_image(url: str) -> tuple[bytes, str]:
    """Download a public HTTPS image safely with size and MIME validation."""
    if not _is_safe_public_https_url(url):
        raise ValueError("URL non autorisée.")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Cartlab.siteBot/1.0)",
            "Accept": "image/webp,image/jpeg,image/png,image/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        content_type = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type not in ALLOWED_MIME_EXT:
            raise ValueError("Format d'image non supporté.")
        raw = resp.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ValueError("Image trop volumineuse (max 3 Mo).")
        if not raw:
            raise ValueError("Image vide.")
        return raw, content_type


def _search_serper_google_images(recipe_query: str) -> list[dict]:
    api_key = os.getenv("SERPER_API_KEY", "").strip()
    if not api_key:
        return []
    req = urllib.request.Request(
        "https://google.serper.dev/images",
        data=json.dumps(
            {"q": recipe_query, "gl": "tn", "hl": "fr", "num": 12}
        ).encode("utf-8"),
        headers={
            "X-API-KEY": api_key,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; Cartlab.siteMenuApp/1.0)",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []

    out = []
    for img in data.get("images") or []:
        thumb = (img.get("thumbnailUrl") or "").strip()
        full = (img.get("imageUrl") or "").strip()
        if not (thumb.startswith("https://") or full.startswith("https://")):
            continue
        out.append(
            {
                "title": str(img.get("title") or "")[:120],
                "thumb_url": thumb or full,
                "full_url": full or thumb,
                "source": "recipe",
            }
        )
    return out


def _search_openverse(query: str) -> list[dict]:
    """100% free, no-key Creative Commons photo search (Flickr, Wikimedia, etc.)."""
    params = urllib.parse.urlencode(
        {
            "q": f"{query.strip()} food",
            "page_size": "12",
            "mature": "false",
        }
    )
    req = urllib.request.Request(
        f"https://api.openverse.org/v1/images/?{params}",
        headers={
            "User-Agent": "Cartlab.siteMenuApp/1.0 (https://Cartlab.site.tn; contact@Cartlab.site.tn)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []

    out = []
    for item in data.get("results") or []:
        thumb = (item.get("thumbnail") or "").strip()
        full = (item.get("url") or "").strip()
        if not (thumb.startswith("https://") or full.startswith("https://")):
            continue
        out.append(
            {
                "title": str(item.get("title") or "")[:120],
                "thumb_url": thumb or full,
                "full_url": full or thumb,
                "source": "openverse",
            }
        )
    return out


def _search_themealdb(base_query: str) -> list[dict]:
    clean = base_query.strip()
    if not clean:
        return []

    candidates = [clean]
    first_word = clean.split()[0]
    if len(first_word) >= 3 and first_word.lower() != clean.lower():
        candidates.append(first_word)

    for candidate in candidates:
        q = urllib.parse.quote(candidate)
        req = urllib.request.Request(
            f"https://www.themealdb.com/api/json/v1/1/search.php?s={q}",
            headers={"User-Agent": "Cartlab.siteMenuApp/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue

        meals = data.get("meals") or []
        if meals:
            out = []
            for meal in meals[:8]:
                thumb = (meal.get("strMealThumb") or "").strip()
                if thumb.startswith("https://"):
                    out.append(
                        {
                            "title": str(meal.get("strMeal") or "")[:120],
                            "thumb_url": f"{thumb}/preview",
                            "full_url": thumb,
                            "source": "recipe",
                        }
                    )
            if out:
                return out
    return []


def _search_wikimedia_commons(query: str) -> list[dict]:
    clean = query.strip()
    if not clean:
        return []

    candidates = [clean]
    first_word = clean.split()[0]
    if len(first_word) >= 3 and first_word.lower() != clean.lower():
        candidates.append(first_word)

    for candidate in candidates:
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": candidate,
                "gsrlimit": "12",
                "prop": "imageinfo",
                "iiprop": "url|mime",
                "iiurlwidth": "600",
                "format": "json",
            }
        )
        req = urllib.request.Request(
            f"https://commons.wikimedia.org/w/api.php?{params}",
            headers={
                "User-Agent": "Cartlab.siteMenuApp/1.0 (https://Cartlab.site.tn; contact@Cartlab.site.tn)"
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=7) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue

        pages = (data.get("query") or {}).get("pages") or {}
        out = []
        for page in pages.values():
            info = (page.get("imageinfo") or [None])[0]
            if not info:
                continue
            mime = (info.get("mime") or "").lower()
            if mime not in {"image/jpeg", "image/png", "image/webp"}:
                continue
            thumb = (info.get("thumburl") or info.get("url") or "").strip()
            if not thumb.startswith("https://"):
                continue
            out.append(
                {
                    "title": str(page.get("title") or "").replace("File:", "")[:120],
                    "thumb_url": thumb,
                    "full_url": thumb,
                    "source": "commons",
                }
            )
        if out:
            return out
    return []


def _upload_bytes_to_storage(
    rel_key: str, raw_bytes: bytes, mime_type: str, request
) -> str:
    """
    Upload compressed photo to Supabase Storage if configured;
    otherwise store locally under MEDIA_ROOT/venues/<venue_id>/... in local dev.
    """
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "menu-media").strip() or "menu-media"

    if supabase_url and service_key:
        upload_url = f"{supabase_url}/storage/v1/object/{bucket}/{rel_key}"
        req = urllib.request.Request(
            upload_url,
            data=raw_bytes,
            headers={
                "Authorization": f"Bearer {service_key}",
                "apikey": service_key,
                "Content-Type": mime_type,
                "x-upsert": "true",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15):
                return f"{supabase_url}/storage/v1/object/public/{bucket}/{rel_key}"
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read(300).decode("utf-8", errors="ignore")
            except Exception:
                pass
            logger.warning(
                "Supabase storage upload HTTP %s for %s: %s", exc.code, rel_key, err_body
            )
            detail_suffix = f" — {err_body[:160]}" if err_body else ""
            raise serializers.ValidationError(
                {
                    "detail": (
                        f"Erreur stockage Supabase ({exc.code}) sur « {bucket} »{detail_suffix}. "
                        "Vérifiez que SUPABASE_SERVICE_ROLE_KEY est bien la clé service_role (secret) et que le bucket accepte les images."
                    )
                }
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning("Supabase storage connection error for %s: %s", rel_key, exc)
            if not settings.DEBUG or os.getenv("VERCEL"):
                raise serializers.ValidationError(
                    {"detail": "Impossible de joindre le stockage Supabase. Réessayez."}
                )

    if os.getenv("VERCEL"):
        raise serializers.ValidationError(
            {
                "detail": (
                    "Stockage média non configuré : ajoutez SUPABASE_URL et "
                    "SUPABASE_SERVICE_ROLE_KEY dans Vercel Environment Variables."
                )
            }
        )

    try:
        media_root = Path(getattr(settings, "MEDIA_ROOT", settings.BASE_DIR / "media"))
        dest = media_root / rel_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw_bytes)
        return f"{settings.MEDIA_URL}{rel_key}"
    except OSError as exc:
        logger.exception("Local media write failed for %s: %s", rel_key, exc)
        raise serializers.ValidationError(
            {"detail": f"Impossible d'enregistrer le fichier média localement ({exc})."}
        )


class MediaViewSet(TenantContextMixin, viewsets.ModelViewSet):
    """Venue-scoped media library (storage_key enforced under venues/<venue_id>/)."""

    queryset = Media.objects.order_by("-created_at")
    serializer_class = MediaSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    @action(detail=False, methods=["get"], url_path="search-food")
    def search_food(self, request, venue_id=None):
        """
        GET /api/venues/<venue_id>/media/search-food/?q=ojja&recipe=1

        Searches recipe-tagged food photos across:
        1. Google Images (if SERPER_API_KEY is configured — 2,500 free searches)
        2. TheMealDB (100% free plated recipe photos)
        3. Wikimedia Commons (100% free Tunisian & café dishes)
        """
        raw_q = str(request.query_params.get("q") or "").strip()
        recipe_mode = str(request.query_params.get("recipe", "1")).lower() not in {
            "0",
            "false",
            "no",
        }
        if not raw_q:
            return Response({"query": "", "recipe_query": "", "results": []})

        recipe_q = build_recipe_search_query(raw_q, recipe_mode=recipe_mode)

        combined: list[dict] = []
        seen_urls: set[str] = set()

        def _append(items: list[dict]):
            for it in items:
                key = it["full_url"]
                if key not in seen_urls:
                    seen_urls.add(key)
                    combined.append(it)

        _append(_search_serper_google_images(recipe_q))
        if len(combined) < 12:
            _append(_search_themealdb(raw_q))
        if len(combined) < 12:
            _append(_search_openverse(raw_q))
        if len(combined) < 12:
            _append(_search_wikimedia_commons(raw_q))

        return Response(
            {
                "query": raw_q,
                "recipe_query": recipe_q,
                "results": combined[:18],
            }
        )

    @action(detail=False, methods=["post"], url_path="save-from-url")
    def save_from_url(self, request, venue_id=None):
        """
        POST /api/venues/<venue_id>/media/save-from-url/

        Downloads a chosen recipe/food image safely (SSRF-protected) and saves a permanent
        copy under `venues/<venue_id>/items/<uuid>.<ext>` so it never breaks with 403 later.
        """
        full_url = str(request.data.get("url") or "").strip()
        thumb_url = str(request.data.get("thumb_url") or "").strip()
        item_id = request.data.get("item_id")
        alt_text = request.data.get("alt_text") or {}

        candidates = [u for u in (full_url, thumb_url) if u.startswith("https://")]
        if not candidates:
            return Response(
                {"detail": "URL HTTPS invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_bytes = None
        mime_type = None
        last_err = "Impossible de télécharger cette image."
        for candidate in candidates:
            try:
                raw_bytes, mime_type = _download_remote_image(candidate)
                break
            except Exception as exc:
                last_err = str(exc) or last_err

        if not raw_bytes or not mime_type:
            return Response(
                {"detail": f"Cette image bloque le téléchargement ({last_err}). Choisissez-en une autre."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ext = ALLOWED_MIME_EXT[mime_type]
        rel_key = f"venues/{self.venue_id}/items/{uuid.uuid4()}.{ext}"
        try:
            public_url = _upload_bytes_to_storage(rel_key, raw_bytes, mime_type, request)

            with transaction.atomic():
                media = Media.objects.create(
                    venue=self.venue,
                    kind=Media.Kind.IMAGE,
                    storage_key=public_url,
                    thumb_key=public_url,
                    alt_text=alt_text if isinstance(alt_text, dict) else {},
                )
                if item_id:
                    item = Item.objects.for_venue(self.venue_id).filter(id=item_id).first()
                    if item is None:
                        raise serializers.ValidationError(
                            {"item_id": "Item not found for this venue."}
                        )
                    ItemMedia.objects.for_venue(self.venue_id).filter(item=item).update(
                        is_primary=False
                    )
                    ItemMedia.objects.create(
                        venue=self.venue,
                        item=item,
                        media=media,
                        is_primary=True,
                    )
        except serializers.ValidationError:
            raise
        except Exception as exc:
            logger.exception("save_from_url failed for venue %s: %s", self.venue_id, exc)
            return Response(
                {"detail": f"Erreur lors de l'enregistrement de l'image ({exc.__class__.__name__})."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "id": str(media.id),
                "url": public_url,
                "storage_key": media.storage_key,
                "thumb_key": media.thumb_key,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="upload")
    def upload(self, request, venue_id=None):
        """
        POST /api/venues/<venue_id>/media/upload/

        Accepts a browser-compressed image (base64 WebP/JPG/PNG), stores it under
        `venues/<venue_id>/items/<uuid>.<ext>`, creates a `Media` record, and
        optionally attaches it as the primary photo of `item_id`.
        """
        image_b64 = str(request.data.get("image_base64") or "").strip()
        mime_type = str(request.data.get("mime_type") or "image/webp").strip().lower()
        item_id = request.data.get("item_id")
        alt_text = request.data.get("alt_text") or {}

        if mime_type not in ALLOWED_MIME_EXT:
            return Response(
                {"detail": "Format non supporté (JPG, PNG ou WebP uniquement)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not image_b64:
            return Response(
                {"detail": "Image manquante."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if "," in image_b64 and image_b64.startswith("data:"):
            image_b64 = image_b64.split(",", 1)[1]
        image_b64 = "".join(image_b64.split())

        try:
            raw_bytes = base64.b64decode(image_b64, validate=True)
        except Exception:
            return Response(
                {"detail": "Image encodée invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            return Response(
                {"detail": "Image trop volumineuse (max 3 Mo)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ext = ALLOWED_MIME_EXT[mime_type]
        rel_key = f"venues/{self.venue_id}/items/{uuid.uuid4()}.{ext}"
        try:
            public_url = _upload_bytes_to_storage(rel_key, raw_bytes, mime_type, request)

            with transaction.atomic():
                media = Media.objects.create(
                    venue=self.venue,
                    kind=Media.Kind.IMAGE,
                    storage_key=public_url,
                    thumb_key=public_url,
                    alt_text=alt_text if isinstance(alt_text, dict) else {},
                )

                if item_id:
                    item = Item.objects.for_venue(self.venue_id).filter(id=item_id).first()
                    if item is None:
                        raise serializers.ValidationError(
                            {"item_id": "Item not found for this venue."}
                        )
                    ItemMedia.objects.for_venue(self.venue_id).filter(item=item).update(
                        is_primary=False
                    )
                    ItemMedia.objects.create(
                        venue=self.venue,
                        item=item,
                        media=media,
                        is_primary=True,
                    )
        except serializers.ValidationError:
            raise
        except Exception as exc:
            logger.exception("Media upload failed for venue %s: %s", self.venue_id, exc)
            return Response(
                {"detail": f"Erreur lors de l'envoi de l'image ({exc.__class__.__name__})."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "id": str(media.id),
                "url": public_url,
                "storage_key": media.storage_key,
                "thumb_key": media.thumb_key,
            },
            status=status.HTTP_201_CREATED,
        )
