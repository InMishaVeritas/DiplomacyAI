"""Composition root of the court AI: the one place that picks adapters."""
import httpx

from court.adapters.http_api import HttpGameApi
from court.domain.personality import Personality
from court.seat import CourtSeat


def make_courts(api_http: httpx.Client, game_id: str, seat_keys: dict[str, str], courts: dict[str, dict]) -> dict[str, CourtSeat]:
    """courts[seat]: the ruler's numbers (personality fields, and `start` relations by seat)."""
    return {seat: CourtSeat(HttpGameApi(api_http, game_id, key), Personality.from_dict(courts[seat]), courts[seat].get("start"))
            for seat, key in seat_keys.items()}
