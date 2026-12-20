"""Counting from the access log, and the page with the sums."""

from __future__ import annotations

import gzip
import json
import os
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import NOW
from helpers import at

from rastarewind import publish, report, stats
from rastarewind.config import Config, ConfigError, Stats, parse_config
from rastarewind.store import Store

FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0"
PHONE = "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36"
ONE, TWO = "a" * 32 + ".mp3", "b" * 32 + ".mp3"
OLD_CUT = "c" * 32 + ".mp3"
#: the files of the tests: an hour of audio in 3,600,000 bytes, 1000 bytes a second
SECOND = 1000


class Site:
    """A data folder with two published episodes and an access log."""

    def __init__(self, folder: Path) -> None:
        self.log = folder / "web" / "access.log"
        self.log.parent.mkdir()
        self.log.write_bytes(b"")
        self.cfg = Config(data_dir=folder / "data", stats=Stats(access_log=self.log, keep_days=30))
        self.cfg.data_dir.mkdir()
        store = Store(self.cfg.db_path)
        store.apply_programme(
            [{"id": 1, "name": "Morning Show"}, {"id": 2, "name": "Rock & <Roll>"}],
            [
                self.episode(10, 1, at(6), at(7)),
                self.episode(11, 2, at(8), at(9)),
            ],
            at(0),
            at(23),
        )
        for episode_id, name in ((10, ONE), (11, TWO)):
            row = store.episode(episode_id)
            store.save_publication(
                episode_id,
                state=publish.PUBLISHED,
                token=name[:32],
                ext="mp3",
                starts_utc=row["starts_utc"],
                ends_utc=row["ends_utc"],
                duration=3600.0,
                bytes=3600 * SECOND,
                updated_utc=row["ends_utc"],
            )
        store.close()

    @staticmethod
    def episode(episode_id, show_id, starts, ends) -> dict:
        return {
            "id": episode_id,
            "show_id": show_id,
            "starts_utc": starts.isoformat(),
            "ends_utc": ends.isoformat(),
            "local_day": "2026-06-05",
            "utc_offset": 60,
        }

    def add(self, *lines: str) -> None:
        with open(self.log, "ab") as handle:
            for line in lines:
                handle.write(line.encode("utf-8") + b"\n")

    def count(self, now=at(10, 10)) -> stats.Counted:
        store = Store(self.cfg.db_path)
        try:
            return stats.count(self.cfg, store, now)
        finally:
            store.close()

    def sums(self, query: str) -> list[tuple]:
        db = sqlite3.connect(self.cfg.stats_path)
        try:
            return [tuple(row) for row in db.execute(query)]
        finally:
            db.close()

    def plays(self) -> list[tuple]:
        return self.sums("SELECT day, episode_id, plays, round(seconds), mobile FROM play_day")


def line(
    moment, uri, size=0, client="192.168.1.0", agent=FIREFOX, status=206, method="GET", took=0.0
):
    return json.dumps(
        {
            "level": "info",
            "ts": moment.timestamp(),
            "msg": "handled request",
            "request": {
                "remote_ip": client,
                "client_ip": client,
                "method": method,
                "host": "rewind.example.org",
                "uri": uri,
                "headers": {"User-Agent": [agent], "Range": ["bytes=0-"]},
            },
            "duration": took,
            "size": size,
            "status": status,
        }
    )


@pytest.fixture
def site(tmp_path) -> Site:
    return Site(tmp_path)


# -- what a play is ----------------------------------------------------------------------


def test_a_play_counts_once_it_is_half_a_minute_of_audio(site):
    site.add(line(at(10), "/" + ONE, 20 * SECOND))
    got = site.count()
    assert (got.lines, got.audio, got.plays) == (1, 1, 0)
    assert site.plays() == []
    site.add(line(at(10, 1), "/" + ONE, 25 * SECOND))
    assert site.count().plays == 1
    assert site.plays() == [("2026-06-05", 10, 1, 45.0, 0)]


def test_what_is_fetched_later_adds_time_not_plays(site):
    site.add(line(at(10), "/" + ONE, 60 * SECOND))
    site.count()
    site.add(line(at(10, 5), "/" + ONE, 300 * SECOND), line(at(10, 20), "/" + ONE, 600 * SECOND))
    assert site.count().plays == 0
    assert site.plays() == [("2026-06-05", 10, 1, 960.0, 0)]


