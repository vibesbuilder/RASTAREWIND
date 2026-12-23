"""
Configuration: one TOML file, read at the start of every run.

Unknown keys are an error, not a warning.  A misspelt key in the exclusion
list would otherwise publish a show that must stay offline.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit


class ConfigError(Exception):
    """The configuration file is missing or wrong."""


#: the configuration file when none is named
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "rastarewind.toml"
#: languages the player speaks
LANGUAGES = ("en", "de")
#: ways the player lays itself out; the first is used when none is named
LAYOUTS = ("schedule", "list", "stage")
#: colours of the player: one of the two sets, or the one the device asks for
SCHEMES = ("light", "dark", "auto")

_MAIN_KEYS = {
    "enabled",
    "language",
    "layout",
    "scheme",
    "play_on_hours",
    "upcoming_days",
    "theme_css",
    "station_logo",
    "favicon",
    "data_dir",
    "inbox_dir",
    "publish_days",
    "raw_retention_days",
    "public_base_url",
    "ffmpeg_dir",
    "min_audio_seconds",
    "max_episodes_per_run",
}
_EXCLUDE_KEYS = {"show_ids", "show_names"}
_SHOWS_KEYS = {
    "search_only_ids",
    "search_only_names",
    "search_only_types",
    "hidden_ids",
    "hidden_names",
    "hidden_types",
}
_STATS_KEYS = {"access_log", "keep_days", "studio_file"}
_APP_KEYS = {"enabled", "name", "icon", "colour", "bars", "layout"}
_PUSH_KEYS = {"enabled", "contact", "port"}
_NOTIFY_KEYS = {"silence_minutes", "min_free_gb", "repeat_hours", "telegram", "email"}
_TELEGRAM_KEYS = {"token_file", "chat_id", "api_url"}
_EMAIL_KEYS = {"host", "port", "security", "user", "password_file", "sender", "recipients"}
#: how a mail server is spoken to; the first is used when none is named
MAIL_SECURITY = ("starttls", "ssl", "none")
#: what the file of the logo of the station may be, and what its content is then
LOGO_SUFFIXES = {".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".webp": "webp"}
#: the longest name an app may have: below a symbol there is room for less
APP_NAME_MAX = 45
_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
#: where the Bot API of Telegram lives
TELEGRAM_API = "https://api.telegram.org"
#: names of this machine: the only ones that may be spoken to unencrypted
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
#: who answers for the messages to devices: an address for mail, or a page
_CONTACT = re.compile(r"^(mailto:[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+|https://[^\s<>]+)$")
#: where the service for the devices listens unless the configuration says
PUSH_PORT = 8791


@dataclass(frozen=True)
class Stats:
    """Counting from the access log of the web server."""

    #: the JSON access log of the web server; None = nothing is counted
    access_log: Optional[Path] = None
    #: sums are kept this many days
    keep_days: int = 400
    #: the sums also go into the inbox, as a file the studio may fetch
    studio_file: bool = True


@dataclass(frozen=True)
class App:
    """
    The player as an app: a phone can put its page on the home screen, and
    that page keeps the favourite shows of its listener on the device.
    """

    enabled: bool = False
    #: the name below the symbol; empty = the name of the station
    name: str = ""
    #: a square picture for the symbol; None = the logo of the station on a square
    icon: Optional[Path] = None
    #: the colour behind the symbol
    colour: str = "#ffffff"
    #: the colour of the bars of a phone around the app, and of the screen
    #: while it starts; empty = they go with the page, and start in ``colour``
    bars: str = ""
    #: how the app lays itself out
    layout: str = "stage"


@dataclass(frozen=True)
class Push:
    """
    Messages to the devices of listeners: a device is told when an episode
    of a marked show can be listened to.  Off until it is switched on.
    """

    enabled: bool = False
    #: told to the push services with every message: whom to write to when
    #: something is wrong with them ("mailto:..." or "https://...")
    contact: str = ""
    #: the port on this machine where the service for the devices listens
    port: int = PUSH_PORT


@dataclass(frozen=True)
class Telegram:
    """A bot that writes into one chat.  The token lies in a file of its own."""

    token_file: Path
    chat_id: str
    api_url: str = TELEGRAM_API


@dataclass(frozen=True)
class Email:
    """A mail server that takes messages for delivery, and who gets them."""

    host: str
    sender: str
    recipients: tuple[str, ...]
    port: int = 587
    security: str = MAIL_SECURITY[0]
    user: str = ""
    #: None = the server asks for no login
    password_file: Optional[Path] = None


@dataclass(frozen=True)
class Notify:
    """When somebody is told that something is wrong, and how."""

    #: minutes without a delivered recording before a message goes out
    silence_minutes: int = 100
    #: free space of the data drive below which a message goes out; 0 = not watched
    min_free_gb: float = 10.0
    #: a message is repeated after this many hours while the trouble lasts; 0 = never
    repeat_hours: int = 24
    telegram: Optional[Telegram] = None
    email: Optional[Email] = None

    @property
    def channels(self) -> tuple[str, ...]:
        """The ways a message can go; none means nobody is told."""
        return tuple(
            name for name, way in (("telegram", self.telegram), ("email", self.email)) if way
        )


@dataclass(frozen=True)
class Shows:
    """
    Shows that the view "Shows" of the player leaves out.  One that is
    found by the search alone is a show like the others everywhere else.
    One that is kept out altogether is in the days and in the programme
    of the days ahead, and nowhere else: it is no favourite - no star,
    not among the favourites of who marked a show of its name -, and
    nobody is told of its episodes.

    A show is named by its id, by its name, or by the type it has at the
    studio - the code of the type or its name.  Names and types are kept
    in lower case.
    """

    #: not in the list of the shows, but found by its search
    search_only_ids: frozenset[int] = field(default_factory=frozenset)
    search_only_names: frozenset[str] = field(default_factory=frozenset)
    search_only_types: frozenset[str] = field(default_factory=frozenset)
    #: neither in the list nor found
    hidden_ids: frozenset[int] = field(default_factory=frozenset)
    hidden_names: frozenset[str] = field(default_factory=frozenset)
    hidden_types: frozenset[str] = field(default_factory=frozenset)

    def listing(self, show_id: int, show_name: str = "", kind=None) -> str:
        """
        Where a show stands in the view of the shows: "" - in the list -,
        "search" - found by the search only - or "none".  ``kind`` is the
        type of the show as the studio delivered it, code and name, or
        None.  Where both lists name a show, it is in neither place.
        """
        name = str(show_name or "").strip().casefold()
        kinds = {str(word or "").strip().casefold() for word in (kind or ())} - {""}
        if show_id in self.hidden_ids or name in self.hidden_names or kinds & self.hidden_types:
            return "none"
        if (
            show_id in self.search_only_ids
            or name in self.search_only_names
            or kinds & self.search_only_types
        ):
            return "search"
        return ""


@dataclass(frozen=True)
class Config:
    data_dir: Path
    #: master switch; while off nothing is published and everything published is removed
    enabled: bool = False
    #: an episode stays online on the day it began and this many days after it
    publish_days: int = 7
    #: recordings are kept this many days
    raw_retention_days: int = 10
    #: public address of the folder with the published files
    public_base_url: str = ""
    #: folder with ffmpeg and ffprobe; empty = PATH
    ffmpeg_dir: str = ""
    #: an episode with less audio than this is not published
    min_audio_seconds: float = 60.0
    max_episodes_per_run: int = 5
    #: folder RASTATIME delivers into; None = ``inbox`` below the data folder
    inbox: Optional[Path] = None
    #: language of the player for a browser that asks for none it speaks
    language: str = "en"
    #: how the player lays itself out, unless the embedding page asks otherwise
    layout: str = LAYOUTS[0]
    #: which of its two sets of colours the player wears
    scheme: str = SCHEMES[0]
    #: at the end of an episode the player goes on with the one that was
    #: broadcast next - for this many hours without a touch of the listener.
    #: 0 = it stops at the end of every episode
    play_on_hours: int = 4
    #: the page of the player and the app say when the shows a listener has
    #: marked are on air next, as far as the studio tells it: for the rest
    #: of the day and this many days after it.  0 = they say nothing of it
    upcoming_days: int = 30
    #: style sheet with the looks of the station, served as ``theme.css``; font
    #: files that lie next to it are served as well
    theme_css: Optional[Path] = None
    #: the logo of the station: a picture that stands where a show has none.
    #: None = the one the studio delivers, if it delivers one
    station_logo: Optional[Path] = None
    #: a picture for the tab of a browser.  None = made from what the
    #: symbols of the app are made from, where the station offers the app
    favicon: Optional[Path] = None
    exclude_show_ids: frozenset[int] = field(default_factory=frozenset)
    #: lower-cased names
    exclude_show_names: frozenset[str] = field(default_factory=frozenset)
    #: shows the view of the shows leaves out
    shows: Shows = field(default_factory=Shows)
    #: messages when deliveries stop or runs fail
    notify: Notify = field(default_factory=Notify)
    #: who listened to what, counted from the log of the web server
    stats: Stats = field(default_factory=Stats)
    #: the player as an app on the home screen, with favourites
    app: App = field(default_factory=App)
    #: messages to the devices of listeners
    push: Push = field(default_factory=Push)

    @property
    def inbox_dir(self) -> Path:
        return self.inbox or self.data_dir / "inbox"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def rejected_dir(self) -> Path:
        """Delivered files that were refused, kept for a look."""
        return self.data_dir / "rejected"

    @property
    def extract_dir(self) -> Path:
        """The last data extract that was accepted."""
        return self.data_dir / "extract"

    @property
    def work_dir(self) -> Path:
        return self.data_dir / "work"

    @property
    def public_dir(self) -> Path:
        return self.data_dir / "public"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "state.sqlite"

    @property
    def lock_path(self) -> Path:
        return self.data_dir / "run.lock"

    @property
    def pictures_dir(self) -> Path:
        """The pictures as they were delivered.  Never served."""
        return self.data_dir / "pictures"

    @property
    def public_pictures_dir(self) -> Path:
        """The pictures this program made for the player."""
        return self.public_dir / "img"

    @property
    def app_dir(self) -> Path:
        """The symbols of the app, made by this program."""
        return self.public_dir / "app"

    @property
    def outbox_dir(self) -> Path:
        """What the studio may fetch: a folder in the inbox, the only place its account sees."""
        return self.inbox_dir / "outbox"

    @property
    def stats_path(self) -> Path:
        """The sums of what was listened to."""
        return self.data_dir / "stats.sqlite"

    @property
    def report_dir(self) -> Path:
        """The page with the sums.  Not below the public folder: it is not for everybody."""
        return self.data_dir / "report"

    @property
    def notify_path(self) -> Path:
        """What the notifier remembers from run to run."""
        return self.data_dir / "notify.json"

    @property
    def push_dir(self) -> Path:
        """The devices that are told, and the key they know this station by.  Never served."""
        return self.data_dir / "push"

    @property
    def origin(self) -> str:
        """Where the player is, as a browser names the place a page comes from; "" if unknown."""
        return origin_of(self.public_base_url)

    def is_excluded(self, show_id: int, show_name: str = "") -> bool:
        """True for a show that must never be published."""
        if show_id in self.exclude_show_ids:
            return True
        return str(show_name or "").strip().casefold() in self.exclude_show_names


def _number(table: dict, key: str, default, low, high, kind=int):
    value = table.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be a number")
    if kind is int and int(value) != value:
        raise ConfigError(f"{key} must be a whole number")
    if not low <= value <= high:
        raise ConfigError(f"{key} must be between {low} and {high}")
    return kind(value)


def _table(parent: dict, key: str, known: set[str], where: str) -> dict:
    table = parent.get(key) or {}
    if not isinstance(table, dict):
        raise ConfigError(f"[{where}] must be a table")
    unknown = set(table) - known
    if unknown:
        raise ConfigError(f"unknown key in [{where}]: {', '.join(sorted(unknown))}")
    return table


def _flag(table: dict, key: str, default: bool, where: str) -> bool:
    value = table.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{where}.{key} must be true or false")
    return value


def _text(table: dict, key: str, where: str) -> str:
    value = table.get(key, "")
    if not isinstance(value, str):
        raise ConfigError(f"{where}.{key} must be text")
    return value.strip()


def _file(table: dict, key: str, where: str) -> Optional[Path]:
    value = _text(table, key, where)
    if value and not Path(value).is_absolute():
        raise ConfigError(f"{where}.{key} must be an absolute path")
    return Path(value) if value else None


def _is_local(host: str) -> bool:
    return host.strip("[]").lower() in _LOCAL_HOSTS


def is_local_url(address: str) -> bool:
    """True for an address on this machine."""
    try:
        return _is_local(urlsplit(address).hostname or "")
    except ValueError:
        return False


def origin_of(address: str) -> str:
    """Scheme, host and port of an address, as a browser writes an origin; "" for none."""
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    usual = {"http": 80, "https": 443}[parts.scheme]
    return f"{parts.scheme}://{host}" + ("" if port in (None, usual) else f":{port}")


def _telegram(notify: dict) -> Optional[Telegram]:
    where = "notify.telegram"
    table = _table(notify, "telegram", _TELEGRAM_KEYS, where)
    token_file = _file(table, "token_file", where)
    chat_id = table.get("chat_id", "")
    # a chat is a number; written without quotes it is one here too
    if isinstance(chat_id, int) and not isinstance(chat_id, bool):
        chat_id = str(chat_id)
    if not isinstance(chat_id, str):
        raise ConfigError(f"{where}.chat_id must be text or a whole number")
    chat_id = chat_id.strip()
    api_url = _text(table, "api_url", where).rstrip("/") or TELEGRAM_API
    if not token_file and not chat_id:
        return None
    if not token_file or not chat_id:
        raise ConfigError(f"{where} needs both token_file and chat_id")
    host = api_url.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    if not api_url.startswith("https://") and not (
        api_url.startswith("http://") and _is_local(host)
    ):
        raise ConfigError(f"{where}.api_url must begin with https://")
    return Telegram(token_file=token_file, chat_id=chat_id, api_url=api_url)


def _email(notify: dict) -> Optional[Email]:
    where = "notify.email"
    table = _table(notify, "email", _EMAIL_KEYS, where)
    host = _text(table, "host", where)
    sender = _text(table, "sender", where)
    user = _text(table, "user", where)
    password_file = _file(table, "password_file", where)
    recipients = table.get("recipients", [])
    if not isinstance(recipients, list) or any(not isinstance(r, str) for r in recipients):
        raise ConfigError(f"{where}.recipients must be a list of addresses")
    recipients = tuple(r.strip() for r in recipients if r.strip())
    security = _text(table, "security", where).lower() or MAIL_SECURITY[0]
    if security not in MAIL_SECURITY:
        raise ConfigError(f"{where}.security must be one of: {', '.join(MAIL_SECURITY)}")
    port = _number(table, "port", 465 if security == "ssl" else 587, 1, 65535)
    if not host and not sender and not recipients:
        return None
    if not host or not sender or not recipients:
        raise ConfigError(f"{where} needs host, sender and recipients")
    for address in (sender, *recipients):
        if "@" not in address or any(c in address for c in "\r\n ,;<>"):
            raise ConfigError(f"{where}: {address!r} is not an address")
    if bool(user) != bool(password_file):
        raise ConfigError(f"{where} needs both user and password_file, or neither")
    if security == "none" and not _is_local(host):
        raise ConfigError(f"{where}.security may be \"none\" for a server on this machine only")
    return Email(
        host=host,
        sender=sender,
        recipients=recipients,
        port=port,
        security=security,
        user=user,
        password_file=password_file,
    )


def _ids(table: dict, key: str, where: str) -> frozenset[int]:
    value = table.get(key, [])
    if not isinstance(value, list) or any(
        isinstance(i, bool) or not isinstance(i, int) for i in value
    ):
        raise ConfigError(f"{where}.{key} must be a list of whole numbers")
    return frozenset(value)


def _words(table: dict, key: str, where: str) -> frozenset[str]:
    value = table.get(key, [])
    if not isinstance(value, list) or any(not isinstance(n, str) for n in value):
        raise ConfigError(f"{where}.{key} must be a list of names")
    return frozenset(n.strip().casefold() for n in value if n.strip())


def _shows(data: dict) -> Shows:
    where = "shows"
    table = _table(data, "shows", _SHOWS_KEYS, where)
    return Shows(
        search_only_ids=_ids(table, "search_only_ids", where),
        search_only_names=_words(table, "search_only_names", where),
        search_only_types=_words(table, "search_only_types", where),
        hidden_ids=_ids(table, "hidden_ids", where),
        hidden_names=_words(table, "hidden_names", where),
        hidden_types=_words(table, "hidden_types", where),
    )


def _stats(data: dict) -> Stats:
    table = _table(data, "stats", _STATS_KEYS, "stats")
    return Stats(
        access_log=_file(table, "access_log", "stats"),
        keep_days=_number(table, "keep_days", 400, 30, 3650),
        studio_file=_flag(table, "studio_file", True, "stats"),
    )


def _app(data: dict) -> App:
    where = "app"
    table = _table(data, "app", _APP_KEYS, where)
    name = _text(table, "name", where)
    if len(name) > APP_NAME_MAX or any(ord(c) < 32 for c in name):
        raise ConfigError(f"{where}.name must be one line of {APP_NAME_MAX} characters at most")
    icon = _file(table, "icon", where)
    if icon and icon.suffix.lower() not in LOGO_SUFFIXES:
        raise ConfigError(f"{where}.icon must be a .jpg, .png or .webp file")
    colour = _text(table, "colour", where).lower() or "#ffffff"
    if not _COLOUR.match(colour):
        raise ConfigError(f"{where}.colour must be a colour like \"#1a2b3c\"")
    bars = _text(table, "bars", where).lower()
    if bars and not _COLOUR.match(bars):
        raise ConfigError(f"{where}.bars must be a colour like \"#1a2b3c\", or empty")
    layout = _text(table, "layout", where).lower() or "stage"
    if layout not in LAYOUTS:
        raise ConfigError(f"{where}.layout must be one of: {', '.join(LAYOUTS)}")
    return App(
        enabled=_flag(table, "enabled", False, where),
        name=name,
        icon=icon,
        colour=colour,
        bars=bars,
        layout=layout,
    )


def _push(data: dict, app: App, public_base_url: str) -> Push:
    where = "push"
    table = _table(data, "push", _PUSH_KEYS, where)
    push = Push(
        enabled=_flag(table, "enabled", False, where),
        contact=_text(table, "contact", where),
        port=_number(table, "port", PUSH_PORT, 1024, 65535),
    )
    if push.contact and not _CONTACT.match(push.contact):
        raise ConfigError(
            f'{where}.contact must be like "mailto:name@example.org" or "https://..."'
        )
    if not push.enabled:
        return push
    # what is told of are the marked shows, and those come with the app
    if not app.enabled:
        raise ConfigError(f"{where} needs the app: switch [app] on as well")
    if not push.contact:
        raise ConfigError(f"{where}.contact is required: the push services want to know it")
    origin = origin_of(public_base_url)
    if not origin or not (origin.startswith("https://") or is_local_url(public_base_url)):
        raise ConfigError(f"{where} needs public_base_url, with https: the service asks for it")
    return push


def _notify(data: dict) -> Notify:
    table = _table(data, "notify", _NOTIFY_KEYS, "notify")
    return Notify(
        silence_minutes=_number(table, "silence_minutes", 100, 30, 1440),
        min_free_gb=_number(table, "min_free_gb", 10.0, 0, 100000, float),
        repeat_hours=_number(table, "repeat_hours", 24, 0, 720),
        telegram=_telegram(table),
        email=_email(table),
    )


def parse_config(data: dict) -> Config:
    unknown = set(data) - {"rastarewind", "exclude", "shows", "notify", "stats", "app", "push"}
    if unknown:
        raise ConfigError(f"unknown section: {', '.join(sorted(unknown))}")
    main = data.get("rastarewind") or {}
    exclude = data.get("exclude") or {}
    if not isinstance(main, dict) or not isinstance(exclude, dict):
        raise ConfigError("[rastarewind] and [exclude] must be tables")
    unknown = set(main) - _MAIN_KEYS
    if unknown:
        raise ConfigError(f"unknown key in [rastarewind]: {', '.join(sorted(unknown))}")
    unknown = set(exclude) - _EXCLUDE_KEYS
    if unknown:
        raise ConfigError(f"unknown key in [exclude]: {', '.join(sorted(unknown))}")

    data_dir = main.get("data_dir")
    if not isinstance(data_dir, str) or not data_dir.strip():
        raise ConfigError("data_dir is required")
    if not Path(data_dir).is_absolute():
        raise ConfigError("data_dir must be an absolute path")
    enabled = main.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError("enabled must be true or false")
    for key in (
        "public_base_url",
        "ffmpeg_dir",
        "inbox_dir",
        "language",
        "layout",
        "scheme",
        "theme_css",
        "station_logo",
        "favicon",
    ):
        if not isinstance(main.get(key, ""), str):
            raise ConfigError(f"{key} must be text")
    inbox_dir = main.get("inbox_dir", "").strip()
    if inbox_dir and not Path(inbox_dir).is_absolute():
        raise ConfigError("inbox_dir must be an absolute path")
    theme_css = main.get("theme_css", "").strip()
    if theme_css and not Path(theme_css).is_absolute():
        raise ConfigError("theme_css must be an absolute path")
    station_logo = main.get("station_logo", "").strip()
    if station_logo and not Path(station_logo).is_absolute():
        raise ConfigError("station_logo must be an absolute path")
    if station_logo and Path(station_logo).suffix.lower() not in LOGO_SUFFIXES:
        raise ConfigError("station_logo must be a .jpg, .png or .webp file")
    favicon = main.get("favicon", "").strip()
    if favicon and not Path(favicon).is_absolute():
        raise ConfigError("favicon must be an absolute path")
    if favicon and Path(favicon).suffix.lower() not in LOGO_SUFFIXES:
        raise ConfigError("favicon must be a .jpg, .png or .webp file")
    language = main.get("language", "en").strip().lower()
    if language not in LANGUAGES:
        raise ConfigError(f"language must be one of: {', '.join(LANGUAGES)}")
    layout = main.get("layout", LAYOUTS[0]).strip().lower()
    if layout not in LAYOUTS:
        raise ConfigError(f"layout must be one of: {', '.join(LAYOUTS)}")
    scheme = main.get("scheme", SCHEMES[0]).strip().lower()
    if scheme not in SCHEMES:
        raise ConfigError(f"scheme must be one of: {', '.join(SCHEMES)}")

    show_ids = exclude.get("show_ids", [])
    show_names = exclude.get("show_names", [])
    if not isinstance(show_ids, list) or any(
        isinstance(i, bool) or not isinstance(i, int) for i in show_ids
    ):
        raise ConfigError("exclude.show_ids must be a list of whole numbers")
    if not isinstance(show_names, list) or any(not isinstance(n, str) for n in show_names):
        raise ConfigError("exclude.show_names must be a list of names")

    app = _app(data)
    return Config(
        data_dir=Path(data_dir),
        enabled=enabled,
        publish_days=_number(main, "publish_days", 7, 1, 30),
        raw_retention_days=_number(main, "raw_retention_days", 10, 1, 90),
        public_base_url=main.get("public_base_url", "").strip(),
        ffmpeg_dir=main.get("ffmpeg_dir", "").strip(),
        min_audio_seconds=_number(main, "min_audio_seconds", 60.0, 1, 3600, float),
        max_episodes_per_run=_number(main, "max_episodes_per_run", 5, 1, 100),
        inbox=Path(inbox_dir) if inbox_dir else None,
        language=language,
        layout=layout,
        scheme=scheme,
        play_on_hours=_number(main, "play_on_hours", 4, 0, 24),
        upcoming_days=_number(main, "upcoming_days", 30, 0, 60),
        theme_css=Path(theme_css) if theme_css else None,
        station_logo=Path(station_logo) if station_logo else None,
        favicon=Path(favicon) if favicon else None,
        exclude_show_ids=frozenset(show_ids),
        exclude_show_names=frozenset(n.strip().casefold() for n in show_names if n.strip()),
        shows=_shows(data),
        notify=_notify(data),
        stats=_stats(data),
        app=app,
        push=_push(data, app, main.get("public_base_url", "").strip()),
    )


def load_config(path: Path) -> Config:
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    return parse_config(data)
