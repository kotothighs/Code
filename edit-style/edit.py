#!/usr/bin/env python3
"""Beat-synced dark rap music edit generator (see STYLE_GUIDE.md).

Example:
  python edit.py --clips footage/*.mp4 --audio song.mp3 --style eerie \
      --aspect 9:16 --lyrics lyrics.lrc --duration 20 --out edit.mp4

A clip can be limited to a range with  file.mp4@12.5-30  (seconds).
"""
import argparse, json, math, os, random, re, shutil, subprocess, sys, tempfile

import numpy as np

FPS = 30
ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080),
           "4:3": (1440, 1080), "4:5": (1080, 1350), "3:4": (1080, 1440)}

# ---------------------------------------------------------------- styles
STYLES = {
    "eerie": dict(
        grade="eq=brightness=-0.01:contrast=1.10:saturation=0.58,"
              "colorbalance=rs=0.10:gs=0.02:bs=-0.10:rm=0.07:bm=-0.07,"
              "curves=all='0/0.03 0.35/0.30 0.7/0.66 1/0.90',gblur=sigma=0.6,"
              "vignette=angle=PI/4.5,noise=alls=14:allf=t+u",
        beats_quiet=4, beats_loud=2, stutter=False, slowmo=0.25,
        fx_loud=["flash_dim", "zoom", "none", "none"], fx_prob=0.35,
        prefer_dark=1.0, subs="build", letterbox=False),
    "hype": dict(
        grade="eq=contrast=1.22:saturation=0.85,curves=all='0/0.06 0.5/0.5 1/0.95',"
              "colorbalance=rs=0.05:bs=0.02,vignette=angle=PI/5,noise=alls=10:allf=t",
        beats_quiet=2, beats_loud=1, stutter=True, slowmo=0.0,
        fx_loud=["flash", "zoom", "shake", "rgb", "pixel", "invert"], fx_prob=0.55,
        prefer_dark=0.2, subs="punch", letterbox=False),
    "vhs": dict(
        grade="colorbalance=rs=-0.05:gs=0.12:bs=-0.10:rh=0.04:gh=0.08:bh=-0.05,"
              "eq=contrast=0.92:saturation=0.7:brightness=0.02,"
              "tmix=frames=2:weights='1 0.6',rgbashift=rh=3:bh=-3,gblur=sigma=0.9,"
              "noise=alls=14:allf=t+u,vignette=angle=PI/4",
        beats_quiet=1, beats_loud=1, stutter=False, slowmo=0.0,
        fx_loud=["zoom", "none"], fx_prob=0.3,
        prefer_dark=0.0, subs="build", letterbox=False),
    # super-8 / old camcorder: 18 fps cadence, gate weave, faded warm film curve,
    # red-orange halation, heavy grain, dust + scratches, flicker
    "vintage": dict(
        grade="fps=18,format=gbrp,scale=$W11:$H11,"
              "crop=$W:$H:x='(iw-ow)/2+3*sin(n*1.7)+2*random(1)':y='(ih-oh)/2+3*cos(n*1.3)+2*random(2)',"
              "curves=r='0/0.10 0.5/0.56 1/0.96':g='0/0.08 0.5/0.50 1/0.90':b='0/0.07 0.5/0.42 1/0.78',"
              "eq=saturation=0.72:contrast=0.96:brightness='0.018*sin(t*31)':eval=frame,format=gbrp,"
              "split[va][vb];[vb]curves=all='0/0 0.65/0 1/1',gblur=sigma=24,"
              "colorchannelmixer=rr=1:gg=0.42:bb=0.2[vh];[va][vh]blend=all_mode=screen:all_opacity=0.6,"
              "gblur=sigma=0.8,noise=alls=24:allf=t+u,"
              "drawbox=x='iw*random(3)':y=0:w=2:h=ih:color=white@0.35:t=fill:enable='lt(mod(n*7919,13),2)',"
              "drawbox=x='iw*random(5)':y='ih*random(6)':w=5:h=5:color=black@0.7:t=fill:"
              "enable='lt(mod(n*104729,11),3)',vignette=angle=PI/3.2",
        beats_quiet=4, beats_loud=2, stutter=False, slowmo=0.2,
        fx_loud=["burn", "zoom", "none", "none"], fx_prob=0.35,
        prefer_dark=0.4, subs="build", letterbox=False),
    "dreamy": dict(
        grade="colorbalance=rs=0.16:gs=-0.06:bs=0.10:rm=0.12:gm=-0.05:bm=0.08,"
              "eq=saturation=0.8:contrast=1.05:brightness=0.02,"
              "split[a][b];[b]gblur=sigma=12[g];[a][g]blend=all_mode=screen:all_opacity=0.35,"
              "noise=alls=8:allf=t,vignette=angle=PI/4",
        beats_quiet=8, beats_loud=4, stutter=False, slowmo=0.3,
        fx_loud=["none"], fx_prob=0.0,
        prefer_dark=0.3, subs="glow", letterbox=True),
}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.stderr.write(r.stderr[-3000:])
        raise SystemExit(f"command failed: {' '.join(cmd[:6])} ...")
    return r


