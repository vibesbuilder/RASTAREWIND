"""
What the player gets: its own files and ``programme.json``.

The script of the player itself runs in a browser (``tests/web/selftest.html``);
here is what can be said about it without one.
"""

from __future__ import annotations

import json
import re
import textwrap
from datetime import timedelta
from typing import Optional

import pytest
from conftest import EPISODES, NOW, RUNNING, SHOWS, episode_rows
from helpers import at

from rastarewind import player, publish
from rastarewind.config import LANGUAGES, LAYOUTS, SCHEMES, App, Shows

ROOT = player.WEB_DIR.parent.parent

#: without the day of the station an episode stays this long after it began
LONGEST = timedelta(days=8, hours=1)
PLAYER_FILES = [
    "embed.js",
    "index.html",
    "lead.js",
    "player.css",
    "player.js",
    "programme.json",
    "theme.css",
]


def document(world) -> dict:
    path = world.cfg().public_dir / player.PROGRAMME_NAME
    return json.loads(path.read_text(encoding="utf-8"))


def version_of(world) -> str:
    page = (world.cfg().public_dir / "index.html").read_text(encoding="utf-8")
    (version,) = set(re.findall(r"\?v=(\w+)", page))
    return version


# ---------------------------------------------------------------------------
# programme.json
# ---------------------------------------------------------------------------


def test_programme_names_what_is_online(world):
    world.run()
    found = document(world)
    assert (found["format"], found["language"]) == (player.FORMAT, "en")
    assert found["updated"] == "2026-06-05T12:10:00.000Z"
    # 12 was not recorded: nothing to wait for
    assert [episode["id"] for episode in found["episodes"]] == [10, 11]
    assert sorted(found["shows"]) == ["1", "2"]
    assert found["shows"]["1"]["name"] == "Morning Show"
    assert sorted(e["sources"][0]["file"] for e in found["episodes"]) == world.online()

    first = found["episodes"][0]
    row = world.row(10)
    (source,) = first.pop("sources")
    assert first == {
        "id": 10,
        "show": "1",
        "day": "2026-06-05",
        "starts": "2026-06-05T11:59:00.000Z",
        "ends": "2026-06-05T12:01:00.000Z",
        "offset": None,
        "description": None,
        "until": row["expires_utc"],
    }
    assert source["file"] == f"{row['token']}.mp3"
    assert (world.cfg().public_dir / source["file"]).stat().st_size == source["bytes"]
    assert source["type"] == "audio/mpeg"
    assert source["duration"] == pytest.approx(120.0, abs=0.2)
    assert source["covered"] == first["ends"]
    assert source["timeline"] == json.loads(row["timeline"])


def test_holes_are_in_the_timeline(world):
    world.run()
    (source,) = document(world)["episodes"][1]["sources"]
    pieces = source["timeline"]
    # 12:02 - 12:04:30 with the hole from 12:02:30 to 12:03:30
    assert [round(piece["t"]) for piece in pieces] == [0, 90]
    assert [round(piece["len"]) for piece in pieces] == [30, 60]
    assert pieces[1]["pos"] == pytest.approx(30.0, abs=0.2)


def test_day_and_clock_of_the_station(world):
    store = world.store()
    store.apply_programme(
        SHOWS,
        [
            # the day the studio reported wins, whatever the times say
            {
                "id": 30,
                "show_id": 1,
                "starts_utc": at(11, 59).isoformat(),
                "ends_utc": at(12, 1).isoformat(),
                "local_day": "2026-06-06",
                "utc_offset": 120,
            },
            {
                "id": 31,
                "show_id": 2,
                "starts_utc": at(12, 2).isoformat(),
                "ends_utc": at(12, 4, 30).isoformat(),
                "utc_offset": -780,
            },
        ],
        at(11),
        at(13),
    )
    store.close()
    world.run()
    first, second = document(world)["episodes"]
    assert (first["day"], first["offset"]) == ("2026-06-06", 120)
    # no day reported: the day by the offset, 13 hours behind
    assert (second["day"], second["offset"]) == ("2026-06-04", -780)


def test_running_episode_tells_how_far_its_file_reaches(world, short_step):
    world.programme(RUNNING)
    world.complete_until(at(12))
    world.run(now=at(12, 1))
    (episode,) = document(world)["episodes"]
    (source,) = episode["sources"]
    assert (episode["ends"], source["covered"]) == (
        "2026-06-05T12:05:00.000Z",
        "2026-06-05T12:00:00.000Z",
    )
    first = source["file"]

    world.complete_until(at(12, 2, 30))
    world.run(now=at(12, 3))
    (source,) = document(world)["episodes"][0]["sources"]
    assert source["file"] != first
    assert source["covered"] == "2026-06-05T12:02:30.000Z"
    # the list names the longer file; the shorter one is still there for who plays it
    assert first in world.online()


def test_episode_that_is_not_cut_yet_is_listed_without_a_file(world):
    # the recordings of the last minutes have not arrived
    world.complete_until(at(11, 58))
    result = world.run()
    assert (result.published, result.ok) == (0, True)
    found = document(world)
    assert [episode["id"] for episode in found["episodes"]] == [10, 11, 12]
    assert all(episode["sources"] == [] for episode in found["episodes"])

    # three hours later nobody waits any more
    world.run(now=at(15, 5))
    assert [episode["id"] for episode in document(world)["episodes"]] == [12]
    world.run(now=at(15, 9))
    assert document(world)["episodes"] == []


def test_failed_episode_is_listed_while_it_is_tried(world, monkeypatch):
    def broken(*args, **kwargs):
        raise publish.cutter.CutError("no")

    monkeypatch.setattr(publish.cutter, "cut", broken)
    world.run()
    assert [episode["id"] for episode in document(world)["episodes"]] == [10, 11]
    assert all(episode["sources"] == [] for episode in document(world)["episodes"])
    store = world.store()
    for episode_id in (10, 11):
        store.update_publication(episode_id, attempts=publish.MAX_ATTEMPTS)
    store.close()
    world.run(now=NOW + timedelta(minutes=1))
    assert document(world)["episodes"] == []


def test_excluded_show_is_not_in_the_programme(world):
    world.run()
    world.run(exclude_show_ids=frozenset({2}))
    found = document(world)
    assert [episode["id"] for episode in found["episodes"]] == [10]
    assert sorted(found["shows"]) == ["1"]
    assert "Example Magazine" not in json.dumps(found)


def test_switched_off_the_programme_is_empty(world):
    world.run()
    world.run(enabled=False)
    found = document(world)
    assert (found["episodes"], found["shows"]) == ([], {})
    assert world.online() == []


def test_expired_episode_leaves_the_programme(world):
    world.run()
    world.run(now=NOW + LONGEST)
    assert document(world)["episodes"] == []


def test_episode_that_came_back_is_in_the_programme_again(world):
    world.run()
    world.run(now=NOW + LONGEST)
    world.run(now=NOW + LONGEST, publish_days=28)
    assert [episode["id"] for episode in document(world)["episodes"]] == [10, 11]


def test_episode_removed_at_the_studio_leaves_the_programme(world):
    world.run()
    world.programme({10: EPISODES[10]})
    world.run(now=NOW + timedelta(minutes=1))
    assert [episode["id"] for episode in document(world)["episodes"]] == [10]


def test_programme_is_written_only_when_it_says_something_new(world):
    world.run()
    before = document(world)["updated"]
    world.run(now=NOW + timedelta(minutes=1))
    assert document(world)["updated"] == before
    world.run(now=NOW + timedelta(minutes=2), exclude_show_ids=frozenset({2}))
    assert document(world)["updated"] == "2026-06-05T12:12:00.000Z"


def test_texts_are_cleaned_and_addresses_checked(world):
    shows = [
        {
            "id": 1,
            "name": "Morning Show",
            "description": "<p>News &amp; music</p><p>Every   day</p>",
            "genre": " Talk ",
            "url": "https://example.org/morning",
            "colour": "3366CC",
        },
        {
            "id": 2,
            "name": "Example Magazine",
            "description": " ",
            "url": "javascript:alert(1)",
            "colour": "red; background: url(https://example.org/x)",
        },
    ]
    world.programme(EPISODES, shows)
    world.run()
    found = document(world)["shows"]
    assert found["1"] == {
        "name": "Morning Show",
        "description": "News & music\nEvery day",
        "genre": "Talk",
        "url": "https://example.org/morning",
        "colour": "3366cc",
        "picture": None,
    }
    assert found["2"] == {
        "name": "Example Magazine",
        "description": None,
        "genre": None,
        "url": None,
        "colour": None,
        "picture": None,
    }


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("plain", "plain"),
        ("one<br>two<br/>three", "one\ntwo\nthree"),
        ("<b>bold</b> and <a href='https://example.org'>a link</a>", "bold and a link"),
        ("<script>alert(1)</script>", "alert(1)"),
        ("a &lt;b&gt; c &amp; d", "a <b> c & d"),
        ("  lines \r\n\r\n  kept  ", "lines\nkept"),
        ("", None),
        (" \n ", None),
        (None, None),
        (5, None),
    ],
)
def test_clean_text(value, expected):
    assert player.clean_text(value) == expected


def test_clean_text_has_a_limit():
    text = player.clean_text("word " * 1000)
    assert len(text) <= player.MAX_TEXT
    assert text.endswith("…")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://example.org/show?id=3", "https://example.org/show?id=3"),
        (" HTTP://example.org/ ", "HTTP://example.org/"),
        ("javascript:alert(1)", None),
        ("data:text/html,x", None),
        ("//example.org/x", None),
        ("example.org", None),
        ("https://example.org/a b", None),
        ('https://example.org/"x', None),
        ("https://example.org/" + "x" * 500, None),
        ("", None),
        (None, None),
    ],
)
def test_clean_url(value, expected):
    assert player.clean_url(value) == expected


# ---------------------------------------------------------------------------
# the player's own files
# ---------------------------------------------------------------------------


def test_player_is_installed_even_while_switched_off(world):
    world.run(enabled=False)
    public = world.cfg().public_dir
    assert sorted(entry.name for entry in public.iterdir()) == PLAYER_FILES
    for name in ("player.css", "player.js"):
        assert (public / name).read_bytes() == (player.WEB_DIR / name).read_bytes()
    assert (public / "theme.css").read_bytes() == player.EMPTY_THEME
    page = (public / "index.html").read_text(encoding="utf-8")
    assert player.VERSION_MARK not in page
    assert re.fullmatch(r"[0-9a-f]{12}", version_of(world))
    assert len(re.findall(r"\?v=", page)) == 3
    # the script for a page of another website is told the same
    embed = (public / "embed.js").read_text(encoding="utf-8")
    assert f'var VERSION = "{version_of(world)}";' in embed
    assert 'var LAYOUT = "schedule";' in embed and 'var SCHEME = "light";' in embed
    marks = (
        player.VERSION_MARK,
        player.LAYOUT_MARK,
        player.SCHEME_MARK,
        player.PLAY_ON_MARK,
        player.APP_MARK,
    )
    for mark in marks:
        assert mark not in embed and mark not in page
    # no app unless the configuration asks for one
    assert 'var APP = "";' in embed and 'data-app=""' in page
    assert "__APP_HEAD__" not in page and 'rel="manifest"' not in page


def test_player_files_are_left_alone_when_they_are_right(world):
    world.run()
    public = world.cfg().public_dir
    before = {name: (public / name).stat().st_mtime_ns for name in PLAYER_FILES}
    result = world.run(now=NOW + timedelta(minutes=1))
    assert result.swept == 0
    assert {name: (public / name).stat().st_mtime_ns for name in PLAYER_FILES} == before


def test_changed_player_file_is_put_right(world):
    world.run()
    script = world.cfg().public_dir / "player.js"
    script.write_text("// something else", encoding="utf-8")
    world.run(now=NOW + timedelta(minutes=1))
    assert script.read_bytes() == (player.WEB_DIR / "player.js").read_bytes()


def test_colours_of_the_station(world, tmp_path):
    theme = tmp_path / "station.css"
    theme.write_text(".rr { --rr-accent: #b3261e; }\n", encoding="utf-8")
    public = world.cfg().public_dir

    world.run(theme_css=theme)
    assert (public / "theme.css").read_bytes() == theme.read_bytes()
    first = version_of(world)

    # other colours: another version, so that a browser fetches them
    theme.write_text(".rr { --rr-accent: #00695c; }\n", encoding="utf-8")
    world.run(theme_css=theme)
    assert (public / "theme.css").read_bytes() == theme.read_bytes()
    second = version_of(world)
    assert second != first

    # the file cannot be read: said, and the colours that are there stay
    kept = theme.read_bytes()
    theme.unlink()
    result = world.run(theme_css=theme)
    assert not result.ok
    assert any("theme_css" in error for error in result.errors)
    assert (public / "theme.css").read_bytes() == kept
    assert version_of(world) == second

    world.run()
    assert (public / "theme.css").read_bytes() == player.EMPTY_THEME


def test_language_of_the_station(world):
    world.run(language="de")
    assert document(world)["language"] == "de"


def test_layout_and_colours_of_the_station_are_in_the_page(world):
    public = world.cfg().public_dir
    world.run()
    page = (public / "index.html").read_text(encoding="utf-8")
    assert 'data-layout="schedule" data-scheme="light"' in page
    first = version_of(world)

    world.run(layout="list", scheme="auto")
    page = (public / "index.html").read_text(encoding="utf-8")
    assert 'data-layout="list" data-scheme="auto"' in page
    assert player.LAYOUT_MARK not in page and player.SCHEME_MARK not in page
    embed = (public / "embed.js").read_text(encoding="utf-8")
    assert 'var LAYOUT = "list";' in embed and 'var SCHEME = "auto";' in embed


def test_how_long_the_player_goes_on_by_itself_is_in_the_page(world):
    public = world.cfg().public_dir
    world.run()
    assert 'data-play-on="4"' in (public / "index.html").read_text(encoding="utf-8")
    assert 'var PLAY_ON = "4";' in (public / "embed.js").read_text(encoding="utf-8")
    first = version_of(world)
    world.run(play_on_hours=0)
    assert 'data-play-on="0"' in (public / "index.html").read_text(encoding="utf-8")
    assert 'var PLAY_ON = "0";' in (public / "embed.js").read_text(encoding="utf-8")
    # a setting is no other player: the files of the player keep their mark
    assert version_of(world) == first
    # a page of another website hands it on to the player it makes
    assert 'root.setAttribute("data-play-on", PLAY_ON);' in web("embed.js")
    # the script and the style sheets are the same ones
    assert version_of(world) == first


def test_font_files_next_to_the_style_sheet_are_served(world, tmp_path):
    folder = tmp_path / "theme"
    folder.mkdir()
    theme = folder / "station.css"
    theme.write_text('.rr { --rr-font: "Station Sans"; }\n', encoding="utf-8")
    (folder / "StationSans-Regular.woff2").write_bytes(b"wOF2 regular")
    (folder / "StationSans-Bold.woff").write_bytes(b"wOFF bold")
    # not fonts, and so not for the public folder
    (folder / "notes.txt").write_text("do not serve", encoding="utf-8")
    (folder / "old.css").write_text(".rr {}", encoding="utf-8")
    public = world.cfg().public_dir

    result = world.run(theme_css=theme)
    assert result.ok
    assert sorted(entry.name for entry in public.iterdir() if entry.suffix != ".mp3") == sorted(
        PLAYER_FILES + ["StationSans-Bold.woff", "StationSans-Regular.woff2"]
    )
    assert (public / "StationSans-Regular.woff2").read_bytes() == b"wOF2 regular"

    # a file that is already right is left alone, a changed one is replaced
    before = (public / "StationSans-Bold.woff").stat().st_mtime_ns
    (folder / "StationSans-Regular.woff2").write_bytes(b"wOF2 other")
    world.run(theme_css=theme)
    assert (public / "StationSans-Bold.woff").stat().st_mtime_ns == before
    assert (public / "StationSans-Regular.woff2").read_bytes() == b"wOF2 other"

    # taken away next to the style sheet: gone from the public folder
    (folder / "StationSans-Bold.woff").unlink()
    world.run(theme_css=theme)
    assert not (public / "StationSans-Bold.woff").exists()
    assert (public / "StationSans-Regular.woff2").exists()

    # no style sheet of the station any more: no fonts either
    world.run()
    assert sorted(entry.name for entry in public.iterdir() if entry.suffix != ".mp3") == PLAYER_FILES


