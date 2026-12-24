from decouple import config
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.account.deps import get_current_user, require_admin
from app.account.models import User
from app.account.schemas import (
    PasswordChangeRequest,
    PasswordResetEmailRequest,
    PasswordResetRequest,
    UserCreate,
    UserLogin,
    UserOut,
)
from app.account.services import (
    authenticate_user,
    change_password,
    create_user,
    email_verfication_send,
    password_reset_email_send,
    verify_email_token,
    verify_password_reset_token,
)
from app.account.utils import create_tokens, revoke_refresh_token, verify_refresh_token
from app.ai.guardrails import SlidingWindowRateLimiter
from app.db.config import SessionDep

router = APIRouter()

COOKIE_SECURE = config("COOKIE_SECURE", default=False, cast=bool)
COOKIE_SAMESITE = config("COOKIE_SAMESITE", default="lax")
DEMO_LOGIN_ENABLED = config("DEMO_LOGIN_ENABLED", default=True, cast=bool)
DEMO_USER_EMAIL = config("DEMO_USER_EMAIL", default="demo@nexcart.ai").strip().lower()
_demo_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


def _set_auth_cookies(response: JSONResponse, tokens: dict) -> None:
    response.set_cookie(
        key="access_token",
        value=tokens["access_token"],
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=60 * 60 * 24,
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=tokens["refresh_token"],
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=60 * 60 * 24 * 7,
        path="/",
    )


@router.post("/register", response_model=UserOut)
async def register(session: SessionDep, user: UserCreate):
    return await create_user(session, user)


@router.post("/login")
async def login(session: SessionDep, user_login: UserLogin):
    user = await authenticate_user(session, user_login)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    tokens = await create_tokens(session, user)
    response = JSONResponse(content={"message": "Login successful"})
    _set_auth_cookies(response, tokens)
    return response


@router.post("/demo-login")
async def demo_login(session: SessionDep, request: Request):
    if not DEMO_LOGIN_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is currently disabled",
        )
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    host = fwd or (request.client.host if request.client else "unknown")
    allowed, retry_after = _demo_rate_limiter.allow(f"demo:{host}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many demo sign-in attempts. Please retry in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    stmt = select(User).where(User.email == DEMO_USER_EMAIL)
    user = (await session.scalars(stmt)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo account is not configured",
        )
    if not user.is_active or user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Configured demo account must be an active non-admin shopper",
        )

    tokens = await create_tokens(session, user)
    response = JSONResponse(
        content={
            "message": "Demo login successful",
            "user": {"id": user.id, "email": user.email, "is_admin": False},
        }
    )
    _set_auth_cookies(response, tokens)
    return response


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/refresh")
async def refresh_token(session: SessionDep, request: Request):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )
    user = await verify_refresh_token(session, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )
    # Single-use refresh token rotation: revoke the presented token before issuing a new pair
    await revoke_refresh_token(session, token)
    tokens = await create_tokens(session, user)
    response = JSONResponse(content={"message": "Token refreshed successfully"})
    _set_auth_cookies(response, tokens)
    return response


@router.post("/send-verification-email")
async def send_verification_email(user: User = Depends(get_current_user)):
    return await email_verfication_send(user)


@router.get("/verify-email")
async def verify_email(session: SessionDep, token: str):
    return await verify_email_token(session, token)


@router.post("/change-password")
async def password_change(
    session: SessionDep,
    data: PasswordChangeRequest,
    user: User = Depends(get_current_user),
):
    await change_password(session, user, data)
    return {"msg": "Password changed successfully"}


@router.post("/send-password-reset-email")
async def send_password_reset_email(session: SessionDep, data: PasswordResetEmailRequest):
    return await password_reset_email_send(session, data)


@router.post("/verify-password-reset-token")
async def verify_password_reset_email(session: SessionDep, data: PasswordResetRequest):
    return await verify_password_reset_token(session, data)


@router.get("/admin")
async def admin(user: User = Depends(require_admin)):
    return {"msg": f"Welcome Admin {user.email}"}


@router.post("/logout")
async def logout(
    session: SessionDep,
    request: Request,
    user: User = Depends(get_current_user),
):
    rt = request.cookies.get("refresh_token")
    if rt:
        await revoke_refresh_token(session, rt)

    response = JSONResponse(content={"detail": "Logged out"})
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key="refresh_token",
        path="/",
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
    )
    return response
