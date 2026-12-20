"""The cut plan: pure arithmetic on spans, no files."""

from __future__ import annotations

import pytest
from helpers import at

from rastarewind.timeline import AudioFile, Gap, build_plan


def span(name: str, start, duration: float) -> AudioFile:
    return AudioFile(name=name, start=start, duration=duration, path=f"/raw/{name}")


def cuts(plan) -> list[tuple]:
    return [(p.name, p.inpoint, p.outpoint, p.offset) for p in plan.pieces]


def test_episode_inside_one_recording():
    plan = build_plan([span("14", at(14), 3600)], at(14, 10), at(14, 40))
    assert cuts(plan) == [("14", 600.0, 2400.0, 0.0)]
    assert plan.gaps == ()
    assert plan.audio_seconds == 1800.0
    assert plan.missing_seconds == 0.0


def test_full_hour_takes_the_whole_file():
    plan = build_plan([span("14", at(14), 3600)], at(14), at(15))
    assert cuts(plan) == [("14", 0.0, 3600.0, 0.0)]
    assert plan.gaps == ()


def test_episode_across_two_adjacent_recordings():
    files = [span("14", at(14), 3600), span("15", at(15), 3600)]
    plan = build_plan(files, at(14, 30), at(15, 30))
    assert cuts(plan) == [("14", 1800.0, 3600.0, 0.0), ("15", 0.0, 1800.0, 1800.0)]
    assert plan.gaps == ()
    assert plan.timeline() == [
        {"t": 0.0, "pos": 0.0, "len": 1800.0},
        {"t": 1800.0, "pos": 1800.0, "len": 1800.0},
    ]


def test_order_of_the_files_does_not_matter():
    files = [span("15", at(15), 3600), span("14", at(14), 3600)]
    plan = build_plan(files, at(14, 30), at(15, 30))
    assert [p.name for p in plan.pieces] == ["14", "15"]


def test_three_hours_across_midnight():
    files = [
        span("23", at(23), 3600),
        span("00", at(24), 3600),
        span("01", at(25), 3600),
    ]
    plan = build_plan(files, at(23, 30), at(25, 30))
    assert cuts(plan) == [
        ("23", 1800.0, 3600.0, 0.0),
        ("00", 0.0, 3600.0, 1800.0),
        ("01", 0.0, 1800.0, 5400.0),
    ]
    assert plan.gaps == ()
    assert plan.audio_seconds == 7200.0


def test_small_overlap_is_seamless_and_trims_nothing():
    # the first file holds 0.8 s more than fits before the second begins
    files = [span("14", at(14), 3600.8), span("15", at(15), 3600)]
    plan = build_plan(files, at(14, 30), at(15, 30))
    first, second = plan.pieces
    assert (first.inpoint, first.outpoint) == (1800.0, 3600.8)
    assert (second.inpoint, second.outpoint) == (0.0, 1800.0)
    assert plan.gaps == ()


def test_small_distance_is_seamless_and_no_gap():
    files = [span("14", at(14), 3598.9), span("15", at(15), 3600)]
    plan = build_plan(files, at(14, 30), at(15, 30))
    first, second = plan.pieces
    assert first.outpoint == 3598.9
    assert second.inpoint == 0.0
    assert plan.gaps == ()


def test_real_gap_between_recordings():
    # a restart: 14:20:00 the first file ends, 14:21:30 the continuation begins
    files = [span("14", at(14), 1200), span("14.2", at(14, 21, 30), 2310)]
    plan = build_plan(files, at(14), at(15))
    assert cuts(plan) == [("14", 0.0, 1200.0, 0.0), ("14.2", 0.0, 2310.0, 1290.0)]
    assert plan.gaps == (Gap(offset=1200.0, length=90.0),)
    assert plan.missing_seconds == 90.0
    # after the gap the position in the cut file is no longer the time
    assert plan.timeline()[1] == {"t": 1290.0, "pos": 1200.0, "len": 2310.0}


def test_real_overlap_is_cut_out_of_the_later_file():
    # the second file begins 30 s before the first one ends
    files = [span("a", at(14), 1800), span("b", at(14, 29, 30), 1830)]
    plan = build_plan(files, at(14), at(15))
    assert cuts(plan) == [("a", 0.0, 1800.0, 0.0), ("b", 30.0, 1830.0, 1800.0)]
    assert plan.gaps == ()
    assert plan.audio_seconds == 3600.0


def test_recording_inside_another_is_left_out():
    files = [span("a", at(14), 3600), span("b", at(14, 10), 60)]
    plan = build_plan(files, at(14), at(15))
    assert [p.name for p in plan.pieces] == ["a"]
    assert plan.gaps == ()


