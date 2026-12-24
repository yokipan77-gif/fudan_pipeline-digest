import pytest

from src.common import DigestError, timestamp
from src.transcript import export_transcript, load_transcript, normalize, parse_cues, seconds


def test_cue_parsing_round_trip(tmp_path):
    text = """WEBVTT

NOTE intro
not a subtitle

abc
00:03.125 --> 00:04.001 align:start
<v A>Hello
<b>&amp;</b> goodbye</v>

01:10:00.000 --> 01:10:01.674
x &lt; y &amp; y &gt; 2
"""
    transcript = parse_cues(text)
    assert transcript["segments"][0] == {"i": 0, "start": 3.125, "end": 4.001, "text": "Hello & goodbye"}
    assert transcript["segments"][1]["text"] == "x < y & y > 2"
    assert transcript["duration"] == 4201.674
    export_transcript(transcript, tmp_path)
    for ext in ("json", "srt", "vtt"):
        assert load_transcript(tmp_path / f"transcript.{ext}")["segments"] == transcript["segments"]
    assert "01:10:01,674" in (tmp_path / "transcript.srt").read_text(encoding="utf-8")


def test_time_rounding():
    assert timestamp(59.9997, precision=",") == "00:01:00,000"
    assert timestamp("3605") == "01:00:05"
    assert seconds("1:01:01,123") == 3661.123
    assert seconds("00:03.1") == 3.1


@pytest.mark.parametrize(
    "segments",
    [
        [],
        [{"text": "empty"}],
        [{"start": -0.1, "end": 2, "text": "bad"}],
        [{"start": 0, "end": 0, "text": " "}],
        [{"start": "NaN", "end": 2, "text": "bad"}],
        [{"start": 0, "end": "Infinity", "text": "bad"}],
        [{"start": 2, "end": 1, "text": "bad"}],
        [{"start": 2, "end": 3, "text": "x"}, {"start": 0, "end": 1, "text": "y"}],
        [{"start": True, "end": 3, "text": "first"}],
        [{"start": 0, "end": 3, "text": 34}],
    ],
)
def test_invalid_cues(segments):
    with pytest.raises(DigestError):
        normalize({"segments": segments})


def test_overlap_allowed():
    data = normalize(
        {"segments": [{"start": 0, "end": 9, "text": "A"}, {"start": 1, "end": 5, "text": "B"}]}
    )
    assert data["duration"] == 9


def test_encoding_and_invalid_text(tmp_path):
    p = tmp_path / "invalid.srt"
    p.write_bytes(b"\xfe\xff")
    with pytest.raises(DigestError, match="UTF-8"):
        load_transcript(p)
    with pytest.raises(DigestError, match="时间轴"):
        parse_cues("no clock")
