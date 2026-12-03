from enum import Enum


class UserRole(str, Enum):
    PLAYER = "PLAYER"
    CENTER_MANAGER = "CENTER_MANAGER"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


class PartnershipStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    SUSPENDED = "SUSPENDED"


class SurfaceType(str, Enum):
    SYNTHETIC = "SYNTHETIC"
    NATURAL = "NATURAL"
    INDOOR = "INDOOR"


class PitchStatus(str, Enum):
    ACTIVE = "ACTIVE"
    LIGHTING_FAULT = "LIGHTING_FAULT"
    MAINTENANCE = "MAINTENANCE"


class SplitGroup(str, Enum):
    FULL_11 = "FULL_11"
    SPLIT_2X7 = "SPLIT_2X7"
    SPLIT_2X9 = "SPLIT_2X9"
    SPLIT_3X5 = "SPLIT_3X5"
    SINGLE_5 = "SINGLE_5"
    SINGLE_7 = "SINGLE_7"


class BookingStatus(str, Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    MAINT_BLOCKED = "MAINT_BLOCKED"


class TicketCategory(str, Enum):
    TURF = "TURF"
    LIGHTING = "LIGHTING"
    NETS = "NETS"
    LOCKERS = "LOCKERS"


class TicketSeverity(str, Enum):
    LOW = "LOW"
    NIGHT_BLOCK = "NIGHT_BLOCK"
    SECTOR_BLOCK = "SECTOR_BLOCK"
    TOTAL_BLOCK = "TOTAL_BLOCK"


class TicketStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"


class NotificationType(str, Enum):
    SPLIT_REQUESTED = "SPLIT_REQUESTED"
    SPLIT_APPROVED = "SPLIT_APPROVED"
    SPLIT_REJECTED = "SPLIT_REJECTED"
    PLAYER_JOINED = "PLAYER_JOINED"
    PITCH_MAINTENANCE = "PITCH_MAINTENANCE"
