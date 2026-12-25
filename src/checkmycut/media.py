"""Everything that talks to ffmpeg: probing, small grey frames, sound, and stills for the report."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

W, H = 64, 36  # frames are compared at this size: big enough to see a cut, small enough to be fast
RATE = 16000


class MediaError(RuntimeError):
    """The file cannot be read, or ffmpeg is missing."""


@dataclass
class Info:
    fps: float
    duration: float
    width: int
    height: int
    has_video: bool
    has_audio: bool
    channels: int


def tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"{name} was not found. Install FFmpeg and make sure it is on your PATH: https://ffmpeg.org/download.html")
    return path


def _run(cmd: list[str]) -> bytes:
    p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise MediaError(p.stderr.decode("utf-8", "replace").strip()[-600:] or f"{cmd[0]} failed")
    return p.stdout


def probe(path: str) -> Info:
    if not Path(path).is_file():
        raise MediaError(f"no such file: {path}")
    data = json.loads(_run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    # a cover picture inside an audio file is not a video
    video = next((s for s in data["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not video and not audio:
        raise MediaError(f"no picture and no sound in {path}")
    fps = 0.0
    if video:
        a, _, b = (video.get("avg_frame_rate") or "0/1").partition("/")
        fps = float(a) / float(b or 1) if float(b or 1) else 0.0
        if fps <= 0:
            a, _, b = video["r_frame_rate"].partition("/")
            fps = float(a) / float(b or 1)
    return Info(fps, float(data["format"].get("duration") or 0), int((video or {}).get("width") or 0),
                int((video or {}).get("height") or 0), bool(video), bool(audio), int((audio or {}).get("channels") or 0))


def frame_stats(path: str, reach: int = 12) -> tuple[np.ndarray, np.ndarray, dict[tuple[int, int], float]]:
    """(change, brightest, across) for EVERY frame. change[i] = mean grey difference between frame i-1 and i, 0-255.
    brightest[i] = the brightest spot of frame i: a dark scene still has one, a black frame has none.
    across[x, y] = difference between frame x-1 and frame y, for sudden changes x and y at most `reach` frames apart.

    Frames are streamed, so an hour of video needs no more memory than a minute."""
    size, block = W * H, 512
    cmd = [tool("ffmpeg"), "-v", "error", "-i", path, "-an", "-sn", "-map", "0:v:0", "-fps_mode", "passthrough",
           "-vf", f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]
    change, light, across, done = [], [], {}, 0
    old = np.zeros((0, size), np.float32)  # the last frames of the block before
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL)
        assert p.stdout is not None
        while True:
            raw = p.stdout.read(size * block)
            n = len(raw) // size
            if not n:
                break
            f = np.frombuffer(raw[: n * size], np.uint8).reshape(n, size).astype(np.float32)
            light.append(f.max(1))
            change.append(np.abs(np.diff(f, axis=0, prepend=old[-1:] if done else f[:1])).mean(1))
            both, first = np.concatenate([old, f]), done - len(old)
            jumps = [int(k) for k in done - len(old) + np.flatnonzero(tail_change(change, len(old), n) > 5.0) if k > 0]
            for i, x in enumerate(jumps):
                for y in jumps[i + 1:]:
                    if y - x > reach:
                        break
                    if y >= done and x - 1 >= first:
                        across[x, y] = float(np.abs(both[y - first] - both[x - 1 - first]).mean())
            old, done = both[-(reach + 2):].copy(), done + n
        if p.wait():
            err.seek(0)
            raise MediaError(err.read().decode("utf-8", "replace").strip()[-600:] or "ffmpeg could not read the picture")
    if not light:
        raise MediaError("no frames could be read")
    return np.concatenate(change), np.concatenate(light), across


def tail_change(change: list[np.ndarray], before: int, n: int) -> np.ndarray:
    """The change values of the newest block (n frames) and the `before` frames in front of it."""
    size, i = 0, len(change)
    while i and size < before + n:
        i -= 1
        size += len(change[i])
    return np.concatenate(change[i:])[-(before + n):]


def sound(path: str, channels: int = 1, rate: int = RATE) -> np.ndarray:
    """Samples in -1..1, shape (n, channels)."""
    raw = _run([tool("ffmpeg"), "-v", "error", "-i", path, "-vn", "-sn", "-map", "0:a:0", "-ac", str(channels), "-ar", str(rate),
                "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32).reshape(-1, channels)


def loudness(path: str) -> tuple[float, float] | None:
    """(integrated LUFS, true peak dBTP), measured by ffmpeg's EBU R128 filter."""
    p = subprocess.run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-vn", "-map", "0:a:0",
                        "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], capture_output=True, stdin=subprocess.DEVNULL)
    text = p.stderr.decode("utf-8", "replace")
    i = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", text)
    t = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", text)
    return (float(i[-1]), float(t[-1])) if i and t else None


def strip(path: str, frames: list[int], out: str, width: int = 200) -> None:
    """One picture with the given frame numbers side by side."""
    from PIL import Image, ImageDraw

    pick = "+".join(f"eq(n\\,{f})" for f in frames)
    with tempfile.TemporaryDirectory() as tmp:
        _run([tool("ffmpeg"), "-v", "error", "-i", path, "-an", "-map", "0:v:0", "-vf", f"select='{pick}',scale={width}:-2",
              "-fps_mode", "passthrough", "-frames:v", str(len(frames)), str(Path(tmp) / "%03d.png")])
        tiles = []
        for p in sorted(Path(tmp).glob("*.png")):
            with Image.open(p) as im:
                tiles.append(im.convert("RGB"))
    if not tiles:
        return
    w, h = tiles[0].size
    sheet = Image.new("RGB", (len(tiles) * (w + 4) - 4, h + 16), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for i, (im, f) in enumerate(zip(tiles, frames)):
        sheet.paste(im, (i * (w + 4), 16))
        draw.text((i * (w + 4) + 3, 2), f"frame {f}", fill=(230, 230, 230))
    sheet.save(out, quality=85)
