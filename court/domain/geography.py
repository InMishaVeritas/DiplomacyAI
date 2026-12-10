"""The map as data (from the API's map description): adjacency and distances. No rule of play."""
from collections import deque


class Geography:
    def __init__(self, map_data: dict):
        self.provinces = {p["id"]: p for p in map_data["provinces"]}
        self.centres = {p for p, d in self.provinces.items() if d["supply_centre"]}
        self.homes = {p["power"]: sorted(p["home_centres"]) for p in map_data["powers"]}
        self._adj = {("A", p): set(d["army_adjacent"]) for p, d in self.provinces.items()}
        self._adj |= {("F", p): {a[:3] for a in d["fleet_adjacent"]} for p, d in self.provinces.items()}
        self._dist: dict[tuple, dict[str, int]] = {}

    def neighbours(self, unit: str) -> set[str]:
        return self._adj[(unit[0], unit[2:5])]

    def distance(self, unit: str, province: str) -> int | None:
        key = (unit[0], unit[2:5])
        if key not in self._dist:
            seen, todo = {key[1]: 0}, deque([key[1]])
            while todo:
                here = todo.popleft()
                for nxt in self._adj[(key[0], here)]:
                    if nxt not in seen:
                        seen[nxt] = seen[here] + 1
                        todo.append(nxt)
            self._dist[key] = seen
        return self._dist[key].get(province[:3])
