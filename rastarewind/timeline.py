"""
The cut plan: which parts of which recordings make up one episode.

Pure functions, no files, no clock.  An hour recording is known here only as
a span on the time axis: where its audio begins (an instant) and how long it
is (seconds of audio).  The file name plays no part - a partial hour after a
restart, a continuation part, the repeated hour of the autumn clock change
and a part that runs past the top of the hour are all just spans.

The episode comes from the programme schedule.  Cutting it against the spans
gives the pieces to join; what no span covers is a gap.

Two recordings that follow each other are rarely exactly adjacent on paper:
the times of a file are good to about a second.  Within ``JOIN_TOLERANCE``
they count as seamless - nothing is trimmed and no gap is reported.  Beyond
it a distance is a real gap and an overlap is cut out of the later file.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

#: two recordings closer than this (gap or overlap, seconds) are seamless
JOIN_TOLERANCE = 2.0
#: a piece shorter than this is not worth a cut (seconds)
MIN_PIECE = 0.2


@dataclass(frozen=True)
class AudioFile:
    """One hour recording as a span: ``start`` (aware UTC) plus ``duration`` seconds."""

    name: str
    start: datetime
    duration: float
    path: str = ""

    @property
    def end(self) -> datetime:
        return self.start + timedelta(seconds=self.duration)


@dataclass(frozen=True)
class Piece:
    """A stretch of one recording: from ``inpoint`` to ``outpoint`` seconds inside the file."""

    name: str
    path: str
    inpoint: float
    outpoint: float
    #: seconds after the episode start at which this piece begins
    offset: float
    file_duration: float

    @property
    def length(self) -> float:
        return self.outpoint - self.inpoint


@dataclass(frozen=True)
class Gap:
    """A stretch of the episode no recording covers (seconds after the episode start)."""

    offset: float
    length: float


@dataclass(frozen=True)
class CutPlan:
    span: float
    pieces: tuple[Piece, ...]
    gaps: tuple[Gap, ...]

    @property
    def audio_seconds(self) -> float:
        return round(sum(piece.length for piece in self.pieces), 3)

    @property
    def missing_seconds(self) -> float:
        return round(max(0.0, self.span - self.audio_seconds), 3)

    def timeline(self) -> list[dict]:
        """
        Where the episode's time sits in the cut file: for each piece ``t``
        (seconds after the episode start), ``pos`` (seconds into the cut
        file) and ``len``.  After a gap the position in the file is no
        longer the time of day; a player needs this to seek.
        """
        entries = []
        position = 0.0
        for piece in self.pieces:
            entries.append(
                {
                    "t": round(piece.offset, 3),
                    "pos": round(position, 3),
                    "len": round(piece.length, 3),
                }
            )
            position += piece.length
        return entries


def build_plan(
    files: Iterable[AudioFile],
    starts: datetime,
    ends: datetime,
    *,
    join_tolerance: float = JOIN_TOLERANCE,
    min_piece: float = MIN_PIECE,
) -> CutPlan:
    """The pieces and gaps of the episode ``starts`` .. ``ends`` over ``files``."""
    span = (ends - starts).total_seconds()
    if span <= 0:
        raise ValueError("an episode must end after it starts")

    # 1. The recordings in order on the episode's own axis (seconds after its
    #    start).  ``lane`` holds [effective begin, effective end, file, true begin].
    lane: list[list] = []
    usable = (f for f in files if f.duration > 0)
    for audio in sorted(usable, key=lambda f: (f.start, f.name)):
        begin = true_begin = (audio.start - starts).total_seconds()
        end = true_begin + audio.duration
        if lane:
            previous = lane[-1]
            distance = true_begin - previous[1]
            if abs(distance) <= join_tolerance:
                # seamless: the previous recording ends where this one begins
                previous[1] = max(previous[0], true_begin)
            elif distance < 0:
                # a real overlap: this file adds only what lies behind the previous one
                if end <= previous[1] + join_tolerance:
                    continue
                begin = previous[1]
        lane.append([begin, end, audio, true_begin])

    # 2. Cut at the episode boundaries.
    pieces: list[Piece] = []
    covered: list[tuple[float, float]] = []
    for begin, end, audio, true_begin in lane:
        low = max(begin, 0.0)
        high = min(end, span)
        if high <= low:
            continue
        inpoint = max(0.0, low - true_begin)
        # a piece that reaches the effective end of its file plays the file to its
        # real end, so a seamless join never drops the last fraction of a second
        outpoint = audio.duration if high >= end else min(audio.duration, high - true_begin)
        if outpoint - inpoint < min_piece:
            continue
        pieces.append(
            Piece(
                name=audio.name,
                path=audio.path,
                inpoint=round(inpoint, 3),
                outpoint=round(outpoint, 3),
                offset=round(low, 3),
                file_duration=audio.duration,
            )
        )
        covered.append((low, high))

    # 3. What nothing covers.
    gaps: list[Gap] = []
    cursor = 0.0
    for low, high in covered:
        if low - cursor > join_tolerance:
            gaps.append(Gap(offset=round(cursor, 3), length=round(low - cursor, 3)))
        cursor = max(cursor, high)
    if span - cursor > join_tolerance:
        gaps.append(Gap(offset=round(cursor, 3), length=round(span - cursor, 3)))

    return CutPlan(span=span, pieces=tuple(pieces), gaps=tuple(gaps))
