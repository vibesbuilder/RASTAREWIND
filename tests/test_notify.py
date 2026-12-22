"""Telling somebody: when a message goes out, what it says, and what it must never say."""

from __future__ import annotations

import json
import logging
import socketserver
import threading
import urllib.parse
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from helpers import at

from rastarewind import notify, push
from rastarewind.config import Config, ConfigError, Email, Notify, Push, Telegram, parse_config
from rastarewind.publish import RunResult

TOKEN = "123456:secret-token-of-the-bot"
PLENTY = 500 * notify.GB


class Box:
    """Stands for the ways: keeps what was sent, fails on demand."""

    def __init__(self, fail=()):
        self.sent: list[tuple[str, str, str]] = []
        self.fail = set(fail)

    def senders(self):
        def way(name):
            def send(settings, subject, body):
                if name in self.fail:
                    raise notify.SendError("no line")
                self.sent.append((name, subject, body))

            return send

        return {"telegram": way("telegram"), "email": way("email")}


def config(tmp_path, language="en", **settings) -> Config:
    secret = tmp_path / "token.txt"
    secret.write_text(TOKEN + "\n", encoding="utf-8")
    settings.setdefault("telegram", Telegram(token_file=secret, chat_id="-100123"))
    return Config(data_dir=tmp_path, language=language, notify=Notify(**settings))


def run(cfg, box, moment, result=None, free=PLENTY, **keys):
    result = result if result is not None or keys.get("aborted") else RunResult()
    return notify.after_run(
        cfg, moment, None if keys.get("aborted") else result,
        free_bytes=free, senders=box.senders(),
    )


def state_of(cfg) -> dict:
    return json.loads(cfg.notify_path.read_text(encoding="utf-8"))


# -- deliveries ---------------------------------------------------------------------


def test_silence_is_told_once_when_it_begins_and_once_when_it_ends(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=100), Box()
    assert run(cfg, box, at(12, 3), RunResult(received=1)) == []
    # the hours come and go without a recording
    for minutes in (5, 60, 99):
        assert run(cfg, box, at(12, 3) + timedelta(minutes=minutes)) == []
    told = run(cfg, box, at(12, 3) + timedelta(minutes=100))
    assert len(told) == 1 and "No recording has arrived since" in told[0]
    assert "(1 h 40 min)" in told[0]
    # told once, not with every run
    for minutes in (105, 200, 600):
        assert run(cfg, box, at(12, 3) + timedelta(minutes=minutes)) == []
    over = run(cfg, box, at(12, 3) + timedelta(minutes=605), RunResult(received=2))
    assert over == ["Recordings arrive again."]
    assert [name for name, _, _ in box.sent] == ["telegram", "telegram"]
    assert state_of(cfg)["alarms"] == {}


def test_a_trouble_that_lasts_is_told_again_after_the_set_hours(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60, repeat_hours=24), Box()
    run(cfg, box, at(0, 0), RunResult(received=1))
    assert len(run(cfg, box, at(1, 0))) == 1
    assert run(cfg, box, at(1, 0) + timedelta(hours=23, minutes=55)) == []
    again = run(cfg, box, at(1, 0) + timedelta(hours=24))
    assert len(again) == 1 and again[0].startswith("Still no recording since")
    assert "06-05" in again[0], "a time of another day names the day"


def test_never_again_when_the_hours_are_zero(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60, repeat_hours=0), Box()
    run(cfg, box, at(0, 0), RunResult(received=1))
    assert len(run(cfg, box, at(1, 0))) == 1
    assert run(cfg, box, at(1, 0) + timedelta(days=30)) == []


def test_the_first_run_starts_the_clock(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60), Box()
    assert run(cfg, box, at(12, 0)) == []
    assert state_of(cfg)["last_delivery"] == "2026-06-05T12:00:00.000Z"
    assert len(run(cfg, box, at(13, 0))) == 1


