"""Layer 1 Unit Tests: JWT security configuration & CORS subdomain regex."""

import re
from datetime import timedelta

import pytest
from django.conf import settings

pytestmark = pytest.mark.unit


def test_simple_jwt_security_settings():
    jwt_cfg = settings.SIMPLE_JWT
    assert jwt_cfg["ACCESS_TOKEN_LIFETIME"] <= timedelta(minutes=30)
    assert jwt_cfg["ROTATE_REFRESH_TOKENS"] is True
    assert jwt_cfg["BLACKLIST_AFTER_ROTATION"] is True
    assert "Bearer" in jwt_cfg["AUTH_HEADER_TYPES"]
    assert (
        "rest_framework_simplejwt.authentication.JWTAuthentication"
        in settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]
    )


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:3000",
        "http://app.localhost:3000",
        "http://cafe-atlas.localhost:3000",
    ],
)
def test_cors_regex_allows_valid_local_subdomains(origin):
    patterns = [re.compile(p) for p in settings.CORS_ALLOWED_ORIGIN_REGEXES]
    assert any(p.match(origin) for p in patterns)


@pytest.mark.parametrize(
    "malicious_origin",
    [
        "https://evil.com",
        "http://localhost:3000.evil.com",
        "http://evil-localhost:3000",
    ],
)
def test_cors_regex_blocks_untrusted_origins(malicious_origin):
    patterns = [re.compile(p) for p in settings.CORS_ALLOWED_ORIGIN_REGEXES]
    assert not any(p.match(malicious_origin) for p in patterns)
