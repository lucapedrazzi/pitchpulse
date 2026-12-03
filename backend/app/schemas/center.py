from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import PartnershipStatus, PitchStatus, SplitGroup, SurfaceType

ALLOWED_FORMATS = {5, 7, 9, 11}


# --- Configurazioni prenotabili (PitchConfig) ---


class PitchConfigCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    label: str = Field(..., min_length=2, max_length=150)
    format: int
    split_group: SplitGroup
    zone_start: int = Field(default=0, ge=0, lt=100)
    zone_end: int = Field(default=100, gt=0, le=100)
    requires_approval: bool = False
    price_per_hour: float = Field(..., gt=0)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_format_and_zones(self):
        if self.format not in ALLOWED_FORMATS:
            raise ValueError("Il formato del campo deve essere 5, 7, 9 oppure 11")
        if self.zone_start >= self.zone_end:
            raise ValueError("zone_start deve essere strettamente minore di zone_end")
        return self


class PitchConfigUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    label: str | None = Field(default=None, min_length=2, max_length=150)
    requires_approval: bool | None = None
    price_per_hour: float | None = Field(default=None, gt=0)
    is_active: bool | None = None


class PitchPresetApply(BaseModel):
    split_group: SplitGroup
    price_per_hour: float = Field(..., gt=0)


class PitchConfigOut(BaseModel):
    id: int
    physical_pitch_id: int
    label: str
    format: int
    split_group: SplitGroup
    zone_start: int
    zone_end: int
    requires_approval: bool
    price_per_hour: float
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


# --- Terreni fisici (PhysicalPitch) ---


class PhysicalPitchCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=2, max_length=120)
    surface_type: SurfaceType = SurfaceType.SYNTHETIC
    is_covered: bool = False
    has_lighting: bool = True
    status: PitchStatus = PitchStatus.ACTIVE


class PhysicalPitchUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=120)
    surface_type: SurfaceType | None = None
    is_covered: bool | None = None
    has_lighting: bool | None = None
    status: PitchStatus | None = None


class PhysicalPitchOut(BaseModel):
    id: int
    center_id: int
    name: str
    surface_type: SurfaceType
    is_covered: bool
    has_lighting: bool
    status: PitchStatus
    configs: list[PitchConfigOut] = []

    model_config = ConfigDict(from_attributes=True)


# --- Centri sportivi (Center) ---


class CenterCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=2, max_length=150)
    city: str = Field(default="Modena", min_length=2, max_length=100)
    address: str = Field(..., min_length=5, max_length=255)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)


class CenterUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=150)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = Field(default=None, min_length=5, max_length=255)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)


class PartnershipStatusUpdate(BaseModel):
    partnership_status: PartnershipStatus


class CenterOut(BaseModel):
    id: int
    manager_id: int
    name: str
    city: str
    address: str
    latitude: float
    longitude: float
    partnership_status: PartnershipStatus
    created_at: datetime
    physical_pitches: list[PhysicalPitchOut] = []

    model_config = ConfigDict(from_attributes=True)
