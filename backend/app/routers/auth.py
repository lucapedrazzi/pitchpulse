from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    UserOut,
    UserPreferencesUpdate,
    UserRegister,
)
from app.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, db: Session = Depends(get_db)):
    """Registra un nuovo Giocatore o Gestore Centro (impedisce auto-assegnazione Admin)."""
    if payload.role == UserRole.PLATFORM_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non è consentito registrarsi autonomamente come PLATFORM_ADMIN",
        )

    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esiste già un account associato a questa email",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        preferred_position=payload.preferred_position,
        city=payload.city.strip(),
        notify_open_matches=payload.notify_open_matches,
        telegram_chat_id=payload.telegram_chat_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=user)


def _authenticate(email: str, password: str, db: Session) -> TokenResponse:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenziali non valide",
        )
    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=user)


@router.post("/login", response_model=TokenResponse)
def login_oauth2_form(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """Login compatibile con il pulsante 'Authorize' di Swagger UI (username = email)."""
    return _authenticate(form_data.username, form_data.password, db)


@router.post("/login-json", response_model=TokenResponse)
def login_json(payload: LoginRequest, db: Session = Depends(get_db)):
    """Login JSON pensato per le chiamate fetch() dal frontend React."""
    return _authenticate(payload.email, payload.password, db)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Restituisce i dati del profilo dell'utente autenticato."""
    return current_user


@router.patch("/me/telegram", response_model=UserOut)
def update_telegram_chat_id(
    telegram_chat_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Collega o scollega il Chat ID Telegram dell'utente per ricevere notifiche Bot."""
    current_user.telegram_chat_id = telegram_chat_id.strip() if telegram_chat_id else None
    db.commit()
    db.refresh(current_user)
    return current_user


@router.patch("/me/preferences", response_model=UserOut)
def update_my_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggiorna ruolo preferito, città e opt-in notifiche dell'Observer 'Manca il Decimo'."""
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "telegram_chat_id":
            current_user.telegram_chat_id = value or None
        else:
            setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user
