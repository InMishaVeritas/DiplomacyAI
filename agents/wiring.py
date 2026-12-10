"""Composition root of the agent layer: real API client, OpenRouter model, prompt files, logs."""
import json
import threading
from pathlib import Path

import httpx

from agents.adapters.http_api import HttpGameApi
from agents.adapters.openrouter import OpenRouterLlm
from agents.domain.budget import CostMeter
from agents.domain.seat import Prompts, SeatAgent, Settings

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def load_prompts(folder: Path = PROMPTS_DIR) -> Prompts:
    return Prompts(**{name: (folder / f"{name}.txt").read_text() for name in Prompts.__dataclass_fields__})


class JsonlLog:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f = path.open("a")
        self._lock = threading.Lock()

    def __call__(self, entry: dict) -> None:
        with self._lock:
            self._f.write(json.dumps(entry, default=str) + "\n")
            self._f.flush()


def make_agents(api_http: httpx.Client, game_id: str, seat_keys: dict[str, str], llm_for, out_dir: Path,
                settings: Settings = Settings(), prompts: Prompts | None = None) -> dict[str, SeatAgent]:
    """llm_for(seat) gives each seat its model client."""
    prompts = prompts or load_prompts()
    return {seat: SeatAgent(api=HttpGameApi(api_http, game_id, key), llm=llm_for(seat), prompts=prompts, settings=settings,
                            log=JsonlLog(out_dir / f"{seat.lower()}_transcript.jsonl"))
            for seat, key in seat_keys.items()}


def openrouter_factory(api_key: str, model: str, provider: str | None, meter: CostMeter, out_dir: Path, **options):
    http = httpx.Client(base_url="https://openrouter.ai/api/v1", headers={"Authorization": f"Bearer {api_key}"})
    log = JsonlLog(out_dir / "llm_calls.jsonl")
    return lambda seat: OpenRouterLlm(http, model=model, provider=provider, meter=meter, log=log, label=seat, **options)
