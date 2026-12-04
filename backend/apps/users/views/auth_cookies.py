"""HttpOnly JWT refresh-token cookie helpers and cookie-aware TokenRefreshView."""

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView

REFRESH_COOKIE_NAME = "ohlad_refresh"
REFRESH_COOKIE_PATH = "/api/"


def attach_refresh_cookie(response: Response, refresh_token: str) -> Response:
    """Attach the JWT refresh token as an `HttpOnly` cookie on `response`."""
    lifetime = settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]
    max_age = int(lifetime.total_seconds())
    require_https = bool(
        getattr(settings, "SESSION_COOKIE_SECURE", False)
        or getattr(settings, "SECURE_SSL_REDIRECT", False)
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=max_age,
        httponly=True,
        secure=require_https,
        samesite="Lax",
        path=REFRESH_COOKIE_PATH,
    )
    return response


def clear_refresh_cookie(response: Response) -> Response:
    """Delete the `HttpOnly` JWT refresh cookie on logout."""
    response.delete_cookie(REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH, samesite="Lax")
    return response


class CookieTokenRefreshView(TokenRefreshView):
    """Refresh JWT access tokens from JSON `refresh` payload OR `HttpOnly` `ohlad_refresh` cookie."""

    def post(self, request, *args, **kwargs):
        data = dict(request.data) if isinstance(request.data, dict) else request.data.copy()
        if not data.get("refresh"):
            cookie_tok = request.COOKIES.get(REFRESH_COOKIE_NAME)
            if cookie_tok:
                data["refresh"] = cookie_tok

        if not data.get("refresh"):
            return Response(
                {"detail": "No refresh token provided."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = TokenRefreshSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc

        validated = dict(serializer.validated_data)
        new_refresh = validated.get("refresh")
        resp = Response(validated, status=status.HTTP_200_OK)
        if new_refresh:
            attach_refresh_cookie(resp, new_refresh)
        return resp
