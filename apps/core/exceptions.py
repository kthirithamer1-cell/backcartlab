import logging

from django.conf import settings
from django.db import DatabaseError, IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("scanqr.api")


def custom_exception_handler(exc, context):
    """
    Ensure every API error (including unexpected 500s and DB errors) returns
    structured JSON with `detail` instead of an opaque HTML 500 page.
    """
    response = exception_handler(exc, context)
    if response is not None:
        return response

    view = context.get("view")
    view_name = view.__class__.__name__ if view is not None else "UnknownView"
    logger.exception("Unhandled API exception in %s: %s", view_name, exc)

    if isinstance(exc, IntegrityError):
        return Response(
            {"detail": "Conflit de données : cet élément existe déjà ou est invalide."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, DatabaseError):
        return Response(
            {"detail": "Service base de données temporairement indisponible. Réessayez."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    payload = {
        "detail": (
            f"Erreur serveur ({exc.__class__.__name__}) : {exc}"
            if settings.DEBUG
            else f"Erreur serveur interne ({exc.__class__.__name__}). Consultez les logs."
        )
    }
    return Response(payload, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
