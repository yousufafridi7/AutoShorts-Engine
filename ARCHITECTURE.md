# AutoShorts-Engine — Production System Architecture & Diagnostic Handoff

**Repository:** `yousufafridi7/AutoShorts-Engine` (Compute & Web App)  
**Vault Storage:** `yousufafridi7/AutoShorts-Vault` (Private Release `storage-v1` hosting SQLite DB + rendered MP4 assets)  
**Web Dashboard:** Deployed on Render (`katana-outreach-agent.onrender.com`, Hobby tier — `SCHEDULE_TZ=America/Los_Angeles`)  
**Render Compute:** GitHub Actions (`.github/workflows/nightly-render.yml`, `ubuntu-latest` 6-channel parallel matrix, daily `21:00 UTC` + manual `workflow_dispatch`)

---

## 1. High-Level Split Infrastructure

To avoid overloading a lightweight web server (and eliminate GPU hosting costs), the system is split across three layers synced through [app/cloud_sync.py](file:///c:/Users/myous/Desktop/AutoShorts-Engine/app/cloud_sync.py):

```
+-------------------------------------------------------------------+
| 1. COMPUTE (GitHub Actions Matrix: 6 Parallel Ubuntu VMs Daily)   |
|    app/cli.py (run-batch) -> app/worker.py                        |
|    Idea Council -> Gemini Storyboard -> Kokoro TTS ->             |
|    Playwright Chromium (Canvas2D + Three.js WebGL) -> FFmpeg H264 |
|    Uploads MP4 assets to Vault + per-channel result JSON          |
|    merge-db job atomically merges results into autoshorts.db      |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| 2. STORAGE VAULT (yousufafridi7/AutoShorts-Vault, storage-v1)     |
|    - autoshorts.db (WAL-safe SQLite snapshot via backup API)      |
|    - Rendered MP4 files (clip_<niche>_<hex>.mp4 / video_<id>.mp4) |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| 3. CONTROL PLANE (Flask Web App: app/web.py on Render / Local)    |
|    - /dashboard : Review queue, approve, reject, revise, schedule |
|    - /calendar  : Month view (PST <-> EST toggle) + FB retry      |
|    - /analytics : Published/scheduled YT & FB view/like sync      |
|    - app/auto_publish.py : YT Data API v3 + Meta Reels 3-phase API|
+-------------------------------------------------------------------+
```

**Render Bandwidth Safeguard:** Render Hobby includes 5 GB/month outbound egress. `app/templates/review.html` sets `preload="none"` on `<video>`, and `/download/weekly` in `app/web.py` blocks ZIP exports when `RENDER` env is active. Heavy reviewing/bulk scheduling can run locally (`python -m app.cli run-web`) against `AutoShorts-Vault` with `0` Render bandwidth usage.

---

## 2. The 6 Channels & Brand Registry (`app/channels.py`)

| Niche Key | Brand | Focus & Format | Voice Preset (`app/voice.py`) |
|---|---|---|---|
| `space` | **ORBX** | Astrophysics & cosmic What-Ifs (`15` scene modules) | `am_michael` (`1.06x`) |
| `football` | **MatchMystery** | 80% 3D Stadium Engineering + 20% Historical/Rule Mysteries (`14` modules) | `am_michael` (`1.06x`) |
| `geopolitics_jh` | **MAPIT** | Wars, conflicts, borders, enclaves & maritime routes (`9` modules) | `verlo_deep` (`0.96x`) |
| `internet_drama` | **CLIPD** | Internet Anarchist investigative creator/scandal downfalls (`10` modules) | `verlo_deep` (`0.98x`) |
| `dark_anime` | **ARCVO** | Dark anime recaps/lore + official AniList stills & chars (`7` modules) | `verlo_deep` (`0.96x`) |
| `sarcastic_cartoon` | **SNARK.** | Deadpan historical blunders & corporate/military fails (`8` modules) | `am_michael` (`1.08x`) |

---

## 3. End-to-End Video Generation Pipeline

### Stage 1: Idea Discovery & Editorial Filtering (`app/idea_council.py`, `app/fact_fetcher.py`, `app/trend_radar.py`)
1. **Harvester (Agent 1):** Gemini-first `generate_viral_ideas(niche)` (3 rotated keys via `GEMINI_API_KEYS` / `GEMINI_API_KEY`) supplemented by curated `EVERGREEN_WIKI_SEEDS`, filtered Reddit vaults, investigative RSS (`OCCRP`, `Bellingcat`, `ProPublica`), and YouTube benchmark RSS.
   - Blocked sources: tabloid/gov press releases (`is_blocked_uncle_source`), routine sports match scores, Linux/kernel CVE security alerts (`_CLIPD_NON_DRAMA_TECH_RE`), and `r/soccer` + Wikimedia Trending for `football`.
2. **Packaging Strategist (Agent 2) & Virality Critic (Agent 3):** Guided by `CHANNEL_EDITORIAL_BRIEFS[niche]`; scores ideas `1–10` and enforces cutoff `>= 8.0` + near-duplicate Jaccard check against SQLite `facts`.
3. **Database Queue (`app/db.py`):** Approved ideas are inserted into `facts` (`status='verified'`). `dark_anime` prioritizes sequential `series_key` / `part_num` ordering; all other channels reserve FIFO.

### Stage 2: Structured Storyboarding (`plan_v3_storyboard` in `app/engines/v3_compiler.py`)
- Uses `gemini-3.5-flash` (fallback `gemini-3.5-flash-lite`) with strict Pydantic schema `V3Storyboard` (`6–7` beats, `8–16` word spoken lines, Beat `0` hook, final beat `...` loop or `Part N+1` CTA on serialized anime).
- Outputs beat metadata: `anchor`, `narration`, `scene_type`, `metric_big`, `left_label`/`right_label`, `outlet`/`headline`, `asset_query`, geographic coordinates (`lon`, `lat`, `start_lon`, `start_lat`, `end_lon`, `end_lat`, `route_vehicle`, `highlight_iso`).

### Stage 3: Voice Synthesis & Word Alignment (`app/voice.py`)
- **TTS Engine:** Local CPU **Kokoro 0.9.4** (`hexgrad/Kokoro-82M`). `verlo_deep` blends `0.5 * am_michael + 0.5 * bm_george`.
- Synthesizes each beat via `synthesize_text_segments`, trims leading/trailing silence (`_trim_segment_silence`), extracts `MToken` word timestamps (`words[]` + `segment_timings[]`), and masters audio with FFmpeg (`highpass=85`, `180Hz +2.5dB`, `3.2kHz +3.5dB`, `acompressor`, `alimiter`).
- Contract returned (`raw_wav`, `mastered_wav`, `duration_sec`, `words`, `segment_timings`) is completely decoupled from TTS engine choice.

### Stage 4: Media Sourcing, Hybrid 2D/3D Compilation & Audio (`app/media_gen.py`, `app/engines/v3_compiler.py`, `app/engines/v3_3d_modules.py`, `app/sound.py`)
- **Zero-Cost Media Sources (`app/media_gen.py`):**
  - `fetch_subject_visual_uri`: Wikipedia REST lead image -> Wikimedia Commons (`800px`) -> Cloudflare Flux (`@cf/black-forest-labs/flux-1-schnell`) **fallback only** when real photos fail purity/availability checks.
  - Purity Gate: Gemini/deterministic validator rejects stock-photo text infographics, watermarks, or off-topic illustrations.
  - `fetch_nasa_space_photo_uri` (NASA Images API), `fetch_anilist_anime_assets` (AniList GraphQL covers/banners/episodes/characters), `fetch_satellite_tiles` (Esri 5x6 orbital imagery + Natural Earth borders).
- **Rendering Engine (`app/render_templates/scene_stage.html` + `three.min.js` + `app/renderer.py`):**
  - **63 scene modules total** across HTML5 Canvas2D/SVG (`orbx_engine`, `matchmystery_engine`, `mapit_engine`, `clipd_engine`, `yami_engine`, `snark_engine`) and **Three.js WebGL** (`v3_3d_modules.py`).
  - **Bespoke + Parametric 3D (`v3_3d_modules.py`):**
    - `MatchMystery`: Continuous 6-stage Toon-3D Stadium Diorama (`bowl_sliding`, `container_modular`, `hover_rotate_dome`, `arch_cantilever`) + `hawkeye_cams_3d`.
    - `MAPIT` (`war_campaign_3d`, `terrain_relief_3d`), `CLIPD` (`drama_web_3d`, `drama_evidence_stage_3d`), `ORBX` (`orbx_custom_3d`), `SNARK.` (`toon_prop_3d`), `ARCVO` (`shrine_domain_3d`): Gemini `generate_tailored_threejs_code` authors per-beat Three.js scripts; deterministic modules/real-photo scenes act as guaranteed fallback.
  - **Capture:** Playwright Headless Chromium (`swiftshader` WebGL on CPU) steps `window.renderAt(t)` at `30 FPS` (`1080x1920`), capturing JPEG `q=92` frames via CDP piped to FFmpeg H.264 High (`-crf 19`, `-pix_fmt yuv420p`) mixed with procedural Halal ambience/SFX normalized to `-14 LUFS` (`app/sound.py`).

### Stage 5: Deterministic + Vision QA (`app/qa_gate.py`) & Publishing (`app/auto_publish.py`)
- **QA:** Playwright checks frame motion diffs, blank/dark frames, and JS/WebGL errors across all beats; Gemini Vision QA inspects a `2x2` still grid before export.
- **Anti-Spam Scheduler (`app/auto_publish.py`):**
  - Daily slots: `14:00` and `20:00` in `SCHEDULE_TZ` (`America/Los_Angeles` PST/PDT), staggered by per-channel minute offset (`0, 5, 10, 15, 20, 25`).
  - 4 hard invariants: minimum `30 min` future buffer (prevents Meta instant-publish), live Facebook Page `scheduled_posts` cross-check, strict max `2 videos / local day / channel`, and minimum `5 hour` separation between any two scheduled posts on a channel. Partial-platform retries preserve their existing slot.

---

## 4. Known Problems & Root Causes Blocking Viral Reach (For Future Optimization)

1. **Early Channel Spam Throttling (`0` Views on Some Early Videos):**
   Prior to the `64d2a07` 4-layer anti-spam scheduler, burst uploads occurred on Dec 20, Dec 24, and Dec 25 (e.g., 3–9 videos pushed within minutes on FB/YT for `ORBX` and `MatchMystery`). New channels hitting simultaneous duplicate uploads get flagged by YouTube/Meta automated-spam classifiers and throttled out of initial Shorts/Reels test shelves (`0–50` impressions). Clean spacing over 5–14 days is required to rebuild channel trust.

2. **Robotic Voice Cadence & Choppy Per-Beat Flow (`100–300` Views Ceiling):**
   Kokoro-82M is zero-cost and clear, but Shorts audiences recognize synthetic TTS intonation within ~1 second and swipe away. Furthermore, synthesizing and silence-trimming beats independently creates unnatural micro-stops between sentences rather than continuous storytelling momentum with emotional rises/drops.

3. **Slow Visual Pacing (`~5–6s` per Beat vs. `1.5–2.5s` Micro-Cuts):**
   Current storyboards average `6–7` beats over `34–42` seconds (~`5–6s` per scene). Viral retention channels (`ZackDFilms`, `Oopsie`, `Johnny Harris`, `Internet Anarchist`) trigger a visual shift, camera snap, prop entry, or cutout pop every `1.5–2.5` seconds (`14–18` visual beats per Short).

4. **One-Shot LLM Three.js Geometry Quality (`Basic Primitives` vs. `Rich 3D Assets`):**
   Generating raw Three.js code from a single Gemini prompt on CPU runners frequently yields primitive boxes/cylinders (`war_campaign_3d` or abstract slabs) rather than recognizable detailed models. **Recommended fix (no repo split needed):** load lightweight pre-vetted `.glb` 3D models (`GLTFLoader` for ships, jets, buildings, stadiums, trophies, characters) combined with custom Three.js Toon shaders, or offload short key 3D clips to GPU workers. (Splitting into 6 GitHub repos provides **zero** extra compute power because GitHub Actions `nightly-render.yml` already spins up 6 separate parallel runner VMs.)

5. **Entity Disambiguation & Media Mismatches:**
   Short entity queries without context occasionally hit Wikipedia disambiguation pages (e.g., `"Billy Mitchell"` resolving to WW1 General Billy Mitchell instead of `Billy Mitchell (gamer)`) or loose Wikimedia keyword matches. Disambiguation hints and strict person/place verification should be enforced upstream in storyboard validation.

6. **YouTube Data API v3 Quota Ceiling & Partial Scheduling:**
   YouTube Data API v3 default project quota (`10,000 units/day`) caps uploads around `~6–8` Shorts/day total across all 6 channels. Batch-scheduling `>8` videos in one day leaves excess rows half-scheduled (`fb=1, yt=0`) until quota resets the next day (already safe against double-booking via partial-retry slot locking).
