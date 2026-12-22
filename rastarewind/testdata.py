"""
Generated recordings for tests and for trying the system without the studio.

The audio is a tone whose pitch tells the time: every second of the day has
its own frequency.  Reading the pitch back from a cut file shows which second
of which recording really plays at a position - a test can prove that a cut
holds the right audio, not merely the right length.

The files are made like the recorder makes them (MP3, 128 kbit/s, constant
bitrate, no length header, no tags) and get the file times a recording has:
created when it began, modified when it ended.

Try it by hand::

    python -m rastarewind.testdata --inbox C:/rastarewind-data/inbox --hours 2

delivers hour recordings (one hour broken by a restart), their meta and cue
files and a data extract into an inbox, the way the export of RASTATIME
does.  ``--piece-minutes 15`` delivers the same two hours in pieces of a
quarter of an hour (30 and 10 minutes likewise).  With ``--out FOLDER``
instead, the recordings and a programme file are written for
``python -m rastarewind dev-load``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from array import array
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, time, timedelta, tzinfo
from pathlib import Path
from typing import Optional

from .export import sha256_of
from .recordings import PIECE_MINUTES
from .timeutil import as_utc, to_iso

BASE_HZ = 300.0
STEP_HZ = 4.0
#: number of different tones; a prime, so that no whole number of hours
#: (3600 s) lands on the same tone again
CODES = 797
#: neighbouring seconds get tones far apart: audio of two seconds mixed in
#: one measurement never looks like a third second
SPREAD = 301
_UNSPREAD = pow(SPREAD, -1, CODES)
DECODE_RATE = 11025


def tone_code(moment: datetime) -> int:
    """The number (0 .. CODES-1) of the tone that plays during the second of ``moment``."""
    return int(as_utc(moment).timestamp()) % CODES


def tone_hz(code: int) -> float:
    return BASE_HZ + STEP_HZ * ((code * SPREAD) % CODES)


def make_recording(path: Path, start: datetime, seconds: float, ffmpeg: str) -> None:
    """
    Write a recording that began at ``start`` and holds ``seconds`` of the
    time tone, and give it the file times of a recording.
    """
    start = as_utc(start)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    phase = start.timestamp() % CODES
    tone = (
        f"0.5*sin(2*PI*t*({BASE_HZ}+{STEP_HZ}"
        f"*mod(mod(floor(t+{phase!r}),{CODES})*{SPREAD},{CODES})))"
    )
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"aevalsrc=exprs='{tone}':s=44100:d={seconds!r}",
        "-ac",
        "2",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "128k",
        "-write_xing",
        "0",
        "-id3v2_version",
        "0",
        "-f",
        "mp3",
        str(path),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=1800)
    set_file_times(path, start, start + timedelta(seconds=seconds))


def set_file_times(path: Path, created: datetime, modified: datetime) -> None:
    """Set creation and modification time.  Off Windows only the modification time."""
    if os.name != "nt":
        stamp = as_utc(modified).timestamp()
        os.utime(path, (stamp, stamp))
        return
    import ctypes
    from ctypes import wintypes

    def filetime(moment: datetime) -> wintypes.FILETIME:
        # 100 ns steps since 1601-01-01
        ticks = (as_utc(moment) - datetime(1601, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
        ticks *= 10
        return wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.SetFileTime.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    # FILE_WRITE_ATTRIBUTES, share everything, OPEN_EXISTING
    handle = kernel32.CreateFileW(str(path), 0x0100, 0x7, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        made, changed = filetime(created), filetime(modified)
        if not kernel32.SetFileTime(handle, ctypes.byref(made), None, ctypes.byref(changed)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)


# ---------------------------------------------------------------------------
# reading the time back
# ---------------------------------------------------------------------------


def decode(path: Path, ffmpeg: str) -> array:
    """The audio of a file as mono samples at ``DECODE_RATE``."""
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-ac",
        "1",
        "-ar",
        str(DECODE_RATE),
        "-f",
        "s16le",
        "-",
    ]
    result = subprocess.run(command, check=True, capture_output=True, timeout=1800)
    samples = array("h")
    samples.frombytes(result.stdout[: len(result.stdout) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def code_at(samples: array, position: float, width: float = 0.4) -> Optional[int]:
    """
    The tone number heard from ``position`` on for ``width`` seconds; None
    when there is no clean tone there (silence, the end of the file, or the
    audio of two different seconds).
    """
    first = round(position * DECODE_RATE)
    last = first + round(width * DECODE_RATE)
    if first < 0 or last > len(samples):
        return None
    # the pitch from the zero crossings: half periods between the first and
    # the last crossing, each crossing placed between its two samples
    crossings = 0
    begin = end = 0.0
    for index in range(first + 1, last):
        before, after = samples[index - 1], samples[index]
        if (before >= 0) != (after >= 0):
            place = index - 1 + before / (before - after)
            if crossings == 0:
                begin = place
            end = place
            crossings += 1
    if crossings < 3 or end <= begin:
        return None
    heard = (crossings - 1) / (2 * (end - begin) / DECODE_RATE)
    step = round((heard - BASE_HZ) / STEP_HZ)
    if not 0 <= step < CODES or abs(heard - (BASE_HZ + STEP_HZ * step)) > 1.0:
        return None
    return (step * _UNSPREAD) % CODES


def plays(samples: array, position: float, moment: datetime) -> bool:
    """
    True when the second that begins at ``moment`` begins at ``position`` in
    the decoded file, to a tenth of a second: both halves of the second,
    measured clear of its edges, carry its tone.
    """
    expected = tone_code(moment)
    return (
        code_at(samples, position + 0.1) == expected
        and code_at(samples, position + 0.5) == expected
    )


# ---------------------------------------------------------------------------
# a set to try by hand
# ---------------------------------------------------------------------------


def recording_name(start: datetime, part: int = 1) -> str:
    """Folder and name the recorder gives a file that began at ``start`` (local wall clock)."""
    local = as_utc(start).astimezone()
    suffix = "" if part == 1 else f".{part}"
    return f"{local:%Y-%m-%d}/{local:%Y-%m-%d %H}-00{suffix}.mp3"


#: ``colour``: the one a show has in the calendar of the station; one has none
DEMO_SHOWS = [
    {"id": 1, "name": "Morning Show", "colour": "c2410c"},
    {"id": 2, "name": "Example Magazine", "colour": "2563eb"},
    {"id": 3, "name": "Night Mix"},
]


def piece_start(moment: datetime, minutes: int = PIECE_MINUTES[0]) -> datetime:
    """The beginning of the piece of ``minutes`` minutes that holds ``moment``."""
    return moment.replace(minute=moment.minute - moment.minute % minutes, second=0, microsecond=0)


def demo_recordings(
    hours: int, now: datetime, minutes: int = PIECE_MINUTES[0]
) -> Iterator[tuple[datetime, float, int]]:
    """
    Beginning, seconds and part number of the recordings of the last
    ``hours`` full hours before ``now``, in pieces of ``minutes`` minutes.
    The last hour is broken by a restart: the recorder stops 20 minutes into
    it and is back 90 seconds later.  The piece it stops in ends early and
    goes on in a second file; a piece that would begin while it is away
    begins late.
    """
    top = as_utc(now).replace(minute=0, second=0, microsecond=0)
    piece = timedelta(minutes=minutes)
    stop = top - timedelta(hours=1) + timedelta(seconds=1200)
    back = stop + timedelta(seconds=90)
    begin = top - timedelta(hours=hours)
    while begin < top:
        end = begin + piece
        if end <= stop or begin >= back:
            yield begin, piece.total_seconds(), 1
        elif begin < stop:
            yield begin, (stop - begin).total_seconds(), 1
            yield back, (end - back).total_seconds(), 2
        else:
            yield back, (end - back).total_seconds(), 1
        begin = end


def demo_episodes(hours: int, now: datetime) -> list[tuple[int, int, datetime, datetime]]:
    """Id, show, beginning and end of the episodes over the demo recordings."""
    top = as_utc(now).replace(minute=0, second=0, microsecond=0)
    half = timedelta(minutes=30)
    episodes = []
    begin = top - timedelta(hours=hours)
    number = 0
    while begin < top:
        number += 1
        # half hour, hour, half hour, ... so that the long episodes cross the hour files
        end = min(top, begin + (half if number % 2 else timedelta(hours=1)))
        episodes.append((1000 + number, 1 + number % 3, begin, end))
        begin = end
    return episodes


def build_demo(folder: Path, ffmpeg: str, hours: int, now: datetime) -> Path:
    """
    The demo recordings as files with the file times of recordings, and a
    programme over them for ``dev-load``.  Returns the programme file.
    """
    folder = Path(folder)
    for begin, seconds, part in demo_recordings(hours, now):
        hour = begin.replace(minute=0, second=0, microsecond=0)
        make_recording(folder / "recordings" / recording_name(hour, part), begin, seconds, ffmpeg)
    top = as_utc(now).replace(minute=0, second=0, microsecond=0)
    programme = {
        "window": {"from_utc": to_iso(top - timedelta(hours=hours)), "to_utc": to_iso(top)},
        "shows": DEMO_SHOWS,
        "episodes": [
            {"id": number, "show_id": show, "starts_utc": to_iso(begin), "ends_utc": to_iso(end)}
            for number, show, begin, end in demo_episodes(hours, now)
        ],
    }
    target = folder / "programme.json"
    target.write_text(json.dumps(programme, indent=1), encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# delivered the way the export of RASTATIME delivers
# ---------------------------------------------------------------------------


def rfc3339(moment: datetime, zone: tzinfo) -> str:
    """A time as the export writes it: milliseconds and the offset of the station."""
    return moment.astimezone(zone).isoformat(timespec="milliseconds")


def upload(folder: Path, name: str, content: bytes | Path) -> Path:
    """Put a file the way the export uploads: under a ``.part`` name, then renamed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (name + ".part")
    if isinstance(content, bytes):
        part.write_bytes(content)
    else:
        shutil.copyfile(content, part)
    os.replace(part, folder / name)
    return folder / name


