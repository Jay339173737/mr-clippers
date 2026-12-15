# `@instavidsW` Channel Style Guide (Default — 32M Curiosity-Chain + Stealth Live CTA)

Combines the viral **script, smooth audio, and clean visual pacing** of `iZsm7IaIlD8` (*32.1M views*) with the **Stealth Live-Footage CTA** ending of `3PZhVhDWVrM` (*14K views*).

---

## 1. Script Formula — Curiosity-Chain + Live Ending CTA (`30–59s`)

Instead of answering everything in 15 seconds, chain **2–3 open curiosity questions** so viewers cannot swipe away mid-video:

1. **`0:00–0:04` [Hook Q1]:** State an immediate paradox + crisp question (*"Orcas literally live in the water. So why do keepers specifically prepare ice for them?"*).
2. **`0:04–0:12` [Mini-Answer 1]:** Give the first surprising fact (*"Many ocean animals can't drink seawater directly—orcas are one of them."*).
3. **`0:12–0:18` [Re-Hook Q2]:** Immediately ask the exact follow-up question viewers are thinking (*"So why not just give them fresh water? Wouldn't freezing it be more work?"*) — stops mid-video swipe-off!
4. **`0:18–0:42` [Mini-Answer 2 + Optional Re-Hook Q3]:** Unpack the real reason, then pivot to a second angle (*"But what about orcas in the wild? How do they stay hydrated?"*).
5. **Final `4–6s` [Payoff Twist + Stealth Live CTA]:** Deliver a cute/funny visual payoff + 1 crisp CTA line over **live moving footage** (*"If you didn't know orcas literally eat their water, drop a like."*) and **cut hard `0.20–0.35s` after the last word** (zero end freeze/blur/CTA bar) for seamless looping.

---

## 2. Visual Editing Style (`iZsm7IaIlD8` Clean Variety)

1. **Full-Bleed `fill` Framing + Punchy Grade (`--grade punchy`):**
   - Fill `1080×1920` edge-to-edge (`focus_x`, `focus_y`, `zoom`). Never use a small blurred card unless the user explicitly asks for `card` mode.
2. **New Non-Repeating Visual Every `2.0–2.5s`:**
   - Avoid repeating the same shot back-to-back. Match **every sentence** to fresh, specific footage (`5–15` distinct visual beats per Short).
3. **Clean, Minimal Overlays (Let Footage Shine):**
   - Do **not** clutter faces with mandatory red rings/arrows or banners. Only use `pointer` if highlighting a tiny hidden detail or when the user asks for it.
   - Use playful micro-accents sparingly (e.g., a floating `?` via `sound_label` on a funny animal face, or brief `*CRUNCH..` during a live clip moment).
   - Use `flash` (`0.22s`) + `whoosh` selectively on major scene pivots—do **not** add green `tint` overlays unless explicitly requested.
4. **1-Word Italic Captions (`--preset curiosity`, Default):**
   - **1 word at a time**, bold **italic** white ALL-CAPS (`Poppins ExtraBold`, `68px`, `MarginV=620` ~68% down, `Outline=4`, `Shadow=2`) so captions stay crisp and **never cover the subject's face or mouth**.
   - Use `--preset classic` (`2–3` words, `84px`, `MarginV=800`, `#FFE600` active highlight) only when the user asks for classic big yellow captions.
5. **Retention & Anti-Swipe-Off CTA Rule:**
   - **NEVER freeze, blur, or show a giant `subscribe_cta` bar at the end.** Keep live moving footage right up to the hard cut (`0.20–0.35s` after the final word).
   - `freeze + blur + subscribe_cta` is **only** allowed mid-video right before an unresolved reveal.

---

## 3. Smooth Energetic Audio (`iZsm7IaIlD8` Mix)

- **Consistent, Active Narration (`LRA ~2–4 LU`):** Use brisk conversational delivery (`--silence-dur 0.20 --pad 0.04`), leaving natural `0.2–0.35s` breaths between sentences—zero awkward long dead-air stops.
- **Instant-Hit Music (`--music-lufs -19`):** Leading silence is stripped automatically; light `1.8:1` ducking keeps music energetic and present without burying the voice (`-14 LUFS`).
- **Selective Punchy SFX (`-6` to `-10 dB`):** Place `whoosh`, `flash`, `TING`, `wrong`, or `riser` strictly on key pivots/twists rather than spamming every 2 seconds.

---

## 4. Example `timeline.json` & `overlays.json`

```json
// timeline.json — 2.0-2.5s non-repeating full-bleed cuts, live moving ending
[
  {"path": "clip_ice_pour.mp4",    "start": 0.0,  "end": 2.3,  "src_start": 37.5, "mode": "fill", "motion": "zoom_in"},
  {"path": "clip_beluga_jello.mp4","start": 2.3,  "end": 4.6,  "src_start": 2.0,  "mode": "fill", "motion": "zoom_in"},
  {"path": "clip_wild_orca.mp4",   "start": 4.6,  "end": 7.2,  "src_start": 12.0, "mode": "fill", "motion": "pan_right"},
  {"path": "clip_ice_scoop.mp4",   "start": 7.2,  "end": 9.8,  "src_start": 4.0,  "mode": "fill", "motion": "punch_in"},
  {"path": "clip_fat_seal.mp4",    "start": 9.8,  "end": 12.5, "src_start": 3.0,  "mode": "fill", "motion": "zoom_in"}
]
```

```json
// overlays.json — ultra-clean minimal accents
[
  {"type": "flash", "time": 7.15, "color": "0xFFFFFF", "dur": 0.22},
  {"type": "sound_label", "text": "?", "x": 520, "y": 480, "size": 64, "start": 11.2, "end": 12.4}
]
```
