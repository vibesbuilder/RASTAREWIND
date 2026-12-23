"""
What the player needs, written into the public folder by every run:

* the player itself - ``index.html``, ``player.js``, ``player.css`` from the
  folder ``web`` of this package, ``theme.css`` for the looks of the station
  and the font files that lie next to the station's style sheet;
* ``programme.json`` - the episodes that are online, with their shows;
* ``upcoming.json`` - the episodes that are planned for the days ahead, where
  the studio tells them and the configuration asks for days ahead;
* ``manifest.json`` - what a phone needs to put the page on its home
  screen, where the configuration asks for the app (``app.py``).

The player is static: a web server only hands out files.  The page asks for
``programme.json`` and plays the files it names; nothing on the server
answers questions.  So the public folder can lie on any web server, also on
one that is not this machine.

The public folder holds no file that tells more than the player shows:
``programme.json`` names the published files - which are public - and the
programme of the station as far as it is online.  An excluded show does not
appear in it, nor in ``upcoming.json``, which is only written where the page
shows what it says.
"""

from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from . import app, cards, pictures, push
from .config import Config
from .store import STATION_NAME, STATION_TIMEZONE, UPCOMING_END, Store
from .timeutil import from_iso, to_iso

#: version of the layout of ``programme.json``; the player checks it
FORMAT = 1
PROGRAMME_NAME = "programme.json"
#: what is planned for the days ahead; ``programme.json`` names it where it
#: is there, and the page fetches it only where a listener looks at it
UPCOMING_NAME = "upcoming.json"
THEME_NAME = "theme.css"
WEB_DIR = Path(__file__).resolve().parent / "web"
#: the files of the player: the style sheet and the script, the page of the
#: player itself, the script that puts the player into a page of another
#: website, and the one that leads from the card of an episode to the player
PLAYER_FILES = ("player.css", "player.js", "index.html", "embed.js", cards.LEAD_NAME)
#: the two that name the others
TOLD_FILES = ("index.html", "embed.js")
#: in those two: replaced by a short checksum of the player's files, so
#: that a browser never mixes an old script with a new page
VERSION_MARK = "__VERSION__"
#: in those two: the layout and the colours the configuration asks for
LAYOUT_MARK = "__LAYOUT__"
SCHEME_MARK = "__SCHEME__"
#: in those two: for how many hours the player goes on from episode to
#: episode while nobody touches it
PLAY_ON_MARK = "__PLAY_ON__"
#: in those two: where the app starts, seen from the folder of the player;
#: nothing where the configuration asks for no app
APP_MARK = "__APP__"
#: in the page: what its head says - the symbol for the tab of a browser,
#: and what an app needs
APP_HEAD_MARK = "<!-- __APP_HEAD__ -->\n"
#: in the page: the public half of the key the station tells devices with;
#: nothing where the configuration asks for no messages
PUSH_MARK = "__PUSH__"
#: font files a station may put next to its style sheet; they are served
#: under their own names, so the name has to be a plain one
FONT_SUFFIXES = (".woff2", ".woff")
MAX_FONT_BYTES = 5 * 1024 * 1024
MAX_TEXT = 2000
EMPTY_THEME = b"/* looks of the station: see config/theme.example.css of RASTAREWIND */\n"

_FONT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")

_TAG = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"[ \t\r\f\v]+")
_LINES = re.compile(r"\s*\n\s*")

logger = logging.getLogger("rastarewind")


# ---------------------------------------------------------------------------
# values
# ---------------------------------------------------------------------------


def clean_text(value, limit: int = MAX_TEXT) -> Optional[str]:
    """
    Text for the page: no markup, entities resolved, lines kept.  The page
    sets it as text, never as HTML; this only keeps tags from showing.
    """
    if not isinstance(value, str):
        return None
    text = re.sub(r"(?i)<\s*(br|/p|/div|/li)\s*/?>", "\n", value)
    text = html.unescape(_TAG.sub(" ", text))
    text = _LINES.sub("\n", _SPACE.sub(" ", text)).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text or None


