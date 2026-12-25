"""Checks on an .srt or .vtt caption file."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .finding import ERROR, LOOK, Finding, count

_TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
_CUE = re.compile(_TIME + r"\s*-->\s*" + _TIME)
# a line that ends with "... done. The": one lonely word after the comma or full stop
_LONELY = re.compile(r"[,.;:!?…][\"”’')]*\s+(\S+)$")


@dataclass
class Caption:
    start: float
    end: float
    lines: list[str]

    @property
    def text(self) -> str:
        return " ".join(self.lines)


def _seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def read(path: str) -> list[Caption]:
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    out = []
    for block in re.split(r"\n[ \t]*\n", text):
        lines = block.strip("\n").split("\n")
        for i, line in enumerate(lines):
            m = _CUE.search(line)
            if m:
                g = m.groups()
                words = [re.sub(r"<[^>]+>|\{\\[^}]*\}", "", v).strip() for v in lines[i + 1:]]
                out.append(Caption(_seconds(*g[:4]), _seconds(*g[4:]), [w for w in words if w]))
                break
    if not out:
        raise ValueError(f"no captions found in {path} (is it an .srt or .vtt file?)")
    return sorted(out, key=lambda c: c.start)


def check(caps: list[Caption], fps: float = 30.0, blink: float = 0.25, video_length: float = 0.0) -> list[Finding]:
    out, frame = [], 1 / (fps or 30.0)
    for c in caps:
        if not c.text:
            out.append(Finding("EMPTY CAPTION", LOOK, c.start, c.end, "a caption without words"))
        if c.end - c.start < 2.5 * frame:
            out.append(Finding("SHORT CAPTION", ERROR, c.start, c.end, f'"{c.text}" is on screen for under 3 frames'))
        for line in c.lines[:-1]:
            m = _LONELY.search(line)
            if m:
                out.append(Finding("LINE BREAK", LOOK, c.start, c.end, f'"{m[1]}" stands alone after the punctuation: move it to the next line'))
        if video_length and c.end > video_length + 0.1:
            out.append(Finding("LATE CAPTION", LOOK, c.start, c.end, f'"{c.text[:40]}" runs past the end of the video'))
    for a, b in zip(caps, caps[1:]):
        gap = b.start - a.end
        if gap < -0.5 * frame:
            out.append(Finding("OVERLAP", ERROR, b.start, a.end, f'"{a.text[:30]}" and "{b.text[:30]}" are on screen together'))
        elif 0.5 * frame < gap < blink:
            out.append(Finding("BLINK", LOOK, a.end, b.start, f"captions vanish for {count(max(1, round(gap / frame)), 'frame')} and come back"))
    return out
