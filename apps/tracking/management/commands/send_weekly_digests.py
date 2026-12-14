"""Send weekly 0-DT retention email digests to active venue owners."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.biolink.models import ProfileEvent
from apps.core.models import Venue, VenueMember
from apps.core.tenancy import platform_admin_db_context, tenant_db_context
from apps.loyalty.models import Customer, PrivateFeedback
from apps.tracking.models import Scan


class Command(BaseCommand):
    help = "Send weekly stats & retention summary emails to venue owners (0 DT SMTP)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print emails instead of sending via SMTP.",
        )

    def handle(self, *args, **options):
        dry_run: bool = options["dry_run"]
        since = timezone.now() - timedelta(days=7)
        sent_count = 0

        with platform_admin_db_context():
            venues = list(
                Venue.objects.filter(status=Venue.Status.ACTIVE).order_by("created_at")
            )

        for venue in venues:
            with platform_admin_db_context():
                owner_member = (
                    VenueMember.objects.filter(
                        venue=venue, role=VenueMember.Role.OWNER
                    )
                    .select_related("user")
                    .first()
                )
            owner_email = (
                owner_member.user.email
                if owner_member and owner_member.user and owner_member.user.email
                else ""
            )
            if not owner_email:
                continue

            with tenant_db_context(venue.id):
                scans_7d = (
                    Scan.objects.for_venue(venue.id)
                    .filter(scanned_at__gte=since)
                    .count()
                    + ProfileEvent.objects.for_venue(venue.id)
                    .filter(kind=ProfileEvent.Kind.PAGE_VIEW, created_at__gte=since)
                    .exclude(source__in=["qr", "nfc"])
                    .count()
                )
                new_customers_7d = (
                    Customer.objects.for_venue(venue.id)
                    .filter(created_at__gte=since)
                    .count()
                )
                total_customers = Customer.objects.for_venue(venue.id).count()
                feedback_7d = (
                    PrivateFeedback.objects.for_venue(venue.id)
                    .filter(created_at__gte=since)
                    .count()
                )

            subject = f"Bilan de la semaine — {venue.name} (CartLab.site)"
            body = (
                f"Bonjour,\n\n"
                f"Voici les résultats de {venue.name} sur les 7 derniers jours :\n"
                f"• Scans QR & Visites : {scans_7d}\n"
                f"• Nouveaux clients fidèles : +{new_customers_7d} ({total_customers} au total)\n"
                f"• Avis reçus : {feedback_7d}\n\n"
                f"Astuce : relancez vos 10 meilleurs clients en 1 clic sur WhatsApp depuis Clients & Fidélité !\n\n"
                f"Accéder à votre tableau de bord : https://www.cartlab.site/dashboard/{venue.id}\n\n"
                f"— L'équipe CartLab.site"
            )

            if dry_run:
                self.stdout.write(f"[DRY-RUN] To: {owner_email} | {subject}")
            else:
                try:
                    send_mail(
                        subject=subject,
                        message=body,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[owner_email],
                        fail_silently=False,
                    )
                    sent_count += 1
                    self.stdout.write(
                        self.style.SUCCESS(f"[SENT] {venue.name} -> {owner_email}")
                    )
                except Exception as exc:
                    self.stdout.write(
                        self.style.WARNING(f"[ERR] {owner_email}: {exc}")
                    )

        self.stdout.write(self.style.SUCCESS(f"Done. Sent {sent_count} digest(s)."))
