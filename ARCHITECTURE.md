# AutoShorts-Engine — Complete System Architecture & Blueprint

**Goal:** Build a 100% Halal, zero-recurring-cost, high-retention AI Short-Form Video Factory for **YouTube Shorts** and **Facebook Reels** across two niches (**Space Facts** & **Football Facts**, 2 posts/day per channel).

---

## 1. Design Philosophy (Why This Works)

- **No Static-Image Slideshows:** Replaces FFmpeg `zoompan` on JPGs with a **deterministic HTML5 / SVG / CSS Motion-Graphics Renderer** (Kurzgesagt-style 2D vectors + Vox-style data cards, counters, trajectories, and parallax).
- **100% Halal Audio:** Zero musical instruments. Combines warm/energetic voice narration + **natural ambience beds** (cosmic wind / stadium crowd murmur) + **beat-synced micro-SFX** (impacts, air whooshes, counter ticks).
- **Zero Recurring API Cost:** Runs fully on local/free open-source models (Kokoro-82M TTS, `faster-whisper`, Playwright + Chromium, FFmpeg).
- **No GPU Required:** Entire pipeline is CPU-deterministic and runs smoothly on **Oracle Cloud Always Free Tier**.

---

## 2. End-to-End 4-Stage Pipeline

```
[1. Script & Scene Planner]  -->  Structured JSON (Narration + Scene Templates + Timings)
            |
            v
[2. Voice & Word Alignment]  -->  Kokoro-82M (blended voice) + FFmpeg Mastering + faster-whisper
            |
            v
[3. Motion-Graphics Render]  -->  Playwright Headless Chromium -> window.renderAt(t) -> FFmpeg H.264
            |
            v
[4. Halal Sound Design Mix]  -->  Voice + Ambience Bed (-22dB) + Beat-Synced SFX -> Final 1080x1920 MP4
```

### Stage 1: Script & Scene JSON Planner
- Outputs a structured JSON rather than raw text:
  - `hook`: 0–3s high-curiosity opener
  - `scenes[]`: list of modular template IDs + parameters (e.g., `stat_counter`, `orbit_compare`, `tactical_pitch`, `vs_split`, `timeline_zoom`)
- **Source:** Built-in curated viral scripts + optional free-tier Gemini API for fresh daily topics.

### Stage 2: Voice & Millisecond Word Sync
- **TTS:** Local **Kokoro-82M** ONNX (`voices.bin` blending, e.g., `70% am_michael + 30% bm_lewis` at `1.12x` speed for warm, energetic delivery).
- **Voice Mastering (FFmpeg):** `highpass=85Hz` -> warmth EQ (`180Hz +2.5dB`) -> vocal presence (`3.5kHz +3dB`) -> `acompressor` -> `alimiter`.
- **Word Alignment:** `faster-whisper` (`tiny.en`, `int8`, CPU) extracts exact start/end timestamps for every spoken word so on-screen captions highlight on the exact frame.

### Stage 3: Deterministic HTML5/SVG Motion Renderer
- Instead of real-time screen recording (which drops frames), each template exposes `window.renderAt(t)`.
- Python steps `t = frame / 30.0`, injects word timestamps + scene data, captures PNG bytes via Playwright, and pipes directly into FFmpeg (`-f image2pipe -vcodec png`).
- **Modular Scene Library (6–8 reusable templates):**
  - *Space:* `planet_reveal`, `scale_bar_counter`, `solar_orbit_swallow`, `timeline_warp`
  - *Football:* `tactical_pitch_arrow`, `player_stat_card`, `score_vs_split`, `trophy_spotlight`

### Stage 4: Halal Sound Design & Final Mux
- **Layer 1 (Voice):** Mastered narration at `0dB` reference.
- **Layer 2 (Ambience Bed):** Niche-matched natural soundscape at `-22dB` (Space = filtered cosmic wind; Football = distant stadium crowd murmur).
- **Layer 3 (Beat-Synced Micro-SFX):** Triggered at exact scene/counter timestamps (hook impact thud, slide whoosh, counter ticks, UI pop).

---

## 3. Infrastructure: Oracle Cloud vs. Google Colab

| Component | Where It Runs | Hardware | Cost |
|---|---|---|---|
| **Web App (Flask), Scheduler, Kokoro TTS, Whisper, Playwright+FFmpeg Renderer, Auto-Uploader** | **Oracle Cloud Always Free Tier** | 4 ARM Ampere OCPUs, 24GB RAM (No GPU) | **\$0/mo (24/7)** |
| **Optional Future Upgrades (Voice Cloning via F5-TTS / Chatterbox, or batch AI B-roll)** | **Google Colab** (batch jobs only, NOT 24/7 server) | T4 (Free) or L4/A100 (Pro: 200 compute units/mo) | **\$0 (Free) or Pro** |

- **Why Oracle Free Tier is Enough:** HTML5/SVG + Kokoro + `tiny.en` Whisper + FFmpeg run entirely on CPU. A 30-second Short renders in ~30–60 seconds on 4 ARM cores.
- **Why Colab is Optional:** Colab disconnects on idle and isn't meant for 24/7 hosting, so the core daily pipeline does **not** depend on it.

---

## 4. Web App & Automation Layer (Phase 2)
- **Web Dashboard:** Niche selector (Space / Football), Topic input or Auto-Pick, Voice preset selector, Live render progress, In-browser video preview, Download & Delete.
- **Auto-Posting (Future):**
  - YouTube Shorts via **YouTube Data API v3** (`google-auth`)
  - Facebook Reels via **Meta Graph API**
  - Cron/Scheduler running on Oracle for 2 posts/day per channel.

---

## 5. Known Risks & Mitigations
1. **Visual Repetitiveness:** Mitigated by building 6–8 distinct parameterized scene templates per niche + dynamic color palettes + varied camera transitions.
2. **Audio Dryness Without Music:** Mitigated by layered ambience beds + micro-SFX on every visual state change.
3. **Render Speed on CPU:** Keep resolution `1080x1920 @ 30fps` (sufficient for Shorts/Reels, 2× faster than 60fps) and reuse a single browser instance across all frames.





