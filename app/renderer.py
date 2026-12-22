"""Phase 3: Deterministic Playwright CDP JPEG renderer + H.264 High export."""

import base64
import json
import subprocess
from pathlib import Path
from typing import Any
try:
    from playwright.sync_api import sync_playwright
except ImportError:  # Lightweight web-only deployment (Render)
    sync_playwright = None
from app.voice import get_ffmpeg_exe

STAGE_HTML = Path(__file__).resolve().parent / "render_templates" / "stage.html"
FPS = 30
WIDTH = 1080
HEIGHT = 1920


def _launch_browser(p):
    """Launch bundled Chromium if installed, else fall back to Edge on Windows dev."""
    launch_args = [
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-webgl",
        "--no-sandbox",
    ]
    try:
        return p.chromium.launch(headless=True, args=launch_args)
    except Exception:
        return p.chromium.launch(channel="msedge", headless=True, args=launch_args)


def capture_frame_jpeg(page, cdp, timestamp: float) -> bytes:
    """Evaluate window.renderAt(t), wait for paint, and capture JPEG q=92 via CDP."""
    page.evaluate(
        f"() => new Promise(r => {{ window.renderAt({timestamp:.6f}); requestAnimationFrame(() => r()); }})"
    )
    res = cdp.send(
        "Page.captureScreenshot",
        {"format": "jpeg", "quality": 92},
    )
    return base64.b64decode(res["data"])


def prepare_stage(
    page,
    payload: dict[str, Any],
    *,
    stage_html: Path = STAGE_HTML,
) -> None:
    """Load local stage HTML, inject payload, and wait for fonts/images before frame 0."""
    page.goto(stage_html.as_uri(), wait_until="load")
    page.evaluate(f"window.initScene({json.dumps(payload)})")
    page.evaluate(
        """async () => {
            if (window.__PRELOAD_PROMISE) {
                try { await window.__PRELOAD_PROMISE; } catch (e) {}
            }
            await document.fonts.ready;
            const imgs = Array.from(document.images);
            await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(r => { img.onload = r; img.onerror = r; })));
        }"""
    )


def render_video_mp4(
    payload: dict[str, Any],
    audio_wav: Path,
    output_mp4: Path,
    *,
    fps: int = FPS,
    stage_html: Path = STAGE_HTML,
) -> Path:
    """
    Render deterministic HTML5/SVG frames via CDP JPEG pipe into FFmpeg,
    mux with normalized stereo audio, and export H.264 High MP4.
    """
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    duration = float(payload["duration"])
    total_frames = int(round(duration * fps))

    cmd = [
        ffmpeg, "-y",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "libx264",
        "-profile:v", "high",
        "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-g", "60",
        "-flags", "+cgop",
        "-preset", "veryfast",
        "-crf", "19",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        str(output_mp4),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            browser = _launch_browser(p)
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            cdp = page.context.new_cdp_session(page)
            prepare_stage(page, payload, stage_html=stage_html)

            import time as _time
            _t0 = _time.monotonic()
            for frame_idx in range(total_frames):
                t = frame_idx / float(fps)
                jpeg_bytes = capture_frame_jpeg(page, cdp, t)
                proc.stdin.write(jpeg_bytes)
                if (frame_idx + 1) % 150 == 0 or (frame_idx + 1) == total_frames:
                    el = max(0.01, _time.monotonic() - _t0)
                    print(
                        f"  [Render] {frame_idx+1}/{total_frames} frames "
                        f"({(frame_idx+1)/el:.1f} fps)",
                        flush=True,
                    )

            browser.close()
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
            proc.stdin = None

    _, stderr_bytes = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {stderr_bytes.decode('utf-8', errors='ignore')[-500:]}")
    return output_mp4



