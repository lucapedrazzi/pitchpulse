"""Strategy Pattern per determinare se un ticket guasto blocca uno slot o una configurazione."""

from abc import ABC, abstractmethod

from app.models.enums import TicketSeverity


class TicketImpactStrategy(ABC):
    """Interfaccia Strategy: valuta l'impatto di un ticket su una specifica configurazione/fascia."""

    @abstractmethod
    def affects_slot(self, ticket, config, is_night: bool) -> tuple[bool, str | None]:
        """Restituisce (True, motivo) se il guasto impedisce l'uso dello slot, altrimenti (False, None)."""


class LowImpactStrategy(TicketImpactStrategy):
    """Guasto lieve: solo segnalazione informativa senza blocchi alle prenotazioni."""

    def affects_slot(self, ticket, config, is_night: bool) -> tuple[bool, str | None]:
        return False, None


class NightBlockStrategy(TicketImpactStrategy):
    """Guasto illuminazione: blocca solo le fasce orarie serali che richiedono i fari."""

    def affects_slot(self, ticket, config, is_night: bool) -> tuple[bool, str | None]:
        if is_night:
            return True, f"Illuminazione guasta nelle ore serali: {ticket.title}"
        return False, None


class SectorBlockStrategy(TicketImpactStrategy):
    """Guasto localizzato su mappa SVG: blocca solo le configurazioni che coprono coord_x."""

    def affects_slot(self, ticket, config, is_night: bool) -> tuple[bool, str | None]:
        if config.zone_start <= ticket.coord_x <= config.zone_end:
            return True, f"Settore interessato da guasto: {ticket.title}"
        return False, None


class TotalBlockStrategy(TicketImpactStrategy):
    """Guasto critico: rende inagibile l'intero terreno fisico in tutte le fasce orarie."""

    def affects_slot(self, ticket, config, is_night: bool) -> tuple[bool, str | None]:
        return True, f"Campo inagibile: {ticket.title}"


IMPACT_STRATEGIES: dict[TicketSeverity, TicketImpactStrategy] = {
    TicketSeverity.LOW: LowImpactStrategy(),
    TicketSeverity.NIGHT_BLOCK: NightBlockStrategy(),
    TicketSeverity.SECTOR_BLOCK: SectorBlockStrategy(),
    TicketSeverity.TOTAL_BLOCK: TotalBlockStrategy(),
}


def get_ticket_impact_strategy(severity: TicketSeverity) -> TicketImpactStrategy:
    """Restituisce la strategia concreta associata alla gravità del ticket."""
    return IMPACT_STRATEGIES.get(severity, LowImpactStrategy())
