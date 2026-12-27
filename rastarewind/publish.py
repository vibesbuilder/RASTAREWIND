"""
One run: take in what was delivered, take down what must not be online, then
publish what is due.

Order of a run
--------------

0. Receiving - always.  What RASTATIME delivered into the inbox is checked
   and taken over (``receiver``).  An episode whose recording came late, or
   was delivered again with other content, is sent back to be cut again.
1. Removal - always, also while the master switch is off.  A published
   episode goes offline when the switch is off, when its show is excluded,
   when RASTATIME no longer has the episode, when its times were changed
   there (it is cut again), or when it has expired (see ``expires_at``).
2. Sweep - every file in the public folder that looks like a published
   episode and that no publication row stands for is deleted.  The state file
   is the truth; the sweep makes the folder agree with it, whatever went
   wrong before (a crash between two steps, a file that could not be deleted).
3. Publish - only while the switch is on: cut the episodes whose recordings
   are complete and that have not expired.  An episode that is still running
   is published as far as its recordings reach, and cut again when more has
   arrived; the file it replaces stays online a little longer for those who
   are listening to it (``SUPERSEDED_STAYS``).  An episode that went because
   its days were over comes back when the window is made longer, as far as
   there are recordings to cut it from (``COMES_BACK_FOR``).
4. Retention - recordings older than the retention are deleted, with
   their cue files and with the files that were refused.

After the removal and after the publishing, the list of what is online is
written for the player (``player``).  Last of all, where the station has
switched that on, the devices of listeners are told of the episodes that
have become whole (``push``).

A published file is named by a random token.  Nothing in the name tells the
show or the time, and nothing but the state file knows which token belongs
to which episode.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from . import app, cards, cutter, pictures, player, push, receiver, report, stats
from .config import Config
from .recordings import (
    AUDIO_FORMATS,
    ProbeError,
    parse_audio_name,
    parse_sidecar_name,
    probe,
    resolve_start,
)
from .store import (
    COMPLETE_UNTIL,
    LAST_RUN,
    STATION_DAY,
    STATION_DAY_ENDS,
    STATION_NAME,
    Store,
)
from .timeline import AudioFile, build_plan
from .timeutil import as_utc, from_iso, to_iso

PUBLISHED = "published"
FAILED = "failed"
NO_AUDIO = "no_audio"
EXPIRED = "expired"

#: what a published file is called: 32 hex digits and the extension
TOKEN_FILE = re.compile(r"^[0-9a-f]{32}\.mp3$")
#: a failed episode is tried again after this many minutes (one entry per attempt)
RETRY_MINUTES = (5, 15, 60, 240)
MAX_ATTEMPTS = len(RETRY_MINUTES) + 1
#: rows of episodes that ended longer ago than this are dropped (days)
KEEP_HISTORY_DAYS = 60
#: an hour on top of the days an episode may stay: the day of a clock change
#: is an hour longer
CLOCK_CHANGE = timedelta(hours=1)
#: a running episode is published once this much of it is there, and cut
#: again when this much more has arrived
PARTIAL_STEP = timedelta(minutes=10)
#: a published file that a longer cut of its episode has replaced stays
#: online this long
SUPERSEDED_STAYS = timedelta(minutes=60)
#: an episode that is not online yet is listed as "on its way" until this
#: long after its end
PENDING_FOR = timedelta(hours=3)
#: an episode that has expired is cut again when the setting gives it more
#: than this from now on.  Twice the hour of a clock change: a report of the
#: studio that moves a midnight by that hour must not bring a whole day back
#: for the rest of it
COMES_BACK_FOR = 2 * CLOCK_CHANGE

logger = logging.getLogger("rastarewind")


@dataclass
class RunResult:
    at: str = ""
    enabled: bool = False
    #: another run held the lock; nothing was done
    skipped: bool = False
    #: recordings taken over from the inbox
    received: int = 0
    #: delivered files that were refused
    rejected: int = 0
    #: recordings that lie in the inbox and could not be taken yet
    inbox_waiting: int = 0
    #: episodes sent back to be cut again
    again: int = 0
    published: int = 0
    no_audio: int = 0
    failed: int = 0
    removed: int = 0
    expired: int = 0
    swept: int = 0
    raw_deleted: int = 0
    #: episodes that are due but were left for the next run
    waiting: int = 0
    errors: list[str] = field(default_factory=list)
    #: what went wrong beside the work of the run: said, and the run is good all the same
    notes: list[str] = field(default_factory=list)
    #: what the look for the devices of listeners found (``push.Told``); None
    #: where there was none - messages are off, or the look went wrong
    push: Optional[push.Told] = None

    @property
    def ok(self) -> bool:
        return not self.errors and not self.failed


# ---------------------------------------------------------------------------
# files
# ---------------------------------------------------------------------------


def ensure_folders(cfg: Config) -> None:
    for folder in (cfg.data_dir, cfg.raw_dir, cfg.work_dir, cfg.public_dir):
        folder.mkdir(parents=True, exist_ok=True)


#: what became of a file that was to go offline
GONE, HELD, STUCK = "gone", "held", "stuck"


def take_offline(path: Path) -> str:
    """
    Delete a published file.  ``GONE`` when it is no longer there.

    A file a web server is sending at this moment refuses to be deleted.
    It is then emptied, so nothing more can be fetched from it, and the
    sweep of a later run deletes it: ``HELD``.  That is no error of a run.
    It lasts as long as somebody fetches the file - a listener who has
    paused may do so for hours -, nothing is wrong with the program in
    that time, and nothing of the episode can be had from an empty file.
    ``STUCK`` is a file that can be neither deleted nor emptied: an error.
    """
    try:
        path.unlink(missing_ok=True)
        return GONE
    except OSError as exc:
        why = exc
    try:
        if path.stat().st_size == 0:
            # emptied by a run before this one, and still fetched
            logger.info("%s is still held by another program; it is empty", path.name)
            return HELD
        with open(path, "r+b") as handle:
            handle.truncate(0)
    except OSError as exc:
        logger.error("cannot delete %s: %s", path.name, why)
        logger.error("cannot empty %s: %s", path.name, exc)
        return STUCK
    logger.warning("cannot delete %s yet, emptied instead: %s", path.name, why)
    return HELD


def _public_name(row) -> str:
    return f"{row['token']}.{row['ext']}"


# ---------------------------------------------------------------------------
# 0. receiving
# ---------------------------------------------------------------------------


def receive_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    got = receiver.receive(cfg, store, now)
    result.received = got.taken
    result.rejected = got.rejected
    result.inbox_waiting = got.waiting
    result.errors.extend(got.errors)
    for starts, ends, replaced in got.again:
        for row in store.publications_over(starts, ends):
            if row["state"] == EXPIRED:
                continue
            # a recording that came late adds nothing to an episode without a hole
            if not replaced and row["state"] == PUBLISHED and (row["missing"] or 0.0) < 0.5:
                continue
            # the row first, as in the removal: the file is an orphan from here on
            store.delete_publication(row["episode_id"])
            if (
                row["state"] == PUBLISHED
                and take_offline(cfg.public_dir / _public_name(row)) == STUCK
            ):
                result.errors.append(f"episode {row['episode_id']}: file could not be deleted")
            result.again += 1
            logger.info("episode %s is cut again: a recording arrived", row["episode_id"])


# ---------------------------------------------------------------------------
# when an episode expires
# ---------------------------------------------------------------------------

#: the day of the station as RASTATIME last reported it, and the midnight
#: that ends it
StationDay = tuple[date, datetime]


def station_day(store: Store) -> Optional[StationDay]:
    day, ends = store.get_meta(STATION_DAY), store.get_instant(STATION_DAY_ENDS)
    if not day or ends is None:
        return None
    try:
        return date.fromisoformat(day), ends
    except ValueError:
        return None


def longest(cfg: Config) -> timedelta:
    """An episode is never online longer than this after it began."""
    return timedelta(days=cfg.publish_days + 1) + CLOCK_CHANGE


def expires_at(
    cfg: Config, station: Optional[StationDay], starts: datetime, local_day: Optional[str]
) -> datetime:
    """
    The moment an episode goes offline.

    By the calendar of the station: an episode stays online on the day it
    began and on the ``publish_days`` days after it, and goes at the midnight
    that ends the last of them.  RASTATIME tells the day of the station and
    the day of every episode; from the last midnight it reported RASTAREWIND
    counts on in steps of 24 hours, so expiry does not wait for the studio.
    Across a clock change such a step is an hour off until the next report.

    And by the clock, whatever was reported: never later than ``longest``
    after the episode began.  That is the rule alone when the day of the
    station or of the episode is not known.

    Both from the setting as it is now: a shortened window takes effect with
    the next run.
    """
    latest = starts + longest(cfg)
    if station is None or not local_day:
        return latest
    day, day_ends = station
    try:
        last_day = date.fromisoformat(local_day) + timedelta(days=cfg.publish_days)
    except ValueError:
        return latest
    return min(latest, day_ends + timedelta(days=(last_day - day).days))


# ---------------------------------------------------------------------------
# 1. removal
# ---------------------------------------------------------------------------


def _reason_to_remove(
    cfg: Config, store: Store, station: Optional[StationDay], row, now: datetime
) -> tuple[str, Optional[datetime]]:
    """Why a published episode must go offline ("" when it may stay), and when it expires."""
    if not cfg.enabled:
        return "switched off", None
    episode = store.episode(row["episode_id"])
    if episode is None or not episode["present"]:
        return "episode removed in RASTATIME", None
    show = store.show(episode["show_id"])
    if cfg.is_excluded(episode["show_id"], show["name"] if show else ""):
        return "show excluded", None
    if (episode["starts_utc"], episode["ends_utc"]) != (row["starts_utc"], row["ends_utc"]):
        return "episode times changed", None
    expires = expires_at(cfg, station, from_iso(episode["starts_utc"]), episode["local_day"])
    return ("expired" if expires <= now else ""), expires


def remove_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    station = station_day(store)
    for row in store.publications(PUBLISHED):
        reason, expires = _reason_to_remove(cfg, store, station, row, now)
        if not reason:
            if row["expires_utc"] != to_iso(expires):
                store.update_publication(row["episode_id"], expires_utc=to_iso(expires))
            continue
        # the row first: from here on the file is an orphan, and the sweep
        # deletes it even when this run dies in the next line
        if reason == "expired":
            store.update_publication(
                row["episode_id"],
                state=EXPIRED,
                token=None,
                removed_utc=to_iso(now),
                updated_utc=to_iso(now),
            )
            result.expired += 1
        else:
            store.delete_publication(row["episode_id"])
            result.removed += 1
        left = take_offline(cfg.public_dir / _public_name(row))
        logger.info("episode %s offline (%s)", row["episode_id"], reason)
        if left == STUCK:
            result.errors.append(f"episode {row['episode_id']}: file could not be deleted")

    # a failed or empty episode whose times were changed gets a fresh start
    for row in store.publications(FAILED) + store.publications(NO_AUDIO):
        episode = store.episode(row["episode_id"])
        if episode is not None and (episode["starts_utc"], episode["ends_utc"]) != (
            row["starts_utc"],
            row["ends_utc"],
        ):
            store.delete_publication(row["episode_id"])

    # files a longer cut has replaced: gone when their time is up, and at
    # once when their episode is no longer online
    online = {row["episode_id"] for row in store.publications(PUBLISHED)}
    for old in store.superseded():
        if old["episode_id"] in online and from_iso(old["remove_utc"]) > now:
            continue
        store.delete_superseded(old["name"])
        if take_offline(cfg.public_dir / old["name"]) == STUCK:
            result.errors.append(f"{old['name']}: replaced file could not be deleted")

    store.prune(now - timedelta(days=KEEP_HISTORY_DAYS))


# ---------------------------------------------------------------------------
# 2. sweep
# ---------------------------------------------------------------------------


def sweep(cfg: Config, store: Store, result: RunResult) -> None:
    """Delete published-looking files nobody stands for, and leftovers of cuts."""
    known = {_public_name(row) for row in store.publications(PUBLISHED)}
    known |= {row["name"] for row in store.superseded()}
    for entry in sorted(cfg.public_dir.iterdir()):
        # only what this program names; anything else in the folder is not ours
        if not entry.is_file() or not TOKEN_FILE.match(entry.name) or entry.name in known:
            continue
        left = take_offline(entry)
        if left == GONE:
            logger.warning("orphan %s deleted", entry.name)
            result.swept += 1
        elif left == HELD:
            # said, and the run is good: it is empty, and it goes when it is free
            result.notes.append(
                f"{entry.name}: held by another program, emptied, not deleted yet"
            )
        else:
            result.errors.append(f"orphan {entry.name} could not be deleted")
    for entry in sorted(cfg.work_dir.iterdir()):
        if entry.is_file():
            try:
                entry.unlink()
            except OSError as exc:
                result.errors.append(f"work file {entry.name}: {exc}")


# ---------------------------------------------------------------------------
# 3. publish
# ---------------------------------------------------------------------------


def _measure(store: Store, row, ffprobe: str) -> None:
    """Count the audio of a recording and place it on the time axis."""
    name = row["name"]
    if row["bytes"] == 0:
        store.set_raw_span(name, 0.0, None, "", "empty file")
        return
    try:
        found = probe(Path(row["path"]), ffprobe)
    except ProbeError as exc:
        logger.warning("recording unreadable, treated as missing: %s", exc)
        store.set_raw_span(name, 0.0, None, "", f"unreadable: {exc}"[:300])
        return
    created = from_iso(row["created_utc"]) if row["created_utc"] else None
    placed = resolve_start(created, from_iso(row["modified_utc"]), found.duration)
    if placed.note:
        logger.warning("%s: %s (start taken from the %s time)", name, placed.note, placed.anchor)
    store.set_raw_span(name, found.duration, placed.start, placed.anchor, placed.note)


def audio_files(store: Store, starts: datetime, ends: datetime, ffprobe: str) -> list[AudioFile]:
    """The recordings around an episode as spans, measuring those not yet measured."""
    files = []
    for row in store.raw_files_near(starts, ends):
        if row["duration"] is None:
            _measure(store, row, ffprobe)
            row = store.raw_file(row["name"])
        if row["duration"] and row["start_utc"]:
            files.append(
                AudioFile(row["name"], from_iso(row["start_utc"]), row["duration"], row["path"])
            )
    return files


@dataclass(frozen=True)
class Due:
    """An episode to cut now."""

    episode: sqlite3.Row
    #: the end of what can be cut: the end of the episode, or as far as the
    #: recordings are complete while it is still running
    reach: datetime
    #: failed attempts already made at this stretch
    attempts: int = 0


def _due(cfg: Config, store: Store, now: datetime) -> list[Due]:
    """The episodes to work on, newest first: ended ones, and running ones as far as they go."""
    complete_until = store.get_instant(COMPLETE_UNTIL)
    if complete_until is None:
        return []
    horizon = min(now, complete_until)
    station = station_day(store)
    due = []
    for episode in store.episodes_begun(now - longest(cfg), horizon):
        if cfg.is_excluded(episode["show_id"], episode["show_name"] or ""):
            continue
        starts, ends = from_iso(episode["starts_utc"]), from_iso(episode["ends_utc"])
        expires = expires_at(cfg, station, starts, episode["local_day"])
        if expires <= now:
            continue
        reach = min(ends, horizon)
        whole = reach >= ends
        row = store.publication(episode["id"])
        if row is None:
            if whole or reach - starts >= PARTIAL_STEP:
                due.append(Due(episode, reach))
            continue
        if row["state"] == EXPIRED:
            # It went because its days were over, and now it has days again:
            # the window was made longer.  It comes back when there is
            # something to cut it from - also later, when the studio delivers
            # its recordings once more.  Until then the row stays as it is.
            if expires - now > COMES_BACK_FOR and store.raw_files_near(starts, ends):
                due.append(Due(episode, reach))
            continue
        tried = from_iso(row["tried_utc"]) if row["tried_utc"] else ends
        if tried < ends and (whole or reach - tried >= PARTIAL_STEP):
            # more of a running episode has arrived: a fresh start
            due.append(Due(episode, reach))
            continue
        # the same stretch again: only after a failure, and not for ever
        failed = row["state"] == FAILED or (row["state"] == PUBLISHED and row["message"])
        if not failed or row["attempts"] >= MAX_ATTEMPTS:
            continue
        wait = RETRY_MINUTES[min(row["attempts"], len(RETRY_MINUTES)) - 1]
        if now < from_iso(row["updated_utc"]) + timedelta(minutes=wait):
            continue
        due.append(Due(episode, reach, row["attempts"]))
    return due


def publish_episode(
    cfg: Config, store: Store, due: Due, now: datetime, ffmpeg: str, ffprobe: str
) -> str:
    """Cut and publish one episode as far as ``due.reach``.  Returns the state it ended in."""
    episode = due.episode
    episode_id = episode["id"]
    starts, ends = from_iso(episode["starts_utc"]), from_iso(episode["ends_utc"])
    reach = due.reach
    previous = store.publication(episode_id)
    # a shorter cut of a running episode that is online at this moment
    online = previous if previous is not None and previous["state"] == PUBLISHED else None
    attempts = due.attempts + 1
    base = {
        "starts_utc": episode["starts_utc"],
        "ends_utc": episode["ends_utc"],
        "attempts": attempts,
        "updated_utc": to_iso(now),
        "tried_utc": to_iso(reach),
    }

    def nothing(message: str, **values) -> str:
        store.save_publication(episode_id, state=NO_AUDIO, message=message, **values, **base)
        if online is not None:
            take_offline(cfg.public_dir / _public_name(online))
        return NO_AUDIO

    work = None
    try:
        if ends <= starts:
            return nothing("episode has no length")
        plan = build_plan(audio_files(store, starts, reach, ffprobe), starts, reach)
        if plan.audio_seconds < cfg.min_audio_seconds:
            logger.info("episode %s: not published, too little audio", episode_id)
            return nothing(
                f"{plan.audio_seconds:.0f} s of audio recorded", missing=plan.missing_seconds
            )

        token = secrets.token_hex(16)
        work = cfg.work_dir / f"{token}.mp3.part"
        cutter.cut(plan.pieces, work, ffmpeg)
        found = cutter.verify(work, plan.pieces, ffprobe)
        size = work.stat().st_size
        os.replace(work, cfg.public_dir / f"{token}.mp3")
        values = {
            "state": PUBLISHED,
            "token": token,
            "ext": "mp3",
            "duration": round(found.duration, 3),
            "bytes": size,
            "missing": plan.missing_seconds,
            "timeline": json.dumps(plan.timeline()),
            "published_utc": to_iso(now),
            "expires_utc": to_iso(
                expires_at(cfg, station_day(store), starts, episode["local_day"])
            ),
            "covered_utc": to_iso(reach),
            "message": "",
            **base,
        }
        if online is None:
            store.save_publication(episode_id, **values)
        else:
            store.replace_publication(
                episode_id, _public_name(online), now + SUPERSEDED_STAYS, **values
            )
        logger.info(
            "episode %s published%s: %.0f s, %d piece(s), %.0f s missing",
            episode_id,
            "" if reach >= ends else f" up to {to_iso(reach)}, still running",
            found.duration,
            len(plan.pieces),
            plan.missing_seconds,
        )
        return PUBLISHED
    except (cutter.CutError, OSError) as exc:
        if work is not None:
            work.unlink(missing_ok=True)
        if online is None:
            store.save_publication(episode_id, state=FAILED, message=str(exc)[:300], **base)
        else:
            # what is online stays online; the longer cut is tried again
            store.update_publication(
                episode_id,
                attempts=attempts,
                updated_utc=to_iso(now),
                tried_utc=to_iso(reach),
                message=str(exc)[:300],
            )
        logger.error("episode %s failed (attempt %d): %s", episode_id, attempts, exc)
        return FAILED


def publish_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    due = _due(cfg, store, now)
    if not due:
        return
    ffmpeg = cutter.find_tool("ffmpeg", cfg.ffmpeg_dir)
    ffprobe = cutter.find_tool("ffprobe", cfg.ffmpeg_dir)
    for item in due[: cfg.max_episodes_per_run]:
        state = publish_episode(cfg, store, item, now, ffmpeg, ffprobe)
        if state == PUBLISHED:
            result.published += 1
        elif state == NO_AUDIO:
            result.no_audio += 1
        else:
            result.failed += 1
    result.waiting = max(0, len(due) - cfg.max_episodes_per_run)


# ---------------------------------------------------------------------------
# what the player lists
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Listed:
    """An episode the player shows."""

    #: the episode with its show and its publication (``Store.programme_rows``)
    row: sqlite3.Row
    #: when it goes offline
    until: datetime
    #: a file is online; otherwise the episode is on its way
    playable: bool


def listed(cfg: Config, store: Store, now: datetime) -> list[Listed]:
    """
    The episodes for the player, oldest first: those that are online, and
    those of the last hours that are not online yet but will be.  Nothing
    while the switch is off, nothing of an excluded show, nothing expired -
    asked again here, whatever the rows say.
    """
    if not cfg.enabled:
        return []
    station = station_day(store)
    found = []
    for row in store.programme_rows(now - longest(cfg), now):
        if cfg.is_excluded(row["show_id"], row["show_name"] or ""):
            continue
        starts, ends = from_iso(row["starts_utc"]), from_iso(row["ends_utc"])
        until = expires_at(cfg, station, starts, row["local_day"])
        if until <= now:
            continue
        state = row["state"]
        # a cut of other times than the episode has now is about to go
        current = (row["cut_starts_utc"], row["cut_ends_utc"]) == (
            row["starts_utc"],
            row["ends_utc"],
        )
        if state == PUBLISHED and current:
            found.append(Listed(row, until, True))
            continue
        if state == EXPIRED or ends <= now - PENDING_FOR:
            continue
        if state is not None and current:
            tried = from_iso(row["tried_utc"]) if row["tried_utc"] else ends
            if state == NO_AUDIO and tried >= ends:
                continue
            if state == FAILED and row["attempts"] >= MAX_ATTEMPTS:
                continue
        found.append(Listed(row, until, False))
    return found


def list_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    """Tell the player what is online, and what is planned for the days ahead."""
    try:
        # first: the list of what is online names this file
        player.write_upcoming(cfg, store, now)
    except OSError as exc:
        result.errors.append(f"{player.UPCOMING_NAME}: {exc}")
    document = player.programme(cfg, store, now, listed(cfg, store, now))
    try:
        # before the list names them: a link that is handed on leads to a card
        result.errors.extend(cards.write(cfg, document, now))
    except OSError as exc:
        result.errors.append(f"cards: {exc}")
    try:
        player.put_programme(cfg, document)
    except OSError as exc:
        result.errors.append(f"{player.PROGRAMME_NAME}: {exc}")


def push_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    """
    Tell the devices of listeners of the episodes that can be listened to
    as a whole since the last run.  After everything else, and no part of
    the work of a run: what goes wrong here is said, and the run is good
    all the same.  Not while the switch is off - then nothing is online.
    """
    if not cfg.push.enabled or not cfg.enabled:
        return
    said = []
    try:
        result.push = push.tell(
            cfg, now, listed(cfg, store, now), kinds=store.show_types()
        )
    except push.PushError as exc:
        said.append(f"push: {exc}")
    except Exception as exc:  # the run has done its work; say it and go on
        said.append(f"push: {type(exc).__name__}: {exc}")
    for note in said:
        logger.warning("%s", note)
    result.notes.extend(said)


# ---------------------------------------------------------------------------
# 4. retention
# ---------------------------------------------------------------------------


def _older(path: Path, moment: datetime) -> bool:
    return path.stat().st_mtime < moment.timestamp()


def retention_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    """
    Forget recordings older than the retention; delete those in the raw
    folder, the cue files of their days, and refused files of that age.
    """
    raw_dir = cfg.raw_dir.resolve()
    cutoff = now - timedelta(days=cfg.raw_retention_days)
    leftovers = [entry for entry in sorted(cfg.raw_dir.iterdir()) if entry.is_file()]
    if cfg.rejected_dir.is_dir():
        leftovers += [entry for entry in sorted(cfg.rejected_dir.iterdir()) if entry.is_file()]
    for entry in leftovers:
        try:
            cue = parse_sidecar_name(entry.name) if entry.parent == cfg.raw_dir else None
            if cue is not None:
                # by the day in its name; that day is the station's, and two
                # days later it has ended everywhere
                old = date.fromisoformat(cue.day) + timedelta(days=2) <= cutoff.date()
            elif entry.parent == cfg.raw_dir:
                # left by a run that died: a recording no row stands for, or
                # a copy that was never finished
                stray = entry.name.endswith(receiver.COPYING) or (
                    parse_audio_name(entry.name, AUDIO_FORMATS) is not None
                    and store.raw_file(entry.name) is None
                )
                old = stray and _older(entry, cutoff)
            else:
                old = _older(entry, cutoff)
            if old:
                entry.unlink()
        except OSError as exc:
            result.errors.append(f"{entry.name}: {exc}")
    for row in store.raw_files_older_than(cutoff):
        path = Path(row["path"])
        # only inside the raw folder: a recording that was only pointed at
        # (development) belongs to somebody else
        if path.resolve().is_relative_to(raw_dir):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                result.errors.append(f"recording {row['name']}: {exc}")
                continue
            result.raw_deleted += 1
        store.delete_raw_file(row["name"])


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# pictures
# ---------------------------------------------------------------------------


def picture_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    """
    Make the pictures the player shows from those that were delivered, and
    remove those nobody names any more.  A picture that cannot be used goes
    the way of a refused delivery: aside, and said once.  The logo the
    configuration names is made first; one that cannot be used is said
    with every run, like anything else that is wrong in the configuration.
    """
    try:
        wrong = pictures.take_logo(cfg, store)
        if wrong:
            result.errors.append(wrong)
        made, failed = pictures.tend(cfg, store, now)
    except OSError as exc:
        result.errors.append(f"pictures: {exc}")
        return
    for name, reason in failed:
        try:
            cfg.rejected_dir.mkdir(parents=True, exist_ok=True)
            os.replace(cfg.pictures_dir / name, cfg.rejected_dir / name)
        except OSError as exc:
            result.errors.append(f"{name} refused ({reason}), and it cannot be moved aside: {exc}")
            continue
        result.rejected += 1
        result.errors.append(f"{name} refused: {reason}")
    if made:
        logger.info("pictures: %d made for the player", made)


def app_pass(cfg: Config, store: Store, result: RunResult) -> None:
    """
    The player as an app: its symbols and its manifest, or neither where
    the configuration asks for no app.  After the pictures: the logo of
    the station may be what the symbols are made from.  And the symbol for
    the tab of a browser: from the picture the configuration names for it,
    else from what the symbols of the app are made from.
    What is wrong is said with every run, like anything else in the
    configuration.
    """
    try:
        for wrong in (app.tend(cfg, store), app.tend_tab(cfg, store)):
            if wrong:
                result.errors.append(wrong)
        if player.write_manifest(cfg, store):
            logger.info("player: %s written", app.MANIFEST_NAME)
    except OSError as exc:
        result.errors.append(f"app: {exc}")


# ---------------------------------------------------------------------------
# counting
# ---------------------------------------------------------------------------


def count_pass(cfg: Config, store: Store, now: datetime, result: RunResult) -> None:
    """
    Add what the access log has got to the sums and write the page of the
    report.  It comes before anything is taken offline: a request is matched
    to its episode by the name of the file, and the state forgets a name
    with its file.  Counting is no part of the work of a run: what goes
    wrong here is a note, and the run is as good as it would have been.

    Where nothing is counted, nothing is handed to the studio either: sums
    from the time the counting was on must not stand for today.
    """
    try:
        if cfg.stats.access_log is None:
            stats.remove_for_studio(cfg)
            return
        got = stats.count(cfg, store, now)
        result.notes.extend(f"counting: {problem}" for problem in got.problems)
        if got.plays:
            logger.info("counted: %d line(s), %d new play(s)", got.lines, got.plays)
        sums = stats.summary(cfg, now)
        report.write(cfg, sums, store.get_meta(STATION_NAME) or "")
        if cfg.stats.studio_file:
            stats.write_for_studio(cfg, sums)
        else:
            stats.remove_for_studio(cfg)
    except stats.StatsError as exc:
        result.notes.append(f"counting: {exc}")
    except Exception as exc:  # the run has done its work; say it and go on
        result.notes.append(f"counting: {type(exc).__name__}: {exc}")
    for note in result.notes:
        logger.warning("%s", note)


class _Lock:
    """One run at a time: an exclusive lock on a file in the data folder."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.handle = None

    def acquire(self) -> bool:
        self.handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            return False
        return True

    def release(self) -> None:
        if self.handle is not None:
            # closing the file gives the lock back
            self.handle.close()
            self.handle = None


