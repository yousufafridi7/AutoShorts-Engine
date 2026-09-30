"""Phase 3 tests: 3 layouts, Halal sound mix, loudnorm export, ffprobe specs, and frame determinism."""

import json
import shutil
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
from app.renderer import _launch_browser, capture_frame_jpeg, prepare_stage, render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import get_ffmpeg_exe, synthesize_script


def _find_ffprobe() -> str | None:
    sys_probe = shutil.which("ffprobe")
    if sys_probe:
        return sys_probe
    ffmpeg_path = Path(get_ffmpeg_exe())
    candidate = ffmpeg_path.with_name(ffmpeg_path.name.replace("ffmpeg", "ffprobe"))
    return str(candidate) if candidate.exists() else None


def test_frame_determinism_identical_bytes(tmp_path: Path):
    """Rendering the same timestamp t twice must produce byte-identical JPEG frames."""
    payload = {
        "niche": "space",
        "duration": 4.0,
        "words": [{"word": "FAKE", "start": 0.1, "end": 0.8}],
        "scenes": [
            {
                "layout": "scale_bar_counter",
                "start": 0.0,
                "end": 4.0,
                "params": {"label": "FAKE TEST", "target_value": 500, "unit": "X", "subtext": "Scale check"},
            }
        ],
        "safeZones": {"top": 250, "bottom": 450, "right": 160},
        "showSafeZones": False,
    }
    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        cdp = page.context.new_cdp_session(page)
        prepare_stage(page, payload)
        frame_a = capture_frame_jpeg(page, cdp, 1.500)

        # Re-initialize stage and render the exact same timestamp again
        prepare_stage(page, payload)
        frame_b = capture_frame_jpeg(page, cdp, 1.500)
        browser.close()

    assert len(frame_a) > 5000
    assert frame_a == frame_b


def test_full_phase3_render_and_ffprobe_specs(tmp_path: Path):
    """Render 3 layouts + Halal sound mix + two-pass loudnorm and verify export specs."""
    script_json = {
        "hook": "FAKE TEST HOOK: Watch all three layouts!",
        "scenes": [
            {
                "layout": "kinetic_headline",
                "narration": "Layout one introduces the headline cleanly.",
                "params": {"kicker": "TEST", "headline": "THREE LAYOUTS", "subtext": "Deterministic 30fps"},
            },
            {
                "layout": "scale_bar_counter",
                "narration": "Layout two counts up to 999.",
                "params": {"label": "FAKE SCALE", "target_value": 999, "unit": "UNITS", "subtext": "Comparison"},
            },
            {
                "layout": "tactical_pitch_arrow",
                "narration": "Layout three draws a generic football pass.",
                "params": {"headline": "GENERIC PASS", "subtext": "No logos or photos"},
            },
        ],
    }

    voice_res = synthesize_script(script_json, tmp_path / "voice", voice_preset="am_michael", speed=1.06)
    seg_timings = voice_res["segment_timings"]

    # Map hook + 3 scenes onto real audio segment timings
    scenes_payload = [
        {"layout": "kinetic_headline", "start": seg_timings[0]["start"], "end": seg_timings[1]["end"], "params": script_json["scenes"][0]["params"]},
        {"layout": "scale_bar_counter", "start": seg_timings[2]["start"], "end": seg_timings[2]["end"], "params": script_json["scenes"][1]["params"]},
        {"layout": "tactical_pitch_arrow", "start": seg_timings[3]["start"], "end": seg_timings[3]["end"], "params": script_json["scenes"][2]["params"]},
    ]

    mixed_wav = mix_halal_soundtrack(
        voice_res["mastered_wav"],
        tmp_path / "sound",
        niche="football",
        duration=voice_res["duration_sec"],
        scene_starts=[s["start"] for s in scenes_payload],
    )

    out_mp4 = tmp_path / "phase3_output.mp4"
    render_video_mp4(
        {
            "niche": "football",
            "duration": voice_res["duration_sec"],
            "words": voice_res["words"],
            "scenes": scenes_payload,
            "safeZones": {"top": 250, "bottom": 450, "right": 160},
            "showSafeZones": False,
        },
        mixed_wav,
        out_mp4,
    )

    assert out_mp4.exists()
    assert out_mp4.stat().st_size > 100_000

    ffprobe = _find_ffprobe()
    if ffprobe:
        probe = subprocess.run(
            [ffprobe, "-v", "quiet", "-print_format", "json", "-show_streams", str(out_mp4)],
            capture_output=True, text=True, check=True,
        )
        streams = json.loads(probe.stdout)["streams"]
        v = next(s for s in streams if s["codec_type"] == "video")
        a = next(s for s in streams if s["codec_type"] == "audio")
        assert v["width"] == 1080
        assert v["height"] == 1920
        assert v["codec_name"] == "h264"
        assert v["profile"] == "High"
        assert v["pix_fmt"] == "yuv420p"
        assert v["r_frame_rate"] == "30/1"
        assert a["codec_name"] == "aac"
        assert int(a["sample_rate"]) == 48000
        assert int(a["channels"]) == 2
    else:
        # Fallback check via ffmpeg -i stderr if standalone ffprobe binary is absent
        res = subprocess.run([get_ffmpeg_exe(), "-i", str(out_mp4)], capture_output=True, text=True)
        assert "1080x1920" in res.stderr
        assert "h264 (High)" in res.stderr
        assert "yuv420p" in res.stderr
        assert "30 fps" in res.stderr
        assert "aac" in res.stderr
        assert "48000 Hz, stereo" in res.stderr

