"""
What a link to the player looks like where links are shown as cards.

A messenger, a social network or a mail program that is handed a link
fetches the page behind it and shows what the page says of itself: a name,
a line of text, a picture.  It runs no script, and it never sees the part
of an address after ``#`` - so the page of the player, which is one page
for everything, can only say what the station is.

Two things come of that.

* The page of the player says in its head what it is: the name of the
  station, what there is to listen to, the logo (``head``).
* Every episode the list of the player names gets a small page of its own
  in the folder ``e`` - its *card* - which says what the episode is: the
  show, the day and the time, the picture of the show.  A link that is
  handed on leads to the card, and the card leads on to the player
  (``lead.js``).  A card says nothing the list of the player does not say
  already.

An episode that is not listed any more keeps its page, with nothing about
the episode in it: a link in an old conversation still leads to the player,
which says that the episode is gone.  After a year that page goes as well.

A picture has to be named by its whole address, so the cards need
``public_base_url``.  Without it the page of the player says its name and
its line of text, no episode has a card, and a link is what it was: the
address of the player with the episode after ``#``.
"""

from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from . import app, pictures
from .config import Config, origin_of
from .store import STATION_NAME, Store
from .timeutil import from_iso

#: the folder of the cards, next to the list of the player
FOLDER = "e"
#: the script a card leads on to the player with
LEAD_NAME = "lead.js"
#: in the page of the player: what it says of itself to those that show cards
HEAD_MARK = "<!-- __CARD__ -->\n"
#: the page of an episode that is gone stays for so many days
LEAD_DAYS = 365
#: how a page of an episode that is gone can be told from a card
GONE_MARK = "<body data-gone>"
#: the longest line of text a card carries
MAX_ABOUT = 200
WEB_DIR = Path(__file__).resolve().parent / "web"

_PAGE = re.compile(r"^(\d{1,12})\.html$")

#: what the cards say, in the languages of the player
TEXT = {
    "en": {
        "title": "Listen again",
        "about": "The programme of the last {days} days, to listen to again.",
        "about_short": "The programme of the station, to listen to again.",
        "episode": "Broadcast of {date}, {begin}–{end}",
        "months": (
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ),
    },
    "de": {
        "title": "Nachhören",
        "about": "Das Programm der letzten {days} Tage zum Nachhören.",
        "about_short": "Das Programm des Senders zum Nachhören.",
        "episode": "Sendung vom {date}, {begin}–{end} Uhr",
        "months": (),
    },
}

logger = logging.getLogger("rastarewind")


# ---------------------------------------------------------------------------
# values
# ---------------------------------------------------------------------------


def base_of(cfg: Config) -> str:
    """The address of the folder of the player, with a slash at its end; "" if unknown."""
    base = cfg.public_base_url
    if not origin_of(base):
        return ""
    return base if base.endswith("/") else base + "/"


def told(cfg: Config) -> bool:
    """True where the episodes have cards: the list of the player says so."""
    return cfg.enabled and bool(base_of(cfg))


def _words(cfg: Config) -> dict:
    return TEXT.get(cfg.language, TEXT["en"])