def probe_dur(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", path]).stdout.strip()
    return float(out)


# ---------------------------------------------------------------- audio
def analyze_audio(path, tmp):
    import librosa
    wav = os.path.join(tmp, "song.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "22050", wav])
    y, sr = librosa.load(wav, sr=22050)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, tightness=120)
    bt = librosa.frames_to_time(beats, sr=sr)
    tempo = float(np.atleast_1d(tempo)[0])
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onsets = librosa.frames_to_time(
        librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr), sr=sr)
    rms = librosa.feature.rms(y=y)[0]
    rt = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
    return dict(tempo=tempo, beats=bt, onsets=onsets, rms=rms, rms_t=rt,
                dur=len(y) / sr)


def energy_at(a, t0, t1):
    m = (a["rms_t"] >= t0) & (a["rms_t"] < t1)
    return float(a["rms"][m].mean()) if m.any() else 0.0


def auto_section(a, dur):
    """Pick a window that starts a few seconds before the biggest energy rise."""
    step = 0.5
    ts = np.arange(0, max(a["dur"] - 1, 1), step)
    e = np.array([energy_at(a, t, t + 2) for t in ts])
    rise = np.array([e[i + 4:i + 8].mean() - e[max(0, i - 4):i].mean()
                     if i >= 4 and i + 8 < len(e) else -1 for i in range(len(e))])
    drop = ts[int(rise.argmax())] if len(rise) else 0
    start = max(0.0, drop - min(5.0, dur * 0.3))
    start = min(start, max(0.0, a["dur"] - dur))
    return start, drop


# ---------------------------------------------------------------- footage
def parse_clip(spec):
    m = re.match(r"^(.*)@([\d.]+)-([\d.]+)$", spec)
    if m:
        return m.group(1), float(m.group(2)), float(m.group(3))
    return spec, 0.0, None


def score_footage(path, t_in, t_out, tmp):
    """Return windows [(t, luma, motion)] sampled at 4 fps on a 32x18 thumbnail."""
    dur = probe_dur(path)
    t_out = min(t_out or dur, dur)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t_in), "-to", str(t_out), "-i", path,
         "-vf", "fps=4,scale=32:18,format=gray", "-f", "rawvideo", "-"],
        capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 18, 32).astype(np.float32)
    out = []
    for k in range(len(fr)):
        mot = float(np.abs(fr[k] - fr[k - 1]).mean()) if k else 0.0
        out.append((t_in + k / 4.0, float(fr[k].mean()), mot, float(fr[k].std())))
    return out, t_out


IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp"}


def is_image(path):
    return os.path.splitext(path)[1].lower() in IMG_EXT