def test_font_file_that_must_not_be_served_is_reported(world, tmp_path, monkeypatch):
    folder = tmp_path / "theme"
    folder.mkdir()
    theme = folder / "station.css"
    theme.write_text(".rr {}\n", encoding="utf-8")
    (folder / "Good.woff2").write_bytes(b"wOF2")
    (folder / "two words.woff2").write_bytes(b"wOF2")
    (folder / "Huge.woff2").write_bytes(b"x" * 64)
    monkeypatch.setattr(player, "MAX_FONT_BYTES", 32)
    public = world.cfg().public_dir

    result = world.run(theme_css=theme)
    assert not result.ok
    assert any("two words.woff2" in error for error in result.errors)
    assert any("Huge.woff2" in error and "larger" in error for error in result.errors)
    assert [entry.name for entry in public.iterdir() if entry.suffix == ".woff2"] == ["Good.woff2"]


def test_fonts_stay_while_their_folder_cannot_be_read(world, tmp_path):
    folder = tmp_path / "theme"
    folder.mkdir()
    theme = folder / "station.css"
    theme.write_text(".rr {}\n", encoding="utf-8")
    (folder / "Good.woff2").write_bytes(b"wOF2")
    public = world.cfg().public_dir
    world.run(theme_css=theme)

    (folder / "Good.woff2").unlink()
    theme.unlink()
    folder.rmdir()
    result = world.run(theme_css=theme)
    assert not result.ok
    assert (public / "Good.woff2").exists()


# ---------------------------------------------------------------------------
# upcoming.json
# ---------------------------------------------------------------------------

APP = App(enabled=True)
#: planned for after 12:10: two episodes of show 1, one of show 2
AHEAD = {30: (1, at(14), at(15)), 31: (2, at(20), at(21)), 32: (1, at(23), at(24))}
FAR = at(24) + timedelta(days=30)


def plan(world, episodes=AHEAD, local_day: Optional[str] = "2026-06-05") -> None:
    """What the studio says is planned, as the receiver puts it into the state."""
    opened = world.store()
    opened.set_upcoming(episode_rows(episodes, local_day), FAR)
    opened.close()


def dates(world) -> Optional[dict]:
    path = world.cfg().public_dir / player.UPCOMING_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def planned_ids(world) -> list[int]:
    return [episode["id"] for episode in dates(world)["episodes"]]


def test_what_is_planned_is_told_by_the_page(world):
    plan(world)
    world.run()
    found = dates(world)
    assert found["format"] == player.FORMAT
    assert planned_ids(world) == [30, 31, 32]
    assert found["episodes"][0] == {
        "id": 30,
        "show": "1",
        "day": "2026-06-05",
        "starts": "2026-06-05T14:00:00.000Z",
        "ends": "2026-06-05T15:00:00.000Z",
        "offset": None,
        "description": None,
    }
    assert sorted(found["shows"]) == ["1", "2"]
    assert found["shows"]["2"]["name"] == "Example Magazine"
    # nothing of it can be played: no file is named, and nothing expires
    assert "sources" not in json.dumps(found) and "until" not in json.dumps(found)
    # the list of what is online says where the dates are
    assert document(world)["upcoming"] == player.UPCOMING_NAME


def test_without_dates_from_the_studio_nothing_is_told(world):
    world.run(app=APP)
    assert dates(world) is None
    assert "upcoming" not in document(world)
    # the studio says that nothing is planned: that is told
    plan(world, {})
    world.run(app=APP)
    assert dates(world)["episodes"] == []
    assert document(world)["upcoming"] == player.UPCOMING_NAME


def test_dates_are_told_with_the_app_and_without_it(world):
    plan(world)
    # the page shows the programme of the days ahead, whether it has favourites or not
    world.run()
    assert dates(world) is not None and document(world)["upcoming"] == player.UPCOMING_NAME
    world.run(app=APP)
    assert dates(world) is not None and document(world)["upcoming"] == player.UPCOMING_NAME
    # ... and the configuration may ask for no dates: the folder tells no more than the page
    world.run(app=APP, upcoming_days=0)
    assert dates(world) is None and "upcoming" not in document(world)
    world.run(upcoming_days=0)
    assert dates(world) is None and "upcoming" not in document(world)
    world.run()
    assert dates(world) is not None


def test_a_date_that_has_begun_is_none(world):
    plan(world)
    world.run(now=at(14), app=APP)
    assert planned_ids(world) == [31, 32]
    world.run(now=at(23, 30), app=APP)
    assert planned_ids(world) == []


def test_dates_reach_as_many_days_ahead_as_the_configuration_says(world):
    def on(day: int):
        return (1, at(14) + timedelta(days=day), at(15) + timedelta(days=day))

    plan(world, {40: on(0), 41: on(7), 42: on(8), 43: on(30), 44: on(31)}, local_day=None)
    # the rest of the day and thirty days after it, unless the configuration says otherwise
    world.run(app=APP)
    assert planned_ids(world) == [40, 41, 42, 43]
    world.run(app=APP, upcoming_days=7)
    assert planned_ids(world) == [40, 41]


def test_the_days_ahead_are_days_of_the_station(world):
    # 23:00 UTC is the next day at a station two hours ahead of UTC
    late = at(23) + timedelta(days=7)
    row = {
        "id": 50,
        "show_id": 1,
        "starts_utc": late.isoformat(),
        "ends_utc": (late + timedelta(hours=1)).isoformat(),
        "local_day": "2026-06-13",
        "utc_offset": 120,
    }
    opened = world.store()
    opened.set_upcoming([row], FAR)
    opened.close()
    world.run(app=APP, upcoming_days=7)
    assert planned_ids(world) == []
    world.run(app=APP, upcoming_days=8)
    (found,) = dates(world)["episodes"]
    assert (found["day"], found["offset"]) == ("2026-06-13", 120)


def test_excluded_show_has_no_dates(world):
    plan(world)
    world.run(app=APP, exclude_show_ids=frozenset({2}))
    assert planned_ids(world) == [30, 32]
    assert "Example Magazine" not in json.dumps(dates(world))
    world.run(app=APP, exclude_show_names=frozenset({"morning show"}))
    assert planned_ids(world) == [31]
    assert sorted(dates(world)["shows"]) == ["2"]


def test_shows_the_view_of_the_shows_leaves_out_are_marked_for_the_page(world):
    plan(world)
    world.run(app=APP)
    # a show like the others says nothing of it
    assert all("list" not in show for show in document(world)["shows"].values())
    assert all("list" not in show for show in dates(world)["shows"].values())
    out = Shows(search_only_ids=frozenset({1}), hidden_names=frozenset({"example magazine"}))
    world.run(app=APP, shows=out)
    found = document(world)
    assert (found["shows"]["1"]["list"], found["shows"]["2"]["list"]) == ("search", "none")
    # they are published as before: the days and the programme show them
    assert [episode["id"] for episode in found["episodes"]] == [10, 11]
    assert planned_ids(world) == [30, 31, 32]
    said = {number: show["list"] for number, show in dates(world)["shows"].items()}
    assert said == {"1": "search", "2": "none"}
    # the lists are empty again: nothing is left of it
    world.run(app=APP)
    assert "list" not in json.dumps(document(world)["shows"])
    assert "list" not in json.dumps(dates(world)["shows"])


def test_a_show_is_left_out_by_the_type_it_has_at_the_studio(world):
    typed = [
        dict(SHOWS[0], type=("live", "Live")),
        dict(SHOWS[1], type=("repeat", "Second Run")),
    ]
    world.programme(EPISODES, shows=typed)
    plan(world)
    # by the code of the type, or by its name; capitals make no other type
    out = Shows(hidden_types=frozenset({"second run"}), search_only_types=frozenset({"live"}))
    world.run(app=APP, shows=out)
    found = document(world)
    assert (found["shows"]["1"]["list"], found["shows"]["2"]["list"]) == ("search", "none")
    assert dates(world)["shows"]["2"]["list"] == "none"
    # the type itself is nothing the page is told
    assert "Second Run" not in json.dumps(found) and "repeat" not in json.dumps(found)
    # the studio names no type any more: the show is in the list again
    world.programme(EPISODES)
    world.run(app=APP, shows=out)
    assert "list" not in json.dumps(document(world)["shows"])


def test_dates_are_written_only_when_they_say_something_new(world):
    plan(world)
    world.run(app=APP)
    path = world.cfg().public_dir / player.UPCOMING_NAME
    written = path.stat().st_mtime_ns
    world.run(now=NOW + timedelta(minutes=5), app=APP)
    assert path.stat().st_mtime_ns == written
    assert document(world)["updated"] == "2026-06-05T12:10:00.000Z"


# the page and its script, as far as they can be read without a browser
# ---------------------------------------------------------------------------


def web(name: str) -> str:
    return (player.WEB_DIR / name).read_text(encoding="utf-8")


#: a text of the script between its quotation marks, and a text written as
#: pieces, one to a line
_PIECE = r'"(?:[^"\\]|\\.)*"'
_TEXT = re.compile(rf"^      (\w+):\s*((?:{_PIECE}(?:\s*\+\s*)?)+),?$", re.M)


def texts() -> dict[str, dict[str, str]]:
    """The texts of the player by language, read out of its script."""
    script = web("player.js")
    begin = script.index("var TEXT = {")
    block = script[begin : script.index("\n  };", begin)]
    found = {}
    for language in re.findall(r"^    (\w+): \{$", block, re.M):
        part = re.search(rf"^    {language}: \{{\n(.*?)^    \}}", block, re.S | re.M).group(1)
        found[language] = {
            key: "".join(piece[1:-1] for piece in re.findall(_PIECE, value))
            for key, value in _TEXT.findall(part)
        }
    return found


def test_player_speaks_the_languages_of_the_configuration():
    assert sorted(texts()) == sorted(LANGUAGES)


def test_every_text_is_there_in_every_language():
    found = texts()
    english = found["en"]
    assert len(english) > 25
    for language, entries in found.items():
        assert list(entries) == list(english), language
        for key, text in entries.items():
            assert text.strip(), (language, key)
            assert set(re.findall(r"\{(\w+)\}", text)) == set(
                re.findall(r"\{(\w+)\}", english[key])
            ), (language, key)


def test_every_text_the_script_asks_for_is_there():
    script = web("player.js")
    asked = set(re.findall(r"\btext\.(\w+)", script))
    assert asked
    assert asked <= set(texts()["en"])


def test_page_loads_nothing_from_elsewhere_and_runs_no_inline_code():
    page = web("index.html")
    assert "Content-Security-Policy" in page
    assert "default-src 'none'" in page
    # the manifest of the app comes from the folder of the player like everything else
    assert "manifest-src 'self'" in page
    # the policy forbids it, and so nothing of the kind may be in the page
    assert not re.search(r"<script(?![^>]*\bsrc=)", page)
    assert "<style" not in page
    assert not re.search(r"\sstyle=", page)
    assert not re.search(r"\son\w+=", page)
    assert not re.search(r"""(?:src|href)=["'](?:\w+:)?//""", page)
    for name in ("player.js", "player.css", "embed.js"):
        assert not re.search(r"https?://(?!www\.w3\.org/2000/svg)", web(name)), name


@pytest.mark.parametrize("name", ["player.js", "embed.js", "sw.js"])
def test_script_sets_text_never_markup_and_keeps_nothing(name):
    script = web(name)
    for word in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "new Function",
        "sessionStorage",
        "document.cookie",
        "indexedDB",
        "caches.",
        "sendBeacon",
        "importScripts",
    ):
        assert word not in script, word


def test_a_part_of_another_page_runs_nothing_in_the_background():
    """Messages are a matter of the page of the player; the script for a website knows none."""
    script = web("embed.js")
    for word in ("serviceWorker", "Notification", "PushManager", "sw.js", "data-push"):
        assert word not in script, word


def test_the_worker_shows_messages_and_does_nothing_else():
    worker = web("sw.js")
    # it answers no request of the page: the page comes from the network as ever
    for word in ("fetch", "XMLHttpRequest", "WebSocket", "localStorage", "sync", "skipWaiting("):
        assert (word in worker) is (word == "skipWaiting("), word
    listened = re.findall(r'self\.addEventListener\("(\w+)"', worker)
    assert listened == ["install", "activate", "push", "notificationclick"]
    # every message is shown, also one that cannot be read
    shown = part(worker, 'self.addEventListener("push"', '("notificationclick"')
    assert "said = null;" in shown
    assert "event.waitUntil(self.registration.showNotification(made.title, made.options));" in shown
    # a touched message leads into the folder of the player, never out of it
    assert "return asked.href.indexOf(scope) === 0 ? asked : new URL(scope);" in worker
    touched = worker[worker.index('self.addEventListener("notificationclick"') :]
    assert "target(event.notification.data && event.notification.data.url, scope);" in touched
    assert "return self.clients.openWindow(to.href);" in touched
    assert 'client.postMessage({ rastarewind: "go", hash: to.hash });' in touched
    # the words of the page, in its two languages
    for language in LANGUAGES:
        assert f"    {language}: {{" in worker


def test_the_page_has_a_worker_only_where_a_listener_asks_for_messages():
    script = web("player.js")
    # only on the page of the player, and only where the station sends messages
    assert 'var pushKey = kept ? pushKeyOf(root.getAttribute("data-push")) : "";' in script
    assert 'return /^[A-Za-z0-9_-]{87}$/.test(asked) ? asked : "";' in script
    # the browser asks in one place, and that is reached from the switch alone
    assert script.count("requestPermission") == 1
    assert script.count("askToTell()") == 2
    switch = part(script, "function switchTell() {", "\n    /**\n     * What this browser has")
    assert "askToTell()" in switch
    assert script.count("switchTell") == 4
    assert 'bell.addEventListener("click", switchTell);' in script
    # ... and from the question after a star, in the touch that answers it
    yes = part(script, 'askYes.addEventListener("click"', 'askNo.addEventListener("click"')
    assert "switchTell();" in yes
    # ... and from the bell among the buttons of the stage, which only switches on
    touched = part(script, 'ring.addEventListener("click", function () {', "\n    });\n")
    assert "if (state.told) {\n        return;" in touched
    assert "if (canTell) {\n        switchTell();" in touched
    # the worker is registered in one place, for the folder of the player
    assert script.count(".register(") == 1
    assert '.register(new URL("sw.js", folder).href, { scope: folder })' in script
    assert script.count("pushManager.subscribe(") == 1
    asked = part(script, "function addressHere() {", "\n    /** Nothing of the messages stays")
    assert "userVisibleOnly: true," in asked
    assert "applicationServerKey: keyBytes(pushKey)" in asked
    # switched off: the address, the word to the service, and the worker go
    off = part(switch, "if (state.told) {", "askToTell()")
    for step in (".unsubscribe()", 'tellService("unsubscribe", gone)', ".then(workerAway)"):
        assert step in off, step
    # a station that sends no more: what a browser has from before goes
    before = part(script, "function lookForWorker() {", "\n    function nameFavourites(")
    assert "if (!pushKey) {\n            return registration.unregister();" in before
    assert "if (alone && canTell) {\n      lookForWorker();" in script


def test_the_service_is_told_the_marked_names_and_nothing_of_what_was_heard():
    script = web("player.js")
    said = part(script, "function deviceText(told, names, language) {", "\n  }\n")
    for key in ("endpoint: said.endpoint,", "names: names,", "lang: language"):
        assert key in said, key
    assert "keys: { p256dh: (said.keys || {}).p256dh, auth: (said.keys || {}).auth }," in said
    # the address, the two keys, the names, the language: that is all
    assert part(said, "JSON.stringify({", "});").count(":") == 6
    # sent to the folder of the player, and to no other place
    sent = part(script, "function tellService(action, body, last) {", "function tellMarks(")
    assert '.fetch(folder + "push/" + action, {' in sent
    assert 'credentials: "omit",' in sent
    assert script.count('"push/"') == 1
    for call in (
        "deviceText(state.told, state.favourites.names, state.language)",
        "deviceText(told, state.favourites.names, state.language)",
    ):
        assert call in script, call
    assert script.count("deviceText(") == 3
    # when the marks change, once the listener is done
    kept = part(script, "function keepFavourites() {", "\n    /** One word to the service")
    assert "marksChanged();" in kept
    assert "state.tellTimer = window.setTimeout(tellMarks, TELL_AFTER_MS);" in script


