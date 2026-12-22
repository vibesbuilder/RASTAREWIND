"""
What a link to the player looks like where links are shown as cards: what
the page of the player says of itself, and the cards of the episodes.
"""

from __future__ import annotations

import json
import os
import re
from datetime import timedelta

from conftest import EPISODES, NOW

from rastarewind import cards, player
from rastarewind import store as state
from rastarewind.config import App

BASE = "https://player.example.org/"


def public(world):
    return world.cfg().public_dir


def page(world) -> str:
    return (public(world) / "index.html").read_text(encoding="utf-8")


def card(world, number: int) -> str:
    return (public(world) / cards.FOLDER / f"{number}.html").read_text(encoding="utf-8")


def pages(world) -> list[str]:
    return sorted(entry.name for entry in (public(world) / cards.FOLDER).iterdir())


def told(world) -> list[int]:
    """The episodes that have a card which says what they are."""
    found = []
    for name in pages(world):
        number = int(name.split(".")[0])
        if cards.GONE_MARK not in card(world, number):
            found.append(number)
    return found


def document(world) -> dict:
    return json.loads((public(world) / player.PROGRAMME_NAME).read_text(encoding="utf-8"))


def tag(text: str, name: str) -> str:
    """What a page says under a name, as it is written there."""
    found = re.search(rf'<meta (?:property|name)="{re.escape(name)}" content="([^"]*)">', text)
    return found.group(1) if found else ""


def name_station(world, name: str = "Example Radio") -> None:
    opened = world.store()
    opened.set_meta(state.STATION_NAME, name)
    opened.close()


# ---------------------------------------------------------------------------
# the page of the player
# ---------------------------------------------------------------------------


def test_the_page_of_the_player_says_what_the_station_is(world):
    name_station(world)
    assert world.run(public_base_url=BASE).ok
    text = page(world)
    assert cards.HEAD_MARK not in text
    assert tag(text, "og:type") == "website"
    assert tag(text, "og:title") == "Example Radio – Listen again"
    assert tag(text, "og:site_name") == "Example Radio"
    assert tag(text, "og:description") == "The programme of the last 7 days, to listen to again."
    assert tag(text, "description") == tag(text, "og:description")
    assert tag(text, "og:url") == BASE
    assert tag(text, "twitter:card") == "summary"
    # no logo, no picture: a card without one
    assert "og:image" not in text
    # all of it stands in the head, where a program that runs no script reads it
    assert text.index("og:title") < text.index("</head>")


def test_the_page_speaks_the_language_of_the_station(world):
    name_station(world)
    world.run(public_base_url=BASE, language="de", publish_days=28)
    text = page(world)
    assert tag(text, "og:title") == "Example Radio – Nachhören"
    assert tag(text, "og:description") == "Das Programm der letzten 28 Tage zum Nachhören."
    # one day is not "the last 1 days"
    world.run(public_base_url=BASE, publish_days=1)
    assert tag(page(world), "og:description") == "The programme of the station, to listen to again."


def test_without_an_address_the_page_names_no_address_and_no_episode_has_a_card(world):
    name_station(world)
    assert world.run().ok
    text = page(world)
    assert tag(text, "og:title") == "Example Radio – Listen again"
    assert "og:url" not in text and "og:image" not in text
    assert not (public(world) / cards.FOLDER).exists()
    assert "cards" not in document(world)
    # an address that is none is no address
    assert cards.base_of(world.cfg(public_base_url="player.example.org")) == ""
    assert cards.base_of(world.cfg(public_base_url="ftp://player.example.org/")) == ""
    assert cards.base_of(world.cfg(public_base_url="https://example.org/listen")) == (
        "https://example.org/listen/"
    )


def test_a_name_is_text_and_never_markup(world):
    name_station(world, 'Radio "Example" <b>&</b> Friends')
    world.run(public_base_url=BASE)
    text = page(world)
    assert "<b>" not in text
    assert tag(text, "og:site_name") == "Radio &quot;Example&quot; &lt;b&gt;&amp;&lt;/b&gt; Friends"
    world.programme(
        EPISODES,
        shows=[
            {"id": 1, "name": '<script>alert("x")</script>'},
            {"id": 2, "name": "News"},
        ],
    )
    world.run(public_base_url=BASE)
    found = card(world, 10)
    assert "<script>alert" not in found
    assert tag(found, "og:title") == "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;"
    # one script, and it is the one of this program
    assert found.count("<script") == 1


# ---------------------------------------------------------------------------
# the cards of the episodes
# ---------------------------------------------------------------------------


def test_every_listed_episode_has_a_card(world):
    name_station(world)
    assert world.run(public_base_url=BASE).ok
    found = document(world)
    assert found["cards"] == "e/"
    assert told(world) == [episode["id"] for episode in found["episodes"]] == [10, 11]
    # 12 was listed while it waited for its recording, and there was none:
    # it left the list like any other, and its page says nothing of it
    assert pages(world) == ["10.html", "11.html", "12.html"]
    assert cards.GONE_MARK in card(world, 12) and "News" not in card(world, 12)
    text = card(world, 10)
    assert tag(text, "og:title") == "Morning Show"
    assert tag(text, "og:site_name") == "Example Radio"
    # by the clock of the station; this one tells no offset
    assert tag(text, "og:description") == "Broadcast of 5 June 2026, 11:59–12:01"
    assert tag(text, "og:url") == f"{BASE}e/10.html"
    assert "<title>Morning Show – Example Radio</title>" in text
    # it leads on: by its script, and by a link for a browser that runs none
    script = f'<script src="../lead.js?v={cards.lead_version()}" data-episode="10" data-app="">'
    assert script in text
    assert '<a href="../#e=10&amp;t=0">Morning Show – Listen again</a>' in text
    assert (public(world) / cards.LEAD_NAME).read_bytes() == (
        cards.WEB_DIR / cards.LEAD_NAME
    ).read_bytes()
    # nothing but that script runs in it, and it is not for a search engine
    assert "default-src 'none'; script-src 'self';" in text
    assert tag(text, "robots") == "noindex" and tag(text, "referrer") == "no-referrer"
    # a card says nothing the list of the player does not say
    assert cards.GONE_MARK not in text and 'http-equiv="refresh"' not in text


