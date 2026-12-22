"""The configuration file: defaults, limits, and no silent typing errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from rastarewind.config import App, ConfigError, load_config, parse_config

ROOT = Path(__file__).resolve().parents[1]
DATA = "C:/rastarewind-data" if Path("C:/").is_absolute() else "/var/lib/rastarewind"


def config(main: dict | None = None, exclude: dict | None = None):
    data = {"rastarewind": {"data_dir": DATA, **(main or {})}}
    if exclude is not None:
        data["exclude"] = exclude
    return parse_config(data)


def test_defaults_are_safe():
    cfg = config()
    assert cfg.enabled is False
    assert cfg.publish_days == 7
    assert cfg.raw_retention_days == 10
    assert cfg.min_audio_seconds == 60.0
    assert cfg.exclude_show_ids == frozenset()
    assert cfg.exclude_show_names == frozenset()
    assert (cfg.language, cfg.theme_css) == ("en", None)
    assert (cfg.layout, cfg.scheme) == ("schedule", "light")
    assert cfg.play_on_hours == 4
    assert cfg.upcoming_days == 30
    assert cfg.station_logo is None
    assert cfg.favicon is None


def test_folders_live_below_the_data_folder():
    cfg = config()
    for folder in (cfg.raw_dir, cfg.work_dir, cfg.public_dir, cfg.db_path, cfg.lock_path):
        assert folder.parent == cfg.data_dir
    assert len({cfg.raw_dir, cfg.work_dir, cfg.public_dir}) == 3


def test_values_are_taken_over():
    cfg = config(
        {
            "enabled": True,
            "publish_days": 14,
            "raw_retention_days": 20,
            "public_base_url": " https://rewind.example.org/audio/ ",
            "ffmpeg_dir": "C:/tools/ffmpeg",
            "min_audio_seconds": 30,
            "max_episodes_per_run": 2,
            "language": " DE ",
            "layout": " List ",
            "scheme": "AUTO",
            "play_on_hours": 0,
            "upcoming_days": 7,
            "theme_css": DATA + "/station.css",
            "station_logo": " " + DATA + "/theme/Logo.PNG ",
            "favicon": " " + DATA + "/theme/Tab.WebP ",
        },
        {"show_ids": [3, 7], "show_names": ["Morning Show"]},
    )
    assert cfg.enabled is True
    assert (cfg.publish_days, cfg.raw_retention_days, cfg.max_episodes_per_run) == (14, 20, 2)
    assert cfg.public_base_url == "https://rewind.example.org/audio/"
    assert cfg.min_audio_seconds == 30.0
    assert cfg.exclude_show_ids == {3, 7}
    assert (cfg.language, cfg.theme_css) == ("de", Path(DATA + "/station.css"))
    assert (cfg.layout, cfg.scheme) == ("list", "auto")
    assert cfg.play_on_hours == 0
    assert cfg.upcoming_days == 7
    assert cfg.station_logo == Path(DATA + "/theme/Logo.PNG")
    assert cfg.favicon == Path(DATA + "/theme/Tab.WebP")


def test_exclusion_by_id_and_by_name():
    cfg = config(exclude={"show_ids": [3], "show_names": ["  Morning Show "]})
    assert cfg.is_excluded(3, "Anything")
    assert cfg.is_excluded(9, "morning show")
    assert cfg.is_excluded(9, " MORNING SHOW  ")
    assert not cfg.is_excluded(9, "Morning Show Extra")
    assert not cfg.is_excluded(9, "")
    assert not cfg.is_excluded(9, None)


def test_empty_names_exclude_nothing():
    cfg = config(exclude={"show_names": ["", "   "]})
    assert not cfg.is_excluded(1, "")
    assert not cfg.is_excluded(1, "   ")


@pytest.mark.parametrize(
    "data",
    [
        {"rastarewind": {"data_dir": DATA, "enabeld": True}},
        {"rastarewind": {"data_dir": DATA}, "exclude": {"show_name": ["Morning Show"]}},
        {"rastarewind": {"data_dir": DATA}, "exclude": {"shows": [1]}},
        {"rastarewind": {"data_dir": DATA}, "excluded": {"show_ids": [1]}},
        {"rastarewind": {"data_dir": DATA}, "exclude": [1, 2]},
    ],
)
def test_unknown_keys_are_refused(data):
    with pytest.raises(ConfigError):
        parse_config(data)


@pytest.mark.parametrize(
    "main",
    [
        {"data_dir": ""},
        {"data_dir": "relative/folder"},
        {"data_dir": 5},
        {"enabled": "yes"},
        {"enabled": 1},
        {"publish_days": 0},
        {"publish_days": 31},
        {"publish_days": 7.5},
        {"publish_days": "7"},
        {"publish_days": True},
        {"raw_retention_days": 0},
        {"min_audio_seconds": 0},
        {"max_episodes_per_run": 0},
        {"public_base_url": 5},
        {"ffmpeg_dir": ["C:/tools"]},
        {"language": "fr"},
        {"language": ""},
        {"language": 5},
        {"layout": "tiles"},
        {"layout": ""},
        {"layout": 1},
        {"scheme": "black"},
        {"scheme": True},
        {"play_on_hours": -1},
        {"play_on_hours": 25},
        {"play_on_hours": 2.5},
        {"play_on_hours": "4"},
        {"play_on_hours": True},
        {"upcoming_days": -1},
        {"upcoming_days": 61},
        {"upcoming_days": 1.5},
        {"upcoming_days": "30"},
        {"theme_css": "station.css"},
        {"theme_css": 5},
        {"station_logo": "logo.png"},
        {"station_logo": 5},
        # a drawing in lines is no picture ffmpeg makes smaller
        {"station_logo": DATA + "/logo.svg"},
        {"station_logo": DATA + "/logo"},
        {"favicon": "favicon.png"},
        {"favicon": 5},
        {"favicon": DATA + "/favicon.ico"},
        {"favicon": DATA + "/favicon.svg"},
    ],
)
def test_wrong_values_are_refused(main):
    with pytest.raises(ConfigError):
        config(main)


def test_the_app_is_off_unless_it_is_asked_for():
    cfg = config()
    assert cfg.app == App()
    assert cfg.app.enabled is False
    assert (cfg.app.name, cfg.app.icon) == ("", None)
    assert (cfg.app.colour, cfg.app.bars, cfg.app.layout) == ("#ffffff", "", "stage")
    assert cfg.app_dir.parent == cfg.public_dir
    # a section that says nothing changes nothing
    assert parse_config({"rastarewind": {"data_dir": DATA}, "app": {}}).app == App()


def test_values_of_the_app_are_taken_over():
    cfg = parse_config(
        {
            "rastarewind": {"data_dir": DATA},
            "app": {
                "enabled": True,
                "name": " Example Radio ",
                "icon": " " + DATA + "/theme/App.PNG ",
                "colour": " #0F766E ",
                "bars": " #000000 ",
                "layout": " List ",
            },
        }
    )
    assert cfg.app == App(
        enabled=True,
        name="Example Radio",
        icon=Path(DATA + "/theme/App.PNG"),
        colour="#0f766e",
        bars="#000000",
        layout="list",
    )
    # how the app lays itself out is not how the page does
    assert cfg.layout == "schedule"


@pytest.mark.parametrize(
    "table",
    [
        {"enabled": "yes"},
        {"enabled": 1},
        {"name": 5},
        {"name": "x" * 46},
        {"name": "two\nlines"},
        {"icon": "icon.png"},
        {"icon": 5},
        {"icon": DATA + "/icon.svg"},
        {"icon": DATA + "/icon"},
        {"colour": "teal"},
        {"colour": "#fff"},
        {"colour": "0f766e"},
        {"colour": "#0f766e80"},
        {"colour": 5},
        {"bars": "black"},
        {"bars": "#000"},
        {"bars": 0},
        {"layout": "tiles"},
        {"layout": 1},
        {"color": "#0f766e"},
        {"push": True},
        ["enabled"],
    ],
)
def test_wrong_values_of_the_app_are_refused(table):
    with pytest.raises(ConfigError):
        parse_config({"rastarewind": {"data_dir": DATA}, "app": table})


def test_data_dir_is_required():
    with pytest.raises(ConfigError):
        parse_config({"rastarewind": {}})
    with pytest.raises(ConfigError):
        parse_config({})


@pytest.mark.parametrize(
    "exclude",
    [
        {"show_ids": ["3"]},
        {"show_ids": [True]},
        {"show_ids": 3},
        {"show_ids": [1.5]},
        {"show_names": [3]},
        {"show_names": "Morning Show"},
    ],
)
def test_wrong_exclusions_are_refused(exclude):
    with pytest.raises(ConfigError):
        config(exclude=exclude)


def test_example_file_is_valid_and_switched_off():
    cfg = load_config(ROOT / "config" / "rastarewind.example.toml")
    assert cfg.enabled is False
    assert cfg.exclude_show_ids == frozenset()
    assert cfg.public_base_url.endswith("/")
    assert (cfg.language, cfg.theme_css) == ("en", None)
    assert (cfg.layout, cfg.scheme) == ("schedule", "light")
    assert cfg.play_on_hours == 4
    assert cfg.upcoming_days == 30
    assert cfg.station_logo is None
    assert cfg.favicon is None
    assert cfg.app == App()


def test_missing_or_broken_file(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.toml")
    broken = tmp_path / "broken.toml"
    broken.write_text("[rastarewind\nenabled = true", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(broken)


def test_inbox_lies_below_the_data_folder_unless_it_is_set():
    cfg = config()
    assert cfg.inbox is None
    assert cfg.inbox_dir == cfg.data_dir / "inbox"
    assert {cfg.rejected_dir.parent, cfg.extract_dir.parent} == {cfg.data_dir}
    cfg = config({"inbox_dir": DATA + "-inbox"})
    assert cfg.inbox_dir == Path(DATA + "-inbox")
    for wrong in ("relative/inbox", 5):
        with pytest.raises(ConfigError):
            config({"inbox_dir": wrong})
