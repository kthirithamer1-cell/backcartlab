import logging
import os

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core & Multi-Tenancy"

    def ready(self):
        """
        Ensure Supabase Storage bucket exists.
        Runs when Django initializes.
        """
        # Avoid API calls during migrations and management commands
        if os.environ.get("RUN_MAIN") == "true":
            return

        try:
            from supabase import create_client

            supabase_url = os.environ.get("SUPABASE_URL")
            supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

            if not supabase_url or not supabase_key:
                logger.warning(
                    "Supabase storage initialization skipped: "
                    "missing environment variables."
                )
                return

            supabase = create_client(supabase_url, supabase_key)

            bucket_name = "menu-media"

            buckets = supabase.storage.list_buckets()

            bucket_exists = any(
                bucket.name == bucket_name
                for bucket in buckets
            )

            if not bucket_exists:
                supabase.storage.create_bucket(
                    bucket_name,
                    options={"public": True}
                )

                logger.info(
                    "Supabase bucket '%s' created successfully.",
                    bucket_name
                )
            else:
                logger.info(
                    "Supabase bucket '%s' already exists.",
                    bucket_name
                )

        except Exception:
            logger.exception(
                "Failed to initialize Supabase Storage bucket."
            )