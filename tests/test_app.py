"""
The player as an app: its symbols, its manifest and what the page says of
it - made when the configuration asks for the app, and gone when it does
not any more.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from test_pictures import made  # noqa: F401  (a fixture)
from test_receiver import LATER, Box

from rastarewind import app, pictures, player
from rastarewind.config import LAYOUTS, App

TEAL = "#0f766e"
SYMBOLS = ["icon-180.png", "icon-192.png", "icon-512.png"]
WITH_LOGO = sorted([*SYMBOLS, "icon-maskable-512.png"])
NO_SYMBOL = "app: no symbol - name a picture as icon in [app], or give the station a logo"


@pytest.fixture
def box(tmp_path, tones) -> Box:
    found = Box(tmp_path, tones)
    found.settings["app"] = App(enabled=True, colour=TEAL)
    return found


def symbols(cfg) -> list[str]:
    return sorted(entry.name for entry in cfg.app_dir.iterdir())


def manifest_of(box) -> dict:
    path = box.cfg().public_dir / app.MANIFEST_NAME
    return json.loads(path.read_text(encoding="utf-8"))


def page_of(box) -> str:
    return (box.cfg().public_dir / "index.html").read_text(encoding="utf-8")


def stamps(cfg) -> dict[str, int]:
    return {entry.name: entry.stat().st_mtime_ns for entry in cfg.app_dir.iterdir()}


def points(path: Path, ffmpeg: str) -> tuple[int, bytes]:
    """The side of a symbol and its points: red, green and blue each."""
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    side = round((len(raw) / 3) ** 0.5)
    assert side * side * 3 == len(raw)
    return side, raw


def point(path: Path, ffmpeg: str, x: float, y: float) -> str:
    """The colour at a place of a symbol; the place as parts of its side."""
    side, raw = points(path, ffmpeg)
    start = (int(y * (side - 1)) * side + int(x * (side - 1))) * 3
    return "#" + raw[start : start + 3].hex()


# -- no app -----------------------------------------------------------------------------------


def test_without_the_app_the_page_says_nothing_of_one(box, made):
    box.settings["app"] = App()
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    cfg = box.cfg()
    assert not (cfg.public_dir / app.MANIFEST_NAME).exists()
    assert not cfg.app_dir.exists()
    assert box.value("app_icon") is None
    page = page_of(box)
    assert 'data-app=""' in page
    for word in ("manifest", "apple-touch-icon", "theme-color", 'rel="icon"', "__APP"):
        assert word not in page.replace("manifest-src", ""), word
    embed = (cfg.public_dir / "embed.js").read_text(encoding="utf-8")
    assert 'var APP = "";' in embed


# -- the symbols ------------------------------------------------------------------------------


def test_the_logo_of_the_station_becomes_the_symbols(box, made, ffmpeg, ffprobe):
    box.settings["station_logo"] = made["logo"]
    box.whole_delivery()
    assert box.run().errors == []
    cfg = box.cfg()
    assert symbols(cfg) == WITH_LOGO
    sides = {"icon-180.png": 180, "icon-192.png": 192, "icon-512.png": 512}
    for name, side in {**sides, "icon-maskable-512.png": 512}.items():
        found = pictures.inspect(cfg.app_dir / name, ffprobe)
        assert (found["codec"], found["width"], found["height"]) == ("png", side, side), name
        # nothing of it lets through what a home screen puts behind it
        assert found["alpha"] is False, name
    # the logo stands whole in the middle, the colour of the app around it
    plain = cfg.app_dir / "icon-512.png"
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1), (0.5, 0.06), (0.06, 0.5)):
        assert point(plain, ffmpeg, x, y) == TEAL, (x, y)
    assert point(plain, ffmpeg, 0.2, 0.2) != TEAL
    # and with more room where a system cuts the symbol to a shape of its own
    cut = cfg.app_dir / "icon-maskable-512.png"
    assert point(cut, ffmpeg, 0.2, 0.2) == TEAL
    assert point(cut, ffmpeg, 0.3, 0.3) != TEAL
    assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    # nothing is made twice
    before = stamps(cfg)
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert stamps(cfg) == before


def test_a_picture_of_ones_own_is_the_symbol_and_fills_the_square(box, made, ffmpeg):
    box.settings["station_logo"] = made["wide"]
    box.settings["app"] = App(enabled=True, colour=TEAL, icon=made["logo"])
    assert box.run().errors == []
    cfg = box.cfg()
    # no second one with more room: nobody knows what of the picture may be cut
    assert symbols(cfg) == SYMBOLS
    assert [icon["purpose"] for icon in manifest_of(box)["icons"]] == ["any", "any"]
    for x, y in ((0, 0), (1, 1), (0.5, 0.5)):
        assert point(cfg.app_dir / "icon-512.png", ffmpeg, x, y) != TEAL, (x, y)
    assert box.value("app_icon").startswith("icon:")


def test_a_picture_that_is_no_square_stands_whole_on_one(box, made, ffmpeg, tmp_path):
    icon = tmp_path / "icon.jpg"
    shutil.copyfile(made["wide"], icon)  # three wide, two high
    box.settings["app"] = App(enabled=True, colour=TEAL, icon=icon)
    assert box.run().errors == []
    symbol = box.cfg().app_dir / "icon-512.png"
    assert point(symbol, ffmpeg, 0.5, 0.02) == TEAL
    assert point(symbol, ffmpeg, 0.5, 0.98) == TEAL
    assert point(symbol, ffmpeg, 0.01, 0.5) != TEAL


def test_the_symbols_follow_what_they_are_made_from(box, made, ffmpeg, tmp_path):
    logo = tmp_path / "logo.png"
    shutil.copyfile(made["logo"], logo)
    box.settings["station_logo"] = logo
    assert box.run().errors == []
    cfg = box.cfg()
    first = box.value("app_icon")
    assert re.fullmatch(r"logo:[0-9a-f]{16}", first)
    assert all(icon["src"].endswith("?v=" + first[5:]) for icon in manifest_of(box)["icons"])

    # another colour
    box.settings["app"] = App(enabled=True, colour="#123456")
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    second = box.value("app_icon")
    assert second != first
    assert point(cfg.app_dir / "icon-192.png", ffmpeg, 0, 0) == "#123456"
    manifest = manifest_of(box)
    assert manifest["theme_color"] == manifest["background_color"] == "#123456"
    assert all(icon["src"].endswith("?v=" + second[5:]) for icon in manifest["icons"])
    assert '<meta name="theme-color" content="#123456" data-follow="page">' in page_of(box)

    # another logo
    shutil.copyfile(made["wide"], logo.with_suffix(".jpg"))
    box.settings["station_logo"] = logo.with_suffix(".jpg")
    assert box.run(LATER + timedelta(minutes=10)).errors == []
    assert box.value("app_icon") not in (first, second)

    # a picture of one's own instead: the one with more room goes
    box.settings["app"] = App(enabled=True, colour="#123456", icon=made["logo"])
    assert box.run(LATER + timedelta(minutes=15)).errors == []
    assert symbols(cfg) == SYMBOLS
    # and back to the logo it is there again
    box.settings["app"] = App(enabled=True, colour="#123456")
    assert box.run(LATER + timedelta(minutes=20)).errors == []
    assert symbols(cfg) == WITH_LOGO


def test_a_symbol_that_was_lost_is_made_again(box, made):
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    cfg = box.cfg()
    (cfg.app_dir / "icon-192.png").unlink()
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert symbols(cfg) == WITH_LOGO


def test_without_a_picture_for_the_symbol_every_run_says_so(box):
    later = LATER
    for _ in range(2):
        assert box.run(later).errors == [NO_SYMBOL]
        later += timedelta(minutes=5)
    # the app is there all the same; a phone gives it a symbol of its own making
    manifest = manifest_of(box)
    assert manifest["icons"] == []
    assert manifest["start_url"] == "./?layout=stage"
    assert not box.cfg().app_dir.exists()


def test_an_icon_that_cannot_be_used_is_said_with_every_run_and_changes_nothing(
    box, made, ffmpeg, tmp_path
):
    icon = tmp_path / "icon.png"
    shutil.copyfile(made["logo"], icon)
    box.settings["app"] = App(enabled=True, colour=TEAL, icon=icon)
    assert box.run().errors == []
    cfg = box.cfg()
    good, mark = stamps(cfg), box.value("app_icon")
    small = tmp_path / "small.png"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-i", str(made["logo"]),
         "-vf", "scale=191:400", "-frames:v", "1", str(small)],
        check=True, capture_output=True,
    )  # fmt: skip
    cases = [
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "app.icon: it is not a picture"),
        (made["wide"].read_bytes(), "app.icon: its content is not png"),
        (small.read_bytes(), "app.icon: a side is shorter than 192 pixels"),
        (
            b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024),
            "app.icon: a picture may have 2 MB at most",
        ),
    ]
    later = LATER
    for content, said in cases:
        icon.write_bytes(content)
        for _ in range(2):
            later += timedelta(minutes=5)
            assert box.run(later).errors == [said]
        # the symbols from before stay, and nothing is left behind
        assert stamps(cfg) == good
        assert box.value("app_icon") == mark
        assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    icon.unlink()
    (error,) = box.run(later + timedelta(minutes=5)).errors
    assert error.startswith("app.icon cannot be read: ")
    assert stamps(cfg) == good
    assert len(manifest_of(box)["icons"]) == 2


def test_a_tool_that_does_not_answer_is_not_a_bad_icon(box, made, monkeypatch):
    def silent(command):
        raise pictures.ToolTrouble("the tool did not answer: TimeoutExpired")

    monkeypatch.setattr(pictures, "_run", silent)
    box.settings["app"] = App(enabled=True, icon=made["logo"])
    assert box.run().errors == []
    assert box.value("app_icon") is None
    assert [entry.name for entry in box.cfg().work_dir.iterdir()] == []


def test_a_symbol_that_is_being_sent_is_replaced_with_a_later_run(box, made, monkeypatch):
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    cfg = box.cfg()
    good, mark = stamps(cfg), box.value("app_icon")
    real = app.os.replace

    def held(source, target):
        if Path(target).parent == cfg.app_dir:
            raise PermissionError(13, "in use")
        return real(source, target)

    monkeypatch.setattr(app.os, "replace", held)
    box.settings["app"] = App(enabled=True, colour="#123456")
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert (stamps(cfg), box.value("app_icon")) == (good, mark)
    assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    monkeypatch.setattr(app.os, "replace", real)
    assert box.run(LATER + timedelta(minutes=10)).errors == []
    assert box.value("app_icon") != mark


# -- the manifest and the page ----------------------------------------------------------------


def test_the_manifest_says_what_a_phone_has_to_know(box, made):
    box.settings["station_logo"] = made["logo"]
    box.settings["public_base_url"] = "https://rewind.example.org/audio/"
    box.whole_delivery()
    assert box.run().errors == []
    manifest = manifest_of(box)
    mark = box.value("app_icon")[5:]
    assert manifest == {
        "name": "Example Radio – Listen again",
        "short_name": "Example Radio",
        "lang": "en",
        "id": "/audio/",
        "start_url": "./?layout=stage",
        "scope": "./",
        "display": "standalone",
        "background_color": TEAL,
        "theme_color": TEAL,
        "icons": [
            {
                "src": f"app/icon-192.png?v={mark}",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": f"app/icon-512.png?v={mark}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": f"app/icon-maskable-512.png?v={mark}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    # every file it names is there, in the folder of the player
    public = box.cfg().public_dir
    for icon in manifest["icons"]:
        assert (public / icon["src"].split("?")[0]).is_file()
    # written only when it says something new
    stamp = (public / app.MANIFEST_NAME).stat().st_mtime_ns
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert (public / app.MANIFEST_NAME).stat().st_mtime_ns == stamp


def test_the_page_names_the_manifest_and_where_the_app_starts(box, made):
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    page = page_of(box)
    assert '<link rel="manifest" href="manifest.json">' in page
    assert '<link rel="apple-touch-icon" href="app/icon-180.png">' in page
    # no colour of their own: the bars of a phone go with the page
    assert f'<meta name="theme-color" content="{TEAL}" data-follow="page">' in page
    assert 'data-app="./?layout=stage"' in page
    assert "__APP" not in page
    embed = (box.cfg().public_dir / "embed.js").read_text(encoding="utf-8")
    assert 'var APP = "./?layout=stage";' in embed and "__APP" not in embed
    # the script of the player is the same one with and without the app
    assert (box.cfg().public_dir / "player.js").read_bytes() == (
        player.WEB_DIR / "player.js"
    ).read_bytes()


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_app_starts_in_the_layout_of_the_configuration(box, layout):
    box.settings["app"] = App(enabled=True, layout=layout)
    box.run()
    assert manifest_of(box)["start_url"] == f"./?layout={layout}"
    assert f'data-app="./?layout={layout}"' in page_of(box)


def test_bars_of_their_own_colour_stay_as_they_are(box, made, ffmpeg):
    """Around the app and while it starts; the symbol keeps its own colour."""
    box.settings["station_logo"] = made["logo"]
    box.settings["app"] = App(enabled=True, colour=TEAL, bars="#101418")
    assert box.run().errors == []
    manifest = manifest_of(box)
    assert manifest["theme_color"] == manifest["background_color"] == "#101418"
    page = page_of(box)
    assert '<meta name="theme-color" content="#101418">' in page
    assert "data-follow" not in page
    assert point(box.cfg().app_dir / "icon-512.png", ffmpeg, 0, 0) == TEAL
    # taken away again, they go with the page and start in the colour of the symbol
    mark = box.value("app_icon")
    box.settings["app"] = App(enabled=True, colour=TEAL)
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert manifest_of(box)["theme_color"] == TEAL
    assert "data-follow" in page_of(box)
    # the symbols are none of the bars' business
    assert box.value("app_icon") == mark


def test_the_name_of_the_app(box):
    # no name of its own and no station that has said its name: what the page is called
    box.run(language="de")
    manifest = manifest_of(box)
    assert (manifest["name"], manifest["short_name"], manifest["lang"]) == (
        "Nachhören",
        "Nachhören",
        "de",
    )
    assert "id" not in manifest
    # the name of the station, once it is known
    box.whole_delivery()
    box.run(LATER + timedelta(minutes=5), language="de")
    manifest = manifest_of(box)
    assert (manifest["name"], manifest["short_name"]) == (
        "Example Radio – Nachhören",
        "Example Radio",
    )
    # and the name of the configuration before both
    box.settings["app"] = App(enabled=True, name="Rewind")
    box.run(LATER + timedelta(minutes=10))
    manifest = manifest_of(box)
    assert (manifest["name"], manifest["short_name"]) == ("Rewind", "Rewind")


def test_the_page_is_called_in_the_manifest_what_the_player_calls_it():
    script = (player.WEB_DIR / "player.js").read_text(encoding="utf-8")
    assert re.findall(r'^      title: "([^"]+)",$', script, re.M) == list(app.TITLES.values())
    assert list(app.TITLES) == ["en", "de"]


def test_the_address_the_app_starts_at_is_one_the_script_takes():
    script = (player.WEB_DIR / "player.js").read_text(encoding="utf-8")
    script = script[script.index("function appStartOf(value) {") :]
    script = script[: script.index("\n  }\n")]
    (pattern,) = re.findall(r"return /(\^.+\$)/\.test\(asked\) \? asked : \"\";", script)
    for layout in LAYOUTS:
        assert re.fullmatch(pattern.strip("^$"), f"./?layout={layout}"), layout


# -- switched off again -----------------------------------------------------------------------


def test_switched_off_again_the_app_goes(box, made):
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    cfg = box.cfg()
    assert (cfg.public_dir / app.MANIFEST_NAME).is_file() and symbols(cfg) == WITH_LOGO
    box.settings["app"] = App()
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    assert not (cfg.public_dir / app.MANIFEST_NAME).exists()
    assert not cfg.app_dir.exists()
    assert box.value("app_icon") is None
    assert 'data-app=""' in page_of(box)
    # the logo of the station is none of the app's
    assert len(list(cfg.public_pictures_dir.iterdir())) == 1


# -- the symbol in the tab of a browser -------------------------------------------------------


def tab_link(box) -> list[str]:
    return re.findall(r'<link rel="icon" type="image/png" href="([^"]+)">', page_of(box))


def through(path: Path, ffmpeg: str) -> tuple[int, list[int]]:
    """The side of a symbol for a tab, and how much each of its points hides: 0 is nothing."""
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    side = round((len(raw) / 4) ** 0.5)
    assert side * side * 4 == len(raw)
    return side, list(raw[3::4])


def test_with_the_app_the_tab_shows_what_its_symbols_are_made_from(box, made, ffmpeg, ffprobe):
    """Not the symbol of the app: its square of a colour would stand in a tab as a box."""
    box.settings["station_logo"] = made["logo"]
    assert box.run().errors == []
    cfg = box.cfg()
    target = cfg.public_dir / app.TAB[0]
    found = pictures.inspect(target, ffprobe)
    assert (found["codec"], found["width"], found["height"]) == ("png", 96, 96)
    assert found["alpha"] is True
    # the logo of the fixtures lets a little through everywhere: so does the symbol
    side, hides = through(target, ffmpeg)
    assert 0 < max(hides) < 255
    assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    # the page is written before the symbols are made: the run after names it
    assert tab_link(box) == []
    stamp = target.stat().st_mtime_ns
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    (address,) = tab_link(box)
    assert re.fullmatch(r"favicon\.png\?v=[0-9a-f]{12}", address)
    # nothing is made twice, and the colour of the app is none of it
    box.settings["app"] = App(enabled=True, colour="#123456")
    for minutes in (10, 15):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert target.stat().st_mtime_ns == stamp
    assert tab_link(box) == [address]
    # a picture of the app's own comes before the logo here as well
    box.settings["app"] = App(enabled=True, icon=made["wide"])
    for minutes in (20, 25):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert tab_link(box) != [address]
    assert tab_link(box)[0].startswith("favicon.png?v=")
    # without the app there is nothing for the tab either
    box.settings["app"] = App()
    assert box.run(LATER + timedelta(minutes=30)).errors == []
    assert not target.exists() and box.value("tab_icon") is None
    assert tab_link(box) == []


def test_of_a_logo_the_tab_shows_what_can_be_seen(box, ffmpeg, tmp_path):
    """What is seen through around a logo is cut away: the logo is as large as a tab lets it be."""
    logo = tmp_path / "logo.png"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xfacc15:s=400x200",
         "-vf", "format=rgba,pad=600:400:100:100:color=black@0", "-frames:v", "1", str(logo)],
        check=True, capture_output=True,
    )  # fmt: skip
    box.settings["station_logo"] = logo
    assert box.run().errors == []
    cfg = box.cfg()
    side, hides = through(cfg.public_dir / app.TAB[0], ffmpeg)
    assert side == 96
    row = hides[48 * 96 : 49 * 96]
    # from edge to edge - with its own room around it, it would begin at the 16th point
    assert (row[1], row[48], row[94]) == (255, 255, 255)
    column = hides[48::96]
    assert (column[2], column[21], column[27], column[68], column[74], column[93]) == (
        0, 0, 255, 255, 0, 0,
    )  # fmt: skip
    # the symbols of the app keep the room around the logo: a home screen wants it
    assert point(cfg.app_dir / "icon-512.png", ffmpeg, 0.06, 0.5) == TEAL


def test_the_symbol_of_the_app_stands_in_the_tab_until_one_for_it_is_there(
    box, made, monkeypatch, caplog
):
    box.settings["station_logo"] = made["logo"]
    made_tab = app._tab

    def refuses(source, work, tools, trim):
        raise pictures.PictureError("no symbol can be made of it: ")

    monkeypatch.setattr(app, "_tab", refuses)
    with caplog.at_level(logging.WARNING, logger="rastarewind"):
        for minutes in (0, 5, 10):
            assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    cfg = box.cfg()
    assert not (cfg.public_dir / app.TAB[0]).exists()
    (address,) = tab_link(box)
    assert re.fullmatch(r"app/icon-192\.png\?v=[0-9a-f]{12}", address)
    # said once, not with every run
    assert caplog.text.count("no symbol for the tab from the logo of the station") == 1
    assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    # another logo is tried anew
    monkeypatch.setattr(app, "_tab", made_tab)
    box.settings["station_logo"] = made["wide"]
    for minutes in (15, 20):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert tab_link(box)[0].startswith("favicon.png?v=")


def test_a_picture_of_ones_own_for_the_tab(box, made, ffmpeg, ffprobe, tmp_path):
    """With or without an app; whole on a square, and seen through around it."""
    box.settings["app"] = App()
    source = tmp_path / "tab.jpg"
    shutil.copyfile(made["wide"], source)  # three wide, two high
    box.settings["favicon"] = source
    assert box.run().errors == []
    cfg = box.cfg()
    target = cfg.public_dir / app.TAB[0]
    found = pictures.inspect(target, ffprobe)
    assert (found["codec"], found["width"], found["height"]) == ("png", 96, 96)
    assert found["alpha"] is True
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(target), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    through = [raw[(y * 96 + 48) * 4 + 3] for y in (2, 48, 93)]
    assert through == [0, 255, 0]
    assert re.fullmatch(r"[0-9a-f]{16}", box.value("tab_icon"))
    assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    # the page names it from the next run on, and nothing of an app
    assert tab_link(box) == []
    stamp = target.stat().st_mtime_ns
    assert box.run(LATER + timedelta(minutes=5)).errors == []
    (address,) = tab_link(box)
    assert re.fullmatch(r"favicon\.png\?v=[0-9a-f]{12}", address)
    assert "manifest" not in page_of(box).replace("manifest-src", "")
    # nothing is made twice
    assert target.stat().st_mtime_ns == stamp

    # another picture: another symbol, and another address for it
    shutil.copyfile(made["small"], source)
    mark = box.value("tab_icon")
    for minutes in (10, 15):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert box.value("tab_icon") != mark
    assert tab_link(box) != [address]

    # it comes before the symbol of the app
    box.settings["station_logo"] = made["logo"]
    box.settings["app"] = App(enabled=True)
    for minutes in (20, 25):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert tab_link(box)[0].startswith("favicon.png?v=")

    # and without it the tab shows what the symbols of the app are made from
    named = tab_link(box)
    del box.settings["favicon"]
    for minutes in (30, 35):
        assert box.run(LATER + timedelta(minutes=minutes)).errors == []
    assert tab_link(box)[0].startswith("favicon.png?v=")
    assert tab_link(box) != named


def test_a_small_picture_for_the_tab_is_not_made_larger(box, made, ffmpeg, ffprobe, tmp_path):
    """A tab shows 16 or 32 points: a symbol made for it is taken as large as it is."""
    box.settings["app"] = App()
    source = tmp_path / "tab.png"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-i", str(made["logo"]),
         "-vf", "scale=32:32", "-frames:v", "1", str(source)],
        check=True, capture_output=True,
    )  # fmt: skip
    box.settings["favicon"] = source
    assert box.run().errors == []
    found = pictures.inspect(box.cfg().public_dir / app.TAB[0], ffprobe)
    assert (found["codec"], found["width"], found["height"]) == ("png", 32, 32)


def test_a_picture_for_the_tab_that_cannot_be_used_changes_nothing(box, made, ffmpeg, tmp_path):
    box.settings["app"] = App()
    source = tmp_path / "tab.png"
    shutil.copyfile(made["logo"], source)
    box.settings["favicon"] = source
    assert box.run().errors == []
    cfg = box.cfg()
    target = cfg.public_dir / app.TAB[0]
    good, mark = target.read_bytes(), box.value("tab_icon")
    small = tmp_path / "small.png"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-i", str(made["logo"]),
         "-vf", "scale=15:120", "-frames:v", "1", str(small)],
        check=True, capture_output=True,
    )  # fmt: skip
    cases = [
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "favicon: it is not a picture"),
        (made["wide"].read_bytes(), "favicon: its content is not png"),
        (small.read_bytes(), "favicon: a side is shorter than 16 pixels"),
        (
            b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024),
            "favicon: a picture may have 2 MB at most",
        ),
    ]
    later = LATER
    for content, said in cases:
        source.write_bytes(content)
        for _ in range(2):
            later += timedelta(minutes=5)
            assert box.run(later).errors == [said]
        assert (target.read_bytes(), box.value("tab_icon")) == (good, mark)
        assert [entry.name for entry in cfg.work_dir.iterdir()] == []
    source.unlink()
    (error,) = box.run(later + timedelta(minutes=5)).errors
    assert error.startswith("favicon cannot be read: ")
    assert target.read_bytes() == good
    assert len(tab_link(box)) == 1


def test_a_tool_that_does_not_answer_is_not_a_bad_picture_for_the_tab(box, made, monkeypatch):
    def silent(command):
        raise pictures.ToolTrouble("the tool did not answer: TimeoutExpired")

    monkeypatch.setattr(pictures, "_run", silent)
    box.settings["app"] = App()
    box.settings["favicon"] = made["logo"]
    assert box.run().errors == []
    assert box.value("tab_icon") is None
    assert not (box.cfg().public_dir / app.TAB[0]).exists()
    assert [entry.name for entry in box.cfg().work_dir.iterdir()] == []
