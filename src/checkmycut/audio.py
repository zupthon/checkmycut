"""Sound checks that need no speech model."""
from __future__ import annotations

import numpy as np

from .finding import ERROR, LOOK, Finding
from .media import RATE
from .picture import runs

STEP = RATE // 100  # 10 ms


def levels(x: np.ndarray, step: int = STEP) -> np.ndarray:
    """Level in dB for every step (10 ms)."""
    n = len(x) // step
    return 20 * np.log10(np.sqrt((x[: n * step].reshape(n, step) ** 2).mean(1)) + 1e-9)


def cut_words(x: np.ndarray) -> list[float]:
    """Seconds where a loud sound stops dead and quiet follows. A voice needs longer than this to fade, also after a
    hard "t" or "k", so a fall of 26 dB in 10 ms is an edit in the middle of a word. x = mono samples at RATE."""
    db = levels(x, RATE // 200)  # 5 ms
    if len(db) < 40:
        return []
    loud, view = float(np.percentile(db, 95)), np.lib.stride_tricks.sliding_window_view
    k = np.arange(3, len(db) - 16)
    # the last 20 ms together: a deep voice pulses slower than one 5 ms step
    before = 10 * np.log10(view(10 ** (db / 10), 4).mean(1)[k - 3])
    last = view(db, 2).max(1)[k - 1]
    after = view(db, 12).max(1)[k + 2]  # 60 ms of quiet
    out: list[float] = []
    for i in k[(before > loud - 14) & (last > before - 6) & (after < before - 26) & (after < loud - 24)] / 200:
        if not out or i - out[-1] > 0.06:
            out.append(float(i))
    return out


def check(x: np.ndarray, pause: float = 0.7, video_length: float = 0.0) -> list[Finding]:
    """x = samples (n, channels) at RATE."""
    out: list[Finding] = []
    length = len(x) / RATE
    if length < 0.1:
        return [Finding("SILENT", ERROR, 0, video_length, "the sound track is empty")]
    db = levels(x.mean(1))
    loud = float(np.percentile(db, 95))
    if loud < -60:
        return [Finding("SILENT", ERROR, 0, length, "the sound track is there, but nothing can be heard")]

    # one ear only: a microphone recorded on the left channel, or a lost channel in the export
    if x.shape[1] == 2:
        left, right = (float(np.percentile(levels(x[:, c]), 95)) for c in (0, 1))
        if min(left, right) < max(left, right) - 30:
            out.append(Finding("ONE EAR", ERROR, 0, length, f"sound only on the {'left' if left > right else 'right'} side"))

    # quiet = far under the loud parts of this same file, so a soft recording is not one long pause
    quiet = db < max(loud - 32, -60)
    for a, b in runs(quiet):
        if a == 0 or b >= len(db) - 1:
            continue
        if (b - a) / 100 >= pause:
            out.append(Finding("PAUSE", LOOK, a / 100, b / 100, f"{(b - a) / 100:.2f} s of silence"))

    # chopped in the middle of a word, with quiet behind it
    for t in cut_words(x.mean(1)):
        if t < length - 0.08:
            out.append(Finding("CUT WORD", LOOK, t, t + 0.1, "the sound stops dead, like a word that is cut off"))

    # the file stops while something still sounds: the last word or the music is chopped off
    tail = db[-4:]
    if len(tail) and tail.min() > loud - 14:
        out.append(Finding("CUT END", LOOK, length - 0.04, length, "the sound is still loud on the very last frame"))

    if video_length and video_length - length > 0.5:
        out.append(Finding("SHORT SOUND", LOOK, length, video_length, f"the sound stops {video_length - length:.2f} s before the picture"))
    return out


def check_loudness(measured: tuple[float, float] | None, length: float) -> list[Finding]:
    if not measured:
        return []
    lufs, peak = measured
    if peak > 0:
        return [Finding("TOO LOUD", LOOK, 0, length, f"true peak {peak:+.1f} dBTP: the sound can crackle (loudness {lufs:.1f} LUFS)")]
    return []
