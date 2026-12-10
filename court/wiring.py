"""Composition root of the court AI: the one place that picks adapters."""
import httpx

from court.adapters.http_api import HttpGameApi
from court.domain.personality import Personality
from court.ports import Counsel, Ear, Voice
from court.seat import CourtSeat


def make_courts(api_http: httpx.Client, game_id: str, seat_keys: dict[str, str], courts: dict[str, dict],
                voice: Voice | None = None, ear: Ear | None = None, voice_to: set[str] | None = None,
                counsel: Counsel | None = None) -> dict[str, CourtSeat]:
    """courts[seat]: the ruler's numbers (personality fields, and `start` relations by seat). voice and ear: the
    optional LLM language (milestone 5), built by a caller that knows the LLM layer; the court never imports it.
    voice_to: the seats whose letters the voice writes (the people); None for all."""
    return {seat: CourtSeat(HttpGameApi(api_http, game_id, key), Personality.from_dict(courts[seat]), courts[seat].get("start"),
                            voice=voice, ear=ear, voice_to=voice_to, counsel=counsel)
            for seat, key in seat_keys.items()}