def test_episode_begins_before_the_first_recording():
    plan = build_plan([span("14", at(14, 5), 3300)], at(14), at(15))
    assert cuts(plan) == [("14", 0.0, 3300.0, 300.0)]
    assert plan.gaps == (Gap(offset=0.0, length=300.0),)


def test_episode_ends_after_the_last_recording():
    plan = build_plan([span("14", at(14), 3000)], at(14), at(15))
    assert cuts(plan) == [("14", 0.0, 3000.0, 0.0)]
    assert plan.gaps == (Gap(offset=3000.0, length=600.0),)


def test_no_recording_at_all():
    plan = build_plan([], at(14), at(15))
    assert plan.pieces == ()
    assert plan.gaps == (Gap(offset=0.0, length=3600.0),)
    assert plan.audio_seconds == 0.0
    assert plan.missing_seconds == 3600.0


def test_recordings_outside_the_episode_are_ignored():
    files = [span("12", at(12), 3600), span("14", at(14), 3600), span("16", at(16), 3600)]
    plan = build_plan(files, at(14), at(15))
    assert [p.name for p in plan.pieces] == ["14"]


def test_recording_that_begins_late_and_runs_past_the_hour():
    # opened at 13:59:58.5 after a restart, closed two minutes into the next hour
    files = [span("13.2", at(13, 59, 58.5), 3721.5), span("15.2", at(15, 2), 3480)]
    plan = build_plan(files, at(14), at(16))
    assert cuts(plan) == [("13.2", 1.5, 3721.5, 0.0), ("15.2", 0.0, 3480.0, 3720.0)]
    assert plan.gaps == ()


def test_sliver_at_the_edge_is_not_worth_a_piece():
    # 0.1 s of the earlier recording reach into the episode
    files = [span("13", at(13), 3600.1), span("14", at(14, 0, 5), 3595)]
    plan = build_plan(files, at(14), at(15))
    assert [p.name for p in plan.pieces] == ["14"]
    assert plan.gaps == (Gap(offset=0.0, length=5.0),)


def test_empty_recording_is_ignored():
    files = [span("broken", at(14), 0.0), span("14", at(14), 3600)]
    plan = build_plan(files, at(14), at(15))
    assert [p.name for p in plan.pieces] == ["14"]


def test_repeated_hour_of_the_autumn_clock_change():
    # the wall clock shows 02:xx twice; the second pass is a ".2" file with the
    # same clock hour in its name - only the spans count
    files = [
        span("2026-10-25 02-00.mp3", at(0), 3600),
        span("2026-10-25 02-00.2.mp3", at(1), 3600),
        span("2026-10-25 03-00.mp3", at(2), 3600),
    ]
    plan = build_plan(files, at(0, 30), at(2, 30))
    assert [p.name for p in plan.pieces] == [
        "2026-10-25 02-00.mp3",
        "2026-10-25 02-00.2.mp3",
        "2026-10-25 03-00.mp3",
    ]
    assert plan.gaps == ()
    assert plan.audio_seconds == 7200.0


def test_missing_hour_of_the_spring_clock_change():
    # the wall clock jumps from 02:00 to 03:00; in real time the files are adjacent
    files = [span("2026-03-29 01-00.mp3", at(0), 3600), span("2026-03-29 03-00.mp3", at(1), 3600)]
    plan = build_plan(files, at(0, 30), at(1, 30))
    assert plan.gaps == ()
    assert plan.audio_seconds == 3600.0


def test_join_tolerance_is_the_line_between_seam_and_gap():
    inside = [span("a", at(14), 1798.5), span("b", at(14, 30), 1800)]
    assert build_plan(inside, at(14), at(15)).gaps == ()
    outside = [span("a", at(14), 1797.0), span("b", at(14, 30), 1800)]
    assert build_plan(outside, at(14), at(15)).gaps == (Gap(offset=1797.0, length=3.0),)


def test_timeline_positions_add_up():
    files = [span("a", at(14), 600), span("b", at(14, 20), 600), span("c", at(14, 40), 1200)]
    plan = build_plan(files, at(14), at(15))
    position = 0.0
    for entry, piece in zip(plan.timeline(), plan.pieces, strict=True):
        assert entry["pos"] == position
        assert entry["t"] == piece.offset
        position += piece.length
    assert position == plan.audio_seconds == 2400.0
    assert [g.length for g in plan.gaps] == [600.0, 600.0]


def test_episode_must_have_a_length():
    with pytest.raises(ValueError):
        build_plan([], at(14), at(14))
    with pytest.raises(ValueError):
        build_plan([], at(15), at(14))