def export_name(
    begin: datetime, zone: tzinfo, part: int = 1, minutes: Optional[int] = None
) -> tuple[str, str]:
    """
    Day folder and file name of a recording that began at ``begin``: named
    after the piece of ``minutes`` minutes it lies in (an hour when not said).
    """
    local = piece_start(begin.astimezone(zone), minutes or PIECE_MINUTES[0])
    suffix = "" if part == 1 else f".{part}"
    return f"{local:%Y-%m-%d}", f"{local:%Y-%m-%d %H-%M}{suffix}.mp3"


def meta_of(
    audio: Path,
    name: str,
    created: datetime,
    modified: datetime,
    zone: tzinfo,
    minutes: Optional[int] = None,
) -> dict:
    """
    The meta file of an audio part.  With ``minutes`` it names the piece the
    part belongs to, as the export does since revision g of the contract;
    without, it is the meta file of an export from before.
    """
    meta = {
        "schema_version": 1,
        "file": name,
        "size": Path(audio).stat().st_size,
        "sha256": sha256_of(audio),
        "created": rfc3339(created, zone),
        "modified": rfc3339(modified, zone),
    }
    if minutes is not None:
        meta["segment_start"] = rfc3339(piece_start(created.astimezone(zone), minutes), zone)
        meta["segment_minutes"] = minutes
    return meta


