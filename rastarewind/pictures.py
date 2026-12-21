"""
Pictures: of the shows, of the station, of tracks.

RASTATIME delivers a picture into the folder ``images`` of the inbox under
the name its content gives it (SHA-256 and the extension), and the data
extract names it (docs/RASTAREWIND_EXPORT_PICTURES.md).  The receiver has
taken what passed its checks into the folder ``pictures`` of the data
folder.  Here the pictures the player shows are made from those:

* **A delivered file is never served.**  The player gets a file this
  program made with ffmpeg - decoded and encoded anew, in the size the
  player shows, without anything that was embedded in the delivered one.
  A JPEG; a PNG with all its colours where one really sees through the
  picture.  Never a picture with a palette: ffmpeg would write its own.
* The made file is called after the content it was made from, so a browser
  may keep it for good, and it lies in ``img`` below the public folder.
* Shown are the pictures of shows and of the station.  The covers of tracks
  are kept as long as the extract names them, for the day the player shows
  what was played within an episode.
* The station may name a logo of its own in the configuration
  (``station_logo``).  It is made for the player like a delivered picture
  and comes before the picture of the station the studio delivers.
* A picture nobody names any more goes: what was made from it at once, the
  delivered file a day later - a picture arrives before the extract that
  names it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from . import cutter, export
from .config import LOGO_SUFFIXES, Config
from .store import STATION_LOGO, STATION_PICTURE, Store

logger = logging.getLogger("rastarewind")

#: the longer side of what the player gets, in pixels
SIZE = 512
MAX_BYTES = 2 * 1024 * 1024
MAX_SIDE = 8192
#: what ffprobe calls the content each extension stands for
CODECS = {"jpg": "mjpeg", "png": "png", "webp": "webp"}
#: a picture no extract names is kept this long
GRACE = timedelta(days=1)
TIMEOUT = 30
#: what this program puts into the folder ``img``
MADE = re.compile(r"^([0-9a-f]{32})-\d+\.(jpg|png)$")
#: never larger than it came, never stretched
SCALE = (
    f"scale='min({SIZE},iw)':'min({SIZE},ih)':force_original_aspect_ratio=decrease:flags=lanczos"
)
#: below this, a place of a picture lets through what lies behind it (255 lets nothing through)
OPAQUE = 250
_PNG = b"\x89PNG\r\n\x1a\n"
_FLAGS = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(
    subprocess, "CREATE_NO_WINDOW", 0
)


class PictureError(Exception):
    """A file is not a picture this program takes."""


class ToolTrouble(Exception):
    """
    Not the fault of the picture: ffmpeg or ffprobe did not run, or a file
    made before could not be replaced at this moment.  The next run tries again.
    """


def _run(command: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
            creationflags=_FLAGS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolTrouble(f"the tool did not answer: {type(exc).__name__}") from None


def inspect(path: Path, ffprobe: str) -> dict:
    """
    What a file holds: ``codec``, ``width``, ``height``, ``pixels`` (the
    format of its points) and ``alpha`` - whether that format can say where
    one sees through the picture.  PictureError if it holds no picture.
    """
    result = _run(
        [
            ffprobe, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,width,height,pix_fmt",
            "-of", "json", str(path),
        ]
    )  # fmt: skip
    try:
        stream = json.loads(result.stdout.decode("utf-8", "replace"))["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
        codec, pixels = str(stream["codec_name"]), str(stream.get("pix_fmt") or "")
    except (ValueError, KeyError, IndexError, TypeError):
        raise PictureError("it is not a picture") from None
    if result.returncode != 0 or width < 1 or height < 1:
        raise PictureError("it is not a picture")
    # formats that can say where one sees through; whether a picture does is
    # asked when it is made - most pictures with a palette do not
    alpha = pixels.startswith(("rgba", "bgra", "argb", "abgr", "ya", "yuva", "gbra", "pal8"))
    return {"codec": codec, "width": width, "height": height, "pixels": pixels, "alpha": alpha}


def check(path: Path, name: str, ffprobe: str) -> None:
    """Is ``path`` the picture its name ``name`` says it is?  PictureError if not."""
    found = inspect(path, ffprobe)
    extension = name.rsplit(".", 1)[-1]
    if found["codec"] != CODECS.get(extension):
        raise PictureError(f"its content is not {extension}")
    if max(found["width"], found["height"]) > MAX_SIDE:
        raise PictureError(f"a side is longer than {MAX_SIDE} pixels")


def _outdated(path: Path) -> bool:
    """
    Was this made file written with a palette?  Until December 2026 a
    picture that came with a palette was written with one again - with the
    palette of ffmpeg, grain in plain areas and fringes at edges.  Such a
    file is made anew; until that has worked it is better than no picture.
    """
    if path.suffix != ".png":
        return False
    try:
        with open(path, "rb") as handle:
            head = handle.read(26)
    except OSError:
        return False
    return len(head) == 26 and head[:8] == _PNG and head[25] == 3


def available(cfg: Config) -> dict[str, str]:
    """
    The made pictures in the public folder: the path of each, by what it
    was made from.  Where a picture has been made anew under another name
    and the file from before is still there, the new one counts.
    """
    found = {}
    try:
        entries = sorted(os.scandir(cfg.public_pictures_dir), key=lambda entry: entry.name)
        for entry in entries:
            match = MADE.match(entry.name)
            if not (match and entry.is_file() and entry.stat().st_size > 0):
                continue
            if match.group(1) not in found or not _outdated(Path(entry.path)):
                found[match.group(1)] = f"{cfg.public_pictures_dir.name}/{entry.name}"
    except OSError:
        pass
    return found


def path_of(found: dict[str, str], name: Optional[str]) -> Optional[str]:
    """Where the player finds the picture ``name``, if it has been made."""
    return found.get(name[:32]) if name else None


def _cannot(result: subprocess.CompletedProcess) -> PictureError:
    detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
    return PictureError(f"it cannot be made smaller: {detail[-1][:200] if detail else ''}")


def _seen_through(source: Path, ffmpeg: str) -> bool:
    """
    Does the picture, in the size the player gets, let through anywhere
    what lies behind it?  Its format alone does not tell: a picture with a
    palette, or one saved with a channel for it, is mostly one that does not.
    """
    result = _run(
        [
            ffmpeg, "-v", "error", "-nostdin", "-i", str(source), "-frames:v", "1",
            "-vf", SCALE + ",format=rgba", "-f", "rawvideo", "-pix_fmt", "rgba", "-",
        ]
    )  # fmt: skip
    through = result.stdout[3::4]
    if result.returncode != 0 or not through:
        raise _cannot(result)
    return min(through) < OPAQUE


def _make(cfg: Config, source: Path, ffmpeg: str, ffprobe: str) -> str:
    """Make the file for the player from a taken picture.  Returns its name."""
    alpha = inspect(source, ffprobe)["alpha"] and _seen_through(source, ffmpeg)
    name = f"{source.name[:32]}-{SIZE}.{'png' if alpha else 'jpg'}"
    work = cfg.work_dir / f"picture-{name}"
    # the first frame of several, and nothing of what was embedded
    command = [
        ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(source),
        "-frames:v", "1", "-vf", SCALE, "-map_metadata", "-1",
    ]  # fmt: skip
    if alpha:
        # all the colours and the channel that says where one sees through.
        # Left to itself, ffmpeg writes a picture that came with a palette
        # with a palette again - its own, with grain and fringes.
        command += ["-c:v", "png", "-pix_fmt", "rgba", "-f", "image2", str(work)]
    else:
        # every point with its own colour: pictures of shows are mostly
        # drawings and lettering, where colour kept at half the points
        # shows at the edges
        command += ["-c:v", "mjpeg", "-q:v", "3", "-pix_fmt", "yuvj444p", "-f", "image2", str(work)]
    result = _run(command)
    try:
        if result.returncode != 0 or not work.is_file() or work.stat().st_size == 0:
            raise _cannot(result)
        made = inspect(work, ffprobe)
        if made["codec"] != ("png" if alpha else "mjpeg") or made["pixels"].startswith("pal"):
            raise PictureError("what was made of it is not a picture")
        cfg.public_pictures_dir.mkdir(parents=True, exist_ok=True)
        target = cfg.public_pictures_dir / name
        try:
            os.replace(work, target)
        except OSError as exc:
            if not target.is_file():
                raise
            # made anew over a file that a web server is sending at this moment
            raise ToolTrouble(
                f"the file made before cannot be replaced: {type(exc).__name__}"
            ) from None
    finally:
        work.unlink(missing_ok=True)
    return name


def take_logo(cfg: Config, store: Store) -> Optional[str]:
    """
    The logo the configuration names: made for the player like a delivered
    picture, and written into the state under the name its content gives
    it.  Returns what is wrong with it, as text.  A file that cannot be
    read or used changes nothing: the logo from before stays.
    """
    before = store.get_meta(STATION_LOGO)
    source = cfg.station_logo
    if source is None:
        if before is not None:
            store.set_meta(STATION_LOGO, None)
        return None
    try:
        if source.stat().st_size > MAX_BYTES:
            limit = MAX_BYTES // (1024 * 1024)
            return f"station_logo: a picture may have {limit} MB at most"
        content = source.read_bytes()
    except OSError as exc:
        return f"station_logo cannot be read: {exc}"
    digest = hashlib.sha256(content).hexdigest()
    name = f"{digest}.{LOGO_SUFFIXES[source.suffix.lower()]}"
    if name[:32] not in available(cfg):
        try:
            ffmpeg = cutter.find_tool("ffmpeg", cfg.ffmpeg_dir)
            ffprobe = cutter.find_tool("ffprobe", cfg.ffmpeg_dir)
        except cutter.ToolMissing:
            return None  # the pass that cuts says so
        # under the name of its content, as the making asks for it; never
        # among the delivered pictures
        copy = cfg.work_dir / name
        try:
            copy.write_bytes(content)
            check(copy, name, ffprobe)
            _make(cfg, copy, ffmpeg, ffprobe)
        except ToolTrouble as exc:
            logger.warning("station_logo: %s; tried again with the next run", exc)
            return None
        except (PictureError, OSError) as exc:
            return f"station_logo: {exc}"
        finally:
            copy.unlink(missing_ok=True)
        logger.info("station_logo: made for the player")
    if name != before:
        store.set_meta(STATION_LOGO, name)
    return None


def station_path(found: dict[str, str], store: Store) -> Optional[str]:
    """
    Where the player finds the picture of the station: the logo of the
    configuration, or what the studio delivered for it.
    """
    logo = path_of(found, export.picture_name(store.get_meta(STATION_LOGO)))
    return logo or path_of(found, store.get_meta(STATION_PICTURE))


def named(store: Store) -> tuple[set[str], set[str]]:
    """
    The pictures in use: those the player shows - what the extract names
    for shows and station, and the logo of the configuration - and all of
    them.
    """
    shown = set(store.show_pictures().values())
    for key in (STATION_PICTURE, STATION_LOGO):
        station = export.picture_name(store.get_meta(key))
        if station:
            shown.add(station)
    return shown, shown | store.track_pictures()


def tend(cfg: Config, store: Store, now: datetime) -> tuple[int, list[tuple[str, str]]]:
    """
    Make what the player lacks and remove what nobody names.  Returns how
    many pictures were made, and the taken pictures that could not be used,
    each with the reason: the caller moves them aside.
    """
    shown, kept = named(store)
    made, failed = 0, []
    if not cfg.pictures_dir.is_dir() and not cfg.public_pictures_dir.is_dir():
        return made, failed
    present = available(cfg)
    again = {
        key for key, path in present.items()
        if _outdated(cfg.public_pictures_dir / path.rsplit("/", 1)[-1])
    }  # fmt: skip
    wanted = sorted(name for name in shown if name[:32] not in present or name[:32] in again)
    if wanted:
        try:
            ffmpeg = cutter.find_tool("ffmpeg", cfg.ffmpeg_dir)
            ffprobe = cutter.find_tool("ffprobe", cfg.ffmpeg_dir)
        except cutter.ToolMissing:
            wanted = []  # the pass that cuts says so
    for name in wanted:
        source = cfg.pictures_dir / name
        if not source.is_file():
            continue  # not delivered yet, or never
        try:
            _make(cfg, source, ffmpeg, ffprobe)
            made += 1
        except ToolTrouble as exc:
            logger.warning("picture %s: %s; tried again with the next run", name, exc)
        except (PictureError, OSError) as exc:
            failed.append((name, str(exc)))

    # what was made from a picture that no show has any more, and what a
    # picture made anew under another name has left behind
    keep = {name[:32] for name in shown}
    current = {path.rsplit("/", 1)[-1] for path in available(cfg).values()}
    try:
        entries = list(os.scandir(cfg.public_pictures_dir))
    except OSError:
        entries = []
    for entry in entries:
        match = MADE.match(entry.name)
        if match and (match.group(1) not in keep or entry.name not in current):
            try:
                Path(entry.path).unlink(missing_ok=True)
            except OSError:
                pass  # being sent at this moment: the next run
    # the delivered files nobody names: a day after they came
    for entry in os.scandir(cfg.pictures_dir) if cfg.pictures_dir.is_dir() else ():
        if not entry.is_file() or entry.name in kept:
            continue
        age = now.timestamp() - entry.stat().st_mtime
        if export.picture_name(entry.name) is None or age > GRACE.total_seconds():
            try:
                Path(entry.path).unlink()
            except OSError:
                pass
    return made, failed