def test_a_message_nobody_took_is_tried_again(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60), Box(fail={"telegram"})
    run(cfg, box, at(0, 0), RunResult(received=1))
    assert run(cfg, box, at(1, 0)) == []
    assert "told" not in state_of(cfg)["alarms"]["delivery"]
    box.fail.clear()
    assert len(run(cfg, box, at(1, 5))) == 1
    assert state_of(cfg)["alarms"]["delivery"]["told"] == "2026-06-05T01:05:00.000Z"


def test_what_ended_before_anybody_was_told_is_not_called_off(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60), Box(fail={"telegram"})
    run(cfg, box, at(0, 0), RunResult(received=1))
    run(cfg, box, at(1, 0))
    box.fail.clear()
    assert run(cfg, box, at(1, 5), RunResult(received=1)) == []
    assert box.sent == [] and state_of(cfg)["alarms"] == {}


def test_one_way_that_takes_the_message_is_enough(tmp_path, caplog):
    mail = Email(host="127.0.0.1", sender="rewind@example.org", recipients=("a@example.org",))
    cfg, box = config(tmp_path, silence_minutes=60, email=mail), Box(fail={"email"})
    run(cfg, box, at(0, 0), RunResult(received=1))
    with caplog.at_level(logging.WARNING, logger="rastarewind"):
        assert len(run(cfg, box, at(1, 0))) == 1
    assert [name for name, _, _ in box.sent] == ["telegram"]
    assert "message not sent by email: no line" in caplog.text
    assert run(cfg, box, at(1, 5)) == []


# -- runs, the drive, refused files ---------------------------------------------------


def test_runs_that_keep_failing(tmp_path):
    cfg, box = config(tmp_path), Box()
    bad = RunResult(received=1, errors=["episode 12: file could not be deleted"])
    assert run(cfg, box, at(12, 0), bad) == []
    assert run(cfg, box, at(12, 5), aborted=True) == []
    told = run(cfg, box, at(12, 10), bad)
    assert told == ["The last 3 runs ended with errors. The log says why."]
    assert run(cfg, box, at(12, 15), bad) == []
    assert run(cfg, box, at(12, 20), RunResult(received=1)) == [
        "The runs end without errors again."
    ]
    # what went wrong stays in the log; no message repeats it
    assert all("episode 12" not in body for _, _, body in box.sent)


def test_one_bad_run_between_good_ones_is_not_told(tmp_path):
    cfg, box = config(tmp_path), Box()
    for minutes, result in enumerate([RunResult(failed=1), RunResult(), RunResult(failed=1)]):
        assert run(cfg, box, at(12, minutes), result) == []
    assert state_of(cfg)["bad_runs"] == 1


def test_little_space_on_the_drive(tmp_path):
    cfg, box = config(tmp_path, min_free_gb=10), Box()
    ok = RunResult(received=1)
    assert run(cfg, box, at(12, 0), ok, free=11 * notify.GB) == []
    assert run(cfg, box, at(12, 5), ok, free=int(8.25 * notify.GB)) == [
        "Little space left on the data drive: 8.2 GB free."
    ]
    assert run(cfg, box, at(12, 10), ok, free=25 * notify.GB) == [
        "Enough space on the data drive again: 25.0 GB free."
    ]


def test_the_drive_is_not_watched_when_the_limit_is_zero(tmp_path):
    cfg, box = config(tmp_path, min_free_gb=0), Box()
    assert run(cfg, box, at(12, 0), RunResult(received=1), free=1) == []


def test_refused_files_are_told_at_most_once_an_hour(tmp_path):
    cfg, box = config(tmp_path), Box()
    refused = RunResult(received=1, rejected=2, errors=["x refused"])
    assert run(cfg, box, at(12, 0), refused) == [
        "2 delivered file(s) were refused; they were put aside."
    ]
    assert run(cfg, box, at(12, 5), RunResult(received=1, rejected=1)) == []
    assert len(run(cfg, box, at(13, 0), RunResult(received=1, rejected=1))) == 1


