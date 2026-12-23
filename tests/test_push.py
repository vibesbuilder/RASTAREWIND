"""Messages to the devices of listeners: the encryption, the devices, what a run tells."""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import ipaddress
import logging
import re
import sqlite3
import struct
import sys
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from conftest import NOW, RUNNING, SHOWS
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from helpers import at

from rastarewind import app, player, push, pushserve
from rastarewind.__main__ import main
from rastarewind.config import App, Config, Push, Shows
from rastarewind.timeutil import to_iso

PLAYER = "https://rewind.example.org/listen/"
ORIGIN = "https://rewind.example.org"
CONTACT = "mailto:tech@example.org"
ENDPOINT = "https://fcm.googleapis.com/fcm/send/one"


def config(tmp_path, **changes) -> Config:
    settings = {
        "data_dir": tmp_path / "data",
        "public_base_url": PLAYER,
        "app": App(enabled=True),
        "push": Push(enabled=True, contact=CONTACT),
    }
    return Config(**{**settings, **changes})


class Device:
    """What a browser keeps for itself, and what it hands to a page."""

    def __init__(self) -> None:
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.point = self.private.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.auth = bytes(range(16))

    def read(self, body: bytes, auth: bytes | None = None) -> bytes:
        """Open a message the way RFC 8291 has the receiver do it."""
        salt, size, length = body[:16], struct.unpack(">I", body[16:20])[0], body[20]
        theirs, sealed = body[21 : 21 + length], body[21 + length :]
        shared = self.private.exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs)
        )

        def step(key: bytes, data: bytes) -> bytes:
            return hmac.new(key, data, hashlib.sha256).digest()

        info = b"WebPush: info\x00" + self.point + theirs + b"\x01"
        secret = step(salt, step(step(auth or self.auth, shared), info))
        key = step(secret, b"Content-Encoding: aes128gcm\x00\x01")[:16]
        nonce = step(secret, b"Content-Encoding: nonce\x00\x01")[:12]
        plain = AESGCM(key).decrypt(nonce, sealed, None)
        assert size == 4096
        # one record, the last one
        assert plain.endswith(b"\x02")
        return plain[:-1]

    def says(self, endpoint: str = ENDPOINT, names=("Morning Show",), lang: str = "de") -> bytes:
        """What the page of the player sends for this device."""
        return json.dumps(
            {
                "endpoint": endpoint,
                "keys": {"p256dh": push.b64(self.point), "auth": push.b64(self.auth)},
                "names": list(names),
                "lang": lang,
            }
        ).encode()


def all_known(cfg: Config) -> None:
    """Every device there is has been confirmed: its push service took a message for it."""
    with push.Devices(push.db_path(cfg)) as devices:
        devices.db.execute("UPDATE device SET stage = ?", (push.SURE,))
        devices.commit()


def take_in(cfg: Config, device: Device, key: bool = True, known: bool = True, **said) -> None:
    """
    A device switches messages on - at a station whose run has made its
    key.  ``known``: and a run has confirmed it since, which is what most
    of the tests here start from.
    """
    if key:
        push.load_key(cfg, make=True)
    assert pushserve.take(cfg, "subscribe", device.says(**said), pushserve.Gate()) == 204
    if known:
        all_known(cfg)


def item(number: int, name: str, ends, covered=None, playable: bool = True, show: int = 7):
    """An episode as ``publish.listed`` gives it."""
    row = {
        "id": number,
        "show_id": show,
        "show_name": name,
        "starts_utc": to_iso(ends - timedelta(hours=1)),
        "ends_utc": to_iso(ends),
        "covered_utc": to_iso(covered or ends),
        "utc_offset": 120,
    }
    return SimpleNamespace(row=row, playable=playable, until=ends + timedelta(days=7))


class Service:
    """A push service that takes everything, or answers what it is told to."""

    def __init__(self, answer=(201, "")) -> None:
        self.answer = answer
        self.got: list[tuple[str, dict, bytes]] = []

    def __call__(self, endpoint, headers, body):
        self.got.append((endpoint, headers, body))
        return self.answer


def looked(cfg: Config, when=NOW) -> None:
    """The run has looked before: from here on what becomes whole is news."""
    assert push.tell(cfg, when, [], Service()).episodes == 0


# ---------------------------------------------------------------------------
# the encryption
# ---------------------------------------------------------------------------


