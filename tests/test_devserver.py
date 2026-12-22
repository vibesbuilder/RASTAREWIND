"""The web server for development: this machine only, and parts of a file on request."""

from __future__ import annotations

import http.client
import threading

import pytest

from rastarewind import devserver

DATA = bytes(range(256)) * 4


@pytest.fixture
def served(tmp_path):
    """A running server over a folder; yields a function that asks it."""
    folder = tmp_path / "public"
    folder.mkdir()
    (folder / "index.html").write_text("<!DOCTYPE html><title>page</title>", encoding="utf-8")
    (folder / "audio.mp3").write_bytes(DATA)
    (folder / "empty.mp3").write_bytes(b"")
    for name in ("theme.css", "player.js", "programme.json", "Station.woff2", "Station.woff"):
        (folder / name).write_bytes(b"{}")
    (folder / "sub").mkdir()
    (tmp_path / "secret.txt").write_text("not public", encoding="utf-8")
    server = devserver.make_server(folder, port=0, quiet=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]

    def ask(path: str, method: str = "GET", **headers):
        connection = http.client.HTTPConnection(host, port, timeout=10)
        try:
            connection.request(method, path, headers=headers)
            response = connection.getresponse()
            # the headers as a message: asked for in any spelling
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    ask.host = host
    try:
        yield ask
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("bytes=0-9", (0, 9)),
        ("bytes=10-", (10, 99)),
        ("bytes=-5", (95, 99)),
        ("bytes=-500", (0, 99)),
        ("bytes=90-500", (90, 99)),
        ("bytes=99-99", (99, 99)),
        (" bytes=0-0 ", (0, 0)),
        ("bytes=100-", None),
        ("bytes=20-10", None),
        ("bytes=-0", None),
        ("bytes=-", None),
        ("bytes=0-9,20-29", None),
        ("items=0-9", None),
        ("", None),
    ],
)
def test_parse_range(header, expected):
    assert devserver.parse_range(header, 100) == expected


def test_nothing_of_an_empty_file():
    assert devserver.parse_range("bytes=0-", 0) is None


def test_listens_on_this_machine_only(served):
    assert served.host == "127.0.0.1"
    assert devserver.HOST == "127.0.0.1"


def test_whole_file(served):
    status, headers, body = served("/audio.mp3")
    assert status == 200
    assert body == DATA
    assert headers["Accept-Ranges"] == "bytes"
    assert headers["Content-Type"] == "audio/mpeg"
    assert headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("theme.css", "text/css"),
        ("player.js", "text/javascript"),
        ("programme.json", "application/json"),
        ("Station.woff2", "font/woff2"),
        ("Station.woff", "font/woff"),
    ],
)
def test_types_of_what_a_public_folder_holds(served, name, expected):
    status, headers, _ = served("/" + name)
    assert status == 200
    assert headers["Content-Type"] == expected


def test_page_at_the_root(served):
    status, headers, body = served("/")
    assert status == 200
    assert body.startswith(b"<!DOCTYPE html>")
    assert headers["Content-Type"].startswith("text/html")


@pytest.mark.parametrize(
    ("wanted", "first", "last"),
    [("bytes=10-19", 10, 19), ("bytes=1000-", 1000, 1023), ("bytes=-24", 1000, 1023)],
)
def test_part_of_a_file(served, wanted, first, last):
    status, headers, body = served("/audio.mp3", Range=wanted)
    assert status == 206
    assert body == DATA[first : last + 1]
    assert headers["Content-Range"] == f"bytes {first}-{last}/{len(DATA)}"
    assert headers["Content-Length"] == str(last - first + 1)
    assert headers["Content-Type"] == "audio/mpeg"


def test_part_past_the_end_is_refused(served):
    status, headers, body = served("/audio.mp3", Range="bytes=5000-")
    assert (status, body) == (416, b"")
    assert headers["Content-Range"] == f"bytes */{len(DATA)}"
    assert served("/empty.mp3", Range="bytes=0-")[0] == 416


def test_head_of_a_part_sends_no_body(served):
    status, headers, body = served("/audio.mp3", method="HEAD", Range="bytes=0-9")
    assert (status, body) == (206, b"")
    assert headers["Content-Length"] == "10"


def test_no_list_of_a_folder(served):
    status, _, body = served("/sub/")
    assert status == 404
    assert b"audio.mp3" not in body


def test_nothing_is_posted_to_a_public_folder(served):
    status, _, body = served("/push/subscribe", method="POST", **{"Content-Length": "0"})
    assert (status, body) == (404, b"")


