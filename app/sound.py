"""Phase 3: 100% Halal sound design (ambience + SFX) and two-pass -14 LUFS loudnorm."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any
from app.voice import get_ffmpeg_exe


def _write_rounded_sfx(thud: Path, whoosh: Path, pop_click: Path) -> bool:
    """Synthesize warm, rounded (<3.5 kHz) procedural SFX via numpy/scipy (adapted from Nafay3D mix.py)."""
    try:
        import numpy as np
        from scipy import signal
        from scipy.io import wavfile
    except ImportError:
        return False

    sr = 48000
    rng = np.random.default_rng(11)

    def _lp(x: np.ndarray, freq: float) -> np.ndarray:
        b, a = signal.butter(2, min(freq, sr / 2 - 100) / (sr / 2), "low")
        return signal.lfilter(b, a, x)

    def _sweep(f0: float, f1: float, d: float) -> np.ndarray:
        t = np.arange(int(d * sr)) / sr
        f = f0 * (f1 / f0) ** (t / d)
        return np.sin(2 * np.pi * np.cumsum(f) / sr)

    def _save_stereo(path: Path, mono: np.ndarray) -> None:
        clipped = np.clip(mono, -0.95, 0.95)
        pcm = (np.stack([clipped, clipped], axis=-1) * 32767.0).astype(np.int16)
        wavfile.write(str(path), sr, pcm)

    # 1. Rounded warm whoosh (filtered noise sweep from 500Hz -> 2200Hz)
    wd = 0.36
    wn = rng.standard_normal(int(wd * sr))
    lo, hi = _lp(wn, 500.0), _lp(wn, 2200.0)
    k = np.sin(np.pi * np.linspace(0, 1, len(wn)))
    w_sig = (lo * (1.0 - k) + hi * k) * (k ** 1.5)
    w_sig = w_sig / (np.abs(w_sig).max() + 1e-9) * 0.52
    _save_stereo(whoosh, w_sig)

    # 2. Punchy sub-thud (non-musical low-end transient impact)
    td = 0.38
    tn = int(td * sr)
    t_env = np.exp(-np.linspace(0, 6.5, tn))
    t_env[:max(1, int(0.006 * sr))] = np.linspace(0, 1, max(1, int(0.006 * sr)))
    t_sig = _lp(_sweep(125.0, 42.0, td) * t_env, 190.0) * 0.85
    _save_stereo(thud, t_sig)

    # 3. Soft rounded pop (<3 kHz, zero harsh high-end clicks)
    pd = 0.11
    pn = int(pd * sr)
    p_env = np.exp(-np.linspace(0, 6.0, pn))
    p_env[:max(1, int(0.002 * sr))] = np.linspace(0, 1, max(1, int(0.002 * sr)))
    p_sig = _lp(_sweep(560.0, 240.0, pd) * p_env, 3000.0) * 0.68
    _save_stereo(pop_click, p_sig)
    return True


def generate_halal_assets(work_dir: Path, niche: str, duration: float) -> dict[str, Path]:
    """Generate ambience bed and crisp non-musical SFX purely via FFmpeg."""
    sfx_dir = work_dir / "sfx"
    sfx_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    amb = sfx_dir / f"{niche}_ambience.wav"
    thud = sfx_dir / "impact_thud.wav"
    whoosh = sfx_dir / "air_whoosh.wav"
    pop_click = sfx_dir / "pop_click.wav"
    air_riser = sfx_dir / "air_riser.wav"
    tension_drop = sfx_dir / "tension_drop.wav"

    fade_out_st = max(0.3, duration - 0.5)
    if niche == "football":
        # Stadium crowd murmur (filtered pink noise with gentle swell, zero chants/drums)
        amb_af = (
            f"highpass=f=140,lowpass=f=950,tremolo=f=0.45:d=0.35,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.2f}:d=0.4"
        )
        noise_color = "pink"
    elif niche == "dark_anime":
        # Soft night rain / wind (100% non-musical filtered pink noise)
        amb_af = (
            f"highpass=f=420,lowpass=f=3200,tremolo=f=0.18:d=0.25,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_st:.2f}:d=0.5"
        )
        noise_color = "pink"
    elif niche == "geopolitics_jh":
        # Warm low archival room tone
        amb_af = (
            f"lowpass=f=320,highpass=f=60,tremolo=f=0.12:d=0.18,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_st:.2f}:d=0.5"
        )
        noise_color = "brown"
    elif niche in ("sarcastic_cartoon", "internet_drama"):
        # Subtle dry studio room tone (clean voice-forward broadcast)
        amb_af = (
            f"lowpass=f=280,highpass=f=70,volume=0.5,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.2f}:d=0.4"
        )
        noise_color = "brown"
    else:
        # Deep cosmic wind / air rumble
        amb_af = (
            f"lowpass=f=220,highpass=f=38,tremolo=f=0.25:d=0.35,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_st:.2f}:d=0.5"
        )
        noise_color = "brown"

    subprocess.run(
        [
            ffmpeg, "-y", "-f", "lavfi",
            "-i", f"anoisesrc=d={duration:.2f}:c={noise_color}:r=48000:a=0.35",
            "-ac", "2", "-af", amb_af, str(amb),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    used_rounded = _write_rounded_sfx(thud, whoosh, pop_click)
    if not used_rounded:
        subprocess.run(
            [
                ffmpeg, "-y", "-f", "lavfi",
                "-i", "anoisesrc=d=0.40:c=brown:r=48000:a=0.85",
                "-ac", "2", "-af", "lowpass=f=140,afade=t=in:st=0:d=0.01,afade=t=out:st=0.04:d=0.35",
                str(thud),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        subprocess.run(
            [
                ffmpeg, "-y", "-f", "lavfi",
                "-i", "anoisesrc=d=0.32:c=pink:r=48000:a=0.75",
                "-ac", "2", "-af", "bandpass=f=950:w=700,afade=t=in:st=0:d=0.10,afade=t=out:st=0.12:d=0.20",
                str(whoosh),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        subprocess.run(
            [
                ffmpeg, "-y", "-f", "lavfi",
                "-i", "anoisesrc=d=0.07:c=white:r=48000:a=0.70",
                "-ac", "2", "-af", "highpass=f=1800,lowpass=f=5200,afade=t=in:st=0:d=0.005,afade=t=out:st=0.01:d=0.06",
                str(pop_click),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    subprocess.run(
        [
            ffmpeg, "-y", "-f", "lavfi",
            "-i", "anoisesrc=d=0.50:c=pink:r=48000:a=0.72",
            "-ac", "2", "-af", "bandpass=f=1200:w=1100,afade=t=in:st=0:d=0.40,afade=t=out:st=0.42:d=0.08",
            str(air_riser),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    subprocess.run(
        [
            ffmpeg, "-y", "-f", "lavfi",
            "-i", "anoisesrc=d=0.55:c=brown:r=48000:a=0.92",
            "-ac", "2", "-af", "lowpass=f=110,afade=t=in:st=0:d=0.015,afade=t=out:st=0.06:d=0.49",
            str(tension_drop),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    return {
        "ambience": amb,
        "thud": thud,
        "whoosh": whoosh,
        "pop_click": pop_click,
        "air_riser": air_riser,
        "tension_drop": tension_drop,
    }


def two_pass_loudnorm(input_wav: Path, output_wav: Path) -> Path:
    """Apply two-pass FFmpeg loudnorm targeting -14 LUFS and -1.5 dBTP, 48kHz stereo."""
    ffmpeg = get_ffmpeg_exe()
    target = "I=-14:TP=-1.5:LRA=11"

    # Pass 1: Measure
    p1 = subprocess.run(
        [
            ffmpeg, "-y", "-i", str(input_wav),
            "-af", f"loudnorm={target}:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.DOTALL)
    if not m:
        raise RuntimeError(f"loudnorm pass 1 JSON not found in FFmpeg output: {p1.stderr[-400:]}")
    stats = json.loads(m.group(0))

    # Pass 2: Linear normalization
    ln_filter = (
        f"loudnorm={target}:"
        f"measured_I={stats['input_i']}:"
        f"measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:"
        f"measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:"
        "linear=true"
    )
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(input_wav),
            "-af", ln_filter,
            "-ar", "48000", "-ac", "2",
            str(output_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return output_wav


def mix_halal_soundtrack(
    voice_wav: Path,
    work_dir: Path,
    *,
    niche: str,
    duration: float,
    scene_starts: list[float],
) -> Path:
    """
    Mix voice (0 dB reference), ambience (-22 dB), and visual-event SFX,
    then normalize with two-pass loudnorm (-14 LUFS, -1.5 dBTP).
    """
    ffmpeg = get_ffmpeg_exe()
    assets = generate_halal_assets(work_dir, niche, duration)
    raw_mix = work_dir / "sound_raw_mix.wav"
    norm_mix = work_dir / "sound_final_norm.wav"

    inputs = [
        ffmpeg, "-y",
        "-i", str(voice_wav),              # 0: voice
        "-i", str(assets["ambience"]),     # 1: ambience
        "-i", str(assets["thud"]),         # 2: thud (hook impact)
        "-i", str(assets["whoosh"]),       # 3: whoosh (scene cut)
        "-i", str(assets["pop_click"]),    # 4: pop_click (number/anchor tick)
        "-i", str(assets["air_riser"]),    # 5: air_riser (pre-payoff swell)
        "-i", str(assets["tension_drop"]), # 6: tension_drop (climax/finale hit)
    ]

    amb_vol_map = {
        "football": "-15dB",
        "dark_anime": "-21dB",
        "geopolitics_jh": "-23dB",
        "sarcastic_cartoon": "-28dB",
        "internet_drama": "-26dB",
    }
    amb_vol = amb_vol_map.get(niche, "-20dB")
    filters = [
        "[0]aformat=sample_rates=48000:channel_layouts=stereo,volume=0dB[v]",
        f"[1]aformat=sample_rates=48000:channel_layouts=stereo,volume={amb_vol}[amb]",
        "[2]adelay=50|50,volume=-5dB[th0]",
    ]
    labels = ["[v]", "[amb]", "[th0]"]

    mid_starts = scene_starts[1:-1] if len(scene_starts) >= 3 else scene_starts[1:]
    for idx, st in enumerate(mid_starts, start=1):
        ms = max(0, int(st * 1000))
        if idx % 2 == 1:
            lbl = f"wh{idx}"
            filters.append(f"[3]adelay={ms}|{ms},volume=-8dB[{lbl}]")
        else:
            lbl = f"pc{idx}"
            filters.append(f"[4]adelay={ms}|{ms},volume=-9dB[{lbl}]")
        labels.append(f"[{lbl}]")

    if len(scene_starts) >= 3:
        final_ms = max(0, int(scene_starts[-1] * 1000))
        riser_ms = max(0, final_ms - 450)
        filters.append(f"[5]adelay={riser_ms}|{riser_ms},volume=-9dB[rsr]")
        filters.append(f"[6]adelay={final_ms}|{final_ms},volume=-6dB[tdr]")
        labels.extend(["[rsr]", "[tdr]"])

    fc = (
        "; ".join(filters)
        + f"; {''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first[mix]"
    )
    subprocess.run(
        inputs + ["-filter_complex", fc, "-map", "[mix]", "-ar", "48000", "-ac", "2", str(raw_mix)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    return two_pass_loudnorm(raw_mix, norm_mix)