def test_the_encryption_is_that_of_the_standard():
    """RFC 8291, appendix A: the same keys and salt give the same bytes."""
    sender = ec.derive_private_key(
        int.from_bytes(push.unb64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"),
        ec.SECP256R1(),
    )
    body = push.encrypt(
        b"When I grow up, I want to be a watermelon",
        push.unb64(
            "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
            "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
        ),
        push.unb64("BTBZMqHH6r4Tts7J_aSIgg"),
        sender=sender,
        salt=push.unb64("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert push.b64(body[:86]) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
        "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"
    )
    assert push.b64(body[86:]) == (
        "8pfeW0KbunFT06SuDKoJH9Ql87S1QUrdirN6GcG7sFz1y1sqLgVi1VhjVkHsUoEsbI_0LpXMuGvnzQ"
    )


def test_a_device_reads_its_message_and_nobody_else():
    device, other = Device(), Device()
    body = push.encrypt("Grüße".encode(), device.point, device.auth)
    assert device.read(body).decode() == "Grüße"
    with pytest.raises(InvalidTag):
        other.read(body)
    with pytest.raises(InvalidTag):
        device.read(body, auth=bytes(16))


def test_every_message_is_sealed_anew():
    device = Device()
    one = push.encrypt(b"same", device.point, device.auth)
    two = push.encrypt(b"same", device.point, device.auth)
    # another salt and another key of the sender each time
    assert one[:16] != two[:16] and one[21:86] != two[21:86] and one[86:] != two[86:]


@pytest.mark.parametrize(
    "payload, point, auth",
    [
        (b"x" * (push.MAX_PAYLOAD + 1), None, bytes(16)),
        (b"x", None, bytes(15)),
        (b"x", bytes(65), bytes(16)),
        (b"x", b"\x04" + bytes(64), bytes(16)),
        (b"x", b"\x04" + bytes(63), bytes(16)),
    ],
)
def test_what_cannot_be_sealed_is_refused(payload, point, auth):
    with pytest.raises(ValueError):
        push.encrypt(payload, point or Device().point, auth)


def test_who_sends_is_signed_for_the_push_service(tmp_path):
    cfg = config(tmp_path)
    key = push.load_key(cfg, make=True)
    line = push.vapid(key, "https://updates.push.services.mozilla.com/wpush/v2/abc", CONTACT, NOW)
    assert line.startswith("vapid t=")
    token, public = line[len("vapid t=") :].split(", k=")
    # the page asked its browser for an address with this very key
    assert public == push.page_key(cfg)
    head, claims, signature = token.split(".")
    assert json.loads(push.unb64(head)) == {"typ": "JWT", "alg": "ES256"}
    said = json.loads(push.unb64(claims))
    assert said["aud"] == "https://updates.push.services.mozilla.com"
    assert said["sub"] == CONTACT
    # RFC 8292: good for a day at the most
    assert 0 < said["exp"] - int(NOW.timestamp()) <= 24 * 3600
    raw = push.unb64(signature)
    assert len(raw) == 64
    key.public_key().verify(
        encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
        f"{head}.{claims}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )


# ---------------------------------------------------------------------------
# the key of the station
# ---------------------------------------------------------------------------


def test_the_key_is_made_once_and_kept(tmp_path):
    cfg = config(tmp_path)
    first = push.page_key(cfg)
    assert len(push.unb64(first)) == 65 and push.unb64(first)[0] == 4
    written = push.key_path(cfg).read_bytes()
    assert written.startswith(b"-----BEGIN PRIVATE KEY-----")
    assert push.page_key(cfg) == first
    assert push.key_path(cfg).read_bytes() == written
    # never served: not in the public folder
    assert cfg.public_dir not in push.key_path(cfg).parents
    # what the service writes lies apart: it can be given that folder alone
    assert push.db_path(cfg).parent.is_dir()
    assert push.key_path(cfg).parent == cfg.push_dir
    assert push.db_path(cfg).parent == cfg.push_dir / "service"


def test_the_worker_calls_the_page_what_the_app_calls_it():
    """The title of a message that names no show."""
    worker = (player.WEB_DIR / "sw.js").read_text(encoding="utf-8")
    assert re.findall(r'^      title: "([^"]+)",$', worker, re.M) == list(app.TITLES.values())
    assert app.PLAIN[0][0] == "icon-192.png"


def test_the_key_the_page_is_told_is_one_the_script_takes(tmp_path):
    script = (player.WEB_DIR / "player.js").read_text(encoding="utf-8")
    script = script[script.index("function pushKeyOf(value) {") :]
    script = script[: script.index("\n  }\n")]
    (pattern,) = re.findall(r"return /(\^.+\$)/\.test\(asked\) \? asked : \"\";", script)
    for number in range(5):
        assert re.fullmatch(pattern, push.page_key(config(tmp_path / str(number))))
    # ... and a mark nobody filled in is none
    assert not re.fullmatch(pattern, player.PUSH_MARK)


def test_no_key_and_no_folder_while_messages_are_off(tmp_path):
    cfg = config(tmp_path, push=Push())
    assert push.page_key(cfg) == ""
    assert not cfg.push_dir.exists()


def test_a_file_that_is_no_key_is_said_and_stays(tmp_path):
    cfg = config(tmp_path)
    cfg.push_dir.mkdir(parents=True)
    push.key_path(cfg).write_bytes(b"not a key")
    with pytest.raises(push.PushError, match="key.pem does not hold a key"):
        push.page_key(cfg)
    assert push.key_path(cfg).read_bytes() == b"not a key"


def test_a_missing_key_is_not_made_by_the_sending(tmp_path):
    with pytest.raises(push.PushError, match="is not there"):
        push.load_key(config(tmp_path))


def test_without_the_package_it_is_said(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "cryptography.hazmat.primitives.asymmetric", None)
    with pytest.raises(push.PushError, match="need the Python package 'cryptography'"):
        push.page_key(config(tmp_path))


# ---------------------------------------------------------------------------
# names and addresses
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name, key",
    [
        ("Morning Show", "morning show"),
        ("  MORNING   show ", "morning show"),
        ("Cafe\u0301 Jazz", "caf\u00e9 jazz"),
        ("", ""),
        (None, ""),
        (7, ""),
    ],
)
def test_a_name_is_compared_the_way_the_page_compares_it(name, key):
    assert push.name_key(name) == key


def test_the_page_and_the_run_compare_names_alike():
    """``nameKey`` of the script: composed letters, single spaces, small letters."""
    script = (player.WEB_DIR / "player.js").read_text(encoding="utf-8")
    twin = script[script.index("function nameKey(name) {") :]
    twin = twin[: twin.index("\n  }\n")]
    assert 'said.normalize("NFC")' in twin
    assert 'said.replace(/\\s+/g, " ").trim().toLowerCase()' in twin


def test_names_are_kept_clean():
    names = ["Morning  Show", "morning show", " Evening Jazz ", "", 7, None, "x" * 201]
    assert push.clean_names(names) == ["Morning Show", "Evening Jazz"]
    assert push.clean_names("Morning Show") == []
    assert push.clean_names(None) == []
    many = [f"Show {number}" for number in range(push.MAX_NAMES + 20)]
    assert len(push.clean_names(many)) == push.MAX_NAMES


@pytest.mark.parametrize(
    "endpoint, allowed",
    [
        ("https://fcm.googleapis.com/fcm/send/abc", True),
        ("https://fcm.googleapis.com/wp/abc", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/abc", True),
        ("https://web.push.apple.com/abc", True),
        ("https://wns2-par02p.notify.windows.com/w/?token=abc", True),
        ("http://fcm.googleapis.com/fcm/send/abc", False),
        ("https://fcm.googleapis.com.example.org/fcm/send/abc", False),
        ("https://examplefcm.googleapis.com.evil.example/abc", False),
        ("https://notfcm.googleapis.com/abc", False),
        ("https://push.example.org/abc", False),
        # somebody named before the host - a host of the push service all the same
        ("https://user@example.org.fcm.googleapis.com/abc", False),
        ("https://example.org.fcm.googleapis.com/abc", True),
        ("https://fcm.googleapis.com/abc#part", False),
        ("https://127.0.0.1/abc", False),
        ("http://localhost:9000/abc", False),
        ("ftp://fcm.googleapis.com/abc", False),
        ("https://fcm.googleapis.com/" + "x" * push.MAX_ENDPOINT, False),
        ("", False),
        (None, False),
        (7, False),
        ("https://[::1", False),
    ],
)
def test_a_message_goes_to_the_push_services_of_the_browsers_alone(tmp_path, endpoint, allowed):
    assert push.endpoint_ok(config(tmp_path), endpoint) is allowed


def test_a_station_tried_on_one_machine_may_send_to_that_machine(tmp_path):
    local = config(tmp_path, public_base_url="http://localhost:8137/")
    assert push.endpoint_ok(local, "http://localhost:9000/abc")
    assert push.endpoint_ok(local, "http://127.0.0.1:9000/abc")
    assert not push.endpoint_ok(local, "http://192.168.1.20:9000/abc")
    assert not push.endpoint_ok(local, "http://push.example.org/abc")


# ---------------------------------------------------------------------------
# the service
# ---------------------------------------------------------------------------


def ask(cfg: Config, body: bytes, action: str = "subscribe", gate=None, **changes) -> int:
    headers = {
        "Origin": ORIGIN,
        "Content-Type": "application/json",
        "Content-Length": str(len(body)),
        **changes,
    }
    headers = {name: value for name, value in headers.items() if value is not None}
    return pushserve.answer(
        cfg, gate or pushserve.Gate(), "POST", f"/listen/push/{action}", headers, lambda n: body[:n]
    )


def test_a_device_comes_changes_and_goes(tmp_path):
    cfg, device = config(tmp_path), Device()
    assert ask(cfg, device.says(names=["Morning  Show", "morning show", 7])) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        row = devices.device(ENDPOINT)
        assert push.unb64(row["p256dh"]) == device.point and push.unb64(row["auth"]) == device.auth
        assert json.loads(row["names"]) == ["Morning Show"]
        assert row["language"] == "de"
        # of a device: nothing but what the page handed over, and two days
        assert set(row.keys()) == {
            "endpoint",
            "p256dh",
            "auth",
            "language",
            "names",
            "since_day",
            "seen_day",
            "refused",
            "stage",
        }
        # nothing is known of it yet
        assert row["stage"] == push.CAME
    assert ask(cfg, device.says(names=["Evening Jazz"], lang="en")) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 1
        row = devices.device(ENDPOINT)
        assert json.loads(row["names"]) == ["Evening Jazz"] and row["language"] == "en"
    gone = json.dumps({"endpoint": ENDPOINT}).encode()
    assert ask(cfg, gone, "unsubscribe") == 204
    # twice is as good as once
    assert ask(cfg, gone, "unsubscribe") == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 0


def test_a_language_the_player_does_not_speak_is_that_of_the_station(tmp_path):
    cfg, device = config(tmp_path, language="de"), Device()
    assert ask(cfg, device.says(lang="fr")) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.device(ENDPOINT)["language"] == "de"


def test_only_a_page_of_the_player_is_answered(tmp_path):
    cfg, body = config(tmp_path), Device().says()
    assert ask(cfg, body, Origin="https://www.example.org") == 403
    assert ask(cfg, body, Origin="http://rewind.example.org") == 403
    assert ask(cfg, body, Origin=None) == 403
    assert ask(cfg, body, **{"Content-Type": "text/plain"}) == 415
    assert ask(cfg, body, **{"Content-Type": None}) == 415
    assert ask(cfg, body, **{"Content-Type": "application/json; charset=utf-8"}) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 1


def test_a_request_has_a_length_and_a_small_one(tmp_path):
    cfg, body = config(tmp_path), Device().says()
    assert ask(cfg, body, **{"Content-Length": None}) == 411
    assert ask(cfg, body, **{"Content-Length": "many"}) == 411
    assert ask(cfg, body, **{"Content-Length": "0"}) == 400
    assert ask(cfg, body, **{"Content-Length": str(pushserve.MAX_BODY + 1)}) == 413
    # shorter than it said
    assert ask(cfg, body, **{"Content-Length": str(len(body) + 5)}) == 400
    assert not push.db_path(cfg).exists()


@pytest.mark.parametrize(
    "change",
    [
        lambda said: "not json",
        lambda said: [said],
        lambda said: {**said, "endpoint": "https://push.example.org/abc"},
        lambda said: {**said, "endpoint": None},
        lambda said: {**said, "keys": "none"},
        lambda said: {**said, "keys": {**said["keys"], "p256dh": "AAAA"}},
        lambda said: {**said, "keys": {**said["keys"], "p256dh": push.b64(b"\x02" + bytes(64))}},
        lambda said: {**said, "keys": {**said["keys"], "auth": push.b64(bytes(15))}},
        lambda said: {**said, "keys": {**said["keys"], "auth": "not/base64="}},
        lambda said: {**said, "keys": {"p256dh": said["keys"]["p256dh"]}},
    ],
)
def test_what_is_no_device_is_refused(tmp_path, change):
    cfg = config(tmp_path)
    said = change(json.loads(Device().says()))
    body = said.encode() if isinstance(said, str) else json.dumps(said).encode()
    assert ask(cfg, body) == 400
    assert not push.db_path(cfg).exists()
    assert ask(cfg, b"\xff\xfe") == 400


def test_other_addresses_are_not_there(tmp_path):
    cfg, gate, body = config(tmp_path), pushserve.Gate(), Device().says()
    headers = {
        "Origin": ORIGIN,
        "Content-Type": "application/json",
        "Content-Length": str(len(body)),
    }

    def at_path(method: str, path: str) -> int:
        return pushserve.answer(cfg, gate, method, path, headers, lambda n: body[:n])

    # the service is there
    assert at_path("GET", "/listen/push/") == 204
    assert at_path("GET", "/listen/push/?x=1") == 204
    assert at_path("GET", "/listen/push/subscribe") == 404
    assert at_path("POST", "/push/subscribe") == 404
    assert at_path("POST", "/listen/push/other") == 404
    assert at_path("POST", "/listen/push/") == 404
    assert at_path("PUT", "/listen/push/subscribe") == 404
    assert at_path("POST", "/listen/programme.json") == 404
    assert not push.db_path(cfg).exists()
    # a player at the root of its name
    root = config(tmp_path, public_base_url="https://rewind.example.org")
    assert pushserve.folder_path(root) == "/"
    assert pushserve.answer(root, gate, "GET", "/push/", {}, None) == 204


def test_no_more_devices_than_the_most(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    monkeypatch.setattr(push, "MAX_DEVICES", 2)
    for number in range(2):
        assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}{number}")) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}-more")) == 503
    # one that is known says what has changed all the same
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}0", names=["Evening Jazz"])) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 2