def test_a_play_is_never_longer_than_its_episode(site):
    # jumping back fetches the same audio twice
    site.add(line(at(10), "/" + ONE, 3000 * SECOND), line(at(10, 5), "/" + ONE, 3000 * SECOND))
    site.count()
    assert site.plays() == [("2026-06-05", 10, 1, 3600.0, 0)]


def test_a_pause_of_more_than_half_an_hour_begins_another_play(site):
    site.add(
        line(at(10), "/" + ONE, 60 * SECOND),
        line(at(10, 29), "/" + ONE, 60 * SECOND),
        line(at(11), "/" + ONE, 60 * SECOND),
    )
    assert site.count(at(11, 5)).plays == 2
    assert site.plays() == [("2026-06-05", 10, 2, 180.0, 0)]
    assert site.sums("SELECT hour, plays FROM hour_day ORDER BY hour") == [(11, 1), (12, 1)]


def test_a_play_begins_when_its_first_request_began(site):
    # the web server writes a request down when it has ended: 25 minutes after it began
    site.add(
        line(at(11, 10), "/" + ONE, 1500 * SECOND, took=1500.0),
        # this one began 20 minutes after the first had ended, and took 20 minutes
        line(at(11, 50), "/" + ONE, 600 * SECOND, took=1200.0),
        line(at(12, 10), "/" + TWO, 60 * SECOND, took=-5.0),
    )
    assert site.count(at(12, 15)).plays == 2
    day = "2026-06-05"
    assert sorted(site.plays()) == [(day, 10, 1, 2100.0, 0), (day, 11, 1, 60.0, 0)]
    assert site.sums("SELECT hour, plays FROM hour_day ORDER BY hour") == [(11, 1), (13, 1)]


def test_devices_episodes_and_phones(site):
    site.add(
        line(at(10), "/" + ONE, 60 * SECOND),
        line(at(10, 1), "/" + TWO, 90 * SECOND),
        line(at(10, 2), "/" + ONE, 60 * SECOND, client="192.168.1.0", agent=PHONE),
        line(at(10, 3), "/" + ONE, 60 * SECOND, client="192.168.1.2"),
    )
    assert site.count().plays == 4
    assert sorted(site.plays()) == [("2026-06-05", 10, 3, 180.0, 1), ("2026-06-05", 11, 1, 90.0, 0)]
    # three devices listened: one of them to two episodes
    assert site.sums("SELECT day, visitors, listeners FROM day") == [("2026-06-05", 0, 3)]


def test_a_replaced_file_goes_on_with_the_play_of_its_episode(site):
    store = Store(site.cfg.db_path)
    store.db.execute(
        "INSERT INTO superseded (name, episode_id, remove_utc) VALUES (?, 10, ?)",
        (OLD_CUT, at(13).isoformat()),
    )
    store.db.commit()
    store.close()
    site.add(line(at(10), "/" + OLD_CUT, 40 * SECOND), line(at(10, 5), "/" + ONE, 40 * SECOND))
    assert site.count().plays == 1
    assert site.plays() == [("2026-06-05", 10, 1, 80.0, 0)]


def test_what_is_left_out(site):
    site.add(
        line(at(10), "/" + ONE, 60 * SECOND, agent="curl/8.9.1"),
        line(at(10), "/" + ONE, 60 * SECOND, agent="Mozilla/5.0 (compatible; ExampleBot/2.1)"),
        line(at(10), "/" + ONE, 60 * SECOND, agent="Mozilla/5.0 HeadlessChrome/140.0"),
        line(at(10), "/" + ONE, 60 * SECOND, agent=""),
        line(at(10), "/" + ONE, 60 * SECOND, method="HEAD"),
        line(at(10), "/" + ONE, 0, status=304),
        line(at(10), "/" + ONE, 500, status=404),
        line(at(10), "/" + "d" * 32 + ".mp3", 60 * SECOND),
        line(at(10), "/player.js", 60 * SECOND, status=200),
        line(at(10), "/.env", 60 * SECOND, status=404),
        "this is no JSON",
        json.dumps({"ts": "soon", "request": 7}),
    )
    got = site.count()
    assert (got.lines, got.audio, got.plays, got.unreadable) == (12, 0, 0, 2)
    assert got.problems == ["2 line(s) of the access log are no JSON"]
    assert site.plays() == [] and site.sums("SELECT * FROM day") == []


