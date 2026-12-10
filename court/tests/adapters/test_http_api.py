"""The court's API client: writes name the phase they were planned for, so a stale plan is refused, not applied."""
import json

import httpx
import pytest

from court.adapters.http_api import HttpGameApi
from court.ports import ApiError


def client(status=200, body=None):
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        return httpx.Response(status, json=body or {}) if status != 204 else httpx.Response(204)

    return HttpGameApi(httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test"), "g1", "key"), seen


def test_orders_and_ready_carry_the_phase_they_were_planned_for():
    api, seen = client(204)
    api.ready("orders", None, phase="S1901M")
    api, seen2 = client(200, {"valid": True})
    api.submit(["A ROM H"], phase="S1901M")
    assert seen[0] == ("POST", "/v1/games/g1/ready", {"stage": "orders", "phase": "S1901M"})
    assert seen2[0] == ("PUT", "/v1/games/g1/orders", {"orders": ["A ROM H"], "phase": "S1901M"})


def test_a_stale_write_is_an_api_error_409():
    api, _ = client(409, {"code": "WRONG_STAGE"})
    with pytest.raises(ApiError) as e:
        api.submit(["A ROM H"], phase="S1901M")
    assert e.value.status == 409
