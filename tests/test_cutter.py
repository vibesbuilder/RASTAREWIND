"""Cutting with ffmpeg: the result holds the right audio, and failure leaves nothing."""

from __future__ import annotations

import hashlib

import pytest
from conftest import A, B, C
from helpers import at, position_of

from rastarewind import cutter, testdata
from rastarewind.recordings import probe
from rastarewind.timeline import AudioFile, Piece, build_plan


def spans(tones, ffprobe) -> list[AudioFile]:
    """The three recordings as the run sees them: begun at their start, as long as counted."""
    return [
        AudioFile(tone.name, tone.start, probe(tone.path, ffprobe).duration, str(tone.path))
        for tone in tones.values()
    ]


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cut_across_two_recordings_holds_the_right_seconds(tmp_path, tones, ffmpeg, ffprobe):
    starts, ends = at(11, 59), at(12, 1)
    plan = build_plan(spans(tones, ffprobe), starts, ends)
    assert [p.name for p in plan.pieces] == [A, B]
    assert plan.gaps == ()

    target = tmp_path / "cut.mp3"
    cutter.cut(plan.pieces, target, ffmpeg)
    found = cutter.verify(target, plan.pieces, ffprobe)
    assert found.duration == pytest.approx(120.0, abs=0.15)

    samples = testdata.decode(target, ffmpeg)
    timeline = plan.timeline()
    # the beginning, both sides of the join, the end
    for moment in (
        at(11, 59, 1),
        at(11, 59, 30),
        at(11, 59, 58),
        at(12, 0, 0),
        at(12, 0, 1),
        at(12, 0, 30),
        at(12, 0, 58),
    ):
        position = position_of(timeline, starts, moment)
        assert testdata.plays(samples, position, moment), moment


def test_cut_across_a_hole_joins_what_was_recorded(tmp_path, tones, ffmpeg, ffprobe):
    starts, ends = at(12, 2), at(12, 4, 30)
    plan = build_plan(spans(tones, ffprobe), starts, ends)
    assert [p.name for p in plan.pieces] == [B, C]
    assert len(plan.gaps) == 1
    assert plan.gaps[0].length == pytest.approx(60.0, abs=0.1)

    target = tmp_path / "cut.mp3"
    cutter.cut(plan.pieces, target, ffmpeg)
    found = cutter.verify(target, plan.pieces, ffprobe)
    assert found.duration == pytest.approx(90.0, abs=0.15)

    samples = testdata.decode(target, ffmpeg)
    timeline = plan.timeline()
    assert position_of(timeline, starts, at(12, 3)) is None  # inside the hole
    for moment in (at(12, 2, 1), at(12, 2, 28), at(12, 3, 31), at(12, 4, 0), at(12, 4, 28)):
        position = position_of(timeline, starts, moment)
        assert testdata.plays(samples, position, moment), moment
    # right after the join the time jumps by the length of the hole
    after = position_of(timeline, starts, at(12, 3, 31))
    assert after == pytest.approx(31.0, abs=0.1)


def test_reading_the_time_back_notices_a_shift(tmp_path, tones, ffmpeg, ffprobe):
    # the measuring tool itself: a position 0.2 s off must not pass
    samples = testdata.decode(tones[A].path, ffmpeg)
    assert testdata.plays(samples, 10.0, at(11, 58, 10))
    assert not testdata.plays(samples, 10.2, at(11, 58, 10))
    assert not testdata.plays(samples, 9.8, at(11, 58, 10))
    assert not testdata.plays(samples, 10.0, at(11, 58, 11))


def test_sources_are_not_touched(tmp_path, tones, ffmpeg, ffprobe):
    before = {name: digest(tone.path) for name, tone in tones.items()}
    plan = build_plan(spans(tones, ffprobe), at(11, 59), at(12, 4))
    cutter.cut(plan.pieces, tmp_path / "cut.mp3", ffmpeg)
    assert {name: digest(tone.path) for name, tone in tones.items()} == before