def deliver_part(
    inbox: Path,
    audio: Path,
    created: datetime,
    modified: datetime,
    zone: tzinfo,
    part: int = 1,
    minutes: Optional[int] = None,
) -> str:
    """An audio part and then its meta file.  Returns the name of the part."""
    day, name = export_name(created, zone, part, minutes)
    upload(Path(inbox) / day, name, Path(audio))
    meta = meta_of(audio, name, created, modified, zone, minutes)
    upload(Path(inbox) / day, name + ".meta.json", json.dumps(meta, indent=1).encode())
    return name


def deliver_cue(
    inbox: Path,
    hour: datetime,
    zone: tzinfo,
    parts: Iterable[tuple[str, float]],
    marks: Iterable[dict] = (),
    number: int = 1,
    minutes: Optional[int] = None,
) -> str:
    """
    The cue file of the piece that began at ``hour``; ``parts`` are (file,
    offset).  With ``minutes`` it says how long the piece is; without, it is
    a cue file from before revision g of the contract: an hour.
    """
    local = hour.astimezone(zone)
    wall = local.replace(tzinfo=None)
    parts = list(parts)
    offset = local.utcoffset()
    sign = "-" if offset < timedelta(0) else "+"
    ahead = abs(offset) // timedelta(minutes=1)
    first_offset = parts[0][1] if parts else 0.0
    cue = {
        "version": 1,
        "recording": parts[0][0] if parts else "",
        "hour_start": wall.isoformat(),
        "hour_start_utc": as_utc(hour).isoformat(),
        "utc_offset": f"{sign}{ahead // 60:02d}:{ahead % 60:02d}",
        "audio_start": (wall + timedelta(seconds=first_offset)).isoformat(),
        "audio_start_offset": first_offset,
        "parts": [
            {
                "file": file,
                "start": (wall + timedelta(seconds=seconds)).isoformat(),
                "offset": seconds,
            }
            for file, seconds in parts
        ],
        "marks": list(marks),
    }
    if minutes is not None:
        cue["segment_minutes"] = minutes
    suffix = "" if number == 1 else f".{number}"
    name = f"{local:%Y-%m-%d %H-%M}{suffix}.cues.json"
    upload(Path(inbox) / f"{local:%Y-%m-%d}", name, json.dumps(cue, indent=1).encode())
    return name


