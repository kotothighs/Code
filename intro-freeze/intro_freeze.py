#!/usr/bin/env python3
"""Freeze-frame artist intro editor.

Recreates the "live shot -> zoom-blur -> graded freeze frame with big name card" style.

Usage:
    python3 intro_freeze.py config.json

Config example (see example_config.json):
{
  "input": "clip.mov",
  "output": "out.mp4",
  "fps": 30,
  "intros": [
    {"at": 3.0, "name": "ArtistName", "badge": "Verified by Spotify",
     "stat": "334.9K monthly listeners", "side": "left", "y": 0.30, "hold": 3.0}
  ]
}
"""
import json, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    os.path.join(HERE, "fonts", "Anton-Regular.ttf"),
    "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_SEMI = [
    "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
SPOTIFY_GREEN = (30, 215, 96)


def first_font(cands):
    for c in cands:
        if os.path.exists(c):
            return c
    raise SystemExit("no usable font found")


# ---------------------------------------------------------------- video io
def probe_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out)


def read_frames(path, fps):
    vf = f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=rgb24"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    size = W * H * 3
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        yield Image.frombuffer("RGB", (W, H), buf)
    p.wait()


# ---------------------------------------------------------------- looks
def zoom(img, z, cx=0.5, cy=0.42):
    if abs(z - 1) < 1e-4:
        return img
    w, h = W / z, H / z
    x0 = min(max(cx * W - w / 2, 0), W - w)
    y0 = min(max(cy * H - h / 2, 0), H - h)
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h))


def zoom_blur(img, strength, cx=0.5, cy=0.42, taps=9):
    """Radial zoom blur: average of progressively zoomed copies."""
    if strength <= 0.001:
        return img
    acc = np.zeros((H, W, 3), np.float32)
    for i in range(taps):
        acc += np.asarray(zoom(img, 1 + strength * i / (taps - 1), cx, cy), np.float32)
    return Image.fromarray((acc / taps).clip(0, 255).astype(np.uint8))


_VIG = None


def vignette():
    global _VIG
    if _VIG is None:
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H * 0.45) / (H * 0.62)) ** 2)
        _VIG = (1 - np.clip(d - 0.45, 0, 1) ** 1.6 * 0.85)[..., None]
    return _VIG


def grade(img):
    """Freeze-frame look: lifted exposure, punchy contrast, warm, sharp, vignette."""
    a = np.asarray(img, np.float32) / 255
    # auto exposure: push midtones up (good for dark phone footage)
    mean = a.mean()
    gamma = np.clip(np.log(0.42) / np.log(max(mean, 1e-3)), 0.55, 1.0)
    a = a ** gamma
    # S-curve contrast
    a = a + 0.22 * (a - 0.5) * (1 - np.abs(2 * a - 1))
    a = (a - 0.5) * 1.12 + 0.5
    # warm tint
    a *= np.array([1.05, 1.0, 0.92], np.float32)
    a = np.clip(a, 0, 1) * vignette()
    out = Image.fromarray((a.clip(0, 1) * 255).astype(np.uint8))
    out = ImageEnhance.Color(out).enhance(1.18)
    out = out.filter(ImageFilter.UnsharpMask(radius=3, percent=120, threshold=2))
    return out


# ---------------------------------------------------------------- text card
def ease_out_back(t, s=1.9):
    t = min(max(t, 0), 1) - 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2


def ease_out(t):
    t = min(max(t, 0), 1)
    return 1 - (1 - t) ** 3


def text_layer(text, font, squash=0.80, fill=(255, 255, 255)):
    """Render text, then squeeze horizontally to fake a condensed display face."""
    l, t, r, b = font.getbbox(text)
    im = Image.new("RGBA", (r - l + 20, b - t + 20), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10 - l, 10 - t), text, font=font, fill=fill)
    if squash != 1:
        im = im.resize((int(im.width * squash), im.height), Image.LANCZOS)
    return im


