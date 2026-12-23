"""Phase 2: Kokoro 0.9.4 voice synthesis, cumulative token timings, and FFmpeg mastering."""

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
import numpy as np
import soundfile as sf

SAMPLE_RATE = 24000
_PIPELINE_CACHE: dict[str, Any] = {}

PUNCT_ONLY_RE = re.compile(r"^[\.,!\?;:\"'”’\)\]\—\-…]+$")


def get_ffmpeg_exe() -> str:
    """Return system ffmpeg if available, else imageio_ffmpeg binary."""
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def get_pipeline(lang_code: str = "a"):
    """Return a cached KPipeline instance."""
    if lang_code not in _PIPELINE_CACHE:
        from kokoro import KPipeline
        _PIPELINE_CACHE[lang_code] = KPipeline(lang_code=lang_code, repo_id="hexgrad/Kokoro-82M")
    return _PIPELINE_CACHE[lang_code]


def resolve_voice(pipeline, preset: str = "am_michael"):
    """
    Resolve voice preset to either a voice name or blended tensor.
    Default is pure 'am_michael'. Supports locked 'verlo_deep' blend.
    """
    if preset == "michael_lewis_blend":
        v1 = pipeline.load_voice("am_michael")
        v2 = pipeline.load_voice("bm_lewis")
        return 0.7 * v1 + 0.3 * v2
    if preset in ("verlo_deep", "VERLO_Voice_B_Deeper_Kokoro"):
        v1 = pipeline.load_voice("am_michael")
        v2 = pipeline.load_voice("bm_george")
        return 0.50 * v1 + 0.50 * v2
    return preset


def extract_chunk_words(
    tokens: list[Any] | None,
    offset_sec: float,
    chunk_duration: float,
) -> list[dict[str, Any]]:
    """
    Convert Kokoro MToken list into word-level timings with cumulative offset.
    - Handles None start_ts / end_ts safely.
    - Attaches standalone punctuation tokens to the previous word.
    """
    words: list[dict[str, Any]] = []
    if not tokens:
        return words

    last_end = offset_sec
    for tok in tokens:
        raw_text = (getattr(tok, "text", "") or "").strip()
        if not raw_text:
            continue

        t_start = getattr(tok, "start_ts", None)
        t_end = getattr(tok, "end_ts", None)

        abs_start = (offset_sec + float(t_start)) if t_start is not None else last_end
        abs_end = (offset_sec + float(t_end)) if t_end is not None else max(abs_start + 0.05, last_end)
        abs_end = min(offset_sec + chunk_duration, max(abs_start, abs_end))

        # Attach punctuation-only tokens to the previous word
        if PUNCT_ONLY_RE.match(raw_text) and words:
            words[-1]["word"] += raw_text
            if t_end is not None:
                words[-1]["end"] = round(max(words[-1]["end"], abs_end), 3)
            last_end = words[-1]["end"]
            continue

        words.append({
            "word": raw_text,
            "start": round(abs_start, 3),
            "end": round(abs_end, 3),
        })
        last_end = abs_end

    return words


