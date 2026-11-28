"""Shared pytest fixtures: dual-tenant (Venue A vs Venue B) & authenticated DRF clients."""

from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from apps.core.models import VenueMember

from .factories import (
    CategoryFactory,
    CategoryTranslationFactory,
    CustomerFactory,
    InvoiceFactory,
    ItemFactory,
    ItemTranslationFactory,
    LoyaltyProgramFactory,
    MediaFactory,
    MenuFactory,
    PlanFactory,
    SiteSectionFactory,
    SiteThemeFactory,
    TagFactory,
    UserFactory,
    VenueFactory,
    VenueLinkFactory,
    VenueMemberFactory,
)


def _auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def anon_client() -> APIClient:
    return APIClient()


@pytest.fixture
def platform_admin(db):
    return UserFactory(is_platform_admin=True, is_staff=True)


@pytest.fixture
def admin_client(platform_admin) -> APIClient:
    return _auth_client(platform_admin)


@pytest.fixture
def dual_tenants(db):
    """
    Seeds two completely isolated venues (Venue A and Venue B) with:
    - owner, staff, authenticated clients
    - menu, category, item (with Arabic translation), media, section, link, tag
    - loyalty program, customer, invoice
    """
    plan = PlanFactory(code="growth", name="Growth")
    theme = SiteThemeFactory(code="classic", name="Classic")

    def _build_tenant(slug: str, name: str):
        venue = VenueFactory(slug=slug, name=name, plan=plan, theme=theme)
        owner = UserFactory()
        staff = UserFactory()
        VenueMemberFactory(venue=venue, user=owner, role=VenueMember.Role.OWNER)
        VenueMemberFactory(venue=venue, user=staff, role=VenueMember.Role.STAFF)

        menu = MenuFactory(venue=venue, name=f"{name} Menu")
        category = CategoryFactory(venue=venue, menu=menu)
        CategoryTranslationFactory(venue=venue, category=category, lang="ar", name="مشروبات")
        item = ItemFactory(venue=venue, category=category, price="25.00")
        ItemTranslationFactory(venue=venue, item=item, lang="ar", name=f"إسبريسو {slug}")
        media = MediaFactory(venue=venue)
        section = SiteSectionFactory(venue=venue)
        link = VenueLinkFactory(venue=venue)
        tag = TagFactory(venue=venue, code=f"TAG-{slug.upper()}")
        program = LoyaltyProgramFactory(venue=venue, stamps_required=2)
        customer = CustomerFactory(venue=venue)
        invoice = InvoiceFactory(venue=venue, amount="299.00")

        return SimpleNamespace(
            venue=venue,
            owner=owner,
            staff=staff,
            owner_client=_auth_client(owner),
            staff_client=_auth_client(staff),
            menu=menu,
            category=category,
            item=item,
            media=media,
            section=section,
            link=link,
            tag=tag,
            program=program,
            customer=customer,
            invoice=invoice,
        )

    return SimpleNamespace(
        a=_build_tenant("cafe-alpha", "Cafe Alpha"),
        b=_build_tenant("cafe-beta", "Cafe Beta"),
    )
