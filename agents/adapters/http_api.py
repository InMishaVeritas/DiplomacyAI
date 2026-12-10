"""The GameApi port over the public /v1 API, with one seat's key.

The client's timeout must exceed the long-poll wait (see agents/wiring.py)."""
import httpx

from agents.domain.errors import ApiError


class HttpGameApi:
    def __init__(self, http: httpx.Client, game_id: str, key: str):
        self.http, self.game_id = http, game_id
        self.headers = {"Authorization": f"Bearer {key}"}

    def _call(self, method: str, path: str, ok=(200, 201, 204), **kw):
        r = self.http.request(method, f"/v1/games/{self.game_id}{path}", headers=self.headers, **kw)
        if r.status_code not in ok:
            try:
                body = r.json()
            except ValueError:
                body = {"detail": r.text[:300]}
            raise ApiError(r.status_code, body)
        return r

    def game(self):
        return self._call("GET", "").json()

    def view(self):
        return self._call("GET", "/view").json()

    def legal(self):
        return self._call("GET", "/orders/legal").json()

    def check(self, orders):
        return self._call("POST", "/orders/check", json={"orders": orders}).json()

    def submit(self, orders):
        r = self._call("PUT", "/orders", ok=(200, 422), json={"orders": orders})
        return r.status_code == 200, r.json()

    def orders(self):
        return self._call("GET", "/orders").json()

    def ready(self, stage, round):
        self._call("POST", "/ready", json={"stage": stage} | ({"round": round} if round else {}))

    def send_message(self, to, text):
        return self._call("POST", "/messages", json={"to": to, "text": text}).json()

    def messages(self, after=None, with_seat=None):
        params = {k: v for k, v in {"after": after, "with": with_seat}.items() if v}
        return self._call("GET", "/messages", params=params).json()

    def result(self, phase):
        return self._call("GET", f"/phases/{phase}/result").json()

    def write_note(self, kind, text):
        return self._call("POST", "/notes", json={"kind": kind, "text": text}).json()

    def events(self, after, wait):
        params = {"wait": wait} | ({"after": after} if after else {})
        return self._call("GET", "/events", params=params).json()