def test_several_troubles_go_out_as_one_message(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60, language="de"), Box()
    run(cfg, box, at(0, 0), RunResult(received=1))
    told = run(cfg, box, at(1, 0), RunResult(rejected=1), free=notify.GB)
    assert len(told) == 3 and len(box.sent) == 1
    name, subject, body = box.sent[0]
    assert subject.startswith("RASTAREWIND: Seit ")
    assert body.splitlines()[0] == "RASTAREWIND"
    assert "Wenig Platz auf dem Datenlaufwerk: noch 1.0 GB frei." in body
    assert "1 gelieferte Datei(en) wurden abgelehnt" in body


def test_nobody_to_tell_nothing_sent_nothing_kept_as_told(tmp_path):
    cfg = Config(data_dir=tmp_path)
    box = Box()
    run(cfg, box, at(0, 0), RunResult(received=1))
    assert run(cfg, box, at(9, 0), RunResult(failed=1), free=1) == []
    assert box.sent == []
    state = state_of(cfg)
    assert state["alarms"] == {} and state["last_delivery"] == "2026-06-05T00:00:00.000Z"
    assert notify.told_about(cfg) == {}


def test_a_broken_file_of_its_own_does_not_stop_it(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60), Box()
    cfg.notify_path.write_text("{ not json", encoding="utf-8")
    assert run(cfg, box, at(0, 0), RunResult(received=1)) == []
    cfg.notify_path.write_text('{"alarms": 7, "last_delivery": "soon", "bad_runs": "x"}', "utf-8")
    assert run(cfg, box, at(0, 5)) == []


def test_it_never_raises(tmp_path, caplog):
    cfg = Config(
        data_dir=tmp_path / "gone",
        notify=Notify(telegram=Telegram(token_file=tmp_path / "t", chat_id="1")),
    )
    with caplog.at_level(logging.WARNING, logger="rastarewind"):
        assert notify.after_run(cfg, at(0, 0), RunResult(), senders=Box().senders()) == []
    assert "the notifier failed" in caplog.text


def test_told_about_lists_what_still_lasts(tmp_path):
    cfg, box = config(tmp_path, silence_minutes=60), Box()
    run(cfg, box, at(0, 0), RunResult(received=1))
    run(cfg, box, at(1, 0))
    assert notify.told_about(cfg) == {"delivery": "2026-06-05T01:00:00.000Z"}


# -- Telegram ---------------------------------------------------------------------------


class _BotApi(BaseHTTPRequestHandler):
    seen: list[tuple[str, dict]] = []
    answer = (200, {"ok": True, "result": {}})

    def do_POST(self):  # noqa: N802 - the name the base class asks for
        length = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
        type(self).seen.append((self.path, {key: value[0] for key, value in form.items()}))
        code, body = type(self).answer
        data = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def bot_api():
    _BotApi.seen = []
    _BotApi.answer = (200, {"ok": True, "result": {}})
    server = HTTPServer(("127.0.0.1", 0), _BotApi)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def telegram(tmp_path, api_url) -> Telegram:
    secret = tmp_path / "token.txt"
    secret.write_text("\ufeff" + TOKEN + "\r\n", encoding="utf-8")
    return Telegram(token_file=secret, chat_id="-100123", api_url=api_url)


def test_telegram_gets_one_call_with_chat_and_text(tmp_path, bot_api):
    notify.send_telegram(telegram(tmp_path, bot_api), "subject", "RASTAREWIND\nÄrger seit 14:03")
    assert _BotApi.seen == [
        (
            f"/bot{TOKEN}/sendMessage",
            {
                "chat_id": "-100123",
                "text": "RASTAREWIND\nÄrger seit 14:03",
                "disable_web_page_preview": "true",
            },
        )
    ]