def test_the_switch_for_the_messages_is_among_the_favourites():
    script = web("player.js")
    drawn = part(script, "function renderTell() {", "\n    /** The two views of the favourites")
    assert "var shown = !!pushKey && inFavourites();" in drawn
    assert 'return state.view === "favourites";' in part(script, "function inFavourites() {", "}")
    assert 'bell.setAttribute("aria-pressed", state.told ? "true" : "false");' in drawn
    assert "bell.disabled = !canTell || state.tellBusy;" in drawn
    assert "bell.hidden = !shown;" in drawn
    # an iPhone shows messages of a page only where the page is an app
    assert 'var byApp = !canTell && handheld === "ios" && !installed();' in drawn
    assert 'says = byApp ? "tell_ios" : "tell_cannot";' in drawn
    # below the row of the views, above what the favourites list
    assert (
        "above = (stage ? [hint] : [appBar, hint]).concat([nav, tabs, tellBar, find, showHead]);"
        in script
    )
    for language in LANGUAGES:
        texts = part(script, f"    {language}: {{", "\n    }")
        for key in (
            "tell",
            "tell_off",
            "tell_on",
            "tell_blocked",
            "tell_failed",
            "tell_ios",
            "tell_cannot",
        ):
            assert f"\n      {key}:" in texts, (language, key)
    # While the device is not told, the switch says what a touch does and is
    # the one button of the favourites that is to be seen; once it is told,
    # it is a small button with a full bell.
    assert "bellLabel.textContent = state.told ? text.tell : text.tell_start;" in drawn
    sheet = web("player.css")
    off = '.rr .rr-bell[aria-pressed="false"]:not(:disabled)'
    loud = block(sheet, f"{off},\n{off}:hover")
    for line in (
        "min-height: var(--rr-button-size);",
        "background: var(--rr-accent);",
        "color: var(--rr-on-accent);",
        "font-weight: var(--rr-weight-strong);",
    ):
        assert line in loud, line
    assert "fill: currentColor;" in block(sheet, '.rr .rr-bell[aria-pressed="true"] svg')
    assert '.rr .rr-bell[aria-pressed="true"] {' not in sheet


def test_the_stage_has_the_bell_among_its_buttons_while_the_device_is_not_told():
    sheet, script = web("player.css"), web("player.js")
    # a sign alone, before the way to the app
    made = 'var ring = element("button", "rr-button rr-ring");'
    built = part(script, made, "var offer = element(")
    assert 'ring.appendChild(icon("bell"));' in built and "ring.hidden = true;" in built
    assert 'element("span"' not in built
    assert "ofApp = stage ? [ring, install] : [install];" in script
    drawn = part(script, "function renderTell() {", "\n    /** The two views of the favourites")
    # where the station sends messages and this device gets none - and where
    # the browser can do something about that
    assert (
        "var offered = stage && !!pushKey && state.tellLooked && !state.told && (canTell || byApp);"
        in drawn
    )
    assert "ring.hidden = !offered;" in drawn
    assert "ring.disabled = state.tellBusy;" in drawn
    # a sign alone says nothing to a screen reader: the words are there for it
    assert 'ring.setAttribute("aria-label", text.tell_start);' in drawn
    assert "ring.title = text.tell_start;" in drawn
    found = texts()
    assert found["en"]["tell_start"] == "Switch notifications on"
    assert found["de"]["tell_start"] == "Benachrichtigungen einschalten"
    # not before the browser has said whether this device is told: a bell
    # that is there for a moment and goes again would be touched by mistake
    assert "tellLooked: !canTell," in script
    looked = part(script, "function lookForWorker() {", "\n    function nameFavourites(")
    assert "state.tellLooked = true;\n          renderTell();" in looked
    # what came of the touch is said below the stage, away from the favourites too
    assert "tellBar.hidden = !shown && !says;" in drawn
    assert "if (pushKey && state.tellSays) {\n        says = state.tellSays;" in drawn
    assert 'done("tell_on");' in script
    # ... with the way to a favourite where none is marked
    assert 'var none = says === "tell_on" && !shown && !hasFavourites();' in drawn
    assert '(none ? " " + text.favourites_none : "")' in drawn
    # ... and there it goes again after a while
    said = part(script, "function sayTell(says) {", "\n    /** The switch: have this device told")
    assert "if (says && !inFavourites()) {" in said
    assert "}, TELL_SAID_MS);" in said
    assert "var TELL_SAID_MS = 20000;" in script
    # an iPhone that has the page in its browser is told how it comes by messages
    touched = part(script, 'ring.addEventListener("click", function () {', "\n    });\n")
    assert 'sayTell("tell_ios");' in touched
    # drawn as a line, larger than in the button with its name
    stage = '.rr[data-layout="stage"] '
    assert ".rr .rr-bell svg,\n.rr .rr-ring svg {" in sheet
    assert "width: 1.3em;" in block(sheet, stage + ".rr-ring svg")
    # With the sleep timer up to six buttons stand in the row of a phone:
    # they take less room at their sides, and on the narrowest phones they
    # stand closer and are a little narrower.  The favourites are a word in
    # the row of the views.
    row = stage + ".rr-controls"
    tight = "padding: 0 calc(var(--rr-space) * 0.75);"
    assert f"{row} .rr-button:not(.rr-get) {{\n  {tight}\n}}" in narrow_rules(sheet)
    narrowest = part(sheet, "@container rr (max-width: 350px) {\n", "\n}\n")
    assert row + " {\n    gap: calc(var(--rr-space) * 0.5);" in narrowest
    assert row + " .rr-button {\n    min-width: calc(var(--rr-button-size) * 0.9);" in narrowest
    assert row + " .rr-get {\n    width: calc(var(--rr-button-size) * 0.9);" in narrowest


def test_an_episode_that_is_over_on_air_says_that_its_rest_follows():
    script = web("player.js")
    said = part(script, "function noteOf(episode, source) {", "\n    function renderAbout(")
    assert "var word = isOver(episode, Date.now()) ? text.rest_soon : text.on_air;" in said
    found = texts()
    for language in LANGUAGES:
        assert "{time}" in found[language]["on_air"], language
        assert "{time}" in found[language]["rest_soon"], language
    assert found["en"]["on_air"].startswith("On air")
    assert "air" not in found["en"]["rest_soon"]
    assert found["de"]["on_air"].startswith("Läuft noch")
    assert "Läuft" not in found["de"]["rest_soon"]
    # the end by the schedule decides; one that cannot be read has not passed
    over = part(script, "function isOver(episode, nowMs) {", "\n  }\n")
    assert "var ends = Date.parse(episode && episode.ends);" in over
    assert "return isFinite(ends) && nowMs >= ends;" in over
    # the list says the other word at that moment, whatever the programme does
    assert "watch();\n      turn();\n      sleepDue();" in script
    turned = part(script, "function turn() {", "\n    function clockAt(")
    assert "if (!state.turnsAt || moment < state.turnsAt) {\n        return;" in turned
    assert "state.turnsAt = short.next;" in turned
    assert "if (short.over !== state.over) {" in turned and "renderList();" in turned
    # ... also when the programme was read again in the moment between
    applied = part(script, "function apply(document_) {", "\n    function refresh() {")
    assert "var short = unfinished(moment);" in applied
    assert "var same = drawn === state.drawn && short.over === state.over;" in applied
    assert "state.over = short.over;" in applied
    # only episodes that can be played and are not online to their end count
    counted = part(script, "function unfinished(moment) {", "\n    /**\n     * The time on air")
    assert "if (!source || isWhole(episode, source)) {\n          return;" in counted
    # a listener who waits at the end of what is there hears the same
    assert (
        "setStatus(isOver(episode, Date.now()) ? state.text.rest_later : state.text.more_later);"
        in script
    )
    assert "setStatus(state.text.rest_later);" in turned


def test_the_page_lets_its_worker_run_and_says_where_the_key_goes():
    page = web("index.html")
    assert "worker-src 'self';" in page
    assert 'data-app="__APP__" data-push="__PUSH__">' in page
    assert player.PUSH_MARK == "__PUSH__"
    assert player.PUSH_MARK not in web("embed.js")


def test_the_browser_keeps_the_favourites_on_the_device():
    """And only on the page of the player itself, where the station offers its app."""
    assert "localStorage" not in web("embed.js")
    script = web("player.js")
    # asked for in one place: not as a part of another page, and not without an app
    assert script.count("localStorage") == 1
    assert "var alone = !inPage && !embedded;" in script
    asked = script[script.index("var kept = null;") : script.index("kept = window.localStorage;")]
    assert "if (alone && appUrl) {" in asked
    # one entry, named after the folder of the player
    assert script.count("keptAs =") == 1
    assert '"rastarewind:" + new URL(".", programmeUrl).pathname + ":favourites"' in script
    # written in one place: the names of the marked shows.  The other thing
    # the browser keeps is where the listener stopped, which has its own test.
    assert script.count(".setItem(") == 2
    assert "kept.setItem(keptAs, favouritesText(state.favourites, state.carrying));" in script
    written = "JSON.stringify({ v: 1, shows: shows, names: marked.names, old: marked.shows });"
    assert written in script
    # read when the page opens, and when another window of the browser has written
    assert script.count(".getItem(") == 3
    assert script.count("kept.getItem(keptAs)") == 2
    assert script.count('addEventListener("storage"') == 1
    # the star and the list of the favourites are there only where something is kept
    assert "views.favourites.hidden = !kept;" in script
    assert "showStar.hidden = !kept;" in script
    about = script[script.index("function renderAbout(") :]
    about = about[: about.index("\n    function ", 10)]
    assert "if (kept && canMark(episode.show)) {" in about
    assert "toggleFavourite(episode.show);" in about


def test_a_show_is_a_favourite_by_its_name():
    """A studio may keep one programme as several shows: a mark is for all of them."""
    script = web("player.js")
    # compared as a listener reads it: capitals and spaces make no other show
    assert 'return said.replace(/\\s+/g, " ").trim().toLowerCase();' in script
    # which shows carry a mark is said from the names: with every programme, and at a star
    named = part(script, "function nameFavourites(", "\n    }\n")
    assert "state.carrying = markedShows(named, state.programme && state.programme.shows);" in named
    assert "nameFavourites(document_.shows);" in part(script, "function apply(", "makeClock(")
    assert "nameFavourites(planned.shows);" in part(script, "function loadUpcoming(", ".catch(")
    carried = "return state.carrying.indexOf(id) >= 0 || state.favourites.shows.indexOf(id) >= 0;"
    assert carried in script
    # a mark that a player from before kept by number is kept by name, once the show is named
    assert "var named = favouritesNamed(state.favourites, shows);" in named
    assert "if (learnt && kept) {" in named and "keepFavourites();" in named
    # the star of one show marks all that are called the same, in what is planned too ...
    pressed = part(script, "function toggleFavourite(", "\n    }\n")
    assert "var planned = (state.upcoming && state.upcoming.shows) || {};" in pressed
    assert "markedShows(called, state.programme.shows).concat(" in pressed
    assert "markedShows(called, planned)" in pressed
    assert "favouritesWith(state.favourites, id, name, same);" in pressed
    # ... and every row of the list shows it, not those of the one show alone
    assert ": isFavourite(number);" in pressed
    assert 'item.setAttribute("data-favourite", on ? "true" : "false");' in pressed
    assert "String(id)" not in pressed
    # a player from before reads numbers: it finds the shows that carry a mark
    text = part(script, "function favouritesText(", "\n  }\n")
    assert "(carrying || []).forEach(" in text and "shows.push(id);" in text
    # another window of the browser has written: read, and named, the same way
    heard = part(script, 'addEventListener("storage"', "renderList();")
    assert "state.favourites = favouritesFrom(event.newValue);" in heard
    assert "nameFavourites(state.programme && state.programme.shows);" in heard


def test_the_dates_of_the_favourites_stand_in_a_view_of_their_own():
    script = web("player.js")
    # two buttons, there while the list shows the favourites and the station tells dates
    assert 'var tabs = element("div", "rr-tabs");' in script
    assert "tabs.hidden = !(inFavourites() && tells());" in script
    # ... which is said for the favourites only by a page that keeps them
    assert "return !!upcomingName(state.programme);" in part(script, "function plans() {", "}")
    assert "return !!kept && plans();" in part(script, "function tells() {", "}")
    assert 'return inFavourites() && state.tab === "upcoming" && tells();' in script
    # the favourites begin with what can be listened to; the dates are a step on
    assert 'state.tab = "online";' in part(script, "function chooseView(view) {", "\n    }\n")
    # a date is no button: nothing of it can be played, and it says when to come back
    drawn = part(script, "function drawAhead(", "\n    }\n")
    assert "fresh.appendChild(dayHead(episode.day));" in drawn
    row = part(script, "function aheadItem(", "\n    }\n")
    assert 'element("div", "rr-episode rr-ahead")' in row
    for word in ("select(", "rr-go"):
        assert word not in drawn + row, word
    # the one thing to press in it is the star of its show, where a row has one
    assert row.count('element("button"') == 1 and row.count("addEventListener") == 1
    assert "button" not in drawn and "addEventListener" not in drawn
    assert "return state.text.tomorrow;" in script
    # one that has passed is none, whatever the file says: it can be hours old
    assert "return upcomingOf(state.upcoming, state.favourites, Date.now());" in script
    assert "Date.parse(episode.starts) > nowMs" in part(script, "function plannedOf(", "\n  }\n")
    marked = part(script, "function upcomingOf(", "\n  }\n")
    assert "var ahead = plannedOf(planned, nowMs);" in marked
    found = texts()
    assert (found["de"]["tab_online"], found["de"]["tab_upcoming"]) == ("Nachhören", "Demnächst")
    assert (found["en"]["tab_online"], found["en"]["tab_upcoming"]) == ("Online", "Coming up")
    sheet = web("player.css")
    assert ".rr-tabs {" in sheet and '.rr .rr-tab[aria-pressed="true"] {' in sheet
    # nothing to press: no hand, no ground under a pointer
    assert "cursor: default;" in block(sheet, ".rr .rr-ahead,\n.rr .rr-ahead:hover")


def test_a_date_in_the_programme_has_the_star_of_its_show():
    sheet, script = web("player.css"), web("player.js")
    # in the programme of a day, on a page that keeps favourites - not among
    # the dates of the favourites, and never in a page of another website
    drawn = part(script, "function drawAhead(", "\n    }\n")
    assert "var byDay = showsPlan();" in drawn
    assert "var item = aheadItem(episode, shows, starred, !!kept && byDay);" in drawn
    row = part(script, "function aheadItem(", "\n    }\n")
    assert 'var mark = element("button", "rr-fav rr-rowstar");' in row
    assert "wearStar(mark, episode.show, starred);" in row
    assert "toggleFavourite(episode.show);" in row
    # a show nothing is online of is named by what is planned
    pressed = part(script, "function toggleFavourite(", "\n    }\n")
    assert "var name = (state.programme.shows[id] || planned[id] || {}).name;" in pressed
    # ... and the rows of dates go by the shows of what is planned
    assert (
        "var ahead = markedShows(state.favourites, planned).concat(state.favourites.shows);"
        in pressed
    )
    assert 'item.getAttribute("data-ahead") === "true"' in pressed
    assert "wearStar(star, number, on);" in pressed
    # a list that is made anew leaves the keyboard on its star
    assert 'mark.setAttribute("data-star", String(episode.id));' in row
    assert 'focused.getAttribute("data-star")' in script
    assert "again = drawAhead(fresh, heldStar);" in script
    # the star says it: no second one after the name
    assert 'item.setAttribute("data-starred", "true");' in row
    assert "content: none;" in block(sheet, '.rr-item[data-starred="true"] .rr-name::after')
    # where each layout has room for it
    assert "grid-column: 5;" in block(sheet, '.rr[data-layout="schedule"] .rr-rowstar')
    stage = '.rr[data-layout="stage"] .rr-rowstar'
    assert "grid-row: 1 / 3;" in block(sheet, f"{stage},\n{stage}:hover")


