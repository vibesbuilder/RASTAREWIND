"""The command line, end to end: load, run, status."""

from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import timedelta, timezone

import pytest
from conftest import RUNNING, SHOWS, A, B, C, episode_rows
from helpers import at

from rastarewind import publish, testdata
from rastarewind.__main__ import main
from rastarewind.store import Store


@pytest.fixture(autouse=True)
def close_log_files():
    yield
    log = logging.getLogger("rastarewind")
    for handler in list(log.handlers):
        handler.close()
        log.removeHandler(handler)


def write_config(tmp_path, enabled: bool = True, extra: str = "") -> str:
    data = (tmp_path / "data").as_posix()
    path = tmp_path / "rastarewind.toml"
    path.write_text(
        "[rastarewind]\n"
        f"enabled = {'true' if enabled else 'false'}\n"
        f'data_dir = "{data}"\n'
        'public_base_url = "https://rewind.example.org/audio/"\n'
        "min_audio_seconds = 10\n"
        "publish_days = 30\n"
        "raw_retention_days = 90\n" + extra,
        encoding="utf-8",
    )
    return str(path)


def test_wrong_configuration_is_exit_code_2(tmp_path, capsys):
    assert main(["run", "--config", str(tmp_path / "missing.toml")]) == 2
    path = write_config(tmp_path, extra="publsh_days = 3\n")
    assert main(["status", "--config", path]) == 2
    assert "publsh_days" in capsys.readouterr().err


