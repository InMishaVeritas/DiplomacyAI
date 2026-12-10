"""A test client that checks every response against docs/api/openapi.yaml (status declared, body valid)."""
import re
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

SPEC_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.yaml"
SPEC = yaml.safe_load(SPEC_PATH.read_text())
_URI = "urn:openapi"
_REGISTRY = Registry().with_resource(_URI, Resource.from_contents(SPEC, default_specification=DRAFT202012))
_ROUTES = [(re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", path) + "$"), path) for path in SPEC["paths"]]


GENERAL_ERRORS = {400, 401, 403, 404, 409, 502}   # allowed on any operation, as a Problem (see info.description)


class ContractViolation(AssertionError):
    pass


def _pointer(*parts) -> str:
    return "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def operation_for(method: str, url_path: str):
    path = url_path.split("?")[0].removeprefix("/v1")
    for regex, template in _ROUTES:
        if regex.match(path) and method.lower() in SPEC["paths"][template]:
            return template, SPEC["paths"][template][method.lower()]
    raise ContractViolation(f"{method} {path} is not in the contract")


def check_response(method: str, url_path: str, status: int, body, content_type: str) -> None:
    template, op = operation_for(method, url_path)
    responses = op["responses"]
    if str(status) not in responses and status in GENERAL_ERRORS:
        responses = responses | {str(status): {"$ref": "#/components/responses/Problem"}}
    if str(status) not in responses:
        raise ContractViolation(f"{method} {template} answered {status}, not declared ({sorted(responses)})")
    declared = responses[str(status)]
    if "$ref" in declared:
        name = declared["$ref"].split("/")[-1]
        declared = SPEC["components"]["responses"][name]
        pointer = _pointer("components", "responses", name)
    else:
        pointer = _pointer("paths", template, method.lower(), "responses", str(status))
    content = declared.get("content")
    if not content:
        return
    media = next(iter(content))
    if media.endswith("json") and "json" not in content_type:
        raise ContractViolation(f"{method} {template}: expected {media}, got {content_type}")
    if "schema" not in content[media] or not media.endswith("json"):
        return
    schema = {"$ref": f"{_URI}#/{pointer}/content/{_pointer(media)}/schema"}
    errors = sorted(Draft202012Validator(schema, registry=_REGISTRY).iter_errors(body), key=str)
    if errors:
        raise ContractViolation(f"{method} {template} {status}: " + "; ".join(f"{list(e.path)}: {e.message}" for e in errors[:5]))


class ContractClient:
    """Wraps a TestClient; every call is checked against the contract."""

    def __init__(self, client, key: str | None = None):
        self._client = client
        self.key = key

    def as_(self, key: str) -> "ContractClient":
        return ContractClient(self._client, key)

    def request(self, method: str, path: str, **kw):
        headers = kw.pop("headers", {}) | ({"Authorization": f"Bearer {self.key}"} if self.key else {})
        r = self._client.request(method, f"/v1{path}", headers=headers, **kw)
        ctype = r.headers.get("content-type", "")
        body = r.json() if "json" in ctype and r.content else None
        check_response(method, f"/v1{path}", r.status_code, body, ctype)
        return r

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def put(self, path, **kw):
        return self.request("PUT", path, **kw)
