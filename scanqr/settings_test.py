"""
Dedicated Django settings for automated tests.

Safety guarantees:
1. NEVER allows running tests against a live `supabase.com` database unless
   ALLOW_REMOTE_TEST_DB=1 is explicitly set.
2. Defaults to local PostgreSQL (`docker compose up -d db`) so PostgreSQL-only
   features (ArrayField, CheckConstraint, FORCE ROW LEVEL SECURITY) are tested
   faithfully.
"""

import os
from urllib.parse import urlparse

import dj_database_url

from .settings import *  # noqa: F401, F403

DEBUG = False
SECRET_KEY = "scanqr-test-secret-key-not-for-production"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

# Fast password hasher strictly for test speed
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://postgres:postgres_dev_password@127.0.0.1:5433/scanqr_dev",
)

_parsed_test_db = urlparse(TEST_DATABASE_URL)
if (
    _parsed_test_db.hostname
    and "supabase.com" in _parsed_test_db.hostname
    and os.getenv("ALLOW_REMOTE_TEST_DB", "0") != "1"
):
    raise RuntimeError(
        "Refusing to run pytest against a remote Supabase database! "
        "Start local Postgres with `docker compose up -d db` or set TEST_DATABASE_URL "
        "to a local Postgres instance."
    )

DATABASES = {
    "default": dj_database_url.parse(
        TEST_DATABASE_URL,
        conn_max_age=0,
        ssl_require=False,
    )
}
DATABASES["default"].setdefault("OPTIONS", {})["connect_timeout"] = 3
DATABASES["default"]["TEST"] = {
    "NAME": os.getenv("TEST_DB_NAME", "test_scanqr"),
}
