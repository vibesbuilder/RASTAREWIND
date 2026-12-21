"""
The player as an app.

A phone can put the page of the player on its home screen and open it from
there like an app, without the bars of a browser.  For that the page names
a manifest - what the app is called, how it looks, where it starts - and
symbols for the home screen.  Both are made here when the configuration
asks for the app (``[app]``):

* **The symbols** are made with ffmpeg, from the picture the configuration
  names (``icon``) or else from the logo of the station as the player shows
  it.  Always on a square in the colour of the app, and never seen
  through: a home screen puts a colour of its own behind what lets it
  through, mostly black.
* A picture of one's own is the symbol and fills the square.  A logo is no
  symbol: it stands whole in the middle with room around it - and once more
  with more room, for the systems that cut a symbol to a shape of their own.
* The symbols keep their names.  The manifest names them with a mark of
  what they were made from, so a browser takes new ones.
* **The manifest** says the name, the colour, the symbols and the address
  the app starts at: the page of the player in the layout of the app.

The app is the page: it needs a connection like the page does, and nothing
is kept on the device for a time without one.  No file here runs in the
background of a browser.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from . import cutter, pictures
from .config import LOGO_SUFFIXES, Config
from .store import APP_ICON, STATION_NAME, Store

logger = logging.getLogger("rastarewind")

MANIFEST_NAME = "manifest.json"
#: what the page is called where the station has no name (web/player.js says the same)
TITLES = {"en": "Listen again", "de": "Nachhören"}
#: the smallest side a picture for the symbol may have, in pixels
MIN_SIDE = 192
#: the symbols: file, side in pixels, what a system may do with it
PLAIN = (("icon-192.png", 192), ("icon-512.png", 512))
MASKABLE = ("icon-maskable-512.png", 512)
#: the one an iPhone asks the page for
TOUCH = ("icon-180.png", 180)
#: how much of the side a logo takes: as a symbol, and where a system cuts
#: the symbol to its own shape - there only the middle is sure to be seen
LOGO_PART = 0.76
MASKABLE_PART = 0.56
#: counts in the mark of the symbols: raised when they are made in another way
RECIPE = 1


class _Unusable(Exception):
    """The picture for the symbol cannot be used; the text says why."""


def start_path(cfg: Config) -> str:
    """Where the app starts, seen from the folder of the player; "" without an app."""
    return f"./?layout={cfg.app.layout}" if cfg.app.enabled else ""


def head(cfg: Config) -> str:
    """What the page says in its head for the app; nothing without one."""
    if not cfg.app.enabled:
        return ""
    return (
        f'<link rel="manifest" href="{MANIFEST_NAME}">\n'
        f'<link rel="apple-touch-icon" href="{cfg.app_dir.name}/{TOUCH[0]}">\n'
        f'<meta name="theme-color" content="{cfg.app.colour}">\n'
    )


def names(cfg: Config, store: Store) -> tuple[str, str]:
    """The name of the app, and the short one that stands below its symbol."""
    title = TITLES.get(cfg.language, TITLES["en"])
    if cfg.app.name:
        return cfg.app.name, cfg.app.name
    station = (store.get_meta(STATION_NAME) or "").strip()
    return (f"{station} – {title}", station) if station else (title, title)


def _made(cfg: Config, store: Store) -> tuple[str, str]:
    """What the symbols in the public folder were made from: the kind and the mark."""
    kind, _, mark = (store.get_meta(APP_ICON) or "").partition(":")
    return kind, mark


def _files(kind: str) -> list[tuple[str, int]]:
    return [*PLAIN, TOUCH] + ([MASKABLE] if kind == "logo" else [])


def manifest(cfg: Config, store: Store) -> dict:
    """What a browser has to know to put the player on a home screen."""
    name, short = names(cfg, store)
    document = {"name": name, "short_name": short, "lang": cfg.language}
    # Who the app is must not change with the address it starts at.  The
    # address of the player is known only where the configuration says it.
    path = urlsplit(cfg.public_base_url).path
    if cfg.public_base_url:
        document["id"] = path if path.endswith("/") else path + "/"
    document.update(
        {
            "start_url": start_path(cfg),
            "scope": "./",
            "display": "standalone",
            "background_color": cfg.app.colour,
            "theme_color": cfg.app.colour,
        }
    )
    kind, mark = _made(cfg, store)
    icons = []
    if mark:
        folder = cfg.app_dir.name
        for file, side in PLAIN:
            icons.append(
                {
                    "src": f"{folder}/{file}?v={mark}",
                    "sizes": f"{side}x{side}",
                    "type": "image/png",
                    "purpose": "any",
                }
            )
        if kind == "logo":
            file, side = MASKABLE
            icons.append(
                {
                    "src": f"{folder}/{file}?v={mark}",
                    "sizes": f"{side}x{side}",
                    "type": "image/png",
                    "purpose": "maskable",
                }
            )
    document["icons"] = icons
    return document


def _source(cfg: Config, store: Store) -> Optional[tuple[str, bytes, str]]:
    """
    What the symbols are made from: its kind ("icon" or "logo"), its
    content and what the content is.  None where there is nothing.
    """
    limit = pictures.MAX_BYTES // (1024 * 1024)
    if cfg.app.icon is not None:
        try:
            if cfg.app.icon.stat().st_size > pictures.MAX_BYTES:
                raise _Unusable(f"app.icon: a picture may have {limit} MB at most")
            content = cfg.app.icon.read_bytes()
        except OSError as exc:
            raise _Unusable(f"app.icon cannot be read: {exc}") from None
        return "icon", content, LOGO_SUFFIXES[cfg.app.icon.suffix.lower()]
    # the logo as the player shows it: made by this program, so it is a picture
    made = pictures.station_path(pictures.available(cfg), store)
    if not made:
        return None
    try:
        return "logo", (cfg.public_dir / made).read_bytes(), made.rsplit(".", 1)[-1]
    except OSError:
        return None


def _symbol(source: Path, work: Path, side: int, part: float, colour: str, tools) -> None:
    """One symbol: the picture whole, in the middle of a square of the colour."""
    ffmpeg, ffprobe = tools
    inner = max(1, round(side * part))
    graph = (
        f"[1:v]scale={inner}:{inner}:force_original_aspect_ratio=decrease:flags=lanczos,"
        "format=rgba[top];[0:v][top]overlay=(W-w)/2:(H-h)/2:format=auto,format=rgb24"
    )
    result = pictures._run(
        [
            ffmpeg, "-v", "error", "-nostdin", "-y",
            # the square in red, green and blue from the start: so it has the
            # colour that was asked for, and not one beside it
            "-f", "lavfi", "-i", f"color=c=0x{colour[1:]}:s={side}x{side},format=rgb24",
            "-i", str(source), "-filter_complex", graph, "-frames:v", "1",
            "-map_metadata", "-1", "-c:v", "png", "-pix_fmt", "rgb24", "-f", "image2", str(work),
        ]
    )  # fmt: skip
    if result.returncode != 0 or not work.is_file() or work.stat().st_size == 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        reason = detail[-1][:200] if detail else ""
        raise pictures.PictureError(f"no symbol can be made of it: {reason}")
    made = pictures.inspect(work, ffprobe)
    if (made["codec"], made["width"], made["height"]) != ("png", side, side) or made["alpha"]:
        raise pictures.PictureError("what was made of it is not a symbol")


def clear(cfg: Config, store: Store) -> None:
    """Without an app there are no symbols."""
    if store.get_meta(APP_ICON) is not None:
        store.set_meta(APP_ICON, None)
    try:
        entries = list(os.scandir(cfg.app_dir))
    except OSError:
        return
    for entry in entries:
        try:
            Path(entry.path).unlink()
        except OSError:
            pass  # being sent at this moment: the next run
    try:
        cfg.app_dir.rmdir()
    except OSError:
        pass


def tend(cfg: Config, store: Store) -> Optional[str]:
    """
    Make the symbols of the app when what they are made from has changed.
    Returns what is wrong, as text.  A picture that cannot be used changes
    nothing: the symbols from before stay.
    """
    if not cfg.app.enabled:
        clear(cfg, store)
        return None
    try:
        source = _source(cfg, store)
    except _Unusable as exc:
        return str(exc)
    if source is None:
        return "app: no symbol - name a picture as icon in [app], or give the station a logo"
    kind, content, extension = source
    digest = hashlib.sha256(f"{RECIPE}|{kind}|{cfg.app.colour}|".encode() + content).hexdigest()
    wanted = f"{kind}:{digest[:16]}"
    files = _files(kind)
    if store.get_meta(APP_ICON) == wanted and all(
        (cfg.app_dir / file).is_file() for file, _ in files
    ):
        return None
    try:
        tools = (
            cutter.find_tool("ffmpeg", cfg.ffmpeg_dir),
            cutter.find_tool("ffprobe", cfg.ffmpeg_dir),
        )
    except cutter.ToolMissing:
        return None  # the pass that cuts says so
    copy = cfg.work_dir / f"app-source.{extension}"
    works = [(cfg.work_dir / f"app-{file}", file) for file, _ in files]
    try:
        copy.write_bytes(content)
        if kind == "icon":
            pictures.check(copy, copy.name, tools[1])
            found = pictures.inspect(copy, tools[1])
            if min(found["width"], found["height"]) < MIN_SIDE:
                raise pictures.PictureError(f"a side is shorter than {MIN_SIDE} pixels")
        for (work, file), (_, side) in zip(works, files):
            part = 1.0 if kind == "icon" else MASKABLE_PART if file == MASKABLE[0] else LOGO_PART
            _symbol(copy, work, side, part, cfg.app.colour, tools)
        cfg.app_dir.mkdir(parents=True, exist_ok=True)
        for work, file in works:
            try:
                os.replace(work, cfg.app_dir / file)
            except OSError as exc:
                # over a file that a web server is sending at this moment
                raise pictures.ToolTrouble(
                    f"a symbol made before cannot be replaced: {type(exc).__name__}"
                ) from None
    except pictures.ToolTrouble as exc:
        logger.warning("app: %s; tried again with the next run", exc)
        return None
    except (pictures.PictureError, OSError) as exc:
        return f"app.icon: {exc}" if kind == "icon" else f"app: the logo of the station: {exc}"
    finally:
        copy.unlink(missing_ok=True)
        for work, _ in works:
            work.unlink(missing_ok=True)
    if kind != "logo":
        (cfg.app_dir / MASKABLE[0]).unlink(missing_ok=True)
    store.set_meta(APP_ICON, wanted)
    origin = "picture of the configuration" if kind == "icon" else "logo of the station"
    logger.info("app: symbols made from the %s", origin)
    return None