def build_pool(specs, tmp):
    pool = []
    for s in specs:
        path, a, b = parse_clip(s)
        if is_image(path):
            from PIL import Image, ImageOps
            im = ImageOps.exif_transpose(Image.open(path)).convert("L").resize((32, 18))
            g = np.asarray(im, np.float32)
            # a still never runs out; fake mild motion because it gets a slow push-in
            pool.append(dict(path=path, start=0.0, end=1e6, image=True,
                             wins=[(0.0, float(g.mean()), 2.0, float(g.std()))], used=[]))
            continue
        wins, end = score_footage(path, a, b, tmp)
        pool.append(dict(path=path, start=a, end=end, wins=wins, used=[], image=False))
    return pool


def pick_in_order(pool, k, need):
    """Sequential mode: shot k uses clip k (cycling); returns (path, t, speed)."""
    c = pool[k % len(pool)]
    if c["image"]:
        return c["path"], 0.0, 1.0
    rng_len = c["end"] - c["start"]
    off = sum(1 for _ in c["used"]) * need
    if rng_len >= need:
        t = c["start"] + (off % max(1e-3, rng_len - need + 1e-3))
        speed = 1.0
    else:  # range shorter than the slot: stretch it (slow motion)
        t, speed = c["start"], max(0.4, rng_len / need)
    c["used"].append((c["path"], t))
    return c["path"], t, speed


def pick_shot(pool, need, style, rng):
    """Choose (path, t) with `need` seconds of source, favouring the style's look."""
    best, best_s = None, -1e9
    for _ in range(60):
        c = rng.choice(pool)
        if c["end"] - c["start"] < need + 0.05:
            continue
        t = 0.0 if c.get("image") else rng.uniform(c["start"], c["end"] - need)
        w = [x for x in c["wins"] if t <= x[0] <= t + need] or c["wins"][:1]
        luma = np.mean([x[1] for x in w]); mot = np.mean([x[2] for x in w])
        std = np.mean([x[3] for x in w])
        s = 0.0
        s -= style["prefer_dark"] * luma / 40.0          # darker is better for eerie
        s += min(mot, 12) / 6.0                           # some movement
        s -= 3.0 if mot < 0.3 and std < 6 else 0.0        # static flat frame (end cards)
        s -= 2.0 * sum(1 for (p, u) in c["used"] if abs(u - t) < need + 0.5)  # avoid repeats
        s += rng.uniform(0, 0.8)
        if s > best_s:
            best, best_s = (c, t), s
    if best is None:
        raise SystemExit("footage too short for the requested shots")
    c, t = best
    c["used"].append((c["path"], t))
    return c["path"], t


# ---------------------------------------------------------------- plan
def parse_sections(spec):
    """'11:calm,14:loud,29.6:calm' -> [(11.0,'calm'), ...] (song time)."""
    out = []
    for item in spec.split(","):
        t, m = item.split(":")
        out.append((float(t), m.strip()))
    return sorted(out)


