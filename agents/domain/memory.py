"""A seat's diary: entries in order, the oldest folded into a summary when it grows too long."""
from dataclasses import asdict, dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Entry:
    phase: str
    kind: str
    text: str


@dataclass
class Diary:
    summary: str = ""
    entries: list[Entry] = field(default_factory=list)

    def add(self, phase: str, kind: str, text: str) -> Entry:
        entry = Entry(phase, kind, text.strip())
        self.entries.append(entry)
        return entry

    def needs_compaction(self, limit: int) -> bool:
        return len(self.entries) > limit

    def compact(self, keep_last: int, summarize: Callable[[str, list[Entry]], str]) -> None:
        cut = max(len(self.entries) - keep_last, 0)
        if cut == 0:
            return
        self.summary = summarize(self.summary, self.entries[:cut]).strip()
        self.entries = self.entries[cut:]

    def render(self) -> str:
        lines = [f"Summary of earlier events: {self.summary}"] if self.summary else []
        lines += [f"[{e.phase} {e.kind}] {e.text}" for e in self.entries]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "entries": [asdict(e) for e in self.entries]}

    @staticmethod
    def from_dict(d: dict) -> "Diary":
        return Diary(summary=d.get("summary", ""), entries=[Entry(**e) for e in d.get("entries", [])])