def test_the_list_of_one_show_says_when_it_is_on_air_next():
    sheet, script = web("player.css"), web("player.js")
    # an opened show, or the one a page of another website asks for alone
    one = part(script, "function oneShow() {", "\n    }\n")
    assert 'if (state.view !== "shows") {' in one and "return entry ? entry.key : only;" in one
    assert "return plans() && !!oneShow();" in part(script, "function showsNext() {", "}")
    assert "nextOf(state.upcoming, oneShow(), Date.now(), !!only)" in script
    # below the episodes: a heading, and a row that is no button
    drawn = part(script, "function renderList() {", "* The row the listener has chosen")
    assert drawn.index("shown.forEach(") < drawn.index("fresh.appendChild(nextHead(next.day));")
    assert "aheadItem(next, planned, marks.indexOf(Number(next.show)) >= 0, false)" in drawn
    head = part(script, "function nextHead(day) {", "\n    }\n")
    assert "var head = dayHead(day);" in head and "state.text.next_date" in head
    # drawn anew when the dates arrive, and when that date has passed
    assert "state.drawnNext = next ? String(next.id) : \"\";" in drawn
    assert "if (dates || nextKey() !== state.drawnNext) {" in script
    again = part(script, "function apply(", "// drawn again only when there is something new")
    assert "if (nextKey() !== state.drawnNext) {\n          state.drawn = \"\";" in again
    # the soonest of the shows of that name; a passed date is none
    soon = part(script, "function nextOf(planned, key, nowMs, all) {", "\n  }\n")
    assert "plannedOf(planned, nowMs)" in soon
    assert "return (open.length ? open[0] : all ? same[0] : null) || null;" in soon
    found = texts()
    assert (found["en"]["next_date"], found["de"]["next_date"]) == ("Next date", "Nächster Termin")
    assert "border-top:" in block(sheet, ".rr .rr-nexthead")


def test_a_show_kept_out_of_the_shows_is_no_favourite_and_has_no_star():
    script = web("player.js")
    # no favourite, whatever is marked: by name ...
    marked = part(script, "function markedShows(", "\n  }\n")
    assert 'listingOf(shows[id]) !== "none" &&' in marked
    # ... or by a number from before, among the dates
    ahead = part(script, "function upcomingOf(", "\n  }\n")
    assert 'listingOf(named[episode.show]) !== "none"' in ahead
    # so the lists of the favourites go without it: they ask what is marked
    assert "state.carrying = markedShows(state.favourites, state.programme.shows);" in script
    listed = part(script, "function favouriteEpisodes(", "\n    }\n")
    assert "isFavourite(episode.show)" in listed
    # and it has no star: not in what opens of an episode, not at a date
    may = part(script, "function canMark(", "\n    }\n")
    assert "(state.programme && state.programme.shows[id]) || planned[id]" in may
    assert 'return listingOf(entry) !== "none";' in may
    about = script[script.index("function renderAbout(") :]
    assert "if (kept && canMark(episode.show)) {" in about[: about.index("\n    function ", 10)]
    drawn = part(script, "function aheadItem(", "\n    }\n")
    assert 'var may = listingOf(show) !== "none";' in drawn
    assert "starred = starred && may;" in drawn and "if (star && may) {" in drawn
    pressed = part(script, "function toggleFavourite(", "\n    }\n")
    assert "if (!canMark(id)) {\n        return;" in pressed


def test_a_show_can_be_kept_out_of_the_list_of_the_shows_or_out_of_their_search():
    script = web("player.js")
    said = part(script, "function listingOf(show) {", "\n  }\n")
    assert 'return said === "search" || said === "none" ? said : "";' in said
    # one row for a name: the shows that are kept out are none of it ...
    named = part(script, "function showsNamed(shows, episodes, language) {", "\n  }\n")
    assert 'return listingOf(shows[id]) !== "none";' in named
    assert "var numbers = (open.length ? open : every).sort(" in named
    # ... and the row says where it stands
    assert 'list: !open.length ? "none" : listed ? "" : "search"' in named
    # nothing typed: what stands in the list; a word finds what is there for the search
    found = part(script, "function showsFound(named, typed) {", "\n  }\n")
    assert 'if (show.list === "none" || (show.list === "search" && !words.length)) {' in found
    # no way leads to a show that is kept out - but a page that asks for it alone
    opened = part(script, "function openedShow() {", "\n    }\n")
    assert 'if (entry.key === state.show && (entry.list !== "none" || only)) {' in opened
    assert 'return entry.key === linkedShow && entry.list !== "none";' in script
    # the days and the programme show such a show; besides the shows it is
    # asked for the favourites alone - what is marked, their dates, the stars
    assert script.count("listingOf(") == 8
    assert script.count(".list ") == 4


def test_who_marks_a_show_is_asked_whether_this_device_shall_be_told():
    sheet, script = web("player.css"), web("player.js")
    # a sheet like the one of the app, where the station sends messages
    assert 'var ask = element("dialog", "rr-offer rr-ask");' in script
    assert "if (pushKey) {\n      root.appendChild(ask);" in script
    assert script.count("appendChild(ask)") == 1
    asked = part(script, "function askTell(name) {", "\n    }\n")
    # only where the device can be told, is not yet, and the browser was not told no
    for guard in (
        "!pushKey ||",
        "!canTell ||",
        "!state.tellLooked ||",
        "state.told ||",
        'window.Notification.permission === "denied" ||',
        'offer.hasAttribute("open")',
    ):
        assert guard in asked, guard
    assert asked.index("ask.showModal();") < asked.index('ask.setAttribute("open", "");')
    assert "fill(text.tell_ask_show, { show: said })" in asked
    # at a mark, not when a mark is taken away - and at every mark
    pressed = part(script, "function toggleFavourite(", "\n    }\n")
    assert "var had = markedShows(state.favourites, one).length > 0;" in pressed
    assert (
        "if (!had && markedShows(state.favourites, one).length > 0) {\n        askTell(name);"
        in pressed
    )
    assert script.count("askTell(") == 2
    # a touch that was on its way when the sheet appeared is no answer
    yes = part(script, 'askYes.addEventListener("click"', 'askNo.addEventListener("click"')
    assert yes.index("if (!isAnswer(state.askedAt, Date.now())) {") < yes.index("switchTell();")
    # the sheet stays and says what came of the yes
    assert "state.asking = true;" in yes and "closeAsk();\n        return;" in yes
    switch = part(script, "function switchTell() {", "state.tellBusy = true;")
    assert "answerAsk(says);" in switch
    answered = part(script, "function answerAsk(says) {", "\n    }\n")
    assert 'askText.textContent = says === "tell_on" ? text.tell_done : text.tell;' in answered
    assert "askWay.textContent = text[says];" in answered
    assert "if (!says || !ask.hasAttribute(\"open\")) {\n        closeAsk();" in answered
    found = texts()
    assert found["de"]["tell_ask"] == "Keine Episode mehr verpassen"
    assert "{show}" in found["de"]["tell_ask_show"] and "{show}" in found["en"]["tell_ask_show"]
    assert found["en"]["tell_done"] == "Notifications are on"
    # a bell where the other sheet has the symbol of the app
    assert "background: var(--rr-accent);" in block(sheet, ".rr-ask-sign")


def test_a_bell_that_waits_for_a_touch_is_to_be_seen():
    sheet = web("player.css")
    stage = '.rr[data-layout="stage"] .rr-ring'
    worn = block(sheet, f"{stage},\n{stage}:hover")
    assert "background: var(--rr-accent);" in worn and "color: var(--rr-on-accent);" in worn
    # a dot at its corner, in a colour of its own
    assert "background: var(--rr-alert);" in block(sheet, f"{stage}::after")
    assert len(re.findall(r"--rr-alert: #[0-9a-f]{6};", sheet)) == 2
    assert len(re.findall(r"--rr-alert: #[0-9a-f]{6};", template())) == 2
    # it rings a few times when it appears - not for a listener who wants no movement
    assert "animation: rr-ring 4s ease-in-out 0.8s 3;" in sheet
    assert "@keyframes rr-ring {" in sheet
    calm = part(sheet, "@keyframes rr-ring {", "/* a date that lies ahead")
    assert "@media (prefers-reduced-motion: reduce) {" in calm and "animation: none;" in calm


def test_the_dates_are_fetched_only_by_a_listener_who_looks_at_them():
    script = web("player.js")
    # asked for in seven places, and in each only while the list shows dates:
    # when the listener chooses those of the favourites or the programme of
    # the days ahead, and when the programme was asked for again - and the
    # same three times, and at a link to a show, while the list is of one
    # show and says when that show is on air next
    assert script.count("loadUpcoming();") == 7
    guarded = r"if \(shows(?:Ahead|Dates|Next)\(\)\) \{\n(?:\s*//.*\n)*\s*loadUpcoming\(\);"
    assert len(re.findall(guarded, script)) == 7
    assert "return plans() && !!oneShow();" in part(script, "function showsNext() {", "}")
    assert "return showsAhead() || showsPlan();" in part(script, "function showsDates() {", "}")
    # the file beside the programme, by the plain name the programme gives
    load = part(script, "function loadUpcoming(", "\n    }\n")
    assert "var name = upcomingName(state.programme);" in load
    assert 'new URL(name, programmeUrl).href + "?_=" + Date.now()' in load
    assert '{ cache: "no-store", credentials: "omit" }' in load
    assert "/^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$/.test(name)" in script
    # not again within minutes
    assert "Date.now() - state.upcomingAsked < UPCOMING_MS" in load
    # the script that puts the player into another page knows nothing of it
    assert "upcoming" not in web("embed.js")


def test_one_row_of_buttons_leads_through_what_there_is():
    """The days, the shows by their names, the favourites, what is planned."""
    sheet, script = web("player.css"), web("player.js")
    assert listed("VIEWS") == ["days", "shows", "favourites", "programme"]
    # the page opens with the days, as ever
    assert 'view: only ? "shows" : VIEWS[0],' in script
    # a group of buttons; the one whose view is shown says so
    built = part(script, 'var nav = element("div", "rr-nav");', "var find = element(")
    assert 'nav.setAttribute("role", "group");' in built
    assert 'views[name] = element("button", "rr-view");' in built
    drawn = part(script, "function renderNav() {", "\n    }\n")
    assert 'nav.setAttribute("aria-label", text.views);' in drawn
    pressed = 'views[name].setAttribute("aria-pressed", name === state.view ? "true" : "false");'
    assert pressed in drawn
    # there once there is something to go through - in every layout, and
    # as a part of another page too
    assert "var there = state.loaded && (state.days.length > 0 || plans());" in drawn
    assert "nav.hidden = !there || !!only;" in drawn
    assert "var above = [nav, find, showHead];" in script
    placed = part(script, "var above = [nav, find, showHead];", "order.forEach(")
    assert "above.forEach(function (part) {" in placed
    assert "order.splice(order.indexOf(days), 0, part);" in placed
    # the favourites only where the browser keeps them; what is planned only
    # where the station tells it
    assert "views.favourites.hidden = !kept;" in built
    assert "views.programme.hidden = !plans();" in drawn
    # the button of the view that is shown leads back to its beginning
    chosen = part(script, "function chooseView(view) {", "\n    }\n")
    again = part(chosen, "if (view === state.view) {", "return;")
    assert "if (openedShow()) {\n          closeShow();" in again
    assert "renderView();" in chosen
    # a day is there to choose only where the list goes by days
    days = part(script, "function renderDays() {", "renderWeekArrows();")
    assert 'var byDays = state.view === "days" || ahead;' in days
    assert "days.hidden = all.length < 1 || !byDays;" in days
    # a screen reader is told what the list holds
    told = part(script, "function renderChrome() {", "\n    }\n")
    assert 'entry ? entry.name : named[state.view] || text.episodes' in told
    found = texts()
    keys = ("view_days", "view_shows", "favourites", "view_programme")
    assert [found["de"][key] for key in keys] == ["Tage", "Sendungen", "Favoriten", "Programm"]
    assert [found["en"][key] for key in keys] == ["Days", "Shows", "Favourites", "Programme"]
    # the view that is shown wears a line; every word is as wide chosen as not
    shown = block(sheet, '.rr .rr-view[aria-pressed="true"]')
    assert "border-bottom-color: var(--rr-mark);" in shown
    assert "font-weight: var(--rr-weight-strong);" in block(sheet, ".rr .rr-view")
    assert "min-height: var(--rr-button-size);" in block(sheet, ".rr .rr-view")
    # four words in the width of a phone - smaller on the narrowest, said
    # twice, like every rule for a narrow player
    small = narrow_rules(sheet)
    assert "flex: 1 1 auto;" in block(small, ".rr .rr-view")
    by_player = part(sheet, "@container rr (max-width: 350px) {\n", "\n}\n").split("\n", 1)[1]
    by_window = part(sheet, "  @media (max-width: 350px) {\n", "\n  }\n").split("\n", 1)[1]
    assert textwrap.dedent(by_window) == textwrap.dedent(by_player)
    assert "font-size: 0.8125em;" in block(textwrap.dedent(by_player) + "\n", ".rr .rr-view")
    # nothing of it in the script for another website: the player brings it
    assert "rr-view" not in web("embed.js") and "rr-nav" not in web("embed.js")


