"""
The inbox: what RASTATIME delivered is checked, taken over and noted.

RASTATIME pushes its recording in pieces - an hour each, or 30, 15 or 10
minutes when the studio sets it so -, a meta file for each, cue files and one
data extract by SFTP into the inbox (the contract is
``docs/RASTAREWIND_EXPORT.md``).  The account that delivers can write there
and nowhere else.  ``receive``, called at the start of every run, empties
the inbox:

* the data extract is taken out and checked, and its programme goes into the
  state; an extract that is not what the contract describes changes nothing;
* an audio part is taken when its meta file is there and size and checksum
  agree with it: the file is copied into the raw folder - out of reach of
  the account that delivered it - and noted with the file times of the
  studio, which only the meta file knows;
* a cue file is taken after the audio of its piece;
* a file that fails its check is moved to the rejected folder and reported.

When is everything there?
-------------------------

The run cuts an episode once every recording that ended before the end of
the episode has arrived (the mark ``COMPLETE_UNTIL``).  The contract leaves
its own mark to the sender (``delivered_until``, optional), so the order of
the delivery has to tell as well.  RASTATIME delivers piece by piece, oldest
first, and inside a piece the audio parts, then their meta files, then the
cue file.  So:

* a cue file is there        - its piece and all pieces before it are complete;
* audio of a piece is there  - all pieces before that piece are complete;
* the extract may say it itself (``delivered_until``, section 7 of the
  contract).

How long a piece is, the meta file and the cue file say (``segment_minutes``);
where they say nothing it is an hour.  The length may change from one piece
to the next, at a full hour.

The mark only moves forward, and it never passes audio that still waits in
the inbox.  The extract is taken before the folders are listed, and the
folders newest day first: whatever the mark then speaks for was delivered
before the look at the folder it lies in.

Order of the steps
------------------

The copy first, the row second, then the delivered audio is deleted, the
meta file last.  The meta file is the ticket: while it lies in the inbox
the part is not done, and the next run finishes it.

A copy, not a rename
--------------------

A renamed file keeps its owner and the permissions it had in the inbox -
those of the account that delivers.  A copy is a new file: it belongs to
this program and gets the permissions of the folder it is made in.  The
checksum is taken while copying, so the file is read once.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Optional

from . import cutter, export, pictures
from .config import Config
from .recordings import (
    AUDIO_FORMATS,
    CUT_FORMATS,
    AudioName,
    begins_piece,
    parse_audio_name,
    parse_sidecar_name,
    read_sidecar,
)
from .store import (
    COMPLETE_UNTIL,
    EXTRACT_GENERATED,
    STATION_DAY,
    STATION_DAY_ENDS,
    STATION_NAME,
    STATION_PICTURE,
    STATION_TIMEZONE,
    TRACK_PICTURES,
    WINDOW_START,
    Store,
)
from .timeutil import to_iso

logger = logging.getLogger("rastarewind")

#: a ``.part`` file, and a file that waits for its other half, is given up
#: when it is older than this
STALE = timedelta(hours=24)
#: an empty day folder is removed when its day lies this many days back
DAY_FOLDER_DAYS = 10
#: a recording that began this much before the completeness mark came late
LATE_TOLERANCE = timedelta(seconds=5)
#: how far the name of a part and its creation time may disagree about the piece
NAME_TOLERANCE = timedelta(seconds=5)
CUE_VERSION = 1
#: name of the extract while it is being checked
INCOMING = "incoming.json"
#: ending of a copy that is not complete yet
COPYING = ".incoming"

_TAKEN, _WAITING, _REJECTED = "taken", "waiting", "rejected"


@dataclass
class Received:
    #: audio parts taken over
    taken: int = 0
    #: cue files taken over
    cues: int = 0
    #: pictures of shows and tracks taken over
    pictures: int = 0
    #: repeated deliveries of what was already here, dropped
    repeated: int = 0
    #: deliveries that were refused and moved to the rejected folder
    rejected: int = 0
    #: audio parts that lie in the inbox and could not be taken yet
    waiting: int = 0
    #: files in the inbox that are not part of the export
    foreign: int = 0
    #: a new data extract was taken over
    extract: bool = False
    errors: list[str] = field(default_factory=list)
    #: (from, to, replaced) of recordings that came late or replaced an
    #: earlier delivery: episodes over that time have to be cut again
    again: list[tuple[datetime, datetime, bool]] = field(default_factory=list)


@dataclass
class _Part:
    name: AudioName
    audio: bool = False
    meta: bool = False


@dataclass
class _Piece:
    """What lies in the inbox of one piece of the recording."""

    folder: Path
    parts: dict[str, _Part] = field(default_factory=dict)
    cues: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# small steps
# ---------------------------------------------------------------------------


def _age(path: Path, now: datetime) -> timedelta:
    return now - datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _copy(source: Path, target: Path) -> tuple[Path, str]:
    """
    Copy ``source`` next to ``target`` under a name that marks it as not
    complete.  Returns that copy and the SHA-256 of what was read.
    """
    copy = target.with_name(target.name + COPYING)
    digest = hashlib.sha256()
    with open(source, "rb") as reader, open(copy, "wb") as writer:
        for block in iter(lambda: reader.read(1024 * 1024), b""):
            digest.update(block)
            writer.write(block)
        writer.flush()
        os.fsync(writer.fileno())
    return copy, digest.hexdigest()


def _bring(source: Path, target: Path) -> None:
    """Copy a delivered file into place and delete it where it was delivered."""
    copy, _ = _copy(source, target)
    os.replace(copy, target)
    source.unlink()


def _aside(cfg: Config, path: Path, as_name: str = "") -> None:
    cfg.rejected_dir.mkdir(parents=True, exist_ok=True)
    os.replace(path, cfg.rejected_dir / (as_name or path.name))


def _reject(cfg: Config, path: Path, reason: str, got: Received, as_name: str = "") -> None:
    """Move a delivered file to the rejected folder and report it."""
    name = as_name or path.name
    try:
        _aside(cfg, path, as_name)
    except OSError as exc:
        got.errors.append(f"{name} refused ({reason}), and it cannot be moved aside: {exc}")
        return
    got.rejected += 1
    got.errors.append(f"{name} refused: {reason}")


def _advance(store: Store, candidate: datetime, now: datetime) -> None:
    """Move the completeness mark forward to ``candidate``."""
    if candidate > now + export.FUTURE_TOLERANCE:
        # a piece that has not ended on this machine's clock cannot be complete
        logger.warning("completeness until %s lies in the future; left out", to_iso(candidate))
        return
    current = store.get_instant(COMPLETE_UNTIL)
    if current is None or candidate > current:
        store.set_instant(COMPLETE_UNTIL, candidate)


def _piece_start(
    name: AudioName, created: datetime, minutes: Optional[int]
) -> Optional[datetime]:
    """
    The beginning of the piece a part is named after, as an instant: the wall
    clock of the name with the UTC offset of the creation time.  None when
    name, length and creation time do not tell the same piece - a length
    nobody knows, a name at which no piece of that length begins, or a file
    opened outside the piece - then the name tells nothing.
    """
    if minutes is None or not begins_piece(name.minute, minutes):
        return None
    wall = datetime.fromisoformat(f"{name.day}T{name.hour:02d}:{name.minute:02d}:00")
    start = wall.replace(tzinfo=created.tzinfo)
    if not -NAME_TOLERANCE <= created - start <= timedelta(minutes=minutes) + NAME_TOLERANCE:
        return None
    return start


# ---------------------------------------------------------------------------
# the data extract
# ---------------------------------------------------------------------------


def _take_extract(cfg: Config, store: Store, now: datetime, got: Received) -> Optional[datetime]:
    """
    Take the extract out of the inbox and its programme into the state.
    Returns the instant up to which RASTATIME says it has delivered, if it
    says so.
    """
    source = cfg.inbox_dir / export.EXTRACT_NAME
    held = cfg.extract_dir / INCOMING
    try:
        cfg.extract_dir.mkdir(parents=True, exist_ok=True)
        # out of the inbox first: RASTATIME replaces the file by a rename,
        # which must never meet this program reading it
        if source.is_file():
            os.replace(source, held)
        if not held.is_file():
            return None
    except OSError as exc:
        got.errors.append(f"{export.EXTRACT_NAME} cannot be taken out of the inbox: {exc}")
        return None
    try:
        extract = export.read_extract(held, now)
    except export.ContractError as exc:
        _reject(cfg, held, str(exc), got, as_name=export.EXTRACT_NAME)
        return None

    last = store.get_instant(EXTRACT_GENERATED)
    if last is not None and extract.generated <= last:
        if extract.generated < last:
            logger.warning(
                "data extract of %s is older than the one in use; left out",
                to_iso(extract.generated),
            )
        held.unlink(missing_ok=True)
        return None

    store.apply_programme(
        extract.shows, extract.episodes, extract.window_start, extract.window_end
    )
    # what is planned for the days ahead: only the list of this extract counts
    store.set_upcoming(extract.upcoming, extract.upcoming_end)
    store.set_meta(STATION_DAY, extract.day.isoformat())
    store.set_instant(STATION_DAY_ENDS, extract.day_ends)
    store.set_instant(WINDOW_START, extract.window_start)
    store.set_meta(STATION_NAME, extract.station_name or None)
    store.set_meta(STATION_TIMEZONE, extract.timezone or None)
    store.set_meta(STATION_PICTURE, extract.station_image)
    covers = json.dumps(list(extract.track_images)) if extract.track_images else None
    store.set_meta(TRACK_PICTURES, covers)
    # last: until this is written, a run that died here takes the extract again
    store.set_instant(EXTRACT_GENERATED, extract.generated)
    try:
        _bring(held, cfg.extract_dir / export.EXTRACT_NAME)
    except OSError as exc:
        got.errors.append(f"{export.EXTRACT_NAME} cannot be kept: {exc}")
    got.extract = True
    if extract.unnamed_shows:
        logger.warning(
            "data extract: show(s) without a name left out with their episodes: %s",
            ", ".join(str(show_id) for show_id in extract.unnamed_shows),
        )
    logger.info(
        "data extract of %s: %d show(s), %d episode(s), day of the station %s",
        to_iso(extract.generated),
        len(extract.shows),
        len(extract.episodes),
        extract.day.isoformat(),
    )
    if extract.upcoming_left_out:
        logger.warning(
            "data extract: %d planned episode(s) cannot be read; left out",
            extract.upcoming_left_out,
        )
    if extract.upcoming_end is not None:
        logger.info(
            "data extract: %d episode(s) planned up to %s",
            len(extract.upcoming),
            to_iso(extract.upcoming_end),
        )
    return extract.delivered_until


# ---------------------------------------------------------------------------
# looking into the inbox
# ---------------------------------------------------------------------------


def _day_of(name: str) -> Optional[date]:
    if len(name) != 10:
        return None
    try:
        return date.fromisoformat(name)
    except ValueError:
        return None


def _drop_stale_part(path: Path, now: datetime, got: Received) -> None:
    """A ``.part`` file is an upload that is running - or one that was given up."""
    try:
        if _age(path, now) >= STALE:
            path.unlink()
            logger.info("stale upload %s deleted", path.name)
    except OSError as exc:
        got.errors.append(f"{path.name}: {exc}")


def _look(cfg: Config, now: datetime, got: Received) -> dict[tuple[str, int, int], _Piece]:
    """What lies in the day folders, by day, hour and minute of the names."""
    pieces: dict[tuple[str, int, int], _Piece] = {}
    # the newest day first, see the top of this file
    for entry in sorted(os.scandir(cfg.inbox_dir), key=lambda found: found.name, reverse=True):
        day = _day_of(entry.name) if entry.is_dir() else None
        if day is None:
            if entry.is_file() and entry.name.endswith(export.PART_SUFFIX):
                _drop_stale_part(Path(entry.path), now, got)
            elif entry.name not in (export.EXTRACT_NAME, export.OUTBOX_NAME, export.IMAGES_NAME):
                # the outbox is ours: what the studio may fetch; the pictures
                # have been looked at before
                got.foreign += 1
            continue
        folder = Path(entry.path)
        items = sorted(os.scandir(folder), key=lambda found: found.name)
        if not items:
            _drop_old_folder(folder, day, now, got)
            continue
        for item in items:
            name = item.name
            if not item.is_file():
                got.foreign += 1
            elif name.endswith(export.PART_SUFFIX):
                _drop_stale_part(Path(item.path), now, got)
            elif not _sort_in(pieces, folder, entry.name, name):
                got.foreign += 1
    return pieces


def _sort_in(pieces: dict, folder: Path, day: str, name: str) -> bool:
    """Put a file name where it belongs; False for a name that is not part of the export."""
    is_meta = name.endswith(export.META_SUFFIX)
    audio_name = name[: -len(export.META_SUFFIX)] if is_meta else name
    parsed = parse_audio_name(audio_name, AUDIO_FORMATS)
    cue = None if parsed or is_meta else parse_sidecar_name(name)
    found = parsed or cue
    # a file lies in the folder of the day its name tells, or it is not ours
    if found is None or found.day != day:
        return False
    piece = pieces.setdefault((found.day, found.hour, found.minute), _Piece(folder))
    if cue:
        piece.cues.append(name)
        return True
    part = piece.parts.setdefault(audio_name, _Part(parsed))
    if is_meta:
        part.meta = True
    else:
        part.audio = True
    return True


def _drop_old_folder(folder: Path, day: date, now: datetime, got: Received) -> None:
    """
    Remove an empty day folder that RASTATIME no longer delivers into.  A
    young one stays although it is empty: RASTATIME made it and fills it.
    """
    try:
        if day < now.date() - timedelta(days=DAY_FOLDER_DAYS) and _age(folder, now) >= STALE:
            folder.rmdir()
    except OSError as exc:
        got.errors.append(f"{folder.name}: {exc}")


# ---------------------------------------------------------------------------
# taking over
# ---------------------------------------------------------------------------


def _take_part(
    cfg: Config,
    store: Store,
    folder: Path,
    audio_name: str,
    part: _Part,
    now: datetime,
    got: Received,
) -> tuple[str, Optional[datetime], bool]:
    """
    Take one audio part.  Returns what became of it, the beginning of its
    piece when it is here now, and whether a schema version stood in the way.
    """
    audio = folder / audio_name
    ticket = folder / (audio_name + export.META_SUFFIX)
    raw = cfg.raw_dir / audio_name

    if not part.meta:
        # the meta file follows its audio within seconds; not for ever
        if _age(audio, now) < STALE:
            return _WAITING, None, False
        _reject(cfg, audio, "its meta file never came", got)
        return _REJECTED, None, False
    try:
        meta = export.read_meta(ticket, audio_name)
    except export.UnknownVersion:
        # not for this program to guess: everything stays where it is
        return _WAITING, None, True
    except export.ContractError as exc:
        if part.audio:
            _aside(cfg, audio)
        _reject(cfg, ticket, f"meta file {exc}", got)
        return _REJECTED, None, False

    row = store.raw_file(audio_name)
    if row is not None and row["sha256"] == meta.sha256 and raw.is_file():
        # delivered a second time (contract section 5) - or the last step of
        # a run that did not get to delete the meta file
        if part.audio:
            audio.unlink()
            got.repeated += 1
        ticket.unlink()
        return _TAKEN, _piece_start(part.name, meta.created, meta.segment_minutes), False

    if not part.audio:
        # a meta file whose audio is nowhere
        if _age(ticket, now) < STALE:
            return _WAITING, None, False
        _reject(cfg, ticket, "its audio never came", got)
        return _REJECTED, None, False
    size = audio.stat().st_size
    wrong = f"{size} bytes, the meta file says {meta.size}" if size != meta.size else ""
    if not wrong:
        copy, sha256 = _copy(audio, raw)
        if sha256 != meta.sha256:
            copy.unlink()
            wrong = "checksum differs from the meta file"
    if wrong:
        _aside(cfg, audio)
        _reject(cfg, ticket, f"{audio_name}: {wrong}", got)
        return _REJECTED, None, False

    replaced = row is not None
    mark = store.get_instant(COMPLETE_UNTIL)
    os.replace(copy, raw)  # the file first ...
    store.upsert_raw_file(  # ... then the row ...
        audio_name, str(raw), meta.size, meta.created, meta.modified, now, sha256=meta.sha256
    )
    if part.name.ext not in CUT_FORMATS:
        note = f"format {part.name.ext} is not published"
        store.set_raw_span(audio_name, 0.0, None, "", note)
        logger.warning("%s: %s", audio_name, note)
    audio.unlink()
    ticket.unlink()  # ... and the ticket last
    got.taken += 1

    if replaced:
        logger.warning("%s was delivered again with other content; it replaces", audio_name)
        got.again.append((meta.created, meta.modified, True))
    elif mark is not None and meta.created < mark - LATE_TOLERANCE:
        logger.warning("%s came after later recordings", audio_name)
        got.again.append((meta.created, meta.modified, False))
    start = _piece_start(part.name, meta.created, meta.segment_minutes)
    if start is None:
        logger.warning(
            "%s: name, length of the piece and creation time do not go together", audio_name
        )
    return _TAKEN, start, False


def _take_cue(cfg: Config, folder: Path, name: str, got: Received) -> Optional[datetime]:
    """Take a cue file.  Returns the end of its piece when it tells it."""
    path = folder / name
    sidecar = read_sidecar(path)
    if sidecar is None:
        _reject(cfg, path, "not a cue file", got)
        return None
    if sidecar.version != CUE_VERSION:
        _reject(cfg, path, f"cue file version {sidecar.version}", got)
        return None
    _bring(path, cfg.raw_dir / name)
    got.cues += 1
    return sidecar.ends


def _take_picture(cfg: Config, path: Path, ffprobe: str, got: Received) -> None:
    name = path.name
    target = cfg.pictures_dir / name
    if target.is_file():
        # the same name is the same content: delivered again
        path.unlink()
        return
    cfg.pictures_dir.mkdir(parents=True, exist_ok=True)
    copy, digest = _copy(path, target)
    try:
        if digest != name[:64]:
            raise pictures.PictureError("its content is not what its name says")
        pictures.check(copy, name, ffprobe)
    except pictures.PictureError as exc:
        copy.unlink(missing_ok=True)
        _reject(cfg, path, str(exc), got)
        return
    except pictures.ToolTrouble as exc:
        copy.unlink(missing_ok=True)
        logger.warning("picture %s: %s; it waits in the inbox", name, exc)
        return
    os.replace(copy, target)
    path.unlink()
    got.pictures += 1


def _take_pictures(cfg: Config, now: datetime, got: Received) -> None:
    """
    The pictures of shows and tracks (docs/RASTAREWIND_EXPORT_PICTURES.md).
    A picture is called after its content, so it needs no meta file: it is
    taken when its content is what its name says and is a picture of the
    kind its extension tells.  Taken pictures are kept, never served.
    """
    folder = cfg.inbox_dir / export.IMAGES_NAME
    try:
        if not folder.is_dir():
            return
        entries = sorted(os.scandir(folder), key=lambda found: found.name)
    except OSError as exc:
        got.errors.append(f"{export.IMAGES_NAME}: {exc}")
        return
    ffprobe = ""
    for entry in entries:
        path, name = Path(entry.path), entry.name
        try:
            if not entry.is_file():
                got.foreign += 1
            elif name.endswith(export.PART_SUFFIX):
                _drop_stale_part(path, now, got)
            elif export.picture_name(name) is None:
                _reject(cfg, path, "not the name of a picture", got)
            elif entry.stat().st_size > pictures.MAX_BYTES:
                limit = pictures.MAX_BYTES // (1024 * 1024)
                _reject(cfg, path, f"a picture may have {limit} MB at most", got)
            else:
                ffprobe = ffprobe or cutter.find_tool("ffprobe", cfg.ffmpeg_dir)
                _take_picture(cfg, path, ffprobe, got)
        except cutter.ToolMissing:
            return  # nothing can be checked without the tool: they wait
        except OSError as exc:
            got.errors.append(f"{name}: {exc}")


def receive(cfg: Config, store: Store, now: datetime) -> Received:
    """Empty the inbox.  Never raises for what is wrong with a delivered file."""
    got = Received()
    if not cfg.inbox_dir.is_dir():
        if cfg.inbox is not None:
            got.errors.append(f"inbox folder not found: {cfg.inbox_dir}")
        return got

    # before the extract that names them
    _take_pictures(cfg, now, got)
    delivered_until = _take_extract(cfg, store, now, got)
    try:
        pieces = _look(cfg, now, got)
    except OSError as exc:
        got.errors.append(f"inbox cannot be read: {exc}")
        return got

    blocked = False
    unknown_versions = 0
    for key in sorted(pieces):
        piece = pieces[key]
        starts = []
        for audio_name, part in sorted(piece.parts.items(), key=lambda item: item[1].name.part):
            try:
                outcome, start, version = _take_part(
                    cfg, store, piece.folder, audio_name, part, now, got
                )
            except OSError as exc:
                got.errors.append(f"{audio_name}: {exc}")
                outcome, start, version = _WAITING, None, False
            unknown_versions += version
            if outcome == _WAITING:
                got.waiting += 1
                blocked = True
            elif start is not None:
                starts.append(start)
        if blocked:
            # nothing behind audio that waits counts as complete; the cue
            # files stay where they are and are taken once it is in
            continue
        for start in starts:
            _advance(store, start, now)
        for name in sorted(piece.cues, key=lambda cue: parse_sidecar_name(cue).part):
            try:
                piece_end = _take_cue(cfg, piece.folder, name, got)
            except OSError as exc:
                got.errors.append(f"{name}: {exc}")
                continue
            if piece_end is not None:
                _advance(store, piece_end, now)
    if delivered_until is not None and not blocked:
        _advance(store, delivered_until, now)

    if unknown_versions:
        got.errors.append(
            f"{unknown_versions} meta file(s) state a schema version this program does not "
            "know; their recordings wait in the inbox"
        )
    if got.foreign:
        logger.warning(
            "%d file(s) in the inbox are not part of the export; left alone", got.foreign
        )
    if got.pictures:
        logger.info("inbox: %d picture(s) taken", got.pictures)
    if got.taken or got.cues or got.repeated:
        logger.info(
            "inbox: %d recording(s) and %d cue file(s) taken, %d repeated",
            got.taken,
            got.cues,
            got.repeated,
        )
    return got
