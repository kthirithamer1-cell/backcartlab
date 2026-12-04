from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncHour, TruncWeek
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Venue
from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.tenancy import platform_admin_db_context, tenant_db_context
from apps.core.views import PublicVenueMixin, TenantContextMixin
from apps.menu.models import Item
from apps.orders.models import Order
from apps.site_builder.models import SiteSection, VenueLink

from .models import EngagementEvent, Scan, Tag
from .serializers import EngagementEventSerializer, ScanSerializer, TagSerializer


class PublicTagScanView(APIView):
    """
    POST /api/public/tags/<code>/scan/

    Called by Next.js `/t/[code]` smart QR/NFC redirect route.
    Resolves an active venue's tag, logs the scan inside `tenant_db_context`,
    and returns the canonical subdomain target.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request, code: str):
        with platform_admin_db_context():
            tag = get_object_or_404(
                Tag.objects.select_related("venue"),
                code=code,
                venue__status=Venue.Status.ACTIVE,
            )
        source = str(request.data.get("source") or tag.kind)[:32]
        visitor_id = request.data.get("visitor_id")

        with tenant_db_context(tag.venue_id):
            scan = Scan.objects.create(
                venue=tag.venue,
                tag=tag,
                source=source,
                visitor_id=visitor_id or None,
            )

        return Response(
            {
                "scan_id": scan.id,
                "venue_slug": tag.venue.slug,
                "open_section": tag.open_section or "menu",
                "table_label": tag.table_label,
            },
            status=status.HTTP_201_CREATED,
        )


class PublicEngagementEventView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/events/

    Logs `page_view`, `link_click`, or `item_view` while verifying that any
    referenced `item_id`/`section_id`/`link_id` belongs to the same venue.
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        kind = request.data.get("kind")
        if kind not in EngagementEvent.Kind.values:
            raise serializers.ValidationError({"kind": "Invalid engagement event kind."})

        item_id = request.data.get("item_id")
        section_id = request.data.get("section_id")
        link_id = request.data.get("link_id")

        if item_id and not Item.objects.for_venue(venue.id).filter(id=item_id).exists():
            raise serializers.ValidationError({"item_id": "Invalid item for this venue."})
        if section_id and not SiteSection.objects.for_venue(venue.id).filter(
            id=section_id
        ).exists():
            raise serializers.ValidationError(
                {"section_id": "Invalid section for this venue."}
            )
        if link_id and not VenueLink.objects.for_venue(venue.id).filter(
            id=link_id
        ).exists():
            raise serializers.ValidationError({"link_id": "Invalid link for this venue."})

        event = EngagementEvent.objects.create(
            venue=venue,
            kind=kind,
            item_id=item_id or None,
            section_id=section_id or None,
            link_id=link_id or None,
        )
        return Response(
            EngagementEventSerializer(event).data,
            status=status.HTTP_201_CREATED,
        )


class TagViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = Tag.objects.order_by("-created_at")
    serializer_class = TagSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]


def _calc_growth(current: int, previous: int) -> dict:
    """Return honest growth metadata without misleading -100% or +999% spikes."""
    if previous <= 0:
        if current > 0:
            return {"pct": None, "status": "new"}
        return {"pct": None, "status": "none"}
    pct = round(((current - previous) / previous) * 100)
    return {"pct": pct, "status": "up" if pct >= 0 else "down"}


class VenueStatsView(TenantContextMixin, APIView):
    """
    GET /api/venues/<venue_id>/stats/?days=30

    Operational owner dashboard analytics:
    - Strict separation of QR/NFC scans, menu visits (excluding Wi-Fi), Wi-Fi views, social clicks
    - Full-period chart buckets (4h for 1d, daily for 7d/30d, weekly for 90d)
    - Top QR/NFC tags with share %
    - Grouped, location-specific recent activity feed
    - Real data-driven Tablewise Insights
    """

    permission_classes = [IsVenueMember]

    def get(self, request, venue_id=None):
        try:
            days = max(1, min(int(request.query_params.get("days", 30)), 365))
        except (TypeError, ValueError):
            days = 30

        now = timezone.now()
        since = now - timedelta(days=days)
        prev_since = since - timedelta(days=days)

        scans_qs = Scan.objects.for_venue(self.venue_id).filter(scanned_at__gte=since)
        prev_scans_count = (
            Scan.objects.for_venue(self.venue_id)
            .filter(scanned_at__gte=prev_since, scanned_at__lt=since)
            .count()
        )

        events_qs = EngagementEvent.objects.for_venue(self.venue_id).filter(
            created_at__gte=since
        )
        prev_events_qs = EngagementEvent.objects.for_venue(self.venue_id).filter(
            created_at__gte=prev_since, created_at__lt=since
        )

        total_scans = scans_qs.count()

        # Strictly separate menu visits from Wi-Fi connections
        menu_visit_kinds = [
            EngagementEvent.Kind.PAGE_VIEW,
            EngagementEvent.Kind.ITEM_VIEW,
        ]
        menu_visits = events_qs.filter(kind__in=menu_visit_kinds).count()
        prev_menu_visits = prev_events_qs.filter(kind__in=menu_visit_kinds).count()
        wifi_views = events_qs.filter(kind=EngagementEvent.Kind.WIFI_VIEW).count()

        social_clicks = events_qs.filter(kind=EngagementEvent.Kind.LINK_CLICK).count()
        prev_social_clicks = prev_events_qs.filter(
            kind=EngagementEvent.Kind.LINK_CLICK
        ).count()

        orders_agg = (
            Order.objects.for_venue(self.venue_id)
            .filter(created_at__gte=since)
            .aggregate(count=Count("id"), revenue=Sum("total"))
        )
        orders_count = orders_agg["count"] or 0
        orders_revenue_dt = float(orders_agg["revenue"] or 0)

        # Tags & top tags with % share
        all_tags = list(
            Tag.objects.for_venue(self.venue_id)
            .values("id", "code", "kind", "table_label")
            .order_by("created_at")
        )
        scan_counts_by_tag = {
            row["tag_id"]: row["scan_count"]
            for row in scans_qs.filter(tag_id__isnull=False)
            .values("tag_id")
            .annotate(scan_count=Count("id"))
        }
        top_tags = sorted(
            [
                {
                    "tag_id": str(t["id"]),
                    "tag__code": t["code"],
                    "tag__kind": t["kind"],
                    "tag__table_label": t["table_label"] or "",
                    "scan_count": scan_counts_by_tag.get(t["id"], 0),
                    "share_pct": (
                        round((scan_counts_by_tag.get(t["id"], 0) / total_scans) * 100)
                        if total_scans > 0
                        else 0
                    ),
                }
                for t in all_tags
            ],
            key=lambda x: (-x["scan_count"], x["tag__code"]),
        )[:8]
        active_tags_count = len(all_tags)
        unused_tags_count = sum(
            1 for t in all_tags if scan_counts_by_tag.get(t["id"], 0) == 0
        )

        events_by_kind = list(
            events_qs.values("kind").annotate(count=Count("id")).order_by("-count")
        )
        link_clicks_by_kind = list(
            events_qs.filter(
                kind=EngagementEvent.Kind.LINK_CLICK,
                link__isnull=False,
            )
            .values("link__kind")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        # Full-period time-series:
        # - 1 day: 6 x 4-hour buckets
        # - 7 days / 30 days: full daily buckets (7 or 30 bars)
        # - 90+ days: weekly aggregated buckets
        weekday_fr = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
        daily_series: list[dict] = []

        if days == 1:
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            scans_by_hr = {
                row["hr"].hour: row["c"]
                for row in Scan.objects.for_venue(self.venue_id)
                .filter(scanned_at__gte=day_start)
                .annotate(hr=TruncHour("scanned_at"))
                .values("hr")
                .annotate(c=Count("id"))
            }
            visits_by_hr = {
                row["hr"].hour: row["c"]
                for row in EngagementEvent.objects.for_venue(self.venue_id)
                .filter(created_at__gte=day_start, kind__in=menu_visit_kinds)
                .annotate(hr=TruncHour("created_at"))
                .values("hr")
                .annotate(c=Count("id"))
            }
            for start_hr in range(0, 24, 4):
                s_sum = sum(scans_by_hr.get(h, 0) for h in range(start_hr, start_hr + 4))
                v_sum = sum(visits_by_hr.get(h, 0) for h in range(start_hr, start_hr + 4))
                daily_series.append(
                    {
                        "date": f"{day_start.date().isoformat()} {start_hr:02d}h-{start_hr + 4:02d}h",
                        "label": f"{start_hr:02d}h",
                        "scans": s_sum,
                        "interactions": v_sum,
                    }
                )
        elif days > 35:
            weeks = max(1, min(14, (days + 6) // 7))
            start_week = (now - timedelta(days=(weeks - 1) * 7)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            start_week -= timedelta(days=start_week.weekday())
            scans_by_wk = {
                row["wk"].date(): row["c"]
                for row in Scan.objects.for_venue(self.venue_id)
                .filter(scanned_at__gte=start_week)
                .annotate(wk=TruncWeek("scanned_at"))
                .values("wk")
                .annotate(c=Count("id"))
            }
            visits_by_wk = {
                row["wk"].date(): row["c"]
                for row in EngagementEvent.objects.for_venue(self.venue_id)
                .filter(created_at__gte=start_week, kind__in=menu_visit_kinds)
                .annotate(wk=TruncWeek("created_at"))
                .values("wk")
                .annotate(c=Count("id"))
            }
            for w in range(weeks):
                wk_date = (start_week + timedelta(days=w * 7)).date()
                daily_series.append(
                    {
                        "date": f"Sem. {wk_date.strftime('%d/%m')}",
                        "label": wk_date.strftime("%d/%m"),
                        "scans": scans_by_wk.get(wk_date, 0),
                        "interactions": visits_by_wk.get(wk_date, 0),
                    }
                )
        else:
            chart_since = (now - timedelta(days=days - 1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            scans_by_day = {
                row["day"]: row["c"]
                for row in Scan.objects.for_venue(self.venue_id)
                .filter(scanned_at__gte=chart_since)
                .annotate(day=TruncDate("scanned_at"))
                .values("day")
                .annotate(c=Count("id"))
            }
            visits_by_day = {
                row["day"]: row["c"]
                for row in EngagementEvent.objects.for_venue(self.venue_id)
                .filter(created_at__gte=chart_since, kind__in=menu_visit_kinds)
                .annotate(day=TruncDate("created_at"))
                .values("day")
                .annotate(c=Count("id"))
            }
            for offset in range(days):
                d = (chart_since + timedelta(days=offset)).date()
                daily_series.append(
                    {
                        "date": d.isoformat(),
                        "label": (
                            weekday_fr[d.weekday()]
                            if days <= 7
                            else d.strftime("%d/%m")
                        ),
                        "scans": scans_by_day.get(d, 0),
                        "interactions": visits_by_day.get(d, 0),
                    }
                )

        # Specific, location-aware Recent Activity Feed with grouping of consecutive duplicates
        raw_activity: list[dict] = []
        for s in (
            Scan.objects.for_venue(self.venue_id)
            .select_related("tag")
            .order_by("-scanned_at")[:15]
        ):
            kind_str = (s.tag.kind.upper() if s.tag and s.tag.kind else "QR")
            loc = (s.tag.table_label if s.tag and s.tag.table_label else None) or (
                s.tag.code if s.tag else "Menu"
            )
            raw_activity.append(
                {
                    "type": "scan",
                    "group_key": f"scan:{kind_str}:{loc}",
                    "title": f"Scan {kind_str} — {loc}",
                    "subtitle": f"Tag {s.tag.code}" if s.tag else "Accès direct",
                    "timestamp": s.scanned_at.isoformat(),
                }
            )
        for ev in (
            EngagementEvent.objects.for_venue(self.venue_id)
            .select_related("link")
            .order_by("-created_at")[:12]
        ):
            if ev.kind == EngagementEvent.Kind.LINK_CLICK and ev.link:
                kind_lbl = (
                    "Avis Google Maps"
                    if ev.link.kind == "google_review"
                    else ev.link.kind.capitalize()
                )
                title = f"Clic {kind_lbl}"
                sub = "Lien externe ouvert par un client"
                gkey = f"link:{ev.link.kind}"
            elif ev.kind == EngagementEvent.Kind.WIFI_VIEW:
                title = "Connexion Wi-Fi invité"
                sub = "Mot de passe / QR Wi-Fi consulté"
                gkey = "wifi_view"
            else:
                title = "Visite du menu digital"
                sub = "Consultation de la carte"
                gkey = "menu_view"
            raw_activity.append(
                {
                    "type": ev.kind,
                    "group_key": gkey,
                    "title": title,
                    "subtitle": sub,
                    "timestamp": ev.created_at.isoformat(),
                }
            )
        for o in Order.objects.for_venue(self.venue_id).order_by("-created_at")[:6]:
            raw_activity.append(
                {
                    "type": "order",
                    "group_key": f"order:{o.id}",
                    "title": f"Commande — {o.table_label or 'Table'}",
                    "subtitle": f"{o.total} DT · Statut : {o.status}",
                    "timestamp": o.created_at.isoformat(),
                }
            )
        raw_activity.sort(key=lambda x: x["timestamp"], reverse=True)

        recent_activity: list[dict] = []
        for item in raw_activity:
            if (
                recent_activity
                and recent_activity[-1]["group_key"] == item["group_key"]
            ):
                recent_activity[-1]["count"] += 1
            else:
                recent_activity.append(
                    {
                        "type": item["type"],
                        "group_key": item["group_key"],
                        "title": item["title"],
                        "subtitle": item["subtitle"],
                        "timestamp": item["timestamp"],
                        "count": 1,
                    }
                )
            if len(recent_activity) >= 7:
                break
        for row in recent_activity:
            row.pop("group_key", None)

        # Real data-driven Tablewise Insights with direct suggested actions
        insights: list[dict] = []
        if daily_series:
            busiest = max(daily_series, key=lambda d: d["scans"])
            if busiest["scans"] > 0:
                insights.append(
                    {
                        "id": "busiest_day",
                        "tone": "positive",
                        "title": f"Pic d'activité : {busiest['label']} ({busiest['scans']} scan{'s' if busiest['scans'] > 1 else ''})",
                        "body": f"Le créneau {busiest['date']} a généré le plus de scans. Action suggérée : mettez en avant vos spécialités ou formules sur votre menu.",
                        "action_label": "Gérer le menu",
                        "action_path": "menu",
                    }
                )

        has_google_review_link = VenueLink.objects.for_venue(self.venue_id).filter(
            kind="google_review"
        ).exists()
        clicks_map = {r["link__kind"]: r["count"] for r in link_clicks_by_kind}
        if not has_google_review_link:
            insights.append(
                {
                    "id": "missing_google_review",
                    "tone": "opportunity",
                    "title": "Activez vos avis Google Maps",
                    "body": "Aucun lien direct d'avis Google Maps n'est configuré. Action suggérée : ajoutez votre lien Google Business pour convertir vos clients fidèles en avis 5★.",
                    "action_label": "Ajouter mon lien Google",
                    "action_path": "site#social",
                }
            )
        elif clicks_map.get("google_review", 0) < clicks_map.get("instagram", 0):
            insights.append(
                {
                    "id": "google_vs_instagram",
                    "tone": "opportunity",
                    "title": "Boostez vos avis Google Maps",
                    "body": f"Instagram ({clicks_map.get('instagram', 0)} clics) devance vos avis Google ({clicks_map.get('google_review', 0)}). Action suggérée : placez un QR dédié près de la caisse.",
                    "action_label": "Créer un QR caisse",
                    "action_path": "tags",
                }
            )

        if unused_tags_count > 0:
            insights.append(
                {
                    "id": "unused_tags",
                    "tone": "warning",
                    "title": f"{unused_tags_count} tag(s) QR / NFC sans scan",
                    "body": "Certains tags enregistrés n'ont reçu aucun scan sur cette période. Action suggérée : vérifiez leur placement (Entrée, Terrasse, Comptoir) et leur lisibilité.",
                    "action_label": "Vérifier mes tags",
                    "action_path": "tags",
                }
            )
        elif active_tags_count <= 1:
            insights.append(
                {
                    "id": "add_more_tags",
                    "tone": "opportunity",
                    "title": "Suivez chaque zone de votre établissement",
                    "body": "Créez un QR code par emplacement (Table 01, Terrasse, Comptoir, Entrée) pour savoir exactement quelles zones performent le mieux.",
                    "action_label": "Créer des QR par table",
                    "action_path": "tags",
                }
            )

        scans_growth = _calc_growth(total_scans, prev_scans_count)
        menu_growth = _calc_growth(menu_visits, prev_menu_visits)
        social_growth = _calc_growth(social_clicks, prev_social_clicks)

        return Response(
            {
                "venue_id": str(self.venue_id),
                "days": days,
                "total_scans": total_scans,
                "scans_growth_pct": scans_growth["pct"],
                "scans_growth_status": scans_growth["status"],
                "menu_visits": menu_visits,
                "menu_visits_growth_pct": menu_growth["pct"],
                "menu_visits_growth_status": menu_growth["status"],
                "wifi_views": wifi_views,
                "social_clicks": social_clicks,
                "social_clicks_growth_pct": social_growth["pct"],
                "social_clicks_growth_status": social_growth["status"],
                "active_tags_count": active_tags_count,
                "unused_tags_count": unused_tags_count,
                "orders_count": orders_count,
                "orders_revenue_dt": round(orders_revenue_dt, 2),
                "top_tags": top_tags,
                "engagement_by_kind": events_by_kind,
                "link_clicks_by_kind": link_clicks_by_kind,
                "daily_series": daily_series,
                "recent_activity": recent_activity,
                "insights": insights,
            }
        )
from django.shortcuts import redirect
from django.http import Http404

def resolve_tag(request, code):
    with platform_admin_db_context():
        try:
            tag = Tag.objects.select_related("venue").get(
                code=code,
                venue__status=Venue.Status.ACTIVE,
            )
        except Tag.DoesNotExist:
            raise Http404("Tag not found")

        destination = f"https://{tag.venue.slug}.cartlab.site/"

    return redirect(destination, permanent=False)
