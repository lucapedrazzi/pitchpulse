"""Eccezioni di dominio per disaccoppiare i Service dai dettagli HTTP di FastAPI."""


class DomainError(Exception):
    """Eccezione base di dominio tradotta automaticamente in risposta JSON HTTP."""

    status_code: int = 400

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code
        super().__init__(detail)


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class SlotConflictError(ConflictError):
    """Errore specifico per conflitto di prenotazione su campi modulari o manutenzione."""


class BusinessRuleError(DomainError):
    status_code = 400