def _escape(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _first_line(value, limit: int = MAX_ABOUT) -> str:
    """The first line of a text, cut where it is too long for a card."""
    line = str(value or "").split("\n")[0].strip()
    if len(line) > limit:
        line = line[: limit - 1].rstrip() + "…"
    return line


def station_title(cfg: Config, station: str) -> str:
    """The name of the page of the player, as its script says it: with the station."""
    title = _words(cfg)["title"]
    return f"{station} – {title}" if station else title


def station_about(cfg: Config) -> str:
    """The line of text of the page of the player."""
    words = _words(cfg)
    if cfg.publish_days < 2:
        return words["about_short"]
    return words["about"].format(days=cfg.publish_days)


def when_of(cfg: Config, episode: dict) -> str:
    """The day and the time of an episode by the clock of the station, as a card says it."""
    words = _words(cfg)
    ahead = timedelta(minutes=episode.get("offset") or 0)
    begin = from_iso(episode["starts"]) + ahead
    end = from_iso(episode["ends"]) + ahead
    if words["months"]:
        day = f"{begin.day} {words['months'][begin.month - 1]} {begin.year}"
    else:
        day = f"{begin.day}.{begin.month}.{begin.year}"
    # the hour as it is said, without a nought before it - like the player
    return words["episode"].format(
        date=day,
        begin=f"{begin.hour}:{begin.minute:02d}",
        end=f"{end.hour}:{end.minute:02d}",
    )


def _tags(title: str, about: str, site: str, address: str, picture: str) -> list[str]:
    """What a card is made from; an address and a picture only where they are known."""
    lines = [
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{_escape(title)}">',
        f'<meta property="og:description" content="{_escape(about)}">',
    ]
    if site:
        lines.append(f'<meta property="og:site_name" content="{_escape(site)}">')
    if address:
        lines.append(f'<meta property="og:url" content="{_escape(address)}">')
    if picture:
        lines.append(f'<meta property="og:image" content="{_escape(picture)}">')
    lines.append('<meta name="twitter:card" content="summary">')
    return lines


def _station_tags(cfg: Config, station: str, picture: Optional[str]) -> list[str]:
    base = base_of(cfg)
    return _tags(
        station_title(cfg, station),
        station_about(cfg),
        station,
        base,
        base + picture if base and picture else "",
    )


# ---------------------------------------------------------------------------
# the page of the player
# ---------------------------------------------------------------------------


def head(cfg: Config, store: Store) -> str:
    """
    What the page of the player says of itself in its head: what the station
    is called, what there is to listen to - and, where the address of the
    player is known, that address and the logo of the station.
    """
    station = store.get_meta(STATION_NAME) or ""
    picture = pictures.station_path(pictures.available(cfg), store)
    lines = [f'<meta name="description" content="{_escape(station_about(cfg))}">']
    lines += _station_tags(cfg, station, picture)
    return "".join(line + "\n" for line in lines)


# ---------------------------------------------------------------------------
# the cards of the episodes
# ---------------------------------------------------------------------------


def lead_version() -> str:
    """A mark of what the script of the cards holds: a browser takes a new one."""
    return hashlib.sha256((WEB_DIR / LEAD_NAME).read_bytes()).hexdigest()[:12]


def _page(cfg: Config, number: int, title: str, tags: list[str], link: str, gone: bool) -> bytes:
    """
    A page that says what it is and leads on to the player.  It has no
    looks: a browser that runs scripts never shows it, and one that runs
    none shows a link.
    """
    policy = "default-src 'none'; script-src 'self'; base-uri 'none'; form-action 'none'"
    onward = f"../#e={number}&amp;t=0"
    script = (
        f'<script src="../{LEAD_NAME}?v={lead_version()}" data-episode="{number}"'
        f' data-app="{_escape(app.start_path(cfg))}"></script>'
    )
    lines = [
        "<!DOCTYPE html>",
        f'<html lang="{_escape(cfg.language)}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="referrer" content="no-referrer">',
        '<meta name="robots" content="noindex">',
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
        f"<title>{_escape(title)}</title>",
        *tags,
        script,
        "</head>",
        GONE_MARK if gone else "<body>",
        f'<p><a href="{onward}">{_escape(link)}</a></p>',
        "</body>",
        "</html>",
    ]
    return "".join(line + "\n" for line in lines).encode("utf-8")


def card(cfg: Config, document: dict, episode: dict) -> bytes:
    """The card of an episode, from what the list of the player says of it."""
    base = base_of(cfg)
    station = (document.get("station") or {}).get("name") or ""
    show = (document.get("shows") or {}).get(str(episode.get("show"))) or {}
    name = show.get("name") or station_title(cfg, station)
    about = when_of(cfg, episode)
    more = _first_line(episode.get("description") or show.get("description"))
    if more:
        about = f"{about} · {more}"
    # the picture of the show, or the logo of the station where it has none
    picture = show.get("picture") or (document.get("station") or {}).get("picture")
    number = episode["id"]
    tags = _tags(
        name,
        about,
        station,
        f"{base}{FOLDER}/{number}.html",
        base + picture if picture else "",
    )
    title = f"{name} – {station}" if station else name
    link = f"{name} – {_words(cfg)['title']}"
    return _page(cfg, number, title, tags, link, False)


def lead(cfg: Config, document: dict, number: int) -> bytes:
    """The page of an episode that is gone: what the station is, and the way on."""
    station = document.get("station") or {}
    name = station.get("name") or ""
    tags = _station_tags(cfg, name, station.get("picture"))
    title = station_title(cfg, name)
    return _page(cfg, number, title, tags, title, True)


def _put(cfg: Config, target: Path, content: bytes) -> bool:
    """Write a page unless it is there already; it appears whole or not at all."""
    try:
        if target.read_bytes() == content:
            return False
    except OSError:
        pass
    work = cfg.work_dir / f"card-{target.name}.new"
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


def write(cfg: Config, document: dict, now: datetime) -> list[str]:
    """
    The cards of the episodes the list of the player names, into their
    folder.  The page of an episode that is not listed any more loses what
    it said of the episode and goes after ``LEAD_DAYS`` days.  Where the
    episodes have no cards - nothing is published, or the address of the
    player is not known - the folder is emptied.  Returns what went wrong,
    as text; a page that is already right is not touched.
    """
    errors: list[str] = []
    folder = cfg.public_dir / FOLDER
    wanted: dict[str, bytes] = {}
    if told(cfg):
        for episode in document.get("episodes") or []:
            wanted[f"{episode['id']}.html"] = card(cfg, document, episode)
    if not wanted and not folder.is_dir():
        return errors
    folder.mkdir(exist_ok=True)

    written = 0
    for name, content in wanted.items():
        try:
            written += _put(cfg, folder / name, content)
        except OSError as exc:
            errors.append(f"card {name}: {exc}")

    removed = 0
    too_old = now.timestamp() - LEAD_DAYS * 86400
    for entry in sorted(folder.iterdir()):
        found = _PAGE.match(entry.name)
        # only what this program names; anything else in the folder is not ours
        if not found or entry.name in wanted or not entry.is_file():
            continue
        try:
            stat = entry.stat()
            if not told(cfg) or stat.st_mtime < too_old:
                entry.unlink()
                removed += 1
                continue
            was_lead = GONE_MARK.encode() in entry.read_bytes()
            if _put(cfg, entry, lead(cfg, document, int(found.group(1)))) and was_lead:
                # said anew, not gone anew: its year goes on
                os.utime(entry, (stat.st_atime, stat.st_mtime))
        except OSError as exc:
            errors.append(f"card {entry.name}: {exc}")
    if not told(cfg):
        try:
            folder.rmdir()
        except OSError:
            # something that is not ours lies in it
            pass
    if written or removed:
        logger.info("cards: %d written, %d removed", written, removed)
    return errors