def master_audio(raw_wav: Path, mastered_wav: Path) -> Path:
    """
    Apply broadcast vocal mastering via FFmpeg:
    highpass 85 Hz, +2.5 dB @ 180 Hz, +3 dB @ 3.5 kHz, compressor, limiter.
    """
    ffmpeg = get_ffmpeg_exe()
    af = (
        "highpass=f=85,"
        "equalizer=f=180:t=q:w=1.2:g=2.5,"
        "equalizer=f=3200:t=q:w=1.4:g=3.5,"
        "acompressor=threshold=-16dB:ratio=3.0:attack=5:release=60,"
        "alimiter=limit=0.92"
    )
    subprocess.run(
        [ffmpeg, "-y", "-i", str(raw_wav), "-af", af, str(mastered_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return mastered_wav


def _trim_segment_silence(
    audio_np: np.ndarray,
    words: list[dict[str, Any]],
    seg_start: float,
    sample_rate: int = SAMPLE_RATE,
    threshold: float = 0.008,
    keep_pad_sec: float = 0.045,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """
    Trim leading and trailing dead air from a single TTS segment BEFORE concatenation,
    shifting word timestamps by the exact leading trim so captions stay 100% locked.
    """
    if audio_np.size == 0:
        return audio_np, words
    orig_dur = len(audio_np) / float(sample_rate)
    if orig_dur < 0.15:
        return audio_np, words

    active = np.flatnonzero(np.abs(audio_np) >= threshold)
    if active.size == 0:
        return audio_np, words

    pad = int(keep_pad_sec * sample_rate)
    start_idx = max(0, int(active[0]) - pad)
    end_idx = min(len(audio_np), int(active[-1]) + 1 + pad)
    if end_idx - start_idx < int(0.10 * sample_rate):
        return audio_np, words

    trimmed = audio_np[start_idx:end_idx]
    lead_trim_sec = start_idx / float(sample_rate)
    new_dur = len(trimmed) / float(sample_rate)
    seg_end = seg_start + new_dur

    shifted: list[dict[str, Any]] = []
    for w in words:
        ws = float(w["start"]) - lead_trim_sec
        we = float(w["end"]) - lead_trim_sec
        ws = max(seg_start, min(seg_end, ws))
        we = max(ws, min(seg_end, we))
        shifted.append({
            **w,
            "start": round(ws, 3),
            "end": round(we, 3),
        })
    return trimmed, shifted


def synthesize_text_segments(
    segments: list[str],
    output_dir: Path,
    *,
    voice_preset: str = "am_michael",
    speed: float = 1.11,
    pipeline=None,
    trim_silence: bool = True,
) -> dict[str, Any]:
    """
    Synthesize an ordered list of narration segments (e.g. hook + scenes).
    Returns raw_wav, mastered_wav, total duration, word timings, and per-segment timings.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    pipe = pipeline or get_pipeline("a")
    voice_arg = resolve_voice(pipe, voice_preset)

    all_audio: list[np.ndarray] = []
    all_words: list[dict[str, Any]] = []
    segment_timings: list[dict[str, Any]] = []
    cumulative_sec = 0.0

    for seg_idx, text in enumerate(segments):
        clean_text = (text or "").strip()
        if not clean_text:
            continue

        seg_start = cumulative_sec
        seg_chunks: list[np.ndarray] = []
        seg_words: list[dict[str, Any]] = []
        seg_offset = seg_start
        for result in pipe(clean_text, voice=voice_arg, speed=speed, split_pattern=r"\n+"):
            if result.audio is None:
                continue
            audio_np = result.audio.detach().cpu().numpy().astype(np.float32)
            chunk_dur = len(audio_np) / float(SAMPLE_RATE)
            chunk_words = extract_chunk_words(result.tokens, seg_offset, chunk_dur)
            seg_words.extend(chunk_words)
            seg_chunks.append(audio_np)
            seg_offset += chunk_dur

        if not seg_chunks:
            continue

        seg_audio = np.concatenate(seg_chunks)
        if trim_silence:
            seg_audio, seg_words = _trim_segment_silence(seg_audio, seg_words, seg_start, SAMPLE_RATE)

        seg_dur = len(seg_audio) / float(SAMPLE_RATE)
        all_audio.append(seg_audio)
        all_words.extend(seg_words)
        cumulative_sec += seg_dur

        segment_timings.append({
            "index": seg_idx,
            "start": round(seg_start, 3),
            "end": round(cumulative_sec, 3),
        })

    if not all_audio:
        raise ValueError("No audio generated from provided narration segments.")

    combined = np.concatenate(all_audio)
    raw_wav = output_dir / "voice_raw.wav"
    mastered_wav = output_dir / "voice_mastered.wav"
    sf.write(str(raw_wav), combined, SAMPLE_RATE)
    master_audio(raw_wav, mastered_wav)

    return {
        "raw_wav": raw_wav,
        "mastered_wav": mastered_wav,
        "sample_rate": SAMPLE_RATE,
        "duration_sec": round(cumulative_sec, 3),
        "words": all_words,
        "segment_timings": segment_timings,
    }


def synthesize_script(
    script_json: dict[str, Any],
    output_dir: Path,
    *,
    voice_preset: str = "am_michael",
    speed: float = 1.11,
    pipeline=None,
) -> dict[str, Any]:
    """Synthesize a structured script JSON (hook + scenes[].narration) with hook-dedup guard."""
    import re

    segments: list[str] = []
    hook = (script_json.get("hook") or "").strip()
    if hook:
        segments.append(hook)
    hook_words = set(re.findall(r"[a-z0-9]+", hook.lower()))
    for idx, scene in enumerate(script_json.get("scenes", [])):
        narr = (scene.get("narration") or "").strip()
        if idx == 0 and hook and narr:
            # Strip repeated opening hook sentence so the narrator never speaks the same line twice
            if narr.lower().startswith(hook.lower()):
                narr = narr[len(hook):].lstrip(" .,-—:;!?")
            else:
                parts = re.split(r"(?<=[.!?])\s+", narr, maxsplit=1)
                first_words = set(re.findall(r"[a-z0-9]+", parts[0].lower()))
                if hook_words and first_words and (len(hook_words & first_words) / max(1, len(hook_words)) >= 0.65):
                    narr = parts[1].strip() if len(parts) > 1 else ""
        if narr:
            segments.append(narr)

    return synthesize_text_segments(
        segments,
        output_dir,
        voice_preset=voice_preset,
        speed=speed,
        pipeline=pipeline,
    )


