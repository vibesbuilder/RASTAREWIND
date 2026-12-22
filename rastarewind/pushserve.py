"""
The service for the devices of listeners.  The page of the player hands it
what the run needs to tell a device (``push``): the address of the device
at the push service of its browser, two keys, and the names of the shows
its listener has marked - and takes a device away again.

It listens on this machine alone (127.0.0.1); the web server of the station
passes it the two addresses below the folder of the player::

    POST <folder of the player>push/subscribe      a device comes, or says what has changed
    POST <folder of the player>push/unsubscribe    a device goes
    GET  <folder of the player>push/               204: the service is there

It runs for as long as the machine runs::

    python -m rastarewind push-serve [--config FILE]

What it is careful about: it answers a page of the player and no other
(``Origin``), takes addresses at the push services of the browsers alone
(``push.endpoint_ok``), takes no more than a small body, no more devices
than ``push.MAX_DEVICES`` and no more new ones in a minute than
``NEW_PER_MINUTE``.  It needs neither the key of the station nor the
package for the encryption, keeps no address of a network, and its log
names no device.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from typing import Callable, Optional
from urllib.parse import urlsplit

from . import push
from .config import LANGUAGES, Config
from .timeutil import utc_now

logger = logging.getLogger("rastarewind.pushserve")

#: never another address: the web server stands before this service
HOST = "127.0.0.1"
#: beside the devices, in the one folder this service writes into
LOG_NAME = "service.log"
#: the largest body of a request, in bytes
MAX_BODY = 64 * 1024
#: so many devices that were not known may come in a minute
NEW_PER_MINUTE = 20
#: a request that does not arrive is waited for this long, in seconds
PATIENCE = 10


class Gate:
    """Lets ``most`` through in ``seconds``, whoever asks."""

    def __init__(self, most: int = NEW_PER_MINUTE, seconds: float = 60.0) -> None:
        self.most = most
        self.seconds = seconds
        self._passed: list[float] = []
        self._lock = threading.Lock()

    def passes(self, clock: Callable[[], float] = time.monotonic) -> bool:
        now = clock()
        with self._lock:
            self._passed = [at for at in self._passed if now - at < self.seconds]
            if len(self._passed) >= self.most:
                return False
            self._passed.append(now)
            return True


def folder_path(cfg: Config) -> str:
    """The folder of the player as the web server names it: "/" or "/listen/"."""
    path = urlsplit(cfg.public_base_url).path or "/"
    return path if path.endswith("/") else path + "/"


def take(cfg: Config, action: str, body: bytes, gate: Gate) -> int:
    """
    Do what one request asks for: ``action`` is "subscribe" or
    "unsubscribe", ``body`` what the page sent.  The number of the answer.
    """
    try:
        said = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return 400
    if not isinstance(said, dict):
        return 400
    endpoint = said.get("endpoint")
    if not push.endpoint_ok(cfg, endpoint):
        return 400
    if action == "unsubscribe":
        # who knows the address of a device is the device
        with push.Devices(push.db_path(cfg)) as devices:
            if devices.remove(endpoint):
                logger.info("a device left; %d in all", devices.count())
        return 204
    keys = said.get("keys")
    if not isinstance(keys, dict):
        return 400
    try:
        point, secret = push.unb64(keys.get("p256dh")), push.unb64(keys.get("auth"))
    except ValueError:
        return 400
    if len(point) != 65 or point[0] != 4 or len(secret) != 16:
        return 400
    language = said.get("lang") if said.get("lang") in LANGUAGES else cfg.language
    names = push.clean_names(said.get("names"))
    with push.Devices(push.db_path(cfg)) as devices:
        if devices.device(endpoint) is None:
            if devices.count() >= push.MAX_DEVICES:
                logger.warning("a device was turned away: %d are the most", push.MAX_DEVICES)
                return 503
            if not gate.passes():
                return 429
        day = utc_now().date().isoformat()
        if devices.put(endpoint, push.b64(point), push.b64(secret), language, names, day):
            logger.info("a device came; %d in all", devices.count())
    return 204


def answer(cfg: Config, gate: Gate, method: str, path: str, headers, read: Callable) -> int:
    """
    One request as the web server passes it on: ``headers`` answers
    ``get(name)``, ``read(count)`` gives the body.  The number of the
    answer; nothing else is ever said.
    """
    asked = urlsplit(path).path
    folder = folder_path(cfg) + "push/"
    if not asked.startswith(folder):
        return 404
    action = asked[len(folder) :]
    if method == "GET":
        return 204 if action == "" else 404
    if method != "POST" or action not in ("subscribe", "unsubscribe"):
        return 404
    try:
        length = int(headers.get("Content-Length") or "")
    except ValueError:
        return 411
    if length <= 0:
        return 400
    if length > MAX_BODY:
        return 413
    # Taken whole before anything is refused: an answer to a request that
    # was not read to its end may never reach who asked.
    try:
        body = read(length)
    except OSError:
        return 400
    if len(body) != length:
        return 400
    # a page of the player, and no page of another place
    if (headers.get("Origin") or "") != cfg.origin:
        return 403
    kind = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if kind != "application/json":
        return 415
    try:
        return take(cfg, action, body, gate)
    except Exception:  # a request never ends the service
        logger.exception("a request could not be answered")
        return 500


def make_handler(cfg: Config, gate: Gate):
    class Handler(BaseHTTPRequestHandler):
        server_version = "RASTAREWIND"
        sys_version = ""
        timeout = PATIENCE

        def log_message(self, format, *args):  # noqa: A002 - the name is given
            # no line for a request: the log names no device and no address
            pass

        def _answer(self) -> None:
            status = answer(cfg, gate, self.command, self.path, self.headers, self.rfile.read)
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        do_GET = _answer  # noqa: N815 - the names are given
        do_POST = _answer  # noqa: N815

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # a browser that went away in the middle is no news
        pass


def make_server(cfg: Config, port: Optional[int] = None) -> Server:
    """The service, not yet running.  ``port`` 0: any free one (for trying it)."""
    # the file is there before the first device comes, and the run finds it
    push.Devices(push.db_path(cfg)).close()
    return Server((HOST, cfg.push.port if port is None else port), make_handler(cfg, Gate()))


def _setup_logging(cfg: Config) -> None:
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.handlers.clear()
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)
    folder = push.service_dir(cfg)
    folder.mkdir(parents=True, exist_ok=True)
    # a file of its own, where the service may write: the run moves its log
    # aside when it is full, and two programs cannot do that with one file
    to_file = RotatingFileHandler(
        folder / LOG_NAME, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    to_file.setFormatter(formatter)
    logger.addHandler(to_file)


def serve(cfg: Config) -> int:
    """Run the service until it is stopped.  1 where it cannot run."""
    if not cfg.push.enabled:
        # nothing is written where nothing was switched on
        print("messages to devices are off ([push] in the configuration)", file=sys.stderr)
        return 1
    folder = push.service_dir(cfg)
    try:
        _setup_logging(cfg)
    except OSError as exc:
        # the folder is made by a run; this service may be given no more
        print(f"cannot write into {folder}: {type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        server = make_server(cfg)
    except sqlite3.Error as exc:
        logger.error("cannot open the devices in %s: %s", folder, exc)
        return 1
    except OSError as exc:
        logger.error("cannot listen on %s:%d: %s", HOST, cfg.push.port, exc)
        return 1
    logger.info(
        "listening on %s:%d for %s%spush/", HOST, cfg.push.port, cfg.origin, folder_path(cfg)
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        logger.info("stopped")
    return 0