def plan_cuts(a, start, dur, style, rng, sections=None):
    beats = [b for b in a["beats"] if start - 1e-3 <= b <= start + dur + 1e-3]
    period = 60.0 / a["tempo"] if a["tempo"] > 0 else 0.45
    if len(beats) < 4:  # fallback grid
        beats = list(np.arange(start, start + dur, period))
    grid = [start] + [b for b in beats if b > start + 0.05] + [start + dur]
    bounds = set()
    if sections:  # snap each section boundary onto the grid so a cut lands on it
        for t, _ in sections:
            if start + 0.05 < t < start + dur - 0.05:
                j = int(np.argmin([abs(g - t) for g in grid]))
                if abs(grid[j] - t) > 0.12:
                    grid.insert(j + (grid[j] < t), t)
                    grid.sort()
                    j = grid.index(t)
                bounds.add(j)
    es = [energy_at(a, grid[i], grid[i] + 1.0) for i in range(len(grid))]
    thr = np.percentile(es, 55)

    def mode_at(i):
        m = None
        for t, md in (sections or []):
            if grid[i] >= t - 0.12:
                m = md
        return m

    shots, i, n = [], 0, 0
    while i < len(grid) - 1:
        m = mode_at(i)
        loud = (m == "loud") if m else es[i] >= thr
        k = style["beats_loud"] if loud else style["beats_quiet"]
        if style["beats_quiet"] >= 2 and not loud and rng.random() < 0.25:
            k = max(1, k // 2)
        j = min(i + k, len(grid) - 1)
        nb = [b for b in bounds if i < b < j]
        if nb:
            j = min(nb)
        t0, t1 = grid[i], grid[j]
        # stutter: split a loud beat into two half-beat shots of the same source
        if style["stutter"] and loud and n % 8 == 7 and t1 - t0 > 0.2:
            mid = (t0 + t1) / 2
            shots.append(dict(t0=t0, t1=mid, loud=True, stutter="a"))
            shots.append(dict(t0=mid, t1=t1, loud=True, stutter="b"))
        else:
            shots.append(dict(t0=t0, t1=t1, loud=loud))
        i, n = j, n + 1
    while len(shots) > 1 and shots[-1]["t1"] - shots[-1]["t0"] < 0.2:  # no slivers at the end
        tail = shots.pop()
        shots[-1]["t1"] = tail["t1"]
    return shots, thr


# ---------------------------------------------------------------- render shots
def fx_filter(fx, W, H, dur):
    if fx == "flash":
        return "fade=in:st=0:d=0.12:color=white"
    if fx == "burn":  # light leak: overexposed orange burn into the shot
        return "fade=in:st=0:d=0.22:color=0xFF8A3C"
    if fx == "flash_dim":
        return "fade=in:st=0:d=0.25:color=black"
    if fx == "zoom":
        n = 8
        return (f"zoompan=z='if(lte(on,{n}),1.18-0.18*on/{n},1)':d=1:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS}")
    if fx == "shake":
        return (f"scale={int(W*1.08)//2*2}:{int(H*1.08)//2*2},"
                f"crop={W}:{H}:x='(iw-ow)/2+sin(n*9.1)*{W*0.025:.0f}':"
                f"y='(ih-oh)/2+cos(n*7.3)*{H*0.02:.0f}'")
    if fx == "rgb":
        return "rgbashift=rh=-10:bh=10:gv=4:enable='lt(t,0.3)'"
    if fx == "pixel":
        return "pixelize=width=24:height=24:enable='lt(t,0.18)'"
    if fx == "invert":
        return "negate=enable='lt(t,0.2)'"
    return None


def render_still(i, path, shot, W, H, tmp, rng):
    dur = shot["t1"] - shot["t0"]
    n = max(1, round(dur * FPS))
    fx = shot.get("fx", "none")
    push = rng.choice([1, -1])            # push in or pull out
    z0, z1 = (1.0, 1.10) if push > 0 else (1.10, 1.0)
    z = f"{z0}+({z1}-{z0})*on/{n}"
    if fx == "zoom":
        z = f"({z})+0.18*max(0,1-on/8)"
    dx, dy = rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03)
    vf = [f"scale={int(W*1.5)//2*2}:{int(H*1.5)//2*2}:force_original_aspect_ratio=increase",
          f"crop={int(W*1.5)//2*2}:{int(H*1.5)//2*2}", "setsar=1",
          f"zoompan=z='{z}':d={n}:x='iw/2-(iw/zoom/2)+iw*{dx:.3f}*on/{n}':"
          f"y='ih/2-(ih/zoom/2)+ih*{dy:.3f}*on/{n}':s={W}x{H}:fps={FPS}"]
    f = fx_filter(fx, W, H, dur) if fx != "zoom" else None
    if f:
        vf.append(f)
    vf.append("format=yuv420p")
    out = os.path.join(tmp, f"shot_{i:04d}.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", ",".join(vf),
         "-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
         "-r", str(FPS), out])
    return out


