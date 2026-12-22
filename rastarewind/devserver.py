"""
A web server for development.  It hands out one folder to this machine only
(127.0.0.1) and answers range requests, which a player needs to jump inside
a file - the web server that comes with Python does not.

Not for operation: there a real web server serves the public folder.

    python -m rastarewind.devserver [--config FILE] [--port 8137]
    python -m rastarewind.devserver --dir FOLDER    [--port 8137]

Without ``--dir`` it serves the public folder of the configuration.

``/embed-test`` shows the page inside an iframe, the way a website embeds
the player; a query (``/embed-test?lang=de``) is passed on to the page.

``/embed-script-test`` is a page that takes the player in by a script
(``embed.js``), with rules of its own for buttons, links and lists the way
the theme of a website has them - none of them may change the player.
``?layout=``, ``?scheme=``, ``?lang=`` go onto the element of the player,
``?width=`` makes its place that narrow.  ``?player=`` names another
address on this machine to take the player from, for the case of real
life: page and player at two addresses.  The server that hands out the
player then has to allow the page to fetch from it: ``--allow-origin``.

With ``--config`` and messages to devices switched on there (``[push]``),
what the page sends to ``push/`` is answered here the way the service
answers it (``pushserve``) - in operation the web server passes it on.
"""

from __future__ import annotations

import argparse
import functools
import html
import os
import re
import sys
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlsplit

from . import pushserve
from .config import DEFAULT_CONFIG, LAYOUTS, SCHEMES, Config, ConfigError, load_config

#: never another address: this server is for the machine it runs on
HOST = "127.0.0.1"
DEFAULT_PORT = 8137
EMBED_PATH = "/embed-test"
SCRIPT_PATH = "/embed-script-test"
BLOCK = 64 * 1024

_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")
#: another server of this kind, on this machine
_PLAYER = re.compile(r"^http://(127\.0\.0\.1|localhost):\d{1,5}/$")
#: who may fetch from this server out of a page of its own
_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?$")
_LANGUAGE = re.compile(r"^[a-z]{2}$")