def test_new_devices_come_a_few_at_a_time(tmp_path):
    cfg, gate = config(tmp_path), pushserve.Gate(most=2, seconds=60)
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}0"), gate=gate) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}1"), gate=gate) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}2"), gate=gate) == 429
    # who is known is not held up, and neither is who goes
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}0"), gate=gate) == 204
    gone = json.dumps({"endpoint": f"{ENDPOINT}1"}).encode()
    assert ask(cfg, gone, "unsubscribe", gate=gate) == 204


def test_the_gate_opens_again_with_time():
    gate, clock = pushserve.Gate(most=1, seconds=60), [100.0]
    assert gate.passes(clock=lambda: clock[0])
    assert not gate.passes(clock=lambda: clock[0])
    clock[0] += 61
    assert gate.passes(clock=lambda: clock[0])


def test_no_more_devices_wait_to_be_confirmed_than_the_most(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    monkeypatch.setattr(push, "MAX_WAITING", 2)
    for number in range(2):
        assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}{number}")) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}-more")) == 503
    # a run has confirmed them: there is room again
    all_known(cfg)
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}-more")) == 204
    with push.Devices(push.db_path(cfg)) as devices:
        assert (devices.count(), devices.count_unsure()) == (3, 1)


def v6(network: int, host: int) -> str:
    """An address of a network of its own - made, so that none stands in this file."""
    return str(ipaddress.IPv6Address((0xFD00 << 112) | (network << 64) | host))


def test_where_a_device_comes_from_is_what_the_web_server_says():
    def of(said):
        return pushserve.address_of({} if said is None else {"X-Forwarded-For": said})

    assert of("192.168.1.7") == "192.168.1.7"
    # what was sent along stands before what the web server wrote itself
    assert of("192.168.1.99, 192.168.1.7") == "192.168.1.7"
    # a network, not one of its many addresses
    assert of(v6(5, 1)) == of(v6(5, 0xFFFF_0000_1234)) == of(f"[{v6(5, 9)}]")
    assert of(v6(5, 1)) != of(v6(6, 1)) and of(v6(5, 1)).endswith("/64")
    assert of("::ffff:192.168.1.7") == "192.168.1.7"
    for nothing in (None, "", "unknown", "192.168.1.7:4711", "192.168.1.7, somebody"):
        assert of(nothing) is None
    # the header twice, as a request may carry it: still the last word
    twice = http.client.HTTPMessage()
    twice["X-Forwarded-For"] = "192.168.1.99"
    twice["X-Forwarded-For"] = "192.168.1.98, 192.168.1.7"
    assert pushserve.address_of(twice) == "192.168.1.7"
    assert pushserve.address_of(http.client.HTTPMessage()) is None


def test_one_address_brings_a_few_new_devices_and_no_more(tmp_path):
    cfg, gate = config(tmp_path), pushserve.Gate(each=2)
    one, other = {"X-Forwarded-For": "192.168.1.7"}, {"X-Forwarded-For": "192.168.1.8"}
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}0"), gate=gate, **one) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}1"), gate=gate, **one) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}2"), gate=gate, **one) == 429
    # another address is not held up by that, and neither is a device that is known
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}3"), gate=gate, **other) == 204
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}0", names=["X"]), gate=gate, **one) == 204
    gone = json.dumps({"endpoint": f"{ENDPOINT}1"}).encode()
    assert ask(cfg, gone, "unsubscribe", gate=gate, **one) == 204
    # a place that was used stays used: going and coming again brings no more
    assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}1"), gate=gate, **one) == 429
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 2


def test_without_a_word_of_the_web_server_nothing_is_counted_by_address(tmp_path):
    cfg, gate = config(tmp_path), pushserve.Gate(each=1)
    for number in range(3):
        assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}{number}"), gate=gate) == 204
    assert gate.addresses() == 0


def test_one_sender_cannot_take_the_places_of_everybody():
    gate, clock = pushserve.Gate(most=3, seconds=60, each=2, each_seconds=600), [100.0]

    def passes(address):
        return gate.passes(address, clock=lambda: clock[0])

    assert [passes("a") for _ in range(5)] == [True, True, False, False, False]
    # two of three places are taken, and the third is still there for another
    assert passes("b") and not passes("c")
    # a minute later the places of all are free again, the share of "a" is not
    clock[0] += 61
    assert not passes("a") and passes("c")
    clock[0] += 600
    assert passes("a")