def test_the_day_is_that_of_the_station(site):
    # 23:30 UTC is half past midnight where the station is an hour ahead
    site.add(
        line(at(23, 30), "/" + ONE, 60 * SECOND),
        line(at(22, 30), "/programme.json", 4000, status=200),
        line(at(23, 30), "/programme.json", 0, status=304),
        line(at(23, 31), "/programme.json?x=1", 4000, status=200, client="192.168.1.9"),
        line(at(23, 32), "/programme.json", 300, status=404, client="192.168.1.8"),
    )
    site.count(at(23, 40))
    assert site.plays() == [("2026-06-06", 10, 1, 60.0, 0)]
    assert site.sums("SELECT hour FROM hour_day") == [(0,)]
    assert site.sums("SELECT day, visitors, listeners FROM day ORDER BY day") == [
        ("2026-06-05", 1, 0),
        ("2026-06-06", 2, 1),
    ]


# -- what is kept ----------------------------------------------------------------------------


def test_nothing_that_names_a_device_is_written_and_the_keys_go_after_a_day(site):
    site.add(
        line(at(10), "/" + ONE, 60 * SECOND, client="192.168.1.77", agent=PHONE),
        line(at(10), "/programme.json", 4000, status=200, client="192.168.1.77", agent=PHONE),
    )
    site.count(at(12))
    assert len(site.sums("SELECT * FROM device_day")) == 2
    held = site.cfg.stats_path.read_bytes()
    assert b"192.168.1.77" not in held and b"Android" not in held and b"Mozilla" not in held
    # the play ends, the day after passes: numbers stay, keys are gone
    site.count(at(12) + timedelta(days=1))
    assert site.sums("SELECT * FROM open_play") == []
    assert len(site.sums("SELECT * FROM device_day")) == 2
    site.count(at(12) + timedelta(days=2))
    assert site.sums("SELECT * FROM device_day") == []
    assert site.sums("SELECT day, visitors, listeners FROM day") == [("2026-06-05", 1, 1)]
    assert site.plays() == [("2026-06-05", 10, 1, 60.0, 1)]


def test_sums_older_than_the_station_keeps_them_are_dropped(site):
    site.add(line(at(10), "/" + ONE, 60 * SECOND))
    site.count(at(12))
    site.count(at(12) + timedelta(days=30))
    assert len(site.plays()) == 1
    site.count(at(12) + timedelta(days=31))
    assert site.plays() == [] and site.sums("SELECT * FROM day") == []
    assert site.sums("SELECT * FROM episode") == []


def test_a_newer_layout_of_the_sums_is_refused(site):
    site.count()
    db = sqlite3.connect(site.cfg.stats_path)
    db.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    db.commit()
    db.close()
    with pytest.raises(stats.StatsError, match="layout 99"):
        site.count()


# -- reading the log ---------------------------------------------------------------------------


def test_every_line_is_read_once(site):
    site.add(line(at(10), "/" + ONE, 60 * SECOND))
    assert site.count().lines == 1
    assert site.count().lines == 0
    site.add(line(at(10, 5), "/" + ONE, 60 * SECOND))
    assert site.count().lines == 1
    assert site.plays() == [("2026-06-05", 10, 1, 120.0, 0)]


def test_a_line_that_is_still_being_written_waits(site):
    whole = line(at(10), "/" + ONE, 60 * SECOND)
    site.add(line(at(9), "/programme.json", 100, status=200))
    with open(site.log, "ab") as handle:
        handle.write(whole[:80].encode("utf-8"))
    assert site.count().lines == 1
    with open(site.log, "ab") as handle:
        handle.write(whole[80:].encode("utf-8") + b"\n")
    got = site.count()
    assert (got.lines, got.plays, got.unreadable) == (1, 1, 0)


@pytest.mark.parametrize("packed", [False, True])
def test_a_log_that_was_rolled_over_is_read_to_its_end_first(site, packed):
    site.add(line(at(10), "/" + ONE, 20 * SECOND))
    site.count()
    # the web server writes two more lines, rolls the file over and begins a new one
    site.add(line(at(10, 1), "/" + ONE, 20 * SECOND), line(at(10, 2), "/" + ONE, 20 * SECOND))
    rolled = site.log.with_name("access-2026-06-05T10-03-00.000.log")
    os.replace(site.log, rolled)
    if packed:
        with gzip.open(str(rolled) + ".gz", "wb") as handle:
            handle.write(rolled.read_bytes())
        rolled.unlink()
    # an older one lies there too and must not be read again
    site.log.with_name("access-2026-06-04T10-00-00.000.log").write_text(
        line(at(9), "/" + TWO, 900 * SECOND) + "\n", encoding="utf-8"
    )
    site.log.write_bytes(b"")
    site.add(line(at(10, 4), "/" + ONE, 20 * SECOND))
    got = site.count()
    assert (got.lines, got.plays) == (3, 1)
    assert site.plays() == [("2026-06-05", 10, 1, 80.0, 0)]
    assert site.count().lines == 0


