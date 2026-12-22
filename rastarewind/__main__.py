"""
Command line::

    python -m rastarewind run      [--config FILE]
    python -m rastarewind status   [--config FILE]
    python -m rastarewind notify-test [--config FILE]
    python -m rastarewind push-serve  [--config FILE]
    python -m rastarewind push-test   [--config FILE]
    python -m rastarewind dev-load [--config FILE] [--recordings DIR] [--programme FILE]
                                   [--complete-until INSTANT]

Exit code: 0 fine, 1 something failed (see the log), 2 configuration wrong.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__, devload, notify, publish, push, pushserve, report, store as keys
from .config import DEFAULT_CONFIG, Config, ConfigError, load_config
from .store import Store
from .timeutil import from_iso, to_iso, utc_now


def _setup_logging(cfg: Config) -> None:
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime
    log = logging.getLogger("rastarewind")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    log.addHandler(console)
    folder = cfg.data_dir / "log"
    folder.mkdir(parents=True, exist_ok=True)
    to_file = RotatingFileHandler(
        folder / "rastarewind.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    to_file.setFormatter(formatter)
    log.addHandler(to_file)


def _run(cfg: Config) -> int:
    _setup_logging(cfg)
    log = logging.getLogger("rastarewind")
    try:
        result = publish.run_once(cfg, utc_now())
    except Exception:  # the log must say why a scheduled run ended
        log.exception("run aborted")
        notify.after_run(cfg, utc_now(), None)
        return 1
    if result.skipped:
        return 0
    log.info(
        "run done: %d received, %d published, %d without audio, %d failed, %d removed, "
        "%d expired, %d orphan(s), %d recording(s) deleted, %d waiting",
        result.received,
        result.published,
        result.no_audio,
        result.failed,
        result.removed,
        result.expired,
        result.swept,
        result.raw_deleted,
        result.waiting,
    )
    # after the work, and never in its way: who is told what
    notify.after_run(cfg, utc_now(), result)
    return 0 if result.ok else 1


def _status(cfg: Config) -> int:
    print(f"RASTAREWIND {__version__}")
    print(f"switch:          {'on' if cfg.enabled else 'off'}")
    print(f"data folder:     {cfg.data_dir}")
    inbox = "" if cfg.inbox_dir.is_dir() else "  (not there)"
    print(f"inbox:           {cfg.inbox_dir}{inbox}")
    if cfg.rejected_dir.is_dir():
        refused = sorted(entry.name for entry in cfg.rejected_dir.iterdir() if entry.is_file())
        if refused:
            print(f"refused files:   {len(refused)} in {cfg.rejected_dir}")
    ways = ", ".join(cfg.notify.channels)
    print(f"messages:        {ways or 'nobody is told (no way set up in [notify])'}")
    for name, since in notify.told_about(cfg).items():
        print(f"  told of: {name}, since {since}")
    _status_push(cfg)
    if cfg.stats.access_log is None:
        print("counting:        off (no access_log in [stats])")
    else:
        print(f"counting:        from {cfg.stats.access_log}")
        print(f"  the page with the sums: {cfg.report_dir / report.REPORT_NAME}")
    if not cfg.db_path.is_file():
        print("no state yet (nothing has run)")
        return 0
    store = Store(cfg.db_path)
    try:
        raw = store.raw_files()
        noted = [row for row in raw if row["note"]]
        print(f"recordings:      {len(raw)} file(s), {len(noted)} with a note")
        for row in noted:
            print(f"  {row['name']}: {row['note']}")
        print(f"complete until:  {store.get_meta(publish.COMPLETE_UNTIL) or '-'}")
        print(f"data extract:    {store.get_meta(keys.EXTRACT_GENERATED) or '-'}")
        day = store.get_meta(keys.STATION_DAY)
        if day:
            print(f"day at station:  {day}, ends {store.get_meta(keys.STATION_DAY_ENDS)}")
        print(f"episodes known:  {store.count_episodes()}")
        for state in (publish.PUBLISHED, publish.FAILED, publish.NO_AUDIO, publish.EXPIRED):
            rows = store.publications(state)
            print(f"{state + ':':<16} {len(rows)}")
            if state == publish.EXPIRED:
                continue
            for row in rows:
                episode = store.episode(row["episode_id"])
                show = store.show(episode["show_id"]) if episode else None
                line = f"  episode {row['episode_id']} ({show['name'] if show else '?'}) "
                line += f"{row['starts_utc']}"
                if state == publish.PUBLISHED:
                    line += f"  {row['duration']:.0f} s, {row['missing']:.0f} s missing"
                    line += f", until {row['expires_utc']}"
                    if row["covered_utc"] and row["covered_utc"] != row["ends_utc"]:
                        line += f"\n    still running: published up to {row['covered_utc']}"
                    line += f"\n    {cfg.public_base_url}{row['token']}.{row['ext']}"
                else:
                    line += f"  attempt {row['attempts']}: {row['message']}"
                print(line)
        replaced = store.superseded()
        if replaced:
            print(f"replaced files:  {len(replaced)} still online for who is listening")
        last = store.get_meta(publish.LAST_RUN)
        if last:
            summary = json.loads(last)
            print(f"last run:        {summary.get('at')}")
            for error in summary.get("errors") or []:
                print(f"  error: {error}")
            for note in summary.get("notes") or []:
                print(f"  note: {note}")
    finally:
        store.close()
    return 0


def _status_push(cfg: Config) -> None:
    if not cfg.push.enabled:
        print("devices:         nobody is told (off in [push])")
        return
    if not push.db_path(cfg).is_file():
        print("devices:         none yet")
        return
    with push.Devices(push.db_path(cfg)) as devices:
        unsure = devices.count_unsure()
        print(
            f"devices:         {devices.count() - unsure} are told, "
            f"{unsure} wait to be confirmed, "
            f"{devices.count_waiting()} message(s) on their way"
        )


def _push_test(cfg: Config) -> int:
    if not cfg.push.enabled:
        print("messages to devices are off ([push] in the configuration)", file=sys.stderr)
        return 1
    try:
        count, answer, why = push.send_test(cfg, utc_now())
    except push.PushError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"devices: {count}")
    if answer < 0:
        print("no device to send to: switch the messages on in the app of a phone first")
        return 1
    if answer == 0:
        print(f"the push service of the newest device cannot be reached ({why or 'no answer'})")
        return 1
    taken = 200 <= answer < 300
    print(f"the push service of the newest device answers {answer}: ", end="")
    print("sent" if taken else "not taken")
    return 0 if taken else 1


def _dev_load(cfg: Config, args) -> int:
    publish.ensure_folders(cfg)
    now = utc_now()
    store = Store(cfg.db_path)
    try:
        if args.recordings:
            noted, skipped = devload.load_recordings(store, Path(args.recordings), now)
            print(f"recordings: {noted} noted, {skipped} left out (may still be written)")
        if args.programme:
            shows, episodes = devload.load_programme(store, Path(args.programme))
            print(f"programme: {shows} show(s), {episodes} episode(s)")
        mark = from_iso(args.complete_until) if args.complete_until else now
        store.set_instant(publish.COMPLETE_UNTIL, mark)
        print(f"recordings complete until {to_iso(mark)}")
    except devload.LoadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        store.close()
    return 0


def _notify_test(cfg: Config) -> int:
    if not cfg.notify.channels:
        print("no way to send a message is set up in [notify]", file=sys.stderr)
        return 1
    outcome = notify.send_test(cfg)
    for name, problem in outcome.items():
        print(f"{name}: {problem or 'sent'}")
    return 0 if all(not problem for problem in outcome.values()) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rastarewind", description=__doc__.splitlines()[1])
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("run", "one run: empty the inbox, take down, sweep, publish, clean up"),
        ("status", "show what is published and what went wrong"),
        ("notify-test", "send a test message through every way that is set up"),
        ("push-serve", "the service that takes in the devices of listeners; runs until stopped"),
        ("push-test", "send a test message to the device that switched messages on last"),
        ("dev-load", "development: read recordings and a programme file"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--config", default=str(DEFAULT_CONFIG), help="configuration file")
        if name == "dev-load":
            command.add_argument("--recordings", help="folder with recordings")
            command.add_argument("--programme", help="programme file (JSON)")
            command.add_argument(
                "--complete-until",
                help="every recording that ended before this instant is there (default: now)",
            )
    args = parser.parse_args(argv)
    try:
        cfg = load_config(Path(args.config))
    except ConfigError as exc:
        print(f"configuration: {exc}", file=sys.stderr)
        return 2
    if args.command == "run":
        return _run(cfg)
    if args.command == "status":
        return _status(cfg)
    if args.command == "notify-test":
        return _notify_test(cfg)
    if args.command == "push-serve":
        return pushserve.serve(cfg)
    if args.command == "push-test":
        return _push_test(cfg)
    return _dev_load(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
