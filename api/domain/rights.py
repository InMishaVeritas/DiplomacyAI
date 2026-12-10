"""Rights: a key is a seat (acts and reads as itself), an observer (reads everything, one game) or the admin."""
from dataclasses import dataclass


class Forbidden(PermissionError):
    pass


@dataclass(frozen=True)
class Principal:
    role: str                  # seat | observer | admin
    game_id: str | None = None
    seat: str | None = None


def _same_game(p: Principal, game_id: str) -> None:
    if p.role != "admin" and p.game_id != game_id:
        raise Forbidden("This key belongs to another game")


def read_seat(p: Principal, game_id: str, requested: str | None) -> str | None:
    """The seat whose data may be read. None = every seat (observers and admin only)."""
    _same_game(p, game_id)
    if p.role == "seat":
        if requested not in (None, p.seat):
            raise Forbidden("A seat key reads only its own seat")
        return p.seat
    return requested


def write_seat(p: Principal, game_id: str) -> str:
    _same_game(p, game_id)
    if p.role != "seat":
        raise Forbidden("Only a seat key can act in a game")
    return p.seat


def require_admin(p: Principal) -> None:
    if p.role != "admin":
        raise Forbidden("Admin key required")


def require_observer(p: Principal, game_id: str) -> None:
    _same_game(p, game_id)
    if p.role not in ("observer", "admin"):
        raise Forbidden("Observer key required")
