"""cutlint video.mp4"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__, audio, captions, media, picture, report, speech
from .finding import ERROR, Finding, clock


def parse_ranges(text: str) -> list[tuple[float, float]]:
    out = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        a, dash, b = part.partition("-")
        try:
            out.append((float(a), float(b) if dash else float(a)))
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{part}' is not a time range in seconds, like 12.5-14") from None
    return out


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cutlint", description="Finds editing mistakes in a finished video: stray frames, black frames, "
                                "frozen pictures, long pauses, chopped endings, caption problems, and (with --speech) words said twice.")
    p.add_argument("video", nargs="+", help="the exported video(s)")
    p.add_argument("--captions", metavar="FILE", help=".srt or .vtt file to check too (one video at a time)")
    p.add_argument("--speech", action="store_true", help='listen for repeated words, English only (needs: pip install "cutlint[speech]")')
    p.add_argument("--allow", action="append", default=[], metavar="WORDS", help='a repeat that is meant, e.g. --allow "win win win"')
    p.add_argument("--ignore", type=parse_ranges, default=[], metavar="RANGES", help="seconds to skip, e.g. 12.5-14,63-64 (a fast montage)")
    p.add_argument("--pause", type=float, default=0.7, metavar="S", help="shortest silence to report (default 0.7; try 0.3 for a tight talking head)")
    p.add_argument("--freeze", type=float, default=1.0, metavar="S", help="shortest frozen picture to report (default 1)")
    p.add_argument("--flash", type=int, default=6, metavar="N", help="longest stray picture to report, in frames (default 6)")
    p.add_argument("--html", metavar="FILE", help="write a report with the frames around every spot (one video at a time)")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("--strict", action="store_true", help="exit with 1 on anything found, not only on errors")
    p.add_argument("--device", choices=["cpu", "cuda", "mps"], help="where the speech model runs (default: cuda if there is one)")
    p.add_argument("--version", action="version", version=f"cutlint {__version__}")
    return p


def lint(path: str, a: argparse.Namespace) -> tuple[media.Info, list[Finding], int]:
    info = media.probe(path)
    found: list[Finding] = []
    total = 0
    if info.has_video:
        change, light, across = media.frame_stats(path, max(12, a.flash))
        total = len(light)
        found += picture.check(change, light, across, info.fps, a.flash, a.freeze)
    length = total / info.fps if total and info.fps else info.duration
    if info.has_audio:
        x = media.sound(path, 2 if info.channels == 2 else 1)
        found += audio.check(x, a.pause, length if info.has_video else 0.0)
        found += audio.check_loudness(media.loudness(path), length)
    caps = captions.read(a.captions) if a.captions else []
    if caps:
        found += captions.check(caps, info.fps or 30.0, video_length=length)
    if a.speech and info.has_audio:
        words = speech.hear(x.mean(1), a.device)
        found += speech.repeats(words, a.allow)
        if caps:
            found += speech.uncaptioned(words, caps)
    found = [f for f in found if not any(s <= f.start <= e for s, e in a.ignore)]
    return info, sorted(found, key=lambda f: (f.start, f.kind)), total


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # an old Windows console cannot print every letter
    p = parser()
    a = p.parse_args(argv)
    if len(a.video) > 1 and (a.captions or a.html):
        p.error("--captions and --html work on one video at a time")
    results, bad, broken = [], False, False
    for path in a.video:
        try:
            info, found, total = lint(path, a)
            if a.html:
                report.write(path, found, a.html, total)
        except (media.MediaError, speech.SpeechMissing, ValueError, OSError) as e:
            print(f"cutlint: {path}: {e}", file=sys.stderr)
            broken = True
            continue
        errors = sum(f.level == ERROR for f in found)
        bad |= bool(errors or (a.strict and found))
        if a.json:
            results.append({"video": path, "fps": round(info.fps, 3), "duration": round(info.duration, 3),
                            "errors": errors, "findings": [f.as_dict() for f in found]})
            continue
        print(path)
        for f in found:
            print(f"  {clock(f.start):>9}  {f.level:5}  {f.kind:13}  {f.text}")
        print(f"  {errors} to fix, {len(found) - errors} to look at" if found else "  nothing found")
    if a.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    return 2 if broken else int(bad)


if __name__ == "__main__":
    sys.exit(main())
