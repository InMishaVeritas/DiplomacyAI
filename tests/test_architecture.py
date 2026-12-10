"""The separation rules, enforced. A failing test here means logic leaked across a boundary."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STDLIB = set(sys.stdlib_module_names)
PROJECT_FOLDERS = ("engine", "api", "agents", "court", "play", "scenarios", "analysis", "tests", "step0", "step1")   # our code; not .venv, not harness


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def sources(folder: str, *, tests: bool = False) -> list[Path]:
    found = [p for p in sorted((ROOT / folder).rglob("*.py")) if tests or "tests" not in p.parts]
    return found


def test_the_rules_scan_real_files():
    """Guard against vacuous passes (a wrong ROOT once made every rule here scan nothing)."""
    assert (ROOT / "pyproject.toml").exists(), ROOT
    for folder in ("engine/domain", "engine", "api/domain", "api", "agents/domain", "agents", "court/domain", "court"):
        assert len(sources(folder)) >= 3, folder


def test_only_the_adapters_import_the_adjudicator_package():
    project = [p for folder in PROJECT_FOLDERS if (ROOT / folder).exists() for p in sources(folder, tests=True)]
    offenders = [str(p.relative_to(ROOT)) for p in project
                 if "engine/adapters" not in str(p) and any(m == "diplomacy" or m.startswith("diplomacy.") for m in imports(p))]
    assert offenders == []


def test_domain_depends_on_nothing_but_itself_and_the_standard_library():
    for p in sources("engine/domain"):
        for m in imports(p):
            assert m.startswith("engine.domain") or m.split(".")[0] in STDLIB, f"{p.name} imports {m}"


def test_only_the_wiring_chooses_an_adapter():
    for p in sources("engine"):
        if p.name == "wiring.py" or "adapters" in p.parts:
            continue
        assert not any(m.startswith("engine.adapters") for m in imports(p)), p.name


def test_nothing_outside_the_engine_imports_it():
    """Other services (agent layer, analysis) must go through the API, never import the engine."""
    for folder in ("agents", "api", "analysis", "scenarios", "court"):
        if (ROOT / folder).exists():
            for p in sources(folder, tests=True):
                assert not any(m == "engine" or m.startswith("engine.") for m in imports(p)), str(p.relative_to(ROOT))


def test_api_domain_depends_on_nothing_but_itself_and_the_standard_library():
    for p in sources("api/domain"):
        for m in imports(p):
            assert m.startswith("api.domain") or m.split(".")[0] in STDLIB, f"{p.name} imports {m}"


def test_only_the_api_wiring_chooses_an_adapter():
    for p in sources("api"):
        if p.name == "wiring.py" or "adapters" in p.parts:
            continue
        assert not any(m.startswith("api.adapters") for m in imports(p)), p.name


def test_the_engine_never_imports_the_api():
    for p in sources("engine", tests=True):
        assert not any(m == "api" or m.startswith("api.") for m in imports(p)), str(p.relative_to(ROOT))


RULE_WORDS = re.compile(r"\b(adjacen\w*|convoy\w*|supply.?centre|dislodg\w*|coast\w*)\b", re.I)


def rule_vocabulary(paths) -> list[str]:
    return [f"{p.relative_to(ROOT)}: {line.strip()}" for p in paths for line in p.read_text().splitlines()
            if RULE_WORDS.search(line) and not line.strip().startswith("#")]


def test_no_game_rule_vocabulary_in_the_api():
    """The API knows seats, stages and messages, never units or provinces: those words belong to the engine."""
    assert rule_vocabulary(sources("api")) == []


def test_no_game_rule_vocabulary_in_the_agent_layer_or_its_prompts():
    """The agents learn the rules only from the API's answers (legal orders, refusal reasons)."""
    prompts = sorted((ROOT / "agents" / "prompts").glob("*.txt"))
    assert len(prompts) >= 5
    assert rule_vocabulary(sources("agents") + prompts) == []


def test_agent_domain_depends_on_nothing_but_itself_and_the_standard_library():
    for p in sources("agents/domain"):
        for m in imports(p):
            assert m.startswith("agents.domain") or m.split(".")[0] in STDLIB, f"{p.name} imports {m}"


def test_only_the_agent_wiring_chooses_an_adapter():
    for p in sources("agents"):
        if p.name in ("wiring.py", "__main__.py") or "adapters" in p.parts:
            continue
        assert not any(m.startswith("agents.adapters") for m in imports(p)), p.name


def test_the_agent_layer_and_scenarios_are_api_clients_only():
    for folder in ("agents", "scenarios"):
        for p in sources(folder, tests=True):
            bad = [m for m in imports(p) if m.split(".")[0] in ("api", "engine")]
            assert bad == [], f"{p.relative_to(ROOT)} imports {bad}"


def test_every_test_folder_runs_by_default():
    """agents/tests once sat outside testpaths, so a plain `pytest` silently skipped 43 tests."""
    import tomllib
    paths = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]["testpaths"]
    covered = [ROOT / p for p in paths]
    for folder in PROJECT_FOLDERS:
        for d in (ROOT / folder).rglob("tests") if (ROOT / folder).exists() else []:
            if d.is_dir():
                assert any(d == c or c in d.parents for c in covered), f"{d.relative_to(ROOT)} is not in testpaths"


# --- the court AI (ADR-002): the deterministic layer that knows the game; the LLM layer stays rule-free ---------

def test_court_domain_depends_on_nothing_but_itself_and_the_standard_library():
    for p in sources("court/domain"):
        for m in imports(p):
            assert m.startswith("court.domain") or m.split(".")[0] in STDLIB, f"{p.name} imports {m}"


def test_only_the_court_wiring_chooses_an_adapter():
    for p in sources("court"):
        if p.name == "wiring.py" or "adapters" in p.parts:
            continue
        assert not any(m.startswith("court.adapters") for m in imports(p)), p.name


def test_the_court_and_the_llm_layer_stay_apart():
    """Game knowledge lives in the court; the LLM layer never reaches for it (and the court does not need the LLM layer)."""
    for p in sources("agents", tests=True):
        assert not any(m == "court" or m.startswith("court.") for m in imports(p)), str(p.relative_to(ROOT))
    for p in sources("court"):
        assert not any(m == "agents" or m.startswith("agents.") for m in imports(p)), str(p.relative_to(ROOT))


def test_play_joins_court_and_llm_layer_as_an_api_client_and_nothing_depends_on_it():
    """play/ is the composition root for the court's Voice and Ear (milestone 5): it may import both layers' wiring,
    never the engine or the API, and neither layer imports it."""
    for p in sources("play", tests=True):
        bad = [m for m in imports(p) if m.split(".")[0] in ("api", "engine")]
        assert bad == [], f"{p.relative_to(ROOT)} imports {bad}"
    for folder in ("court", "agents", "api", "engine", "scenarios"):
        for p in sources(folder, tests=True):
            assert not any(m == "play" or m.startswith("play.") for m in imports(p)), str(p.relative_to(ROOT))
    for p in sources("play"):                                  # adapters are chosen by each layer's own wiring
        assert not any(m.startswith(("agents.adapters", "court.adapters")) for m in imports(p)), p.name


def test_the_voice_and_ear_prompts_hold_no_game_rule():
    prompts = [ROOT / "agents" / "prompts" / f for f in ("voice.txt", "ear.txt")]
    assert all(p.exists() for p in prompts)
    assert rule_vocabulary(prompts + sources("agents/domain")) == []
