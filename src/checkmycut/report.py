"""The HTML report: one file, pictures inside, opens anywhere."""
from __future__ import annotations

import base64
import html
import tempfile
from pathlib import Path

from .finding import ERROR, Finding, clock
from .media import strip

CSS = """body{margin:0 auto;max-width:980px;padding:32px 20px;font:16px/1.5 system-ui,sans-serif;background:#fff;color:#1b1b1b}
h1{font-size:22px;margin:0;overflow-wrap:anywhere}.sum{color:#666;margin:4px 0 24px}.f{border-top:1px solid #ddd;padding:14px 0}
.t{font-variant-numeric:tabular-nums;font-weight:600;display:inline-block;min-width:84px}.k{font-weight:600;margin-right:8px}
.error .k{color:#c02626}.look .k{color:#8a5a00}img{display:block;max-width:100%;margin-top:10px;border-radius:4px}
@media(prefers-color-scheme:dark){body{background:#161616;color:#eee}.sum{color:#aaa}.f{border-color:#333}.error .k{color:#ff7b7b}.look .k{color:#e8b04a}}"""


def frames_for(f: Finding, total: int) -> list[int]:
    a, b = f.frames or (0, 0)
    if f.kind == "FLASH":
        pick = list(range(a - 1, b + 1))
    else:
        pick = [a - 1, a, (a + b) // 2, b - 1, b]
    return sorted({p for p in pick if 0 <= p < total})


def write(video: str, findings: list[Finding], out: str, total_frames: int, limit: int = 40) -> None:
    rows, drawn = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for f in findings:
            picture = ""
            if f.frames and drawn < limit:
                path = Path(tmp) / f"{drawn}.jpg"
                strip(video, frames_for(f, total_frames), str(path))
                drawn += 1
                if path.exists():
                    data = base64.b64encode(path.read_bytes()).decode()
                    picture = f'<img alt="the frames around {clock(f.start)}" src="data:image/jpeg;base64,{data}">'
            rows.append(f'<div class="f {f.level}"><span class="t">{clock(f.start)}</span><span class="k">{html.escape(f.kind)}</span>'
                        f"{html.escape(f.text)}{picture}</div>")
    errors = sum(f.level == ERROR for f in findings)
    summary = f"{errors} to fix, {len(findings) - errors} to look at" if findings else "Nothing found."
    name = html.escape(Path(video).name)
    Path(out).write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                         f"<title>checkmycut: {name}</title><style>{CSS}</style><h1>{name}</h1><p class=\"sum\">{summary}</p>{''.join(rows)}</html>",
                         encoding="utf-8")
