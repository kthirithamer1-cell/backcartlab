"""Unit tests for Email OTP password reset & email change verification."""

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from apps.core.auth_views import LoginSerializer
from apps.core.otp_views import OTP_MAX_ATTEMPTS, _issue_otp, _verify_otp
from apps.core.serializers import UserSerializer


def test_login_serializer_accepts_email_or_phone():
    ser_email = LoginSerializer(data={"email": "owner@cartlab.site", "password": "secret"})
    assert ser_email.is_valid(), ser_email.errors

    ser_phone = LoginSerializer(data={"phone_e164": "+21620123456", "password": "secret"})
    assert ser_phone.is_valid(), ser_phone.errors

    ser_empty = LoginSerializer(data={"password": "secret"})
    assert not ser_empty.is_valid()


def test_user_serializer_rejects_short_phone():
    with pytest.raises(ValidationError):
        UserSerializer().validate_phone_e164("123")


def test_otp_auth_urls_resolve():
    assert reverse("auth-password-reset-request") == "/api/auth/password-reset/request/"
    assert reverse("auth-password-reset-confirm") == "/api/auth/password-reset/confirm/"
    assert reverse("auth-email-change-request") == "/api/auth/email-change/request/"
    assert reverse("auth-email-change-confirm") == "/api/auth/email-change/confirm/"


def test_otp_issue_verify_single_use_and_max_attempts():
    cache.clear()
    email = "owner@cartlab.site"
    code = _issue_otp("pwd_reset", email)
    assert len(code) == 6
    assert code.isdigit()

    # Wrong code fails and increments attempts
    ok, _ = _verify_otp("pwd_reset", email, "000000" if code != "000000" else "999999")
    assert ok is False

    # Correct code succeeds once and is then invalidated
    ok, err = _verify_otp("pwd_reset", email, code)
    assert ok is True
    assert err == ""

    ok_reuse, _ = _verify_otp("pwd_reset", email, code)
    assert ok_reuse is False

    # Exceeding max attempts locks out the OTP
    code2 = _issue_otp("pwd_reset", email)
    wrong = "000000" if code2 != "000000" else "999999"
    for _ in range(OTP_MAX_ATTEMPTS + 1):
        _verify_otp("pwd_reset", email, wrong)
    ok_after_lock, _ = _verify_otp("pwd_reset", email, code2)
    assert ok_after_lock is False
