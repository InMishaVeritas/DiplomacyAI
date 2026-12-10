"""Order syntax. Turns text into a structured order and back into one canonical text.

Pure syntax: says nothing about whether a province exists or a move is possible.
"""
import re
from dataclasses import dataclass

_LOC = r"[A-Z]{3}(?:/(?:NC|SC|EC|WC))?"
_UNIT = rf"[AF] {_LOC}"

_PATTERNS = [
    ("H", re.compile(rf"^(?P<unit>{_UNIT}) (?:H|HOLD)$")),
    ("-", re.compile(rf"^(?P<unit>{_UNIT}) - (?P<dest>{_LOC})(?P<via> VIA)?$")),
    ("S", re.compile(rf"^(?P<unit>{_UNIT}) S (?P<target>{_UNIT})(?: - (?P<dest>{_LOC})| H)?$")),
    ("C", re.compile(rf"^(?P<unit>{_UNIT}) C (?P<target>{_UNIT}) - (?P<dest>{_LOC})$")),
    ("R", re.compile(rf"^(?P<unit>{_UNIT}) R (?P<dest>{_LOC})$")),
    ("B", re.compile(rf"^(?P<unit>{_UNIT}) B$")),
    ("D", re.compile(rf"^(?P<unit>{_UNIT}) D$")),
]


class OrderSyntaxError(ValueError):
    """The text is not an order in standard notation."""


@dataclass(frozen=True)
class Order:
    unit: str = ""                   # "A ROM", "F STP/SC"; empty for WAIVE
    verb: str = "WAIVE"              # H - S C R B D WAIVE
    dest: str | None = None          # move, retreat, supported or convoyed destination
    target_unit: str | None = None   # supported or convoyed unit
    via_convoy: bool = False

    @property
    def unit_type(self) -> str:
        return self.unit[0]

    @property
    def location(self) -> str:
        return self.unit[2:]

    @property
    def province(self) -> str:
        return self.location[:3]

    @property
    def text(self) -> str:
        if self.verb == "WAIVE":
            return "WAIVE"
        if self.verb in ("H", "B", "D"):
            return f"{self.unit} {self.verb}"
        if self.verb == "-":
            return f"{self.unit} - {self.dest}" + (" VIA" if self.via_convoy else "")
        if self.verb == "R":
            return f"{self.unit} R {self.dest}"
        tail = f" - {self.dest}" if self.dest else ""
        return f"{self.unit} {self.verb} {self.target_unit}{tail}"


def _canonical_spacing(text: str) -> str:
    t = text.upper().strip().replace("->", "-")
    t = re.sub(r"\s*-\s*", " - ", t)
    return re.sub(r"\s+", " ", t)


def parse_order(text: str) -> Order:
    t = _canonical_spacing(text)
    if t == "WAIVE":
        return Order()
    for verb, pattern in _PATTERNS:
        m = pattern.match(t)
        if m:
            g = m.groupdict()
            return Order(unit=g["unit"], verb=verb, dest=g.get("dest"),
                         target_unit=g.get("target"), via_convoy=bool(g.get("via")))
    raise OrderSyntaxError(f"Not an order in standard notation: {text!r}")
