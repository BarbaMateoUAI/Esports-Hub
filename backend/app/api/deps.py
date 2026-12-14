from typing import AsyncGenerator, Annotated, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.db.database import SessionLocal
from app.models.users import User, Role
import jwt
from jwt.exceptions import InvalidTokenError
from app.core.config import settings
from app.services.change_tracking import bind_audit_user

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/users/login")

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session

async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: AsyncSession = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    result = await db.execute(
        select(User)
        .where(User.email == email)
        .options(
            selectinload(User.roles).selectinload(Role.permissions),
            selectinload(User.specific_permissions),
            selectinload(User.person)
        )
    )
    user = result.scalars().first()
    if user is None:
        raise credentials_exception
    await bind_audit_user(db, user.id, user.email)
    return user

async def get_current_user_optional(
    token: Annotated[str, Depends(OAuth2PasswordBearer(tokenUrl="api/users/login", auto_error=False))],
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            return None
    except InvalidTokenError:
        return None

    result = await db.execute(
        select(User)
        .where(User.email == email)
        .options(
            selectinload(User.roles).selectinload(Role.permissions),
            selectinload(User.specific_permissions),
            selectinload(User.person)
        )
    )
    user = result.scalars().first()
    if user is not None:
        await bind_audit_user(db, user.id, user.email)
    return user

MANAGE_MATCHES_PERMISSION = "manage_matches"

def can_manage_matches(user: Optional[User]) -> bool:
    if user is None or user.is_deleted:
        return False
    if any(r.name == "Admin" for r in user.roles):
        return True
    return any(p.name == MANAGE_MATCHES_PERMISSION for p in user.all_permissions)

async def require_manage_matches(current_user: User = Depends(get_current_user)) -> User:
    if not can_manage_matches(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You lack the '{MANAGE_MATCHES_PERMISSION}' permission."
        )
    return current_user

VIEW_AUDIT_PERMISSION = "view_audit"

def can_view_audit(user: Optional[User]) -> bool:
    if user is None or user.is_deleted:
        return False
    if any(r.name == "Admin" for r in user.roles):
        return True
    return any(p.name == VIEW_AUDIT_PERMISSION for p in user.all_permissions)

async def require_view_audit(current_user: User = Depends(get_current_user)) -> User:
    if not can_view_audit(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You lack the '{VIEW_AUDIT_PERMISSION}' permission."
        )
    return current_user

def is_admin(user: Optional[User]) -> bool:
    return user is not None and not user.is_deleted and any(r.name == "Admin" for r in user.roles)

async def require_admin_role(current_user: User = Depends(get_current_user)) -> User:
    """Solo el rol Admin: para acciones sensibles como descargar la base completa."""
    if not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only users with the Admin role can do this."
        )
    return current_user

async def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    has_admin = any(r.name == "Admin" for r in current_user.roles)
    has_perms = len(current_user.all_permissions) > 0
    if not has_admin and not has_perms:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges"
        )
    return current_user