def test_a_log_that_was_emptied_is_read_from_its_beginning(site):
    site.add(line(at(10), "/" + ONE, 60 * SECOND), line(at(10, 1), "/" + ONE, 60 * SECOND))
    site.count()
    site.log.write_bytes(b"")
    assert site.count().lines == 0
    site.add(line(at(10, 2), "/" + TWO, 60 * SECOND))
    assert site.count().lines == 1
    assert sorted(site.plays()) == [("2026-06-05", 10, 1, 120.0, 0), ("2026-06-05", 11, 1, 60.0, 0)]


def test_a_log_that_is_not_there_is_an_error_and_counts_nothing(site):
    site.log.unlink()
    with pytest.raises(stats.StatsError, match="the access log cannot be read"):
        site.count()


# -- the sums for a report -------------------------------------------------------------------------


def test_the_summary_has_every_day_and_the_plays(site):
    site.add(
        line(at(10), "/" + ONE, 3600 * SECOND, agent=PHONE),
        line(at(10), "/" + TWO, 1800 * SECOND),
        line(at(10), "/programme.json", 4000, status=200),
    )
    site.count(at(12))
    sums = stats.summary(site.cfg, at(12) + timedelta(days=2))
    assert (sums["first_day"], sums["last_day"]) == ("2026-05-09", "2026-06-07")
    assert (sums["since"], sums["utc_offset"]) == ("2026-06-05", 60)
    assert len(sums["days"]) == 30
    assert sums["days"][-3] == {
        "day": "2026-06-05", "plays": 2, "seconds": 5400, "mobile": 1, "listeners": 2,
        "visitors": 1,
    }
    assert sums["days"][-1]["plays"] == 0
    assert [(p["episode_id"], p["show_id"], p["show"], p["plays"]) for p in sums["plays"]] == [
        (10, 1, "Morning Show", 1),
        (11, 2, "Rock & <Roll>", 1),
    ]
    assert sums["hours"][11] == 2 and sum(sums["hours"]) == 2


# -- the file the studio may fetch ------------------------------------------------------------


def test_the_file_for_the_studio_has_numbers_and_ids_and_no_names(site):
    site.add(
        line(at(10), "/" + ONE, 3600 * SECOND, agent=PHONE),
        line(at(10), "/" + TWO, 1800 * SECOND),
        line(at(10), "/programme.json", 4000, status=200),
    )
    site.count(at(12))
    sums = stats.summary(site.cfg, at(12) + timedelta(days=2))
    target = stats.write_for_studio(site.cfg, sums)
    assert target == site.cfg.inbox_dir / "outbox" / "stats.json"
    assert [entry.name for entry in target.parent.iterdir()] == ["stats.json"]
    text = target.read_text(encoding="utf-8")
    assert "Morning Show" not in text and "Roll" not in text
    held = json.loads(text)
    assert (held["format"], held["version"]) == ("rastarewind-stats", 1)
    assert (held["counted_since"], held["first_day"], held["last_day"]) == (
        "2026-06-05", "2026-06-05", "2026-06-07",
    )
    assert held["utc_offset"] == 60
    assert held["rules"] == {"play_gap_seconds": 1800, "play_min_seconds": 30}
    # the days since the counting began, every one of them
    assert [day["day"] for day in held["days"]] == ["2026-06-05", "2026-06-06", "2026-06-07"]
    assert held["days"][0] == {
        "day": "2026-06-05", "plays": 2, "seconds": 5400, "mobile_plays": 1, "listeners": 2,
        "visitors": 1,
    }
    assert held["episodes"] == [
        {
            "day": "2026-06-05", "episode_id": 10, "show_id": 1,
            "starts": "2026-06-05T06:00:00.000Z", "plays": 1, "seconds": 3600,
        },
        {
            "day": "2026-06-05", "episode_id": 11, "show_id": 2,
            "starts": "2026-06-05T08:00:00.000Z", "plays": 1, "seconds": 1800,
        },
    ]
    assert len(held["hours"]) == 24 and held["hours"][11] == 2


