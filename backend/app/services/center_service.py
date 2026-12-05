"""Service Layer per la gestione di Centri Sportivi, Terreni Fisici e Configurazioni Modulari."""

from sqlalchemy.orm import Session, selectinload

from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import PartnershipStatus, UserRole
from app.models.user import User
from app.schemas.center import (
    CenterCreate,
    CenterUpdate,
    PartnershipStatusUpdate,
    PhysicalPitchCreate,
    PhysicalPitchUpdate,
    PitchConfigCreate,
    PitchConfigUpdate,
    PitchPresetApply,
)
from app.services.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.services.pitch_factory import PitchLayoutFactory


class CenterService:
    """Incapsula logica di dominio e persistenza su centri, terreni e configurazioni."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _query_centers_with_pitches(self):
        return self.db.query(Center).options(
            selectinload(Center.physical_pitches).selectinload(PhysicalPitch.configs)
        )

    @staticmethod
    def _ensure_center_access(center: Center, user: User) -> None:
        if user.role != UserRole.PLATFORM_ADMIN and center.manager_id != user.id:
            raise ForbiddenError("Non sei il gestore autorizzato di questo centro sportivo")

    def list_approved(
        self,
        pitch_format: int | None = None,
        is_covered: bool | None = None,
    ) -> list[Center]:
        centers = (
            self._query_centers_with_pitches()
            .filter(Center.partnership_status == PartnershipStatus.APPROVED)
            .order_by(Center.name.asc())
            .all()
        )
        if pitch_format is None and is_covered is None:
            return centers

        filtered: list[Center] = []
        for center in centers:
            matching_pitch = any(
                (is_covered is None or pitch.is_covered == is_covered)
                and (
                    pitch_format is None
                    or any(cfg.is_active and cfg.format == pitch_format for cfg in pitch.configs)
                )
                for pitch in center.physical_pitches
            )
            if matching_pitch:
                filtered.append(center)
        return filtered

    def list_by_manager(self, current_user: User) -> list[Center]:
        return (
            self._query_centers_with_pitches()
            .filter(Center.manager_id == current_user.id)
            .order_by(Center.created_at.desc())
            .all()
        )

    def list_all(self) -> list[Center]:
        return self._query_centers_with_pitches().order_by(Center.created_at.desc()).all()

    def get_detail(self, center_id: int, current_user: User | None) -> Center:
        center = self._query_centers_with_pitches().filter(Center.id == center_id).first()
        if center is None:
            raise NotFoundError("Centro non trovato")
        if center.partnership_status != PartnershipStatus.APPROVED:
            is_owner = current_user is not None and (
                current_user.role == UserRole.PLATFORM_ADMIN or center.manager_id == current_user.id
            )
            if not is_owner:
                raise NotFoundError("Centro non trovato")
        return center

    def create_center(self, payload: CenterCreate, current_user: User) -> Center:
        initial_status = (
            PartnershipStatus.APPROVED
            if current_user.role == UserRole.PLATFORM_ADMIN
            else PartnershipStatus.PENDING
        )
        center = Center(
            manager_id=current_user.id,
            name=payload.name.strip(),
            city=payload.city.strip(),
            address=payload.address.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            partnership_status=initial_status,
        )
        self.db.add(center)
        self.db.commit()
        self.db.refresh(center)
        return center

    def update_center(
        self,
        center_id: int,
        payload: CenterUpdate,
        current_user: User,
    ) -> Center:
        center = self._query_centers_with_pitches().filter(Center.id == center_id).first()
        if center is None:
            raise NotFoundError("Centro non trovato")
        self._ensure_center_access(center, current_user)

        for field, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(center, field, value.strip() if isinstance(value, str) else value)

        self.db.commit()
        self.db.refresh(center)
        return center

    def update_partnership_status(
        self,
        center_id: int,
        payload: PartnershipStatusUpdate,
    ) -> Center:
        center = self._query_centers_with_pitches().filter(Center.id == center_id).first()
        if center is None:
            raise NotFoundError("Centro non trovato")

        center.partnership_status = payload.partnership_status
        self.db.commit()
        self.db.refresh(center)
        return center

    def delete_center(self, center_id: int, current_user: User) -> None:
        center = self.db.get(Center, center_id)
        if center is None:
            raise NotFoundError("Centro non trovato")
        self._ensure_center_access(center, current_user)

        self.db.delete(center)
        self.db.commit()

    def create_pitch(
        self,
        center_id: int,
        payload: PhysicalPitchCreate,
        current_user: User,
    ) -> PhysicalPitch:
        center = self.db.get(Center, center_id)
        if center is None:
            raise NotFoundError("Centro non trovato")
        self._ensure_center_access(center, current_user)

        pitch = PhysicalPitch(
            center_id=center.id,
            name=payload.name.strip(),
            surface_type=payload.surface_type,
            is_covered=payload.is_covered,
            has_lighting=payload.has_lighting,
            status=payload.status,
        )
        self.db.add(pitch)
        self.db.commit()
        self.db.refresh(pitch)
        return pitch

    def update_pitch(
        self,
        pitch_id: int,
        payload: PhysicalPitchUpdate,
        current_user: User,
    ) -> PhysicalPitch:
        pitch = (
            self.db.query(PhysicalPitch)
            .options(selectinload(PhysicalPitch.configs), selectinload(PhysicalPitch.center))
            .filter(PhysicalPitch.id == pitch_id)
            .first()
        )
        if pitch is None:
            raise NotFoundError("Terreno non trovato")
        self._ensure_center_access(pitch.center, current_user)

        for field, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(pitch, field, value.strip() if isinstance(value, str) else value)

        self.db.commit()
        self.db.refresh(pitch)
        return pitch

    def delete_pitch(self, pitch_id: int, current_user: User) -> None:
        pitch = (
            self.db.query(PhysicalPitch)
            .options(selectinload(PhysicalPitch.center))
            .filter(PhysicalPitch.id == pitch_id)
            .first()
        )
        if pitch is None:
            raise NotFoundError("Terreno non trovato")
        self._ensure_center_access(pitch.center, current_user)

        self.db.delete(pitch)
        self.db.commit()

    def create_pitch_config(
        self,
        pitch_id: int,
        payload: PitchConfigCreate,
        current_user: User,
    ) -> PitchConfig:
        pitch = (
            self.db.query(PhysicalPitch)
            .options(selectinload(PhysicalPitch.center))
            .filter(PhysicalPitch.id == pitch_id)
            .first()
        )
        if pitch is None:
            raise NotFoundError("Terreno non trovato")
        self._ensure_center_access(pitch.center, current_user)

        config = PitchConfig(
            physical_pitch_id=pitch.id,
            label=payload.label.strip(),
            format=payload.format,
            split_group=payload.split_group,
            zone_start=payload.zone_start,
            zone_end=payload.zone_end,
            requires_approval=payload.requires_approval,
            price_per_hour=payload.price_per_hour,
            is_active=payload.is_active,
        )
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return config

    def apply_layout_preset(
        self,
        pitch_id: int,
        payload: PitchPresetApply,
        current_user: User,
    ) -> list[PitchConfig]:
        pitch = (
            self.db.query(PhysicalPitch)
            .options(selectinload(PhysicalPitch.center), selectinload(PhysicalPitch.configs))
            .filter(PhysicalPitch.id == pitch_id)
            .first()
        )
        if pitch is None:
            raise NotFoundError("Terreno non trovato")
        self._ensure_center_access(pitch.center, current_user)

        if any(cfg.split_group == payload.split_group for cfg in pitch.configs):
            raise ConflictError(
                f"Il preset {payload.split_group.value} è già configurato su questo terreno"
            )

        created_configs = PitchLayoutFactory.build_configs(
            physical_pitch_id=pitch.id,
            pitch_name=pitch.name,
            split_group=payload.split_group,
            price_per_hour=payload.price_per_hour,
        )
        self.db.add_all(created_configs)
        self.db.commit()
        for cfg in created_configs:
            self.db.refresh(cfg)
        return created_configs

    def update_pitch_config(
        self,
        config_id: int,
        payload: PitchConfigUpdate,
        current_user: User,
    ) -> PitchConfig:
        config = (
            self.db.query(PitchConfig)
            .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
            .filter(PitchConfig.id == config_id)
            .first()
        )
        if config is None:
            raise NotFoundError("Configurazione non trovata")
        self._ensure_center_access(config.physical_pitch.center, current_user)

        for field, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(config, field, value.strip() if isinstance(value, str) else value)

        self.db.commit()
        self.db.refresh(config)
        return config

    def delete_pitch_config(self, config_id: int, current_user: User) -> None:
        config = (
            self.db.query(PitchConfig)
            .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
            .filter(PitchConfig.id == config_id)
            .first()
        )
        if config is None:
            raise NotFoundError("Configurazione non trovata")
        self._ensure_center_access(config.physical_pitch.center, current_user)

        self.db.delete(config)
        self.db.commit()
