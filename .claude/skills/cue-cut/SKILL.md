---
name: cue-cut
description: "Cue Cut" - the user's named video editing style. Edit a vertical talking-head promo video (snooker shop / Immortal Cue / Snok Room style) in the user's saved house style - text behind the head, word-timed subtitles with glowing highlight words, floating dark UI cards, full-screen motion-graphic scenes, B-roll inserts, punch-in zooms, SFX, original (tone-mapped) colours. Use when the user says "Cue Cut" / "style Cue Cut" / "edit guna Cue Cut", or asks to edit a video "style aku / macam video MD Unity / macam Snok Room".
---

# Cue Cut: the user's house video editing style

When the user says **"Cue Cut"** they mean this style. Themes: *Cue Cut Biru* (blue, white MG) and *Cue Cut Gold* (gold, black MG).

The user (Malay speaker, reply in Malay) owns a snooker cue business (Immortal Cue Station, Snok Room). Approved results:
`output/promo_md_unity_disember_FULL.mp4` (blue theme, white motion-graphic (MG) scenes) and
`output/snok_room_grand_opening_FULL.mp4` (gold theme, black MG scenes). Watch a contact sheet of one before you start.

## What the user wants (confirmed preferences)
- **Colours = original RAW look. No filter, no brightening.** iPhone clips are HDR (HLG, bt2020). ALWAYS tone-map:
  `zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p`
  Without it the video looks washed-out and too bright (the user rejected that).
- Theme colour: ask. Blue (`overlay_blue.html`, white MG background) or gold (`overlay_gold.html`, black MG background). Gold suits events and premium content.
- Strong hook in the first second: big text behind the head from frame 0, plus a popping UI element (DM notifications, an invite card).
- A closing/CTA: big text behind the head (shop name), then an end card with the key info (price or date, location, phone).
- Fix Whisper mistakes from context: "A-Motor Queue" = **Immortal Cue**; "Bok Pew Leder" = Box PU Leather; "3 kuarta" = 3/4 jointed. Ask the user about words you are unsure of instead of guessing on screen.
- Send a contact sheet check to yourself before delivering. Deliver the mp4 with SendUserFile, copy it to `output/`, commit and push.

## Style elements (all in the overlay templates)
| Element | Function in template |
|---|---|
| Huge Anton text **behind the subject** (person segmented over it) + small Inter words top-left/right that appear word by word | `bigText` (back layer) + `topWords` |
| Subtitles: wide Archivo caps, white; key word below in a big gradient glow (blue/gold) | `sub` + `hl` (y≈1500/1562 on speaker; y≈1150/1212 on B-roll) |
| Dark glass UI cards with rows that appear on the spoken word, check/x marks, chips (price → PERCUMA), strike-through | `cardWrap`, `rowIn`, `check` |
| Full-screen MG scenes: spaced label + giant gradient Anton word that swaps on keywords + card/list underneath + pill | `mgWrap` (+ sparkles in gold) |
| End card with logo/price/date/location | `endCard` |
| Punch-in zoom slam (+0.09..0.12) when big text lands; B-roll slow push 1.0→1.08; white flash + whoosh on every cut | `compose.py` `SLAMS`, `flash`, SFX section |
| SFX synthesised (whoosh, boom on slams/big numbers, tick on rows, pop on notifications) | `compose.py` |

All timings are in **output seconds after the jump-cut** (see the edit list below). Each element is placed on the word's timestamp.

## Setup (once per container)
```bash
python3 -m venv $VEDIT_DIR/venv && $VEDIT_DIR/venv/bin/pip install -q openai-whisper mediapipe opencv-python-headless
apt-get install -y libegl1 libgles2          # MediaPipe needs EGL
curl -so $VEDIT_DIR/assets/selfie_multiclass.tflite https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite
```
Use `VEDIT_DIR` = the scratchpad. Layout: `src/` (downloads), `assets/` (model, logo, thumbs), `work/` (overlay html + render.js + compose.py, with `assets` symlinked or copied next to the html).
Network: Drive files over 10 MB can't come through the Drive connector. Use the cloud environment **PROMO-DECEMBER** (switch_environment). It allows `drive.usercontent.google.com` and Whisper's model host. Then download with
`curl -sL -o FILE "https://drive.usercontent.google.com/download?id=ID&export=download&confirm=t"` (list the folder with the Drive search tool, `'FOLDERID' in ancestors`).

## Pipeline
1. **Inspect**: ffprobe (duration, rotation, HDR), contact sheet `fps=1/3,tile`, poster or reference image if given.
2. **Transcode main** to `src/main_1080.mp4`: tone-map chain + `fps=30,scale=1080:1920:flags=lanczos`, x264 crf 12, no audio.
3. **Transcribe**: Whisper `medium`, `language='ms'`, `word_timestamps=True`, with an `initial_prompt` listing product names, prices and places.
4. **Edit list (jump cuts)**: keep `[w.start-0.12, w.end+0.22]` for every word, merge gaps < 0.45 s, save `edl.json`. Remap every word time to output time and print it. Write the storyboard from those times.
5. **Track** (for wide or moving shots): `track.py src/main_1080.mp4 track.npy` gives head centre x and head-top y per source frame. `compose.py` uses it to reframe (base zoom 1.15 following the subject) and to slide the back-layer text so it sits ~110 px into the head. For close static shots, set the base zoom to 1.0 and fixed `y` values in `bigText`.
6. **Overlay**: copy a theme template to `work/overlay.html`, rewrite the `back()` and `front()` timelines and the scene functions for the new script. Render test frames first:
   `HTML=overlay.html NODE_PATH=$(npm root -g) node render.js DUR 30 test 45,300,...`, check over a grey background, then render all frames to `work/layers`.
7. **Compose**: edit `compose.py` (`DUR`, `BROLL` [(out_start, out_end, file, in_point)], `SLAMS`, `MG` ranges, SFX times) and run it with `venv/bin/python -I`. Output: `work/final.mp4` (speech cut with 15 ms crossfades, SFX mixed, compressor + limiter).
8. **QA**: build a contact sheet at key times and look at it. Check that big text is really overlapped by the head, that nothing is clipped at the edges, and that text is readable on bright backgrounds. Re-render only the changed frames (`render.js ... idx,idx,...` after deleting those PNGs), then recompose.

## Gotchas
- Render overlays with `omitBackground` PNGs. An empty layer frame is skipped (no file), and compose treats a missing file as no overlay.
- Keep big words ≤ ~10 Anton characters at 250 px (`IMMORTAL CUE` needs ~170 px) or they hit the edges.
- Don't let a card and a subtitle overlap: cards sit at y≈980, subtitles at y≥1500. For on-table action, put the card at the top (y≈250).
- Full render of ~90 s takes ~15 min (4 CPUs). Run it in the background.
- The repo stores outputs in `output/` (files under 100 MB; GitHub warns above 50 MB, which is fine).
