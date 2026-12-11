"""
Email OTP Password Reset & Authenticated Email Change Views.

Security invariants:
- 6-digit OTPs are generated via `secrets.randbelow`, stored ONLY as SHA-256 hashes
  in Django cache (10-minute TTL) with max 5 verification attempts.
- Password reset request never discloses whether an email exists (anti-enumeration).
- New passwords are validated with Django's `validate_password`.
"""

import hashlib
import logging
import secrets

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.mail import send_mail
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User

logger = logging.getLogger("scanqr.auth")

OTP_TTL_SECONDS = 600  # 10 minutes
OTP_MAX_ATTEMPTS = 5


def _hash_otp(purpose: str, target: str, code: str) -> str:
    raw = f"{purpose}:{target.lower().strip()}:{code.strip()}:{settings.SECRET_KEY}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _issue_otp(purpose: str, target: str) -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    cache_key = f"otp:{purpose}:{target.lower().strip()}"
    cache.set(
        cache_key,
        {"hash": _hash_otp(purpose, target, code), "attempts": 0},
        timeout=OTP_TTL_SECONDS,
    )
    return code


def _verify_otp(purpose: str, target: str, code: str) -> tuple[bool, str]:
    cache_key = f"otp:{purpose}:{target.lower().strip()}"
    record = cache.get(cache_key)
    if not isinstance(record, dict):
        return False, "Code expiré ou introuvable. Demandez un nouveau code."

    attempts = int(record.get("attempts", 0))
    if attempts >= OTP_MAX_ATTEMPTS:
        cache.delete(cache_key)
        return False, "Trop de tentatives incorrectes. Demandez un nouveau code."

    expected = record.get("hash", "")
    actual = _hash_otp(purpose, target, code)
    if not secrets.compare_digest(expected, actual):
        record["attempts"] = attempts + 1
        cache.set(cache_key, record, timeout=OTP_TTL_SECONDS)
        return False, "Code OTP incorrect."

    cache.delete(cache_key)
    return True, ""


def _send_otp_email(to_email: str, subject: str, code: str, action_label: str) -> None:
    body = (
        f"Bonjour,\n\n"
        f"Voici votre code de vérification CartLab.site pour {action_label} :\n\n"
        f"    {code}\n\n"
        f"Ce code expire dans 10 minutes.\n"
        f"Si vous n'êtes pas à l'origine de cette demande, ignorez cet email."
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[to_email],
        fail_silently=False,
    )


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp_code = serializers.RegexField(regex=r"^\d{6}$")
    new_password = serializers.CharField(write_only=True, min_length=12)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class EmailChangeRequestSerializer(serializers.Serializer):
    new_email = serializers.EmailField()


class EmailChangeConfirmSerializer(serializers.Serializer):
    new_email = serializers.EmailField()
    otp_code = serializers.RegexField(regex=r"^\d{6}$")


class PasswordResetRequestView(APIView):
    """POST /api/auth/password-reset/request/"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        ser = PasswordResetRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"].strip().lower()

        rl_key = f"otp:rl:reset:{email}"
        hits = cache.get(rl_key, 0)
        if hits >= 5:
            return Response(
                {"detail": "Trop de demandes. Réessayez dans quelques minutes."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        cache.set(rl_key, hits + 1, timeout=900)

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None:
            code = _issue_otp("pwd_reset", email)
            try:
                _send_otp_email(
                    to_email=email,
                    subject="Code de réinitialisation — CartLab.site",
                    code=code,
                    action_label="réinitialiser votre mot de passe",
                )
            except Exception as exc:
                logger.exception("Failed sending password reset email: %s", exc)
                return Response(
                    {
                        "detail": (
                            "Impossible d'envoyer l'email pour le moment. "
                            "Vérifiez la configuration SMTP du serveur."
                        )
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

        # Generic response prevents email enumeration
        return Response(
            {
                "detail": (
                    "Si un compte est associé à cet email, "
                    "un code à 6 chiffres vient d'être envoyé."
                )
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """POST /api/auth/password-reset/confirm/"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        ser = PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"].strip().lower()
        otp_code = ser.validated_data["otp_code"]
        new_password = ser.validated_data["new_password"]

        ok, err_msg = _verify_otp("pwd_reset", email, otp_code)
        if not ok:
            return Response({"detail": err_msg}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return Response(
                {"detail": "Compte introuvable."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        cache.delete(f"auth:me:{user.id}")

        return Response(
            {"detail": "Mot de passe réinitialisé avec succès. Vous pouvez vous connecter."},
            status=status.HTTP_200_OK,
        )


class EmailChangeRequestView(APIView):
    """POST /api/auth/email-change/request/"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = EmailChangeRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        new_email = ser.validated_data["new_email"].strip().lower()

        if User.objects.filter(email__iexact=new_email).exclude(id=request.user.id).exists():
            return Response(
                {"detail": "Cette adresse email est déjà utilisée par un autre compte."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        rl_key = f"otp:rl:email:{request.user.id}"
        hits = cache.get(rl_key, 0)
        if hits >= 5:
            return Response(
                {"detail": "Trop de demandes. Patientez quelques minutes."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        cache.set(rl_key, hits + 1, timeout=900)

        target_key = f"{request.user.id}:{new_email}"
        code = _issue_otp("email_change", target_key)
        try:
            _send_otp_email(
                to_email=new_email,
                subject="Confirmez votre nouvel email — CartLab.site",
                code=code,
                action_label="confirmer votre nouvelle adresse email",
            )
        except Exception as exc:
            logger.exception("Failed sending email-change OTP: %s", exc)
            return Response(
                {"detail": "Impossible d'envoyer le code par email (vérifiez SMTP)."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"detail": f"Code de vérification à 6 chiffres envoyé à {new_email}."},
            status=status.HTTP_200_OK,
        )


class EmailChangeConfirmView(APIView):
    """POST /api/auth/email-change/confirm/"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = EmailChangeConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        new_email = ser.validated_data["new_email"].strip().lower()
        otp_code = ser.validated_data["otp_code"]

        if User.objects.filter(email__iexact=new_email).exclude(id=request.user.id).exists():
            return Response(
                {"detail": "Cette adresse email est déjà utilisée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target_key = f"{request.user.id}:{new_email}"
        ok, err_msg = _verify_otp("email_change", target_key, otp_code)
        if not ok:
            return Response({"detail": err_msg}, status=status.HTTP_400_BAD_REQUEST)

        request.user.email = new_email
        request.user.save(update_fields=["email", "updated_at"])
        cache.delete(f"auth:me:{request.user.id}")

        return Response(
            {"email": new_email, "detail": "Adresse email mise à jour avec succès."},
            status=status.HTTP_200_OK,
        )
