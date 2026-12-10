"""Composition root of the agent layer: real API client, OpenRouter model, prompt files, logs."""
import json
import threading
from pathlib import Path

import httpx

from agents.adapters.http_api import HttpGameApi
from agents.adapters.ollama import OllamaJsonModel
from agents.adapters.openrouter import OpenRouterLlm
from agents.domain.budget import CostMeter
from agents.domain.counsel import Counsel
from agents.domain.language import Ear, Voice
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


def ollama_language(model: str, base_url: str = "http://127.0.0.1:11434", log_path: Path | None = None,
                    folder: Path = PROMPTS_DIR, **options) -> tuple[Voice, Ear]:
    """The voice and the ear (ADR-002, milestone 5) on one local Ollama model, every call logged to log_path."""
    http = httpx.Client(base_url=base_url)
    log = JsonlLog(log_path) if log_path else (lambda _: None)
    voice = Voice(OllamaJsonModel(http, model, log=log, label="voice", **options), (folder / "voice.txt").read_text())
    ear = Ear(OllamaJsonModel(http, model, log=log, label="ear", **options), (folder / "ear.txt").read_text())
    return voice, ear


def ollama_counsel(model: str, base_url: str = "http://127.0.0.1:11434", log_path: Path | None = None,
                   folder: Path = PROMPTS_DIR, **options) -> Counsel:
    """The counsel (ADR-002, milestone 6) on a local Ollama model, every call logged to log_path."""
    log = JsonlLog(log_path) if log_path else (lambda _: None)
    options.setdefault("timeout", 300.0)                # every court takes counsel in winter: the calls queue
    model_port = OllamaJsonModel(httpx.Client(base_url=base_url), model, log=log, label="posture", **options)
    return Counsel(model_port, (folder / "posture.txt").read_text())


def openrouter_factory(api_key: str, model: str, provider: str | None, meter: CostMeter, out_dir: Path, **options):
    http = httpx.Client(base_url="https://openrouter.ai/api/v1", headers={"Authorization": f"Bearer {api_key}"})
    log = JsonlLog(out_dir / "llm_calls.jsonl")
    return lambda seat: OpenRouterLlm(http, model=model, provider=provider, meter=meter, log=log, label=seat, **options)