EMBED_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Embedding test</title>
<style>
body {{ margin: 0; font: 16px/1.5 Georgia, serif; background: #f4efe6; color: #222; }}
header {{ padding: 16px 24px; background: #2b2b2b; color: #fff; }}
main {{ max-width: 760px; margin: 0 auto; padding: 24px; }}
iframe {{ display: block; width: 100%; height: 640px; border: 1px solid #c9c2b5; }}
</style>
</head>
<body>
<header>Example Radio - the website that embeds the player</header>
<main>
<h1>Listen again</h1>
<p>Text of the website above the player.</p>
<iframe src="/{query}" title="Listen again" allow="autoplay; clipboard-write"></iframe>
<p>Text of the website below the player.</p>
</main>
</body>
</html>
"""


def parse_range(header: str, size: int) -> Optional[tuple[int, int]]:
    """First and last byte of a ``Range`` header with one range; None when it cannot be met."""
    match = _RANGE.match(header.strip())
    if not match or size <= 0:
        return None
    first, last = match.groups()
    if first == "" and last == "":
        return None
    if first == "":
        # the last N bytes
        length = int(last)
        if length == 0:
            return None
        return max(0, size - length), size - 1
    begin = int(first)
    finish = min(int(last), size - 1) if last != "" else size - 1
    if begin >= size or finish < begin:
        return None
    return begin, finish


SCRIPT_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Embedding test (script)</title>
<style>
* {{ box-sizing: content-box; }}
body {{ margin: 0; font: 18px/1.9 Georgia, serif; background: #f4efe6; color: #5a2d0c;
  letter-spacing: 0.04em; }}
header {{ padding: 16px 24px; background: #2b2b2b; color: #fff; }}
main {{ max-width: 760px; margin: 0 auto; padding: 24px; text-align: center;
  text-transform: uppercase; }}
button {{ background: #c00 !important; color: #ff0 !important; padding: 20px !important;
  border: 4px dashed #000 !important; border-radius: 0 !important; }}
a {{ color: #0a0 !important; text-decoration: line-through !important; }}
ul, ol, li {{ list-style: square inside !important; margin: 2em !important; }}
svg {{ width: 90px !important; height: 90px !important; }}
input {{ width: 300px !important; }}
p, span {{ word-spacing: 1em; }}
[hidden] {{ display: block !important; }}
.place {{ margin: 0 auto;{width} }}
</style>
</head>
<body>
<header>Example Radio - the website that takes the player in by a script</header>
<main>
<h1>Listen again</h1>
<p>Text of the website above the player. <a href="#above">A link of the website</a>
<button type="button">A button of the website</button></p>
<div class="place"><div data-rastarewind{wishes}><a href="{player}">Listen again</a></div></div>
<p>Text of the website below the player.</p>
</main>
<script src="{player}embed.js" async></script>
</body>
</html>
"""


class Handler(SimpleHTTPRequestHandler):
    server_version = "rastarewind-dev"
    protocol_version = "HTTP/1.1"

    #: The types of what a public folder holds, named here: what a machine
    #: itself knows about a file type differs from one to the next.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".html": "text/html",
        ".css": "text/css",
        ".js": "text/javascript",
        ".json": "application/json",
        ".mp3": "audio/mpeg",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
    }

    _remaining: Optional[int] = None

    def log_message(self, format, *args):  # noqa: A002 - the name is given
        if getattr(self.server, "quiet", False):
            return
        super().log_message(format, *args)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        # development: always the file as it is now
        self.send_header("Cache-Control", "no-store")
        allowed = getattr(self.server, "allow_origin", None)
        if allowed:
            # what the web server of a station says for the website that
            # takes the player in by a script
            self.send_header("Access-Control-Allow-Origin", allowed)
        super().end_headers()

    def list_directory(self, path):
        self.send_error(HTTPStatus.NOT_FOUND, "no listing")
        return None

    def do_POST(self):  # noqa: N802 - the name is given
        # nothing is posted to a public folder - but to the service for the
        # devices of listeners, which this server stands before
        told = getattr(self.server, "push", None)
        status = HTTPStatus.NOT_FOUND
        if told is not None:
            cfg, gate = told
            status = pushserve.answer(cfg, gate, "POST", self.path, self.headers, self.rfile.read)
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()
        # what was sent along may not have been read: not the next request
        self.close_connection = True

    def _embed(self):
        query = urlsplit(self.path).query
        page = EMBED_PAGE.format(query=html.escape("?" + query, quote=True) if query else "")
        return self._page(page)

    def _page(self, page: str):
        body = page.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        return None

    def _embed_script(self):
        # what is asked for goes into the page only when it is one of the
        # things that can be asked for - never as it came
        asked = {name: values[-1] for name, values in parse_qs(urlsplit(self.path).query).items()}
        player = asked.get("player", "/")
        if not _PLAYER.fullmatch(player):
            player = "/"
        wishes = ""
        if asked.get("layout") in LAYOUTS:
            wishes += f' data-layout="{asked["layout"]}"'
        if asked.get("scheme") in SCHEMES:
            wishes += f' data-scheme="{asked["scheme"]}"'
        if _LANGUAGE.fullmatch(asked.get("lang", "")):
            wishes += f' data-lang="{asked["lang"]}"'
        width = asked.get("width", "")
        narrow = ""
        if width.isdigit() and 200 <= int(width) <= 2000:
            narrow = f" max-width: {int(width)}px;"
        return self._page(SCRIPT_PAGE.format(player=player, wishes=wishes, width=narrow))

    def send_head(self):
        self._remaining = None
        if urlsplit(self.path).path == EMBED_PATH:
            return self._embed()
        if urlsplit(self.path).path == SCRIPT_PATH:
            return self._embed_script()
        wanted = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not wanted or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        found = parse_range(wanted, size)
        if found is None:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        first, last = found
        try:
            handle = open(path, "rb")
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        handle.seek(first)
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(last - first + 1))
        self.end_headers()
        self._remaining = last - first + 1
        return handle

    def copyfile(self, source, outputfile):
        remaining = self._remaining
        if remaining is None:
            super().copyfile(source, outputfile)
            return
        self._remaining = None
        while remaining > 0:
            block = source.read(min(BLOCK, remaining))
            if not block:
                break
            outputfile.write(block)
            remaining -= len(block)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    quiet = False
    #: the address of a page that may fetch from here, or nobody's
    allow_origin: Optional[str] = None

    def handle_error(self, request, client_address):
        # a browser that stops fetching a file is no error
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


def make_server(
    directory: Path,
    port: int = DEFAULT_PORT,
    quiet: bool = False,
    allow_origin: Optional[str] = None,
    push: Optional[Config] = None,
) -> Server:
    """
    A server for ``directory`` on this machine; ``port`` 0 takes a free one.
    ``push``: the configuration of a station that tells devices - what its
    page sends for the service is answered here.
    """
    if allow_origin is not None and not _ORIGIN.fullmatch(allow_origin):
        raise ValueError("an origin is a scheme, a host and perhaps a port: http://localhost:8138")
    handler = functools.partial(Handler, directory=str(directory))
    server = Server((HOST, port), handler)
    server.quiet = quiet
    server.allow_origin = allow_origin
    server.push = (push, pushserve.Gate()) if push is not None and push.push.enabled else None
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rastarewind.devserver",
        description="development: serve the public folder to this machine only",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--config", help="configuration file; its public folder is served")
    source.add_argument("--dir", help="folder to serve instead")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--allow-origin",
        metavar="ORIGIN",
        help="let a page at this address fetch from here (http://localhost:8138)",
    )
    args = parser.parse_args(argv)
    cfg = None
    if args.dir:
        directory = Path(args.dir)
    else:
        try:
            cfg = load_config(Path(args.config or DEFAULT_CONFIG))
        except ConfigError as exc:
            print(f"configuration: {exc}", file=sys.stderr)
            return 2
        directory = cfg.public_dir
    if not directory.is_dir():
        print(f"error: {directory} is not a folder", file=sys.stderr)
        return 1
    try:
        server = make_server(directory, args.port, allow_origin=args.allow_origin, push=cfg)
    except ValueError as exc:
        print(f"error: --allow-origin: {exc}", file=sys.stderr)
        return 2
    address = f"http://{HOST}:{server.server_address[1]}"
    print(f"serving {directory}", flush=True)
    print(f"player:         {address}/", flush=True)
    print(f"in a frame:     {address}{EMBED_PATH}", flush=True)
    print(f"by a script:    {address}{SCRIPT_PATH}", flush=True)
    if server.push is not None:
        print(f"for devices:    {address}{pushserve.folder_path(cfg)}push/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
