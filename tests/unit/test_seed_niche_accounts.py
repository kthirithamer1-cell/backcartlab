"""Unit tests for the 10-niche showcase seed command configuration."""

from apps.core.management.commands.seed_niche_accounts import SHOWCASE_ACCOUNTS


def test_seed_niche_accounts_has_10_unique_niches():
    assert len(SHOWCASE_ACCOUNTS) == 10
    slugs = {item["slug"] for item in SHOWCASE_ACCOUNTS}
    emails = {item["email"] for item in SHOWCASE_ACCOUNTS}
    phones = {item["phone"] for item in SHOWCASE_ACCOUNTS}
    types = {item["business_type"] for item in SHOWCASE_ACCOUNTS}

    assert len(slugs) == 10
    assert len(emails) == 10
    assert len(phones) == 10
    assert types == {"restaurant", "business"}
