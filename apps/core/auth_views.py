"""Authentication & account management views for Venue Owners, Staff, and Admins."""

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from apps.tracking.models import Tag

from .models import Plan, SiteTheme, User, Venue, VenueMember
from .serializers import UserSerializer, VenueSerializer
from .tenancy import validate_venue_slug


def _issue_jwt_pair(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


class RegisterSerializer(serializers.Serializer):
    phone_e164 = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    password = serializers.CharField(write_only=True, min_length=12)
    # Optional first venue onboarding fields
    venue_name = serializers.CharField(max_length=160, required=False, allow_blank=True)
    venue_slug = serializers.SlugField(
        max_length=50,
        required=False,
        allow_blank=True,
        validators=[validate_venue_slug],
    )
    business_type = serializers.ChoiceField(
        choices=Venue.BusinessType.choices,
        required=False,
        default=Venue.BusinessType.RESTAURANT,
    )
    default_lang = serializers.CharField(max_length=10, required=False, default="ar")

    def validate_phone_e164(self, value: str) -> str:
        if User.objects.filter(phone_e164=value).exists():
            raise serializers.ValidationError("A user with this phone already exists.")
        return value

    def validate_email(self, value: str | None) -> str | None:
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value or None

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def validate_venue_slug(self, value: str) -> str:
        if value and Venue.objects.filter(slug=value).exists():
            raise serializers.ValidationError("This venue subdomain slug is already taken.")
        return value


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=False)
    phone_e164 = serializers.CharField(max_length=20, required=False, allow_blank=False)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if not attrs.get("email") and not attrs.get("phone_e164"):
            raise serializers.ValidationError("Veuillez renseigner votre adresse email.")
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=12)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class RegisterView(APIView):
    """
    POST /api/auth/register/
    Registers a new owner user (NEVER sets `is_platform_admin`).
    Optionally provisions their first venue + `owner` membership atomically.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        with transaction.atomic():
            user = User.objects.create_user(
                phone_e164=data["phone_e164"],
                email=data.get("email"),
                password=data["password"],
                is_platform_admin=False,
            )

            venue = None
            if data.get("venue_name") and data.get("venue_slug"):
                default_plan = Plan.objects.order_by("price_monthly").first()
                default_theme = SiteTheme.objects.order_by("code").first()
                if default_plan and default_theme:
                    venue = Venue.objects.create(
                        name=data["venue_name"],
                        slug=data["venue_slug"],
                        business_type=data.get(
                            "business_type", Venue.BusinessType.RESTAURANT
                        ),
                        default_lang=data.get("default_lang", "ar"),
                        plan=default_plan,
                        theme=default_theme,
                        status=Venue.Status.ACTIVE,
                    )
                    VenueMember.objects.create(
                        venue=venue,
                        user=user,
                        role=VenueMember.Role.OWNER,
                    )
                    Tag.objects.create(
                        venue=venue,
                        kind=Tag.Kind.QR,
                    )

        login(request, user)
        return Response(
            {
                "tokens": _issue_jwt_pair(user),
                "user": UserSerializer(user).data,
                "venue": VenueSerializer(venue).data if venue else None,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """POST /api/auth/login/"""

    permission_classes = [AllowAny]

    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        email = ser.validated_data.get("email")
        phone_e164 = ser.validated_data.get("phone_e164")
        password = ser.validated_data["password"]

        user = None
        if email:
            candidate = User.objects.filter(email__iexact=email.strip()).first()
            if candidate is not None:
                user = authenticate(
                    request,
                    username=candidate.phone_e164,
                    password=password,
                )
        elif phone_e164:
            user = authenticate(
                request,
                username=phone_e164.strip(),
                password=password,
            )
        if user is None or not user.is_active:
            return Response(
                {"detail": "Invalid credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        login(request, user)
        memberships = list(
            VenueMember.objects.filter(user=user)
            .select_related("venue")
            .values(
                "venue_id",
                "venue__slug",
                "venue__name",
                "venue__business_type",
                "role",
            )
        )
        return Response(
            {
                "tokens": _issue_jwt_pair(user),
                "user": UserSerializer(user).data,
                "is_platform_admin": user.is_platform_admin,
                "memberships": memberships,
            }
        )


class LogoutView(APIView):
    """
    POST /api/auth/logout/
    Revokes (blacklists) the submitted JWT refresh token and clears any session.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except TokenError:
                return Response(
                    {"refresh": "Invalid or already revoked refresh token."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        if getattr(request.user, "id", None):
            cache.delete(f"auth:me:{request.user.id}")
        logout(request)
        return Response({"detail": "Logged out."}, status=status.HTTP_200_OK)


class MeView(APIView):
    """
    GET/PATCH /api/auth/me/

    For GET requests with a valid Bearer JWT, verifies signature & expiry locally
    (0 SQL queries) and serves the cached session payload from RAM for 120s so
    dashboard navigation drops from ~1-2s to < 3ms.
    """

    permission_classes = [IsAuthenticated]

    def dispatch(self, request, *args, **kwargs):
        if request.method == "GET":
            auth_header = request.META.get("HTTP_AUTHORIZATION", "")
            if auth_header.startswith("Bearer "):
                raw_token = auth_header[7:].strip()
                try:
                    token = AccessToken(raw_token)
                    user_id = token.get("user_id")
                    if user_id:
                        cached = cache.get(f"auth:me:{user_id}")
                        if cached is not None:
                            return JsonResponse(cached)
                except TokenError:
                    pass
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        user = request.user
        memberships = [
            {
                "venue_id": str(m["venue_id"]),
                "venue__slug": m["venue__slug"],
                "venue__name": m["venue__name"],
                "venue__business_type": m["venue__business_type"],
                "role": m["role"],
            }
            for m in VenueMember.objects.filter(user=user)
            .select_related("venue")
            .values(
                "venue_id",
                "venue__slug",
                "venue__name",
                "venue__business_type",
                "role",
            )
        ]
        payload = {
            "user": UserSerializer(user).data,
            "is_platform_admin": user.is_platform_admin,
            "memberships": memberships,
        }
        cache.set(f"auth:me:{user.id}", payload, timeout=120)
        return Response(payload)

    def patch(self, request):
        ser = UserSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        cache.delete(f"auth:me:{request.user.id}")
        return Response(ser.data)


class ChangePasswordView(APIView):
    """POST /api/auth/change-password/"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = ChangePasswordSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(ser.validated_data["old_password"]):
            return Response(
                {"old_password": "Incorrect current password."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(ser.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return Response({"detail": "Password updated."}, status=status.HTTP_200_OK)
