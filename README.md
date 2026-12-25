# checkmycut

**Finds the pauses, false takes and cut-off words you missed in your edit.**

![A waveform with a long pause, a false take and a cut-off word marked](docs/found.png)

Give it your finished video. It listens to the whole sound track, checks every frame, and lists each mistake with its time, so you can fix it before you send or post.

```
$ checkmycut my-reel.mp4 --speech
my-reel.mp4
    0:02.30  look   PAUSE          1.10 s of silence
    0:03.42  error  REPEAT         "the first step is to write the first step is to write"
    0:09.79  look   CUT WORD       the sound stops dead, like a word that is cut off
  1 to fix, 2 to look at
```

Free, no account, and your video never leaves your computer. It works on the exported file, so it does not matter what you edit with: Premiere, DaVinci Resolve, CapCut, Final Cut, After Effects, or code.

## What it finds

**In the talking**

| | |
|---|---|
| **PAUSE** | dead air you forgot to cut |
| **REPEAT** | a false take or a stutter: the same words said twice (`--speech`) |
| **CUT WORD** | a word chopped in the middle, before a pause |
| **CUT END** | the video stops while the last word or the song is still going |

**In the picture**

| | |
|---|---|
| **FLASH** | a stray picture of 1 to 6 frames between two cuts |
| **BLACK** | black frames, even a single one |
| **FREEZE** | the picture stands still for a second or more |

**In the sound file**

| | |
|---|---|
| **ONE EAR** | sound on the left or the right side only |
| **SILENT**, **SHORT SOUND** | nothing can be heard, or the sound stops before the picture |
| **TOO LOUD** | peaks over 0 dBTP, which can crackle on phones |

**In the captions**, with a caption file (`--captions my-reel.srt`)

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
pip install git+https://github.com/zupthon/checkmycut
```

For `--speech`, which downloads PyTorch and a 1.3 GB speech model the first time:

```
pip install "checkmycut[speech] @ git+https://github.com/zupthon/checkmycut"
```

## Use

```
checkmycut video.mp4                                   # picture and sound
checkmycut video.mp4 --html report.html                # a page with the frames around every spot
checkmycut video.mp4 --captions video.srt --speech     # everything
checkmycut *.mp4                                       # a whole batch (Mac and Linux)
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

Whisper writes what a person *meant* to say. It often drops a stutter or a second take without a word, so the transcript looks clean while the video is not. checkmycut uses a model that writes down the letters it hears ([wav2vec2](https://huggingface.co/facebook/wav2vec2-large-960h-lv60-self), Apache 2.0). Its spelling is worse, but it does not tidy up.

## What it cannot do

- It does not judge taste: pacing, colour, music or story.
- Music or a loud room under the voice hides pauses and cut-off words, because there is no silence to find.
- It misses a cut-off word when the next word starts right away, or when the ending was already quiet. A strong noise gate can cause false alarms.
- `--speech` is English only, and noisy rooms or heavy accents give more false alarms.
- A white flash or a glitch effect you added on purpose looks like a mistake. Use `--ignore`.
- It reads caption files. It does not read captions that are burned into the picture.

## Help

Did it miss something, or complain about something that is fine? [Open an issue](https://github.com/zupthon/checkmycut/issues) with the line it printed and a few words about the shot. See [CONTRIBUTING.md](CONTRIBUTING.md) to add a check.

MIT licence. FFmpeg and the speech model are separate downloads with their own licences.
