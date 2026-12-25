"""One thing worth fixing, at one time in the video."""
from __future__ import annotations

from dataclasses import dataclass

ERROR = "error"  # almost always a mistake: makes the command exit with 1
LOOK = "look"    # often a mistake, sometimes wanted: a person decides


@dataclass
class Finding:
    kind: str
    level: str
    start: float
    end: float
    text: str
    frames: tuple[int, int] | None = None

    def as_dict(self) -> dict:
        return {"kind": self.kind, "level": self.level, "start": round(self.start, 3), "end": round(self.end, 3), "text": self.text}


def count(n: int, what: str) -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"


def clock(t: float) -> str:
    t = round(max(t, 0.0), 2)
    h, m, s = int(t // 3600), int(t // 60) % 60, t % 60
    return f"{h}:{m:02d}:{s:05.2f}" if h else f"{m}:{s:05.2f}"
