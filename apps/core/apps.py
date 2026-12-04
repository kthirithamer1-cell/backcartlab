import logging
import os

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core & Multi-Tenancy"

    def ready(self):
        try:
            from supabase import create_client

            url = os.environ.get("SUPABASE_URL")
            key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

            if not url or not key:
                logger.error(
                    "SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing"
                )
                return

            client = create_client(url, key)

            bucket_name = "menu-media"

            buckets = client.storage.list_buckets()

            exists = any(
                bucket.name == bucket_name
                for bucket in buckets
            )

            if not exists:
                client.storage.create_bucket(
                    bucket_name,
                    options={"public": True}
                )
                logger.info("Bucket menu-media created successfully")
            else:
                logger.info("Bucket menu-media already exists")

        except Exception:
            logger.exception("Supabase bucket initialization failed")