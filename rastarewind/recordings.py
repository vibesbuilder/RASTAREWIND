"""
Recordings as RASTATIME's 24/7 recorder leaves them: file names, cue
sidecars, and how a file becomes a span on the time axis.

Pieces
------

The recorder splits its recording into pieces on the clock: an hour each, or
30, 15 or 10 minutes when the studio sets it so.  A piece is named after its
beginning, ``<day> <HH>-<MM>`` on the wall clock of the station; with pieces
of an hour that is ``<HH>-00``.  The name does not tell how long the piece
is - the meta file of a delivery and the cue sidecar do (``segment_minutes``;
where they say nothing, a piece is an hour).

Where a recording begins
------------------------

The name gives the piece on the clock, not the second: after a restart a file
begins anywhere inside its piece, a continuation part (``-00.2.mp3``) begins
later still, and a part opened shortly before a boundary runs past it.
What does say where a file sits in time are its two file times on the studio
disk and the amount of audio in it:

* created  - the recorder opened the file: the audio begins here;
* modified - the recorder closed the file: the audio ends here;
* duration - counted from the frames, exact.

The three must agree (``modified - created`` is the duration, give or take
the precision of the file times).  ``resolve_start`` takes the creation time
when they do.  When they cannot (more audio than time between the two - the
file was copied, which resets its creation time), it counts back from the
modification time instead.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from .timeutil import from_iso

#: the formats the 24/7 recorder of RASTATIME can write
AUDIO_FORMATS = ("mp3", "aac", "ogg", "opus")
#: the formats RASTAREWIND cuts and publishes
CUT_FORMATS = ("mp3",)

#: how long a piece of the recording can be (minutes); the first is the
#: length where nothing says another
PIECE_MINUTES = (60, 30, 15, 10)

_PIECE = (
    r"(?P<day>\d{4}-\d{2}-\d{2}) (?P<hour>\d{2})-(?P<minute>\d{2})(?:\.(?P<part>[2-9]))?"
)
AUDIO_NAME = re.compile(rf"^{_PIECE}\.(?P<ext>{'|'.join(AUDIO_FORMATS)})$")
SIDECAR_NAME = re.compile(rf"^{_PIECE}\.cues\.json$")

#: how far the file times and the counted duration may disagree (seconds)
TIME_TOLERANCE = 5.0
PROBE_TIMEOUT = 120


@dataclass(frozen=True)
class AudioName:
    day: str
    hour: int
    part: int
    ext: str
    #: the minute of the hour at which the piece begins; 0 for a whole hour
    minute: int = 0


def begins_piece(minute: int, minutes: int) -> bool:
    """True when a piece of ``minutes`` minutes can begin at ``minute`` of an hour."""
    return minutes in PIECE_MINUTES and 0 <= minute < 60 and minute % minutes == 0


def _parse(pattern: re.Pattern, name: str) -> Optional[re.Match]:
    match = pattern.match(name)
    if not match or int(match["hour"]) > 23:
        return None
    # a piece begins where one of the lengths divides the hour
    if not any(begins_piece(int(match["minute"]), minutes) for minutes in PIECE_MINUTES):
        return None
    try:
        date.fromisoformat(match["day"])
    except ValueError:
        return None
    return match


def parse_audio_name(name: str, formats: tuple[str, ...] = CUT_FORMATS) -> Optional[AudioName]:
    """
    The parts of a recording's name, None for any other name and for a
    format that is not among ``formats``.
    """
    match = _parse(AUDIO_NAME, name)
    if not match or match["ext"] not in formats:
        return None
    return AudioName(
        match["day"],
        int(match["hour"]),
        int(match["part"] or 1),
        match["ext"],
        int(match["minute"]),
    )


def parse_sidecar_name(name: str) -> Optional[AudioName]:
    """Day, piece and number of a cue sidecar's name, None for any other name."""
    match = _parse(SIDECAR_NAME, name)
    if not match:
        return None
    return AudioName(
        match["day"],
        int(match["hour"]),
        int(match["part"] or 1),
        "cues.json",
        int(match["minute"]),
    )


def is_sidecar_name(name: str) -> bool:
    return parse_sidecar_name(name) is not None


# ---------------------------------------------------------------------------
# where a recording begins
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Resolved:
    start: datetime
    #: which file time the start was taken from: "created" or "modified"
    anchor: str
    #: "" when the times agree, else what is odd about the file
    note: str


def resolve_start(
    created: Optional[datetime],
    modified: datetime,
    duration: float,
    *,
    tolerance: float = TIME_TOLERANCE,
) -> Resolved:
    """Where the audio of a recording begins, from its file times and its duration."""
    if created is not None:
        open_seconds = (modified - created).total_seconds()
        if open_seconds >= 0 and duration <= open_seconds + tolerance:
            # less audio than the file was open: audio was dropped somewhere
            # inside (overload); nobody knows where, the beginning is right
            note = "shorter than its file times" if open_seconds - duration > tolerance else ""
            return Resolved(created, "created", note)
    return Resolved(
        modified - timedelta(seconds=duration),
        "modified",
        "creation time unusable" if created is not None else "no creation time",
    )