def clean_url(value) -> Optional[str]:
    """A web address a page may link to: http or https, nothing else."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if not re.match(r"(?i)^https?://[^\s<>\"']+$", url) or len(url) > 500:
        return None
    return url


def _day(row) -> str:
    """The calendar day of the station on which an episode began."""
    if row["local_day"]:
        return row["local_day"]
    begun = from_iso(row["starts_utc"]) + timedelta(minutes=row["utc_offset"] or 0)
    return begun.date().isoformat()


# ---------------------------------------------------------------------------
# programme.json
# ---------------------------------------------------------------------------


def _show(cfg: Config, row, colours: dict, named: dict, made, kinds: dict) -> dict:
    """A show as the page gets it."""
    show = {
        "name": row["show_name"] or "",
        "description": clean_text(row["show_description"]),
        "genre": clean_text(row["show_genre"], 100),
        "url": clean_url(row["show_url"]),
        # six hex digits or nothing: the page sets it as a colour
        "colour": colours.get(row["show_id"]),
        # next to this document, like the audio; or nothing
        "picture": pictures.path_of(made, named.get(row["show_id"])),
    }
    # where the configuration takes it out of the view of the shows:
    # "search" - found there by the search only - or "none"
    listing = cfg.shows.listing(row["show_id"], row["show_name"], kinds.get(row["show_id"]))
    if listing:
        show["list"] = listing
    return show


def programme(cfg: Config, store: Store, now: datetime, listed: list) -> dict:
    """The document for the player from what ``publish.listed`` found."""
    shows: dict[str, dict] = {}
    episodes = []
    colours = store.show_colours()
    # a picture is named only once the file for the player has been made
    named, made = store.show_pictures(), pictures.available(cfg)
    kinds = store.show_types()
    for item in listed:
        row = item.row
        if str(row["show_id"]) not in shows:
            shows[str(row["show_id"])] = _show(cfg, row, colours, named, made, kinds)
        sources = []
        if item.playable:
            sources.append(
                {
                    "type": "audio/mpeg",
                    # next to this document, wherever the folder is served from
                    "file": f"{row['token']}.{row['ext']}",
                    "duration": row["duration"],
                    "bytes": row["bytes"],
                    # the file holds the episode up to here; the end of the
                    # episode unless it is still running
                    "covered": row["covered_utc"] or row["ends_utc"],
                    "timeline": json.loads(row["timeline"] or "[]"),
                }
            )
        episodes.append(
            {
                "id": row["id"],
                "show": str(row["show_id"]),
                "day": _day(row),
                "starts": row["starts_utc"],
                "ends": row["ends_utc"],
                # minutes the clock of the station was ahead of UTC at the start
                "offset": row["utc_offset"],
                "description": clean_text(row["description"]),
                "until": to_iso(item.until),
                # several sources are possible; the player takes the first it can play
                "sources": sources,
            }
        )
    document = {
        "format": FORMAT,
        "updated": to_iso(now),
        "station": {
            "name": store.get_meta(STATION_NAME) or "",
            "timezone": store.get_meta(STATION_TIMEZONE) or "",
            # the logo of the configuration, or what the studio delivered
            "picture": pictures.station_path(made, store),
        },
        "language": cfg.language,
        "shows": shows,
        "episodes": episodes,
    }
    if tells_upcoming(cfg, store):
        # next to this document; a page from before does not look for it
        document["upcoming"] = UPCOMING_NAME
    if cards.told(cfg):
        # a folder next to this document: a link that is handed on leads
        # over the card of its episode
        document["cards"] = f"{cards.FOLDER}/"
    return document


# ---------------------------------------------------------------------------
# upcoming.json
# ---------------------------------------------------------------------------


def tells_upcoming(cfg: Config, store: Store) -> bool:
    """
    True where the page says what is planned for the days ahead - as the
    programme of the station, and among the favourites where the page has
    them: the configuration asks for days ahead, and the studio tells
    something about them.
    """
    if cfg.upcoming_days < 1:
        return False
    return store.get_instant(UPCOMING_END) is not None


def upcoming(cfg: Config, store: Store, now: datetime) -> dict:
    """
    The document with what is planned: the episodes that have not begun,
    the soonest first, with their shows.  Of the days the studio tells, the
    rest of today and ``upcoming_days`` after it, counted by the calendar
    of the station - an episode carries the offset its day has.  A show
    that is never published is not told ahead either.
    """
    shows: dict[str, dict] = {}
    episodes = []
    colours = store.show_colours()
    named, made = store.show_pictures(), pictures.available(cfg)
    kinds = store.show_types()
    for row in store.upcoming_rows(now):
        if cfg.is_excluded(row["show_id"], row["show_name"]):
            continue
        today = (now + timedelta(minutes=row["utc_offset"] or 0)).date()
        if (date.fromisoformat(_day(row)) - today).days > cfg.upcoming_days:
            continue
        if str(row["show_id"]) not in shows:
            shows[str(row["show_id"])] = _show(cfg, row, colours, named, made, kinds)
        episodes.append(
            {
                "id": row["id"],
                "show": str(row["show_id"]),
                "day": _day(row),
                "starts": row["starts_utc"],
                "ends": row["ends_utc"],
                "offset": row["utc_offset"],
                "description": clean_text(row["description"]),
            }
        )
    return {"format": FORMAT, "shows": shows, "episodes": episodes}


def _put(cfg: Config, name: str, content: bytes) -> bool:
    """
    Write ``content`` as ``name`` into the public folder unless it is there
    already.  The file appears whole or not at all.  True when written.
    """
    target = cfg.public_dir / name
    try:
        if target.read_bytes() == content:
            return False
    except OSError:
        pass
    work = cfg.work_dir / f"{name}.new"
    work.write_bytes(content)
    for attempt in range(5):
        try:
            os.replace(work, target)
            return True
        except PermissionError:
            # a web server is sending the old one at this moment
            if attempt == 4:
                work.unlink(missing_ok=True)
                raise
            time.sleep(0.2)
    return False


def write_programme(cfg: Config, store: Store, now: datetime, listed: list) -> bool:
    """Write ``programme.json`` when what it says has changed.  True when written."""
    return put_programme(cfg, programme(cfg, store, now, listed))


def put_programme(cfg: Config, document: dict) -> bool:
    """... from the document that was made for it."""
    target = cfg.public_dir / PROGRAMME_NAME
    try:
        present = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(present, dict) and {**present, "updated": None} == {
            **document,
            "updated": None,
        }:
            return False
    except (OSError, ValueError):
        pass
    content = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    return _put(cfg, PROGRAMME_NAME, content.encode("utf-8"))


def write_upcoming(cfg: Config, store: Store, now: datetime) -> bool:
    """
    Write ``upcoming.json`` when what it says has changed, and take it away
    where the page has nothing to say about the days ahead.  True when
    written.
    """
    target = cfg.public_dir / UPCOMING_NAME
    if not tells_upcoming(cfg, store):
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass  # being sent at this moment: the next run
        return False
    content = json.dumps(upcoming(cfg, store, now), ensure_ascii=False, separators=(",", ":"))
    return _put(cfg, UPCOMING_NAME, content.encode("utf-8"))


def write_manifest(cfg: Config, store: Store) -> bool:
    """
    Write the manifest of the app when what it says has changed, and take
    it away where the configuration asks for no app.  True when written.
    """
    target = cfg.public_dir / app.MANIFEST_NAME
    if not cfg.app.enabled:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass  # being sent at this moment: the next run
        return False
    content = json.dumps(app.manifest(cfg, store), ensure_ascii=False, indent=1)
    return _put(cfg, app.MANIFEST_NAME, content.encode("utf-8"))


# ---------------------------------------------------------------------------
# the player's own files
# ---------------------------------------------------------------------------


def _fonts(cfg: Config, errors: list[str]) -> Optional[dict[str, bytes]]:
    """
    The font files next to the style sheet of the station, by name.  None
    when the folder cannot be read: what is in the public folder then stays.
    """
    if cfg.theme_css is None:
        return {}
    try:
        entries = sorted(cfg.theme_css.parent.iterdir())
    except OSError as exc:
        errors.append(f"font files next to theme_css cannot be listed: {exc}")
        return None
    found = {}
    for entry in entries:
        if entry.suffix.lower() not in FONT_SUFFIXES or not entry.is_file():
            continue
        if not _FONT_NAME.match(entry.name):
            errors.append(f"font file {entry.name!r}: only letters, digits, . _ - in a name")
            continue
        try:
            if entry.stat().st_size > MAX_FONT_BYTES:
                limit = MAX_FONT_BYTES // (1024 * 1024)
                errors.append(f"font file {entry.name}: larger than {limit} MB")
                continue
            found[entry.name] = entry.read_bytes()
        except OSError as exc:
            errors.append(f"font file {entry.name}: {exc}")
    return found


def _put_fonts(cfg: Config, fonts: dict[str, bytes], errors: list[str]) -> None:
    """The font files of the station into the public folder; others go."""
    for name, content in fonts.items():
        try:
            if _put(cfg, name, content):
                logger.info("player: font file %s written", name)
        except OSError as exc:
            errors.append(f"font file {name}: {exc}")
    for entry in sorted(cfg.public_dir.iterdir()):
        if entry.suffix.lower() in FONT_SUFFIXES and entry.name not in fonts:
            try:
                entry.unlink()
                logger.info("player: font file %s removed", entry.name)
            except OSError as exc:
                errors.append(f"font file {entry.name}: {exc}")


def install(cfg: Config, store: Store) -> list[str]:
    """
    Put the player into the public folder, and the looks of the station: its
    style sheet and the font files next to it.  The page says in its head
    what the station is, for those that show a link as a card.  Returns
    what went wrong, as text; a file that is already right is not touched.
    """
    errors = []
    contents = {name: (WEB_DIR / name).read_bytes() for name in PLAYER_FILES}

    present = cfg.public_dir / THEME_NAME
    theme = EMPTY_THEME
    if cfg.theme_css is not None:
        try:
            theme = cfg.theme_css.read_bytes()
        except OSError as exc:
            errors.append(f"theme_css cannot be read: {exc}")
            # the colours that are there stay until the file can be read again
            if present.is_file():
                theme = present.read_bytes()
    contents[THEME_NAME] = theme

    # the worker that shows the messages of the station is there for as long
    # as there are messages; the page takes it away from a browser otherwise
    told_with = ""
    try:
        told_with = push.page_key(cfg)
    except push.PushError as exc:
        errors.append(f"push: {exc}")
    if told_with:
        contents[push.WORKER_NAME] = (WEB_DIR / push.WORKER_NAME).read_bytes()
    else:
        try:
            (cfg.public_dir / push.WORKER_NAME).unlink()
            logger.info("player: %s removed", push.WORKER_NAME)
        except FileNotFoundError:
            pass
        except OSError as exc:
            errors.append(f"player file {push.WORKER_NAME}: {exc}")

    digest = hashlib.sha256()
    for name in sorted(contents):
        digest.update(contents[name])
    version = digest.hexdigest()[:12].encode()
    for name in TOLD_FILES:
        told = contents[name].replace(VERSION_MARK.encode(), version)
        told = told.replace(LAYOUT_MARK.encode(), cfg.layout.encode())
        told = told.replace(SCHEME_MARK.encode(), cfg.scheme.encode())
        told = told.replace(PLAY_ON_MARK.encode(), str(cfg.play_on_hours).encode())
        told = told.replace(APP_HEAD_MARK.encode(), app.head(cfg).encode())
        told = told.replace(cards.HEAD_MARK.encode(), cards.head(cfg, store).encode())
        told = told.replace(PUSH_MARK.encode(), told_with.encode())
        contents[name] = told.replace(APP_MARK.encode(), app.start_path(cfg).encode())

    for name, content in contents.items():
        try:
            if _put(cfg, name, content):
                logger.info("player: %s written", name)
        except OSError as exc:
            errors.append(f"player file {name}: {exc}")

    fonts = _fonts(cfg, errors)
    if fonts is not None:
        _put_fonts(cfg, fonts, errors)
    return errors