def test_the_file_for_the_studio_goes_when_the_station_stops_handing_it_out(site):
    site.count()
    target = stats.write_for_studio(site.cfg, stats.summary(site.cfg, at(12)))
    stats.remove_for_studio(site.cfg)
    assert not target.exists() and not target.parent.exists()
    stats.remove_for_studio(site.cfg)  # nothing there: nothing to do
    # what else lies in the folder is not ours to remove
    stats.write_for_studio(site.cfg, stats.summary(site.cfg, at(12)))
    (target.parent / "other.txt").write_text("x", encoding="utf-8")
    stats.remove_for_studio(site.cfg)
    assert [entry.name for entry in target.parent.iterdir()] == ["other.txt"]


def test_the_counting_began_with_the_first_day_the_log_had(site):
    site.add(line(at(10), "/" + ONE, 60 * SECOND))
    site.count(at(12) + timedelta(days=3))
    sums = stats.summary(site.cfg, at(12) + timedelta(days=3))
    assert sums["since"] == "2026-06-05"
    assert [day["day"] for day in stats.for_studio(sums)["days"]][0] == "2026-06-05"


def test_age_in_days():
    assert stats.age_in_days("2026-06-07", "2026-06-05") == 2
    assert stats.age_in_days("2026-06-05", "2026-06-05") == 0
    assert stats.age_in_days("2026-06-04", "2026-06-05") == 0
    assert stats.age_in_days("soon", "2026-06-05") == 0


# -- the page ----------------------------------------------------------------------------


def test_the_page_shows_the_sums_and_writes_names_as_text(site):
    site.add(line(at(10), "/" + ONE, 3600 * SECOND), line(at(10), "/" + TWO, 1800 * SECOND))
    site.count(at(12))
    page = report.render(stats.summary(site.cfg, at(12)), "en", "Example <b>Radio</b>")
    assert "<title>Example &lt;b&gt;Radio&lt;/b&gt; – Listen again: who listened</title>" in page
    assert "Rock &amp; &lt;Roll&gt;" in page and "<Roll>" not in page
    assert "Morning Show" in page and "Plays per day, last 30 days" in page
    # one file that needs nothing else: no script, nothing fetched
    assert "<script" not in page and "http" not in page.replace("http-equiv", "")
    assert "default-src 'none'" in page
    assert page.count("<svg") == 5 and page.count("<details>") == 5
    german = report.render(stats.summary(site.cfg, at(12)), "de")
    assert "Wiedergaben pro Tag, letzte 30 Tage" in german and "1,5" in german


def test_the_page_says_when_nothing_was_counted(site):
    site.count()
    assert "Nothing has been counted yet." in report.render(stats.summary(site.cfg, at(12)), "en")


def test_the_page_is_written_beside_the_public_folder_not_into_it(site):
    site.count()
    target = report.write(site.cfg, stats.summary(site.cfg, at(12)), "Example Radio")
    assert target == site.cfg.data_dir / "report" / "index.html" and target.is_file()
    assert site.cfg.public_dir not in target.parents
    assert [entry.name for entry in target.parent.iterdir()] == ["index.html"]


def test_ticks_are_round():
    assert report._ticks(0, True) == [0, 1]
    assert report._ticks(1, True) == [0, 1]
    assert report._ticks(3, True) == [0, 1, 2, 3]
    assert report._ticks(38, True) == [0, 10, 20, 30, 40]
    assert report._ticks(5.2, False) == [0, 2, 4, 6]
    assert [round(tick, 1) for tick in report._ticks(0.4, False)] == [0, 0.1, 0.2, 0.3, 0.4]


# -- in a run ----------------------------------------------------------------------------


def test_a_run_counts_and_writes_the_page(world, tmp_path):
    log = tmp_path / "access.log"
    log.write_text(line(at(12, 9), "/programme.json", 100, status=200) + "\n", encoding="utf-8")
    result = world.run(stats=Stats(access_log=log))
    assert result.errors == [] and result.notes == []
    cfg = world.cfg()
    assert (cfg.report_dir / "index.html").is_file() and cfg.stats_path.is_file()
    # the page is not among what the web server serves to everybody
    assert not (cfg.public_dir / "report").exists()
    # the sums for the studio lie in the inbox, and the receiver knows the folder is ours
    held = json.loads((cfg.inbox_dir / "outbox" / "stats.json").read_text(encoding="utf-8"))
    assert held["format"] == "rastarewind-stats" and held["episodes"] == []
    again = world.run(stats=Stats(access_log=log))
    assert again.errors == [] and again.notes == []
    world.run(stats=Stats(access_log=log, studio_file=False))
    assert not (cfg.inbox_dir / "outbox").exists()