def check_icon(d, color=SPOTIFY_GREEN):
    im = Image.new("RGBA", (d * 4, d * 4), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse((0, 0, d * 4 - 1, d * 4 - 1), fill=tuple(color) + (255,))
    s = d * 4
    dr.line([(s * .27, s * .53), (s * .44, s * .69), (s * .74, s * .35)], fill="white",
            width=int(s * .12), joint="curve")
    return im.resize((d, d), Image.LANCZOS)


def build_card(intro):
    size = intro.get("name_size", 250)
    max_w = intro.get("max_width", 0.56) * W
    squash = intro.get("squash", 0.74)
    while True:  # shrink long names so the card stays beside the face
        big = ImageFont.truetype(first_font(FONT_CANDIDATES), size)
        name = text_layer(intro["name"], big, squash=squash)
        if name.width <= max_w or size <= 90:
            break
        size -= 6
    small = ImageFont.truetype(first_font(FONT_SEMI), intro.get("sub_size", max(34, int(size * 0.22))))
    lines = []
    if intro.get("badge"):
        b = text_layer(intro["badge"], small, squash=0.86)
        ic = check_icon(int(b.height * 0.78), intro.get("badge_color", SPOTIFY_GREEN))
        row = Image.new("RGBA", (ic.width + 10 + b.width, max(ic.height, b.height)), (0, 0, 0, 0))
        row.alpha_composite(ic, (0, (row.height - ic.height) // 2))
        row.alpha_composite(b, (ic.width + 10, (row.height - b.height) // 2))
        lines.append(row)
    if intro.get("stat"):
        lines.append(text_layer(intro["stat"], small, squash=0.86))
    return name, lines


def with_shadow(layer, blur=14, offset=(6, 10), opacity=0.85):
    pad = blur * 3
    out = Image.new("RGBA", (layer.width + pad * 2, layer.height + pad * 2), (0, 0, 0, 0))
    a = layer.split()[-1].point(lambda v: int(v * opacity))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 255))
    sh.putalpha(a)
    tmp = Image.new("RGBA", out.size, (0, 0, 0, 0))
    tmp.alpha_composite(sh, (pad + offset[0], pad + offset[1]))
    tmp = tmp.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(tmp)
    out.alpha_composite(layer, (pad, pad))
    return out, pad


def place(frame, layer, x, y, alpha=1.0, scale=1.0):
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
                             Image.LANCZOS)
    if alpha < 1:
        a = layer.split()[-1].point(lambda v: int(v * alpha))
        layer = layer.copy(); layer.putalpha(a)
    frame.alpha_composite(layer, (int(x), int(y)))


def draw_card(frame, card, intro, t):
    """t = seconds since freeze started."""
    name, lines = card
    side = intro.get("side", "left")
    margin = intro.get("margin", 60)
    y = intro.get("y", 0.30) * H
    block_w = max([name.width] + [l.width for l in lines])
    x_left = margin if side == "left" else W - margin - block_w

    # name: slam in (scale overshoot) + slide from its side
    p = ease_out_back(t / 0.32)
    a = min(1, t / 0.12)
    sc = 0.55 + 0.45 * p
    shifted = (1 - ease_out(t / 0.32)) * (-120 if side == "left" else 120)
    nl, pad = with_shadow(name)
    cx = x_left + name.width / 2 + shifted
    cy = y + name.height / 2
    place(frame, nl, cx - nl.width * sc / 2, cy - nl.height * sc / 2, a, sc)

    yy = y + name.height - 8
    for i, ln in enumerate(lines):
        lt = t - 0.18 - 0.09 * i
        if lt > 0:
            sl, pad = with_shadow(ln, blur=8, offset=(3, 5))
            dy = (1 - ease_out(lt / 0.25)) * 40
            lx = x_left + (8 if side == "left" else block_w - ln.width - 8)
            place(frame, sl, lx - pad, yy - pad + dy, min(1, lt / 0.15))
        yy += ln.height + 4


# ---------------------------------------------------------------- audio
def make_audio(src, out_wav, segments, sr=48000):
    """segments: list of ("src", t0, t1) or ("gap", dur, intro). Adds whoosh + hit at each gap."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-map", "0:a:0", "-ac", "2", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.float32).reshape(-1, 2) if raw else np.zeros((1, 2), np.float32)
    rng = np.random.default_rng(7)
    parts, sfx_at = [], []
    pos = 0
    for seg in segments:
        if seg[0] == "src":
            chunk = a[int(seg[1] * sr):int(seg[2] * sr)]
            parts.append(chunk); pos += len(chunk)
        else:
            sfx_at.append(pos)
            n = int(seg[1] * sr)
            # keep a quiet, low-passed bed under the freeze so it isn't dead silent
            parts.append(np.zeros((n, 2), np.float32)); pos += n
    out = np.concatenate(parts) if parts else np.zeros((1, 2), np.float32)
    for at in sfx_at:
        # whoosh: band-swept noise, ~0.45s, peaking at the freeze
        n = int(0.45 * sr)
        noise = rng.standard_normal(n).astype(np.float32)
        env = np.sin(np.linspace(0, np.pi, n)) ** 2
        k = np.linspace(2, 40, n).astype(int)
        cs = np.cumsum(np.insert(noise, 0, 0))
        idx = np.arange(n)
        lo = np.maximum(idx - k, 0)
        sm = (cs[idx + 1] - cs[lo]) / (idx + 1 - lo)
        wh = (noise - sm) * env * 0.35
        # impact: decaying sub thump + click
        m = int(0.6 * sr)
        tt = np.arange(m) / sr
        freq = 55 + 90 * np.exp(-tt * 30)
        hit = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-tt * 7) * 0.8
        start = max(at - n // 2 - int(0.1 * sr), 0)
        for sig, s0 in ((wh, start), (hit, at)):
            e = min(len(out), s0 + len(sig))
            out[s0:e] += sig[:e - s0, None]
    out = np.tanh(out * 1.1)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- main
def render(cfg):
    fps = cfg.get("fps", 30)
    src = cfg["input"]
    out = cfg["output"]
    intros = sorted(cfg["intros"], key=lambda i: i["at"])
    blur_in = int(0.20 * fps)   # frames of zoom-blur ramp before the freeze
    tmp_v = out + ".video.mp4"
    tmp_a = out + ".audio.wav"

    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264",
                            "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", tmp_v],
                           stdin=subprocess.PIPE)
    write = lambda im: enc.stdin.write(im.convert("RGB").tobytes())

    freeze_frames = {int(round(i["at"] * fps)): i for i in intros}
    blur_frames = {}
    for f0 in freeze_frames:
        for k in range(blur_in):
            blur_frames[f0 - blur_in + k] = (k + 1) / blur_in

    segments, last_t = [], 0.0
    for fi, frame in enumerate(read_frames(src, fps)):
        if fi in freeze_frames:
            intro = freeze_frames[fi]
            cx, cy = intro.get("focus", [0.5, 0.42])
            hold = intro.get("hold", 3.0)
            still = grade(frame)
            card = build_card(intro)
            n = int(hold * fps)
            for k in range(n):
                t = k / fps
                z = 1.0 + 0.07 * (k / n)                      # slow push-in
                im = zoom(still, z, cx, cy)
                if k < 4:                                      # blur resolves into the still
                    im = zoom_blur(im, 0.10 * (1 - k / 4), cx, cy)
                im = im.convert("RGBA")
                draw_card(im, card, intro, t)
                if k >= n - 5:                                 # punch back out
                    r = (k - (n - 5) + 1) / 5
                    im = zoom_blur(im.convert("RGB"), 0.12 * r, cx, cy)
                if k < 2:                                      # flash frame on impact
                    im = Image.blend(im.convert("RGB"), Image.new("RGB", (W, H), "white"), 0.35 if k == 0 else 0.15)
                write(im)
            segments.append(("src", last_t, intro["at"]))
            segments.append(("gap", n / fps, intro))
            last_t = intro["at"]
        if fi in blur_frames:
            intro = freeze_frames[min(f for f in freeze_frames if f > fi)]
            cx, cy = intro.get("focus", [0.5, 0.42])
            frame = zoom_blur(zoom(frame, 1 + 0.06 * blur_frames[fi], cx, cy), 0.14 * blur_frames[fi], cx, cy)
        write(frame)
    enc.stdin.close(); enc.wait()
    segments.append(("src", last_t, probe_duration(src)))

    make_audio(src, tmp_a, segments)
    music = cfg.get("music")
    if music:
        # Optional background track: {"file", "start" (sec into song), "volume", "clip_volume"}
        mv, cv = music.get("volume", 0.9), music.get("clip_volume", 0.35)
        fc = (f"[1:a]volume={cv}[c];"
              f"[2:a]atrim=start={music.get('start', 0)}{(':end=%s' % music['end']) if music.get('end') else ''},asetpts=PTS-STARTPTS,volume={mv},"
              f"afade=t=in:st=0:d={music.get('fade_in', 0)},"
              f"adelay={int(music.get('at', 0) * 1000)}:all=1,"
              f"afade=t=out:st={{fade}}:d=0.8[m];"
              f"[c][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        dur = probe_duration(tmp_v)
        mlen = (music.get("end") or probe_duration(music["file"])) - music.get("start", 0)
        dur = min(dur, music.get("at", 0) + mlen)  # fade out where the song (or video) ends
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-i", music["file"],
                        "-filter_complex", fc.replace("{fade}", f"{max(dur - 0.8, 0):.2f}"),
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", "-movflags", "+faststart"] + (["-t", f"{dur:.3f}"] if music.get("cut_at_end") else []) + [out], check=True)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
    os.remove(tmp_v); os.remove(tmp_a)
    print("wrote", out)


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(sys.argv[1]))
    for k in ("input", "output"):
        if not os.path.isabs(cfg[k]):
            cfg[k] = os.path.join(base, cfg[k])
    render(cfg)