def test_it_stands_before_the_service_for_devices_where_a_station_tells(tmp_path):
    """What the page of the player sends for the service is answered as the service does."""
    from rastarewind import push
    from rastarewind.config import App, Config, Push

    cfg = Config(
        data_dir=tmp_path / "data",
        public_base_url="http://localhost:8137/",
        app=App(enabled=True),
        push=Push(enabled=True, contact="mailto:tech@example.org"),
    )
    cfg.public_dir.mkdir(parents=True)
    server = devserver.make_server(cfg.public_dir, port=0, quiet=True, push=cfg)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        said = (
            '{"endpoint": "http://localhost:9000/abc", "keys": {"p256dh": "%s", "auth": "%s"}}'
            % (push.b64(b"\x04" + bytes(64)), push.b64(bytes(16)))
        ).encode()

        def post(path: str, origin: str) -> int:
            connection = http.client.HTTPConnection(*server.server_address[:2], timeout=10)
            try:
                headers = {"Origin": origin, "Content-Type": "application/json"}
                connection.request("POST", path, body=said, headers=headers)
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()

        assert post("/push/subscribe", "http://localhost:8137") == 204
        assert post("/push/subscribe", "http://localhost:9999") == 403
        assert post("/other", "http://localhost:8137") == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    with push.Devices(push.db_path(cfg)) as devices:
        assert devices.count() == 1


def test_nothing_from_outside_the_folder(served):
    for path in ("/../secret.txt", "/sub/../../secret.txt", "/%2e%2e/secret.txt"):
        status, _, body = served(path)
        assert status == 404, path
        assert b"not public" not in body
    assert served("/missing.mp3", Range="bytes=0-9")[0] == 404


def test_page_that_embeds_the_player(served):
    status, headers, body = served(devserver.EMBED_PATH)
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b'<iframe src="/"' in body
    _, _, body = served(devserver.EMBED_PATH + "?lang=de")
    assert b'<iframe src="/?lang=de"' in body
    # what is asked for is text in the page, never markup
    _, _, body = served(devserver.EMBED_PATH + '?x="><script>alert(1)</script>')
    assert b"<script>" not in body


def test_page_that_takes_the_player_in_by_a_script(served):
    status, headers, body = served(devserver.SCRIPT_PATH)
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b'<div data-rastarewind><a href="/">' in body
    assert b'<script src="/embed.js" async></script>' in body
    # the page has rules of its own for what the player is made of
    for rule in (b"button {", b"a {", b"ul, ol, li {", b"[hidden] {"):
        assert rule in body, rule

    _, _, body = served(devserver.SCRIPT_PATH + "?layout=stage&scheme=dark&lang=de&width=360")
    assert b'<div data-rastarewind data-layout="stage" data-scheme="dark" data-lang="de">' in body
    assert b"max-width: 360px;" in body
    _, _, body = served(devserver.SCRIPT_PATH + "?player=http://127.0.0.1:8137/")
    assert b'<script src="http://127.0.0.1:8137/embed.js" async></script>' in body


@pytest.mark.parametrize(
    "query",
    [
        "layout=%22%3E%3Cscript%3Ealert(1)%3C/script%3E",
        "scheme=dark%22%20onload=%22alert(1)",
        "lang=de%22%3E%3Cscript%3E",
        "width=360%3B%7D%3C/style%3E%3Cscript%3E",
        "width=99999",
        "player=http://example.org/",
        "player=http://127.0.0.1:8137/%22%3E%3Cscript%3E",
        "player=javascript:alert(1)",
    ],
)
def test_script_page_takes_nothing_as_it_came(served, query):
    _, _, plain = served(devserver.SCRIPT_PATH)
    _, _, body = served(devserver.SCRIPT_PATH + "?" + query)
    assert body == plain


def test_nobody_may_fetch_from_another_page_unless_told(served):
    assert served("/programme.json")[1]["Access-Control-Allow-Origin"] is None


def test_a_page_at_another_address_may_fetch_when_told(tmp_path):
    folder = tmp_path / "public"
    folder.mkdir()
    (folder / "programme.json").write_bytes(b"{}")
    (folder / "audio.mp3").write_bytes(DATA)
    server = devserver.make_server(
        folder, port=0, quiet=True, allow_origin="http://localhost:8138"
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for path, method in (("/programme.json", "GET"), ("/audio.mp3", "HEAD")):
            connection = http.client.HTTPConnection(*server.server_address[:2], timeout=10)
            try:
                connection.request(method, path)
                response = connection.getresponse()
                response.read()
                assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:8138"
            finally:
                connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


@pytest.mark.parametrize("origin", ["*", "localhost:8138", "http://localhost:8138/", "http://a b"])
def test_an_origin_is_a_scheme_a_host_and_perhaps_a_port(tmp_path, origin):
    with pytest.raises(ValueError):
        devserver.make_server(tmp_path, port=0, quiet=True, allow_origin=origin)


def test_folder_must_be_there(tmp_path, capsys):
    assert devserver.main(["--dir", str(tmp_path / "missing")]) == 1
    assert "not a folder" in capsys.readouterr().err
    assert devserver.main(["--config", str(tmp_path / "missing.toml")]) == 2
    # a configuration whose public folder was never made: nothing has run yet
    config = tmp_path / "rastarewind.toml"
    data = (tmp_path / "data").as_posix()
    config.write_text(f'[rastarewind]\ndata_dir = "{data}"\n', encoding="utf-8")
    assert devserver.main(["--config", str(config)]) == 1