@pytest.mark.parametrize(
    "answer, says",
    [
        ((401, {"ok": False, "description": "Unauthorized"}), "Telegram answers 401: Unauthorized"),
        ((400, {"ok": False, "description": "Bad Request: chat not found"}), "chat not found"),
        ((200, {"ok": False}), "did not take the message"),
        ((200, ["not", "an", "object"]), "did not take the message"),
    ],
)
def test_telegram_errors_say_why_and_never_the_token(tmp_path, bot_api, answer, says):
    _BotApi.answer = answer
    with pytest.raises(notify.SendError) as caught:
        notify.send_telegram(telegram(tmp_path, bot_api), "subject", "body")
    assert says in str(caught.value)
    assert TOKEN not in str(caught.value) and "secret" not in str(caught.value)
    # nothing hangs on the error that could carry the address with the token
    error = caught.value
    assert error.__cause__ is None
    assert error.__context__ is None or error.__suppress_context__


def test_telegram_that_cannot_be_reached(tmp_path):
    way = telegram(tmp_path, "http://127.0.0.1:9")  # nothing listens there
    with pytest.raises(notify.SendError) as caught:
        notify.send_telegram(way, "subject", "body")
    assert "cannot be reached" in str(caught.value) and TOKEN not in str(caught.value)


def test_a_missing_or_empty_secret_is_said_without_its_path(tmp_path):
    way = Telegram(token_file=tmp_path / "deep" / "token.txt", chat_id="1")
    with pytest.raises(notify.SendError) as caught:
        notify.send_telegram(way, "s", "b")
    assert str(caught.value).startswith("cannot read token.txt")
    (tmp_path / "empty.txt").write_text("\n", encoding="utf-8")
    with pytest.raises(notify.SendError, match="must hold the secret"):
        notify.send_telegram(Telegram(token_file=tmp_path / "empty.txt", chat_id="1"), "s", "b")


# -- mail ---------------------------------------------------------------------------------


class _Mail(socketserver.StreamRequestHandler):
    """As much of a mail server as one message needs."""

    taken: list[dict] = []
    refuse_login = False

    def say(self, line: str) -> None:
        self.wfile.write((line + "\r\n").encode("ascii"))

    def handle(self):
        letter = {"from": "", "to": [], "auth": "", "data": ""}
        self.say("220 mail.example.org ready")
        while True:
            line = self.rfile.readline().decode("utf-8", "replace").rstrip("\r\n")
            word = line.split(" ", 1)[0].upper()
            if word == "EHLO":
                self.wfile.write(b"250-mail.example.org\r\n250 AUTH PLAIN LOGIN\r\n")
            elif word == "AUTH":
                letter["auth"] = line
                self.say("535 no" if type(self).refuse_login else "235 welcome")
            elif word == "MAIL":
                letter["from"] = line
                self.say("250 ok")
            elif word == "RCPT":
                letter["to"].append(line)
                self.say("250 ok")
            elif word == "DATA":
                self.say("354 go on")
                lines = []
                while True:
                    row = self.rfile.readline().decode("utf-8", "replace")
                    if row in (".\r\n", ""):
                        break
                    lines.append(row)
                letter["data"] = "".join(lines)
                type(self).taken.append(letter)
                self.say("250 taken")
            elif word == "QUIT" or not line:
                self.say("221 bye")
                return
            else:
                self.say("250 ok")


@pytest.fixture
def mail_server():
    _Mail.taken = []
    _Mail.refuse_login = False
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Mail)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def mail(tmp_path, port, login=True) -> Email:
    secret = tmp_path / "password.txt"
    secret.write_text("pass word\n", encoding="utf-8")
    return Email(
        host="127.0.0.1",
        port=port,
        security="none",
        sender="rewind@example.org",
        recipients=("studio@example.org", "second@example.org"),
        user="rewind@example.org" if login else "",
        password_file=secret if login else None,
    )


