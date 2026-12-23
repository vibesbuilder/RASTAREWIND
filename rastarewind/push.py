"""
Messages to the devices of listeners: a device is told when an episode of
a show its listener has marked can be listened to as a whole.

How it goes (Web Push - RFC 8030, the encryption of RFC 8291, and RFC 8292
for saying who sends):

- The page of the player, where a listener switches messages on, asks its
  browser for an address at the push service of that browser and hands it
  to the service of this program (``pushserve``), with two keys and the
  names of the marked shows.  They are kept in a file of their own
  (``Devices``).  Nothing else is known of a listener, and nothing of it
  lies in the state of the run.
- The run looks at what is online (``tell``): an episode that is whole and
  has not been told of is told to every device whose listener marked a
  show of that name - once, whatever is delivered again later.
- Whether an address that was handed in is a device, only its push service
  knows.  So the first thing a device gets is a message that says messages
  are on, with the next run; a device for which that message is not taken
  is forgotten again, and no list fills with devices that do not exist.
- A message is encrypted for the one device (``encrypt``).  The push
  service passes it on and cannot read it; the worker of the page
  (``web/sw.js``) shows it.

The package ``cryptography`` is needed for this and for nothing else.  It
is loaded here, at the moment a station that switched messages on needs
it; a station without them never asks for it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import sqlite3
import struct
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Iterable, Optional
from urllib.parse import urlsplit

from . import app
from .config import LANGUAGES, Config, is_local_url
from .timeutil import from_iso, to_iso

logger = logging.getLogger("rastarewind.push")

#: in the folder of ``Config.push_dir``: the key of the station, and a
#: folder for what the service writes - the devices and its log.  Apart, so
#: that the service, which takes what comes from the network, can be given
#: that folder and nothing of the key.
KEY_NAME = "key.pem"
SERVICE_DIR = "service"
DB_NAME = "devices.sqlite"
#: the worker of the page, next to the player
WORKER_NAME = "sw.js"

#: The push services of the browsers.  An address a device hands over must
#: lie at one of them: this program sends to no other place.
SERVICES = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)

#: the size of a record, as every push service takes it (RFC 8291, section 4)
RECORD_SIZE = 4096
#: what a message may hold before it is encrypted
MAX_PAYLOAD = 3000
#: a push service keeps a message this long for a device that is not there
TTL_SECONDS = 24 * 3600
#: how long the word of who sends holds (RFC 8292: a day at the most)
VAPID_SECONDS = 12 * 3600
#: one answer of a push service is waited for this long
TIMEOUT = 10
#: so many messages are on their way at a time
WORKERS = 8
#: a run sends for this long; what is left waits for the next one
BUDGET_SECONDS = 60.0

#: an episode that ended longer ago is not news, whenever it comes online
FRESH = timedelta(hours=48)
#: a message that could not be handed over is tried again for this long
QUEUE_FOR = timedelta(hours=12)
#: what was told is remembered this long; ``FRESH`` is much shorter
TOLD_FOR = timedelta(days=45)
#: After a time without a look - the program did not run, or messages were
#: off - what came online meanwhile is not told: a start, not a flood.
LOOK_GAP = timedelta(hours=2)
#: a device whose listener has not opened the player for so long is forgotten
UNSEEN_DAYS = 180
#: so often in a row may a push service refuse a device before it is forgotten
GIVE_UP_AFTER = 10

#: so many devices are kept, and so many names for one of them
MAX_DEVICES = 10000
#: A device that came is not counted on before its push service has taken a
#: message for it.  So many may wait for that at a time ...
MAX_WAITING = 500
#: ... and in so many runs its first message is tried when no answer comes
CONFIRM_TRIES = 3
#: where a device stands: it came; its first message is on its way; its
#: push service has taken a message for it
CAME, ASKED, SURE = 0, 1, 2
#: so many new devices a minute, over the time since the last look, are
#: more than usual - and from this share on the list is nearly full
MANY_A_MINUTE = 10
NEARLY_FULL = 0.8
MAX_NAMES = 500
MAX_NAME = 200
MAX_ENDPOINT = 2048

_B64 = re.compile(r"^[A-Za-z0-9_-]*$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS device (
    endpoint  TEXT PRIMARY KEY,
    p256dh    TEXT NOT NULL,
    auth      TEXT NOT NULL,
    language  TEXT NOT NULL,
    names     TEXT NOT NULL,
    since_day TEXT NOT NULL,
    seen_day  TEXT NOT NULL,
    refused   INTEGER NOT NULL DEFAULT 0,
    stage     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS told (
    episode_id INTEGER PRIMARY KEY,
    told_utc   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS queue (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint   TEXT NOT NULL,
    episode_id INTEGER NOT NULL,
    payload    TEXT NOT NULL,
    made_utc   TEXT NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0
);
"""