def test_what_was_heard_is_counted_before_its_episode_goes_offline(world, tmp_path):
    log = tmp_path / "access.log"
    log.write_bytes(b"")
    world.run(stats=Stats(access_log=log))
    name = world.online()[0]
    size = (world.cfg().public_dir / name).stat().st_size
    # the run that takes the episode offline is the one that reads these lines
    later = NOW + timedelta(days=60)
    log.write_text(line(later - timedelta(minutes=1), "/" + name, size) + "\n", encoding="utf-8")
    result = world.run(later, stats=Stats(access_log=log))
    assert world.online() == [] and result.notes == []
    db = sqlite3.connect(world.cfg().stats_path)
    try:
        assert db.execute("SELECT SUM(plays) FROM play_day").fetchone()[0] == 1
    finally:
        db.close()


def test_a_run_without_the_setting_counts_nothing(world):
    result = world.run()
    cfg = world.cfg()
    assert not cfg.stats_path.exists() and not cfg.report_dir.exists()
    assert not (cfg.inbox_dir / "outbox").exists() and result.notes == []


def test_the_file_for_the_studio_goes_when_the_counting_is_switched_off(world, tmp_path):
    log = tmp_path / "access.log"
    log.write_text(line(at(12, 9), "/programme.json", 100, status=200) + "\n", encoding="utf-8")
    world.run(stats=Stats(access_log=log))
    cfg = world.cfg()
    held = cfg.inbox_dir / "outbox" / "stats.json"
    assert held.is_file()
    # the section is taken out of the configuration: no setting says "remove it"
    result = world.run()
    assert not held.exists() and not held.parent.exists()
    assert result.errors == [] and result.notes == []
    # the sums and the page stay: they are the station's own, and the page says its day
    assert cfg.stats_path.is_file() and (cfg.report_dir / "index.html").is_file()
    assert world.run().notes == []


def test_a_file_for_the_studio_that_cannot_be_removed_is_a_note(world, tmp_path, monkeypatch):
    def held_open(cfg):
        raise stats.StatsError("the file for the studio cannot be removed: PermissionError")

    monkeypatch.setattr(stats, "remove_for_studio", held_open)
    result = world.run()
    assert result.notes == ["counting: the file for the studio cannot be removed: PermissionError"]
    assert result.errors == [] and result.ok


def test_a_log_that_cannot_be_read_is_a_note_and_the_run_is_good(world, tmp_path):
    result = world.run(stats=Stats(access_log=tmp_path / "missing.log"))
    assert result.notes == ["counting: the access log cannot be read: FileNotFoundError"]
    assert result.errors == [] and result.ok and result.published > 0
    assert json.loads(world.store().get_meta(publish.LAST_RUN))["notes"] == result.notes


# -- settings ----------------------------------------------------------------------------

DATA = "C:/rastarewind-data"
LOG = "C:/web/a.log"


def test_settings_of_the_counting():
    cfg = parse_config({"rastarewind": {"data_dir": DATA}})
    assert cfg.stats == Stats() and cfg.stats.access_log is None and cfg.stats.studio_file
    cfg = parse_config(
        {"rastarewind": {"data_dir": DATA}, "stats": {"access_log": LOG, "keep_days": 90}}
    )
    assert (cfg.stats.access_log, cfg.stats.keep_days) == (Path("C:/web/a.log"), 90)
    assert cfg.stats_path.parent == cfg.data_dir and cfg.report_dir.parent == cfg.data_dir
    for table, says in (
        ({"acces_log": "x"}, "unknown key in [stats]"),
        ({"access_log": "a.log"}, "absolute path"),
        ({"keep_days": 5}, "keep_days must be between"),
        ({"studio_file": "yes"}, "stats.studio_file must be true or false"),
    ):
        with pytest.raises(ConfigError) as caught:
            parse_config({"rastarewind": {"data_dir": DATA}, "stats": table})
        assert says in str(caught.value)
