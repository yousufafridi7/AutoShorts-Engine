"""Generate minimal, sharp Logos (1024x1024) and Banners (2560x1440) for ORBX & MatchMystery."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright
from app.renderer import _launch_browser

BRAND_ROOT = Path(r"C:\Users\myous\Desktop\Brand_Kits_Final")
VERLO_REFS = Path(r"C:\Users\myous\Desktop\VERLO_Brand_Refs")

ORBX_LOGO_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:1024px;height:1024px;background:radial-gradient(circle at 50% 42%,#0D1B2A 0%,#050814 68%,#02030A 100%);display:flex;align-items:center;justify-content:center;overflow:hidden;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;position:relative}
.grid{position:absolute;inset:0;background-image:radial-gradient(rgba(56,189,248,0.16) 1.5px,transparent 0);background-size:48px 48px}
svg{position:absolute;inset:0;width:1024px;height:1024px}
.mark{position:relative;z-index:2;text-align:center;margin-top:8px}
.word{font-size:168px;font-weight:900;letter-spacing:14px;color:#F8FAFC;text-shadow:0 0 42px rgba(56,189,248,0.45);padding-left:14px}
.accent{color:#38BDF8}
</style></head><body>
<div class="grid"></div>
<svg viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="orbG" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38BDF8"/>
      <stop offset="55%" stop-color="#0EA5E9"/>
      <stop offset="100%" stop-color="#F59E0B"/>
    </linearGradient>
    <filter id="glow"><feGaussianBlur stdDeviation="12" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <circle cx="512" cy="512" r="345" fill="none" stroke="rgba(56,189,248,0.18)" stroke-width="3"/>
  <circle cx="512" cy="512" r="295" fill="rgba(5,8,20,0.85)" stroke="url(#orbG)" stroke-width="10" filter="url(#glow)"/>
  <ellipse cx="512" cy="512" rx="430" ry="128" fill="none" stroke="url(#orbG)" stroke-width="12" transform="rotate(-18 512 512)" filter="url(#glow)"/>
  <circle cx="842" cy="402" r="24" fill="#F59E0B" stroke="#050814" stroke-width="6"/>
  <circle cx="195" cy="240" r="5" fill="#FFFFFF" opacity="0.8"/>
  <circle cx="805" cy="215" r="4" fill="#38BDF8" opacity="0.9"/>
  <circle cx="240" cy="790" r="4" fill="#FFFFFF" opacity="0.65"/>
  <circle cx="790" cy="770" r="5" fill="#F59E0B" opacity="0.75"/>
</svg>
<div class="mark"><div class="word">ORB<span class="accent">X</span></div></div>
</body></html>"""