# ---------------------------------------------------------------------------
# cue sidecars
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Sidecar:
    """What RASTAREWIND reads from a ``.cues.json`` (format: RASTATIME ``cue_writer``)."""

    recording: str
    #: beginning of the piece the sidecar describes (the key kept its name
    #: from the time a piece was always an hour); None in sidecars written
    #: before RASTATIME stored it (they cannot be placed without a time zone)
    hour_start_utc: Optional[datetime]
    #: file name -> seconds after that beginning at which the file begins
    parts: dict[str, float]
    marks: tuple[dict, ...]
    #: format version the sidecar states; None when it states none
    version: Optional[int] = None
    #: length of the piece in minutes: what the sidecar states, an hour when
    #: it states nothing, None when it states a length this program does not
    #: know - then nobody can tell where the piece ends
    minutes: Optional[int] = PIECE_MINUTES[0]

    def part_start(self, file_name: str) -> Optional[datetime]:
        """The beginning of one of the piece's audio files as the cue writer saw it."""
        if self.hour_start_utc is None or file_name not in self.parts:
            return None
        return self.hour_start_utc + timedelta(seconds=self.parts[file_name])

    @property
    def ends(self) -> Optional[datetime]:
        """The end of the piece, when beginning and length are known."""
        if self.hour_start_utc is None or self.minutes is None:
            return None
        return self.hour_start_utc + timedelta(minutes=self.minutes)


def piece_minutes(value) -> Optional[int]:
    """
    The length of a piece as a meta file or a cue sidecar states it
    (``segment_minutes``): an hour when the key is missing, None for a value
    that is none of the lengths.
    """
    if value is None:
        return PIECE_MINUTES[0]
    if isinstance(value, bool) or not isinstance(value, int) or value not in PIECE_MINUTES:
        return None
    return value


def read_sidecar(path: Path) -> Optional[Sidecar]:
    """Parse a cue sidecar; None when it is missing, unreadable or not a sidecar."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("marks"), list):
        return None
    hour_start_utc = None
    if data.get("hour_start_utc"):
        try:
            hour_start_utc = from_iso(data["hour_start_utc"])
        except ValueError:
            hour_start_utc = None
    parts: dict[str, float] = {}
    for part in data.get("parts") or []:
        try:
            parts[str(part["file"])] = float(part["offset"])
        except (KeyError, TypeError, ValueError):
            continue
    if not parts and data.get("recording") and "audio_start_offset" in data:
        # sidecars from before the parts list: one file, one offset
        try:
            parts[str(data["recording"])] = float(data["audio_start_offset"])
        except (TypeError, ValueError):
            pass
    marks = tuple(mark for mark in data["marks"] if isinstance(mark, dict))
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        version = None
    return Sidecar(
        str(data.get("recording") or ""),
        hour_start_utc,
        parts,
        marks,
        version,
        piece_minutes(data.get("segment_minutes")),
    )


# ---------------------------------------------------------------------------
# how much audio is in a file
# ---------------------------------------------------------------------------


class ProbeError(Exception):
    """ffprobe could not read the file."""


@dataclass(frozen=True)
class Probe:
    codec: str
    sample_rate: int
    channels: int
    packets: int

    @property
    def frame_seconds(self) -> float:
        # MPEG-1 Layer III carries 1152 samples per frame, the half-rate
        # variants (below 32 kHz) 576
        samples = 1152 if self.sample_rate >= 32000 else 576
        return samples / self.sample_rate

    @property
    def duration(self) -> float:
        return self.packets * self.frame_seconds


def probe(path: Path, ffprobe: str) -> Probe:
    """
    Count the audio frames of a file.  The duration ffprobe prints for an MP3
    without a length header is an estimate from the bitrate; the frame count
    is exact.
    """
    command = [
        ffprobe,
        "-v",
        "error",
        "-count_packets",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_name,sample_rate,channels,nb_read_packets",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=PROBE_TIMEOUT, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError(f"{Path(path).name}: {exc}") from exc
    if result.returncode != 0:
        raise ProbeError(f"{Path(path).name}: {(result.stderr or '').strip()[:200]}")
    try:
        stream = json.loads(result.stdout)["streams"][0]
        found = Probe(
            codec=str(stream["codec_name"]),
            sample_rate=int(stream["sample_rate"]),
            channels=int(stream.get("channels") or 0),
            packets=int(stream["nb_read_packets"]),
        )
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProbeError(f"{Path(path).name}: no audio stream found") from exc
    if found.sample_rate <= 0 or found.packets <= 0:
        raise ProbeError(f"{Path(path).name}: no audio frames")
    return found