def test_an_address_is_held_only_while_it_is_counted():
    gate, clock = pushserve.Gate(most=2, seconds=60, each=1, each_seconds=600), [0.0]

    def passes(address):
        return gate.passes(address, clock=lambda: clock[0])

    assert passes("a") and passes("b")
    # who is turned away is not held: there are never more than were let through
    assert not any(passes(f"more-{number}") for number in range(50))
    assert gate.addresses() == 2
    clock[0] += 599
    assert not passes("a") and gate.addresses() == 2
    clock[0] += 2
    assert gate.passes(clock=lambda: clock[0]) and gate.addresses() == 0


def test_that_devices_are_turned_away_is_said_once_in_a_while(tmp_path, monkeypatch, caplog):
    cfg = config(tmp_path)
    monkeypatch.setattr(push, "MAX_DEVICES", 0)
    monkeypatch.setattr(pushserve, "_said_at", {})
    with caplog.at_level(logging.WARNING, logger="rastarewind.pushserve"):
        for number in range(5):
            assert ask(cfg, Device().says(endpoint=f"{ENDPOINT}{number}")) == 503
    assert caplog.text.count("devices are turned away") == 1


@pytest.fixture
def running(tmp_path):
    """The service as it runs, on a free port; yields the configuration and a way to ask."""
    cfg = config(tmp_path)
    server = pushserve.make_server(cfg, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]

    def request(method: str, path: str, body: bytes = b"", **headers):
        connection = http.client.HTTPConnection(host, port, timeout=10)
        try:
            connection.request(method, path, body=body or None, headers=headers)
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    yield cfg, request, host
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def test_the_service_listens_on_this_machine_and_says_nothing(running, caplog):
    cfg, request, host = running
    assert host == "127.0.0.1" == pushserve.HOST
    body = Device().says()
    headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
    with caplog.at_level(logging.INFO, logger="rastarewind.pushserve"):
        status, answered, content = request("POST", "/listen/push/subscribe", body, **headers)
        assert (status, content) == (204, b"")
        assert answered["Cache-Control"] == "no-store"
        # no page of another place is told that it may ask
        assert answered["Access-Control-Allow-Origin"] is None
        assert "Python" not in answered["Server"]
        assert request("GET", "/listen/push/")[0] == 204
        assert request("GET", "/listen/")[0] == 404
        assert request("POST", "/listen/push/subscribe", body, Origin="https://x.example")[0] == 403
        gone = json.dumps({"endpoint": ENDPOINT}).encode()
        assert request("POST", "/listen/push/unsubscribe", gone, **headers)[0] == 204
    said = [record.getMessage() for record in caplog.records]
    assert said == ["a device came; 1 in all", "a device left; 0 in all"]
    # the file is there before the first device comes
    assert push.db_path(cfg).is_file()


def test_the_address_a_device_comes_from_is_counted_and_written_nowhere(running, caplog):
    cfg, request, _ = running
    address = "192.168.1.77"
    headers = {"Origin": ORIGIN, "Content-Type": "application/json", "X-Forwarded-For": address}
    with caplog.at_level(logging.DEBUG, logger="rastarewind"):
        answers = [
            request("POST", "/listen/push/subscribe", Device().says(endpoint=f"{ENDPOINT}{n}"),
                    **headers)[0]
            for n in range(pushserve.NEW_PER_ADDRESS + 2)
        ]
    # counted: as many as one address may bring, and the others are turned away
    assert answers == [204] * pushserve.NEW_PER_ADDRESS + [429, 429]
    # ... and written nowhere: not into the log, not into the file of the devices
    assert address not in caplog.text
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == pushserve.NEW_PER_ADDRESS
        for table in ("device", "meta", "queue", "told"):
            for row in devices.db.execute(f"SELECT * FROM {table}"):
                assert address not in " ".join(str(value) for value in tuple(row))
    for file in push.service_dir(cfg).iterdir():
        assert address.encode() not in file.read_bytes(), file.name


def test_the_service_does_not_run_while_messages_are_off(tmp_path, capsys):
    path = tmp_path / "rastarewind.toml"
    path.write_text(f'[rastarewind]\ndata_dir = "{(tmp_path / "data").as_posix()}"\n', "utf-8")
    assert main(["push-serve", "--config", str(path)]) == 1
    assert "messages to devices are off" in capsys.readouterr().err
    # nothing is written where nothing was switched on
    assert not (tmp_path / "data").exists()


def test_the_service_says_so_where_it_may_not_write(tmp_path, capsys):
    """Its folder is made by a run; before that it ends with a line, not with a trace."""
    cfg = config(tmp_path)
    cfg.push_dir.mkdir(parents=True)
    # something stands where the folder would be: nothing can be written into it
    push.service_dir(cfg).write_bytes(b"")
    try:
        assert pushserve.serve(cfg) == 1
    finally:
        for handler in list(pushserve.logger.handlers):
            handler.close()
            pushserve.logger.removeHandler(handler)
    said = capsys.readouterr().err
    assert "cannot write into" in said and "Traceback" not in said


# ---------------------------------------------------------------------------
# what a run tells
# ---------------------------------------------------------------------------


def test_the_first_look_tells_nothing(tmp_path):
    cfg, device, service = config(tmp_path), Device(), Service()
    take_in(cfg, device)
    online = [item(1, "Morning Show", NOW - timedelta(hours=1))]
    found = push.tell(cfg, NOW, online, service)
    assert (found.episodes, found.written, found.sent) == (0, 0, 0)
    assert service.got == []
    # and what was online then is never told
    assert push.tell(cfg, NOW + timedelta(minutes=5), online, service).episodes == 0
    assert service.got == []


def test_a_whole_episode_of_a_marked_show_is_told_once(tmp_path):
    cfg, device, service = config(tmp_path), Device(), Service()
    take_in(cfg, device, names=["Morning  Show", "Evening Jazz"])
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    online = [
        # other letters, the same name
        item(2, "MORNING SHOW", later - timedelta(minutes=5)),
        # not marked
        item(3, "Example Magazine", later - timedelta(minutes=5)),
        # still running: online up to now, not to its end
        item(4, "Evening Jazz", later + timedelta(minutes=30), covered=later),
        # on its way, no file yet
        item(5, "Evening Jazz", later - timedelta(minutes=5), playable=False),
    ]
    found = push.tell(cfg, later, online, service)
    assert (found.episodes, found.written, found.sent, found.waiting) == (2, 1, 1, 0)
    endpoint, headers, body = service.got[0]
    assert endpoint == ENDPOINT
    assert headers["Content-Encoding"] == "aes128gcm"
    assert headers["TTL"] == str(push.TTL_SECONDS)
    assert headers["Authorization"].startswith("vapid t=")
    assert headers["Authorization"].endswith(f", k={push.page_key(cfg)}")
    assert json.loads(device.read(body)) == {
        "v": 1,
        "id": 2,
        "show": "MORNING SHOW",
        "starts": to_iso(later - timedelta(minutes=65)),
        "offset": 120,
        "lang": "de",
        "url": "./?layout=stage#e=2&t=0",
        "icon": "app/icon-192.png",
    }
    # the next runs: nothing again, whatever is delivered anew
    assert push.tell(cfg, later + timedelta(minutes=5), online, service).written == 0
    assert len(service.got) == 1
    # the running one has ended and is whole
    online[2] = item(4, "Evening Jazz", later + timedelta(minutes=30))
    found = push.tell(cfg, later + timedelta(minutes=35), online, service)
    assert (found.episodes, found.written, found.sent) == (1, 1, 1)
    assert json.loads(device.read(service.got[1][2]))["id"] == 4


