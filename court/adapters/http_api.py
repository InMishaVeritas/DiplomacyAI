"""The court's GameApi over the public /v1 API. The client's timeout must exceed the long-poll wait."""
import httpx

from court.ports import ApiError


class HttpGameApi:
    def __init__(self, http: httpx.Client, game_id: str, key: str):
        self.http, self.game_id = http, game_id
        self.headers = {"Authorization": f"Bearer {key}"}

    def _call(self, method: str, path: str, ok=(200, 201, 204), **kw):
        r = self.http.request(method, f"/v1{path}", headers=self.headers, **kw)
        if r.status_code not in ok:
            try:
                body = r.json()
            except ValueError:
                body = {"detail": r.text[:300]}
            raise ApiError(r.status_code, body)
        return r

    def _game(self, method: str, path: str, **kw):
        return self._call(method, f"/games/{self.game_id}{path}", **kw)

    def game(self):
        return self._game("GET", "").json()

    def view(self):
        return self._game("GET", "/view").json()

    def legal(self):
        return self._game("GET", "/orders/legal").json()

    def submit(self, orders, phase=None):
        r = self._game("PUT", "/orders", ok=(200, 422), json={"orders": orders} | ({"phase": phase} if phase else {}))
        return r.status_code == 200, r.json()

    def ready(self, stage, round, phase=None):
        self._game("POST", "/ready", json={"stage": stage} | ({"round": round} if round else {}) | ({"phase": phase} if phase else {}))

    def send(self, to, text, content=None, reply_to=None):
        body = {"to": to, "text": text} | ({"content": content} if content else {}) | ({"reply_to": reply_to} if reply_to else {})
        return self._game("POST", "/messages", json=body).json()

    def messages(self):
        return self._game("GET", "/messages").json()

    def commitments(self, phase=None):
        return self._game("GET", "/commitments", params={"phase": phase} if phase else {}).json()

    def acts(self, after=None):
        return self._game("GET", "/acts", params={"after": after} if after else {}).json()

    def map(self, map_id):
        return self._call("GET", f"/maps/{map_id}").json()

    def write_note(self, kind, text):
        return self._game("POST", "/notes", json={"kind": kind, "text": text}).json()

    def events(self, after, wait):
        return self._game("GET", "/events", params={"wait": wait} | ({"after": after} if after else {})).json()