def test_status_before_anything_ran(tmp_path, capsys):
    assert main(["status", "--config", write_config(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "switch:          on" in out
    assert "no state yet" in out


def test_run_with_nothing_to_do(tmp_path):
    path = write_config(tmp_path, enabled=False)
    assert main(["run", "--config", path]) == 0
    public = tmp_path / "data" / "public"
    assert (public / "index.html").is_file()
    # the player is there, and it is told that there is nothing to hear
    assert json.loads((public / "programme.json").read_text(encoding="utf-8"))["episodes"] == []
    assert (tmp_path / "data" / "log" / "rastarewind.log").is_file()


def test_status_tells_how_far_a_running_episode_is_online(tmp_path, world, short_step, capsys):
    world.programme(RUNNING)
    world.complete_until(at(12))
    world.run(now=at(12, 1))
    world.complete_until(at(12, 2, 30))
    world.run(now=at(12, 3))
    # the configuration of this test points at the data folder of the world
    assert main(["status", "--config", write_config(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "still running: published up to 2026-06-05T12:02:30.000Z" in out
    assert "replaced files:  1 still online" in out


@pytest.mark.skipif(os.name != "nt", reason="creation time can only be set on Windows")
def test_load_run_and_status(tmp_path, tones, capsys, monkeypatch):
    # recordings in the studio's layout, with the file times of recordings
    day = tmp_path / "recordings" / "2026-06-05"
    day.mkdir(parents=True)
    for name in (A, B, C):
        shutil.copyfile(tones[name].path, day / name)
        testdata.set_file_times(day / name, tones[name].start, tones[name].end)
    programme = tmp_path / "programme.json"
    programme.write_text(
        json.dumps(
            {
                "window": {"from_utc": at(11).isoformat(), "to_utc": at(13).isoformat()},
                "shows": SHOWS,
                "episodes": episode_rows(
                    {10: (1, at(11, 59), at(12, 1)), 11: (2, at(12, 2), at(12, 4, 30))}
                ),
            }
        ),
        encoding="utf-8",
    )
    config = write_config(tmp_path, extra="\n[exclude]\nshow_names = [\"example magazine\"]\n")
    # the test day lies in the past of the real clock; stand shortly after it
    monkeypatch.setattr("rastarewind.__main__.utc_now", lambda: at(12, 10))

    assert (
        main(
            ["dev-load", "--config", config, "--recordings", str(tmp_path / "recordings"),
             "--programme", str(programme)]
        )
        == 0
    )  # fmt: skip
    assert "3 noted" in capsys.readouterr().out

    assert main(["run", "--config", config]) == 0
    store = Store(tmp_path / "data" / "state.sqlite")
    rows = {row["episode_id"]: row for row in store.publications()}
    store.close()
    assert set(rows) == {10}  # the other show is excluded by name
    assert rows[10]["state"] == publish.PUBLISHED
    published = tmp_path / "data" / "public" / f"{rows[10]['token']}.mp3"
    assert published.is_file()

    assert main(["status", "--config", config]) == 0
    out = capsys.readouterr().out
    assert "published:       1" in out
    assert f"https://rewind.example.org/audio/{rows[10]['token']}.mp3" in out
    assert "Morning Show" in out
    assert "recordings:      3 file(s), 0 with a note" in out

    log = (tmp_path / "data" / "log" / "rastarewind.log").read_text(encoding="utf-8")
    assert "episode 10 published" in log
    assert "run done: 0 received, 1 published" in log


def deliver(tmp_path, tones):
    """Hours 13 and 14 of a studio two hours east of UTC, into the inbox of the data folder."""
    inbox = tmp_path / "data" / "inbox"
    zone = timezone(timedelta(hours=2))
    for name, number in ((A, 1), (B, 1), (C, 2)):
        tone = tones[name]
        testdata.deliver_part(inbox, tone.path, tone.start, tone.end, zone, number)
    testdata.deliver_cue(inbox, at(12), zone, [(B, 0.0), (C, 210.0)])
    episodes = [(10, 1, at(11, 59), at(12, 1)), (11, 2, at(12, 2), at(12, 4, 30))]
    testdata.deliver_extract(inbox, testdata.extract_of(at(13, 4), zone, SHOWS, episodes))
    return inbox


def test_delivery_run_and_status(tmp_path, tones, capsys, monkeypatch):
    config = write_config(tmp_path)
    inbox = deliver(tmp_path, tones)
    monkeypatch.setattr("rastarewind.__main__.utc_now", lambda: at(13, 5))

    assert main(["run", "--config", config]) == 0
    assert [path.name for path in inbox.iterdir()] == ["2026-06-05"]
    assert list((inbox / "2026-06-05").iterdir()) == []
    log = (tmp_path / "data" / "log" / "rastarewind.log").read_text(encoding="utf-8")
    assert "inbox: 3 recording(s) and 1 cue file(s) taken" in log
    assert "run done: 3 received, 2 published" in log

    assert main(["status", "--config", config]) == 0
    out = capsys.readouterr().out
    assert f"inbox:           {inbox}" in out
    assert "(not there)" not in out
    assert "recordings:      3 file(s), 0 with a note" in out
    assert "complete until:  2026-06-05T13:00:00.000Z" in out
    assert "data extract:    2026-06-05T13:04:00.000Z" in out
    assert "day at station:  2026-06-05, ends 2026-06-05T22:00:00.000Z" in out
    assert "published:       2" in out
    assert "refused files" not in out


def test_refused_delivery_is_exit_code_1_and_shows_in_the_status(
    tmp_path, tones, capsys, monkeypatch
):
    config = write_config(tmp_path, enabled=False)
    inbox = deliver(tmp_path, tones)
    monkeypatch.setattr("rastarewind.__main__.utc_now", lambda: at(13, 5))
    with open(inbox / "2026-06-05" / B, "ab") as handle:
        handle.write(b"more than the meta file says")

    assert main(["run", "--config", config]) == 1
    log = (tmp_path / "data" / "log" / "rastarewind.log").read_text(encoding="utf-8")
    assert f"ERROR {B}.meta.json refused: {B}: " in log
    assert main(["run", "--config", config]) == 0

    assert main(["status", "--config", config]) == 0
    out = capsys.readouterr().out
    assert f"refused files:   2 in {tmp_path / 'data' / 'rejected'}" in out
    assert "recordings:      2 file(s)" in out


def test_dev_load_reports_a_broken_programme(tmp_path, capsys):
    programme = tmp_path / "programme.json"
    programme.write_text("{}", encoding="utf-8")
    config = write_config(tmp_path)
    assert main(["dev-load", "--config", config, "--programme", str(programme)]) == 1
    assert "not a programme file" in capsys.readouterr().err


def test_a_run_leaves_the_notifier_its_file_and_status_names_the_ways(tmp_path, capsys):
    path = write_config(tmp_path, enabled=False)
    assert main(["run", "--config", path]) == 0
    kept = json.loads((tmp_path / "data" / "notify.json").read_text(encoding="utf-8"))
    assert kept["bad_runs"] == 0 and kept["alarms"] == {}
    assert main(["status", "--config", path]) == 0
    assert "nobody is told" in capsys.readouterr().out


def test_the_test_message_needs_a_way(tmp_path, capsys):
    assert main(["notify-test", "--config", write_config(tmp_path)]) == 1
    assert "no way to send a message" in capsys.readouterr().err


def test_the_test_message_says_what_went_wrong_without_the_secret(tmp_path, capsys):
    secret = tmp_path / "token.txt"
    secret.write_text("123456:secret-token\n", encoding="utf-8")
    extra = (
        "[notify.telegram]\n"
        f'token_file = "{secret.as_posix()}"\n'
        'chat_id = "-100123"\n'
        'api_url = "http://127.0.0.1:9"\n'  # nothing listens there
    )
    path = write_config(tmp_path, extra=extra)
    assert main(["notify-test", "--config", path]) == 1
    out = capsys.readouterr().out
    assert out.startswith("telegram: Telegram cannot be reached")
    assert "secret-token" not in out
    assert main(["status", "--config", path]) == 0
    assert "messages:        telegram" in capsys.readouterr().out


def test_a_run_counts_from_the_access_log_and_status_says_where_the_page_is(tmp_path, capsys):
    log = tmp_path / "access.log"
    log.write_text("", encoding="utf-8")
    path = write_config(tmp_path, enabled=False)
    assert main(["status", "--config", path]) == 0
    assert "counting:        off" in capsys.readouterr().out
    extra = f'[stats]\naccess_log = "{log.as_posix()}"\n'
    path = write_config(tmp_path, enabled=False, extra=extra)
    assert main(["run", "--config", path]) == 0
    page = tmp_path / "data" / "report" / "index.html"
    assert "Nothing has been counted yet." in page.read_text(encoding="utf-8")
    assert main(["status", "--config", path]) == 0
    out = capsys.readouterr().out
    assert "counting:        from" in out and str(page) in out