def test_nobody_is_told_of_a_show_the_station_keeps_out_of_the_shows(tmp_path):
    kept_out = Shows(
        search_only_names=frozenset({"evening jazz"}),
        hidden_ids=frozenset({31}),
        hidden_names=frozenset({"night mix"}),
        hidden_types=frozenset({"repeat"}),
    )
    cfg, device, service = config(tmp_path, shows=kept_out), Device(), Service()
    take_in(cfg, device, names=["Morning Show", "Night Mix", "Evening Jazz", "Late Lounge"])
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    online = [
        item(1, "Morning Show", later, show=3),
        # its repeat: called like the show, kept out by its type
        item(2, "Morning Show", later, show=57),
        # kept out by its name, and by its number
        item(3, "Night Mix", later, show=8),
        item(4, "Late Lounge", later, show=31),
        # found by the search alone: a show like the others here
        item(5, "Evening Jazz", later, show=9),
    ]
    kinds = {3: ("live", "Live"), 57: ("rep", "Repeat")}
    found = push.tell(cfg, later, online, service, kinds=kinds)
    assert (found.episodes, found.written, found.sent) == (2, 2, 2)
    assert sorted(json.loads(device.read(got[2]))["id"] for got in service.got) == [1, 5]
    # let into the shows later, they bring no news of what was online before
    found = push.tell(config(tmp_path), later + timedelta(minutes=5), online, service, kinds=kinds)
    assert (found.episodes, found.written) == (0, 0)
    assert len(service.got) == 2
    # ... and are told of from then on
    online.append(item(6, "Morning Show", later + timedelta(minutes=10), show=57))
    found = push.tell(config(tmp_path), later + timedelta(minutes=10), online, service, kinds=kinds)
    assert (found.episodes, found.written) == (1, 1)
    assert json.loads(device.read(service.got[2][2]))["id"] == 6


def test_without_types_a_list_of_types_keeps_nobody_from_being_told(tmp_path):
    kept_out = Shows(hidden_types=frozenset({"repeat"}))
    cfg, device, service = config(tmp_path, shows=kept_out), Device(), Service()
    take_in(cfg, device, names=["Morning Show"])
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    found = push.tell(cfg, later, [item(1, "Morning Show", later, show=57)], service)
    assert (found.episodes, found.written) == (1, 1)


def test_every_device_is_told_in_its_language(tmp_path):
    cfg, service = config(tmp_path), Service()
    one, two, three = Device(), Device(), Device()
    take_in(cfg, one, endpoint=f"{ENDPOINT}1", lang="de")
    take_in(cfg, two, endpoint=f"{ENDPOINT}2", lang="en")
    take_in(cfg, three, endpoint=f"{ENDPOINT}3", names=["Evening Jazz"])
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    found = push.tell(cfg, later, [item(2, "Morning Show", later)], service)
    assert (found.written, found.sent) == (2, 2)
    by_endpoint = {endpoint: body for endpoint, _, body in service.got}
    assert json.loads(one.read(by_endpoint[f"{ENDPOINT}1"]))["lang"] == "de"
    assert json.loads(two.read(by_endpoint[f"{ENDPOINT}2"]))["lang"] == "en"


def test_what_is_delivered_late_is_news_for_two_days_and_no_longer(tmp_path):
    cfg, service = config(tmp_path), Service()
    take_in(cfg, Device())
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    online = [
        item(1, "Morning Show", later - push.FRESH - timedelta(minutes=1)),
        item(2, "Morning Show", later - push.FRESH + timedelta(minutes=1)),
    ]
    found = push.tell(cfg, later, online, service)
    assert (found.episodes, found.written) == (1, 1)
    with push.Devices(push.db_path(cfg)) as devices:
        # both are remembered: the old one is never asked about again
        assert devices.told() == {1, 2}


def test_after_a_pause_the_run_tells_from_then_on(tmp_path):
    cfg, service = config(tmp_path), Service()
    take_in(cfg, Device())
    looked(cfg)
    later = NOW + push.LOOK_GAP + timedelta(minutes=1)
    online = [item(1, "Morning Show", later - timedelta(minutes=5))]
    assert push.tell(cfg, later, online, service).written == 0
    online.append(item(2, "Morning Show", later + timedelta(minutes=4)))
    found = push.tell(cfg, later + timedelta(minutes=5), online, service)
    assert (found.episodes, found.written, found.sent) == (1, 1, 1)


@pytest.mark.parametrize("answer", [404, 410])
def test_a_device_that_is_gone_is_forgotten(tmp_path, answer):
    cfg = config(tmp_path)
    take_in(cfg, Device())
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    online = [item(1, "Morning Show", later), item(2, "Morning Show", later)]
    service = Service((answer, ""))
    found = push.tell(cfg, later, online, service)
    assert (found.written, found.sent, found.gone, found.waiting) == (2, 0, 1, 0)
    # asked once: the second message went with the device
    assert len(service.got) == 1
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 0 and devices.count_waiting() == 0


@pytest.mark.parametrize("answer", [(0, "TimeoutError"), (429, ""), (500, ""), (503, "")])
def test_what_cannot_be_handed_over_now_waits_for_the_next_run(tmp_path, answer, caplog):
    cfg, device = config(tmp_path), Device()
    take_in(cfg, device)
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    online = [item(1, "Morning Show", later)]
    with caplog.at_level(logging.WARNING, logger="rastarewind.push"):
        found = push.tell(cfg, later, online, Service(answer))
    assert (found.written, found.sent, found.waiting, found.gone) == (1, 0, 1, 0)
    if answer[0] == 0:
        assert found.unreached == 1
        assert "no push service could be reached (TimeoutError)" in caplog.text
    service = Service()
    found = push.tell(cfg, later + timedelta(minutes=5), online, service)
    assert (found.written, found.sent, found.waiting) == (0, 1, 0)
    assert json.loads(device.read(service.got[0][2]))["id"] == 1


def test_a_message_does_not_wait_for_ever(tmp_path):
    cfg = config(tmp_path)
    take_in(cfg, Device())
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    assert push.tell(cfg, later, [item(1, "Morning Show", later)], Service((503, ""))).waiting == 1
    # looked at every five minutes, as a run does
    service, moment = Service(), later
    while moment < later + push.QUEUE_FOR:
        moment += timedelta(hours=1)
        push.tell(cfg, moment, [], Service((503, "")))
    found = push.tell(cfg, moment + timedelta(minutes=5), [], service)
    assert (found.dropped, found.sent, found.waiting) == (1, 0, 0)
    assert service.got == []


def test_a_refused_message_is_dropped_and_said(tmp_path, caplog):
    cfg = config(tmp_path)
    take_in(cfg, Device())
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    with caplog.at_level(logging.WARNING, logger="rastarewind.push"):
        found = push.tell(cfg, later, [item(1, "Morning Show", later)], Service((403, "")))
    assert (found.refused, found.answer, found.waiting, found.gone) == (1, 403, 0, 0)
    assert "1 message(s) refused by a push service (its last answer: 403)" in caplog.text
    with push.Devices(push.db_path(cfg)) as devices:
        # the device stays: what is wrong may be on this side
        assert devices.count() == 1 and devices.device(ENDPOINT)["refused"] == 1


def test_a_device_that_is_refused_again_and_again_is_forgotten(tmp_path, monkeypatch):
    monkeypatch.setattr(push, "GIVE_UP_AFTER", 3)
    cfg = config(tmp_path)
    take_in(cfg, Device())
    looked(cfg)
    moment = NOW
    for number in range(1, 4):
        moment += timedelta(minutes=5)
        found = push.tell(cfg, moment, [item(number, "Morning Show", moment)], Service((400, "")))
        assert found.refused == 1 and found.gone == (1 if number == 3 else 0)
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 0


def test_a_message_that_was_taken_makes_refusals_forgotten(tmp_path):
    cfg = config(tmp_path)
    take_in(cfg, Device())
    looked(cfg)
    first, second = NOW + timedelta(minutes=5), NOW + timedelta(minutes=10)
    push.tell(cfg, first, [item(1, "Morning Show", first)], Service((400, "")))
    push.tell(cfg, second, [item(2, "Morning Show", second)], Service())
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.device(ENDPOINT)["refused"] == 0