def test_a_card_is_written_once(world):
    world.run(public_base_url=BASE)
    target = public(world) / cards.FOLDER / "10.html"
    stamp = target.stat().st_mtime_ns - 5_000_000_000
    os.utime(target, ns=(stamp, stamp))
    world.run(now=NOW + timedelta(minutes=5), public_base_url=BASE)
    assert target.stat().st_mtime_ns == stamp
    # nothing of the making is left in the folder of the cards
    assert pages(world) == ["10.html", "11.html", "12.html"]


def test_a_card_speaks_the_language_and_the_clock_of_the_station(world):
    cfg = world.cfg(public_base_url=BASE, language="de")
    found = {
        "station": {"name": "Example Radio", "picture": "img/logo-512.png"},
        "shows": {
            "1": {"name": "Morning Show", "picture": "img/show-512.jpg", "description": None},
            "2": {"name": "News", "picture": None, "description": "Every hour.\nSecond line."},
        },
    }
    morning = {
        "id": 7,
        "show": "1",
        "starts": "2026-06-05T04:00:00.000Z",
        "ends": "2026-06-05T07:05:00.000Z",
        "offset": 120,
        "description": "Guests of today.\nMore below.",
    }
    text = cards.card(cfg, found, morning).decode("utf-8")
    assert '<html lang="de">' in text
    said = "Sendung vom 5.6.2026, 6:00–9:05 Uhr · Guests of today."
    assert tag(text, "og:description") == said
    # the picture of the show, by its whole address
    assert tag(text, "og:image") == f"{BASE}img/show-512.jpg"
    news = dict(morning, id=8, show="2", description=None)
    text = cards.card(cfg, found, news).decode("utf-8")
    # what the show says of itself where the episode says nothing; the logo where it has no picture
    assert tag(text, "og:description").endswith(" Uhr · Every hour.")
    assert tag(text, "og:image") == f"{BASE}img/logo-512.png"
    # a long text is cut
    long = dict(news, description="word " * 100)
    about = tag(cards.card(cfg, found, long).decode("utf-8"), "og:description")
    assert about.endswith("…") and len(about) < 260
    # inside the app the card leads to where the app starts
    with_app = world.cfg(public_base_url=BASE, app=App(enabled=True, layout="stage"))
    assert 'data-app="./?layout=stage"' in cards.card(with_app, found, morning).decode("utf-8")


def test_an_episode_that_is_gone_keeps_a_page_that_says_nothing_of_it(world):
    name_station(world)
    world.run(public_base_url=BASE)
    assert "Morning Show" in card(world, 10)
    # the studio takes the episode out of its programme
    world.programme({11: EPISODES[11]})
    assert world.run(now=NOW + timedelta(minutes=5), public_base_url=BASE).ok
    assert [episode["id"] for episode in document(world)["episodes"]] == [11]
    assert told(world) == [11] and "10.html" in pages(world)
    text = card(world, 10)
    assert cards.GONE_MARK in text and "Morning Show" not in text
    # what the station is, and the way on to the player - which says that it is gone
    assert tag(text, "og:title") == "Example Radio – Listen again"
    assert tag(text, "og:url") == BASE
    assert 'data-episode="10"' in text and '<a href="../#e=10&amp;t=0">' in text
    assert cards.GONE_MARK not in card(world, 11)


def test_the_page_of_a_gone_episode_goes_after_a_year(world):
    name_station(world)
    world.run(public_base_url=BASE)
    world.programme({11: EPISODES[11]})
    later = NOW + timedelta(minutes=5)
    world.run(now=later, public_base_url=BASE)
    target = public(world) / cards.FOLDER / "10.html"
    # the clock of the file is the one of this machine: it is set to that of the test
    gone_at = later.timestamp()
    os.utime(target, (gone_at, gone_at))
    almost = later + timedelta(days=cards.LEAD_DAYS - 1)
    # said anew within its year - the station has another name - its year goes on
    name_station(world, "Example FM")
    world.run(now=almost, public_base_url=BASE)
    assert "Example FM" in card(world, 10)
    assert target.stat().st_mtime == gone_at
    world.run(now=later + timedelta(days=cards.LEAD_DAYS + 1), public_base_url=BASE)
    assert not target.exists()


def test_switched_off_or_without_an_address_the_cards_go(world):
    world.run(public_base_url=BASE)
    folder = public(world) / cards.FOLDER
    assert told(world) == [10, 11]
    # something that is not a card of this program is left alone
    (folder / "notes.txt").write_text("not ours", encoding="utf-8")
    world.run(now=NOW + timedelta(minutes=5))
    assert pages(world) == ["notes.txt"]
    assert "cards" not in document(world)
    (folder / "notes.txt").unlink()
    world.run(now=NOW + timedelta(minutes=10), public_base_url=BASE)
    assert told(world) == [10, 11]
    world.run(now=NOW + timedelta(minutes=15), public_base_url=BASE, enabled=False)
    assert not folder.exists()
    assert "cards" not in document(world)