def run_once(cfg: Config, now: datetime) -> RunResult:
    """One complete run.  Never raises for what goes wrong with a single episode or file."""
    now = as_utc(now)
    result = RunResult(at=to_iso(now), enabled=cfg.enabled)
    ensure_folders(cfg)
    lock = _Lock(cfg.lock_path)
    if not lock.acquire():
        logger.info("another run is active; nothing done")
        result.skipped = True
        return result
    try:
        store = Store(cfg.db_path)
        try:
            # the page of the player is also what a web server finds instead
            # of a list of the folder
            result.errors.extend(player.install(cfg, store))
            # first, while the state still knows every file the log names
            count_pass(cfg, store, now, result)
            receive_pass(cfg, store, now, result)
            picture_pass(cfg, store, now, result)
            app_pass(cfg, store, result)
            remove_pass(cfg, store, now, result)
            sweep(cfg, store, result)
            # what went offline leaves the list at once, not after the cutting
            list_pass(cfg, store, now, result)
            if cfg.enabled:
                try:
                    publish_pass(cfg, store, now, result)
                except cutter.ToolMissing as exc:
                    result.errors.append(str(exc))
                list_pass(cfg, store, now, result)
            retention_pass(cfg, store, now, result)
            push_pass(cfg, store, now, result)
            store.set_meta(LAST_RUN, json.dumps(asdict(result)))
        finally:
            store.close()
    finally:
        lock.release()
    for error in result.errors:
        logger.error("%s", error)
    return result