def test_the_shows_stand_by_their_names_with_a_field_to_find_one():
    """One row for every name: a studio may keep one programme as several shows."""
    sheet, script = web("player.css"), web("player.js")
    # of what is online, and of nothing else: every row leads to something to listen to
    assert "return showsNamed(shows, onlineEpisodes(), state.language);" in script
    named = part(script, "function showsNamed(shows, episodes, language) {", "\n  }\n")
    assert "var key = nameKey(shows && shows[id] && shows[id].name);" in named
    assert "new Intl.Collator(language || undefined, {" in named
    assert '{ sensitivity: "base", numeric: true }' in named
    # found by every word that was typed, with or without the marks on its letters
    assert 'key.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "")' in script
    looked = part(script, "function showsFound(named, typed) {", "\n  }\n")
    assert 'var words = searchKey(typed).split(" ").filter(Boolean);' in looked
    assert "return words.every(function (word) {" in looked
    # the field: what is typed stays in the page - no address, no storage, no request
    field = part(script, 'var search = element("input", "rr-search");', "var showHead = element(")
    assert 'search.type = "search";' in field and 'search.autocomplete = "off";' in field
    typed = part(script, "function lookFor(typed) {", "\n    }\n")
    assert [line.strip() for line in typed.splitlines()[1:]] == [
        "state.query = typed;",
        "renderMessage();",
        "renderList();",
    ]
    assert script.count("state.query") == 2 and script.count("search.value") == 3
    # the key that puts things away empties the field first
    assert 'if (event.key === "Escape" && search.value) {' in script
    # a phone draws the page nearer to a field with smaller letters
    assert "font-size: max(1em, 16px);" in block(sheet, ".rr .rr-search")
    # a row is a button that opens the show; its picture comes when it is in sight
    drawn = part(script, "function drawShows(fresh, held) {", "\n    }\n")
    assert 'var row = element("button", "rr-showrow");' in drawn
    assert 'image.loading = "lazy";' in drawn
    assert "var left = picturesOf({ picture: saidOf(entry, \"picture\") }, station);" in drawn
    assert "openShow(entry.key);" in drawn
    assert 'main.appendChild(element("span", "rr-count", countOf(entry.count)));' in drawn
    # no picture, or none that loads: its place stays
    assert 'image.setAttribute("data-none", "");' in drawn
    assert "visibility: hidden;" in block(sheet, ".rr-thumb[data-none]")
    assert "object-fit: contain;" in block(sheet, ".rr-thumb[data-station]")
    # an opened show: its episodes of every day, the newest first, a heading for a day
    shown = part(script, "function showEpisodes() {", "\n    }\n")
    assert "return entry.shows.indexOf(Number(episode.show)) >= 0;" in shown
    assert "return startsMs(b) - startsMs(a);" in shown
    made = part(script, "function renderList() {", "function settle(")
    assert "var many = !!opened || inFavourites();" in made
    assert "again = drawShows(fresh, heldName);" in made
    # ... with the way back, its name as a heading, and its star where favourites are kept
    head = part(script, 'var showHead = element("div", "rr-showhead");', "[offerHead,")
    assert 'showName.setAttribute("role", "heading");' in head
    assert "showStar.hidden = !kept;" in head
    assert "toggleFavourite(entry.shows[0]);" in script
    bar = part(script, "function renderShowBar() {", "\n    }\n")
    assert 'find.hidden = state.view !== "shows" || !!entry || !!only;' in bar
    assert "showHead.hidden = !entry || !!only;" in bar
    # only an address of the web becomes a link, opened apart from the page
    assert "if (/^https?:\\/\\//i.test(url)) {" in bar
    assert 'link.rel = "noopener noreferrer";' in bar
    # opened, the page shows its head; closed, the page stands where it stood,
    # and the keyboard is on the row that was opened
    opened = part(script, "function openShow(key) {", "\n    }\n")
    assert "state.showsAt = window.pageYOffset || 0;" in opened
    assert "rise(showHead);" in opened and "attend(allShows);" in opened
    closed = part(script, "function closeShow() {", "\n    }\n")
    assert "moveBy(state.showsAt - (window.pageYOffset || 0));" in closed
    assert 'if (row.getAttribute("data-name") === key) {' in closed
    # nothing of the opened show is online any more: back to them all
    arrived = part(script, "reconcile();", "var drawn =")
    assert 'if (state.view === "shows" && state.show && !openedShow() && !only) {' in arrived
    found = texts()
    assert (found["de"]["search"], found["de"]["shows_none"]) == (
        "Sendung suchen",
        "Keine Sendung gefunden.",
    )
    assert (found["de"]["count_one"], found["de"]["count_many"]) == ("1 Episode", "{n} Episoden")
    assert (found["en"]["count_one"], found["en"]["count_many"]) == ("1 episode", "{n} episodes")
    assert found["de"]["all_shows"] == "Alle Sendungen"
    # the stage: a card each, as for an episode
    stage = '.rr[data-layout="stage"] '
    assert "border-radius" in block(sheet, stage + ".rr-showitem")
    # narrow, of the star of an opened show the sign alone
    assert "display: none;" in block(narrow_rules(sheet), ".rr-showcard .rr-fav span")


def test_what_is_planned_for_the_days_ahead_is_a_view_of_every_show():
    """The programme: a day ahead at a time, with the days and weeks to step through."""
    script = web("player.js")
    assert 'return state.view === "programme" && plans();' in part(
        script, "function showsPlan() {", "}"
    )
    # the days of what is planned, and of them the soonest to begin with
    ahead = part(script, "function lookAhead() {", "\n    }\n")
    assert "state.aheadDays = daysOf(plannedOf(state.upcoming, Date.now()));" in ahead
    assert "state.aheadDay = last < 0 ? null : state.aheadDays[last];" in ahead
    # ... which the file says when it has come
    load = part(script, "function loadUpcoming(", "\n    }\n")
    assert "lookAhead();" in load
    # the list: what is planned for the chosen day - rows that are no buttons
    listed_ = part(script, "function aheadEpisodes() {", "\n    }\n")
    assert "return episode.day === state.aheadDay;" in listed_
    drawn = part(script, "function drawAhead(", "\n    }\n")
    assert "var byDay = showsPlan();" in drawn
    # ... under the parts of a day, where the schedule has them
    assert "byDay && schedule && partOfDay(clockAt(episode, 0).hour) !== part" in drawn
    assert "fresh.appendChild(partHead(part));" in drawn
    # a show the listener has marked wears its star there too
    assert "var starred = marked.indexOf(Number(episode.show)) >= 0;" in drawn
    # a day ahead is chosen like a day there is something to listen to of -
    # but nothing of it plays, and the chosen episode stays what it is
    day = part(script, "function showDay(day) {", "\n    }\n")
    assert "if (showsPlan()) {" in day and "state.aheadDay = day;" in day
    assert day.index("state.aheadDay = day;") < day.index("return;") < day.index("state.day = day;")
    # the row of the days runs from today on: the soonest first in every layout
    days = part(script, "function renderDays() {", "\n    }\n")
    assert "var start = ahead ? rowStartBack : rowStart;" in days
    assert "(stage || ahead ? shown.slice().reverse() : shown).forEach(" in days
    # the list layout begins with the newest day otherwise: there the arrows turn
    assert "return !schedule && !stage && showsPlan();" in part(script, "function turned() {", "}")
    arrows = part(script, "function renderWeekArrows() {", "\n    }\n")
    assert "var earlier = turned() ? weekNewer : weekOlder;" in arrows
    assert 'earlier.setAttribute("aria-label", state.text.week_before);' in arrows
    assert 'later.setAttribute("aria-label", state.text.week_after);' in arrows
    # the sheet of the schedule says what its days are
    told = part(script, "function renderChrome() {", "\n    }\n")
    assert 'showsPlan() ? text.calendar_ahead : text.calendar' in told
    # what is said where there is nothing to list
    said = part(script, "function renderMessage() {", "message.hidden = !text;")
    assert said.index("} else if (showsPlan()) {") < said.index("} else if (!state.days.length) {")
    assert "text = state.text.programme_nothing;" in said
    # the station tells no more of what it has planned: back to the days
    arrived = part(script, "reconcile();", "var drawn =")
    assert 'if (state.view === "programme" && !plans()) {' in arrived
    assert "state.view = VIEWS[0];" in arrived
    found = texts()
    assert found["de"]["programme_nothing"] == "Zurzeit sind keine Termine bekannt."
    assert found["de"]["calendar_ahead"] == "Tage des Programms"


def test_a_link_to_an_episode_leads_to_where_it_can_be_seen():
    """Followed while the list shows something else: back to the days."""
    script = web("player.js")
    followed = part(script, "function followHash() {", "\n    }\n")
    assert "if (wanted && !inSight(wanted)) {" in followed
    assert followed.index("state.view = VIEWS[0];") < followed.index(
        "select(asked.episode, asked.t || 0, leads);"
    )
    seen = part(script, "function inSight(episode) {", "\n    }\n")
    assert 'if (state.view === "days") {\n        return true;' in seen
    assert "return isFavourite(episode.show);" in seen
    assert "return !!entry && entry.shows.indexOf(Number(episode.show)) >= 0;" in seen


def test_as_a_part_of_another_page_the_app_is_one_link():
    script = web("player.js")
    assert 'var appStart = appStartOf(root.getAttribute("data-app"));' in script
    built = script[script.index('var appBar = element("div", "rr-app");') :]
    built = built[: built.index('var list = element("ol", "rr-list");')]
    alone, part = built.split("if (alone) {")[1].split("} else if (appUrl) {")
    assert "ofApp = stage ? [ring, install] : [install];" in alone
    part = part[: part.index("}")]
    # ... and that says there what its visitor came for
    assert "open.href = installLink(appUrl);" in part and "ofApp = [open];" in part
    # neither the button that installs nor the bell - and the favourites are
    # a view the row of the views does not offer there
    assert not re.search(r"\b(install|ring)\b", part)
    assert "views.favourites.hidden = !kept;" in script
    # a new window, which knows nothing of the page it was opened from
    assert 'open.target = "_blank";' in built and 'open.rel = "noopener";' in built
    # the script for another website passes on where the app starts
    assert 'root.setAttribute("data-app", APP);' in web("embed.js")


def test_as_a_part_of_another_page_the_player_says_what_the_app_is_for():
    script = web("player.js")
    assert 'more_in_app: "More features in the app"' in script
    assert 'more_in_app: "Mehr Funktionen in der App"' in script
    # the stage has a sign among its buttons, and a sign says little: a line below the stage
    assert 'var more = element("p", "rr-more");' in script
    assert "moreLink.textContent = text.more_in_app;" in script
    placed = part(script, "if (appUrl && alone) {", "order.forEach(")
    assert "} else if (appUrl && !stage) {" in placed
    # ... on another page only: the page of the player itself comes first, and has none
    last = placed[placed.index("} else if (appUrl) {") :]
    assert "above = [more].concat(above);" in last
    assert script.count("[more]") == 1
    # it leads where the sign leads, in a new window that knows nothing of the page
    built = part(script, "} else if (appUrl) {", "var list = element(")
    assert "moreLink.href = open.href;" in built
    assert 'moreLink.target = "_blank";' in script and 'moreLink.rel = "noopener";' in script
    # the other layouts have the link in words: there the link itself says it
    assert "open.textContent = text.more_in_app;" in script
    assert "open.textContent = text.open_app;" not in script
    # what the sign does is still said as its name
    assert 'open.setAttribute("aria-label", text.open_app);' in script
    assert ".rr-more {" in web("player.css")
    # nothing of it in the script for another website: the player brings it
    assert "more" not in web("embed.js").lower().replace("no more", "")


def test_installing_is_offered_where_it_can_be_done_and_not_inside_the_app():
    script = web("player.js")
    assert (
        "!alone || state.installedNow || installed() || !(state.installer || handheld);"
        in script
    )
    assert 'window.matchMedia("(display-mode: standalone)").matches' in script
    assert "navigator.standalone === true" in script
    # the question of the browser waits until the listener asks for it
    asked = script[script.index('addEventListener("beforeinstallprompt"') :]
    asked = asked[: asked.index('addEventListener("appinstalled"')]
    assert "event.preventDefault();" in asked and "state.installer = event;" in asked
    assert script.count(".prompt()") == 1
    sheet = web("player.css")
    for rule in (".rr-app {", ".rr .rr-chip {", ".rr-hint {", ".rr-open {", ".rr-dayhead {"):
        assert rule in sheet, rule


def test_the_stage_has_the_app_among_its_buttons():
    """Before the button for the link; the other layouts keep a row for it."""
    sheet, script = web("player.css"), web("player.js")
    stage = '.rr[data-layout="stage"] '
    # after the volume and before the link - and only where there is an app
    assert (
        "row = [back, forward, status, spacer, volume].concat(\n"
        "        appUrl ? ofApp : [],\n"
        "        [sleep, copy, own]\n"
        "      );" in script
    )
    assert (
        'element("button", stage ? "rr-button rr-get rr-install" : "rr-chip rr-install")'
        in script
    )
    assert 'element("a", stage ? "rr-button rr-get rr-open" : "rr-open")' in script
    # the other layouts have no player before an episode is chosen: a row of its own
    built = script[script.index("var ofApp = [];") : script.index('var list = element("ol"')]
    assert "if (!stage) {" in built and "appBar.appendChild(part);" in built
    placed = script[script.index("var order = stage ?") :]
    placed = placed[: placed.index("order.forEach(")]
    # ... above the row of the views, with how to install
    assert "above = (stage ? [hint] : [appBar, hint]).concat(" in placed
    assert "} else if (appUrl && !stage) {" in placed
    # a sign alone says nothing to a screen reader: the words are there for it
    told = script[script.index("function renderApp()") :]
    told = told[: told.index("\n    function ", 10)]
    for line in (
        'open.setAttribute("aria-label", text.open_app);',
        'install.setAttribute("aria-label", text.install);',
    ):
        assert line in told, line
    assert script.count('icon("phone")') == 2
    # the way to the app is the one button in the colour of the player
    rule = block(sheet, f"{stage}.rr-get,\n{stage}.rr-get:hover")
    assert "background: var(--rr-accent);" in rule and "color: var(--rr-on-accent);" in rule
    assert sheet.index(f"{stage}.rr-get,") > sheet.index(f"{stage}.rr-button {{")
    assert "stroke: currentColor" in block(sheet, ".rr .rr-get svg")
    # the favourites are no button of the stage any more: a view among the views
    assert "rr-favs" not in sheet and "rr-favs" not in script


def test_on_the_stage_the_star_of_a_show_stands_beside_how_long_it_is():
    sheet, script = web("player.css"), web("player.js")
    about = script[script.index("function renderAbout(") :]
    about = about[: about.index("\n    function ", 10)]
    marked = about[about.index("if (kept && canMark(episode.show)) {") :]
    assert marked.index("if (stage) {") < marked.index("length.appendChild(star);")
    assert marked.index("length.appendChild(star);") < marked.index('"rr-marking"')
    stage = '.rr[data-layout="stage"] '
    rule = block(sheet, f"{stage}.rr-length .rr-fav,\n{stage}.rr-length .rr-fav:hover")
    assert "vertical-align: middle" in rule and "margin-left:" in rule
    # a button as the stage has them: on a card the line of a chip is hardly seen
    buttons = block(sheet, f"{stage}.rr-button")
    for line in ("border-color: transparent;", "background: var(--rr-bg);"):
        assert line in rule and line in buttons, line


def test_who_takes_the_way_to_the_app_on_another_page_is_asked_to_install_it():
    """One touch before the browser asks itself: a page may ask only after a touch of it."""
    script = web("player.js")
    # the address says what the visitor came for, and loses the word at once
    came = part(script, "var came = ", "// Favourites:")
    assert "var came = !inPage && wantsInstall(window.location.search);" in script
    assert "window.history.replaceState(" in came
    assert "withoutInstall(window.location.search) + window.location.hash" in came
    # only where the page can be installed at all
    assert "came: came && alone && !!appUrl," in script
    asked = part(
        script, 'addEventListener("beforeinstallprompt"', 'addEventListener("appinstalled"'
    )
    # touched a moment ago: the browser may ask at once - only who came for it; else the page asks
    touched = asked.index(
        "if (cameFor && navigator.userActivation && navigator.userActivation.isActive) {"
    )
    assert asked.index("var cameFor = state.came;") < touched
    assert touched < asked.index("askToInstall();") < asked.index("state.offer = true;")
    # one place lets the browser ask, for the button and for the question
    ask = part(script, "function askToInstall() {", 'install.addEventListener("click"')
    assert "asking.prompt();" in ask and "state.offer = false;" in ask
    assert script.count(".prompt()") == 1
    # as a part of another page nothing is asked, and nothing of that page's address is read
    assert script.count("wantsInstall(") == 2 and script.count("window.location.search") == 5


def test_on_a_phone_the_page_asks_everybody_whether_to_install_it():
    """Once in an opening of the page, when the browser is ready for it - never inside the app."""
    script = web("player.js")
    # a phone or a tablet, on the page of the player itself, with an app to offer
    assert "invite: alone && !!appUrl && !!handheld," in script
    asked = part(
        script, 'addEventListener("beforeinstallprompt"', 'addEventListener("appinstalled"'
    )
    # once: what the browser hands over later in the same opening brings no question
    assert "var asks = cameFor || state.invite;" in asked
    once = asked.index("state.invite = false;")
    assert asked.index("state.came = false;") < once < asked.index("if (asks) {")
    assert asked.index("if (asks) {") < asked.index("state.offer = true;")
    # inside the app there is nothing to install; an iPhone hands over nothing to ask with,
    # so there the page asks at once and says the way of that browser
    go = part(script, "    if (installed()) {\n      // inside the app", "renderTexts();")
    assert go.index("state.invite = false;") < go.index('} else if (handheld === "ios"')
    there = go[go.index('} else if (handheld === "ios" && (state.came || state.invite)) {') :]
    assert "state.offer = true;" in there
    shown = part(script, "var byHand = ", "function showOffer(")
    assert 'var byHand = handheld === "ios" && !state.installer;' in shown
    assert 'showWay(byHand ? homeWay : "");' in shown
    assert "offerYes.hidden = !state.installer;" in shown
    assert "offerNo.textContent = byHand ? text.close : text.not_now;" in shown
    # asked only while what follows can be done, and where the button to install stands
    assert (
        "showOffer(state.offer && !install.hidden && (!!state.installer || byHand));" in shown
    )
    done = part(script, 'addEventListener("appinstalled"', "if (kept) {")
    for line in ("state.offer = false;", "state.came = false;", "state.invite = false;"):
        assert line in done, line
    for language, words in texts().items():
        assert words["install_offer"].endswith("?"), language
        assert words["not_now"] and words["close"], language


