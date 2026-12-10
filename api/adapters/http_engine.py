"""The EngineClient port over the engine's internal HTTP interface (/internal/v1)."""
import httpx

from api.ports import EngineNotFound, EngineRefused, EngineUnavailable

P = "/internal/v1"


class HttpEngineClient:
    def __init__(self, client: httpx.Client):
        self._http = client

    def _call(self, method: str, path: str, json=None, ok=(200, 201)) -> httpx.Response:
        try:
            r = self._http.request(method, P + path, json=json)
        except httpx.HTTPError as e:
            raise EngineUnavailable(f"Engine unreachable: {e}") from e
        if r.status_code == 404:
            raise EngineNotFound(r.json().get("detail", path))
        if r.status_code == 400:
            raise EngineRefused(r.json().get("detail", "refused"))
        if r.status_code not in ok:
            raise EngineUnavailable(f"Engine answered {r.status_code} to {method} {path}")
        return r

    def create_game(self, map_name, seats, public_briefing):
        return self._call("POST", "/games", {"map": map_name, "seats": seats, "public_briefing": public_briefing}).json()["game_id"]

    def status(self, game_id):
        return self._call("GET", f"/games/{game_id}/status").json()

    def view(self, game_id, seat):
        return self._call("GET", f"/games/{game_id}/seats/{seat}/view").json()

    def legal(self, game_id, seat):
        return self._call("GET", f"/games/{game_id}/seats/{seat}/legal").json()

    def check(self, game_id, seat, orders):
        return self._call("POST", f"/games/{game_id}/seats/{seat}/check", {"orders": orders}).json()

    def submit(self, game_id, seat, orders):
        r = self._call("PUT", f"/games/{game_id}/seats/{seat}/orders", {"orders": orders}, ok=(200, 422))
        return r.status_code == 200, r.json()

    def submitted(self, game_id, seat):
        return self._call("GET", f"/games/{game_id}/seats/{seat}/orders").json()["orders"]

    def adjudicate(self, game_id):
        return self._call("POST", f"/games/{game_id}/adjudicate").json()

    def acts(self, game_id):
        return self._call("GET", f"/games/{game_id}/acts").json()

    def ambition(self, game_id, seat):
        return self._call("GET", f"/games/{game_id}/seats/{seat}/ambition").json()

    def fork(self, game_id, phase):
        return self._call("POST", f"/games/{game_id}/fork", {"phase": phase}).json()["game_id"]

    def phases(self, game_id):
        return self._call("GET", f"/games/{game_id}/phases").json()

    def describe_map(self, map_name):
        return self._call("GET", f"/maps/{map_name}").json()

    def map_image(self, map_name):
        return self._call("GET", f"/maps/{map_name}/image").json()

    def judge(self, game_id, phase, commitments):
        return self._call("POST", f"/games/{game_id}/judge", {"phase": phase, "commitments": commitments}).json()["verdicts"]

    def simulate(self, game_id, orders):
        r = self._call("POST", f"/games/{game_id}/simulate", {"orders": orders}, ok=(200, 422))
        return r.status_code == 200, r.json()
