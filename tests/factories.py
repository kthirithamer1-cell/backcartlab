"""Factory-boy model factories for all 8 ScanQR domain apps."""

from datetime import date, time, timedelta
from decimal import Decimal

import factory
import uuid

from apps.billing.models import Invoice, Payment, Subscription
from apps.core.models import Plan, SiteTheme, User, Venue, VenueMember
from apps.loyalty.models import Customer, ItemRating, LoyaltyProgram, Reward, Visit
from apps.media_assets.models import Media
from apps.menu.models import (
    Category,
    CategoryTranslation,
    Item,
    ItemMedia,
    ItemTranslation,
    ItemVariant,
    ItemVariantTranslation,
    Menu,
)
from apps.orders.models import Order, OrderItem
from apps.site_builder.models import (
    OpeningHour,
    SectionMedia,
    SiteSection,
    SiteSectionTranslation,
    VenueLink,
    VenueLocation,
)
from apps.tracking.models import EngagementEvent, Scan, Tag


class PlanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Plan
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"plan-{n}")
    name = factory.Sequence(lambda n: f"Plan {n}")
    price_monthly = Decimal("199.00")
    max_venues = 1
    features = factory.LazyFunction(lambda: {"menu": True, "loyalty": True})


class SiteThemeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SiteTheme
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"theme-{n}")
    name = factory.Sequence(lambda n: f"Theme {n}")
    config = factory.LazyFunction(lambda: {"primary": "#111111"})


class VenueFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Venue

    slug = factory.Sequence(lambda n: f"cafe-test-{n}")
    name = factory.Sequence(lambda n: f"Cafe Test {n}")
    default_lang = "ar"
    timezone = "Africa/Casablanca"
    theme = factory.SubFactory(SiteThemeFactory)
    plan = factory.SubFactory(PlanFactory)
    status = Venue.Status.ACTIVE
    animations_enabled = True


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    phone_e164 = factory.Sequence(lambda n: f"+21260000{n:04d}")
    email = factory.Sequence(lambda n: f"user{n}@scanqr.test")
    is_platform_admin = False
    is_staff = False
    is_active = True

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        raw_password = extracted or "StrongPass!2026"
        self.set_password(raw_password)
        if create:
            self.save(update_fields=["password"])


class VenueMemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VenueMember

    venue = factory.SubFactory(VenueFactory)
    user = factory.SubFactory(UserFactory)
    role = VenueMember.Role.OWNER


class MediaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Media
        exclude = ("image_uuid",)

    venue = factory.SubFactory(VenueFactory)
    kind = Media.Kind.IMAGE

    image_uuid = factory.LazyFunction(lambda: uuid.uuid4().hex)

    storage_key = factory.LazyAttribute(
        lambda o: f"venues/{o.venue.id}/img-{o.image_uuid}/main.webp"
    )

    thumb_key = factory.LazyAttribute(
        lambda o: f"venues/{o.venue.id}/img-{o.image_uuid}/thumb.webp"
    )



class MenuFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Menu

    venue = factory.SubFactory(VenueFactory)
    name = factory.Sequence(lambda n: f"Main Menu {n}")
    is_active = True


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    venue = factory.LazyAttribute(lambda o: o.menu.venue)
    menu = factory.SubFactory(MenuFactory)
    sort_order = factory.Sequence(lambda n: n)


class CategoryTranslationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CategoryTranslation

    venue = factory.LazyAttribute(lambda o: o.category.venue)
    category = factory.SubFactory(CategoryFactory)
    lang = "ar"
    name = factory.Sequence(lambda n: f"مشروبات {n}")


class ItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Item

    venue = factory.LazyAttribute(lambda o: o.category.venue)
    category = factory.SubFactory(CategoryFactory)
    price = Decimal("25.00")
    is_available = True
    is_featured = False
    labels = factory.LazyFunction(lambda: ["hot"])


class ItemTranslationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ItemTranslation

    venue = factory.LazyAttribute(lambda o: o.item.venue)
    item = factory.SubFactory(ItemFactory)
    lang = "ar"
    name = factory.Sequence(lambda n: f"قهوة {n}")
    description = "وصف شهي"
    ingredients = "قهوة، حليب"


class ItemMediaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ItemMedia

    venue = factory.LazyAttribute(lambda o: o.item.venue)
    item = factory.SubFactory(ItemFactory)
    media = factory.SubFactory(MediaFactory, venue=factory.SelfAttribute("..venue"))
    is_primary = True


class ItemVariantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ItemVariant

    venue = factory.LazyAttribute(lambda o: o.item.venue)
    item = factory.SubFactory(ItemFactory)
    price = Decimal("32.00")


class ItemVariantTranslationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ItemVariantTranslation

    venue = factory.LazyAttribute(lambda o: o.variant.venue)
    variant = factory.SubFactory(ItemVariantFactory)
    lang = "ar"
    name = "كبير"


class SiteSectionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SiteSection

    venue = factory.SubFactory(VenueFactory)
    type = SiteSection.Type.HERO
    sort_order = factory.Sequence(lambda n: n)
    is_visible = True


class SiteSectionTranslationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SiteSectionTranslation

    venue = factory.LazyAttribute(lambda o: o.section.venue)
    section = factory.SubFactory(SiteSectionFactory)
    lang = "ar"
    title = "مرحبا بكم"
    body = "أفضل مقهى في المدينة"


class SectionMediaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SectionMedia

    venue = factory.LazyAttribute(lambda o: o.section.venue)
    section = factory.SubFactory(SiteSectionFactory)
    media = factory.SubFactory(MediaFactory, venue=factory.SelfAttribute("..venue"))
    sort_order = 0


class VenueLinkFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VenueLink

    venue = factory.SubFactory(VenueFactory)
    kind = "instagram"
    url = "https://instagram.com/cafe_test"


class VenueLocationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VenueLocation

    venue = factory.SubFactory(VenueFactory)
    address = "123 Boulevard Mohammed V"
    latitude = Decimal("33.573110")
    longitude = Decimal("-7.589843")


class OpeningHourFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OpeningHour

    venue = factory.SubFactory(VenueFactory)
    weekday = 1
    opens_at = time(8, 0)
    closes_at = time(23, 0)


class TagFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Tag

    venue = factory.SubFactory(VenueFactory)
    code = factory.Sequence(lambda n: f"TAG{n:04d}")
    kind = Tag.Kind.QR
    table_label = "Table 1"
    open_section = "menu"


class ScanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Scan

    venue = factory.LazyAttribute(lambda o: o.tag.venue if o.tag else VenueFactory())
    tag = factory.SubFactory(TagFactory)
    source = "qr"


class EngagementEventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EngagementEvent

    venue = factory.SubFactory(VenueFactory)
    kind = EngagementEvent.Kind.PAGE_VIEW


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    venue = factory.SubFactory(VenueFactory)
    phone_e164 = factory.Sequence(lambda n: f"+21265500{n:04d}")
    marketing_opt_in = True


class LoyaltyProgramFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = LoyaltyProgram

    venue = factory.SubFactory(VenueFactory)
    stamps_required = 3
    reward_text = "1 Free Espresso"


class VisitFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Visit

    venue = factory.LazyAttribute(lambda o: o.customer.venue)
    customer = factory.SubFactory(CustomerFactory)
    status = Visit.Status.PENDING


class RewardFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Reward

    venue = factory.LazyAttribute(lambda o: o.customer.venue)
    customer = factory.SubFactory(CustomerFactory)


class ItemRatingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ItemRating

    venue = factory.LazyAttribute(lambda o: o.item.venue)
    item = factory.SubFactory(ItemFactory)
    customer = factory.SubFactory(CustomerFactory, venue=factory.SelfAttribute("..venue"))
    rating = 5


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    venue = factory.SubFactory(VenueFactory)
    table_label = "T4"
    status = Order.Status.PENDING
    total = Decimal("50.00")


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    venue = factory.LazyAttribute(lambda o: o.order.venue)
    order = factory.SubFactory(OrderFactory)
    item = factory.SubFactory(ItemFactory)
    name_snapshot = "Espresso"
    unit_price = Decimal("25.00")
    quantity = 2


class SubscriptionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Subscription

    venue = factory.SubFactory(VenueFactory)
    plan = factory.SubFactory(PlanFactory)
    status = Subscription.Status.ACTIVE
    current_period_end = factory.LazyFunction(lambda: date.today() + timedelta(days=30))


class InvoiceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Invoice

    venue = factory.SubFactory(VenueFactory)
    subscription = factory.SubFactory(
        SubscriptionFactory, venue=factory.SelfAttribute("..venue")
    )
    invoice_no = factory.Sequence(lambda n: f"INV-2026-{n:04d}")
    amount = Decimal("299.00")
    status = Invoice.Status.UNPAID


class PaymentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Payment

    venue = factory.LazyAttribute(lambda o: o.invoice.venue)
    invoice = factory.SubFactory(InvoiceFactory)
    amount = Decimal("299.00")
    method = Payment.Method.CASH
    receipt_no = factory.Sequence(lambda n: f"RCPT-2026-{n:04d}")
    received_by = factory.SubFactory(UserFactory, is_platform_admin=True)
