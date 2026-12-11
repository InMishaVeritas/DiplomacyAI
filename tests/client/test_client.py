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



# --- turn names in words, everywhere on the page -------------------------------------------------------------------

def _turn_code_pattern() -> re.Pattern:
    """The one pattern the client uses to find turn codes (S1901M...) in any text it shows."""
    m = re.search(r"const TURN_CODE = /(.+?)/g;", (CLIENT / "app.js").read_text())
    assert m, "app.js defines TURN_CODE"
    return re.compile(m[1])


def test_the_turn_code_pattern_finds_codes_and_nothing_else():
    found = _turn_code_pattern().findall("For S1901M and F1901R, then W1905A; not S1901, FS1901M, S1901MX or SPA.")
    assert found == ["S1901M", "F1901R", "W1905A"]


def test_every_text_the_page_shows_goes_through_in_words():
    app = (CLIENT / "app.js").read_text()
    assert "e.append(c instanceof Node ? c : inWords(String(c)))" in app      # letters, notes, results, events
    assert '$("status").textContent = inWords(text);' in app                    # the API's own messages
    raw = re.findall(r"\.textContent = (?!inWords\()[^;]*", app)
    assert all("season(" in line or "title(" in line or "builds" in line for line in raw), raw


def test_no_template_prints_a_phase_raw():
    for js in CLIENT.glob("*.js"):
        shown = "\n".join(line for line in js.read_text().splitlines() if "api(" not in line)   # URLs keep the code
        assert not re.findall(r"\$\{(?!season\()[\w.]*(?:phase|until|last_result)\}", shown), js.name
