# AutoShorts-Engine — Project State (Open Alone in Window 1)

Standalone 6-channel Shorts automation project. **Completely separated from `FernDoc-Engine` (Monolith long-form).**

## Repositories & Live Services
- **Compute Repo (Public):** `yousufafridi7/AutoShorts-Engine` (`main` @ `3b22f26`+)
- **Private Vault Storage:** `yousufafridi7/AutoShorts-Vault` (release tag `storage-v1`)
- **Dashboard (Render):** `https://katana-outreach-agent.onrender.com` (service `srv-dblg0vk9v7es739u6j9g`)
  - Env var set: **`SCHEDULE_TZ=America/Los_Angeles`** (`2 PM & 8 PM PST = 22:00Z / 04:00Z` winter; `PDT = 21:00Z / 03:00Z` summer; override to `America/Toronto` for EST/EDT).
- **GitHub Actions Secrets (names only):** `GEMINI_API_KEY` (updated `2026-12-24T06:01:51Z`, supports comma-separated multi-key rotation in `app/config.py:39`), `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `VAULT_STORAGE_REPO`, `VAULT_STORAGE_TOKEN`.

## 6 Channels & Benchmark Parity (`Shorts_Samples_V2` — `44/44` QA Green)
| Niche Key | Brand | Modules |
|---|---|---|
| `space` | `ORBX` | 10 (`orbx_engine.py` / `scene_coder.py` V3 physics diagrams restored) |
| `football` | `MatchMystery` | 7 (`drawTacticalPlayer` + `drawScoreBug` + `magnifier_proof_card`) |
| `geopolitics_jh` | `MAPIT` | 6 (`enclave_micro_map` + magnifier pop-off + yellow strips) |
| `internet_drama` | `CLIPD` | 8 (`crossed_vs_comparison`, sliding receipts, `wealth_cube_scale`) |
| `dark_anime` | `ARCVO` | 6 (dual character panels + `PART X NEXT → FOLLOW`) |
| `sarcastic_cartoon` | `SNARK.` | 7 (`planet_arc_voyage`, center divider, confetti outro) |

## Verified Recent Fixes
- **`45634fe`**: Full `Shorts_Samples_V2` benchmark parity (`44/44` deterministic scene modules pass Playwright QA).
- **`8fc9c41`**: DST-safe `ZoneInfo` scheduler in `app/auto_publish.py` (`DAILY_SLOTS_LOCAL = (14, 20)`, 30-min future buffer, zero double-booking per `(local_date, local_hour)`, strict max 2/local day cap, legacy `NULL` slot accounting) + `sync_db_if_stale(ttl_sec=0)` in `app/web.py`.
- **`c5c63d9`**: Guarded `json.loads` for empty/invalid `file_paths` in `app/cli.py` `finally:` block.
- **`3b22f26`**: WAL-safe `app/cloud_sync.py` (`_SYNC_LOCK`, stale `-wal`/`-shm` cleanup before DB replace, `sqlite3.Connection.backup()` snapshot upload, `_LAST_REMOTE_TS` update) + `auto_schedule_lock` in `app/web.py`.
- **Vault DB Repaired:** Corrupted row `#402` (from pre-`3b22f26` WAL replay bug) excised, indexes rebuilt, `VACUUM` + **`PRAGMA integrity_check == ['ok']`**.
- **`044196d`+**: Added interactive **Posting Calendar** (`/calendar`, month grid + Canada `EST/EDT` ↔ `PST` switch + `+ RETRY FB`) and **Posted-Only Analytics** (`/analytics`, YT/FB + 6-channel switches, live FB Reel stats & public YT stats fallback).
- **Latest Workflow Run:** `51523948734` — **`6/6` + `merge-db` 100% success** with updated `GEMINI_API_KEY`.
- **Latest Checked Vault Counts:** `approved: 3`, `pending_review: 13`, `queued: 63`, `scheduled: 21`, `DUPLICATES: 0`.

## Desktop Sample Archive
- `C:\Users\myous\Desktop\AutoShorts-Samples\`
  - `Shorts_Samples_V2\` (official benchmark)
  - `Shorts_Samples_V3_Upgraded\`
  - `Shorts_Samples_4Ch\`

## Commands (Windows PowerShell 5.1)
- Run tests: `.\.venv312\Scripts\python.exe -m pytest tests/test_phase9_multichannel.py tests/test_cloud_sync.py -q`
- Never commit/print API keys or tokens.