def test_mail_is_handed_over_with_subject_and_text(tmp_path, mail_server):
    way = mail(tmp_path, mail_server)
    notify.send_email(way, "RASTAREWIND: Ärger", "RASTAREWIND\nÄrger seit 14:03")
    (letter,) = _Mail.taken
    assert "rewind@example.org" in letter["from"]
    assert len(letter["to"]) == 2 and letter["auth"].startswith("AUTH ")
    data = letter["data"]
    assert "From: rewind@example.org" in data and "Auto-Submitted: auto-generated" in data
    assert "To: studio@example.org, second@example.org" in data
    # the name of this machine stays out of what is written into the message
    message_id = next(row for row in data.splitlines() if row.lower().startswith("message-id:"))
    assert message_id.rstrip().endswith("@example.org>")
    assert "pass word" not in data


def test_mail_without_a_login(tmp_path, mail_server):
    notify.send_email(mail(tmp_path, mail_server, login=False), "s", "b")
    assert _Mail.taken[0]["auth"] == ""


def test_mail_errors_are_short_and_keep_the_password(tmp_path, mail_server):
    _Mail.refuse_login = True
    with pytest.raises(notify.SendError) as caught:
        notify.send_email(mail(tmp_path, mail_server), "s", "b")
    assert str(caught.value) == "the mail server refuses the login"
    with pytest.raises(notify.SendError) as caught:
        notify.send_email(mail(tmp_path, 9), "s", "b")  # nothing listens there
    assert "could not be sent" in str(caught.value) and "pass word" not in str(caught.value)


# -- the test message --------------------------------------------------------------------


def test_the_test_message_goes_through_every_way(tmp_path):
    mail_way = Email(host="127.0.0.1", sender="a@example.org", recipients=("b@example.org",))
    cfg, box = config(tmp_path, language="de", email=mail_way), Box(fail={"email"})
    assert notify.send_test(cfg, box.senders()) == {"telegram": "", "email": "no line"}
    assert box.sent == [
        (
            "telegram",
            "RASTAREWIND: Testnachricht. Meldungen dieses Servers kommen an.",
            "RASTAREWIND\nTestnachricht. Meldungen dieses Servers kommen an.",
        )
    ]


# -- settings -----------------------------------------------------------------------------

DATA = "C:/rastarewind-data"


def settings(**notify_table):
    return parse_config({"rastarewind": {"data_dir": DATA}, "notify": notify_table}).notify


def test_without_a_section_nobody_is_told():
    cfg = parse_config({"rastarewind": {"data_dir": DATA}})
    assert cfg.notify == Notify() and cfg.notify.channels == ()
    assert (cfg.notify.silence_minutes, cfg.notify.min_free_gb, cfg.notify.repeat_hours) == (
        100, 10.0, 24,
    )
    assert cfg.notify_path.parent == cfg.data_dir


def test_both_ways_are_read():
    got = settings(
        silence_minutes=150,
        min_free_gb=2.5,
        repeat_hours=0,
        telegram={"token_file": DATA + "/secrets/token.txt", "chat_id": -1001234567890},
        email={
            "host": " smtp.example.org ",
            "port": 465,
            "security": "SSL",
            "user": "rewind@example.org",
            "password_file": DATA + "/secrets/mail.txt",
            "sender": "rewind@example.org",
            "recipients": ["studio@example.org", " "],
        },
    )
    assert got.channels == ("telegram", "email")
    assert (got.silence_minutes, got.min_free_gb, got.repeat_hours) == (150, 2.5, 0)
    assert got.telegram.chat_id == "-1001234567890"
    assert got.telegram.api_url == "https://api.telegram.org"
    assert (got.email.host, got.email.port, got.email.security) == ("smtp.example.org", 465, "ssl")
    assert got.email.recipients == ("studio@example.org",)