def test_the_question_to_install_stands_in_a_sheet_above_the_page():
    """A sheet of the browser, at the lower edge; a touch on its way when it appears is none."""
    sheet, script = web("player.css"), web("player.js")
    assert 'var offer = element("dialog", "rr-offer");' in script
    # in the page of the player itself only - a page of another website gets no sheet
    placed = part(script, "root.appendChild(inner);", "// ---- small helpers")
    assert "if (appUrl && alone) {\n      root.appendChild(offer);" in placed
    assert script.count("appendChild(offer)") == 1
    show = part(script, "function showOffer(wanted) {", "* A show was marked")
    # above everything, nothing below takes a touch; a browser without such sheets shows it too
    assert show.index("offer.showModal();") < show.index('offer.setAttribute("open", "");')
    assert script.count("offer.showModal()") == 1
    # put away by a key or by the way back of a phone is "not now" - also where the page
    # was not told
    assert "if (wanted && !open && state.offeredAt) {" in show
    closed = part(script, 'offer.addEventListener("close"', 'askYes.addEventListener("click"')
    assert "state.offer = false;" in closed
    # the symbol of the app is fetched when the question is asked, not with every page
    assert "offerSign.src = symbol.href;" in show and script.count("offerSign.src") == 1
    assert (
        "var symbol = alone && appUrl ? document.querySelector("
        "'link[rel=\"apple-touch-icon\"]') : null;" in script
    )
    # it appears at no moment the listener chose: a touch right then is no answer
    assert "state.offeredAt = Date.now();" in show
    yes = part(script, 'offerYes.addEventListener("click"', 'offerNo.addEventListener("click"')
    assert "if (isAnswer(state.offeredAt, Date.now())) {\n        askToInstall();" in yes
    no = part(script, 'offerNo.addEventListener("click"', 'offer.addEventListener("close"')
    assert no.index("if (!isAnswer(state.offeredAt, Date.now())) {") < no.index(
        "state.offer = false;"
    )
    assert "state.installer" not in no
    assert "return nowMs - shownMs >= OFFER_CALM_MS;" in script
    # the looks: at the lower edge, over the page, in the colours of the player
    rule = block(sheet, ".rr .rr-offer")
    for line in ("position: fixed;", "inset: 0;", "background: var(--rr-bg);"):
        assert line in rule, line
    assert "margin: auto auto calc(var(--rr-pad) + env(safe-area-inset-bottom, 0px));" in rule
    # a browser that does not know such sheets must not show an empty one
    assert "display: none;" in block(sheet, ".rr .rr-offer:not([open])")
    assert "background:" in block(sheet, ".rr .rr-offer::backdrop")
    yes_rule = block(sheet, ".rr .rr-offer .rr-yes,\n.rr .rr-offer .rr-yes:hover")
    assert "background: var(--rr-accent);" in yes_rule
    assert "color: var(--rr-on-accent);" in yes_rule


def test_the_row_a_listener_chooses_stays_in_sight():
    """The list is made anew beside the page; the chosen row comes into the middle."""
    script = web("player.js")
    made = part(script, "function renderList() {", "function settle(")
    # no moment in which the list stands empty or half made in the page
    assert "var fresh = document.createDocumentFragment();" in made
    assert "list.appendChild(item)" not in made and "list.appendChild(day)" not in made
    swap = made.index("clear(list);\n      list.appendChild(fresh);")
    assert made.index("fresh.appendChild(item);") < swap < made.index("again.focus(")
    assert made.count("clear(list);") == 2 and made.count(".focus(") == 2
    # only a row the listener has chosen moves the page - not the player going on by itself
    chosen = made[made.index('button.addEventListener("click"') :]
    assert chosen.index("var stood = item.getBoundingClientRect().top;") < chosen.index(
        "if (select(episode.id, from, true)) {"
    ) < chosen.index("settle(episode.id, stood);")
    assert script.count("settle(") == 2
    settle = part(script, "function settle(id, stood) {", "function renderArt(")
    # where the player stands is no room for a row: below the stage, above a bar
    assert 'worn.position !== "sticky"' in settle and 'worn.top !== "auto"' in settle
    assert "item.style.scrollMarginTop = (above ? bar : 0) + ROW_AIR + \"px\";" in settle
    assert "item.style.scrollMarginBottom = (above ? 0 : bar) + ROW_AIR + \"px\";" in settle
    assert (
        "block: blockFor(item.getBoundingClientRect().height, view - bar - 2 * ROW_AIR),"
        in settle
    )
    # no gliding for those who asked their device for less movement
    assert '"(prefers-reduced-motion: reduce)"' in settle
    assert 'behavior: calm ? "auto" : "smooth"' in settle
    assert script.count("scrollIntoView") == 2 and script.count("scrollBy(") == 2
    # the page is moved in one place, at once and not in a glide
    assert "moveBy(moved);" in settle
    assert 'window.scrollBy({ top: top, left: 0, behavior: "instant" });' in script


def test_a_button_is_brighter_under_a_pointer_and_not_under_a_finger():
    """A touched button would stay brighter than the same button on the next page."""
    sheet = re.sub(r"/\*.*?\*/", "", web("player.css"), flags=re.S)
    places = [found.start() for found in re.finditer(r"filter: brightness\(", sheet)]
    assert len(places) == 4
    for place in places:
        before = sheet[:place]
        opened = before.rindex("@media (hover: hover) {")
        # still inside that block: no rule at the left edge closes it before
        assert "\n}\n" not in before[opened:], sheet[opened:place]


def test_the_bars_of_the_app_go_with_the_page_where_it_says_so():
    """What stands at the upper edge of the page, in the colours the page wears."""
    script = web("player.js")
    assert script.count("theme-color") == 1
    found = "bars = document.querySelector('meta[name=\"theme-color\"][data-follow]');"
    assert found in script
    # never in a page of another website
    before = script[: script.index(found)]
    assert before.rstrip().endswith("has its own bars") and "if (!inPage) {" in before[-200:]
    worn = script[script.index("function wearBars()") : script.index("function wearScheme()")]
    assert "window.getComputedStyle(stage ? player : root).backgroundColor" in worn
    assert 'bars.setAttribute("content", colour);' in worn
    # when the page opens, and when the device changes between light and dark
    scheme = script[script.index("function wearScheme()") :]
    assert "wearBars();" in scheme[: scheme.index("root.setAttribute(\"data-layout\"")]
    assert script.count("wearBars();") == 2
    assert "theme-color" not in web("embed.js")


def test_in_a_page_of_another_website_the_player_leaves_that_page_alone():
    """Its title, its language and its address belong to the website."""
    script = web("player.js")
    assert 'var inPage = root.hasAttribute("data-in-page");' in script
    # each of the three is written in one place only, and not when in a page
    assert script.count("document.title =") == 1
    assert script.count("document.documentElement.lang =") == 1
    texts = script[script.index("function renderTexts()") :]
    guarded = texts[texts.index("if (inPage) {") : texts.index("root.setAttribute(")]
    assert "document.title = title;" in guarded.split("} else {")[1]
    assert "document.documentElement.lang" in guarded.split("} else {")[1]
    assert "document." not in guarded.split("} else {")[0]
    for name in ("rememberInAddress", "drop"):
        body = script[script.index(f"function {name}(") :]
        body = body[: body.index("replaceState")]
        assert "inPage" in body, name
    # the third place takes the word of who came to install out of the player's own address
    came = script[script.index("var came = ") :]
    came = came[: came.index("replaceState")]
    assert "var came = !inPage && " in came and "if (came) {" in came
    # ... and the fourth the name of a show a link asked for
    asked = script[script.index("var linkedShow = ") :]
    asked = asked[: asked.index("replaceState")]
    assert 'var linkedShow = inPage ? "" : ' in asked and "if (linkedShow) {" in asked
    assert script.count("replaceState") == 4
    # what the address of the website's page asks for is not for the player
    assert 'new URLSearchParams(inPage ? "" : window.location.search)' in script
    # and the page of the player itself is the only one that starts by itself
    assert 'root.hasAttribute("data-programme")' in script[script.index("function begin()") :]


def test_a_link_that_is_followed_starts_what_it_names():
    """Not a page that was only loaded again, and one player of a page only."""
    script = web("player.js")
    assert 'return kind !== "reload" && kind !== "back_forward";' in script
    # the link that opened the page, and a link followed in the open page
    assert "var linked = byLink(openedHow());" in script
    assert "if (!select(asked.episode, from, leads && linked)) {" in script
    followed = script[script.index('addEventListener("hashchange"') :]
    followed = followed[: followed.index('addEventListener("visibilitychange"')]
    assert "select(asked.episode, asked.t || 0, leads);" in followed
    assert "if (leads && state.source && !state.wantPlay) {" in followed
    assert "asked.t || 0, false" not in script
    assert "var leads = players === 1;" in script
    # a browser that wants a click first leaves the episode waiting
    refused = script[script.index("function startPlaying()") :]
    refused = refused[: refused.index("function stopPlaying()")]
    assert '"NotAllowedError"' in refused and "state.wantPlay = false;" in refused


def part(script: str, start: str, end: str) -> str:
    found = script[script.index(start) :]
    return found[: found.index(end)]


def test_at_the_end_of_an_episode_the_player_goes_on_with_the_next():
    script = web("player.js")
    assert 'var playOnMs = playOnOf(root.getAttribute("data-play-on")) * 3600000;' in script
    # at once, at the end of a file: a page in the background may get no other moment
    ended = part(script, 'audio.addEventListener("ended"', "function recover()")
    assert ended.index("var went = playOn();") < ended.index("refresh().then(")
    # ... and once more with the programme as it is then, if nothing was known before
    assert "if (!went && state.source === ended) {" in ended
    on = part(script, "function playOn() {", "\n    function goTo(")
    # switched off, nothing at its end, playing, or being repaired: not then
    for word in ("!playOnMs", "!state.atEnd", "state.wantPlay", "state.recovering"):
        assert word in on[: on.index("return false;")], word
    # more of the same episode comes before the next one
    assert on.index("coveredOf(episode, newest) >") < on.index("nextEpisode(offered(), episode,")
    # the next one in the order of the broadcast, whatever list is open
    assert "favourite" not in on.lower()
    following = part(script, "function nextEpisode(", "function stretches(")
    assert "Date.parse(episode.starts)" in following and "playable(episode)" in following
    # the list follows only where it showed the day of what played
    assert "select(next.id, 0, true, state.day !== from.day);" in script
    assert "if (!keepDay) {" in part(script, "function select(", "function startPlaying()")
    # an episode that waits for its next part goes on too, once the one after it is there
    waiting = part(script, "function reconcile() {", "function apply(")
    assert waiting.index("if (state.awaiting) {") < waiting.index("playOn();")


def test_the_player_does_not_go_on_for_ever_untouched():
    script = web("player.js")
    on = part(script, "function playOn() {", 'audio.addEventListener("loadedmetadata"')
    assert "if (Date.now() - state.touched >= playOnMs) {" in on
    held = part(on, "if (Date.now() - state.touched >= playOnMs) {", "goOn(next, episode);")
    assert "state.held = true;" in held and "state.text.still_there" in held
    assert "return false;" in held
    # whatever is done to the player says that somebody is there
    assert '["pointerdown", "mousedown", "touchstart", "keydown", "click", "input"];' in script
    assert "root.addEventListener(name, touch, { capture: true, passive: true });" in script
    keys = part(script, "function tellSystem(", "function drop(")
    assert keys.count("touch();") == 4
    # asked whether somebody is there, play is the answer: on with the next episode
    again = part(script, "function toggle() {", "function touch() {")
    assert again.index("if (state.held) {") < again.index("goTo(0);")
    assert "goOn(next, episode);" in again
    # while it asks, nothing starts by itself - not even more of the same episode
    waiting = part(script, "function reconcile() {", "function apply(")
    assert "if (state.atEnd && !state.held) {" in waiting
    # another episode, or none: the question is gone
    for name in ("function unload() {", "function use("):
        assert "state.held = false;" in part(script, name, "function select("), name
    # ... and so it is when the listener goes back into the episode
    assert "state.held = false;" in part(script, "function goTo(pos) {", "function seekTo(")


def test_script_for_another_website_takes_everything_from_its_own_folder():
    embed = web("embed.js")
    assert 'new URL(".", own.src)' in embed
    for name in ("player.js", "player.css", "theme.css", "programme.json"):
        assert f'"{name}"' in embed, name
    # the player is shielded from the page, and nothing shows before it has its looks
    assert 'attachShadow({ mode: "open" })' in embed
    assert "root.hidden = true;" in embed
    assert 'root.setAttribute("data-in-page", "")' in embed
    # of the page it touches the elements it was asked to fill, and the head for the script
    touched = set(re.findall(r"document\.(\w+)", embed))
    assert touched == {
        "currentScript",
        "createElement",
        "head",
        "querySelectorAll",
        "readyState",
        "addEventListener",
    }
    # a page that switches between light and dark is followed
    assert 'attributeFilter: ["data-scheme"]' in embed
    sheet = web("player.css")
    assert ":host {" in sheet and ".rr[data-in-page] {" in sheet


def test_page_is_not_for_search_engines_and_sends_no_referrer():
    page = web("index.html")
    assert '<meta name="robots" content="noindex">' in page
    assert '<meta name="referrer" content="no-referrer">' in page


def test_page_takes_fonts_from_its_own_folder_only():
    assert "font-src 'self'" in web("index.html")


# ---------------------------------------------------------------------------
# layouts, colours and the variables a station may set
# ---------------------------------------------------------------------------


def listed(name: str) -> list[str]:
    """A list of words the script declares: ``var NAME = ["a", "b"];``."""
    found = re.search(rf"var {name} = \[(.*?)\];", web("player.js"))
    return re.findall(r'"(\w+)"', found.group(1))


def block(sheet: str, selector: str) -> str:
    """The first rule of a style sheet for exactly this selector, comments taken out."""
    plain = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    found = re.search(rf"(?m)^{re.escape(selector)} \{{\n(.*?)^\}}", plain, re.S)
    assert found, selector
    return found.group(1)


def variables(rule: str) -> dict[str, str]:
    return dict(re.findall(r"(--rr-[\w-]+):\s*([^;]+);", rule))


def template() -> str:
    return (ROOT / "config" / "theme.example.css").read_text(encoding="utf-8")


def test_script_knows_the_layouts_and_colours_of_the_configuration():
    assert tuple(listed("LAYOUTS")) == LAYOUTS
    assert tuple(listed("SCHEMES")) == SCHEMES


def test_style_sheet_has_rules_for_every_layout():
    sheet = web("player.css")
    for layout in LAYOUTS:
        assert f'.rr[data-layout="{layout}"]' in sheet, layout
    assert '.rr[data-scheme="dark"]' in sheet


def test_template_names_every_variable_with_the_value_of_the_player():
    sheet = web("player.css")
    for selector in (".rr", '.rr[data-scheme="dark"]'):
        own = variables(block(sheet, selector))
        assert own, selector
        assert variables(block(template(), selector)) == own, selector
    # about 25 knobs, and the dark set changes colours only
    light = variables(block(sheet, ".rr"))
    dark = variables(block(sheet, '.rr[data-scheme="dark"]'))
    assert 20 <= len(light) <= 30
    assert set(dark) < set(light)
    assert not [name for name in dark if not re.match(r"#|rgba\(", dark[name])]


def test_every_variable_is_used_and_every_used_one_is_declared():
    sheet = web("player.css")
    declared = set(variables(block(sheet, ".rr")))
    used = set(re.findall(r"var\((--rr-[\w-]+)", sheet))
    assert used == declared


