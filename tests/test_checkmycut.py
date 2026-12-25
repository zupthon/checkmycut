"""Every mistake is planted in a small made-up video, so the right answer is known to the frame."""
import json
import subprocess

import numpy as np
import pytest

from checkmycut import audio, captions, speech
from checkmycut.cli import main, parse_ranges
from checkmycut.media import RATE

FPS, W, H = 30, 160, 90


def scene(seed, n, move=True):
    """n frames of one made-up scene: soft shapes that drift a little."""
    r = np.random.default_rng(seed)
    base = np.kron(r.integers(40, 220, (9, 16)), np.ones((10, 10))).astype(np.uint8)
    return [np.roll(base, i // 2 if move else 0, axis=1) for i in range(n)]


def tone(seconds, level=0.3):
    t = np.arange(int(seconds * 48000)) / 48000
    return (level * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def make(path, frames, sound=None):
    raw = path.with_suffix(".raw")
    raw.write_bytes(np.stack(frames).astype(np.uint8).tobytes())
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS), "-i", str(raw)]
    if sound is not None:
        sound = sound if sound.ndim == 2 else np.stack([sound, sound], 1)
        pcm = path.with_suffix(".pcm")
        pcm.write_bytes(sound.astype(np.float32).tobytes())
        cmd += ["-f", "f32le", "-ar", "48000", "-ac", "2", "-i", str(pcm), "-c:a", "pcm_s16le"]
    subprocess.run(cmd + ["-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(path)], check=True)
    return str(path)


def run(capsys, *args):
    code = main([*args, "--json"])
    return code, json.loads(capsys.readouterr().out)[0]["findings"]


def kinds(found):
    return [f["kind"] for f in found]


def test_clean_video_has_no_findings(tmp_path, capsys):
    s = tone(4)
    s[-9600:-4800] *= np.linspace(1, 0, 4800)[:, None] if s.ndim == 2 else np.linspace(1, 0, 4800)
    s[-4800:] = 0
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 60) + scene(2, 60), s))
    assert (code, found) == (0, [])


@pytest.mark.parametrize("n", [1, 2, 5])
def test_stray_frames_are_found_on_the_exact_frame(tmp_path, capsys, n):
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 40) + scene(9, n) + scene(2, 40)))
    assert code == 1 and kinds(found) == ["FLASH"]
    assert round(found[0]["start"] * FPS) == 40 and round(found[0]["end"] * FPS) == 40 + n


def test_flash_back_to_the_same_shot(tmp_path, capsys):
    a = scene(1, 80)
    _, found = run(capsys, make(tmp_path / "a.mov", a[:40] + scene(9, 2) + a[42:]))
    assert kinds(found) == ["FLASH"]


def test_steady_montage_is_not_a_flash(tmp_path, capsys):
    clips = [f for i in range(12) for f in scene(20 + i, 5)]
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 30) + clips + scene(2, 30)))
    assert code == 0, found


def test_one_black_frame_in_the_middle(tmp_path, capsys):
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 40) + [np.zeros((H, W))] + scene(2, 40)))
    assert code == 1 and kinds(found) == ["BLACK"] and round(found[0]["start"] * FPS) == 40


def test_black_at_the_end_is_only_a_look(tmp_path, capsys):
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 40) + [np.zeros((H, W))] * 10))
    assert code == 0 and [(f["kind"], f["level"]) for f in found] == [("BLACK", "look")]


def test_fast_wipe_is_not_a_flash(tmp_path, capsys):
    a, b = scene(1, 40)[-1], scene(2, 1)[0]
    wipe = [np.hstack([b[:, :w], a[:, w:]]) for w in (70, 160)]
    assert run(capsys, make(tmp_path / "a.mov", scene(1, 40) + wipe + scene(2, 40)))[1] == []


def test_flash_on_the_edge_of_a_block(tmp_path, capsys):
    _, found = run(capsys, make(tmp_path / "a.mov", scene(1, 511) + scene(9, 2) + scene(2, 60)))
    assert kinds(found) == ["FLASH"] and round(found[0]["start"] * FPS) == 511