#: when the run looked at what is online the last time
LOOKED = "looked"


class PushError(Exception):
    """Messages to devices cannot work as things are.  The text never holds a secret."""


# ---------------------------------------------------------------------------
# small things
# ---------------------------------------------------------------------------


def b64(data: bytes) -> str:
    """As the browsers write keys: base64 for addresses, without the filling at the end."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64(text) -> bytes:
    if not isinstance(text, str) or not _B64.match(text):
        raise ValueError("not base64 as addresses have it")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def name_key(name) -> str:
    """
    The name of a show as it is compared - the way the page compares it
    (``nameKey`` in the script of the player): a listener marks a name, and
    capital letters and spaces make no other show.
    """
    if not isinstance(name, str):
        return ""
    return " ".join(unicodedata.normalize("NFC", name).split()).lower()


def clean_names(names) -> list[str]:
    """The names a device sent, as they are kept: texts, each once, not without end."""
    found, keys = [], set()
    for name in names if isinstance(names, list) else []:
        if not isinstance(name, str) or len(name) > MAX_NAME:
            continue
        key = name_key(name)
        if key and key not in keys and len(found) < MAX_NAMES:
            keys.add(key)
            found.append(" ".join(name.split()))
    return found


def endpoint_ok(cfg: Config, endpoint) -> bool:
    """
    True for an address this program sends to: one at a push service of a
    browser, encrypted.  A station that is tried on the machine it runs on
    may also send to that machine.
    """
    if not isinstance(endpoint, str) or not 0 < len(endpoint) <= MAX_ENDPOINT:
        return False
    try:
        parts = urlsplit(endpoint)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if not host or parts.username or parts.password or parts.fragment:
        return False
    if parts.scheme == "https" and any(
        host == name or host.endswith("." + name) for name in SERVICES
    ):
        return True
    return (
        parts.scheme in ("http", "https")
        and is_local_url(endpoint)
        and is_local_url(cfg.public_base_url)
    )


# ---------------------------------------------------------------------------
# keys and the encryption
# ---------------------------------------------------------------------------


def _lib() -> SimpleNamespace:
    """What the encryption is made of, loaded when it is needed."""
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        raise PushError(
            "messages to devices need the Python package 'cryptography', which is not installed"
        ) from None
    return SimpleNamespace(
        ec=ec, hashes=hashes, serialization=serialization, rs=decode_dss_signature, aes=AESGCM
    )


def key_path(cfg: Config) -> Path:
    return cfg.push_dir / KEY_NAME


def service_dir(cfg: Config) -> Path:
    return cfg.push_dir / SERVICE_DIR


def db_path(cfg: Config) -> Path:
    return service_dir(cfg) / DB_NAME


def load_key(cfg: Config, make: bool = False):
    """
    The key of the station: the devices know its public half and take
    messages from nobody else.  ``make``: one is made where none is there -
    never over one that is there, for the devices of before would be lost.
    """
    lib = _lib()
    path = key_path(cfg)
    try:
        text = path.read_bytes()
    except FileNotFoundError:
        if not make:
            raise PushError(f"the key for messages to devices is not there ({path.name})") from None
        key = lib.ec.generate_private_key(lib.ec.SECP256R1())
        text = key.private_bytes(
            lib.serialization.Encoding.PEM,
            lib.serialization.PrivateFormat.PKCS8,
            lib.serialization.NoEncryption(),
        )
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "xb") as handle:
                handle.write(text)
        except FileExistsError:
            # another process was faster: its key is the one
            return load_key(cfg)
        except OSError as exc:
            raise PushError(f"cannot write {path.name}: {type(exc).__name__}") from None
        logger.info("push: a key for messages to devices was made (%s)", path.name)
        return key
    except OSError as exc:
        raise PushError(f"cannot read {path.name}: {type(exc).__name__}") from None
    try:
        key = lib.serialization.load_pem_private_key(text, password=None)
    except Exception:  # whatever the file holds, it is not said
        key = None
    if not isinstance(key, lib.ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise PushError(f"{path.name} does not hold a key of the kind messages need")
    return key


def public_bytes(key) -> bytes:
    """The public half of a key, as a point that is written out (65 bytes)."""
    lib = _lib()
    return key.public_key().public_bytes(
        lib.serialization.Encoding.X962, lib.serialization.PublicFormat.UncompressedPoint
    )


def page_key(cfg: Config) -> str:
    """
    What the page needs to ask its browser for an address: the public half
    of the station's key.  "" while messages are off.  The key is made here
    the first time.
    """
    if not cfg.push.enabled:
        return ""
    key = b64(public_bytes(load_key(cfg, make=True)))
    # made by the run, which may: the service is given this folder alone
    service_dir(cfg).mkdir(parents=True, exist_ok=True)
    return key


def device_key(p256dh: bytes):
    """The key of a device as the encryption needs it; ``ValueError`` if it is none."""
    lib = _lib()
    if len(p256dh) != 65 or p256dh[0] != 4:
        raise ValueError("not a point that is written out")
    return lib.ec.EllipticCurvePublicKey.from_encoded_point(lib.ec.SECP256R1(), p256dh)


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def encrypt(
    payload: bytes, p256dh: bytes, auth: bytes, *, sender=None, salt: Optional[bytes] = None
) -> bytes:
    """
    A message for one device (RFC 8291, "aes128gcm"): only the browser that
    made ``p256dh`` and ``auth`` can read it.  ``sender`` and ``salt`` are
    made anew for every message; they can be given to try the arithmetic
    against the example of the RFC.
    """
    lib = _lib()
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("too long for one message")
    if len(auth) != 16:
        raise ValueError("the secret of the device has the wrong length")
    receiver = device_key(p256dh)
    sender = sender or lib.ec.generate_private_key(lib.ec.SECP256R1())
    salt = salt or os.urandom(16)
    ours = public_bytes(sender)
    shared = sender.exchange(lib.ec.ECDH(), receiver)
    # RFC 8291, 3.3 and 3.4: one step of HKDF each, written out
    combined = _hmac(_hmac(auth, shared), b"WebPush: info\x00" + p256dh + ours + b"\x01")
    secret = _hmac(salt, combined)
    key = _hmac(secret, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(secret, b"Content-Encoding: nonce\x00\x01")[:12]
    # one record, and the mark that it is the last (RFC 8188)
    sealed = lib.aes(key).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack(">I", RECORD_SIZE) + bytes([len(ours)]) + ours + sealed


def vapid(key, endpoint: str, contact: str, now: datetime) -> str:
    """
    Who sends (RFC 8292): a signed note for the push service of
    ``endpoint``, good for some hours, with the address of who answers for
    the messages.  The value of the ``Authorization`` line.
    """
    lib = _lib()
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(now.timestamp()) + VAPID_SECONDS,
        "sub": contact,
    }
    head = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = b64(json.dumps(claims, separators=(",", ":")).encode())
    r, s = lib.rs(key.sign(f"{head}.{body}".encode("ascii"), lib.ec.ECDSA(lib.hashes.SHA256())))
    signature = b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={head}.{body}.{signature}, k={b64(public_bytes(key))}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A message goes to the address the device gave, and nowhere it is sent on to."""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def post(endpoint: str, headers: dict, body: bytes) -> tuple[int, str]:
    """
    One message to a push service.  The number of its answer - 0 if it
    cannot be reached, and then the kind of what stood in the way.
    """
    request = urllib.request.Request(endpoint, data=body, method="POST", headers=headers)
    try:
        with _OPENER.open(request, timeout=TIMEOUT) as response:
            return int(response.status), ""
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return 0, type(getattr(exc, "reason", exc)).__name__