def test_the_port_follows_the_way_the_server_is_spoken_to():
    base = {"host": "smtp.example.org", "sender": "a@example.org", "recipients": ["b@example.org"]}
    assert settings(email=base).email.port == 587
    assert settings(email={**base, "security": "ssl"}).email.port == 465


@pytest.mark.parametrize(
    "table, says",
    [
        ({"silense_minutes": 60}, "unknown key in [notify]"),
        ({"silence_minutes": 10}, "silence_minutes must be between"),
        ({"repeat_hours": 1.5}, "whole number"),
        ({"telegram": {"token": "x"}}, "unknown key in [notify.telegram]"),
        ({"telegram": {"chat_id": "1"}}, "needs both token_file and chat_id"),
        ({"telegram": {"token_file": "token.txt", "chat_id": "1"}}, "absolute path"),
        (
            {"telegram": {"token_file": DATA + "/t", "chat_id": "1",
                          "api_url": "http://example.org"}},
            "must begin with https://",
        ),
        ({"email": {"host": "smtp.example.org"}}, "needs host, sender and recipients"),
        (
            {"email": {"host": "h", "sender": "nobody", "recipients": ["b@example.org"]}},
            "is not an address",
        ),
        (
            {"email": {"host": "h", "sender": "a@example.org", "recipients": ["b@example.org"],
                       "user": "a"}},
            "needs both user and password_file",
        ),
        (
            {"email": {"host": "smtp.example.org", "sender": "a@example.org",
                       "recipients": ["b@example.org"], "security": "none"}},
            "on this machine only",
        ),
        (
            {"email": {"host": "h", "sender": "a@example.org", "recipients": ["b@example.org"],
                       "security": "tls"}},
            "security must be one of",
        ),
        ({"email": {"password": "x"}}, "unknown key in [notify.email]"),
    ],
)
def test_wrong_settings_are_refused(table, says):
    with pytest.raises(ConfigError) as caught:
        settings(**table)
    assert says in str(caught.value)


def test_a_local_stand_in_may_be_spoken_to_plainly():
    got = settings(
        telegram={"token_file": DATA + "/t", "chat_id": "1", "api_url": "http://127.0.0.1:8081/"}
    )
    assert got.telegram.api_url == "http://127.0.0.1:8081"


# -- the devices of listeners -------------------------------------------------------


def telling(tmp_path, **settings) -> Config:
    """A station that sends messages to its listeners."""
    cfg = config(tmp_path, **settings)
    return Config(
        data_dir=tmp_path,
        language=cfg.language,
        notify=cfg.notify,
        push=Push(enabled=True, contact="mailto:tech@example.org"),
    )


def looked(**found) -> RunResult:
    """A run whose look at the devices found this."""
    return RunResult(push=push.Told(**{"devices": 40, **found}))


def test_more_new_devices_than_usual_are_told_and_called_off_after_a_calm_hour(tmp_path):
    cfg, box = telling(tmp_path, repeat_hours=0), Box()
    start = at(12, 3)
    assert run(cfg, box, start, looked(new=3)) == []
    told = run(cfg, box, start + timedelta(minutes=5), looked(new=60, made_up=55, many=True))
    assert told == [
        "Unusually many devices ask for notifications: 60 since the last run, "
        "55 of them could not be confirmed and were forgotten."
    ]
    # the runs after it are calm: it is not over at once, and it is not told again
    for minutes in (10, 30, 64):
        assert run(cfg, box, start + timedelta(minutes=minutes), looked(new=1)) == []
    told = run(cfg, box, start + timedelta(minutes=65), looked(new=1))
    assert told == ["Devices ask for notifications at the usual pace again."]
    assert run(cfg, box, start + timedelta(minutes=70), looked()) == []
    assert "alarms" in state_of(cfg) and state_of(cfg)["alarms"] == {}
    assert "devices_busy" not in state_of(cfg)