def extract_of(
    generated: datetime,
    zone: tzinfo,
    shows: Iterable[dict],
    episodes: Iterable[tuple[int, int, datetime, datetime]],
    days: int = 7,
    **more,
) -> dict:
    """
    A data extract made at ``generated``: the day of the station and
    ``days`` days back.  The ``colour`` of a show goes out the way RASTATIME
    names it.
    """
    local = generated.astimezone(zone)
    start = datetime.combine(local.date() - timedelta(days=days), time(0), zone)
    listed = []
    for show in shows:
        entry = {"description": None, "genre": None, "url": None, **show}
        if "colour" in entry:
            entry["color"] = "ffffff"
            entry["background_color"] = entry.pop("colour")
        listed.append(entry)
    return {
        "schema_version": 1,
        "generated": rfc3339(generated, zone),
        "window": {"start": rfc3339(start, zone), "end": rfc3339(generated, zone)},
        "station": {"name": "Example Radio", "timezone": "Europe/Berlin"},
        "shows": listed,
        "episodes": [
            {
                "id": number,
                "show_id": show,
                "starts": rfc3339(begin, zone),
                "ends": rfc3339(end, zone),
                "description": None,
            }
            for number, show, begin, end in episodes
        ],
        "history": [],
        **more,
    }


def demo_upcoming(
    now: datetime, zone: tzinfo, days: int
) -> list[tuple[int, int, datetime, datetime]]:
    """
    Id, show, beginning and end of what is planned for the rest of the day
    of ``now`` and the ``days`` days after it: three episodes a day, one of
    every demo show.
    """
    local = as_utc(now).astimezone(zone)
    planned = []
    number = 5000
    for ahead in range(days + 1):
        day = local.date() + timedelta(days=ahead)
        for show, hour, hours in ((1, 7, 2), (2, 12, 1), (3, 21, 2)):
            begin = datetime.combine(day, time(hour), zone)
            number += 1
            if begin > local:
                planned.append((number, show, begin, begin + timedelta(hours=hours)))
    return planned


def upcoming_of(
    now: datetime,
    zone: tzinfo,
    days: int,
    episodes: Optional[Iterable[tuple[int, int, datetime, datetime]]] = None,
) -> dict:
    """
    The key ``upcoming`` of a data extract made at ``now``
    (docs/RASTAREWIND_EXPORT_UPCOMING.md): what is planned up to the end of
    the ``days``-th day after the day of the station - ``episodes``, or the
    demo dates.
    """
    local = as_utc(now).astimezone(zone)
    until = datetime.combine(local.date() + timedelta(days=days + 1), time(0), zone)
    planned = demo_upcoming(now, zone, days) if episodes is None else episodes
    return {
        "end": rfc3339(until, zone),
        "episodes": [
            {
                "id": number,
                "show_id": show,
                "starts": rfc3339(begin, zone),
                "ends": rfc3339(end, zone),
                "description": None,
            }
            for number, show, begin, end in planned
        ],
    }


def make_picture(
    path: Path, ffmpeg: str, colour: str = "336699", size: tuple[int, int] = (640, 480)
) -> None:
    """
    A picture in one colour with a grid on it.  What it is follows from the
    name of ``path``; a PNG is made so that it can be seen through.
    """
    path = Path(path)
    kind = path.suffix.lower()
    source = f"color=c=0x{colour}:s={size[0]}x{size[1]},drawgrid=w=80:h=80:t=6:c=0xffffff80"
    command = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", source, "-frames:v", "1"]
    if kind == ".png":
        command += ["-vf", "format=rgba,colorchannelmixer=aa=0.8", "-c:v", "png"]
    elif kind == ".webp":
        command += ["-c:v", "libwebp"]
    else:
        command += ["-c:v", "mjpeg", "-q:v", "4", "-pix_fmt", "yuvj420p"]
    subprocess.run([*command, "-f", "image2", str(path)], check=True, capture_output=True)


def deliver_picture(inbox: Path, source: Path) -> str:
    """Put a picture into the inbox under the name its content gives it.  Returns the name."""
    source = Path(source)
    name = hashlib.sha256(source.read_bytes()).hexdigest() + source.suffix.lower()
    upload(Path(inbox) / "images", name, source)
    return name


def deliver_extract(inbox: Path, extract: dict) -> Path:
    return upload(Path(inbox), "rastatime-export.json", json.dumps(extract, indent=1).encode())


