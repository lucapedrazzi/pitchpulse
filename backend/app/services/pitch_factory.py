"""Factory Pattern per generare configurazioni modulari coerenti sugli intervalli [0..100]."""

from app.models.center import PitchConfig
from app.models.enums import SplitGroup

# Ogni voce: (suffisso etichetta, formato, zone_start, zone_end, requires_approval)
PRESET_SPECS: dict[SplitGroup, list[tuple[str, int, int, int, bool]]] = {
    SplitGroup.FULL_11: [
        ("Intero a 11", 11, 0, 100, False),
    ],
    SplitGroup.SPLIT_2X7: [
        ("Metà Nord (Calcio a 7)", 7, 0, 50, True),
        ("Metà Sud (Calcio a 7)", 7, 50, 100, True),
    ],
    SplitGroup.SPLIT_2X9: [
        ("Metà Nord (Calcio a 9)", 9, 0, 50, True),
        ("Metà Sud (Calcio a 9)", 9, 50, 100, True),
    ],
    SplitGroup.SPLIT_3X5: [
        ("Settore A (Calcio a 5)", 5, 0, 33, True),
        ("Settore B (Calcio a 5)", 5, 33, 66, True),
        ("Settore C (Calcio a 5)", 5, 66, 100, True),
    ],
    SplitGroup.SINGLE_7: [
        ("Calcio a 7", 7, 0, 100, False),
    ],
    SplitGroup.SINGLE_5: [
        ("Calcio a 5", 5, 0, 100, False),
    ],
}


class PitchLayoutFactory:
    """Factory che crea tutte le PitchConfig di un preset garantendo partizioni valide [0..100]."""

    @classmethod
    def build_configs(
        cls,
        physical_pitch_id: int,
        pitch_name: str,
        split_group: SplitGroup,
        price_per_hour: float,
    ) -> list[PitchConfig]:
        specs = PRESET_SPECS.get(split_group)
        if not specs:
            raise ValueError(f"Preset non supportato: {split_group}")

        return [
            PitchConfig(
                physical_pitch_id=physical_pitch_id,
                label=f"{pitch_name} — {suffix}",
                format=fmt,
                split_group=split_group,
                zone_start=z_start,
                zone_end=z_end,
                requires_approval=requires_approval,
                price_per_hour=price_per_hour,
                is_active=True,
            )
            for suffix, fmt, z_start, z_end, requires_approval in specs
        ]
