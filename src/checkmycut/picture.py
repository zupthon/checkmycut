"""Picture checks. They read every frame, because a one-frame mistake falls between samples."""
from __future__ import annotations

import numpy as np

from .finding import ERROR, LOOK, Finding, count

BLACK = 24.0  # no spot brighter than this (0-255) = a black frame. A dark design or a night shot is not one


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[(first, last + 1)] of every stretch of True."""
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def hard_changes(change: np.ndarray) -> list[int]:
    """Frames where the picture is suddenly another one. A cut is a lone spike; fades and movement are not."""
    out = []
    for k in np.flatnonzero(change > 5.0):
        near = np.r_[change[max(1, k - 3):k], change[k + 1:k + 4]]
        if change[k] > 2.5 * (near.max() if len(near) else 0.0) + 1.5:
            out.append(int(k))
    return out


def _stray(change: np.ndarray, gap: int) -> list[tuple[int, int]]:
    """Pairs of sudden changes at most `gap` frames apart. Two spikes this close hide each other from
    hard_changes(), so each is compared with the frames OUTSIDE the pair."""
    out: list[tuple[int, int]] = []
    big = np.flatnonzero(change > 5.0)
    for i, x in enumerate(big):
        for y in big[i + 1:]:
            if y - x > gap:
                break
            inside = change[x + 1:y]
            outside = np.r_[change[max(1, x - 4):x], change[y + 1:y + 5]]
            rest = max(inside.max() if len(inside) else 0.0, outside.max() if len(outside) else 0.0)
            if min(change[x], change[y]) > 2.5 * rest + 1.5:
                out.append((int(x), int(y)))
                break
    return out


def _steady(changes: list[int], x: int) -> bool:
    """Four or more evenly spaced changes in a row = low frame rate footage or a montage on the beat, not a mistake."""
    if x not in changes:
        return False
    i, g = changes.index(x), np.diff(changes)
    return any(len(w) == 4 and int(w.max() - w.min()) <= 1 for w in (g[s:s + 4] for s in range(max(0, i - 3), i + 1)))


def check(change: np.ndarray, light: np.ndarray, across: dict[tuple[int, int], float], fps: float, flash_gap: int = 6, freeze: float = 1.0) -> list[Finding]:
    n, out = len(light), []
    black = light < BLACK

    for a, b in runs(black):
        # straight from a lit picture into black and out again = a hole in the timeline. A fade is made on purpose
        hole = 0 < a and b < n and min(light[a - 1], light[b]) >= 100
        where = "at the start" if a == 0 else "at the end" if b == n else "in the middle"
        out.append(Finding("BLACK", ERROR if hole else LOOK, a / fps, b / fps, f"{count(b - a, 'black frame')} {where}", frames=(a, b)))

    pairs = _stray(change, flash_gap)
    changes = sorted({*hard_changes(change), *(f for pair in pairs for f in pair)})
    for x, y in pairs:
        if black[x:y].any() or _steady(changes, x):
            continue  # already reported as BLACK, or a steady rhythm
        if across.get((x, y), 0.0) > 0.9 * (change[x] + change[y]):
            continue  # halfway from one picture to the next (a fast wipe or slide), not a stranger in between
        # one big and one small change: the right shot in the wrong framing for a moment, or the end of a quick wipe
        sure = min(change[x], change[y]) >= 0.5 * max(change[x], change[y])
        out.append(Finding("FLASH", ERROR if sure else LOOK, x / fps, y / fps, f"a picture that stays for only {count(y - x, 'frame')}"
                           + ("" if sure else ", then jumps a little"), frames=(x, y)))

    still = change < 0.02
    still[0] = False
    for a, b in runs(still & ~black):
        if (b - a + 1) / fps >= freeze:
            out.append(Finding("FREEZE", LOOK, (a - 1) / fps, b / fps,
                               f"the picture stands still for {(b - a + 1) / fps:.2f} s", frames=(a - 1, b)))
    return out
