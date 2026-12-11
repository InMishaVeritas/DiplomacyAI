"""The human client (ADR-002 milestone 4): a static page that talks only to /v1, served by the API when asked."""
import re
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from api.wiring import make_api_app

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "client"


def _operations() -> set[tuple[str, str]]:
    spec = yaml.safe_load((ROOT / "docs/api/openapi.yaml").read_text())
    return {(m.upper(), re.sub(r"\{[^}]+\}", "{}", p)) for p, ops in spec["paths"].items() for m in ops if m != "parameters"}


def _calls() -> list[tuple[str, str]]:
    """Every api("METHOD", G("/path")) call in the client's scripts (G prefixes /games/{id}), with ${...} as {}."""
    found = []
    for js in sorted(CLIENT.glob("*.js")):
        text = js.read_text()
        assert 'const G = (path = "") => `/games/${S.gid}${path}`;' in text or js.name != "app.js"
        for method, path in re.findall(r'api\(\s*"(GET|POST|PUT|DELETE)"\s*,\s*G\(\s*(?:[`"]([^`"]*)[`"])?\s*\)', text):
            found.append((method, re.sub(r"\$\{[^}]+\}", "{}", "/games/{}" + path.split("?")[0])))
        for method, path in re.findall(r'api\(\s*"(GET|POST|PUT|DELETE)"\s*,\s*`(/maps/[^`]*)`', text):
            found.append((method, re.sub(r"\$\{[^}]+\}", "{}", path)))
        assert text.count('api("') == len(re.findall(r'api\(\s*"(?:GET|POST|PUT|DELETE)"\s*,\s*(?:G\(|`/maps/)', text)), "an unscanned call"
    return found


def test_the_client_calls_only_operations_of_the_contract():
    calls = _calls()
    assert len(calls) >= 10, calls                              # guard against a scan that finds nothing
    assert [c for c in calls if c not in _operations()] == []


def test_the_client_never_talks_to_the_engine():
    text = "\n".join(p.read_text() for p in CLIENT.glob("*.*"))
    assert text and "/internal/" not in text and "8401" not in text


def test_the_api_serves_the_client_only_when_asked(tmp_path):
    engine = TestClient(lambda *a: None)
    served = TestClient(make_api_app(engine, str(tmp_path / "a.db"), "k", tick_seconds=0, client_dir=CLIENT))
    page = served.get("/play/")
    assert page.status_code == 200 and "app.js" in page.text
    assert served.get("/play/app.js").status_code == 200
    plain = TestClient(make_api_app(engine, str(tmp_path / "b.db"), "k", tick_seconds=0))
    assert plain.get("/play/").status_code == 404


def test_the_browser_asks_again_for_the_client_files_so_an_old_page_never_lingers(tmp_path):
    served = TestClient(make_api_app(TestClient(lambda *a: None), str(tmp_path / "a.db"), "k", tick_seconds=0,
                                     client_dir=CLIENT))
    for path in ("/play/", "/play/app.js", "/play/style.css"):
        assert served.get(path).headers.get("cache-control") == "no-cache", path

