import logging
from decouple import config
from app.account.models import User
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status
from app.account.schemas import PasswordChangeRequest, PasswordResetEmailRequest, PasswordResetRequest, UserCreate, UserLogin
from app.account.utils import create_email_verification_token, create_password_reset_token, get_user_by_email, hash_password, verify_email_token_and_get_user_id, verify_password

logger = logging.getLogger(__name__)
FRONTEND_URL = config("FRONTEND_URL", default="http://localhost:3000").rstrip("/")
DEMO_LOGIN_ENABLED = config("DEMO_LOGIN_ENABLED", default=True, cast=bool)
DEMO_USER_EMAIL = config("DEMO_USER_EMAIL", default="demo@nexcart.ai").strip().lower()

async def create_user(session: AsyncSession, user: UserCreate):
  stmt = select(User).where(User.email == user.email)
  result = await session.scalars(stmt)
  if result.first():
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

  new_user = User(
    email = user.email,
    hashed_password = hash_password(user.password)
  )
  session.add(new_user)
  await session.commit()
  await session.refresh(new_user)
  return new_user

async def authenticate_user(session: AsyncSession, user_login: UserLogin):
  stmt = select(User).where(User.email == user_login.email)
  result = await session.scalars(stmt)
  user = result.first()

  if not user or not verify_password(user_login.password, user.hashed_password):
    return None

  return user

async def email_verfication_send(user: User):
  create_email_verification_token(user.id)
  logger.info("Email verification token generated for user_id=%s (SMTP not configured)", user.id)
  return {"msg": "Verification email sent"}

async def verify_email_token(session: AsyncSession, token: str):
  user_id = verify_email_token_and_get_user_id(token, "verify_email")
  if not user_id:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired token")
  
  stmt = select(User).where(User.id == user_id)
  result = await session.scalars(stmt)
  user = result.first()

  if not user: 
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
  
  user.is_verified = True
  session.add(user)
  await session.commit()
  return {"msg": "Email verified successfully"}

async def change_password(session: AsyncSession, user: User, data: PasswordChangeRequest):
  if DEMO_LOGIN_ENABLED and user.email.lower() == DEMO_USER_EMAIL:
    raise HTTPException(
      status_code=status.HTTP_403_FORBIDDEN,
      detail="Password changes are disabled for the shared demo account",
    )
  if not verify_password(data.old_password, user.hashed_password):
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Old password is incorrect")
  user.hashed_password = hash_password(data.new_password)
  session.add(user)
  await session.commit()

async def password_reset_email_send(session: AsyncSession, data: PasswordResetEmailRequest):
  user = await get_user_by_email(session, data.email)
  if user:
    create_password_reset_token(user.id)
    logger.info("Password reset token generated for user_id=%s (SMTP not configured)", user.id)
  # Always return generic response to prevent account enumeration
  return {"msg": "If that email is registered, a password reset link has been sent"}

async def verify_password_reset_token(session: AsyncSession, data: PasswordResetRequest):
  user_id = verify_email_token_and_get_user_id(data.token, "password_reset")
  if not user_id:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired token")
  
  stmt = select(User).where(User.id == user_id)
  result = await session.scalars(stmt)
  user = result.first()

  if not user: 
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
  if DEMO_LOGIN_ENABLED and user.email.lower() == DEMO_USER_EMAIL:
    raise HTTPException(
      status_code=status.HTTP_403_FORBIDDEN,
      detail="Password resets are disabled for the shared demo account",
    )
  
  user.hashed_password = hash_password(data.new_password)
  session.add(user)
  await session.commit()
  return {"msg": "Password reset successful"}
