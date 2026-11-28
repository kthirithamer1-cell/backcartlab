"""Layer 5 Performance Tests: Constant query count (zero N+1) on slow-phone public endpoints."""

import pytest
from django.urls import reverse

from tests.factories import (
    CategoryFactory,
    CategoryTranslationFactory,
    ItemFactory,
    ItemMediaFactory,
    ItemTranslationFactory,
    ItemVariantFactory,
    ItemVariantTranslationFactory,
    OpeningHourFactory,
    SectionMediaFactory,
    SiteSectionFactory,
    SiteSectionTranslationFactory,
)

pytestmark = [pytest.mark.performance, pytest.mark.integration, pytest.mark.django_db]


def test_public_menu_has_constant_query_count_no_n_plus_1(
    dual_tenants, anon_client, django_assert_max_num_queries
):
    a = dual_tenants.a

    # Seed 5 categories x 6 items = 30 items, each with translations, variants, and media
    for c_idx in range(5):
        cat = CategoryFactory(venue=a.venue, menu=a.menu, sort_order=c_idx)
        CategoryTranslationFactory(venue=a.venue, category=cat, lang="ar", name=f"قسم {c_idx}")
        for i_idx in range(6):
            item = ItemFactory(venue=a.venue, category=cat)
            ItemTranslationFactory(venue=a.venue, item=item, lang="ar", name=f"صنف {c_idx}-{i_idx}")
            var = ItemVariantFactory(venue=a.venue, item=item)
            ItemVariantTranslationFactory(venue=a.venue, variant=var, lang="ar", name="كبير")
            ItemMediaFactory(venue=a.venue, item=item)

    url = reverse("public-venue-menu", kwargs={"slug": a.venue.slug})

    # Must stay strictly bounded regardless of 30+ items (no N+1!)
    with django_assert_max_num_queries(14):
        resp = anon_client.get(f"{url}?lang=ar")

    assert resp.status_code == 200
    total_items = sum(
        len(cat["items"])
        for menu in resp.data["menus"]
        for cat in menu["categories"]
    )
    assert total_items >= 30


def test_public_site_has_constant_query_count_no_n_plus_1(
    dual_tenants, anon_client, django_assert_max_num_queries
):
    a = dual_tenants.a

    for s_idx in range(6):
        sec = SiteSectionFactory(venue=a.venue, sort_order=s_idx)
        SiteSectionTranslationFactory(venue=a.venue, section=sec, lang="ar", title=f"عنوان {s_idx}")
        SectionMediaFactory(venue=a.venue, section=sec)

    for day in range(7):
        OpeningHourFactory(venue=a.venue, weekday=day)

    url = reverse("public-venue-site", kwargs={"slug": a.venue.slug})

    with django_assert_max_num_queries(12):
        resp = anon_client.get(f"{url}?lang=ar")

    assert resp.status_code == 200
    assert len(resp.data["sections"]) >= 6
    assert len(resp.data["opening_hours"]) == 7
