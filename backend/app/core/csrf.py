"""CSRF defense-in-depth and baseline HTTP security headers middleware.

Protects cookie-authenticated state-changing endpoints (`POST`, `PUT`, `PATCH`, `DELETE`)
using three complementary checks recommended by OWASP:
1. Strict `Origin` / `Referer` allowlist validation against `CORS_ORIGINS`.
2. Fetch Metadata (`Sec-Fetch-Site`) verification rejecting untrusted cross-site requests.
3. Custom non-simple header (`X-Requested-With: XMLHttpRequest`) requirement so cross-site
   HTML forms cannot forge mutating requests even across subdomains.
"""

import logging
import re
import uuid
from urllib.parse import urlsplit

from fastapi import status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import Settings
from app.core.security import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME

logger = logging.getLogger("folhalab.http")

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSRF_HEADER_NAME = "x-requested-with"
CSRF_HEADER_VALUE = "xmlhttprequest"
_SAFE_REQUEST_ID_RE = re.compile(r"\A[A-Za-z0-9._-]{8,64}\Z")


def _normalize_origin(raw_url: str) -> str | None:
    parsed = urlsplit(raw_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


class CSRFAndSecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforce CSRF origin/header checks for cookie auth and attach security headers."""

    def __init__(self, app, *, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings
        self._allowed_origins = {
            origin
            for raw in settings.cors_origin_list
            if (origin := _normalize_origin(raw)) is not None
        }

    def _has_auth_cookie(self, request: Request) -> bool:
        return (
            ACCESS_COOKIE_NAME in request.cookies or REFRESH_COOKIE_NAME in request.cookies
        )

    def _has_bearer_header(self, request: Request) -> bool:
        auth_header = request.headers.get("authorization", "")
        return auth_header.lower().startswith("bearer ")

    def _validate_csrf(self, request: Request) -> str | None:
        if request.method.upper() not in MUTATING_METHODS:
            return None

        # Only enforce CSRF on cookie-authenticated mutations (pure Bearer API calls are immune)
        if not self._has_auth_cookie(request) or self._has_bearer_header(request):
            return None

        origin_header = request.headers.get("origin")
        if origin_header is not None:
            normalized_origin = _normalize_origin(origin_header)
            if normalized_origin not in self._allowed_origins:
                return "Origem nao autorizada para requisicao autenticada por cookie."
        else:
            referer_header = request.headers.get("referer")
            if referer_header is not None:
                normalized_referer = _normalize_origin(referer_header)
                if normalized_referer not in self._allowed_origins:
                    return "Referer nao autorizado para requisicao autenticada por cookie."

        sec_fetch_site = request.headers.get("sec-fetch-site")
        if (
            sec_fetch_site is not None
            and sec_fetch_site.strip().lower() == "cross-site"
            and origin_header is None
        ):
            return "Requisicao cross-site bloqueada pela protecao CSRF."

        custom_header = request.headers.get(CSRF_HEADER_NAME, "").strip().lower()
        if custom_header != CSRF_HEADER_VALUE:
            return "Cabecalho anti-CSRF ausente ou invalido."

        return None

    async def dispatch(self, request: Request, call_next) -> Response:
        incoming_id = request.headers.get("x-request-id", "").strip()
        request_id = (
            incoming_id if _SAFE_REQUEST_ID_RE.fullmatch(incoming_id) else uuid.uuid4().hex
        )
        request.state.request_id = request_id

        csrf_error = self._validate_csrf(request)
        if csrf_error is not None:
            response: Response = JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": csrf_error},
            )
        else:
            try:
                response = await call_next(request)
            except Exception as exc:
                # Returning JSONResponse INSIDE CORSMiddleware guarantees cross-origin browsers
                # receive Access-Control-Allow-Origin instead of a misleading network/CORS error.
                logger.error(
                    "Unhandled exception request_id=%s method=%s path=%s error=%s",
                    request_id,
                    request.method,
                    request.url.path,
                    type(exc).__name__,
                )
                response = JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "detail": (
                            "Erro interno inesperado ao processar a requisicao. "
                            f"Codigo de rastreamento: {request_id}."
                        )
                    },
                )

        response.headers.setdefault("X-Request-ID", request_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

        auth_prefix = f"{self._settings.api_v1_prefix}/auth"
        if request.url.path.startswith(auth_prefix):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"

        return response
