"""Authentication API routes — POST /auth/register, POST /auth/login,
GET /auth/me, POST /auth/logout.

Errors use RFC 7807 Problem Details format.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.api.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserResponse,
)
from rakshak_verify.api.schemas.error import ProblemDetail, problem
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.value_objects.role import Role
from rakshak_verify.infrastructure.auth.tokens import create_access_token
from rakshak_verify.infrastructure.di import Container

router = APIRouter(prefix="/auth")


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ProblemDetail},
        409: {"model": ProblemDetail},
    },
)
async def register_user(
    body: RegisterRequest,
    current_user: User = Depends(get_current_user),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse | JSONResponse:
    """Provision users within the authenticated administrator's tenant."""
    if current_user.role != Role.ADMINISTRATOR or body.merchant_id != current_user.merchant_id:
        raise HTTPException(status_code=403, detail="Tenant administrator required")
    try:
        role = Role(body.role)
    except ValueError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=problem(
                status_code=400,
                title="Invalid role",
                detail=f"Role must be one of: {', '.join(r.value for r in Role)}",
            ).model_dump(),
        )

    use_case = container.register_user_use_case(session)
    try:
        user = await use_case.execute(
            username=body.username,
            password=body.password,
            role=role,
            merchant_id=body.merchant_id,
        )
    except ValueError as exc:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=problem(
                status_code=409,
                title="Conflict",
                detail=str(exc),
            ).model_dump(),
        )

    return UserResponse(
        id=user.id,
        username=user.username,
        role=user.role.value,
        merchant_id=user.merchant_id,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={
        401: {"model": ProblemDetail},
    },
)
async def login(
    body: LoginRequest,
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> LoginResponse | JSONResponse:
    """Authenticate with username + password and issue a JWT access token."""
    use_case = container.authenticate_user_use_case(session)
    user = await use_case.execute(username=body.username, password=body.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        subject=user.id,
        settings=container.settings,
        extra={
            "username": user.username,
            "role": user.role.value,
            "merchant_id": user.merchant_id,
        },
    )

    return LoginResponse(
        access_token=token,
        token_type="bearer",  # noqa: S106 # nosec — bearer token type, not a secret
        user=UserResponse(
            id=user.id,
            username=user.username,
            role=user.role.value,
            merchant_id=user.merchant_id,
            is_active=user.is_active,
            created_at=user.created_at,
        ),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    responses={
        401: {"model": ProblemDetail},
    },
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Return the currently authenticated user."""
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role.value,
        merchant_id=current_user.merchant_id,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
async def logout(
    current_user: User = Depends(get_current_user),
) -> None:
    """Stateless logout — the client discards the JWT. No server-side session to invalidate."""
    return None