def test_result_has_no_tags_and_no_length_header(tmp_path, tones, ffmpeg, ffprobe):
    plan = build_plan(spans(tones, ffprobe), at(11, 59), at(12, 1))
    target = tmp_path / "cut.mp3"
    cutter.cut(plan.pieces, target, ffmpeg)
    head = target.read_bytes()[:4]
    assert head[:3] != b"ID3"
    # an MPEG audio frame from the first byte on
    assert head[0] == 0xFF and head[1] & 0xE0 == 0xE0


def test_failed_cut_leaves_nothing(tmp_path, ffmpeg):
    missing = Piece("gone.mp3", str(tmp_path / "gone.mp3"), 0.0, 10.0, 0.0, 10.0)
    target = tmp_path / "cut.mp3"
    with pytest.raises(cutter.CutError):
        cutter.cut([missing], target, ffmpeg)
    assert list(tmp_path.iterdir()) == []


def test_cut_without_pieces_is_refused(tmp_path, ffmpeg):
    with pytest.raises(cutter.CutError):
        cutter.cut([], tmp_path / "cut.mp3", ffmpeg)
    assert list(tmp_path.iterdir()) == []


def test_cut_without_the_tool(tmp_path, tones):
    tone = tones[A]
    piece = Piece(tone.name, str(tone.path), 0.0, 10.0, 0.0, tone.seconds)
    with pytest.raises(cutter.CutError):
        cutter.cut([piece], tmp_path / "cut.mp3", str(tmp_path / "no-ffmpeg-here.exe"))
    assert list(tmp_path.iterdir()) == []


def test_verify_refuses_a_result_of_the_wrong_length(tmp_path, tones, ffmpeg, ffprobe):
    plan = build_plan(spans(tones, ffprobe), at(11, 59), at(12, 1))
    target = tmp_path / "cut.mp3"
    cutter.cut(plan.pieces[:1], target, ffmpeg)  # only half of what the plan holds
    with pytest.raises(cutter.CutError):
        cutter.verify(target, plan.pieces, ffprobe)


def test_verify_refuses_what_is_not_audio(tmp_path, ffprobe):
    target = tmp_path / "cut.mp3"
    target.write_text("no audio", encoding="utf-8")
    with pytest.raises(cutter.CutError):
        cutter.verify(target, [Piece("a", "a", 0.0, 10.0, 0.0, 10.0)], ffprobe)


def test_concat_script_names_cut_points_only_where_needed():
    pieces = [
        Piece("a", "C:\\raw\\2026-06-05 13-00.mp3", 1800.0, 3600.04, 0.0, 3600.04),
        Piece("b", "C:\\raw\\2026-06-05 14-00.mp3", 0.0, 3600.0, 1800.0, 3600.0),
        Piece("c", "C:\\raw\\2026-06-05 15-00.mp3", 0.0, 1800.0, 5400.0, 3600.0),
    ]
    assert cutter.concat_list(pieces).splitlines() == [
        "ffconcat version 1.0",
        "file 'C:/raw/2026-06-05 13-00.mp3'",
        "inpoint 1800.000",
        "file 'C:/raw/2026-06-05 14-00.mp3'",
        "file 'C:/raw/2026-06-05 15-00.mp3'",
        "outpoint 1800.000",
    ]


def test_concat_script_quotes_a_quote_in_a_path():
    piece = Piece("a", "/raw/it's here/a.mp3", 0.0, 10.0, 0.0, 10.0)
    assert "file '/raw/it'\\''s here/a.mp3'" in cutter.concat_list([piece])


def test_tool_is_looked_for_in_the_configured_folder(tmp_path):
    with pytest.raises(cutter.ToolMissing):
        cutter.find_tool("ffmpeg", str(tmp_path))
    with pytest.raises(cutter.ToolMissing):
        cutter.find_tool("no-such-tool-anywhere")
