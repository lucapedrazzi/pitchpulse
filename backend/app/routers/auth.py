import secrets

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.models.booking import Booking, LobbyParticipant
from app.models.enums import BookingStatus, UserRole
from app.models.user import User
from app.schemas.auth import (
    GoogleAuthRequest,
    GoogleConfigOut,
    LoginRequest,
    SessionOut,
    TokenResponse,
    UserOut,
    UserPreferencesUpdate,
    UserRegister,
    UserStatsOut,
)
from app.security import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_optional_current_user,
    hash_password,
    set_auth_cookies,
    verify_password,
)
from app.services.conflict_engine import ensure_utc
from app.services.rate_limiter import rate_limit_dependency

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_session(response: Response, user: User) -> TokenResponse:
    """Emette Access + Refresh Token e imposta i relativi cookie HttpOnly."""
    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, user.role)
    set_auth_cookies(response, access_token, refresh_token)
    return TokenResponse(access_token=access_token, user=user)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserRegister,
    response: Response,
    _: None = Depends(rate_limit_dependency("auth_register", max_requests=10, window_seconds=60)),
    db: Session = Depends(get_db),
):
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

    return _issue_session(response, user)


def _authenticate(email: str, password: str, db: Session) -> User:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenziali non valide",
        )
    return user


@router.post("/login", response_model=TokenResponse)
def login_oauth2_form(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    _: None = Depends(rate_limit_dependency("auth_login", max_requests=10, window_seconds=60)),
    db: Session = Depends(get_db),
):
    """Login compatibile con il pulsante 'Authorize' di Swagger UI (username = email)."""
    user = _authenticate(form_data.username, form_data.password, db)
    return _issue_session(response, user)


@router.post("/login-json", response_model=TokenResponse)
def login_json(
    payload: LoginRequest,
    response: Response,
    _: None = Depends(rate_limit_dependency("auth_login", max_requests=10, window_seconds=60)),
    db: Session = Depends(get_db),
):
    """Login JSON pensato per le chiamate fetch() dal frontend React."""
    user = _authenticate(payload.email, payload.password, db)
    return _issue_session(response, user)


def _get_configured_google_client_id() -> str:
    """Restituisce il Client ID Google solo se realmente configurato (ignora segnaposto)."""
    cid = settings.google_client_id.strip()
    upper = cid.upper()
    if not cid or "IL_TUO_CLIENT_ID" in upper or "INCOLLA_" in upper or "YOUR_CLIENT_ID" in upper:
        return ""
    return cid


async def verify_google_id_token(credential: str) -> dict:
    """Verifica lato server il Google ID Token tramite l'endpoint ufficiale Google OAuth2."""
    expected_client_id = _get_configured_google_client_id()
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.get(GOOGLE_TOKENINFO_URL, params={"id_token": credential})
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Impossibile contattare Google per verificare il token di accesso",
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Google non valido o scaduto",
        )

    data = response.json()
    if not expected_client_id or data.get("aud") != expected_client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Il token Google non appartiene a questa applicazione",
        )
    if data.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Emittente del token Google non valido",
        )
    if str(data.get("email_verified")).lower() != "true" or not data.get("email"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="L'account Google deve avere un'email verificata",
        )
    return data


@router.get("/google/config", response_model=GoogleConfigOut)
def get_google_auth_config():
    """Espone al frontend il Client ID pubblico Google se configurato sul server."""
    client_id = _get_configured_google_client_id()
    return GoogleConfigOut(enabled=bool(client_id), client_id=client_id or None)


