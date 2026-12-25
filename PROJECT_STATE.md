# AutoShorts-Engine — Project State (Open Alone in Window 1)

Standalone 6-channel Shorts automation project. **Completely separated from `FernDoc-Engine` (Monolith long-form).**

## Repositories & Live Services
- **Compute Repo (Public):** `yousufafridi7/AutoShorts-Engine` (`main` @ `d98e8b4`+)
- **Private Vault Storage:** `yousufafridi7/AutoShorts-Vault` (release tag `storage-v1`, holds `autoshorts.db` + all rendered MP4s)
- **Dashboard (Render):** `https://katana-outreach-agent.onrender.com` (service `srv-dblg0vk9v7es739u6j9g`)
  - Env var set: **`SCHEDULE_TZ=America/Los_Angeles`** (`2 PM & 8 PM PST = 22:00Z / 04:00Z` winter).
  - Bandwidth safeguards (`preload="none"` in `review.html`, `RENDER` cloud guard on `/download/weekly`).
- **GitHub Actions Secrets (names only):** `GEMINI_API_KEY`, `GEMINI_API_KEYS` (all 3 rotated keys synced), `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `VAULT_STORAGE_REPO`, `VAULT_STORAGE_TOKEN`.
- **Nightly Auto-Render Cron:** `.github/workflows/nightly-render.yml` runs daily at `21:00 UTC` (`02:00 AM PKT`), uploads rendered MP4s to `AutoShorts-Vault` (`storage-v1`), and atomically merges into `autoshorts.db`.

## 6 Channels & V3 Zero-Slop Architecture (`61/61` Deterministic Chromium QA Green)
| Niche Key | Brand | Modules | Engine Behavior |
|---|---|---|---|
| `space` | `ORBX` | 15 | 3D physics + `orbx_custom_3d` bespoke Three.js + NASA imagery |
| `football` | `MatchMystery` | 14 | Full 6-stage Oopsie-Style Toon-3D stadium diorama (4 builds) + tactical plays |
| `geopolitics_jh` | `MAPIT` | 8 | Parchment route maps (`plane`/`ship`/`pin`) + satellite popups + tailored 3D |
| `internet_drama` | `CLIPD` | 9 | Real subject visuals (`fetch_subject_visual_uri`) + receipts + crash charts |
| `dark_anime` | `ARCVO` | 7 | Serialized multi-part recaps + AniList art/chars (clean cover framing) |
| `sarcastic_cartoon` | `SNARK.` | 8 | Bold-ink 2D cartoon scenes + tailored 3D props |

## Verified Recent Updates (`e740ebb`..`d98e8b4`)
- **Gemini-First Discovery (`app/idea_council.py`):** `generate_viral_ideas` (3 keys rotated) feeds primary fresh candidates; `r/soccer` & Wikimedia Trending excluded from `football`.
- **Zero-Slop Visuals (`v3_3d_modules.py` + `v3_compiler.py` + `media_gen.py`):** Removed hardcoded 3-brown-cubes & non-jet Harrier fallbacks; added `fetch_subject_visual_uri` (Wikipedia REST -> Commons -> CF Flux fallback), continuous 6-stage `MatchMystery` stadiums, `MAPIT` `"CLAIM A"`/`"ORIGIN"` removal, and `ARCVO` shockwave guard.
- **Tottenham 3D Stadium Slot Swap:** `#564` (`Why Tottenham Built a $1.3B Stadium With 2 Pitches`) scheduled on next `football` slot `2026-12-25T22:05:00Z` (YT + FB + Vault); displaced `#385` moved to `2027-01-01T19:05:00Z`.
- **Latest Workflow Run:** `51799478134` — **all 6 channels + `merge-db` succeeded** (`#565`–`#575` rendered & synced to Vault).
- **Desktop Batch Export:** `C:\Users\myous\Desktop\AutoShorts_V3_Final_Batch\` (10 verified MP4s across all 6 channels).

## Reinstalling Windows Checklist (CRITICAL)
1. **Back up `.env` BEFORE formatting** (`c:\Users\myous\Desktop\AutoShorts-Engine\.env` is gitignored and holds YT/FB OAuth tokens, Gemini/Cloudflare keys, and Vault PAT).
2. Optional local MP4 archives to copy to USB/Drive if wanted: `C:\Users\myous\Desktop\AutoShorts_V3_Final_Batch\` and `C:\Users\myous\Desktop\autoshorts 3d\` (all production videos are already stored in `yousufafridi7/AutoShorts-Vault` release `storage-v1`).
3. After Windows reinstall: `git clone https://github.com/yousufafridi7/AutoShorts-Engine.git`, restore `.env`, install Python 3.12 + `pip install -r requirements.txt` + `playwright install chromium`.

## Commands (Windows PowerShell 5.1)
- Run V3 QA tests: `.\.venv312\Scripts\python.exe -m pytest tests/test_foundation_v3.py tests/test_phase11_idea_council.py tests/test_calendar_analytics.py tests/test_phase5.py -q`
- Never commit/print API keys or tokens.
