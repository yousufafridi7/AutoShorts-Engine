"""Phase 2 tests: Kokoro 0.9.4 voice synthesis, cumulative token timings, and mastering."""

from dataclasses import dataclass
from pathlib import Path
import soundfile as sf
from app.voice import extract_chunk_words, synthesize_script


@dataclass
class FakeToken:
    text: str
    start_ts: float | None
    end_ts: float | None


def test_extract_chunk_words_punctuation_and_none_handling():
    tokens = [
        FakeToken("Wait", 0.0, 0.25),
        FakeToken(",", 0.25, 0.28),
        FakeToken("look", 0.30, 0.55),
        FakeToken("here", None, None),
        FakeToken("!", 0.56, 0.60),
    ]
    words = extract_chunk_words(tokens, offset_sec=2.0, chunk_duration=1.0)
    assert len(words) == 3
    assert words[0]["word"] == "Wait,"
    assert words[0]["start"] == 2.0
    assert words[0]["end"] == 2.28
    assert words[1]["word"] == "look"
    assert words[2]["word"] == "here!"
    assert words[2]["end"] == 2.6


def test_kokoro_synthesize_script_multi_chunk_sync(tmp_path: Path):
    """Real Kokoro 0.9.4 integration test with a hand-written script JSON."""
    script_json = {
        "hook": "FAKE TEST HOOK: Listen closely to this!",
        "scenes": [
            {"layout": "kinetic_headline", "narration": "First chunk plays right at the start."},
            {"layout": "ranked_list", "narration": "Second chunk stays in sync after cumulative offset."},
        ],
    }

    res = synthesize_script(script_json, tmp_path, voice_preset="am_michael", speed=1.06)
    assert res["raw_wav"].exists()
    assert res["mastered_wav"].exists()
    assert res["duration_sec"] > 3.0

    # Verify mastered WAV is readable and matches duration
    data, sr = sf.read(str(res["mastered_wav"]))
    assert sr == 24000
    assert abs((len(data) / sr) - res["duration_sec"]) < 0.1

    # Verify 3 segment timings are monotonic and non-overlapping
    segs = res["segment_timings"]
    assert len(segs) == 3
    assert segs[0]["start"] == 0.0
    assert segs[1]["start"] == segs[0]["end"]
    assert segs[2]["start"] == segs[1]["end"]
    assert segs[2]["end"] == res["duration_sec"]

    # Verify word timings stay monotonic and span across chunks
    words = res["words"]
    assert len(words) >= 12
    for prev, curr in zip(words, words[1:]):
        assert curr["start"] >= prev["start"] - 0.01
        assert curr["end"] >= curr["start"]
    assert words[-1]["end"] > segs[2]["start"]