def export_demo(
    inbox: Path,
    ffmpeg: str,
    hours: int,
    now: datetime,
    zone: tzinfo,
    pictures: bool = False,
    minutes: int = PIECE_MINUTES[0],
    ahead: int = 0,
) -> int:
    """
    Deliver the demo recordings into ``inbox``, piece by piece - ``minutes``
    minutes each - and in the order of the export: audio parts, meta files,
    cue file; the data extract at the end.  Returns the number of audio
    parts.  With ``pictures`` every show that has a colour gets a picture in
    it, and the station one too: delivered before the extract that names
    them.  With ``ahead`` the extract says what is planned for that many
    days ahead.
    """
    inbox = Path(inbox)
    by_piece: dict[datetime, list[tuple[datetime, float, int]]] = {}
    for begin, seconds, part in demo_recordings(hours, now, minutes):
        by_piece.setdefault(piece_start(begin, minutes), []).append((begin, seconds, part))
    episodes = demo_episodes(hours, now)
    names = {show["id"]: show["name"] for show in DEMO_SHOWS}
    delivered = 0
    with tempfile.TemporaryDirectory() as scratch:
        for start, recordings in by_piece.items():
            parts = []
            for begin, seconds, part in recordings:
                audio = Path(scratch) / "recording.mp3"
                make_recording(audio, begin, seconds, ffmpeg)
                name = deliver_part(
                    inbox, audio, begin, begin + timedelta(seconds=seconds), zone, part, minutes
                )
                parts.append((name, (begin - start).total_seconds()))
                delivered += 1
            marks = [
                {
                    "t": (begin - start).total_seconds(),
                    "kind": "show",
                    "event": "start",
                    "name": names[show],
                }
                for _, show, begin, _ in episodes
                if start <= begin < start + timedelta(minutes=minutes)
            ]
            deliver_cue(inbox, start, zone, parts, marks, minutes=minutes)
    shows, more = DEMO_SHOWS, {}
    if pictures:
        with tempfile.TemporaryDirectory() as scratch:
            shows = []
            for show in DEMO_SHOWS:
                if "colour" in show:
                    made = Path(scratch) / f"show-{show['id']}.jpg"
                    make_picture(made, ffmpeg, show["colour"])
                    show = {**show, "image": deliver_picture(inbox, made)}
                shows.append(show)
            logo = Path(scratch) / "station.png"
            make_picture(logo, ffmpeg, "111827", (512, 512))
            station = {"name": "Example Radio", "timezone": "Europe/Berlin"}
            more["station"] = {**station, "image": deliver_picture(inbox, logo)}
    if ahead:
        more["upcoming"] = upcoming_of(now, zone, ahead)
    deliver_extract(inbox, extract_of(as_utc(now), zone, shows, episodes, **more))
    return delivered


def main(argv: list[str] | None = None) -> int:
    from .cutter import ToolMissing, find_tool

    parser = argparse.ArgumentParser(
        prog="rastarewind.testdata", description="write generated recordings and a programme"
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--inbox", help="inbox to deliver into, the way RASTATIME does")
    target.add_argument("--out", help="folder to write recordings and a programme file into")
    parser.add_argument("--hours", type=int, default=2, help="hours of audio (default 2)")
    parser.add_argument(
        "--piece-minutes",
        type=int,
        default=PIECE_MINUTES[0],
        choices=PIECE_MINUTES,
        help="with --inbox: length of a delivered piece in minutes (default 60)",
    )
    parser.add_argument(
        "--pictures", action="store_true", help="with --inbox: deliver pictures of shows too"
    )
    parser.add_argument(
        "--days-ahead",
        type=int,
        default=0,
        help="with --inbox: say what is planned for this many days ahead (default 0: nothing)",
    )
    parser.add_argument("--ffmpeg-dir", default="", help="folder with ffmpeg (default: PATH)")
    args = parser.parse_args(argv)
    if not 1 <= args.hours <= 48:
        parser.error("--hours must be between 1 and 48")
    if not 0 <= args.days_ahead <= 60:
        parser.error("--days-ahead must be between 0 and 60")
    try:
        ffmpeg = find_tool("ffmpeg", args.ffmpeg_dir)
    except ToolMissing as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    now = datetime.now(UTC)
    if args.inbox:
        # the zone of this machine stands for the zone of the station
        zone = now.astimezone().tzinfo
        delivered = export_demo(
            Path(args.inbox),
            ffmpeg,
            args.hours,
            now,
            zone,
            args.pictures,
            args.piece_minutes,
            args.days_ahead,
        )
        print(f"delivered {delivered} recording(s) and a data extract into {args.inbox}")
        return 0
    programme = build_demo(Path(args.out), ffmpeg, args.hours, now)
    print(f"recordings: {Path(args.out) / 'recordings'}")
    print(f"programme:  {programme}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