# ---------------------------------------------------------------------------
# the devices
# ---------------------------------------------------------------------------


class Devices:
    """
    The devices that are told, in a file of their own: the service writes
    it when a listener switches messages on or off, the run reads it.  Of a
    device: its address at the push service, its two keys, the language of
    its page, the names of the marked shows, the day it came and the day
    its page was last opened.  No address of a network, no name of a
    person.
    """

    def __init__(self, path: Path | str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # two programs write here; one waits for the other
        self.db = sqlite3.connect(str(path), timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)
        self.db.commit()
        if "stage" not in {row["name"] for row in self.db.execute("PRAGMA table_info(device)")}:
            # a file from before devices were confirmed: every device of it is
            # asked once, like one that has just come
            try:
                self.db.execute("ALTER TABLE device ADD COLUMN stage INTEGER NOT NULL DEFAULT 0")
                self.db.commit()
            except sqlite3.OperationalError:
                pass  # the other program was faster

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Devices":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- single values --------------------------------------------------------

    def get(self, key: str) -> Optional[str]:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self.db.commit()

    # -- devices ---------------------------------------------------------------

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM device").fetchone()[0]

    def count_unsure(self) -> int:
        """Devices no push service has taken a message for yet."""
        return self.db.execute("SELECT COUNT(*) FROM device WHERE stage < ?", (SURE,)).fetchone()[0]

    def came(self) -> list[sqlite3.Row]:
        """The devices nothing was written to yet."""
        return self.db.execute(
            "SELECT * FROM device WHERE stage = ? ORDER BY rowid", (CAME,)
        ).fetchall()

    def ask(self, endpoint: str) -> None:
        """Its first message is on its way.  Not written before ``commit``."""
        self.db.execute(
            "UPDATE device SET stage = ? WHERE endpoint = ? AND stage < ?", (ASKED, endpoint, ASKED)
        )

    def forget_unanswered(self) -> int:
        """Forget the devices whose first message is gone without an answer."""
        rows = self.db.execute(
            "SELECT endpoint FROM device WHERE stage = ? "
            "AND endpoint NOT IN (SELECT endpoint FROM queue)",
            (ASKED,),
        ).fetchall()
        for row in rows:
            self.remove(row["endpoint"])
        return len(rows)

    def device(self, endpoint: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM device WHERE endpoint = ?", (endpoint,)).fetchone()

    def devices(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM device ORDER BY rowid").fetchall()

    def newest(self) -> Optional[sqlite3.Row]:
        """The device that came last, or whose listener changed something last."""
        return self.db.execute("SELECT * FROM device ORDER BY rowid DESC LIMIT 1").fetchone()

    def put(
        self, endpoint: str, p256dh: str, auth: str, language: str, names: list[str], day: str
    ) -> bool:
        """Take a device in, or what has changed of it.  True if it is new."""
        new = self.device(endpoint) is None
        if new:
            self.db.execute(
                "INSERT INTO device (endpoint, p256dh, auth, language, names, since_day, "
                "seen_day) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (endpoint, p256dh, auth, language, json.dumps(names), day, day),
            )
        else:
            self.db.execute(
                "UPDATE device SET p256dh = ?, auth = ?, language = ?, names = ?, seen_day = ?, "
                "refused = 0 WHERE endpoint = ?",
                (p256dh, auth, language, json.dumps(names), day, endpoint),
            )
        self.db.commit()
        return new

    def remove(self, endpoint: str) -> bool:
        """Forget a device and what waits for it.  True if it was known."""
        self.db.execute("DELETE FROM queue WHERE endpoint = ?", (endpoint,))
        gone = self.db.execute("DELETE FROM device WHERE endpoint = ?", (endpoint,)).rowcount
        self.db.commit()
        return gone > 0

    def refused(self, endpoint: str) -> int:
        """Count that the push service refused a message for the device; how often by now."""
        self.db.execute("UPDATE device SET refused = refused + 1 WHERE endpoint = ?", (endpoint,))
        self.db.commit()
        row = self.device(endpoint)
        return row["refused"] if row else 0

    def taken(self, endpoint: str) -> None:
        """Its push service took a message for the device: it is one."""
        self.db.execute(
            "UPDATE device SET refused = 0, stage = ? WHERE endpoint = ? "
            "AND (refused > 0 OR stage < ?)",
            (SURE, endpoint, SURE),
        )
        self.db.commit()

    def forget_unseen(self, before_day: str) -> int:
        rows = self.db.execute(
            "SELECT endpoint FROM device WHERE seen_day < ?", (before_day,)
        ).fetchall()
        for row in rows:
            self.remove(row["endpoint"])
        return len(rows)

    # -- what was told -----------------------------------------------------------

    def told(self) -> set[int]:
        return {row[0] for row in self.db.execute("SELECT episode_id FROM told")}

    def mark_told(self, episode_ids: Iterable[int], now: datetime) -> None:
        """Not written before ``commit``: with the messages, or not at all."""
        self.db.executemany(
            "INSERT OR IGNORE INTO told (episode_id, told_utc) VALUES (?, ?)",
            [(episode_id, to_iso(now)) for episode_id in episode_ids],
        )

    def prune_told(self, before: datetime) -> None:
        self.db.execute("DELETE FROM told WHERE told_utc < ?", (to_iso(before),))
        self.db.commit()

    # -- what is on its way ------------------------------------------------------

    def enqueue(self, endpoint: str, episode_id: int, payload: str, now: datetime) -> None:
        """Not written before ``commit``."""
        self.db.execute(
            "INSERT INTO queue (endpoint, episode_id, payload, made_utc) VALUES (?, ?, ?, ?)",
            (endpoint, episode_id, payload, to_iso(now)),
        )

    def commit(self) -> None:
        self.db.commit()

    def waiting(self) -> list[sqlite3.Row]:
        """What is to be sent, the oldest first, each with the keys of its device."""
        return self.db.execute(
            "SELECT q.id, q.endpoint, q.payload, q.attempts, d.p256dh, d.auth, d.stage "
            "FROM queue q JOIN device d ON d.endpoint = q.endpoint ORDER BY q.id"
        ).fetchall()

    def count_waiting(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM queue").fetchone()[0]

    def sent(self, queue_id: int) -> None:
        self.db.execute("DELETE FROM queue WHERE id = ?", (queue_id,))
        self.db.commit()

    def tried(self, queue_id: int) -> None:
        self.db.execute("UPDATE queue SET attempts = attempts + 1 WHERE id = ?", (queue_id,))
        self.db.commit()

    def drop_stale(self, before: datetime) -> int:
        """Forget what has waited too long, and what waits for a device that is gone."""
        gone = self.db.execute(
            "DELETE FROM queue WHERE made_utc < ? OR endpoint NOT IN (SELECT endpoint FROM device)",
            (to_iso(before),),
        ).rowcount
        self.db.commit()
        return gone


# ---------------------------------------------------------------------------
# the run tells
# ---------------------------------------------------------------------------


@dataclass
class Told:
    """What one look at the programme did."""

    #: episodes that became news with this look
    episodes: int = 0
    #: messages written for them
    written: int = 0
    sent: int = 0
    #: devices that came since the last look: each is written to once
    new: int = 0
    #: devices a push service took the first message for
    confirmed: int = 0
    #: devices that were handed in and are none: no push service took a
    #: message for them
    made_up: int = 0
    #: devices that were told before and are no more: their push service says so
    gone: int = 0
    #: messages a push service did not take, and its last answer
    refused: int = 0
    answer: int = 0
    #: messages for which no push service could be reached, and what stood in the way
    unreached: int = 0
    why: str = ""
    #: messages that wait for the next run
    waiting: int = 0
    #: messages that waited too long
    dropped: int = 0
    #: devices forgotten because their page was not opened for long
    unseen: int = 0
    #: how many devices there are after this look, how many of them wait to
    #: be confirmed, and the most there may be
    devices: int = 0
    unsure: int = 0
    most: int = MAX_DEVICES
    #: more new devices than usual; the list is nearly full
    many: bool = False
    full: bool = False


def whole(item) -> bool:
    """True for an episode of ``publish.listed`` that is online from its start to its end."""
    row = item.row
    if not item.playable:
        return False
    return from_iso(row["covered_utc"] or row["ends_utc"]) >= from_iso(row["ends_utc"])


def message(cfg: Config, row, language: str) -> str:
    """What a device is sent about an episode: the worker of the page makes the words."""
    said = {
        "v": 1,
        "id": row["id"],
        "show": (row["show_name"] or "")[:MAX_NAME],
        "starts": row["starts_utc"],
        # minutes the clock of the station was ahead of UTC at the start
        "offset": row["utc_offset"],
        "lang": language,
        # both from the folder of the player: the app at this episode, and its symbol
        "url": f"{app.start_path(cfg)}#e={row['id']}&t=0",
        "icon": f"{cfg.app_dir.name}/{app.PLAIN[0][0]}",
    }
    return json.dumps(said, ensure_ascii=False, separators=(",", ":"))


def _plain(cfg: Config, language: str, kind: str) -> str:
    """A message that is about no episode: ``kind`` is "welcome" or "test"."""
    said = {
        "v": 1,
        kind: True,
        "lang": language if language in LANGUAGES else cfg.language,
        "url": app.start_path(cfg) or "./",
        "icon": f"{cfg.app_dir.name}/{app.PLAIN[0][0]}",
    }
    return json.dumps(said, ensure_ascii=False, separators=(",", ":"))


def _greet(cfg: Config, devices: Devices, now: datetime) -> int:
    """
    The first message for every device that came since the last look: it
    says that messages are on, and the answer of the push service says
    whether there is such a device.  Nothing is written before
    ``Devices.commit``.
    """
    came = devices.came()
    for device in came:
        devices.enqueue(device["endpoint"], 0, _plain(cfg, device["language"], "welcome"), now)
        devices.ask(device["endpoint"])
    return len(came)


def _news(devices: Devices, listed: list, now: datetime) -> list:
    """
    The episodes to tell of, the oldest first - and everything that is
    whole is remembered, so that it is told once or never.  Nothing is
    written before ``Devices.commit``.
    """
    complete = [item.row for item in listed if whole(item)]
    looked = devices.get(LOOKED)
    told = devices.told()
    new = [row for row in complete if row["id"] not in told]
    devices.mark_told([row["id"] for row in new], now)
    if looked is None or now - from_iso(looked) > LOOK_GAP:
        # the first look, or the first after a pause: from here on
        if new:
            logger.info("push: %d episode(s) online are not told of: told from now on", len(new))
        return []
    return [row for row in new if from_iso(row["ends_utc"]) > now - FRESH]


def _open(cfg: Config, news: list, kinds: Optional[dict]) -> list:
    """
    Of the new episodes, those somebody may be told of: not the ones of a
    show the station keeps out of the shows altogether (``[shows]``, the
    lists ``hidden_...``).  Such a show is no favourite on the page
    either - the repeat of a show is called like the show, and its
    listeners are told of the show once.  ``kinds``: the type of every
    show that has one (``Store.show_types``).
    """
    kinds = kinds or {}
    return [
        row
        for row in news
        if cfg.shows.listing(row["show_id"], row["show_name"], kinds.get(row["show_id"])) != "none"
    ]


def _write(cfg: Config, devices: Devices, news: list, now: datetime) -> int:
    """A message for every device whose listener marked the show of a new episode."""
    if not news:
        return 0
    marked = []
    for device in devices.devices():
        try:
            names = json.loads(device["names"])
        except ValueError:
            names = []
        marked.append((device, {name_key(name) for name in names} - {""}))
    written = 0
    for row in news:
        key = name_key(row["show_name"])
        for device, keys in marked:
            if key and key in keys:
                devices.enqueue(
                    device["endpoint"], row["id"], message(cfg, row, device["language"]), now
                )
                written += 1
    return written


def _hand_over(cfg: Config, key, row, now: datetime, send: Callable) -> tuple[int, str]:
    """Encrypt one message and give it to its push service.  Its answer, as ``post`` gives it."""
    try:
        body = encrypt(row["payload"].encode("utf-8"), unb64(row["p256dh"]), unb64(row["auth"]))
    except ValueError:
        # keys nothing can be sent with: as if the device were gone
        return 410, ""
    headers = {
        "Authorization": vapid(key, row["endpoint"], cfg.push.contact, now),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(TTL_SECONDS),
        "Urgency": "normal",
    }
    return send(row["endpoint"], headers, body)


def _send(
    cfg: Config, devices: Devices, now: datetime, found: Told, send: Callable, budget: float
) -> None:
    """Hand over what waits, several at a time, for as long as a run may take for it."""
    found.dropped = devices.drop_stale(now - QUEUE_FOR)
    found.made_up += devices.forget_unanswered()
    rows = devices.waiting()
    if not rows:
        return
    key = load_key(cfg)
    ends = time.monotonic() + budget
    # devices that are gone, those whose push service said "not now", and
    # those a message was taken for in this run
    lost: set[str] = set()
    later: set[str] = set()
    proven: set[str] = set()

    def forget(endpoint: str, sure: bool) -> None:
        devices.remove(endpoint)
        lost.add(endpoint)
        if sure:
            found.gone += 1
        else:
            found.made_up += 1

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        while rows and time.monotonic() < ends:
            # one message for a device at a time, in the order they were written
            batch, rest, busy = [], [], set()
            for row in rows:
                if row["endpoint"] in lost or row["endpoint"] in later:
                    continue
                if len(batch) < WORKERS * 2 and row["endpoint"] not in busy:
                    busy.add(row["endpoint"])
                    batch.append(row)
                else:
                    rest.append(row)
            rows = rest
            answers = pool.map(lambda row: _hand_over(cfg, key, row, now, send), batch)
            for row, (answer, why) in zip(batch, answers):
                endpoint = row["endpoint"]
                # as it stands now: the rows were read before anything was sent
                sure = row["stage"] >= SURE or endpoint in proven
                if 200 <= answer < 300:
                    # the device first: a run that is cut short here leaves a
                    # message to send again, not a device without an answer
                    devices.taken(endpoint)
                    devices.sent(row["id"])
                    proven.add(endpoint)
                    found.sent += 1
                    if not sure:
                        found.confirmed += 1
                elif answer in (404, 410) or not endpoint_ok(cfg, endpoint):
                    # the browser has given the address up - or there never was one
                    forget(endpoint, sure)
                elif answer == 0 or answer == 429 or answer >= 500:
                    if answer == 0:
                        found.unreached += 1
                        found.why = why
                    if not sure and row["attempts"] + 1 >= CONFIRM_TRIES:
                        # never an answer: nothing to count on
                        forget(endpoint, sure)
                    else:
                        # not now: the next run tries again
                        devices.tried(row["id"])
                        later.add(endpoint)
                else:
                    found.refused += 1
                    found.answer = answer
                    if not sure:
                        # a first message that is not taken: no device to keep
                        forget(endpoint, sure)
                    else:
                        devices.sent(row["id"])
                        if devices.refused(endpoint) >= GIVE_UP_AFTER:
                            forget(endpoint, sure)
    found.waiting = devices.count_waiting()


def tell(
    cfg: Config,
    now: datetime,
    listed: list,
    send: Optional[Callable] = None,
    budget: float = BUDGET_SECONDS,
    kinds: Optional[dict] = None,
) -> Told:
    """
    One look at what is online (``publish.listed``): write the messages for
    what is new, and hand over what waits.  Raises ``PushError`` where
    messages cannot work at all - no package, no key.  ``kinds``: the types
    of the shows, for the shows the station keeps out by their type.
    """
    found = Told()
    with Devices(db_path(cfg)) as devices:
        before = devices.get(LOOKED)
        # what is told and the messages for it are written together or not at
        # all: a run that is cut short tells in the next one, and never twice.
        # What nobody is told of is remembered like the rest: a show that is
        # let into the shows later brings no news of what was online before
        news = _open(cfg, _news(devices, listed, now), kinds)
        found.episodes = len(news)
        # before the news, so that it is the first thing a device gets
        found.new = _greet(cfg, devices, now)
        found.written = _write(cfg, devices, news, now)
        devices.set(LOOKED, to_iso(now))
        _send(cfg, devices, now, found, send or post, budget)
        devices.prune_told(now - TOLD_FOR)
        found.unseen = devices.forget_unseen((now - timedelta(days=UNSEEN_DAYS)).date().isoformat())
        found.devices, found.unsure = devices.count(), devices.count_unsure()
    found.most = MAX_DEVICES
    # the time the new devices came in: since the last look, a run apart
    minutes = (now - from_iso(before)).total_seconds() / 60 if before else 5.0
    found.many = found.new >= MANY_A_MINUTE * max(2.0, minutes)
    found.full = found.devices >= NEARLY_FULL * MAX_DEVICES
    if found.new or found.confirmed or found.made_up:
        logger.info(
            "push: %d new device(s) written to; %d confirmed, %d forgotten as none",
            found.new,
            found.confirmed,
            found.made_up,
        )
    if found.episodes or found.sent or found.gone or found.waiting or found.dropped:
        logger.info(
            "push: %d new episode(s), %d message(s) written; %d sent, %d waiting, "
            "%d device(s) gone, %d message(s) given up",
            found.episodes,
            found.written,
            found.sent,
            found.waiting,
            found.gone,
            found.dropped,
        )
    if found.refused:
        logger.warning(
            "push: %d message(s) refused by a push service (its last answer: %d)",
            found.refused,
            found.answer,
        )
    if found.unreached:
        logger.warning(
            "push: for %d message(s) no push service could be reached (%s); the next run tries",
            found.unreached,
            found.why or "no answer",
        )
    if found.unseen:
        logger.info("push: %d device(s) forgotten, not seen for %d days", found.unseen, UNSEEN_DAYS)
    return found


def send_test(
    cfg: Config, now: datetime, send: Optional[Callable] = None
) -> tuple[int, int, str]:
    """
    A message that says nothing but that messages work, to the device that
    came last.  How many devices there are, and the answer of its push
    service as ``post`` gives it (-1: there is no device).
    """
    with Devices(db_path(cfg)) as devices:
        count = devices.count()
        device = devices.newest()
        if device is None:
            return count, -1, ""
        row = {
            "endpoint": device["endpoint"],
            "p256dh": device["p256dh"],
            "auth": device["auth"],
            "payload": _plain(cfg, device["language"], "test"),
        }
        return (count, *_hand_over(cfg, load_key(cfg), row, now, send or post))