def test_keys_nothing_can_be_sent_with_are_as_good_as_gone(tmp_path):
    cfg, service = config(tmp_path), Service()
    push.load_key(cfg, make=True)
    looked(cfg)
    with push.Devices(push.db_path(cfg)) as devices:
        # the right length and no point of the curve: the service cannot tell
        devices.put(ENDPOINT, push.b64(b"\x04" + bytes(64)), push.b64(bytes(16)), "de", ["X"], "d")
    later = NOW + timedelta(minutes=5)
    found = push.tell(cfg, later, [item(1, "X", later)], service)
    # its first message cannot be made: forgotten before anything is sent
    assert (found.new, found.written, found.made_up) == (1, 1, 1) and service.got == []
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 0 and devices.count_waiting() == 0


def test_a_run_sends_for_a_time_and_leaves_the_rest(tmp_path):
    cfg = config(tmp_path)
    for number in range(3):
        take_in(cfg, Device(), endpoint=f"{ENDPOINT}{number}")
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    service = Service()
    found = push.tell(cfg, later, [item(1, "Morning Show", later)], service, budget=0)
    assert (found.written, found.sent, found.waiting) == (3, 0, 3)
    found = push.tell(cfg, later + timedelta(minutes=5), [], service)
    assert (found.sent, found.waiting) == (3, 0)


def test_a_device_whose_page_was_not_opened_for_long_is_forgotten(tmp_path, caplog):
    cfg = config(tmp_path)
    last = (NOW - timedelta(days=push.UNSEEN_DAYS)).date()
    with push.Devices(push.db_path(cfg)) as devices:
        devices.put(f"{ENDPOINT}-today", "p", "a", "de", [], NOW.date().isoformat())
        devices.put(f"{ENDPOINT}-edge", "p", "a", "de", [], last.isoformat())
        devices.put(f"{ENDPOINT}-old", "p", "a", "de", [], (last - timedelta(days=1)).isoformat())
    all_known(cfg)
    with caplog.at_level(logging.INFO, logger="rastarewind.push"):
        assert push.tell(cfg, NOW, [], Service()).unseen == 1
    assert "1 device(s) forgotten" in caplog.text
    with push.Devices(push.db_path(cfg)) as devices:
        assert [row["endpoint"] for row in devices.devices()] == [
            f"{ENDPOINT}-today",
            f"{ENDPOINT}-edge",
        ]


def test_the_service_notes_the_day_a_page_was_opened_and_nothing_finer(tmp_path):
    cfg, device = config(tmp_path), Device()
    with push.Devices(push.db_path(cfg)) as devices:
        devices.put(ENDPOINT, push.b64(device.point), push.b64(device.auth), "de", [], "2026-01-01")
    take_in(cfg, device)
    with push.Devices(push.db_path(cfg)) as devices:
        row = devices.device(ENDPOINT)
        assert row["since_day"] == "2026-01-01"
        # a day, as the clock of the machine has it
        assert len(row["seen_day"]) == 10 and row["seen_day"] > "2026-01-01"


def test_the_sending_needs_the_key_only_when_there_is_something_to_send(tmp_path):
    cfg = config(tmp_path)
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    # nobody to tell: no key is asked for
    assert push.tell(cfg, later, [item(1, "Morning Show", later)], Service()).written == 0
    assert not push.key_path(cfg).exists()
    take_in(cfg, Device(), key=False)
    with pytest.raises(push.PushError, match="is not there"):
        push.tell(cfg, later + timedelta(minutes=5), [item(2, "Morning Show", later)], Service())
    # nothing is lost by that: the message waits
    push.load_key(cfg, make=True)
    found = push.tell(cfg, later + timedelta(minutes=10), [], Service())
    assert (found.sent, found.waiting) == (1, 0)


# ---------------------------------------------------------------------------
# a device is counted on once its push service has taken a message for it
# ---------------------------------------------------------------------------


def stage_of(cfg: Config, endpoint: str = ENDPOINT):
    with push.Devices(push.db_path(cfg)) as devices:
        row = devices.device(endpoint)
        return None if row is None else row["stage"]


def test_the_first_thing_a_device_gets_says_that_messages_are_on(tmp_path, caplog):
    cfg, device, service = config(tmp_path), Device(), Service()
    take_in(cfg, device, known=False, lang="en")
    assert stage_of(cfg) == push.CAME
    with caplog.at_level(logging.INFO, logger="rastarewind.push"):
        found = push.tell(cfg, NOW, [], service)
    assert (found.new, found.confirmed, found.sent, found.made_up) == (1, 1, 1, 0)
    assert (found.devices, found.unsure) == (1, 0)
    assert "1 new device(s) written to; 1 confirmed, 0 forgotten as none" in caplog.text
    endpoint, headers, body = service.got[0]
    assert endpoint == ENDPOINT
    assert json.loads(device.read(body)) == {
        "v": 1,
        "welcome": True,
        "lang": "en",
        "url": "./?layout=stage",
        "icon": "app/icon-192.png",
    }
    assert stage_of(cfg) == push.SURE
    # once: not with the next look, and not when the page hands the device in again
    take_in(cfg, device, known=False, names=["Evening Jazz"])
    found = push.tell(cfg, NOW + timedelta(minutes=5), [], service)
    assert (found.new, found.sent) == (0, 0) and len(service.got) == 1
    assert stage_of(cfg) == push.SURE


def test_a_device_that_came_hears_that_messages_are_on_before_any_news(tmp_path):
    cfg, device, service = config(tmp_path), Device(), Service()
    looked(cfg)
    take_in(cfg, device, known=False)
    later = NOW + timedelta(minutes=5)
    found = push.tell(cfg, later, [item(1, "Morning Show", later)], service)
    assert (found.new, found.written, found.sent, found.confirmed) == (1, 1, 2, 1)
    said = [json.loads(device.read(body)) for _, _, body in service.got]
    assert said[0].get("welcome") is True and said[1]["id"] == 1


@pytest.mark.parametrize("answer", [404, 410, 400, 401, 403])
def test_what_was_handed_in_and_is_no_device_is_forgotten_at_once(tmp_path, answer, caplog):
    cfg, service = config(tmp_path), Service((answer, ""))
    looked(cfg)
    take_in(cfg, Device(), known=False)
    later = NOW + timedelta(minutes=5)
    with caplog.at_level(logging.INFO, logger="rastarewind.push"):
        found = push.tell(cfg, later, [item(1, "Morning Show", later)], service)
    # asked once: the news for it went with it
    assert len(service.got) == 1
    assert (found.new, found.confirmed, found.made_up, found.gone) == (1, 0, 1, 0)
    assert (found.devices, found.unsure, found.waiting) == (0, 0, 0)
    assert "1 new device(s) written to; 0 confirmed, 1 forgotten as none" in caplog.text
    assert stage_of(cfg) is None


@pytest.mark.parametrize("answer", [(0, "TimeoutError"), (429, ""), (503, "")])
def test_a_first_message_without_an_answer_is_tried_in_a_few_runs(tmp_path, answer):
    cfg, service = config(tmp_path), Service(answer)
    take_in(cfg, Device(), known=False)
    moment = NOW
    for attempt in range(1, push.CONFIRM_TRIES):
        found = push.tell(cfg, moment, [], service)
        assert (found.made_up, found.waiting, found.unsure) == (0, 1, 1), attempt
        assert stage_of(cfg) == push.ASKED
        moment += timedelta(minutes=5)
    found = push.tell(cfg, moment, [], service)
    assert (found.made_up, found.gone, found.waiting, found.devices) == (1, 0, 0, 0)
    assert len(service.got) == push.CONFIRM_TRIES


def test_a_device_that_is_known_is_waited_for_much_longer(tmp_path):
    cfg, service = config(tmp_path), Service((503, ""))
    take_in(cfg, Device())
    looked(cfg)
    moment = NOW + timedelta(minutes=5)
    push.tell(cfg, moment, [item(1, "Morning Show", moment)], service)
    for _ in range(push.CONFIRM_TRIES + 2):
        moment += timedelta(minutes=5)
        found = push.tell(cfg, moment, [], service)
    assert (found.devices, found.waiting, found.gone, found.made_up) == (1, 1, 0, 0)


