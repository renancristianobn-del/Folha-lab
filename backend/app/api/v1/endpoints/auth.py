"""Authentication endpoints: register, login, refresh, logout, profile, and sessions."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    AuthenticatedContext,
    extract_access_token,
    get_current_auth_context,
)
from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.rate_limit import LoginRateLimiter, login_rate_limiter
from app.core.security import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    InvalidTokenError,
    decode_access_token,
)
from app.repositories import session_repository
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    SessionSummaryResponse,
    UserPublicResponse,
)
from app.services import auth_service
from app.services.auth_service import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidSessionError,
    IssuedAuthSession,
    RateLimitExceededError,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_login_rate_limiter() -> LoginRateLimiter:
    """Dependency returning the shared login brute-force limiter."""
    return login_rate_limiter


def _get_client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _set_auth_cookies(
    response: Response,
    issued: IssuedAuthSession,
    settings: Settings,
) -> None:
    access_max_age = settings.auth_access_token_expire_minutes * 60
    refresh_max_age = settings.auth_refresh_token_expire_days * 24 * 60 * 60
    cookie_kwargs = {
        "httponly": True,
        "secure": settings.effective_cookie_secure,
        "samesite": settings.auth_cookie_samesite,
    }
    if settings.auth_cookie_domain:
        cookie_kwargs["domain"] = settings.auth_cookie_domain

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=issued.access_token,
        max_age=access_max_age,
        path="/",
        **cookie_kwargs,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=issued.refresh_token,
        max_age=refresh_max_age,
        path=f"{settings.api_v1_prefix}/auth",
        **cookie_kwargs,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    delete_kwargs = {
        "httponly": True,
        "secure": settings.effective_cookie_secure,
        "samesite": settings.auth_cookie_samesite,
    }
    if settings.auth_cookie_domain:
        delete_kwargs["domain"] = settings.auth_cookie_domain

    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/", **delete_kwargs)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=f"{settings.api_v1_prefix}/auth",
        **delete_kwargs,
    )


def _to_user_response(user) -> UserPublicResponse:
    return UserPublicResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar novo usuario",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Register a user with Argon2id password hashing and set HttpOnly auth cookies."""
    try:
        issued = auth_service.register_user(
            db,
            name=payload.name,
            email=payload.email,
            password=payload.password,
            settings=settings,
            user_agent=request.headers.get("user-agent"),
            ip_address=_get_client_ip(request, settings),
        )
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    _set_auth_cookies(response, issued, settings)
    return AuthResponse(
        user=_to_user_response(issued.user),
        session_id=issued.session_id,
        expires_at=issued.access_expires_at,
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Autenticar usuario com e-mail e senha",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    rate_limiter: LoginRateLimiter = Depends(get_login_rate_limiter),
) -> AuthResponse:
    """Verify credentials with Argon2id, protect against brute-force, and set HttpOnly cookies."""
    try:
        issued = auth_service.authenticate_user(
            db,
            email=payload.email,
            password=payload.password,
            settings=settings,
            rate_limiter=rate_limiter,
            user_agent=request.headers.get("user-agent"),
            ip_address=_get_client_ip(request, settings),
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    _set_auth_cookies(response, issued, settings)
    return AuthResponse(
        user=_to_user_response(issued.user),
        session_id=issued.session_id,
        expires_at=issued.access_expires_at,
    )


@router.post(
    "/refresh",
    response_model=AuthResponse,
    summary="Renovar sessao com rotacao segura de refresh token",
)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Rotate the HttpOnly refresh cookie and issue a fresh short-lived access cookie."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token ausente. Faca login novamente.",
        )

    try:
        issued = auth_service.refresh_user_session(
            db,
            raw_refresh_token=raw_refresh,
            settings=settings,
        )
    except InvalidSessionError as exc:
        _clear_auth_cookies(response, settings)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    _set_auth_cookies(response, issued, settings)
    return AuthResponse(
        user=_to_user_response(issued.user),
        session_id=issued.session_id,
        expires_at=issued.access_expires_at,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Encerrar e revogar sessao atual",
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Revoke the current session in PostgreSQL and clear HttpOnly auth cookies."""
    session_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None

    raw_access = extract_access_token(request)
    if raw_access:
        try:
            decoded = decode_access_token(raw_access, settings)
            user_id = uuid.UUID(str(decoded["sub"]))
            session_id = uuid.UUID(str(decoded["sid"]))
        except InvalidTokenError:
            pass

    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    auth_service.logout_session(
        db,
        session_id=session_id,
        user_id=user_id,
        raw_refresh_token=raw_refresh,
    )
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Sessao encerrada com sucesso.")


@router.get(
    "/me",
    response_model=UserPublicResponse,
    summary="Consultar usuario autenticado",
)
def read_current_user(
    auth: AuthenticatedContext = Depends(get_current_auth_context),
) -> UserPublicResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(auth.user)


@router.get(
    "/sessions",
    response_model=list[SessionSummaryResponse],
    summary="Listar sessoes ativas do usuario autenticado",
)
def read_active_sessions(
    auth: AuthenticatedContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db_session),
) -> list[SessionSummaryResponse]:
    """List non-revoked, unexpired sessions belonging exclusively to the authenticated user."""
    rows = session_repository.list_active_sessions(db, user_id=auth.user.id)
    return [
        SessionSummaryResponse(
            id=row.id,
            user_agent=row.user_agent,
            ip_address=row.ip_address,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            expires_at=row.expires_at,
            is_current=(row.id == auth.session_id),
        )
        for row in rows
    ]
