from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.enums import UserRole
from app.models.user import User

ALGORITHM = "HS256"
ACCESS_COOKIE_NAME = "pp_access_token"
REFRESH_COOKIE_NAME = "pp_refresh_token"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
oauth2_optional_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(raw_password: str) -> str:
    """Genera l'hash sicuro della password con salt casuale usando bcrypt."""
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(raw_password: str, hashed_password: str) -> bool:
    """Confronta una password in chiaro con l'hash bcrypt salvato a database."""
    return bcrypt.checkpw(raw_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(user_id: int, role: UserRole) -> str:
    """Crea un JWT access token a breve durata firmato con segreto HS256."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "type": "access",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def create_refresh_token(user_id: int, role: UserRole) -> str:
    """Crea un JWT refresh token a lunga durata da conservare in cookie HttpOnly."""
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "type": "refresh",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str | None = None) -> dict:
    """Decodifica un JWT e verifica opzionalmente il claim 'type' (access vs refresh)."""
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    token_type = payload.get("type")
    if expected_type == "refresh" and token_type != "refresh":
        raise jwt.InvalidTokenError("Token refresh non valido")
    if expected_type == "access" and token_type == "refresh":
        raise jwt.InvalidTokenError("Un refresh token non può essere usato come access token")
    return payload


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    """Imposta access token e refresh token in cookie HttpOnly con SameSite=Lax."""
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/api/auth",
        max_age=settings.refresh_token_expire_days * 86400,
    )


def clear_auth_cookies(response: Response) -> None:
    """Rimuove i cookie di autenticazione dal browser al logout o in caso di sessione scaduta."""
    response.delete_cookie(
        key=ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/auth",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


def _load_user_from_access_token(token: str | None, db: Session) -> User | None:
    if not token:
        return None
    try:
        payload = decode_token(token, expected_type="access")
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            return None
        user_id = int(user_id_str)
    except (jwt.PyJWTError, ValueError):
        return None
    return db.get(User, user_id)


def get_current_user(
    request: Request,
    bearer_token: str | None = Depends(oauth2_optional_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Dependency FastAPI: valida Bearer token JWT oppure cookie HttpOnly e carica l'utente."""
    token = bearer_token or request.cookies.get(ACCESS_COOKIE_NAME)
    user = _load_user_from_access_token(token, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token non valido o scaduto",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_current_user(
    request: Request,
    bearer_token: str | None = Depends(oauth2_optional_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Dependency opzionale: restituisce l'utente autenticato oppure None se anonimo/token invalido."""
    token = bearer_token or request.cookies.get(ACCESS_COOKIE_NAME)
    return _load_user_from_access_token(token, db)


def require_roles(*allowed_roles: UserRole):
    """Factory di dependency per il controllo accessi basato sui ruoli (RBAC)."""

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permessi insufficienti per questa operazione",
            )
        return current_user

    return role_checker
