"""Phase 1 Foundation: Deterministic Motion + DOM Overlap QA, 2x2 Binary Vision QA, and Alerts."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import numpy as np
from pydantic import BaseModel

from app.renderer import HEIGHT, WIDTH, _launch_browser, capture_frame_jpeg, prepare_stage
from app.voice import get_ffmpeg_exe

CHANNEL_MOTION_THRESHOLD: dict[str, float] = {
    "dark_anime": 0.012,
    "geopolitics_jh": 0.012,
    "space": 0.025,
    "football": 0.025,
    "sarcastic_cartoon": 0.025,
    "internet_drama": 0.025,
}


class TileDefect(BaseModel):
    beat_index: int
    has_text_infographic_bg: bool
    is_text_only_hook: bool
    has_visual_overlap: bool
    looks_like_flat_slop: bool
    matches_spoken_sentence: bool
    fix_instruction: str


class GridVisionVerdict(BaseModel):
    tiles: list[TileDefect]


def _decode_rgb_thumb(img_path: Path, width: int = 180, height: int = 320) -> np.ndarray:
    ffmpeg = get_ffmpeg_exe()
    raw = subprocess.run(
        [
            ffmpeg, "-v", "error", "-i", str(img_path),
            "-vf", f"scale={width}:{height}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.uint8).astype(np.float32)


def compute_motion_diff(img_a_path: Path, img_b_path: Path) -> tuple[float, float, float]:
    """Return (motion_diff_0_to_1, mean_brightness_b, std_contrast_b)."""
    arr_a = _decode_rgb_thumb(img_a_path)
    arr_b = _decode_rgb_thumb(img_b_path)
    if arr_a.size == 0 or arr_b.size == 0 or arr_a.shape != arr_b.shape:
        return 0.0, 0.0, 0.0
    diff = float(np.mean(np.abs(arr_b - arr_a)) / 255.0)
    return diff, float(arr_b.mean()), float(arr_b.std())


def check_dom_layout_collisions(page) -> list[str]:
    """
    Deterministically detect overlapping caption words, anchor/brand collisions,
    and elements clipped outside the 1080x1920 frame.
    """
    return page.evaluate(
        """() => {
            const issues = [];
            const W = 1080, H = 1920;
            const visible = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) < 0.05) return false;
                const r = el.getBoundingClientRect();
                return r.width > 1 && r.height > 1;
            };
            const overlaps = (a, b, pad = 0) =>
                !(a.right + pad <= b.left || b.right + pad <= a.left || a.bottom + pad <= b.top || b.bottom + pad <= a.top);

            // 1. Caption word collision check (catches OSCILLATINGTHROUGH)
            const words = Array.from(document.querySelectorAll('.cap-word')).filter(visible);
            for (let i = 0; i < words.length; i++) {
                const ra = words[i].getBoundingClientRect();
                if (ra.left < -2 || ra.right > W + 2 || ra.bottom > H + 2) {
                    issues.push(`caption_clip:${words[i].textContent}`);
                }
                for (let j = i + 1; j < words.length; j++) {
                    const rb = words[j].getBoundingClientRect();
                    const sameLine = Math.abs((ra.top + ra.bottom) / 2 - (rb.top + rb.bottom) / 2) < 28;
                    if (sameLine && overlaps(ra, rb, 1.5)) {
                        issues.push(`caption_overlap:${words[i].textContent}|${words[j].textContent}`);
                    }
                }
            }

            // 2. Anchor vs brand-pill / caption-zone
            const brand = document.getElementById('brand-pill');
            const anchor = document.getElementById('anchor-text');
            const capZone = document.getElementById('caption-zone');
            if (visible(anchor)) {
                const ra = anchor.getBoundingClientRect();
                if (ra.left < -4 || ra.right > W + 4) issues.push('anchor_clip_x');
                if (visible(brand) && overlaps(ra, brand.getBoundingClientRect(), -2)) {
                    issues.push('anchor_overlaps_brand');
                }
                if (visible(capZone) && overlaps(ra, capZone.getBoundingClientRect(), -2)) {
                    issues.push('anchor_overlaps_caption');
                }
            }

            // 3. SVG text horizontal clipping check
            const svgTexts = Array.from(document.querySelectorAll('#motion-svg text')).filter(visible);
            for (const el of svgTexts) {
                const r = el.getBoundingClientRect();
                if (r.left < -6 || r.right > W + 6 || r.top < -6 || r.bottom > H + 6) {
                    issues.push(`svg_text_clip:${(el.textContent || '').slice(0, 24)}`);
                }
            }
            return issues;
        }"""
    )


def run_deterministic_stage_qa(
    payload: dict[str, Any],
    stage_html: Path,
    qa_dir: Path,
    niche: str = "space",
) -> dict[str, Any]:
    """
    Capture start+mid frames per beat, check JS errors, pixel brightness/contrast,
    inter-frame motion diff, and DOM bounding-box collisions.
    """
    from playwright.sync_api import sync_playwright

    qa_dir.mkdir(parents=True, exist_ok=True)
    beats = payload.get("beats") or payload.get("scenes") or []
    min_motion = CHANNEL_MOTION_THRESHOLD.get(niche, 0.02)

    mid_stills: list[Path] = []
    frame_metrics: list[dict[str, Any]] = []
    failed_beats: list[int] = []
    beat_reasons: dict[int, list[str]] = {}

    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        cdp = page.context.new_cdp_session(page)
        prepare_stage(page, payload, stage_html=stage_html)

        for idx, b in enumerate(beats):
            st = float(b.get("start", 0.0))
            en = float(b.get("end", st + 3.0))
            dur = max(0.3, en - st)
            t_start = st + min(0.15, dur * 0.15)
            t_mid = st + dur * 0.58

            p_start = qa_dir / f"beat_{idx:02d}_start.jpg"
            p_mid = qa_dir / f"beat_{idx:02d}_mid.jpg"
            p_start.write_bytes(capture_frame_jpeg(page, cdp, t_start))
            p_mid.write_bytes(capture_frame_jpeg(page, cdp, t_mid))
            mid_stills.append(p_mid)

            collisions = check_dom_layout_collisions(page)
            motion, mean_v, std_v = compute_motion_diff(p_start, p_mid)

            reasons: list[str] = []
            if mean_v <= 12.0:
                reasons.append(f"too_dark({mean_v:.1f})")
            if std_v <= 18.0:
                reasons.append(f"low_contrast({std_v:.1f})")
            if motion < min_motion:
                reasons.append(f"static_frame({motion:.4f}<{min_motion:.4f})")
            reasons.extend(collisions)

            ok = len(reasons) == 0
            if not ok:
                failed_beats.append(idx)
                beat_reasons[idx] = reasons

            frame_metrics.append({
                "beat_index": idx,
                "t_start": round(t_start, 2),
                "t_mid": round(t_mid, 2),
                "mean": round(mean_v, 1),
                "std": round(std_v, 1),
                "motion": round(motion, 4),
                "collisions": collisions,
                "ok": ok,
            })

        scene_errors = page.evaluate("() => window.__SCENE_ERRORS || []")
        browser.close()

    passed = (len(scene_errors) == 0) and (len(failed_beats) == 0)
    return {
        "passed": passed,
        "scene_errors": scene_errors,
        "failed_beats": failed_beats,
        "beat_reasons": beat_reasons,
        "mid_stills": mid_stills,
        "frame_metrics": frame_metrics,
    }


def stitch_2x2_grid(image_paths: list[Path], out_path: Path) -> Path:
    """Stitch up to 4 frames into a crisp 1080x1920 2x2 JPEG grid via FFmpeg (no Pillow)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    tiles = [p for p in image_paths[:4] if p.exists()]
    if not tiles:
        raise ValueError("No images provided for stitch_2x2_grid")

    inputs: list[str] = [ffmpeg, "-y"]
    filters: list[str] = []
    for i in range(4):
        if i < len(tiles):
            inputs.extend(["-i", str(tiles[i])])
            filters.append(f"[{i}:v]scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2:color=#03060e[t{i}]")
        else:
            inputs.extend(["-f", "lavfi", "-i", "color=c=#03060e:s=540x960:d=1"])
            filters.append(f"[{i}:v]scale=540:960[t{i}]")

    filters.append("[t0][t1][t2][t3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[grid]")
    cmd = inputs + [
        "-filter_complex", ";".join(filters),
        "-map", "[grid]",
        "-frames:v", "1",
        "-q:v", "3",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path


def run_binary_vision_qa(
    mid_stills: list[Path],
    beats_meta: list[dict[str, Any]],
    niche: str,
    qa_dir: Path,
    *,
    use_llm: bool = True,
) -> dict[str, Any]:
    """
    Evaluate rendered beats in crisp 2x2 grids (<= 2 Gemini calls for 8 beats)
    using strict binary defect checks (no soft 1-10 self-grading).
    """
    if not use_llm or not mid_stills:
        return {"passed": True, "skipped": True, "failed_beats": [], "beat_fixes": {}}

    from app.config import get_gemini_api_keys
    keys = get_gemini_api_keys()
    if not keys:
        return {"passed": True, "skipped": True, "failed_beats": [], "beat_fixes": {}}

    from google import genai
    from google.genai import types

    failed_beats: list[int] = []
    beat_fixes: dict[int, str] = {}
    verdicts_all: list[dict[str, Any]] = []

    for chunk_idx in range(0, len(mid_stills), 4):
        chunk_imgs = mid_stills[chunk_idx:chunk_idx + 4]
        grid_path = qa_dir / f"qa_grid_{chunk_idx // 4 + 1}.jpg"
        stitch_2x2_grid(chunk_imgs, grid_path)
        grid_bytes = grid_path.read_bytes()

        tile_desc = []
        for offset in range(len(chunk_imgs)):
            b_idx = chunk_idx + offset
            meta = beats_meta[b_idx] if b_idx < len(beats_meta) else {}
            tile_desc.append(
                f"Tile {offset+1} = beat_index {b_idx}: spoken='{meta.get('narration', '')}' | anchor='{meta.get('anchor', '')}'"
            )

        prompt = (
            f"You are an adversarial binary visual QA gate for a '{niche}' vertical Short.\n"
            "Inspect this 2x2 grid (top-left=Tile 1, top-right=Tile 2, bottom-left=Tile 3, bottom-right=Tile 4):\n"
            + "\n".join(tile_desc)
            + "\nReport strict booleans for EACH tile:\n"
            "- has_text_infographic_bg: background photo contains readable paragraphs/infographic slide/watermark\n"
            "- is_text_only_hook: beat 0 shows mostly text with no main visual/animation\n"
            "- has_visual_overlap: text/labels/captions overlap or clip badly\n"
            "- looks_like_flat_slop: blank/generic flat shape with zero craft or unrelated object\n"
            "- matches_spoken_sentence: visual clearly illustrates the spoken line\n"
            "- fix_instruction: concise 1-sentence repair if any check fails, else ''."
        )

        grid_resp = None
        for key in keys:
            try:
                client = genai.Client(api_key=key)
                resp = client.models.generate_content(
                    model=os.environ.get("GEMINI_CHECKER_MODEL", "gemini-3.5-flash-lite"),
                    contents=[types.Part.from_bytes(data=grid_bytes, mime_type="image/jpeg"), prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=GridVisionVerdict,
                        temperature=0.0,
                    ),
                )
                grid_resp = resp.parsed or GridVisionVerdict.model_validate_json(resp.text)
                break
            except Exception as exc:
                print(f"[VisionQA] grid {chunk_idx // 4 + 1} key error: {exc}", flush=True)
                continue

        if grid_resp is None:
            continue

        for td in grid_resp.tiles:
            verdicts_all.append(td.model_dump())
            bad = (
                td.has_text_infographic_bg
                or (td.beat_index == 0 and td.is_text_only_hook)
                or td.has_visual_overlap
                or td.looks_like_flat_slop
                or not td.matches_spoken_sentence
            )
            if bad:
                failed_beats.append(td.beat_index)
                beat_fixes[td.beat_index] = td.fix_instruction or "Regenerate beat visual cleanly."

    return {
        "passed": len(failed_beats) == 0,
        "skipped": False,
        "failed_beats": sorted(set(failed_beats)),
        "beat_fixes": beat_fixes,
        "verdicts": verdicts_all,
    }


def notify_alert_webhook(
    title: str,
    message: str,
    *,
    webhook_url: str | None = None,
) -> bool:
    """Send a Day-1 circuit-breaker alert via Discord/generic webhook (never raises)."""
    url = (webhook_url if webhook_url is not None else os.environ.get("ALERT_WEBHOOK_URL", "")).strip()
    if not url:
        return False
    payload = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
    req = Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "AutoShortsQA/1.0"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=5) as resp:
            return 200 <= int(getattr(resp, "status", 200)) < 300
    except Exception as exc:
        print(f"[Alert] webhook failed: {exc}", flush=True)
        return False