ORBX_BANNER_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:2560px;height:1440px;background:radial-gradient(circle at 50% 50%,#0D1B2A 0%,#050814 60%,#010208 100%);display:flex;align-items:center;justify-content:center;overflow:hidden;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;position:relative}
.grid{position:absolute;inset:0;background-image:linear-gradient(rgba(56,189,248,0.06) 1px,transparent 1px),linear-gradient(90deg,rgba(56,189,248,0.06) 1px,transparent 1px);background-size:96px 96px}
svg{position:absolute;inset:0;width:2560px;height:1440px}
.safe{position:relative;z-index:2;text-align:center}
.word{font-size:196px;font-weight:900;letter-spacing:28px;color:#F8FAFC;text-shadow:0 0 60px rgba(56,189,248,0.42);padding-left:28px;line-height:1}
.word span{color:#38BDF8}
.tag{margin-top:26px;font-size:34px;font-weight:700;letter-spacing:12px;color:#F59E0B;text-transform:uppercase;padding-left:12px}
.bar{width:180px;height:6px;background:linear-gradient(90deg,#38BDF8,#F59E0B);margin:28px auto 0;border-radius:99px}
</style></head><body>
<div class="grid"></div>
<svg viewBox="0 0 2560 1440">
  <defs>
    <linearGradient id="bgOrb" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0"/>
      <stop offset="30%" stop-color="#38BDF8" stop-opacity="0.85"/>
      <stop offset="70%" stop-color="#F59E0B" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="#F59E0B" stop-opacity="0"/>
    </linearGradient>
    <filter id="bgGlow"><feGaussianBlur stdDeviation="16" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <ellipse cx="1280" cy="720" rx="1080" ry="260" fill="none" stroke="url(#bgOrb)" stroke-width="8" transform="rotate(-11 1280 720)" filter="url(#bgGlow)"/>
  <circle cx="1280" cy="720" r="460" fill="none" stroke="rgba(56,189,248,0.12)" stroke-width="3" stroke-dasharray="12 12"/>
  <circle cx="2110" cy="542" r="22" fill="#F59E0B" filter="url(#bgGlow)"/>
  <circle cx="420" cy="300" r="4" fill="#FFFFFF" opacity="0.8"/>
  <circle cx="660" cy="1120" r="3.5" fill="#38BDF8" opacity="0.8"/>
  <circle cx="1920" cy="280" r="4.5" fill="#F59E0B" opacity="0.75"/>
  <circle cx="2220" cy="1060" r="3.5" fill="#FFFFFF" opacity="0.7"/>
  <circle cx="280" cy="920" r="5" fill="#38BDF8" opacity="0.5"/>
</svg>
<div class="safe">
  <div class="word">ORB<span>X</span></div>
  <div class="bar"></div>
  <div class="tag">THE COSMOS, DECODED.</div>
</div>
</body></html>"""

MM_LOGO_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:1024px;height:1024px;background:radial-gradient(circle at 50% 42%,#0D2E1E 0%,#05130C 68%,#020805 100%);display:flex;align-items:center;justify-content:center;overflow:hidden;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;position:relative}
svg{position:absolute;inset:0;width:1024px;height:1024px}
.mark{position:relative;z-index:2;text-align:center}
.mono{font-size:250px;font-weight:900;letter-spacing:-12px;color:#F8FAFC;line-height:0.9;text-shadow:0 12px 36px rgba(0,0,0,0.85)}
.mono span{color:#FACC15}
.sub{margin-top:20px;font-size:38px;font-weight:900;letter-spacing:10px;color:#22C55E;padding-left:10px}
</style></head><body>
<svg viewBox="0 0 1024 1024">
  <circle cx="512" cy="512" r="370" fill="rgba(5,19,12,0.82)" stroke="#22C55E" stroke-width="10"/>
  <circle cx="512" cy="512" r="315" fill="none" stroke="rgba(250,204,21,0.35)" stroke-width="4" stroke-dasharray="18 14"/>
  <line x1="512" y1="88" x2="512" y2="176" stroke="#FACC15" stroke-width="12" stroke-linecap="round"/>
  <line x1="512" y1="848" x2="512" y2="936" stroke="#FACC15" stroke-width="12" stroke-linecap="round"/>
  <line x1="88" y1="512" x2="176" y2="512" stroke="#FACC15" stroke-width="12" stroke-linecap="round"/>
  <line x1="848" y1="512" x2="936" y2="512" stroke="#FACC15" stroke-width="12" stroke-linecap="round"/>
</svg>
<div class="mark">
  <div class="mono">M<span>M</span></div>
  <div class="sub">MATCHMYSTERY</div>
</div>
</body></html>"""

MM_BANNER_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:2560px;height:1440px;background:radial-gradient(circle at 50% 48%,#0E3120 0%,#05130C 60%,#020805 100%);display:flex;align-items:center;justify-content:center;overflow:hidden;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;position:relative}
svg{position:absolute;inset:0;width:2560px;height:1440px}
.safe{position:relative;z-index:2;text-align:center}
.word{font-size:154px;font-weight:900;letter-spacing:14px;color:#FFFFFF;text-shadow:0 12px 48px rgba(0,0,0,0.85);padding-left:14px;line-height:1}
.word span{color:#FACC15}
.bar{width:220px;height:7px;background:linear-gradient(90deg,#22C55E,#FACC15);margin:28px auto 0;border-radius:99px}
.tag{margin-top:26px;font-size:34px;font-weight:700;letter-spacing:10px;color:#4ADE80;text-transform:uppercase;padding-left:10px}
</style></head><body>
<svg viewBox="0 0 2560 1440">
  <g stroke="rgba(34,197,94,0.16)" stroke-width="4" fill="none">
    <rect x="260" y="180" width="2040" height="1080" rx="20"/>
    <line x1="1280" y1="180" x2="1280" y2="1260"/>
    <circle cx="1280" cy="720" r="240"/>
    <circle cx="1280" cy="720" r="290" stroke="rgba(250,204,21,0.22)" stroke-dasharray="16 14"/>
    <rect x="260" y="450" width="280" height="540"/>
    <rect x="2020" y="450" width="280" height="540"/>
  </g>
  <polygon points="0,0 420,0 1120,1440 380,1440" fill="rgba(74,222,128,0.06)"/>
  <polygon points="2560,0 2140,0 1440,1440 2180,1440" fill="rgba(250,204,21,0.05)"/>
</svg>
<div class="safe">
  <div class="word">MATCH<span>MYSTERY</span></div>
  <div class="bar"></div>
  <div class="tag">EVERY MATCH HIDES A STORY.</div>
</div>
</body></html>"""


def _render_html_png(page, html: str, width: int, height: int, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    page.set_viewport_size({"width": width, "height": height})
    page.set_content(html, wait_until="load")
    page.screenshot(path=str(out_path))
    print(f"SAVED: {out_path} ({out_path.stat().st_size // 1024} KB)", flush=True)


def main() -> None:
    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": 1024, "height": 1024})
        _render_html_png(page, ORBX_LOGO_HTML, 1024, 1024, BRAND_ROOT / "orbx" / "ORBX_Logo.png")
        _render_html_png(page, ORBX_BANNER_HTML, 2560, 1440, BRAND_ROOT / "orbx" / "ORBX_Banner.png")
        _render_html_png(page, MM_LOGO_HTML, 1024, 1024, BRAND_ROOT / "matchmystery" / "MatchMystery_Logo.png")
        _render_html_png(page, MM_BANNER_HTML, 2560, 1440, BRAND_ROOT / "matchmystery" / "MatchMystery_Banner.png")
        browser.close()

    # Copy existing VERLO logo & banner into Brand_Kits_Final/verlo/ if available
    if VERLO_REFS.exists():
        vdir = BRAND_ROOT / "verlo"
        vdir.mkdir(parents=True, exist_ok=True)
        for item in VERLO_REFS.iterdir():
            low = item.name.lower()
            if item.suffix.lower() in (".png", ".jpg", ".jpeg"):
                if "logo" in low:
                    dst = vdir / f"VERLO_Logo{item.suffix.lower()}"
                    shutil.copy2(item, dst)
                    print(f"COPIED: {dst}", flush=True)
                elif "banner" in low:
                    dst = vdir / f"VERLO_Banner{item.suffix.lower()}"
                    shutil.copy2(item, dst)
                    print(f"COPIED: {dst}", flush=True)


if __name__ == "__main__":
    main()
