"""
Cutting: join the pieces of a cut plan into one file, without re-encoding.

One ffmpeg call with the concat demuxer and ``-c copy``.  MP3 can only be cut
between frames (26 ms at 44.1 kHz), so a cut lands within one frame of the
planned second, and the first frames after a join may lean on data that was
cut away - a disturbance of a few hundredths of a second at each join.

The result is written to the given path and checked there; publishing it
(the rename into the public folder) is the caller's step.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from .recordings import Probe, ProbeError, probe
from .timeline import Piece

CUT_TIMEOUT = 900
# below-normal priority and no console window; both exist on Windows only
_CREATION_FLAGS = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(
    subprocess, "CREATE_NO_WINDOW", 0
)


class ToolMissing(Exception):
    """ffmpeg or ffprobe was not found."""


class CutError(Exception):
    """ffmpeg failed, or its result is not what the plan asked for."""


def find_tool(name: str, directory: str = "") -> str:
    """
    Path of ``ffmpeg`` / ``ffprobe``: inside ``directory`` when one is
    configured (a scheduled task rarely has them on its PATH), else on PATH.
    """
    if directory:
        candidate = Path(directory) / (name + (".exe" if sys.platform == "win32" else ""))
        if candidate.is_file():
            return str(candidate)
        raise ToolMissing(f"{name} not found in {directory}")
    found = shutil.which(name)
    if not found:
        raise ToolMissing(f"{name} not found on PATH (set ffmpeg_dir)")
    return found


def _quoted(path: str) -> str:
    # forward slashes and single quotes: nothing inside is special except the quote
    return "'" + str(path).replace("\\", "/").replace("'", "'\\''") + "'"


def concat_list(pieces: Sequence[Piece]) -> str:
    """The ffconcat script for the pieces."""
    lines = ["ffconcat version 1.0"]
    for piece in pieces:
        lines.append(f"file {_quoted(piece.path)}")
        if piece.inpoint > 0:
            lines.append(f"inpoint {piece.inpoint:.3f}")
        if piece.outpoint < piece.file_duration - 0.0005:
            lines.append(f"outpoint {piece.outpoint:.3f}")
    return "\n".join(lines) + "\n"


def cut(pieces: Sequence[Piece], target: Path, ffmpeg: str, *, timeout: int = CUT_TIMEOUT) -> None:
    """Write the joined pieces to ``target``.  Leaves nothing behind when it fails."""
    if not pieces:
        raise CutError("nothing to cut")
    target = Path(target)
    script = target.with_name(target.name + ".ffconcat")
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(script),
        "-map",
        "0:a:0",
        "-c",
        "copy",
        "-map_metadata",
        "-1",
        "-id3v2_version",
        "0",
        "-f",
        "mp3",
        "-y",
        str(target),
    ]
    try:
        script.write_text(concat_list(pieces), encoding="utf-8")
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=_CREATION_FLAGS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        target.unlink(missing_ok=True)
        raise CutError(str(exc)[:300]) from exc
    finally:
        script.unlink(missing_ok=True)
    if result.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        detail = (result.stderr or "").strip().splitlines()
        raise CutError(f"ffmpeg exit {result.returncode}: {detail[-1][:300] if detail else ''}")


def verify(target: Path, pieces: Sequence[Piece], ffprobe: str) -> Probe:
    """Check the cut file against the plan: MP3, and as long as planned."""
    try:
        found = probe(target, ffprobe)
    except ProbeError as exc:
        raise CutError(f"result unreadable: {exc}") from exc
    planned = sum(piece.length for piece in pieces)
    # every cut lands within one frame of its second, at both ends of a piece
    allowed = (2 * len(pieces) + 2) * found.frame_seconds + 0.05
    if found.codec != "mp3":
        raise CutError(f"result is {found.codec}, not mp3")
    if abs(found.duration - planned) > allowed:
        raise CutError(f"result is {found.duration:.2f} s long, planned {planned:.2f} s")
    return found