def test_a_rush_that_goes_on_is_one_trouble(tmp_path):
    cfg, box = telling(tmp_path, repeat_hours=1), Box()
    start = at(12, 3)
    assert len(run(cfg, box, start, looked(new=60, made_up=60, many=True))) == 1
    # busy again half an hour later: no new message, and the hour starts anew
    assert run(cfg, box, start + timedelta(minutes=30), looked(new=80, made_up=2, many=True)) == []
    told = run(cfg, box, start + timedelta(minutes=60), looked(new=2))
    assert told == [
        "Still unusually many devices ask for notifications: 80 in the last busy run, "
        "2 of them not confirmed."
    ]
    assert run(cfg, box, start + timedelta(minutes=89), looked()) == []
    told = run(cfg, box, start + timedelta(minutes=90), looked())
    assert told == ["Devices ask for notifications at the usual pace again."]


def test_a_list_of_devices_that_is_nearly_full(tmp_path):
    cfg, box = telling(tmp_path, language="de", repeat_hours=0), Box()
    start = at(12, 3)
    assert run(cfg, box, start, looked(devices=7999, most=10000)) == []
    told = run(cfg, box, start + timedelta(minutes=5), looked(devices=8000, most=10000, full=True))
    assert told == [
        "Die Liste der Geräte für Benachrichtigungen ist fast voll: 8000 von 10000. "
        "Ist sie voll, werden neue Geräte abgewiesen."
    ]
    assert notify.told_about(cfg) == {"list": "2026-06-05T12:08:00.000Z"}
    assert run(cfg, box, start + timedelta(minutes=10), looked(devices=8100, full=True)) == []
    told = run(cfg, box, start + timedelta(minutes=15), looked(devices=7000, most=10000))
    assert told == [
        "In der Liste der Geräte für Benachrichtigungen ist wieder Platz: 7000 von 10000."
    ]


def test_a_run_that_did_not_look_at_the_devices_changes_nothing(tmp_path):
    cfg, box = telling(tmp_path, repeat_hours=0), Box()
    start = at(12, 3)
    assert len(run(cfg, box, start, looked(devices=9000, full=True))) == 1
    # a run that broke off, and one whose look went wrong: neither over nor told again
    assert run(cfg, box, start + timedelta(minutes=5), aborted=True) == []
    assert run(cfg, box, start + timedelta(minutes=10), RunResult()) == []
    assert list(notify.told_about(cfg)) == ["list"]
    told = run(cfg, box, start + timedelta(minutes=15), looked(devices=10, most=10000))
    assert told == ["There is room in the list of devices for notifications again: 10 of 10000."]


def test_with_the_messages_to_listeners_switched_off_their_troubles_are_gone(tmp_path):
    cfg, box = telling(tmp_path, repeat_hours=0), Box()
    start = at(12, 3)
    assert len(run(cfg, box, start, looked(new=70, many=True, devices=9000, full=True))) == 2
    assert sorted(notify.told_about(cfg)) == ["devices", "list"]
    off = config(tmp_path, repeat_hours=0)
    # nothing is called off that nobody can judge any more
    assert run(off, box, start + timedelta(minutes=5), looked(devices=1)) == []
    assert notify.told_about(off) == {}


def test_a_station_without_messages_to_listeners_hears_nothing_of_devices(tmp_path):
    cfg, box = config(tmp_path), Box()
    result = looked(new=500, made_up=500, many=True, devices=9999, full=True)
    assert run(cfg, box, at(12, 3), result) == []
    assert box.sent == []


def test_every_trouble_has_its_words_in_both_languages():
    for name in (notify.SILENCE, notify.RUNS, notify.DISK, notify.DEVICES, notify.LIST):
        for kind in ("on", "still", "off"):
            assert f"{name}_{kind}" in notify.TEXT["en"] and f"{name}_{kind}" in notify.TEXT["de"]
    assert set(notify.TEXT["en"]) == set(notify.TEXT["de"])
