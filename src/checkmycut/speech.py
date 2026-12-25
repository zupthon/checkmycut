"""Speech checks (optional, English): words said twice, and words that are on no caption.

Whisper-style models write what a person MEANT to say: they quietly drop a stutter or a second take, so a doubled line never
shows up in the transcript. A CTC model writes the letters it hears, one by one, and cannot tidy up. That is what is used here."""
from __future__ import annotations

import difflib
import re
from functools import lru_cache

import numpy as np

from .captions import Caption
from .finding import ERROR, LOOK, Finding
from .media import RATE

MODEL = "facebook/wav2vec2-large-960h-lv60-self"
# said twice on purpose all the time
NORMAL = {"really", "very", "so", "no", "yeah", "yes", "bye", "ha", "go", "far", "okay", "ok", "that", "had", "is", "well"}
FILLERS = {"uh", "um", "er", "ah", "like", "so", "and", "i", "mean"}

Word = tuple[str, float]


class SpeechMissing(RuntimeError):
    pass


def clean(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower())


@lru_cache(maxsize=1)
def _load(device: str | None):
    """Loaded once, also when many videos are checked."""
    try:
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        from transformers.utils import logging
    except ImportError as e:
        raise SpeechMissing('the speech checks need two more packages: pip install "checkmycut[speech]"') from e
    logging.set_verbosity_error()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    return torch, Wav2Vec2Processor.from_pretrained(MODEL), Wav2Vec2ForCTC.from_pretrained(MODEL).to(device).eval(), device


def hear(x: np.ndarray, device: str | None = None) -> list[Word]:
    """[(word, second)] as the model hears them. x = mono samples at RATE."""
    torch, proc, model, device = _load(device)
    letters = {v: k for k, v in proc.tokenizer.get_vocab().items()}
    blank, space = proc.tokenizer.pad_token_id, proc.tokenizer.word_delimiter_token_id
    words: list[Word] = []
    part, lap = 20, 2  # 20 s at a time, with 2 s on both sides so no word is cut in half
    for c in range(0, int(np.ceil(len(x) / RATE)), part):
        a, b = max(0, (c - lap) * RATE), min(len(x), (c + part + lap) * RATE)
        seg = x[a:b]
        if len(seg) < RATE // 2 or np.abs(seg).max() < 1e-4:
            continue
        t = torch.tensor((seg - seg.mean()) / (seg.std() + 1e-7), dtype=torch.float32)[None].to(device)
        with torch.no_grad():
            ids = model(t).logits[0].argmax(-1).cpu().tolist()
        step, word, start, prev = len(seg) / RATE / max(1, len(ids)), "", 0, -1
        for i, k in enumerate(ids + [space]):
            if k != prev and k != blank:
                if k == space:
                    at = a / RATE + start * step
                    if word and c <= at < c + part:
                        words.append((word.lower(), at))
                    word = ""
                else:
                    if not word:
                        start = i
                    word += letters[k]
            prev = k
    return words


def _same(a: list[str], b: list[str]) -> bool:
    """The same run of words. From 3 words on, one may be misheard: "plant the seeds" / "plent the seeds", but not "leave in a" / "hotel in a"."""
    if a == b:
        return True
    odd = [(p, q) for p, q in zip(a, b) if p != q]
    return len(a) >= 3 and a[-1] == b[-1] and len(odd) == 1 and difflib.SequenceMatcher(None, *odd[0]).ratio() >= 0.5


def repeats(words: list[Word], allow: list[str] | None = None) -> list[Finding]:
    """A run of 1-8 words said again straight away: a stutter, or two takes of one line."""
    w = [(clean(a), t) for a, t in words if clean(a)]
    text, used, out = [a for a, _ in w], set(), []
    for phrase in ([clean(t) for t in a.split()] for a in allow or []):
        for i in range(len(text) - len(phrase) + 1):
            if phrase and text[i:i + len(phrase)] == phrase:
                used.update(range(i, i + len(phrase)))
    for n in range(8, 0, -1):
        for i in range(len(text) - 2 * n + 1):
            if i in used:
                continue
            for gap in range(3 if n >= 3 else 2 if n == 2 else 1):
                j = i + n + gap
                if j + n > len(text) or w[j][1] - w[i][1] > 4 or not _same(text[i:i + n], text[j:j + n]):
                    continue
                if n == 1 and text[i] in NORMAL:
                    break
                run = " ".join(text[i:j + n])
                used.update(range(i, j + n))
                # other words in between ("no agent, no manager") can be normal speech, and so can one doubled word
                sure = n > 1 and all(q in FILLERS for q in text[i + n:j])
                out.append(Finding("REPEAT", ERROR if sure else LOOK, w[i][1], w[j + n - 1][1] + 0.3, f'"{run}"'))
                break
    return sorted(out, key=lambda f: f.start)


def uncaptioned(words: list[Word], caps: list[Caption]) -> list[Finding]:
    """Words that can be heard and are on no caption. Compared letter by letter, so spelling hardly matters."""
    a = "".join(clean(c.text).replace("'", "") for c in caps)
    b, times = "", []
    for w, t in words:
        k = clean(w).replace("'", "")
        b += k
        times += [t] * len(k)
    merged: list[list] = []
    for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        same = tag == "equal" and a1 - a0 >= 3  # one or two equal letters inside a difference are chance
        if merged and not same and not merged[-1][0]:
            merged[-1][2], merged[-1][4] = a1, b1
        else:
            merged.append([same, a0, a1, b0, b1])
    out = []
    for same, a0, a1, b0, b1 in merged:
        # "500" on the caption is "five hundred" in the sound
        if same or (b1 - b0) - (a1 - a0) < 6 or re.search(r"\d", a[max(0, a0 - 3):a1 + 3]):
            continue
        t0, t1 = times[b0], times[b1 - 1]
        said = " ".join(w for w, t in words if t0 <= t <= t1)
        out.append(Finding("NO CAPTION", LOOK, t0, t1 + 0.3, f'heard "{said[:80]}", but it is on no caption'))
    return out