def test_a_device_is_known_from_the_moment_a_message_was_taken(tmp_path):
    """The first message is taken, the news after it in the same run is not: the device stays."""
    cfg = config(tmp_path)
    looked(cfg)
    take_in(cfg, Device(), known=False)
    answers = [(201, ""), (400, "")]
    later = NOW + timedelta(minutes=5)
    found = push.tell(
        cfg, later, [item(1, "Morning Show", later)], lambda *asked: answers.pop(0)
    )
    assert (found.confirmed, found.refused, found.made_up, found.gone) == (1, 1, 0, 0)
    assert stage_of(cfg) == push.SURE


def test_a_first_message_that_is_lost_leaves_no_device_behind(tmp_path):
    """Its first message is gone without an answer - a run was cut short, say: nothing to keep."""
    cfg = config(tmp_path)
    take_in(cfg, Device(), known=False)
    assert push.tell(cfg, NOW, [], Service(), budget=0).waiting == 1
    with push.Devices(push.db_path(cfg)) as devices:
        devices.db.execute("DELETE FROM queue")
        devices.commit()
    found = push.tell(cfg, NOW + timedelta(minutes=5), [], Service())
    assert (found.made_up, found.devices) == (1, 0)


def test_a_file_from_before_devices_were_confirmed_is_read(tmp_path):
    cfg, device, service = config(tmp_path), Device(), Service()
    push.load_key(cfg, make=True)
    push.service_dir(cfg).mkdir(parents=True)
    db = sqlite3.connect(push.db_path(cfg))
    db.execute(
        "CREATE TABLE device (endpoint TEXT PRIMARY KEY, p256dh TEXT NOT NULL, "
        "auth TEXT NOT NULL, language TEXT NOT NULL, names TEXT NOT NULL, "
        "since_day TEXT NOT NULL, seen_day TEXT NOT NULL, refused INTEGER NOT NULL DEFAULT 0)"
    )
    db.execute(
        "INSERT INTO device VALUES (?, ?, ?, 'de', '[]', '2026-06-01', '2026-06-05', 0)",
        (ENDPOINT, push.b64(device.point), push.b64(device.auth)),
    )
    db.commit()
    db.close()
    # whoever opens it first brings it up to date; the other finds it so
    with push.Devices(push.db_path(cfg)) as devices, push.Devices(push.db_path(cfg)) as other:
        assert devices.device(ENDPOINT)["stage"] == other.device(ENDPOINT)["stage"] == push.CAME
    # every device of it is asked once
    found = push.tell(cfg, NOW, [], service)
    assert (found.new, found.confirmed) == (1, 1)
    assert json.loads(device.read(service.got[0][2]))["welcome"] is True


def many_come(cfg: Config, count: int) -> None:
    push.load_key(cfg, make=True)
    with push.Devices(push.db_path(cfg)) as devices:
        for number in range(count):
            devices.put(f"{ENDPOINT}-{number}", "p", "a", "de", [], NOW.date().isoformat())


def test_more_new_devices_than_usual_are_noticed(tmp_path):
    cfg = config(tmp_path)
    looked(cfg)
    usual = push.MANY_A_MINUTE * 5
    many_come(cfg, usual - 1)
    found = push.tell(cfg, NOW + timedelta(minutes=5), [], Service(), budget=0)
    assert (found.new, found.many) == (usual - 1, False)
    # they are written to once: the next look has none of them as new
    many_come(cfg, usual + 1)
    found = push.tell(cfg, NOW + timedelta(minutes=10), [], Service(), budget=0)
    assert (found.new, found.many) == (2, False)


def test_as_many_as_ten_a_minute_since_the_last_look_are_many(tmp_path):
    cfg = config(tmp_path)
    looked(cfg)
    many_come(cfg, push.MANY_A_MINUTE * 5)
    found = push.tell(cfg, NOW + timedelta(minutes=5), [], Service(), budget=0)
    assert (found.new, found.many) == (push.MANY_A_MINUTE * 5, True)


def test_what_gathered_over_hours_is_not_a_rush(tmp_path):
    cfg = config(tmp_path)
    looked(cfg)
    many_come(cfg, push.MANY_A_MINUTE * 5)
    found = push.tell(cfg, NOW + timedelta(hours=1), [], Service(), budget=0)
    assert (found.new, found.many) == (push.MANY_A_MINUTE * 5, False)


def test_a_list_that_is_nearly_full_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(push, "MAX_DEVICES", 5)
    cfg = config(tmp_path)
    many_come(cfg, 3)
    all_known(cfg)
    found = push.tell(cfg, NOW, [], Service())
    assert (found.devices, found.most, found.full) == (3, 5, False)
    many_come(cfg, 4)
    all_known(cfg)
    found = push.tell(cfg, NOW + timedelta(minutes=5), [], Service())
    assert (found.devices, found.most, found.full) == (4, 5, True)


# ---------------------------------------------------------------------------
# a push service on this machine
# ---------------------------------------------------------------------------


@pytest.fixture
def push_service():
    """Answers what the path asks for; yields its address and what it got."""
    got = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):  # noqa: N802 - the name is given
            body = self.rfile.read(int(self.headers["Content-Length"]))
            # the headers as a message: asked for in any spelling
            got.append((self.path, self.headers, body))
            status = int(self.path.rsplit("/", 1)[1])
            self.send_response(status)
            if status == 307:
                self.send_header("Location", "/201")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", got
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def test_a_message_goes_out_as_the_standard_asks(tmp_path, push_service):
    address, got = push_service
    cfg, device = config(tmp_path, public_base_url="http://localhost:8137/"), Device()
    take_in(cfg, device, endpoint=f"{address}/201")
    looked(cfg)
    later = NOW + timedelta(minutes=5)
    found = push.tell(cfg, later, [item(1, "Morning Show", later)])
    assert (found.written, found.sent) == (1, 1)
    path, headers, body = got[0]
    assert path == "/201"
    assert headers["Content-Encoding"] == "aes128gcm"
    assert headers["Content-Type"] == "application/octet-stream"
    assert headers["TTL"] == "86400" and headers["Urgency"] == "normal"
    assert json.loads(push.unb64(headers["Authorization"].split(".")[1]))["aud"] == address
    assert json.loads(device.read(body))["show"] == "Morning Show"


def test_the_answers_of_a_push_service(push_service):
    address, got = push_service
    assert push.post(f"{address}/201", {}, b"x") == (201, "")
    assert push.post(f"{address}/410", {}, b"x") == (410, "")
    assert push.post(f"{address}/500", {}, b"x") == (500, "")
    # a message goes where the device said, and nowhere it is sent on to
    assert push.post(f"{address}/307", {}, b"x") == (307, "")
    assert [path for path, _, _ in got] == ["/201", "/410", "/500", "/307"]


def test_a_push_service_that_is_not_there():
    status, why = push.post("http://127.0.0.1:9/abc", {}, b"x")
    assert status == 0 and why


# ---------------------------------------------------------------------------
# in a run
# ---------------------------------------------------------------------------


def telling(world, **changes) -> dict:
    return {
        "public_base_url": PLAYER,
        "app": App(enabled=True),
        "push": Push(enabled=True, contact=CONTACT),
        **changes,
    }


def page(world) -> str:
    return (world.cfg().public_dir / "index.html").read_text(encoding="utf-8")


def test_the_page_learns_the_key_and_gets_its_worker(world):
    world.run(**telling(world))
    cfg = world.cfg(**telling(world))
    key = push.page_key(cfg)
    assert f'data-push="{key}"' in page(world)
    public = cfg.public_dir
    assert (public / "sw.js").read_bytes() == (player.WEB_DIR / "sw.js").read_bytes()
    # the next run leaves both as they are
    before = (public / "sw.js").stat().st_mtime_ns, (public / "index.html").stat().st_mtime_ns
    world.run(**telling(world))
    after = (public / "sw.js").stat().st_mtime_ns, (public / "index.html").stat().st_mtime_ns
    assert after == before
    assert f'data-push="{key}"' in page(world)