def render_shot(i, path, t, shot, style, W, H, tmp, rng, speed=1.0):
    if is_image(path):
        return render_still(i, path, shot, W, H, tmp, rng)
    dur = shot["t1"] - shot["t0"]
    nframes = max(1, round(dur * FPS))
    src = dur * speed
    vf = [f"setpts=(PTS-STARTPTS)/{speed}" if speed != 1.0 else "setpts=PTS-STARTPTS",
          f"fps={FPS}",
          f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", "setsar=1"]
    f = fx_filter(shot.get("fx", "none"), W, H, dur)
    if f:
        vf.append(f)
    vf.append("format=yuv420p")
    out = os.path.join(tmp, f"shot_{i:04d}.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-t", f"{src + 0.5:.3f}",
         "-i", path, "-vf", ",".join(vf), "-frames:v", str(nframes), "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-r", str(FPS), out])
    return out


# ---------------------------------------------------------------- subtitles
SWEARS = {"fuck": "f*ck", "fucked": "f*cked", "fuckin": "f*ckin", "fucking": "f*cking",
          "shit": "sh*t", "bitch": "b*tch", "bitches": "b*tches", "nigga": "n*gga",
          "niggas": "n*ggas", "hoes": "h*es"}


def parse_lrc(path):
    lines = []
    for raw in open(path, encoding="utf-8"):
        tags = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", raw)
        text = re.sub(r"\[[^\]]*\]", "", raw).strip()
        for mm, ss in tags:
            lines.append((int(mm) * 60 + float(ss), text))
    lines.sort()
    return lines


def word_times(lines, onsets, song_end):
    """Spread each line's words across its span, snapping to nearby onsets."""
    events = []
    for k, (t, text) in enumerate(lines):
        nxt = lines[k + 1][0] if k + 1 < len(lines) else min(t + 4, song_end)
        if "<" in text:  # word-level times given
            toks = re.findall(r"<(\d+):(\d+(?:\.\d+)?)>\s*(\S+)", text)
            if toks:
                events.append(dict(words=[w for _, _, w in toks],
                                   times=[int(m) * 60 + float(x) for m, x, _ in toks], end=nxt))
            continue
        words = text.split()
        if not words:
            continue
        span = min(nxt - t, 0.42 * len(words) + 0.6)
        wt = []
        for j in range(len(words)):
            g = t + span * 0.85 * j / max(1, len(words))
            near = [o for o in onsets if abs(o - g) < 0.12 and (not wt or o > wt[-1] + 0.05)]
            wt.append(min(near, key=lambda o: abs(o - g)) if near else g)
        events.append(dict(words=words, times=wt, end=nxt))
    return events


def clean(w, censor):
    w = w.lower()
    if censor:
        key = re.sub(r"[^a-z]", "", w)
        if key in SWEARS:
            w = w.replace(key, SWEARS[key])
    return w.replace("{", "(").replace("}", ")")


