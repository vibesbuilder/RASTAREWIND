"""
Telling somebody: a message when recordings stop arriving, when runs keep
failing, when a delivered file is refused or the drive fills up, when more
devices than usual ask for the messages to listeners or their list is
nearly full - and one when it is over.

The check rides on the scheduled run (``after_run``).  What it remembers
from run to run lies in a file of its own, not in the state file: a run that
cannot open its state has to be able to say so.

* A trouble is told once when it begins, again every ``repeat_hours`` while
  it lasts, and once when it has ended.  A run sends one message at most,
  through every way that is set up.
* A message counts as told when one way has taken it.  When none has, the
  next run tries again.
* Nothing here may hold up or fail a run: sending has a short time limit,
  and what goes wrong is written to the log as a warning.
* The messages say that something is wrong, not what: no file name, no name
  of a show.  The log has the particulars.
* The secrets - the token of the bot, the password of the mailbox - lie in
  files of their own; the configuration names the files.  They are never
  logged, and an error never repeats an address that holds one.

What this cannot see: a server that is down, and a task that no longer
runs.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import smtplib
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Callable, Optional

from .config import Config, Email, Telegram
from .timeutil import as_utc, from_iso, to_iso

logger = logging.getLogger("rastarewind")

#: the troubles that have a beginning and an end
SILENCE, RUNS, DISK = "delivery", "runs", "disk"
#: ... and the two of the messages to listeners (``push``), which only a
#: run that looked at the devices can judge
DEVICES, LIST = "devices", "list"
#: more new devices than usual: over when no run has seen that for so long
CALM = timedelta(hours=1)
#: this many runs in a row have to end with errors before a message goes out
BAD_RUNS = 3
#: refused files are told at most this often
REFUSED_EVERY = timedelta(hours=1)
#: seconds one way may take to send
TIMEOUT = 10
GB = 1024**3

TEXT = {
    "en": {
        "delivery_on": "No recording has arrived since {time} ({span}).",
        "delivery_still": "Still no recording since {time} ({span}).",
        "delivery_off": "Recordings arrive again.",
        "runs_on": "The last {n} runs ended with errors. The log says why.",
        "runs_still": "Runs still end with errors ({n} in a row).",
        "runs_off": "The runs end without errors again.",
        "disk_on": "Little space left on the data drive: {free} GB free.",
        "disk_still": "Still little space on the data drive: {free} GB free.",
        "disk_off": "Enough space on the data drive again: {free} GB free.",
        "devices_on": "Unusually many devices ask for notifications: {n} since the last run, "
        "{none} of them could not be confirmed and were forgotten.",
        "devices_still": "Still unusually many devices ask for notifications: "
        "{n} in the last busy run, {none} of them not confirmed.",
        "devices_off": "Devices ask for notifications at the usual pace again.",
        "list_on": "The list of devices for notifications is nearly full: {n} of {most}. "
        "When it is full, new devices are turned away.",
        "list_still": "The list of devices for notifications is still nearly full: "
        "{n} of {most}.",
        "list_off": "There is room in the list of devices for notifications again: "
        "{n} of {most}.",
        "refused": "{n} delivered file(s) were refused; they were put aside.",
        "test": "Test message. Messages of this server arrive.",
        "hours": "{h} h {m} min",
        "minutes": "{m} min",
        "day": "%Y-%m-%d %H:%M",
    },
    "de": {
        "delivery_on": "Seit {time} ist keine Aufnahme angekommen ({span}).",
        "delivery_still": "Weiterhin keine Aufnahme seit {time} ({span}).",
        "delivery_off": "Es kommen wieder Aufnahmen an.",
        "runs_on": "Die letzten {n} Läufe endeten mit Fehlern. Näheres steht im Log.",
        "runs_still": "Die Läufe enden weiterhin mit Fehlern ({n} in Folge).",
        "runs_off": "Die Läufe enden wieder ohne Fehler.",
        "disk_on": "Wenig Platz auf dem Datenlaufwerk: noch {free} GB frei.",
        "disk_still": "Weiterhin wenig Platz auf dem Datenlaufwerk: {free} GB frei.",
        "disk_off": "Wieder genug Platz auf dem Datenlaufwerk: {free} GB frei.",
        "devices_on": "Ungewöhnlich viele Geräte verlangen Benachrichtigungen: {n} seit dem "
        "letzten Lauf, {none} davon ließen sich nicht bestätigen und wurden vergessen.",
        "devices_still": "Weiterhin verlangen ungewöhnlich viele Geräte Benachrichtigungen: "
        "{n} im letzten solchen Lauf, {none} davon nicht bestätigt.",
        "devices_off": "Es verlangen wieder so viele Geräte Benachrichtigungen wie üblich.",
        "list_on": "Die Liste der Geräte für Benachrichtigungen ist fast voll: {n} von {most}. "
        "Ist sie voll, werden neue Geräte abgewiesen.",
        "list_still": "Die Liste der Geräte für Benachrichtigungen ist weiterhin fast voll: "
        "{n} von {most}.",
        "list_off": "In der Liste der Geräte für Benachrichtigungen ist wieder Platz: "
        "{n} von {most}.",
        "refused": "{n} gelieferte Datei(en) wurden abgelehnt und beiseitegelegt.",
        "test": "Testnachricht. Meldungen dieses Servers kommen an.",
        "hours": "{h} Std. {m} Min.",
        "minutes": "{m} Min.",
        "day": "%d.%m. %H:%M",
    },
}

#: first line of every message, and the beginning of the subject of a mail
TITLE = "RASTAREWIND"


class SendError(Exception):
    """A message could not be sent.  The text never holds a secret."""


# ---------------------------------------------------------------------------
# the ways
# ---------------------------------------------------------------------------


def _secret(path: Path) -> str:
    try:
        value = path.read_text(encoding="utf-8-sig").strip()
    except OSError as exc:
        raise SendError(f"cannot read {path.name}: {type(exc).__name__}") from None
    if not value or "\n" in value:
        raise SendError(f"{path.name} must hold the secret and nothing else")
    return value


def _telegram_says(exc: urllib.error.HTTPError) -> str:
    """What the Bot API gives as its reason, e.g. "chat not found"."""
    try:
        answer = json.loads(exc.read(65536).decode("utf-8", "replace"))
        said = str(answer.get("description") or "")[:200]
    except (OSError, ValueError, AttributeError):
        said = ""
    return f": {said}" if said else ""


def send_telegram(way: Telegram, subject: str, body: str) -> None:
    """One call to the Bot API.  The address holds the token, so no error repeats it."""
    token = _secret(way.token_file)
    data = urllib.parse.urlencode(
        {"chat_id": way.chat_id, "text": body, "disable_web_page_preview": "true"}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{way.api_url}/bot{token}/sendMessage", data=data, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            answer = json.loads(response.read(65536).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        said = _telegram_says(exc).replace(token, "***")
        raise SendError(f"Telegram answers {exc.code}{said}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise SendError(f"Telegram cannot be reached: {type(reason).__name__}") from None
    if not isinstance(answer, dict) or not answer.get("ok"):
        raise SendError("Telegram did not take the message")


def send_email(way: Email, subject: str, body: str) -> None:
    """Hand one message to the mail server of the station."""
    password = _secret(way.password_file) if way.password_file else ""
    message = EmailMessage()
    message["From"] = way.sender
    message["To"] = ", ".join(way.recipients)
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=False)
    # the domain of the sender, not the name of this machine
    message["Message-ID"] = make_msgid(domain=way.sender.rsplit("@", 1)[-1])
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(body)
    try:
        if way.security == "ssl":
            server = smtplib.SMTP_SSL(
                way.host, way.port, timeout=TIMEOUT, context=ssl.create_default_context()
            )
        else:
            server = smtplib.SMTP(way.host, way.port, timeout=TIMEOUT)
        with server:
            if way.security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if way.user:
                server.login(way.user, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise SendError("the mail server refuses the login") from None
    except smtplib.SMTPResponseException as exc:
        raise SendError(f"the mail server answers {exc.smtp_code}") from None
    except (smtplib.SMTPException, OSError) as exc:
        raise SendError(f"the mail could not be sent: {type(exc).__name__}") from None


Sender = Callable[[object, str, str], None]
SENDERS: dict[str, Sender] = {"telegram": send_telegram, "email": send_email}


def _deliver(
    cfg: Config, subject: str, body: str, senders: Optional[dict[str, Sender]] = None
) -> dict[str, str]:
    """Send through every way that is set up.  Per way: "" or what went wrong."""
    outcome: dict[str, str] = {}
    for name in cfg.notify.channels:
        send = (senders or SENDERS)[name]
        try:
            send(getattr(cfg.notify, name), subject, body)
            outcome[name] = ""
        except SendError as exc:
            outcome[name] = str(exc)
        except Exception as exc:  # a way that breaks must not break the run
            outcome[name] = f"{type(exc).__name__}"
    return outcome


# ---------------------------------------------------------------------------
# what is remembered
# ---------------------------------------------------------------------------


def load_state(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _save_state(path: Path, state: dict) -> None:
    held = path.with_name(path.name + ".new")
    with open(held, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1, sort_keys=True)
    os.replace(held, path)


def _instant(value) -> Optional[datetime]:
    try:
        return from_iso(value) if value else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# words
# ---------------------------------------------------------------------------


def _clock(moment: datetime, now: datetime, text: dict) -> str:
    """The clock of this server; the day too when it is not today."""
    local, today = moment.astimezone(), now.astimezone()
    return local.strftime("%H:%M" if local.date() == today.date() else text["day"])


def _span(length: timedelta, text: dict) -> str:
    minutes = max(0, int(length.total_seconds() // 60))
    if minutes < 60:
        return text["minutes"].format(m=minutes)
    return text["hours"].format(h=minutes // 60, m=minutes % 60)


def _free(free: int) -> str:
    return f"{free / GB:.1f}"


# ---------------------------------------------------------------------------
# after a run
# ---------------------------------------------------------------------------


def after_run(
    cfg: Config,
    now: datetime,
    result=None,
    *,
    free_bytes: Optional[int] = None,
    senders: Optional[dict[str, Sender]] = None,
) -> list[str]:
    """
    Look at how a run ended (``result`` is None for one that broke off) and
    tell what there is to tell.  Returns the lines that were sent.  Never raises.
    """
    try:
        return _after_run(cfg, as_utc(now), result, free_bytes, senders)
    except Exception as exc:  # nothing here may fail a run
        logger.warning("the notifier failed: %s", type(exc).__name__)
        return []


def _after_run(cfg, now, result, free_bytes, senders) -> list[str]:
    notify = cfg.notify
    text = TEXT.get(cfg.language, TEXT["en"])
    state = load_state(cfg.notify_path)
    alarms = state.get("alarms")
    alarms = state["alarms"] = alarms if isinstance(alarms, dict) else {}

    # what is known, whether or not there is somebody to tell
    last = _instant(state.get("last_delivery"))
    if last is None or last > now or (result is not None and result.received):
        last = now
    state["last_delivery"] = to_iso(last)
    bad = result is None or not result.ok
    state["bad_runs"] = int(state.get("bad_runs") or 0) + 1 if bad else 0

    if not notify.channels:
        alarms.clear()
        _save_state(cfg.notify_path, state)
        return []

    if free_bytes is None:
        try:
            free_bytes = shutil.disk_usage(cfg.data_dir).free
        except OSError:
            free_bytes = None

    active: dict[str, dict] = {}
    silent = now - last
    if silent >= timedelta(minutes=notify.silence_minutes):
        active[SILENCE] = {"time": _clock(last, now, text), "span": _span(silent, text)}
    if state["bad_runs"] >= BAD_RUNS:
        active[RUNS] = {"n": state["bad_runs"]}
    if notify.min_free_gb > 0 and free_bytes is not None:
        if free_bytes < notify.min_free_gb * GB:
            active[DISK] = {"free": _free(free_bytes)}

    # the devices of listeners: what the look of this run found
    looked = getattr(result, "push", None) if cfg.push.enabled else None
    numbers = {"n": 0, "most": 0}
    if looked is not None:
        numbers = {"n": looked.devices, "most": looked.most}
        if looked.many:
            state["devices_busy"] = {"at": to_iso(now), "n": looked.new, "none": looked.made_up}
        busy = state.get("devices_busy") if isinstance(state.get("devices_busy"), dict) else {}
        at = _instant(busy.get("at"))
        if at is not None and timedelta(0) <= now - at < CALM:
            active[DEVICES] = {"n": busy.get("n", 0), "none": busy.get("none", 0)}
        else:
            state.pop("devices_busy", None)
        if looked.full:
            active[LIST] = dict(numbers)

    repeat = timedelta(hours=notify.repeat_hours)
    lines: list[str] = []
    told: list[str] = []  # troubles this message tells of, begun or lasting
    over: list[str] = []  # troubles this message ends
    for name in (SILENCE, RUNS, DISK, DEVICES, LIST):
        known = alarms.get(name) if isinstance(alarms.get(name), dict) else None
        if name in (DEVICES, LIST) and looked is None:
            if not cfg.push.enabled:
                alarms.pop(name, None)  # switched off: nothing lasts, nothing is over
            # else no look in this run: as it was, neither told nor ended
            continue
        if name in active:
            if known is None:
                known = alarms[name] = {"since": to_iso(now)}
            last_told = _instant(known.get("told"))
            if last_told is None:
                lines.append(text[f"{name}_on"].format(**active[name]))
                told.append(name)
            elif notify.repeat_hours and now - last_told >= repeat:
                lines.append(text[f"{name}_still"].format(**active[name]))
                told.append(name)
        elif known is not None:
            if known.get("told"):
                free = {"free": _free(free_bytes)} if free_bytes is not None else {"free": "?"}
                lines.append(text[f"{name}_off"].format(**free, **numbers))
                over.append(name)
            else:
                del alarms[name]  # it ended before anybody was told
        else:
            alarms.pop(name, None)

    refused = int(getattr(result, "rejected", 0) or 0)
    refused_told = _instant(state.get("refused_told"))
    tell_refused = bool(refused) and (
        refused_told is None or now - refused_told >= REFUSED_EVERY
    )
    if tell_refused:
        lines.append(text["refused"].format(n=refused))

    sent: list[str] = []
    if lines:
        subject = f"{TITLE}: {lines[0]}"
        outcome = _deliver(cfg, subject, "\n".join([TITLE, *lines]), senders)
        for name, problem in outcome.items():
            if problem:
                logger.warning("message not sent by %s: %s", name, problem)
        if any(not problem for problem in outcome.values()):
            sent = lines
            for name in told:
                alarms[name]["told"] = to_iso(now)
            for name in over:
                del alarms[name]
            if tell_refused:
                state["refused_told"] = to_iso(now)
            ways = ", ".join(name for name, problem in outcome.items() if not problem)
            logger.info("told by %s: %s", ways, " | ".join(lines))
    _save_state(cfg.notify_path, state)
    return sent


def send_test(cfg: Config, senders: Optional[dict[str, Sender]] = None) -> dict[str, str]:
    """A test message through every way that is set up.  Per way: "" or what went wrong."""
    text = TEXT.get(cfg.language, TEXT["en"])
    return _deliver(cfg, f"{TITLE}: {text['test']}", f"{TITLE}\n{text['test']}", senders)


def told_about(cfg: Config) -> dict[str, str]:
    """The troubles somebody has been told of and that still last: name -> since."""
    alarms = load_state(cfg.notify_path).get("alarms")
    if not isinstance(alarms, dict):
        return {}
    return {
        name: str(entry.get("since") or "")
        for name, entry in sorted(alarms.items())
        if isinstance(entry, dict) and entry.get("told")
    }
