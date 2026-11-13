# AutoShorts-Engine

Halal, zero-recurring-cost AI short-form video factory for **Space Facts** and **Football Facts** (YouTube Shorts + Facebook Reels).

## Architecture Overview
- **Voice & Word Timings:** `kokoro==0.9.4` (CPU PyTorch, `am_michael`, cumulative `tokens[].start_ts/end_ts`, no Whisper).
- **Renderer:** Deterministic HTML5/SVG (`window.renderAt(t)`) via Playwright CDP JPEG pipe -> FFmpeg `yuv420p` H.264 High 30fps.
- **Audio:** Voice + FFmpeg-synthesized ambience & SFX only (zero music), two-pass `-14 LUFS` loudnorm.
- **Planner:** Gemini Free Tier (`gemini-2.5-flash` writer + `gemini-2.5-flash-lite` checker) + code-level number/proper-noun verification + 60-video rotation rule.
- **Dashboard:** Flask + SQLite with hashed passwords, CSRF, login rate limiting, optional Personal Take re-render, and weekly ZIP + CSV export.

---

## Local Development (Windows / Linux, Python 3.12)

```powershell
# Activate Python 3.12 venv
.\.venv312\Scripts\Activate.ps1

# Copy env and set GEMINI_API_KEY + SECRET_KEY
copy .env.example .env

# Create owner + reviewer users
.venv312\Scripts\python.exe -m app.cli create-user --username admin --password "strong-password" --role owner
.venv312\Scripts\python.exe -m app.cli create-user --username reviewer --password "friend-password" --role reviewer

# Run Flask dashboard
.venv312\Scripts\python.exe -m app.web

# Run tests
.venv312\Scripts\python.exe -m pytest --basetemp=.pytest_tmp_run -v
```

---

## Production Deployment (Oracle Cloud Always Free ARM64)

Target VM: **Ampere A1 ARM64** (2+ OCPU, 12+ GB RAM), Ubuntu 22.04/24.04 LTS.

### 1. Open Ports 80 & 443 (Oracle Cloud + Instance Firewall)
1. **Oracle Cloud Console:** VCN -> Security Lists -> Default Security List -> Add Ingress Rules for **TCP 80** and **TCP 443** from `0.0.0.0/0`.
2. **Instance OS Firewall (Ubuntu `iptables` / `ufw`):**
   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

### 2. Free Subdomain for HTTPS (Caddy)
Point a free subdomain (e.g. `my-shorts.duckdns.org` or `<PUBLIC_IP>.nip.io`) to your Oracle VM public IP, then set it in `.env`:
```env
FLASK_ENV=production
SECRET_KEY=<long-random-hex-secret>
DOMAIN_NAME=my-shorts.duckdns.org
GEMINI_API_KEY=<your-gemini-free-tier-key>
```

### 3. Build & Start with Docker Compose + Caddy
```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2
git clone <your-repo-url> /opt/autoshorts
cd /opt/autoshorts
cp .env.example .env
# Edit .env with your secrets & DOMAIN_NAME

docker compose --profile prod up -d --build
```

Create your dashboard users inside the running container:
```bash
docker exec -it autoshorts_web python -m app.cli create-user --username yousuf --password "<strong-pass>" --role owner
docker exec -it autoshorts_web python -m app.cli create-user --username friend --password "<friend-pass>" --role reviewer
```

### 4. Nightly Database Backup (Off-Server)
Install `rclone` (configured to Google Drive / Backblaze B2 / S3 free tier) and add a nightly cron job (`crontab -e`):
```cron
0 3 * * * APP_DIR=/opt/autoshorts BACKUP_RCLONE_REMOTE="gdrive:autoshorts-backups" /bin/bash /opt/autoshorts/scripts/backup_db.sh >> /var/log/autoshorts_backup.log 2>&1
```

### 5. Restore from Backup
```bash
docker compose --profile prod stop web worker
cp /opt/autoshorts/backups/autoshorts_YYYYMMDD_HHMMSS.db /opt/autoshorts/data/autoshorts.db
docker compose --profile prod start web worker
```

### Troubleshooting
- **Caddy SSL certificate fails:** Verify both Oracle Cloud Security List AND OS `iptables` allow TCP 80/443, and `DOMAIN_NAME` resolves to the VM's public IP (`dig +short $DOMAIN_NAME`).
- **Playwright Chromium crashes in Docker:** Ensure `shm_size: "1gb"` is present on `worker` in `docker-compose.yml`.
- **Rate limit (429) from Gemini:** Worker automatically defers the job without consuming retries and resumes on the next cycle.
- **Local Docker Desktop error ("Virtualization support not detected"):** Enable Intel VT-x / AMD-V in BIOS, or run locally using `.venv312` Python 3.12 directly.

<!-- Verified on Python 3.12 local venv & Oracle ARM64 target -->
<!-- Split Cloud Mode: Render web + GitHub Actions renderer -->
<!-- Target short duration: 40-80 seconds -->
<!-- Viral Idea Engine + Auto-Verify active -->
<!-- Verified Oct 17, 2026 -->








