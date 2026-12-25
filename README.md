# cutlint

**Finds the editing mistakes you miss when you watch your own video for the tenth time.**

You export. You send it. The client writes back: "there's a weird flash at 0:36". cutlint reads every frame and the whole sound track of the finished file and tells you before they do.

```
$ cutlint my-reel.mp4 --speech
my-reel.mp4
    0:12.40  error  FLASH          a picture that stays for only 1 frame
    0:21.07  look   PAUSE          0.84 s of silence
    0:36.10  error  REPEAT         "so the first step so the first step"
  2 to fix, 1 to look at
```

It works on the exported file, so it does not matter what you edit with: Premiere, DaVinci Resolve, CapCut, Final Cut, After Effects, or code.

## What it finds

| | |
|---|---|
| **FLASH** | a stray picture of 1 to 6 frames between two cuts |
| **BLACK** | black frames, even a single one |
| **FREEZE** | the picture stands still for a second or more |
| **PAUSE** | dead air |
| **CUT END** | the file stops while something still sounds: a chopped last word or a chopped song |
| **ONE EAR** | sound on the left or the right side only |
| **SILENT**, **SHORT SOUND** | nothing can be heard, or the sound stops before the picture |
| **TOO LOUD** | peaks over 0 dBTP, which can crackle on phones |
| **REPEAT** | words said twice: a stutter, or two takes of the same line (`--speech`) |

With a caption file (`--captions my-reel.srt`):

| | |
|---|---|
| **BLINK** | captions that vanish for a few frames and come back |
| **SHORT CAPTION**, **OVERLAP** | on screen for under 3 frames, or two at the same time |
| **LINE BREAK** | one lonely word after a comma or full stop at the end of a line |
| **LATE CAPTION**, **EMPTY CAPTION** | after the end of the video, or without words |
| **NO CAPTION** | words you can hear that are on no caption (with `--speech`) |

`error` is almost always a mistake. `look` is sometimes meant that way, so you decide.

## Install

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [FFmpeg](https://ffmpeg.org/download.html).

```
pip install git+https://github.com/zupthon/cutlint
```

For `--speech`, which downloads PyTorch and a 1.3 GB speech model the first time:

```
pip install "cutlint[speech] @ git+https://github.com/zupthon/cutlint"
```

Everything runs on your own computer. Your video is not uploaded anywhere.

## Use

```
cutlint video.mp4                                   # picture and sound
cutlint video.mp4 --html report.html                # a page with the frames around every spot
cutlint video.mp4 --captions video.srt --speech     # everything
cutlint *.mp4                                       # a whole batch (Mac and Linux)
```

| Option | |
|---|---|
| `--pause 0.3` | report shorter pauses, for a tight talking head (default 0.7 s) |
| `--ignore 12.5-14,63-64` | skip these seconds, for example a fast montage |
| `--allow "win win win"` | a repeat you want to keep |
| `--strict` | fail on `look` too |
| `--json` | for scripts |

The exit code is `0` when there is nothing to fix, `1` when there is, and `2` when a file could not be read, so it can sit at the end of a render script.

## Why --speech does not use Whisper

Whisper writes what a person *meant* to say. It often drops a stutter or a second take without a word, so the transcript looks clean while the video is not. cutlint uses a model that writes down the letters it hears ([wav2vec2](https://huggingface.co/facebook/wav2vec2-large-960h-lv60-self), Apache 2.0). Its spelling is worse, but it does not tidy up.

## What it cannot do

- It does not judge taste: pacing, colour, music or story.
- Music under the voice hides pauses, because there is no silence to find.
- `--speech` is English only, and noisy rooms or heavy accents give more false alarms.
- A white flash or a glitch effect you added on purpose looks like a mistake. Use `--ignore`.
- It reads caption files. It does not read captions that are burned into the picture.

## Help

Did it miss something, or complain about something that is fine? [Open an issue](https://github.com/zupthon/cutlint/issues) with the line it printed and a few words about the shot. See [CONTRIBUTING.md](CONTRIBUTING.md) to add a check.

MIT licence. FFmpeg and the speech model are separate downloads with their own licences.