def test_narrow_rules_are_the_same_for_both_ways_of_asking():
    """By the width of the player, and for an older browser by that of the window."""
    sheet = web("player.css")
    parts = re.findall(r"/\* narrow: begin \*/\n(.*?)/\* narrow: end \*/", sheet, re.S)
    assert len(parts) == 2
    first, second = (
        [line.strip() for line in part.splitlines() if line.strip()] for part in parts
    )
    assert first == second
    assert "@container rr (max-width: 480px)" in sheet
    assert "@supports not (container-type: inline-size)" in sheet


def narrow_rules(sheet: str) -> str:
    """The rules for a narrow player, as they would stand at the left edge."""
    part = re.findall(r"/\* narrow: begin \*/\n(.*?)/\* narrow: end \*/", sheet, re.S)[0]
    return textwrap.dedent(part)


def test_the_stage_has_a_place_for_the_picture_of_the_show():
    """Beside what plays and no higher than that; smaller where the player is narrow."""
    sheet, script = web("player.css"), web("player.js")
    rule = block(sheet, ".rr-art")
    # a column of its own only when it is there; as high as the name and its lines
    assert "grid-column: 3" in rule and "height: 4.9em" in rule and "object-fit: cover" in rule
    assert 'element("img", "rr-art")' in script
    # only what this program writes for a picture becomes an address in the page
    assert "var wanted = episode ? picturesFor(episode) : picturesOf(null, station);" in script
    assert "var own = pictureOf(show && show.picture);" in script
    # narrow: as large as the play button there, and not taken away
    small = narrow_rules(sheet)
    stage = '.rr[data-layout="stage"] '
    assert block(small, stage + ".rr-art") == block(small, stage + ".rr-play")
    assert not re.search(r"rr-art[^{}]*\{\s*display: none", small)


def test_the_logo_of_the_station_stands_where_a_show_has_no_picture():
    """Beside what is said about an episode, in the stage and on the lock screen."""
    sheet, script = web("player.css"), web("player.js")
    # the logo, too, is only what this program writes for a picture
    assert "var general = pictureOf(station && station.picture);" in script
    # asked in one way at each of the three places
    assert script.count("picturesFor(episode)") == 4
    assert "pictureOf(showOf(episode).picture)" not in script
    # a picture that does not load makes room for the next: beside what is
    # said about an episode, and in the row of a show
    assert script.count("wear(image, left[0]);") == 4
    assert "wear(art, state.artLeft[0]);" in script
    # a logo is shown whole; a picture of a show is cut to a square
    assert 'image.setAttribute("data-station", "");' in script
    assert 'image.removeAttribute("data-station");' in script
    found = re.search(
        r"^\.rr-pic\[data-station\],\n\.rr-art\[data-station\] \{\n(.*?)^\}", sheet, re.S | re.M
    )
    assert found and "object-fit: contain" in found.group(1)
    for place in (".rr-pic", ".rr-art"):
        assert "object-fit: cover" in block(sheet, place)


def test_the_stage_wears_the_logo_of_the_station_while_no_episode_is_chosen():
    """The place of the picture is there already; the other layouts have no player then."""
    script = web("player.js")
    # with no episode: what stands for the station alone, and nothing before a programme is there
    assert "var station = state.programme && state.programme.station;" in script
    assert "picturesOf(null, station)" in script
    # the empty stage asks for it, and a programme that comes later brings it
    assert "renderArt(empty ? null : episode);" in script
    # only the stage is on the page without an episode
    assert "player.hidden = empty && !stage;" in script


def test_the_name_on_the_stage_has_room_for_two_lines():
    """Whatever plays, the stage is as high: the box of the name follows its size."""
    sheet = web("player.css")
    stage = '.rr[data-layout="stage"] '
    for rules, box in ((sheet, ".rr-what"), (narrow_rules(sheet), stage + ".rr-what")):
        size = re.search(r"font-size: ([\d.]+em);", block(rules, stage + ".rr-title")).group(1)
        assert f"height: calc({size} * 2.36);" in block(rules, box)


def test_times_of_the_clock_are_written_as_they_are_said():
    """The hour without a nought before it; a span with room around its dash."""
    sheet, script = web("player.css"), web("player.js")
    assert 'return parts.hour + ":" + pad(parts.minute);' in script
    assert "pad(parts.hour)" not in script
    # no-break space, dash, space: a line never begins with the dash
    assert 'var UNTIL = "\\u00a0\\u2013 ";' in script
    assert "return hhmm(from) + UNTIL + hhmm(to);" in script
    assert "return fromTo(clockAt(episode, 0), clockAt(episode, spanOf(episode)));" in script
    assert 'element("span", "rr-to", UNTIL + hhmm(' in script
    # nothing else puts two times together
    assert script.count("UNTIL") == 3
    assert "white-space: nowrap" in block(sheet, ".rr-time")


def test_the_list_has_room_for_a_span_of_time():
    """One width for the column of the times; the beginnings end below one another."""
    sheet = web("player.css")
    rows = '.rr[data-layout="list"]'
    assert "--_times: 7em;" in block(sheet, rows)
    columns = "grid-template-columns: var(--_times) 1fr auto auto;"
    assert columns in block(sheet, rows + " .rr-episode")
    assert "calc(var(--_times) + var(--rr-pad)" in block(sheet, rows + " .rr-about")
    start = block(sheet, rows + " .rr-from")
    assert "min-width: 4.45ch" in start and "text-align: right" in start
    # narrow, the times stand above the name: nothing to line up
    assert "min-width: 0" in block(narrow_rules(sheet), rows + " .rr-from")


def test_a_card_of_the_stage_says_when_and_what():
    """How long an episode is and what it is about open with the chosen one."""
    sheet, script = web("player.css"), web("player.js")
    stage = '.rr[data-layout="stage"] '
    assert f"{stage}.rr-dur,\n{stage}.rr-desc {{\n  display: none;\n}}" in sheet
    # every layout gets the line; the stage shows it, above what is said about the episode
    assert 'var length = element("p", "rr-length", spanLabel(episode));' in script
    assert "about.appendChild(length);" in script
    assert script.index('"rr-length"') < script.index("if (episode.description) {")
    assert "display: none" in block(sheet, ".rr-about .rr-length")
    assert "display: block" in block(sheet, stage + ".rr-about .rr-length")
    # what opens is made for the chosen episode only
    assert re.search(r"if \(chosen\) \{\s*renderAbout\(item, episode\);", script)


def test_on_the_stage_the_clock_rides_below_the_line():
    """On the row of the times to go by; a time it stands on makes way."""
    sheet, script = web("player.css"), web("player.js")
    bubble = block(sheet, ".rr .rr-bubble")
    assert "top: 100%;" in bubble and "z-index: 1;" in bubble and "bottom:" not in bubble
    assert "visibility: hidden" in block(sheet, '.rr-tick[data-under="true"]')
    assert 'label.setAttribute("data-under", under ? "true" : "false");' in script
    # no room is kept above the line any more
    seek = block(sheet, '.rr[data-layout="stage"] .rr-seek')
    assert "margin-top: calc(var(--rr-space) * 1.5);" in seek


def test_the_word_to_the_listener_stands_among_the_buttons():
    """List and stage keep no line free for it; narrow, it takes one while there is a word."""
    sheet, script = web("player.css"), web("player.js")
    assert "var row = [back, play, forward, status, spacer, volume, sleep, copy, own];" in script
    assert "row = [back, forward, status, spacer, volume].concat(" in script
    # the schedule keeps it below its buttons, and no room for it while there is none
    assert "parts = [seek, controls, status];" in script
    assert "display: none" in block(sheet, '.rr[data-layout="schedule"] .rr-status:empty')
    assert not re.search(r"rr-status \{[^}]*min-height", sheet)
    stage = '.rr[data-layout="stage"] '
    wide = block(sheet, stage + ".rr-status")
    assert "flex: 1 1 0;" in wide and "min-width: 0;" in wide
    assert f'.rr[data-layout="list"] .rr-status,\n{stage}.rr-status {{' in sheet
    small = narrow_rules(sheet)
    assert "flex-wrap: wrap" in block(small, stage + ".rr-controls")
    assert "flex: 1 0 100%;" in block(small, stage + ".rr-status")
    assert "display: none" in block(small, stage + ".rr-status:empty")


# ---------------------------------------------------------------------------
# more days than a row holds
# ---------------------------------------------------------------------------


def test_with_more_days_than_a_row_holds_the_player_steps_by_weeks():
    """Eight days stand in a row, as ever; with more, arrows go a week and a row shows seven."""
    sheet, script = web("player.css"), web("player.js")
    assert "var ROW_DAYS = 8;" in script and "var WEEK_DAYS = 7;" in script
    assert "return shownDays().length > ROW_DAYS;" in script
    # the days there is something to listen to of - or, of what is planned, those ahead
    assert "return showsPlan() ? state.aheadDays : state.days;" in script
    assert "return showsPlan() ? state.aheadDay : state.day;" in script
    # a week back and a week on, the same in every layout
    assert "stepWeek(turned() ? 1 : -1);" in script and "stepWeek(turned() ? -1 : 1);" in script
    assert "var to = weekFrom(shownDays(), shownDay(), by);" in script
    # at an end an arrow is only said to be off, like those of the days
    assert "setOff(earlier, weekFrom(shownDays(), shownDay(), -1) === null);" in script
    assert "setOff(later, weekFrom(shownDays(), shownDay(), 1) === null);" in script
    assert "weekOlder.hidden = !many;" in script and "weekNewer.hidden = !many;" in script
    # the schedule: two arrows on either side of the day
    columns = block(sheet, '.rr-step[data-far="true"]')
    assert columns.count("var(--rr-button-size)") == 4 and " 1fr " in columns
    # list and stage: a row of seven days between the two arrows
    assert "var start = ahead ? rowStartBack : rowStart;" in script
    assert "var from = many ? start(all.length, at, WEEK_DAYS) : 0;" in script
    assert "repeat(var(--_days, 8), minmax(0, 1fr))" in block(sheet, ".rr-week .rr-strip")
    assert "overflow-x: auto" in block(sheet, ".rr-days .rr-strip")
    # the list begins with the newest day: there the way back leads to the right
    assert 'icon(schedule ? "leftmost" : stage ? "left" : "right")' in script
    assert "days.appendChild(stage ? weekOlder : weekNewer);" in script


def test_the_schedule_has_a_sheet_of_the_days():
    """Every day there is, as in a calendar, behind the name of the day."""
    sheet, script = web("player.css"), web("player.js")
    assert "repeat(7, minmax(0, 1fr))" in block(sheet, ".rr-cal-grid")
    assert "grid-column: 1 / -1" in block(sheet, ".rr-cal")
    # the day is a button only while there is a sheet to open
    assert "if (many && named.parentNode !== pick) {" in script
    assert "} else if (!many && named.parentNode === pick) {" in script
    assert 'pick.setAttribute("aria-expanded", open ? "true" : "false");' in script
    # a day there is nothing of is no button
    assert 'element(there ? "button" : "span", there ? "rr-cal-day" : "rr-cal-off")' in script
    # the keyboard walks the sheet, and one day of it is in the way of the tabulator
    for key in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "Escape"):
        assert f'event.key === "{key}"' in script, key
    assert "cell.tabIndex = pressed ? 0 : -1;" in script
    # it goes when the listener turns to something else in the player
    assert "if (state.sheetOpen && !days.contains(event.target)) {" in script
    # narrow: the day in short, so that four arrows have room beside it
    small = narrow_rules(sheet)
    assert "display: none" in block(small, '.rr-step[data-far="true"] .rr-dayname')
    assert "display: block" in block(small, '.rr-step[data-far="true"] .rr-dayshort')


def test_the_marks_of_the_days_stand_in_sevens():
    """One mark a day below the day of the schedule; many of them in groups of a week."""
    sheet, script = web("player.css"), web("player.js")
    # counted from the day next to now: the newest - or, of what is planned, the soonest
    assert "var seventh = (ahead ? all.length - i : i) % WEEK_DAYS === 0;" in script
    assert "if (many && i > 0 && seventh) {" in script
    assert "margin-right" in block(sheet, '.rr-dots i[data-last="true"]')
    # they give way to one another instead of running out of the player
    marks = block(sheet, ".rr-dots i")
    assert "flex: 0 1 1.4em;" in marks and "min-width: 3px;" in marks


# ---------------------------------------------------------------------------
# where the listener stopped, the sleep timer, a link handed on, one show alone
# ---------------------------------------------------------------------------


def number(name: str) -> int:
    """A number the script declares: ``var NAME = 30;``."""
    return int(re.search(rf"var {name} = (\d+);", web("player.js")).group(1))


def test_the_browser_keeps_where_the_listener_stopped():
    """On the page of the player, next to the favourites - to go on there another time."""
    sheet, script = web("player.css"), web("player.js")
    # a second entry, named after the folder of the player like the first
    assert script.count("heardAs =") == 1
    assert '"rastarewind:" + new URL(".", programmeUrl).pathname + ":heard"' in script
    assert "heard: heardFrom(kept ? kept.getItem(heardAs) : null)," in script
    # written in one place: the moment in an episode, whether it was heard, when
    assert "kept.setItem(heardAs, heardText(state.heard));" in script
    written = part(script, "function heardText(heard) {", "\n  }\n")
    assert "of[id] = [entry.t, entry.done ? 1 : 0, entry.when];" in written
    assert "return JSON.stringify({ v: 1, last: heard.last, of: of });" in written
    # only where the browser keeps anything, and only a place that has moved
    keep = part(script, "function keepHeard() {", "\n    }\n")
    assert "if (!kept || !state.heardMoved || !episode || !state.source) {" in keep
    # while it plays, now and then ...
    assert number("HEARD_EVERY_MS") == 10000
    moving = part(script, 'audio.addEventListener("timeupdate"', 'audio.addEventListener("ended"')
    assert "if (Date.now() - state.heardKept >= HEARD_EVERY_MS) {\n          keepHeard();" in moving
    # ... and at once when it stops, at its end, before another episode is the chosen one
    assert "keepHeard();" in part(script, "function stopPlaying() {", "\n    }\n")
    ended = part(script, 'audio.addEventListener("ended"', "function recover()")
    assert ended.index("keepHeard();") < ended.index("var went = playOn();")
    chosen = part(script, "function select(id, t, autoplay, keepDay) {", "\n    }\n")
    assert chosen.index("keepHeard();") < chosen.index("state.currentId = id;")
    # the page is put away
    assert 'window.addEventListener("pagehide", keepHeard);' in script
    # of an episode that is not online any more, nothing stays
    taken = part(script, "function apply(document_) {", "function refresh() {")
    assert "var still = heardOf(state.heard, Object.keys(state.byId).map(Number));" in taken
    # heard to its end, or hardly begun: from the start
    assert (number("HEARD_REST"), number("HEARD_LEAST")) == (30, 15)
    # a row that is chosen goes on where the listener stopped
    assert "return kept ? heardAt(state.heard, episode.id, spanOf(episode)) : 0;" in script
    row = part(script, "function renderList() {", "function settle(")
    assert row.index("var from = goesOnAt(episode);") < row.index("select(episode.id, from, true)")
    # the page opens with the episode listened to last: it waits, the list stays where it is
    up = part(script, "function takeUp() {", "\n    }\n")
    assert "if (from && select(last, from, false, true)) {" in up
    assert "} else if (ok) {\n        takeUp();" in script
    # loaded again, an episode waits where the listener stopped - a link says its own moment
    assert "if (!linked && named) {\n          from = goesOnAt(named) || from;" in script
    # a row says what was heard: a line as long as that, and a word
    assert 'main.appendChild(element("span", "rr-note rr-heard"));' in row
    line = block(sheet, '.rr-item[data-heard="begun"] .rr-episode::after')
    assert "width: calc(var(--_heard, 0) * 100%);" in line
    assert "display: none;" in block(sheet, '.rr-item[data-current="true"] .rr-episode::after')
    for language, found in texts().items():
        assert "{n}" in found["heard_left"] and found["heard"], language
    # as a part of another page nothing is kept: nothing is said there either
    wear = part(script, "function wearHeard(item, episode) {", "\n    }\n")
    assert wear.index("if (!kept) {\n        return;") < wear.index("item.setAttribute(")