def test_one_frame_in_the_wrong_framing(tmp_path, capsys):
    b = [f // 2 + 60 for f in scene(2, 25, move=False)]
    b[0] = np.roll(b[0], 5, axis=1)
    code, found = run(capsys, make(tmp_path / "a.mov", scene(1, 25, move=False) + b))
    assert code == 0 and [(f["kind"], f["level"]) for f in found] == [("FLASH", "look")]


def test_dip_to_black_is_only_a_look(tmp_path, capsys):
    a, b = scene(1, 40), scene(2, 40)
    down = [a[-1] * k for k in (0.7, 0.45, 0.2)]
    dip = down + [np.zeros((H, W))] * 5 + [b[0] * k for k in (0.2, 0.45, 0.7)]
    code, found = run(capsys, make(tmp_path / "a.mov", a + dip + b))
    assert code == 0 and kinds(found) == ["BLACK"]


def test_dark_design_is_not_black(tmp_path, capsys):
    dark = np.full((H, W), 8.0)
    dark[40:50, 60:100] = 230  # small white text on a near-black card
    assert run(capsys, make(tmp_path / "a.mov", scene(1, 40) + [np.roll(dark, i, axis=1) for i in range(20)] + scene(2, 40))) == (0, [])


def test_frozen_picture(tmp_path, capsys):
    _, found = run(capsys, make(tmp_path / "a.mov", scene(1, 30) + scene(2, 40, move=False) + scene(3, 30)))
    assert kinds(found) == ["FREEZE"] and abs(found[0]["start"] - 1.0) < 0.1


def test_ignore_and_strict(tmp_path, capsys):
    v = make(tmp_path / "a.mov", scene(1, 40) + scene(9, 2) + scene(2, 40))
    assert run(capsys, v, "--ignore", "1-2") == (0, [])
    v = make(tmp_path / "b.mov", scene(1, 40) + [np.zeros((H, W))] * 10)
    assert run(capsys, v, "--strict")[0] == 1


def test_html_report_holds_the_frames(tmp_path, capsys):
    v = make(tmp_path / "a & b.mov", scene(1, 40) + scene(9, 2) + scene(2, 40))
    out = tmp_path / "r.html"
    main([v, "--html", str(out)])
    text = out.read_text(encoding="utf-8")
    assert "a &amp; b.mov" in text and "data:image/jpeg;base64," in text and "FLASH" in text


def test_missing_and_broken_files_do_not_pass(tmp_path, capsys):
    assert main([str(tmp_path / "nothing.mp4")]) == 2
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert main([str(bad)]) == 2


def voice(*parts):
    """(seconds, loud?) pairs -> mono sound at RATE."""
    r = np.random.default_rng(0)
    return np.concatenate([r.normal(0, 0.1 if on else 1e-5, int(s * RATE)) for s, on in parts]).astype(np.float32)[:, None]


def test_pause_and_chopped_end():
    found = audio.check(voice((1, 1), (0.9, 0), (1, 1)))
    assert [f.kind for f in found] == ["PAUSE", "CUT WORD", "CUT END"] and abs(found[0].start - 1) < 0.03
    assert audio.check(faded(0.06, (1, 1), (0.5, 0), (1, 1), (0.2, 0))) == []


def faded(fade, *parts):
    """The same, but every loud part dies away over `fade` seconds, like the end of a word."""
    out = []
    for s, on in parts:
        x = voice((s, on))
        n = int(fade * RATE)
        if on:
            x[-n:, 0] *= np.exp(np.linspace(0, -9, n))
        out.append(x)
    return np.concatenate(out)


def test_word_cut_off_in_the_middle():
    parts = (1, 1), (0.3, 0), (1, 1), (0.3, 0)
    assert [round(t, 1) for t in audio.cut_words(faded(0.004, *parts)[:, 0])] == [1.0, 2.3]
    assert audio.cut_words(faded(0.06, *parts)[:, 0]) == []


def test_word_cut_off_in_a_deep_voice():
    t = np.arange(RATE) / RATE
    deep = 0.4 * np.exp(-((t * 85) % 1) * 9) * np.sin(2 * np.pi * 600 * t)  # 85 pulses a second
    x = np.r_[deep, np.zeros(RATE // 3)].astype(np.float32)
    assert [round(s, 1) for s in audio.cut_words(x)] == [1.0]


def test_silent_one_ear_and_short_sound():
    assert [f.kind for f in audio.check(voice((2, 0)))] == ["SILENT"]
    x = faded(0.06, (2, 1), (0.2, 0))
    assert [f.kind for f in audio.check(np.hstack([x, x * 0]))] == ["ONE EAR"]
    assert [f.kind for f in audio.check(x, video_length=4)] == ["SHORT SOUND"]


SRT = """1
00:00:00,000 --> 00:00:01,000
I am done. The
next one is here

2
00:00:01,100 --> 00:00:02,000
<i>Hello</i> there

3
00:00:01,900 --> 00:00:03,000
friend

4
00:00:03,000 --> 00:00:03,033
hi
"""


def test_captions(tmp_path):
    p = tmp_path / "a.srt"
    p.write_text(SRT, encoding="utf-8")
    caps = captions.read(str(p))
    assert caps[1].text == "Hello there"
    assert sorted(f.kind for f in captions.check(caps)) == ["BLINK", "LINE BREAK", "OVERLAP", "SHORT CAPTION"]
    p.write_text("WEBVTT\n\n00:01.500 --> 00:02.500 align:middle\nHi\n", encoding="utf-8")
    assert captions.read(str(p))[0].start == 1.5
    p.write_text("nothing here", encoding="utf-8")
    with pytest.raises(ValueError):
        captions.read(str(p))


def said(text):
    return [(w, i * 0.3) for i, w in enumerate(text.split())]


def test_repeats():
    r = speech.repeats
    assert [f.level for f in r(said("so the first step so the first step is easy"))] == ["error"]
    assert [f.level for f in r(said("i think the the house is nice"))] == ["look"]
    assert [f.level for f in r(said("we have no agent no manager here"))] in ([], ["look"])
    assert r(said("this is very very good and that that matters")) == []
    assert [f.level for f in r(said("we stay in a hotel in a small town"))] == ["look"]
    assert [f.level for f in r(said("we plant the seeds we plent the seeds today"))] == ["error"]
    assert r(said("it is a win win win for all"), ["win win win"]) == []


def test_uncaptioned_words():
    caps = [captions.Caption(0, 2, ["This is the plan"]), captions.Caption(5, 6, ["and it works."])]
    assert [f.kind for f in speech.uncaptioned(said("this is the plan i forgot this whole line and it works"), caps)] == ["NO CAPTION"]
    assert speech.uncaptioned(said("this is the plan and it works"), caps) == []


def test_ranges():
    assert parse_ranges("1-2, 3.5") == [(1, 2), (3.5, 3.5)]
