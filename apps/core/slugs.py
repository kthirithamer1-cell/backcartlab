"""Venue slug availability and alias history."""

from django.core.exceptions import ValidationError

from apps.core.models import Venue, VenueSlugHistory
from apps.core.tenancy import validate_venue_slug


def slug_unavailable_reason(slug: str, *, ignore_venue_id=None) -> str | None:
    """Return why `slug` cannot be used, or None when it is free."""
    try:
        validate_venue_slug(slug)
    except ValidationError as exc:
        return " ".join(exc.messages)

    venues = Venue.objects.filter(slug=slug)
    history = VenueSlugHistory.objects.filter(slug=slug)
    if ignore_venue_id is not None:
        venues = venues.exclude(pk=ignore_venue_id)
        # A business may reclaim one of its own previous slugs.
        history = history.exclude(venue_id=ignore_venue_id)
    if venues.exists() or history.exists():
        return "This subdomain is already taken."
    return None


def record_slug_replacement(venue: Venue, previous_slug: str) -> None:
    """Keep `previous_slug` as an alias of `venue` after the live slug changes."""
    if not previous_slug or previous_slug == venue.slug:
        return
    VenueSlugHistory.objects.filter(venue=venue, slug=venue.slug).delete()
    VenueSlugHistory.objects.get_or_create(venue=venue, slug=previous_slug)
    from apps.core.bundle_views import invalidate_public_venue_cache

    invalidate_public_venue_cache(previous_slug)
    invalidate_public_venue_cache(venue.slug)
