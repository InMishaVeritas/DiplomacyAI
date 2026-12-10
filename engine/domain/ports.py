"""What the domain needs from an adjudicator. Implemented by engine/adapters; faked in tests."""
from typing import Protocol

from engine.domain.model import Accepted, Board, Rejected, Resolution


class Adjudicator(Protocol):
    def provinces(self) -> set[str]:
        """Every location name on the map, coasts included ('STP', 'STP/SC')."""

    def board(self) -> Board:
        """Positions at the start of the current phase."""

    def validate(self, power: str, order_text: str) -> Accepted | Rejected:
        """Would this single order, in canonical text, be accepted for this power now?"""

    def legal_orders(self, power: str) -> dict[str, list[str]]:
        """Every legal order for this power now, by province."""

    def set_orders(self, power: str, orders: list[str]) -> None:
        """Replace this power's order set for the current phase (orders already checked)."""

    def current_orders(self, power: str) -> list[str]:
        """This power's order set for the current phase, normalised."""

    def resolve(self) -> Resolution:
        """Adjudicate the current phase with the orders set, and move to the next phase."""

    def home_centres(self, power: str) -> list[str]:
        """Home supply centres of a power on this map."""

    def builds_owed(self, power: str) -> int:
        """Adjustment phases: builds allowed (> 0) or disbands owed (< 0). 0 in other phases."""

    def snapshot(self) -> dict:
        """JSON-safe copy of the whole game state."""

    def describe_map(self) -> dict:
        """Provinces (kind, supply centre, coasts, army and fleet adjacencies) and powers' home centres."""

    def map_image(self) -> dict:
        """The map's picture as data for clients: province shapes, unit and centre spots, labels."""


class AdjudicatorFactory(Protocol):
    def new_game(self, map_name: str) -> Adjudicator: ...
    def from_snapshot(self, snapshot: dict) -> Adjudicator: ...
