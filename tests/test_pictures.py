"""
Pictures of shows: taken from the inbox, made anew for the player, named in
the programme - and gone when nobody names them.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import zlib
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import NOW, SHOWS
from helpers import at
from test_receiver import LATER, Box

from rastarewind import pictures, testdata


@pytest.fixture
def box(tmp_path, tones) -> Box:
    return Box(tmp_path, tones)


@pytest.fixture(scope="module")
def made(tmp_path_factory, ffmpeg) -> dict:
    """A few pictures as a studio might send them."""
    folder = tmp_path_factory.mktemp("pictures")
    testdata.make_picture(folder / "wide.jpg", ffmpeg, "c2410c", (1200, 800))
    testdata.make_picture(folder / "small.jpg", ffmpeg, "2563eb", (200, 120))
    testdata.make_picture(folder / "logo.png", ffmpeg, "111827", (600, 600))
    return {path.stem: path for path in folder.iterdir()}


def shows_with(**images) -> list[dict]:
    """The shows of the fixtures, each with the picture named for its id, if one is."""
    shows = []
    for show in SHOWS:
        image = images.get(str(show["id"]))
        shows.append({**show, "image": image} if image else dict(show))
    return shows


def size_of(path, ffprobe) -> tuple[int, int]:
    found = pictures.inspect(path, ffprobe)
    return found["width"], found["height"]


def kept(cfg) -> list[str]:
    """The pictures as they were delivered."""
    return sorted(entry.name for entry in cfg.pictures_dir.iterdir())


def programme_of(box) -> dict:
    return json.loads((box.cfg().public_dir / "programme.json").read_text(encoding="utf-8"))


#: the colours of a drawing, as a drawing program keeps them: in a palette
PALETTE = [(250, 204, 21), (17, 24, 39), (255, 255, 255), (220, 38, 38)]


def palette_png(path: Path, clear: bool = False, side: int = 600) -> Path:
    """
    A PNG with a palette, the way logos and drawings are saved: plain
    squares in four colours, written by hand because ffmpeg writes no
    palette of one's own choice.  With ``clear`` the white squares let
    through what lies behind them.
    """

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(
        b"\x00" + bytes((x * 4 // side + y * 4 // side) % 4 for x in range(side))
        for y in range(side)
    )
    parts = [
        b"\x89PNG\r\n\x1a\n",
        chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 3, 0, 0, 0)),
        chunk(b"PLTE", bytes(value for colour in PALETTE for value in colour)),
    ]
    if clear:
        parts.append(chunk(b"tRNS", bytes([255, 255, 0])))
    parts += [chunk(b"IDAT", zlib.compress(rows)), chunk(b"IEND", b"")]
    path.write_bytes(b"".join(parts))
    return path


def colours_kept(path: Path) -> int:
    """How a PNG keeps its colours: 3 is a palette, 6 every colour and where one sees through."""
    return path.read_bytes()[25]


def square_of(path: Path, ffmpeg: str, column: int, row: int = 0) -> list[tuple[int, ...]]:
    """
    The points in the middle of one of the squares of a picture made from
    ``palette_png``, 512 pixels wide: (red, green, blue, opaque) each.
    """
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    assert len(raw) == 512 * 512 * 4
    points = []
    for y in range(row * 128 + 48, row * 128 + 80):
        start = (y * 512 + column * 128 + 48) * 4
        points += [tuple(raw[at : at + 4]) for at in range(start, start + 32 * 4, 4)]
    return points


def made_names(cfg) -> list[str]:
    return sorted(entry.name for entry in cfg.public_pictures_dir.iterdir())


# -- taking --------------------------------------------------------------------------------


def test_a_picture_is_taken_and_kept_out_of_the_public_folder(box, made):
    name = testdata.deliver_picture(box.inbox, made["wide"])
    got = box.receive()
    assert (got.pictures, got.rejected, got.foreign, got.errors) == (1, 0, 0, [])
    cfg = box.cfg()
    assert [entry.name for entry in cfg.pictures_dir.iterdir()] == [name]
    assert list((box.inbox / "images").iterdir()) == []
    assert cfg.public_dir not in (cfg.pictures_dir / name).parents
    # the same picture again: the same name is the same content
    testdata.deliver_picture(box.inbox, made["wide"])
    got = box.receive()
    assert (got.pictures, got.rejected, got.errors) == (0, 0, [])
    assert list((box.inbox / "images").iterdir()) == []


def test_what_is_not_the_picture_its_name_says_is_refused(box, made, tmp_path):
    images = box.inbox / "images"
    wide = made["wide"].read_bytes()
    digest = hashlib.sha256(wide).hexdigest()
    other = hashlib.sha256(b"other").hexdigest()
    text = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    cases = {
        "cover.jpg": (wide, "not the name of a picture"),
        digest.upper() + ".jpg": (wide, "not the name of a picture"),
        digest + ".gif": (wide, "not the name of a picture"),
        other + ".jpg": (wide, "its content is not what its name says"),
        digest + ".png": (wide, "its content is not png"),
        hashlib.sha256(text).hexdigest() + ".png": (text, "it is not a picture"),
    }
    large = b"\xff\xd8" + b"\x00" * (2 * 1024 * 1024)
    cases[hashlib.sha256(large).hexdigest() + ".jpg"] = (large, "a picture may have 2 MB at most")
    for name, (content, _) in cases.items():
        testdata.upload(images, name, content)
    (images / "folder").mkdir()
    (images / (digest + ".jpg.part")).write_bytes(wide[:100])
    got = box.receive()
    assert (got.pictures, got.rejected, got.foreign) == (0, len(cases), 1)
    for name, (_, reason) in cases.items():
        assert f"{name} refused: {reason}" in got.errors
    assert sorted(box.refused()) == sorted(cases)
    assert not box.cfg().pictures_dir.exists() or list(box.cfg().pictures_dir.iterdir()) == []
    # an upload in progress is left alone
    assert [entry.name for entry in images.iterdir() if entry.is_file()] == [digest + ".jpg.part"]


def test_a_picture_with_a_side_too_long_is_refused(box, made, monkeypatch):
    monkeypatch.setattr(pictures, "MAX_SIDE", 1000)
    name = testdata.deliver_picture(box.inbox, made["wide"])
    got = box.receive()
    assert got.errors == [f"{name} refused: a side is longer than 1000 pixels"]


# -- making, and the programme -----------------------------------------------------------


def test_the_player_gets_a_file_made_anew(box, made, ffprobe):
    wide = testdata.deliver_picture(box.inbox, made["wide"])
    small = testdata.deliver_picture(box.inbox, made["small"])
    logo = testdata.deliver_picture(box.inbox, made["logo"])
    box.whole_delivery()
    station = {"name": "Example Radio", "timezone": "Europe/Berlin", "image": logo}
    box.extract(at(13, 4), shows=shows_with(**{"1": wide, "2": small}), station=station)
    result = box.run()
    assert result.errors == []
    cfg = box.cfg()
    found = sorted(entry.name for entry in cfg.public_pictures_dir.iterdir())
    assert found == sorted(
        [f"{wide[:32]}-512.jpg", f"{small[:32]}-512.jpg", f"{logo[:32]}-512.png"]
    )
    # never larger than 512, never stretched, the shape kept
    assert size_of(cfg.public_pictures_dir / f"{wide[:32]}-512.jpg", ffprobe) == (512, 341)
    assert size_of(cfg.public_pictures_dir / f"{small[:32]}-512.jpg", ffprobe) == (200, 120)
    logo_made = pictures.inspect(cfg.public_pictures_dir / f"{logo[:32]}-512.png", ffprobe)
    assert (logo_made["width"], logo_made["codec"], logo_made["alpha"]) == (512, "png", True)
    # not the delivered bytes
    assert (cfg.public_pictures_dir / f"{small[:32]}-512.jpg").read_bytes() != (
        made["small"].read_bytes()
    )
    document = programme_of(box)
    assert document["shows"]["1"]["picture"] == f"img/{wide[:32]}-512.jpg"
    assert document["shows"]["2"]["picture"] == f"img/{small[:32]}-512.jpg"
    assert document["station"]["picture"] == f"img/{logo[:32]}-512.png"
    # nothing is made twice
    stamp = (cfg.public_pictures_dir / f"{wide[:32]}-512.jpg").stat().st_mtime_ns
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert (cfg.public_pictures_dir / f"{wide[:32]}-512.jpg").stat().st_mtime_ns == stamp


def test_a_picture_with_a_palette_becomes_a_jpeg_with_plain_colours(box, tmp_path, ffmpeg, ffprobe):
    drawing = palette_png(tmp_path / "drawing.png")
    assert pictures.inspect(drawing, ffprobe)["pixels"] == "pal8"
    name = testdata.deliver_picture(box.inbox, drawing)
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": name}))
    assert box.run().errors == []
    cfg = box.cfg()
    # its format could say where one sees through, the picture does not: a JPEG
    assert made_names(cfg) == [f"{name[:32]}-512.jpg"]
    target = cfg.public_pictures_dir / f"{name[:32]}-512.jpg"
    found = pictures.inspect(target, ffprobe)
    assert (found["codec"], found["width"], found["height"]) == ("mjpeg", 512, 512)
    # every point with its own colour
    assert found["pixels"] in ("yuvj444p", "yuv444p")
    # a plain square stays plain and keeps its colour: no grain of a palette that is not its own
    for column, colour in enumerate(PALETTE):
        for point in square_of(target, ffmpeg, column):
            assert max(abs(point[at] - colour[at]) for at in range(3)) <= 6, (column, point)
    assert programme_of(box)["shows"]["1"]["picture"] == f"img/{name[:32]}-512.jpg"


def test_a_palette_picture_one_sees_through_stays_a_png_without_a_palette(
    box, tmp_path, ffmpeg, ffprobe
):
    logo = palette_png(tmp_path / "logo.png", clear=True)
    name = testdata.deliver_picture(box.inbox, logo)
    box.whole_delivery()
    station = {"name": "Example Radio", "timezone": "Europe/Berlin", "image": name}
    box.extract(at(13, 4), station=station)
    assert box.run().errors == []
    cfg = box.cfg()
    assert made_names(cfg) == [f"{name[:32]}-512.png"]
    target = cfg.public_pictures_dir / f"{name[:32]}-512.png"
    assert colours_kept(target) == 6
    assert pictures.inspect(target, ffprobe)["pixels"] == "rgba"
    # the yellow square is one plain colour and opaque (making it smaller may round a
    # value by one), the white one lets everything through
    yellow = set(square_of(target, ffmpeg, 0))
    assert len(yellow) == 1
    assert all(abs(got - want) <= 2 for got, want in zip(yellow.pop(), (250, 204, 21, 255)))
    assert {point[3] for point in square_of(target, ffmpeg, 2)} == {0}


def test_a_picture_saved_with_a_channel_it_does_not_use_becomes_a_jpeg(box, tmp_path, ffmpeg):
    # a photograph saved as PNG "with transparency", every point of it opaque
    photo = tmp_path / "photo.png"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x2563eb:s=600x400",
         "-frames:v", "1", "-vf", "format=rgba", "-c:v", "png", "-f", "image2", str(photo)],
        check=True, capture_output=True,
    )  # fmt: skip
    assert colours_kept(photo) == 6
    name = testdata.deliver_picture(box.inbox, photo)
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": name}))
    assert box.run().errors == []
    assert made_names(box.cfg()) == [f"{name[:32]}-512.jpg"]


def test_a_file_made_with_a_palette_before_is_made_anew(box, tmp_path, monkeypatch):
    drawing = palette_png(tmp_path / "drawing.png")
    name = testdata.deliver_picture(box.inbox, drawing)
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": name}))
    cfg = box.cfg()
    # what the program left until December 2026: the picture, written with a palette again
    cfg.public_pictures_dir.mkdir(parents=True)
    before = cfg.public_pictures_dir / f"{name[:32]}-512.png"
    shutil.copyfile(drawing, before)

    def silent(cfg, source, ffmpeg, ffprobe):
        raise pictures.ToolTrouble("the tool did not answer: TimeoutExpired")

    # as long as it cannot be made anew, the file from before is the picture
    monkeypatch.setattr(pictures, "_make", silent)
    assert box.run().errors == []
    assert made_names(cfg) == [before.name]
    assert programme_of(box)["shows"]["1"]["picture"] == f"img/{before.name}"
    monkeypatch.undo()
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert made_names(cfg) == [f"{name[:32]}-512.jpg"]
    assert programme_of(box)["shows"]["1"]["picture"] == f"img/{name[:32]}-512.jpg"
    # and it stays: nothing is made a third time
    stamp = (cfg.public_pictures_dir / f"{name[:32]}-512.jpg").stat().st_mtime_ns
    assert box.run(LATER + timedelta(minutes=10)).errors == []
    assert (cfg.public_pictures_dir / f"{name[:32]}-512.jpg").stat().st_mtime_ns == stamp


def test_a_made_file_that_is_being_sent_is_replaced_with_a_later_run(box, tmp_path, monkeypatch):
    logo = palette_png(tmp_path / "logo.png", clear=True)
    name = testdata.deliver_picture(box.inbox, logo)
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": name}))
    cfg = box.cfg()
    cfg.public_pictures_dir.mkdir(parents=True)
    # made before with a palette, and to be made anew under the same name
    target = cfg.public_pictures_dir / f"{name[:32]}-512.png"
    shutil.copyfile(logo, target)
    replace = os.replace

    def held(source, destination):
        if Path(destination) == target:
            raise PermissionError(13, "in use")
        return replace(source, destination)

    monkeypatch.setattr(os, "replace", held)
    result = box.run()
    # not a bad picture: nothing refused, the file from before stays the picture
    assert (result.errors, result.rejected) == ([], 0)
    assert kept(cfg) == [name]
    assert colours_kept(target) == 3
    assert programme_of(box)["shows"]["1"]["picture"] == f"img/{target.name}"
    assert list(cfg.work_dir.glob("picture-*")) == []
    monkeypatch.undo()
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert made_names(cfg) == [target.name]
    assert colours_kept(target) == 6


def test_a_picture_that_has_not_arrived_is_no_picture_until_it_does(box, made):
    wide = hashlib.sha256(made["wide"].read_bytes()).hexdigest() + ".jpg"
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": wide}))
    assert box.run().errors == []
    assert programme_of(box)["shows"]["1"]["picture"] is None
    assert programme_of(box)["station"]["picture"] is None
    testdata.deliver_picture(box.inbox, made["wide"])
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert programme_of(box)["shows"]["1"]["picture"] == f"img/{wide[:32]}-512.jpg"


def test_a_picture_nobody_names_goes(box, made):
    wide = testdata.deliver_picture(box.inbox, made["wide"])
    small = testdata.deliver_picture(box.inbox, made["small"])
    cover = testdata.deliver_picture(box.inbox, made["logo"])
    box.whole_delivery()
    history = [{"id": 1, "starts": "2026-06-05T14:00:00.000+02:00", "image": cover}]
    box.extract(at(13, 4), shows=shows_with(**{"1": wide, "2": small}), history=history)
    box.run()
    cfg = box.cfg()
    # the cover of a track is kept and nothing is made of it yet
    assert kept(cfg) == sorted([wide, small, cover])
    assert len(list(cfg.public_pictures_dir.iterdir())) == 2
    # the next extract: show 2 has another picture, show 1 none, the track is gone
    box.extract(at(13, 30), shows=shows_with(**{"2": wide}))
    later = LATER + timedelta(minutes=30)
    assert box.run(later).errors == []
    assert [entry.name for entry in cfg.public_pictures_dir.iterdir()] == [f"{wide[:32]}-512.jpg"]
    document = programme_of(box)
    assert document["shows"]["1"]["picture"] is None
    assert document["shows"]["2"]["picture"] == f"img/{wide[:32]}-512.jpg"
    # what was delivered stays a day: a picture comes before the extract that names it
    assert kept(cfg) == sorted([wide, small, cover])
    for name in (small, cover):
        stamp = (later - timedelta(hours=25)).timestamp()
        os.utime(cfg.pictures_dir / name, (stamp, stamp))
    box.run(later + timedelta(minutes=5))
    assert kept(cfg) == [wide]


def test_a_picture_that_cannot_be_made_smaller_is_moved_aside_and_said_once(box, made, monkeypatch):
    wide = testdata.deliver_picture(box.inbox, made["wide"])
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": wide}))

    def broken(cfg, source, ffmpeg, ffprobe):
        raise pictures.PictureError("it cannot be made smaller: no")

    monkeypatch.setattr(pictures, "_make", broken)
    result = box.run()
    assert result.errors == [f"{wide} refused: it cannot be made smaller: no"]
    assert result.rejected == 1 and box.refused() == [wide]
    assert programme_of(box)["shows"]["1"]["picture"] is None
    assert box.run(LATER + timedelta(minutes=5)).errors == []


def test_a_tool_that_does_not_answer_is_not_a_bad_picture(box, made, monkeypatch):
    name = testdata.deliver_picture(box.inbox, made["wide"])

    def silent(command):
        raise pictures.ToolTrouble("the tool did not answer: TimeoutExpired")

    monkeypatch.setattr(pictures, "_run", silent)
    got = box.receive()
    assert (got.pictures, got.rejected, got.errors) == (0, 0, [])
    assert [entry.name for entry in (box.inbox / "images").iterdir()] == [name]


def test_without_pictures_nothing_is_made_and_nothing_changes(box):
    box.whole_delivery()
    assert box.run().errors == []
    cfg = box.cfg()
    assert not cfg.pictures_dir.exists() and not cfg.public_pictures_dir.exists()
    assert programme_of(box)["shows"]["1"]["picture"] is None


def test_the_generator_delivers_pictures_before_the_extract(tmp_path, ffmpeg):
    inbox = tmp_path / "inbox"
    testdata.export_demo(inbox, ffmpeg, 1, NOW, NOW.astimezone().tzinfo, pictures=True)
    extract = json.loads((inbox / "rastatime-export.json").read_text(encoding="utf-8"))
    names = [show["image"] for show in extract["shows"] if "image" in show]
    names.append(extract["station"]["image"])
    assert len(names) == 3
    for name in names:
        content = (inbox / "images" / name).read_bytes()
        assert hashlib.sha256(content).hexdigest() == name[:64]


def test_what_is_made_holds_nothing_of_what_was_embedded(box, made, tmp_path):
    # a picture with a comment in it, as cameras and editors write them
    note = b"taken at the studio door"
    plain = made["wide"].read_bytes()
    marked = tmp_path / "marked.jpg"
    marked.write_bytes(
        plain[:2] + b"\xff\xfe" + (len(note) + 2).to_bytes(2, "big") + note + plain[2:]
    )
    name = testdata.deliver_picture(box.inbox, marked)
    box.whole_delivery()
    box.extract(at(13, 4), shows=shows_with(**{"1": name}))
    assert box.run().errors == []
    cfg = box.cfg()
    assert note in (cfg.pictures_dir / name).read_bytes()
    assert note not in (cfg.public_pictures_dir / f"{name[:32]}-512.jpg").read_bytes()
