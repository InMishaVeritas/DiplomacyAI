"""The separation rules, enforced. A failing test here means logic leaked across a boundary."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STDLIB = set(sys.stdlib_module_names)


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def sources(folder: str, *, tests: bool = False):
    for p in sorted((ROOT / folder).rglob("*.py")):
        if tests or "tests" not in p.parts:
            yield p


def test_only_the_adapters_import_the_adjudicator_package():
    offenders = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*.py")
                 if ".venv" not in p.parts and "harness" not in p.parts and "engine/adapters" not in str(p)
                 and any(m == "diplomacy" or m.startswith("diplomacy.") for m in imports(p))]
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
    for folder in ("agents", "api", "analysis"):
        if (ROOT / folder).exists():
            for p in sources(folder, tests=True):
                assert not any(m == "engine" or m.startswith("engine.") for m in imports(p)), str(p.relative_to(ROOT))
