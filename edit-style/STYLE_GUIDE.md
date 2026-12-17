# Edit style guide: dark rap music edits

Learned from 6 reference edits (TikTok rap / music edits, 10–65 s each).
The numbers below were measured from the files with ffmpeg + librosa, not guessed.

## 1. What all six have in common

| Trait | What the references do |
|---|---|
| Length | 10–20 s for loops, 45–65 s for a story edit. The song section is the hook or a single verse. |
| Music | Melodic / dark trap around **136–144 BPM** (cuts every ~0.43 s = 1 beat). One reference is ~103 BPM bounce. Loud master (−13 to −19 LUFS). |
| Cut rhythm | Cuts land on beats. They're slow (2–4 beats per shot) when the song is quiet and every beat when it's loud. Bursts of half-beat cuts (0.07–0.1 s) show up in the hardest moments. |
| Energy shape | Quiet intro (energy ~2/9), then a **drop** where cuts, flashes and text all speed up at once (v1 at ~14 s, v2 at ~15 s). The ending is abrupt, with no fade. |
| Footage | Low-res, soft, grainy, often camcorder/VHS or archival. Shot through windows, doorways and stairwells. Silhouettes, backs turned, faces in shadow, people looking down. Very little is fully lit. |
| Colour | Crushed blacks and lifted mids, with low saturation tinted one way: **warm brown/sepia** (eerie), **sick green** (VHS), **dusty pink/magenta** (dreamy/hype). |
| Text | Mostly **lowercase**. Swears are censored with `*` (f\*ck). |

## 2. The four looks

### A. `eerie` (refs 1 & 3: the strongest match for "eerie + cool")
- Dark interiors: church crosses, stairwells, windows with backlight, a ballerina in silhouette. Subjects are hidden or turned away.
- Grade: very dark, warm brown, desaturated (sat ~0.6). Heavy vignette, film grain, slightly soft.
- Cuts: 2–4 beats per shot. Some shots get a slight slow-mo (0.7×) for a dreamlike drift.
- **Subtitles: the signature.** Thin white sans (Helvetica/Inter, regular weight), lowercase, set in the
  **upper-middle** of the frame with **wide word spacing**. Lines are 2–3 words long, stacked 3–5 lines high.
  Each line **builds word by word** in sync with the vocal, then clears at the end of the phrase.
  No outline, no box. A soft shadow at most. The text sits over the darkness like a poem.

### B. `hype` (refs 2 & 6: archival story edit / street edit)
- Archival TV footage, photos, crowd shots, dunks, street/night shots, cars.
- Grade: higher contrast, faded blacks, warm or pink-teal cast. Occasional **invert** frames.
- FX on accents: white **flash**, **zoom punch**, **pixelate**, **RGB split**, **shake**, a crosshair/scope overlay.
- Text: one **big single word** centred, punched in on the beat ("LIKE", "ION", "MY"), or a **glowing
  magenta bold** lyric. Story notes go in parentheses at the bottom: *(fired from my job)*, *(went back home)*.
- Ending: it **slows down** into an interview clip with a quote subtitle ("how much pressure do you feel th-")
  cut off mid-word.

### C. `vhs` (ref 4: flex edit)
- Close-ups: jewellery, hands on equipment, a phone screen, braids. Shot on a phone, ~0.43 s per cut, nonstop.
- Grade: **green/yellow VHS tint**, low contrast, a little ghosting (frame blend). No text.

### D. `dreamy` (ref 5: colour/aesthetic edit)
- Long holds (3–7 s), car-window shots, fur coats, a split-screen with a circular mask.
- Grade: **pink/magenta wash**, soft glow, **letterbox bars** (cinematic).
- Text: a big **script/serif title** (artist name) with a small "color by" credit.

### E. `vintage` (added on request: "a more vintage aesthetic")
- Looks like an old film or camcorder tape: 18 fps cadence, gate weave, flicker, lifted warm blacks,
  yellowed highlights, a red-orange glow (halation) around lights, heavy grain, dust and scratches.
- 3:4 frame, with an orange date stamp in the bottom-right corner like a cheap digital camera.
- An orange light-leak burn replaces the white flash on the drop and on accent shots.

## 3. Editing rules I'll follow

1. **Pick the music section first.** Take the hook or a hard verse. The edit lasts as long as that section (10–25 s by default).
2. **Map the energy.** Quiet part → 2–4 beats per shot, slow drift. Drop → 1 beat per shot, plus flash/zoom on downbeats and a half-beat stutter every 4–8 bars.
3. **Cut on the beat, every time.** Shot changes snap to the detected beat grid.
4. **Hide faces, show shapes.** Pick shadowy, backlit, back-turned, through-the-window moments. Avoid bright, flat, smiling footage in `eerie`.
5. **One colour family per edit.** Crush the blacks, desaturate, tint, add grain and vignette.
6. **Subtitles follow the vocal word by word.** Lowercase, censored swears, phrases of 6–12 words, cleared at phrase ends.
7. **End hard.** Cut on the last beat of the phrase, or slow into one held shot. No long fade.

## 4. Tooling

`edit.py` in this folder runs these rules automatically. See `README.md`.