@router.post("/google", response_model=TokenResponse)
async def login_or_register_with_google(
    payload: GoogleAuthRequest,
    response: Response,
    _: None = Depends(rate_limit_dependency("auth_google", max_requests=15, window_seconds=60)),
    db: Session = Depends(get_db),
):
    """Accede o registra automaticamente un utente verificando il Google ID Token (OIDC)."""
    if not _get_configured_google_client_id():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Accesso con Google non ancora configurato sul server (imposta GOOGLE_CLIENT_ID).",
        )
    if payload.role == UserRole.PLATFORM_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non è consentito registrarsi autonomamente come PLATFORM_ADMIN",
        )

    token_info = await verify_google_id_token(payload.credential)
    normalized_email = token_info["email"].strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if payload.mode == "login":
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Utente non esistente: nessun account associato a questa email Google. Registrati per creare il tuo profilo.",
            )
    else:
        if user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esiste già un account associato a questa email Google. Usa la scheda Accedi.",
            )
        raw_name = (token_info.get("name") or normalized_email.split("@")[0]).strip()
        full_name = raw_name[:120] if len(raw_name) >= 2 else "Utente Google"
        user = User(
            email=normalized_email,
            # Password casuale robusta: l'utente accede tramite OAuth Google
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=full_name,
            role=payload.role,
            preferred_position=payload.preferred_position,
            city=payload.city.strip(),
            notify_open_matches=payload.notify_open_matches,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    return _issue_session(response, user)


@router.get("/session", response_model=SessionOut)
def get_session_state(
    request: Request,
    response: Response,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """Restituisce lo stato di sessione corrente (rinnovando silenziosamente con Refresh Token)."""
    if current_user is not None:
        return SessionOut(authenticated=True, user=current_user)

    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if refresh_token:
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
            user_id = int(payload["sub"])
            user = db.get(User, user_id)
            if user is not None:
                _issue_session(response, user)
                return SessionOut(authenticated=True, user=user)
        except (jwt.PyJWTError, ValueError, KeyError):
            clear_auth_cookies(response)

    return SessionOut(authenticated=False, user=None)


@router.post("/refresh", response_model=TokenResponse)
def refresh_auth_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Rinnova la coppia Access/Refresh Token usando il Refresh Token nel cookie HttpOnly."""
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_token:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessione scaduta o non presente",
        )
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token non valido o scaduto",
        )

    user = db.get(User, user_id)
    if user is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utente associato alla sessione non trovato",
        )
    return _issue_session(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_session(response: Response):
    """Cancella i cookie HttpOnly di sessione dal browser."""
    clear_auth_cookies(response)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Restituisce i dati del profilo dell'utente autenticato."""
    return current_user


@router.patch("/me/telegram", response_model=UserOut)
def update_telegram_chat_id(
    telegram_chat_id: str | None = Query(default=None, max_length=64),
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
    """Aggiorna profilo giocatore, preferenze campo e opt-in notifiche 'Manca il Decimo'."""
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field in ("telegram_chat_id", "preferred_play_time", "preferred_play_days", "skill_level"):
            setattr(current_user, field, value or None)
        elif field == "age":
            current_user.age = value
        elif value is not None:
            setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/stats", response_model=UserStatsOut)
def get_my_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Statistiche giocatore: partite organizzate, presenze in lobby e quota media a testa."""
    valid_statuses = (BookingStatus.CONFIRMED, BookingStatus.PENDING_APPROVAL)
    organized = (
        db.query(Booking)
        .options(selectinload(Booking.pitch_config))
        .filter(
            Booking.organizer_id == current_user.id,
            Booking.status.in_(valid_statuses),
        )
        .all()
    )
    joined = (
        db.query(Booking)
        .join(LobbyParticipant, LobbyParticipant.booking_id == Booking.id)
        .options(selectinload(Booking.pitch_config))
        .filter(
            LobbyParticipant.user_id == current_user.id,
            Booking.organizer_id != current_user.id,
            Booking.status.in_(valid_statuses),
        )
        .all()
    )

    unique_matches = {b.id: b for b in organized}
    for b in joined:
        unique_matches[b.id] = b

    shares: list[float] = []
    for b in unique_matches.values():
        if b.price_per_player is not None and b.price_per_player > 0:
            shares.append(float(b.price_per_player))
        elif b.pitch_config is not None:
            hours = max(
                0.5,
                (ensure_utc(b.end_time) - ensure_utc(b.start_time)).total_seconds() / 3600.0,
            )
            total_cost = b.pitch_config.price_per_hour * hours
            players_count = max(2, b.pitch_config.format * 2)
            shares.append(total_cost / players_count)

    avg_share = round(sum(shares) / len(shares), 2) if shares else None
    return UserStatsOut(
        bookings_organized=len(organized),
        lobby_matches=len(joined) + sum(1 for b in organized if b.open_lobby),
        average_share=avg_share,
    )
