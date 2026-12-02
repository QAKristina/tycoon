"""Domain exceptions. The API layer maps them to HTTP status codes."""


class GameError(Exception):
    """Base class for every expected, player-facing game error."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnknownItem(GameError):
    status_code = 404


class ItemLocked(GameError):
    pass


class MaxLevelReached(GameError):
    pass


class InvalidQuantity(GameError):
    pass


class InsufficientResources(GameError):
    pass


class EventNotFound(GameError):
    status_code = 404


class InvalidChoice(GameError):
    pass


class PlayerNotFound(GameError):
    status_code = 404


class DuplicateRequest(GameError):
    """The same request id was already processed (double click, network retry...)."""

    status_code = 409


class ConcurrencyConflict(GameError):
    """The game state was modified by another request in the meantime."""

    status_code = 409