def test_the_sleep_timer_stops_after_minutes_or_at_the_end_of_the_episode():
    sheet, script = web("player.css"), web("player.js")
    minutes = re.search(r"var SLEEP_MINUTES = \[(.*?)\];", script).group(1)
    assert [int(found) for found in minutes.split(",")] == [15, 30, 60, 120, 180]
    # a button of every layout, before the one for the link
    assert "var row = [back, play, forward, status, spacer, volume, sleep, copy, own];" in script
    assert "row = [play, now, back, forward, volume, spacer, sleep, copy, own];" in script
    assert "[sleep, copy, own]" in script
    # the choice is made in the list the device has for one, which lies over the button
    assert 'var sleepPick = element("select", "rr-sleep-pick");' in script
    pick = block(sheet, ".rr .rr-sleep-pick")
    assert "inset: 0;" in pick and "opacity: 0;" in pick
    assert "font-size: max(1em, 16px);" in pick
    made = part(script, "function renderSleep() {", "\n    }\n")
    # its first line says what holds and is no choice; "off" is one only while a timer runs
    assert "option.disabled = index === 0;" in made
    assert 'if (on) {\n          choices.push(["0", text.sleep_off]);' in made
    assert 'choices.push(["end", text.sleep_end]);' in made
    assert 'sleepPick.value = "";' in made
    # so many minutes: looked at while it plays, and by the clock of the page
    due = part(script, "function sleepDue() {", "\n    }\n")
    assert "if (!state.sleepAt || Date.now() < state.sleepAt) {\n        return;" in due
    assert due.index("stopPlaying();") < due.index("setStatus(state.text.sleep_done);")
    moving = part(script, 'audio.addEventListener("timeupdate"', 'audio.addEventListener("ended"')
    assert "sleepDue();" in moving
    assert "sleepDue();\n      renderSleep();\n    }, 2000);" in script
    # the end of the episode: nothing follows by itself - not the next one, not more of this one
    ended = part(script, 'audio.addEventListener("ended"', "function recover()")
    stop = part(ended, "if (state.sleepEnd) {", "var went = playOn();")
    assert "state.sleepEnd = false;" in stop and "state.held = true;" in stop
    assert "setStatus(state.text.sleep_done);\n        return;" in stop
    # nothing chosen yet: the button waits like those beside it
    assert "sleepPick.disabled = empty;" in script
    assert "opacity: 0.45;" in block(sheet, '.rr .rr-sleep[data-waits="true"]')
    # a timer that runs is seen
    assert "background: var(--rr-accent);" in block(
        sheet, '.rr .rr-sleep[data-on="true"],\n.rr .rr-sleep[data-on="true"]:hover'
    )
    for language, found in texts().items():
        for key in ("sleep_minutes", "sleep_hours", "sleep_left"):
            assert "{n}" in found[key], (language, key)
    # six buttons in the row of a narrow stage: the minutes take the place of the moon
    narrow = narrow_rules(sheet)
    assert '.rr[data-layout="stage"] .rr-sleep-left:not(:empty) + svg {' in narrow
    assert script.index("sleep.appendChild(sleepLeft);") < script.index(
        'sleep.appendChild(icon("moon"));'
    )


def test_a_phone_hands_a_link_to_its_share_menu():
    """Where the device has one; a computer copies the link as before."""
    script = web("player.js")
    assert 'var shares = !!handheld && typeof navigator.share === "function";' in script
    assert 'copy.appendChild(icon(shares ? "share" : "link"));' in script
    assert "var hands = shares ? text.share_link : text.copy_link;" in script
    click = part(script, 'copy.addEventListener("click"', 'sleepPick.addEventListener("change"')
    assert script.count("navigator.share(") == 1
    assert click.index("if (!shares) {\n        copied();") < click.index("navigator.share(")
    # put away by the listener: nothing is said; refused by the browser: copied instead
    assert 'if (!error || error.name !== "AbortError") {\n          copied();' in click
    # the name of the show and of the station, and the link - nothing else
    handed = 'navigator.share({ title: station ? name + " – " + station : name, url: url });'
    assert handed in click


def test_a_link_that_is_handed_on_leads_over_the_card_of_the_episode():
    script = web("player.js")
    link = part(script, "function linkTo(episode, t) {", "\n    }\n")
    # where the programme names cards - and not from a page of another website
    assert 'var cards = inPage ? "" : cardsOf(state.programme && state.programme.cards);' in link
    assert "return hereAt(episode, t);" in link
    assert "return new URL(cardLink(cards, episode.id, t), programmeUrl).href;" in link
    # only a plain folder next to the programme is taken for one
    plain = 'typeof value === "string" && /^[a-z0-9]{1,20}\\/$/.test(value) ? value : "";'
    assert "return " + plain in script
    # a window of its own opens at the page itself
    assert "var url = episode ? hereAt(episode, momentNow()) : window.location.href;" in script
    # the card leads on: to the episode, at the moment the link carries - and leaves no trace
    lead = web("lead.js")
    assert 'var moment = /^#t=(\\d{1,12})$/.exec(window.location.hash);' in lead
    assert 'if (!/^\\d{1,12}$/.test(episode || "")) {\n    return;' in lead
    assert "window.location.replace(" in lead and "location.href =" not in lead
    assert '"#e=" + episode + "&t=" + (moment ? moment[1] : "0")' in lead
    # inside the app, to where the app starts - and only to what this program writes there
    assert 'if (asApp && /^\\.\\/\\?layout=[a-z]{1,20}$/.test(app)) {' in lead


def test_a_page_asks_for_the_player_of_one_show():
    """By the name of the show, on the element; the page of the player takes it as a link."""
    embed, script = web("embed.js"), web("player.js")
    assert 'root.setAttribute("data-show", host.getAttribute("data-show"));' in embed
    assert 'var only = inPage ? nameKey(root.getAttribute("data-show")) : "";' in script
    # the player of that show: its episodes of every day, and no way to anything else
    assert 'view: only ? "shows" : VIEWS[0],' in script and "show: only," in script
    assert "nav.hidden = !there || !!only;" in script
    assert 'var names = state.view === "shows" && !opened && !only;' in script
    assert "} else if (!ahead && !names && !only) {" in script
    assert "} else if (only && !openedShow()) {\n        text = state.text.show_nothing;" in script
    # it stays that show when nothing of it is online, and goes on with that show
    assert 'if (state.view === "shows" && state.show && !openedShow() && !only) {' in script
    assert "return state.byId[episode.id] && (!only || inSight(episode));" in script
    # a link to an episode of another show is not followed there
    assert script.count("if (only && wanted && !inSight(wanted)) {") == 1
    assert script.count("if (only && named && !inSight(named)) {") == 1
    # the page of the player: the show is opened among the others, the word leaves the address
    assert 'var linkedShow = inPage ? "" : nameKey(query.get("show"));' in script
    assert 'withoutWord(window.location.search, "show") +' in script
    opened = part(script, "if (ok && linkedShow) {", "if (ok && asked.episode !== null) {")
    assert 'state.view = "shows";\n          state.show = linkedShow;' in opened


def test_inside_the_app_the_back_key_of_a_phone_is_taken_once_while_something_plays():
    script = web("player.js")
    # the rule by itself: in the app, on an Android phone, while something plays, one at a time
    assert 'return !!inApp && device === "android" && !!playing && !holds && !!may;' in script
    assert "takesBack: takesBack," in script
    # the page of the player itself, where the browser hands a page such a key
    assert 'var canStay = alone && typeof window.CloseWatcher === "function";' in script
    hold = part(script, "function holdBack() {", "function letBack() {")
    assert "var may = canStay && !state.backTaken;" in hold
    assert "if (!takesBack(installed(), handheld, state.wantPlay, !!state.stays, may)) {" in hold
    assert script.count("new window.CloseWatcher()") == 1
    # the key that was taken: the app stays, and a note says what the next one does
    taken = part(hold, 'watcher.addEventListener("close"', "state.stays = watcher;")
    assert "state.stays = null;" in taken and "state.backTaken = true;" in taken
    assert taken.index("if (state.wantPlay) {") < taken.index("sayStay();")
    assert "setStatus" not in taken
    assert 'back_stays: "Still playing",' in script
    assert 'back_again: "Back once more closes the app.",' in script
    # the note is no line of the player: a layer above the page, and none that
    # the Back key is asked for - the next key closes the app, as the note says
    say = part(script, "function sayStay() {", "function hushStay() {")
    assert 'note.setAttribute("popover", "manual");' in say
    assert 'note.setAttribute("role", "status");' in say
    assert say.index("state.text.back_stays;") < say.index("note.showPopover();")
    assert say.index('note.setAttribute("data-open", "");') < say.index(
        "note.showPopover();"
    )
    # a browser without such a layer says it in the player
    refused = say[say.index("} catch (error) {") :]
    assert 'note.removeAttribute("data-open");' in refused
    assert "setStatus(state.text.back_stays + \". \" + state.text.back_again, true);" in refused
    # it goes by itself, and at once when what it says holds no longer
    assert "state.stayTimer = window.setTimeout(hushStay, PASSING_MS);" in say
    hush = part(script, "function hushStay() {", "// ---- from one episode to the next")
    assert "window.clearTimeout(state.stayTimer);" in hush
    assert hush.index('note.removeAttribute("data-open");') < hush.index(
        "note.hidePopover();"
    )
    # in the colour of the station, not to be seen while it is not said
    style = web("player.css")
    looks = part(style, ".rr .rr-stay {", ".rr .rr-stay:not([data-open]) {")
    assert "position: fixed;" in looks
    assert "background: var(--rr-accent);" in looks
    assert "color: var(--rr-on-accent);" in looks
    hidden = part(style, ".rr .rr-stay:not([data-open]) {", ".rr-stay-sign {")
    assert "display: none;" in hidden
    # who wants no movement gets none
    still = style[style.index("/* without movement the bars stand") :]
    still = still[: still.index("/* Who can have the player as an app")]
    assert "@media (prefers-reduced-motion: reduce) {" in still
    assert ".rr .rr-stay,\n  .rr-stay-sign span {\n    animation: none;" in still
    # asked for when play begins, and after a key was taken only once the page is touched
    start = part(script, "function startPlaying() {", "function stopPlaying() {")
    assert start.index("state.wantPlay = true;") < start.index("holdBack();")
    reach = part(script, "function reach(event) {", "function sayStay() {")
    assert reach.index("state.backTaken = false;") < reach.index("hushStay();")
    assert reach.index("hushStay();") < reach.index("holdBack();")
    # on a keyboard the key that asks to close is no touch: it is not taken twice in a row
    assert reach.index(
        'if (event && event.type === "keydown" && event.key === "Escape") {'
    ) < reach.index("state.backTaken = false;")
    assert "root.addEventListener(name, reach, { capture: true, passive: true });" in script
    # the keys of a headset and the card of the system are no touch of the page
    keys = part(script, "function tellSystem(", "function drop(")
    assert "reach();" not in keys
    # nothing plays any more: the key is given back, without a word
    let = part(script, "function letBack() {", "function reach(event) {")
    assert "watcher.destroy();" in let and "setStatus" not in let
    assert "hushStay();" in let
    controls = part(script, "function renderControls() {", "function renderMessage() {")
    assert controls.index("if (!state.wantPlay) {") < controls.index("letBack();")
    unload = part(script, "function unload() {", "function use(")
    assert "letBack();" in unload
    # the history of the page stays as it is: nothing is written into it for the key
    assert "pushState" not in script


def test_on_an_iphone_or_ipad_the_question_shows_the_way_of_that_browser():
    """No browser there hands a page a question; each has the entry elsewhere, or not at all."""
    script = web("player.js")
    # the rule by itself: Brave has no such entry, another browser has it in its share menu,
    # Safari in its bar - at the top on an iPad, at the bottom on an iPhone
    rule = part(script, "function iosWay(agent, tablet, brave) {", "\n  }\n")
    assert 'if (brave || /\\bBrave\\b/.test(says)) {\n      return "none";' in rule
    assert rule.index('return "none";') < rule.index('return "share";')
    assert rule.index('return "share";') < rule.index('return "pad";')
    assert 'return Number(version[1]) >= 26 ? "phone-end" : "phone";' in rule
    assert "iosWay: iosWay," in script
    # an iPad says of itself that it is a Mac; Brave says what Safari says, but for one sign
    assert 'navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);' in script
    assert (
        'var homeWay = handheld === "ios" ? iosWay(agent, tablet, !!navigator.brave) : "";'
        in script
    )
    # three steps with the signs that browser draws, and what to do where the entry is missing
    way = part(script, "function showWay(way) {", "function showOffer(")
    assert "offerSteps.hidden = !way || none;" in way
    assert "[first, text.install_step_2, text.install_step_3].forEach(function (step) {" in way
    assert "offerElse.textContent = text.install_else;" in way
    signs = part(script, "function withSigns(node, sentence) {", "function showWay(way) {")
    assert "var sign = icon(WAY_SIGNS[piece]);" in signs
    assert 'var WAY_SIGNS = { share: "share_out", add: "home_add", dots: "dots" };' in script
    # a sign is a picture for the eye: a screen reader reads the word beside it
    drawn = part(script, "function icon(name) {", "return svg;")
    assert 'svg.setAttribute("aria-hidden", "true");' in drawn
    # the arrow: only where the place of the bar is known - Safari
    assert 'var WAY_POINTS = { pad: "up", phone: "down", "phone-end": "down-end" };' in script
    assert 'offer.setAttribute("data-point", point);' in way
    assert 'offer.removeAttribute("data-point");' in way
    assert "offerPoint.hidden = !point;" in way
    # a browser that cannot do it: the way through Safari, and the address to take along
    assert "offerCopy.hidden = !none;" in way
    assert "withSigns(offerWay, text.install_none);" in way
    copy = part(script, 'offerCopy.addEventListener("click"', 'offer.addEventListener("close"')
    assert "if (!isAnswer(state.offeredAt, Date.now())) {" in copy
    assert "navigator.clipboard.writeText(folder).then(done, shown);" in copy
    # where nothing can be copied the address is shown
    assert "state.address = folder;" in copy
    assert "offerElse.textContent = fill(text.install_address, { url: state.address });" in way
    # the entry among the buttons opens that question again; elsewhere it names the menu
    click = part(script, 'install.addEventListener("click"', 'offerYes.addEventListener("click"')
    assert click.index('if (handheld === "ios") {') < click.index("state.offer = true;")
    assert 'state.hint = state.hint ? "" : state.text.install_menu;' in click
    assert "install_ios" not in script
    # drawn anew when the programme brings another language
    loaded = part(script, "state.text = TEXT[document_.language];", "state.clock = ")
    assert 'state.wayDrawn = "";' in loaded
    for language, words in texts().items():
        for key in ("install_pad_1", "install_phone_1", "install_share_1", "install_none"):
            assert "{share}" in words[key], (language, key)
        assert "{add}" in words["install_step_2"], language
        assert words["install_step_3"] and words["install_copy"], language
        assert words["install_copied"], language
        assert "Safari" in words["install_else"] and "Safari" in words["install_none"], language
        assert "Brave" in words["install_none"], language
        assert "{url}" in words["install_address"], language
    style = web("player.css")
    # Safari of an iPad has its bar at the top: the sheet hangs below it, the arrow first
    top = part(style, '.rr .rr-offer[data-point="up"] {', "}")
    assert (
        "margin: calc(var(--rr-pad) + env(safe-area-inset-top, 0px)) var(--rr-pad) auto auto;"
        in top
    )
    first = part(style, '.rr-offer[data-point="up"] .rr-offer-point {', "}")
    assert "order: -1;" in first and "animation-name: rr-point-up;" in first
    assert ".rr .rr-sign {" in style and ".rr-offer-steps li::before {" in style
    # who wants no movement gets an arrow that stands
    still = style[style.index("@keyframes rr-point-down {") :]
    assert "@media (prefers-reduced-motion: reduce) {\n  .rr-offer-point {" in still
    assert "animation: none;" in part(still, ".rr-offer-point {", "}")