def ass_time(t):
    t = max(0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_ass(events, mode, W, H, start, dur, path, censor=True, title=None):
    m = int(W * 0.95) if H > W else int(H * 0.85)  # text scale like the refs
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Build,Inter,{int(m*0.105)},&H00F2F2F2,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,96,100,0,0,1,0,2,7,0,0,0,1
Style: Punch,Inter Medium,{int(m*0.11)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,0,3,5,0,0,0,1
Style: Glow,Inter ExtraBold,{int(m*0.085)},&H00F000FF,&H00FFFFFF,&H00F000FF,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,5,0,0,0,1
Style: Title,DejaVu Serif,{int(m*0.2)},&H00F0E6FF,&H00FFFFFF,&H00602060,&H00000000,-1,-1,0,0,100,100,0,-8,1,2,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    end_all = dur
    if title:
        ev.append(f"Dialogue: 0,{ass_time(0.2)},{ass_time(min(dur, 4.5))},Title,,0,0,0,,"
                  f"{{\\fad(400,500)\\blur1}}{title}")
    for e in events:
        ws = [clean(w, censor) for w in e["words"]]
        ts = [x - start for x in e["times"]]
        end = min(e["end"] - start, end_all)
        if end <= 0 or ts[0] >= end_all:
            continue
        if mode == "build":
            per = 2 if (H > W or len(ws) <= 6) else 3
            x, y = int(W * 0.08), int(H * (0.14 if H > W else 0.10))
            for k in range(len(ws)):
                t0 = ts[k]
                t1 = ts[k + 1] if k + 1 < len(ws) else end
                if t1 <= 0:
                    continue
                parts = []
                for j in range(k + 1):
                    sep = "\\N" if j and j % per == 0 else ("\\h\\h\\h" if j else "")
                    w = ws[j]
                    if j == k:
                        w = "{\\alpha&HFF&\\t(0,90,\\alpha&H00&)}" + w + "{\\alpha&H00&}"
                    parts.append(sep + w)
                ev.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Build,,0,0,0,,"
                          f"{{\\pos({x},{y})\\blur0.6}}" + "".join(parts))
        elif mode == "punch":
            for k in range(len(ws)):
                t0 = ts[k]
                t1 = min(ts[k + 1] if k + 1 < len(ws) else end, t0 + 0.6)
                ev.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Punch,,0,0,0,,"
                          f"{{\\fscx135\\fscy135\\t(0,110,\\fscx100\\fscy100)}}{ws[k].upper()}")
        else:  # glow: whole line, words build, magenta neon
            for k in range(len(ws)):
                t0 = ts[k]
                t1 = ts[k + 1] if k + 1 < len(ws) else end
                txt = "\\N".join(" ".join(ws[:k + 1][i:i + 2]) for i in range(0, k + 1, 2))
                ev.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Glow,,0,0,0,,"
                          f"{{\\bord10\\blur14\\alpha&H40&}}{txt}")
                ev.append(f"Dialogue: 1,{ass_time(t0)},{ass_time(t1)},Glow,,0,0,0,,{txt}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(hdr + "\n".join(ev) + "\n")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--clips", nargs="+", required=True)
    ap.add_argument("--audio", required=True, help="song (audio or video file)")
    ap.add_argument("--style", choices=STYLES, default="eerie")
    ap.add_argument("--aspect", choices=ASPECTS, default="9:16")
    ap.add_argument("--start", type=float, help="song start (s); default: auto, just before the drop")
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--lyrics", help="LRC file: [mm:ss.xx] line  (song time)")
    ap.add_argument("--subs", choices=["build", "punch", "glow", "none"], help="override subtitle mode")
    ap.add_argument("--no-censor", action="store_true")
    ap.add_argument("--title", help="title card text (dreamy style)")
    ap.add_argument("--letterbox", action="store_true")
    ap.add_argument("--stamp", help="camcorder date stamp text, e.g. 'NOV 01 2026'")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sections", help="song-time map, e.g. '11:calm,14:loud,29.6:calm'")
    ap.add_argument("--order", action="store_true",
                    help="use the clips in the given order, one per shot (cycling)")
    ap.add_argument("--fx", help="comma list 'shot_index:fx' to force effects, e.g. 5:flash,9:zoom")
    ap.add_argument("--plan-only", action="store_true", help="print the cut plan and stop")
    ap.add_argument("--out", default="edit.mp4")
    ap.add_argument("--keep", action="store_true", help="keep temp dir")
    args = ap.parse_args()

    style = STYLES[args.style]
    W, H = ASPECTS[args.aspect]
    rng = random.Random(args.seed)
    tmp = tempfile.mkdtemp(prefix="edit_")

    a = analyze_audio(args.audio, tmp)
    dur = min(args.duration, a["dur"])
    if args.start is None:
        start, drop = auto_section(a, dur)
    else:
        start, drop = args.start, None
    print(f"tempo {a['tempo']:.1f} BPM | section {start:.2f}-{start+dur:.2f}s"
          + (f" | drop ~{drop:.1f}s" if drop is not None else ""))

    shots, thr = plan_cuts(a, start, dur, style, rng,
                           parse_sections(args.sections) if args.sections else None)
    pool = build_pool(args.clips, tmp)
    prev, k = None, 0
    for s in shots:
        d = s["t1"] - s["t0"]
        s["speed"] = 0.7 if (not s["loud"] and rng.random() < style["slowmo"]) else 1.0
        if s.get("stutter") == "b" and prev:
            s["path"], s["src"] = prev["path"], prev["src"]
        elif args.order:
            s["path"], s["src"], sp = pick_in_order(pool, k, d * s["speed"] + 0.05)
            s["speed"] = min(s["speed"], sp)
            k += 1
        else:
            s["path"], s["src"] = pick_shot(pool, d * s["speed"] + 0.1, style, rng)
        if is_image(s["path"]):
            s["speed"] = 1.0
        s["fx"] = (rng.choice(style["fx_loud"]) if s["loud"] and rng.random() < style["fx_prob"]
                   else "none")
        prev = s
    for item in (args.fx.split(",") if args.fx else []):
        idx, name = item.split(":")
        if int(idx) < len(shots):
            shots[int(idx)]["fx"] = name
    for n_, s in enumerate(shots):
        print(f"  #{n_:<3d}{s['t0']-start:6.2f}-{s['t1']-start:6.2f}  {'LOUD' if s['loud'] else 'calm'} "
              f"{s['fx']:9s} x{s['speed']}  {os.path.basename(s['path'])}@{s['src']:.2f}")
    if args.plan_only:
        return

    files = [render_shot(i, s["path"], s["src"], s, style, W, H, tmp, rng, s["speed"])
             for i, s in enumerate(shots)]
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{p}'\n" for p in files)
    joined = os.path.join(tmp, "joined.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", joined])

    W11, H11 = int(W * 1.1) // 2 * 2, int(H * 1.1) // 2 * 2
    vf = [style["grade"].replace("$W11", str(W11)).replace("$H11", str(H11))
          .replace("$W", str(W)).replace("$H", str(H))]
    if args.stamp:  # camcorder date stamp
        fs = int(min(W, H) * 0.043)
        txt = args.stamp.replace(":", "\\:").replace("'", "")
        vf.append("drawtext=fontfile=/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf:"
                  f"text='{txt}':x=w-tw-{int(W*0.065)}:y=h-th-{int(H*0.055)}:fontsize={fs}:"
                  "fontcolor=0xFFB14A:shadowcolor=0x80300080:shadowx=2:shadowy=2")
    if style["letterbox"] or args.letterbox:
        bar = int(H * 0.12) if H > W else int(H * 0.1)
        vf.append(f"drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill,"
                  f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill")
    mode = args.subs or style["subs"]
    if args.lyrics and mode != "none" or args.title:
        events = []
        if args.lyrics and mode != "none":
            events = word_times(parse_lrc(args.lyrics), a["onsets"], a["dur"])
        ass = os.path.join(tmp, "subs.ass")
        write_ass(events, mode, W, H, start, dur, ass, censor=not args.no_censor, title=args.title)
        vf.append(f"subtitles={ass}")
    vf.append("format=yuv420p")
    run(["ffmpeg", "-v", "error", "-y", "-i", joined, "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
         "-i", args.audio, "-filter_complex", f"[0:v]{','.join(vf)}[v]",
         "-map", "[v]", "-map", "1:a", "-af", "afade=out:st=" + f"{max(0, dur-0.08):.3f}:d=0.08",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
         "-shortest", "-movflags", "+faststart", args.out])
    print("wrote", args.out)
    if args.keep:
        print("temp:", tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
