"""Authentication HTTP endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    RegistrationResponse,
    TokenResponse,
)
from app.auth.service import (
    AuthenticationError,
    AuthenticationService,
    ClientContext,
    DuplicateEmailError,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.users.schemas import UserResponse

router = APIRouter(tags=["authentication"])


def _client_context(request: Request) -> ClientContext:
    return ClientContext(
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


def _service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticationService:
    return AuthenticationService(db, settings)


AuthService = Annotated[AuthenticationService, Depends(_service)]


@router.post(
    "/auth/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest, request: Request, service: AuthService
) -> RegistrationResponse:
    try:
        user, tokens = await service.register(
            email=str(payload.email),
            password=payload.password,
            full_name=payload.full_name,
            client=_client_context(request),
        )
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=409, detail="Email is already registered"
        ) from exc
    return RegistrationResponse(user=UserResponse.model_validate(user), tokens=tokens)


@router.post("/auth/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest, request: Request, service: AuthService
) -> TokenResponse:
    try:
        return await service.login(
            email=str(payload.email),
            password=payload.password,
            client=_client_context(request),
        )
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest, service: AuthService) -> TokenResponse:
    try:
        return await service.rotate(payload.refresh_token)
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: LogoutRequest, service: AuthService) -> Response:
    await service.logout(payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users/me", response_model=UserResponse)
async def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.get("/auth/protected", response_model=UserResponse)
async def protected_route(current_user: CurrentUser) -> UserResponse:
    """Minimal protected route proving the shared dependency contract."""
    return UserResponse.model_validate(current_user)