def test_without_messages_there_is_no_worker_and_no_key(world):
    world.run()
    assert 'data-push=""' in page(world)
    assert not (world.cfg().public_dir / "sw.js").exists()
    assert not world.cfg().push_dir.exists()


def test_the_worker_goes_when_messages_are_switched_off(world, caplog):
    world.run(**telling(world))
    key = push.key_path(world.cfg()).read_bytes()
    with caplog.at_level(logging.INFO, logger="rastarewind"):
        world.run()
    assert "player: sw.js removed" in caplog.text
    assert not (world.cfg().public_dir / "sw.js").exists()
    assert 'data-push=""' in page(world)
    # the key stays for the day they are switched on again
    assert push.key_path(world.cfg()).read_bytes() == key


def test_a_run_tells_of_an_episode_once_it_is_whole(world, short_step, monkeypatch):
    service = Service()
    monkeypatch.setattr(push, "post", service)
    settings = telling(world)
    device = Device()
    take_in(world.cfg(**settings), device, known=False)
    world.programme(RUNNING)
    world.complete_until(at(12))
    result = world.run(now=at(12, 1), **settings)
    assert result.notes == []
    # the device has come: it hears that messages are on, and is one from then on
    assert (result.push.new, result.push.confirmed, result.push.devices) == (1, 1, 1)
    assert json.loads(device.read(service.got[0][2]))["welcome"] is True
    # online as far as it is recorded, and nobody is told of it yet
    assert world.row(20)["covered_utc"] == to_iso(at(12))
    world.complete_until(at(12, 2, 30))
    result = world.run(now=at(12, 3), **settings)
    assert len(service.got) == 1 and result.push.new == 0
    world.complete_until(at(12, 9))
    result = world.run(now=at(12, 10), **settings)
    assert result.notes == []
    assert world.row(20)["covered_utc"] == to_iso(at(12, 5))
    assert len(service.got) == 2
    said = json.loads(device.read(service.got[1][2]))
    assert (said["id"], said["show"]) == (20, "Morning Show")
    assert said["starts"] == to_iso(at(11, 58, 30))
    world.run(now=at(12, 15), **settings)
    assert len(service.got) == 2


def test_a_run_tells_nobody_of_a_show_kept_out_by_its_type(world, short_step, monkeypatch):
    service = Service()
    monkeypatch.setattr(push, "post", service)
    settings = telling(world, shows=Shows(hidden_types=frozenset({"repeat"})))
    device = Device()
    take_in(world.cfg(**settings), device, known=False)
    # the show of the episode is a repeat at the studio
    repeats = [{**show, "type": ("repeat", "Repeat")} for show in SHOWS]
    world.programme(RUNNING, shows=repeats)
    world.complete_until(at(12))
    result = world.run(now=at(12, 1), **settings)
    assert result.notes == []
    assert json.loads(device.read(service.got[0][2]))["welcome"] is True
    world.complete_until(at(12, 9))
    result = world.run(now=at(12, 10), **settings)
    assert result.notes == []
    # whole and online - and nobody hears of it
    assert world.row(20)["covered_utc"] == to_iso(at(12, 5))
    assert (result.push.episodes, result.push.written) == (0, 0)
    assert len(service.got) == 1


def test_what_goes_wrong_with_the_messages_does_not_spoil_a_run(world, monkeypatch, caplog):
    settings = telling(world)

    def broken(*args, **kwargs):
        raise push.PushError("the key for messages to devices is not there (key.pem)")

    monkeypatch.setattr(push, "tell", broken)
    with caplog.at_level(logging.WARNING, logger="rastarewind"):
        result = world.run(**settings)
    assert result.notes == ["push: the key for messages to devices is not there (key.pem)"]
    assert not [error for error in result.errors if "push" in error]
    assert "push: the key for messages to devices is not there" in caplog.text
    assert result.published == 2


def test_a_missing_package_is_an_error_of_the_configuration(world, monkeypatch):
    monkeypatch.setitem(sys.modules, "cryptography.hazmat.primitives.asymmetric", None)
    result = world.run(**telling(world))
    assert any("need the Python package 'cryptography'" in error for error in result.errors)
    # the page offers no switch then, and the episodes are published as ever
    assert 'data-push=""' in page(world)
    assert not (world.cfg().public_dir / "sw.js").exists()
    assert result.published == 2


def test_nobody_is_told_while_the_switch_is_off(world, monkeypatch):
    called = []
    monkeypatch.setattr(push, "tell", lambda *args, **kwargs: called.append(args))
    world.run(enabled=False, **telling(world))
    assert called == []
    world.run(**telling(world))
    assert len(called) == 1
    world.run()
    assert len(called) == 1


# ---------------------------------------------------------------------------
# the command line
# ---------------------------------------------------------------------------


def write_config(tmp_path, on: bool = True) -> str:
    path = tmp_path / "rastarewind.toml"
    text = (
        "[rastarewind]\n"
        f'data_dir = "{(tmp_path / "data").as_posix()}"\n'
        f'public_base_url = "{PLAYER}"\n'
    )
    if on:
        text += f'[app]\nenabled = true\n[push]\nenabled = true\ncontact = "{CONTACT}"\n'
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_test_message_goes_to_the_newest_device(tmp_path, capsys, monkeypatch):
    path = write_config(tmp_path)
    cfg = config(tmp_path)
    assert main(["push-test", "--config", path]) == 1
    assert "no device to send to" in capsys.readouterr().out
    one, two = Device(), Device()
    take_in(cfg, one, key=False, endpoint=f"{ENDPOINT}1")
    take_in(cfg, two, key=False, endpoint=f"{ENDPOINT}2", lang="en")
    # the key is made by a run, not by the test message
    assert main(["push-test", "--config", path]) == 1
    assert "the key for messages to devices is not there" in capsys.readouterr().err
    push.load_key(cfg, make=True)
    service = Service()
    monkeypatch.setattr(push, "post", service)
    assert main(["push-test", "--config", path]) == 0
    out = capsys.readouterr().out
    assert "devices: 2" in out and "answers 201: sent" in out
    endpoint, _, body = service.got[0]
    assert endpoint == f"{ENDPOINT}2"
    assert json.loads(two.read(body)) == {
        "v": 1,
        "test": True,
        "lang": "en",
        "url": "./?layout=stage",
        "icon": "app/icon-192.png",
    }
    monkeypatch.setattr(push, "post", Service((0, "SSLCertVerificationError")))
    assert main(["push-test", "--config", path]) == 1
    assert "cannot be reached (SSLCertVerificationError)" in capsys.readouterr().out
    monkeypatch.setattr(push, "post", Service((403, "")))
    assert main(["push-test", "--config", path]) == 1
    assert "answers 403: not taken" in capsys.readouterr().out


def test_the_test_message_needs_messages_switched_on(tmp_path, capsys):
    assert main(["push-test", "--config", write_config(tmp_path, on=False)]) == 1
    assert "messages to devices are off" in capsys.readouterr().err


def test_status_says_how_many_devices_are_told(tmp_path, capsys):
    off = write_config(tmp_path, on=False)
    assert main(["status", "--config", off]) == 0
    assert "devices:         nobody is told (off in [push])" in capsys.readouterr().out
    on = write_config(tmp_path)
    assert main(["status", "--config", on]) == 0
    assert "devices:         none yet" in capsys.readouterr().out
    take_in(config(tmp_path), Device(), known=False)
    assert main(["status", "--config", on]) == 0
    said = "devices:         0 are told, 1 wait to be confirmed, 0 message(s) on their way"
    assert said in capsys.readouterr().out
    all_known(config(tmp_path))
    assert main(["status", "--config", on]) == 0
    said = "devices:         1 are told, 0 wait to be confirmed, 0 message(s) on their way"
    assert said in capsys.readouterr().out
