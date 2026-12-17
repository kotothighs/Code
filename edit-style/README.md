# edit-style

Turns raw clips and a song into a beat-synced dark rap edit, in the style described in
[STYLE_GUIDE.md](STYLE_GUIDE.md).

## Setup

```bash
pip install librosa numpy
# needs ffmpeg with libass (subtitles) and the Inter font
```

## Usage

```bash
python edit.py --clips footage/*.mp4 --audio song.mp3 \
  --style eerie --aspect 9:16 --duration 20 \
  --lyrics lyrics.lrc --out edit.mp4
```

| Option | Meaning |
|---|---|
| `--clips` | Video files. Limit one to a range with `clip.mp4@12-30`. |
| `--audio` | The song, as an audio file or as a video whose audio you want. |
| `--style` | `eerie` (dark sepia, word-by-word subs), `hype` (flashes, zooms, shake, invert, big punch words), `vhs` (green tape look), `dreamy` (pink wash, letterbox, title card), `vintage` (super-8 / old camcorder: 18 fps, faded warm film, halation, grain, dust and scratches, flicker, light-leak burns; pair it with `--aspect 3:4` and `--stamp`). |
| `--start` | Where in the song to start. If you leave it out, the script finds the biggest energy rise (the drop) and starts a few seconds before it. |
| `--duration` | Edit length in seconds (default 20). |
| `--lyrics` | LRC file, one `[mm:ss.xx] lyric line` per line, in song time. Words are spread across each line and snapped to vocal onsets. For exact timing, give each word its own time: `[00:14.00] <00:14.00>hundred <00:14.40>bands`. A tag with no text marks where the previous line clears. |
| `--subs` | Override the subtitle mode: `build`, `punch`, `glow`, `none`. |
| `--stamp` | Camcorder date stamp in the corner, e.g. `--stamp "NOV 01 2026"`. |
| `--title` | Title card text, e.g. the artist name. |
| `--no-censor` | Keep swears uncensored (the default censors them: f\*ck). |
| `--order` | Use the clips in the order given, one per shot, so you can tell a story. Photos (`.jpg/.png`) get a slow push-in or pull-out. |
| `--sections` | Mark the song's structure in song time, e.g. `11:calm,14:loud,29.6:calm`. A cut always lands on each boundary. |
| `--fx` | Force effects on given shots, e.g. `3:flash,16:zoom` (shot numbers from `--plan-only`). |
| `--plan-only` | Print the cut list without rendering. |
| `--seed` | Change it for a different shot selection. |

## How it works

1. **Audio analysis** (librosa): tempo, beat grid, vocal onsets and an energy curve.
2. **Cut plan**: quiet beats get 2–4 beats per shot (sometimes 0.7× slow-mo). Loud beats get 1–2 beats per shot, plus half-beat stutters in `hype`.
3. **Shot picking**: each clip is sampled at 4 fps for brightness and motion. Picks favour dark, moving frames (for `eerie`) and skip static end cards and recently used moments.
4. **Accent FX** on loud beats: flash, zoom punch, shake, RGB split, pixelate, invert.
5. **Finish**: the style's colour grade, grain, vignette, optional letterbox, ASS subtitles, then the song section muxed in with a hard end.
