"""
The page with the sums: who listened to what, for the people of the station.

One file, written by the run into the folder ``report`` - not below the
public folder: who may see it is a matter of the web server (a password, or
nobody from outside).  The page needs no script and fetches nothing: it can
be opened from the disk as well.

Every chart is one measure in one colour, with a table of its values below
it.  The names of shows come from RASTATIME and are written as text, never as
markup.
"""

from __future__ import annotations

import math
import os
from datetime import date, timedelta
from html import escape
from pathlib import Path

from . import stats
from .config import Config
from .timeutil import from_iso

REPORT_NAME = "index.html"
#: so many shows and episodes are listed
TOP_SHOWS = 20
TOP_EPISODES = 40

TEXT = {
    "en": {
        "title": "Listen again: who listened",
        "lead": "Counted from the log of the web server since {since}; as of {counted}, "
        "by the clock of the station.",
        "nothing": "Nothing has been counted yet.",
        "week": "The last 7 days",
        "plays": "Plays",
        "hours": "Hours delivered",
        "listeners": "Listeners a day",
        "visitors": "Visitors a day",
        "phones": "Plays on phones",
        "of_30": "last 30 days",
        "on_average": "on average",
        "per_day_plays": "Plays per day, last 30 days",
        "per_day_hours": "Hours of audio delivered per day, last 30 days",
        "per_day_listeners": "Devices that listened, per day, last 30 days",
        "by_show": "Plays by show, last 30 days",
        "by_hour": "Plays by the hour of the day they began, last 30 days",
        "by_age": "Plays by days since the broadcast, last 30 days",
        "episodes": "Episodes played most, last 30 days",
        "values": "The values",
        "day": "Day",
        "show": "Show",
        "broadcast": "Broadcast",
        "hour": "Hour",
        "age": "Days since the broadcast",
        "same_day": "same day",
        "more_shows": "{n} more shows with {plays} plays are not listed.",
        "more_episodes": "{n} more episodes are not listed.",
        "hours_short": "Hours",
        "method": "How this is counted",
        "method_text": [
            "A play is what one device fetches of one episode without a pause longer than "
            "half an hour, once it amounts to half a minute of audio. The web server writes "
            "a request down when it has ended: audio that is still being sent is not in the "
            "sums yet.",
            "The hours are the audio that was sent to the devices, reckoned from the bytes. "
            "That is an upper bound of what was heard: a browser fetches ahead of what it "
            "plays, and some fetch a whole episode at once.",
            "A device is an address as the log has it together with what the browser calls "
            "itself. Listeners are devices with a play; visitors are devices whose player "
            "fetched the programme. Two people behind one address with the same browser "
            "count as one, one person on two devices as two.",
            "Programs that say what they are - search engines, monitors, command line tools - "
            "are left out.",
        ],
        "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                   "Dec"],
        "date": "{weekday}, {day} {month}",
        "short": "{day} {month}",
        "decimal": ".",
    },
    "de": {
        "title": "Nachhören: Zugriffe",
        "lead": "Gezählt aus dem Log des Webservers seit {since}; Stand {counted}, "
        "nach der Uhr des Senders.",
        "nothing": "Es wurde noch nichts gezählt.",
        "week": "Die letzten 7 Tage",
        "plays": "Wiedergaben",
        "hours": "Ausgelieferte Stunden",
        "listeners": "Hörende pro Tag",
        "visitors": "Besuche pro Tag",
        "phones": "Wiedergaben am Handy",
        "of_30": "letzte 30 Tage",
        "on_average": "im Schnitt",
        "per_day_plays": "Wiedergaben pro Tag, letzte 30 Tage",
        "per_day_hours": "Ausgelieferte Stunden Ton pro Tag, letzte 30 Tage",
        "per_day_listeners": "Geräte, auf denen gehört wurde, pro Tag, letzte 30 Tage",
        "by_show": "Wiedergaben nach Sendung, letzte 30 Tage",
        "by_hour": "Wiedergaben nach der Stunde ihres Beginns, letzte 30 Tage",
        "by_age": "Wiedergaben nach Tagen seit der Ausstrahlung, letzte 30 Tage",
        "episodes": "Meistgehörte Episoden, letzte 30 Tage",
        "values": "Die Werte",
        "day": "Tag",
        "show": "Sendung",
        "broadcast": "Ausstrahlung",
        "hour": "Stunde",
        "age": "Tage seit der Ausstrahlung",
        "same_day": "am selben Tag",
        "more_shows": "{n} weitere Sendungen mit {plays} Wiedergaben sind nicht aufgeführt.",
        "more_episodes": "{n} weitere Episoden sind nicht aufgeführt.",
        "hours_short": "Stunden",
        "method": "Wie gezählt wird",
        "method_text": [
            "Eine Wiedergabe ist, was ein Gerät von einer Episode abruft, ohne Pause von mehr "
            "als einer halben Stunde, sobald es eine halbe Minute Ton ausmacht. Der Webserver "
            "notiert einen Abruf, wenn er zu Ende ist: Ton, der gerade noch gesendet wird, "
            "steht noch nicht in den Summen.",
            "Die Stunden sind der Ton, der an die Geräte gesendet wurde, errechnet aus den "
            "Bytes. Das ist eine Obergrenze dessen, was gehört wurde: Ein Browser lädt voraus, "
            "manche laden eine ganze Episode auf einmal.",
            "Ein Gerät ist eine Adresse, wie sie im Log steht, zusammen mit dem Namen, den "
            "sich der Browser gibt. Hörende sind Geräte mit einer Wiedergabe; Besuche sind "
            "Geräte, deren Player das Programm geladen hat. Zwei Personen hinter einer Adresse "
            "mit gleichem Browser zählen als eine, eine Person mit zwei Geräten als zwei.",
            "Programme, die sich zu erkennen geben - Suchmaschinen, Überwachungen, "
            "Kommandozeilenwerkzeuge -, bleiben außen vor.",
        ],
        "weekdays": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
        "months": ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.",
                   "Nov.", "Dez."],
        "date": "{weekday}, {day}. {month}",
        "short": "{day}. {month}",
        "decimal": ",",
    },
}

# one hue for every chart: each shows one measure.  Light and dark are steps
# of the same blue, chosen for their surface.
CSS = """
:root { color-scheme: light dark; --page: #f9f9f9; --surface: #ffffff; --ink: #191919;
  --muted: #666666; --grid: #e7e7e7; --series: #257de0; }
@media (prefers-color-scheme: dark) { :root { --page: #0b0b0b; --surface: #191919;
  --ink: #efefef; --muted: #9c9c9c; --grid: #303030; --series: #338ced; } }
* { box-sizing: border-box; }
body { margin: 0; padding: 24px 16px 48px; background: var(--page); color: var(--ink);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 860px; margin: 0 auto; }
h1 { margin: 0 0 4px; font-size: 1.5em; }
h2 { margin: 0 0 12px; font-size: 1em; font-weight: 600; }
p { margin: 0 0 12px; }
.lead, .note, figcaption, th, .unit, summary { color: var(--muted); }
.lead { margin-bottom: 20px; }
figure { margin: 0; }
section { margin: 0 0 16px; padding: 16px; border-radius: 10px; background: var(--surface); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 12px; }
.tile { padding: 12px 14px; border: 1px solid var(--grid); border-radius: 8px; }
.tile b { display: block; font-size: 1.7em; font-weight: 600; line-height: 1.2; }
.tile span { display: block; color: var(--muted); font-size: 0.87em; }
.plot { overflow-x: auto; }
/* where a chart of days is wider than the screen, it begins at its newest day */
.plot.recent { direction: rtl; }
svg { display: block; width: 100%; min-width: 620px; height: auto; direction: ltr; }
svg text { fill: var(--muted); font-size: 11px; }
svg .value { fill: var(--ink); }
svg .grid { stroke: var(--grid); stroke-width: 1; }
svg .bar { fill: var(--series); }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { padding: 5px 8px 5px 0; text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--grid); }
th { font-weight: 500; font-size: 0.87em; }
td.n, th.n { text-align: right; padding: 5px 0 5px 14px; }
td.n { white-space: nowrap; }
td.name { word-break: break-word; }
td.meter { width: 38%; vertical-align: middle; }
.under { display: none; height: 6px; min-width: 2px; margin-top: 4px; border-radius: 0 3px 3px 0;
  background: var(--series); }
/* on a narrow screen the bar of a show lies below its name */
@media (max-width: 520px) { .meter { display: none; } .under { display: block; } }
.meter i { display: block; height: 10px; min-width: 2px; border-radius: 0 4px 4px 0;
  background: var(--series); }
details { margin-top: 10px; }
summary { cursor: pointer; font-size: 0.87em; }
details table { margin-top: 8px; font-size: 0.93em; }
.note { margin: 10px 0 0; font-size: 0.87em; }
"""


# ---------------------------------------------------------------------------
# small things
# ---------------------------------------------------------------------------


def _number(value: float, text: dict, digits: int = 0) -> str:
    return f"{value:.{digits}f}".replace(".", text["decimal"])


def _hours(seconds: float, text: dict) -> str:
    hours = seconds / 3600
    return _number(hours, text, 1 if hours < 100 else 0)


def _date(day: str, text: dict, form: str = "date") -> str:
    try:
        found = date.fromisoformat(day)
    except ValueError:
        return day
    return text[form].format(
        weekday=text["weekdays"][found.weekday()],
        day=found.day,
        month=text["months"][found.month - 1],
    )


def _ticks(most: float, whole: bool) -> list[float]:
    """A few round values from 0 to at least ``most``; ``whole``: no fractions."""
    if most <= 0:
        return [0, 1]
    power = 10.0 ** math.floor(math.log10(most / 4))
    step = power
    for unit in (1, 2, 5, 10):
        step = unit * power
        if whole and step < 1:
            step = 1.0
        if most / step <= 4 + 1e-9:
            break
    return [step * index for index in range(math.ceil(most / step - 1e-9) + 1)]


def _columns(values: list, labels: list[str], tips: list[str], digits: int, text: dict) -> str:
    """A column per value: one measure, one colour, ticks at round numbers."""
    width, height, left, right, top, bottom = 720, 190, 40, 8, 16, 22
    ticks = _ticks(max(values, default=0), digits == 0)
    most = ticks[-1] or 1
    plot_w, plot_h = width - left - right, height - top - bottom
    band = plot_w / max(1, len(values))
    bar = max(2.0, min(24.0, band - 2))
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-hidden="true">']
    for tick in ticks:
        y = top + plot_h - plot_h * tick / most
        out.append(
            f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}"/>'
        )
        out.append(
            f'<text x="{left - 6}" y="{y + 3.5:.1f}" text-anchor="end">'
            f"{_number(tick, text, digits if tick % 1 else 0)}</text>"
        )
    peak = max(range(len(values)), key=lambda index: values[index]) if values else -1
    for index, value in enumerate(values):
        x = left + band * index + (band - bar) / 2
        tall = plot_h * value / most
        y = top + plot_h - tall
        if value > 0:
            round_ = min(4.0, bar / 2, tall)
            # round at the end that tells the value, square on the base line
            out.append(
                f'<path class="bar" d="M{x:.1f} {top + plot_h:.1f}V{y + round_:.1f}'
                f"Q{x:.1f} {y:.1f} {x + round_:.1f} {y:.1f}H{x + bar - round_:.1f}"
                f'Q{x + bar:.1f} {y:.1f} {x + bar:.1f} {y + round_:.1f}V{top + plot_h:.1f}Z">'
                f"<title>{escape(tips[index])}</title></path>"
            )
            if index == peak:
                out.append(
                    f'<text class="value" x="{x + bar / 2:.1f}" y="{y - 4:.1f}" '
                    f'text-anchor="middle">{_number(value, text, digits)}</text>'
                )
        if labels[index]:
            out.append(
                f'<text x="{left + band * index + band / 2:.1f}" y="{height - 6}" '
                f'text-anchor="middle">{escape(labels[index])}</text>'
            )
    out.append("</svg>")
    return "".join(out)


def _table(head: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    """``head``: (text, is a number); the cells are escaped by the caller."""
    kinds = [" class=n" if number else "" for _, number in head]
    cells = "".join(f"<th{kind}>{escape(name)}</th>" for kind, (name, _) in zip(kinds, head))
    body = "".join(
        "<tr>" + "".join(f"<td{kind}>{cell}</td>" for kind, cell in zip(kinds, row)) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table>"


def _chart(title: str, svg: str, head, rows, text: dict, recent: bool = False) -> str:
    plot = '"plot recent"' if recent else "plot"
    return (
        f"<section><figure><h2>{escape(title)}</h2><div class={plot}>{svg}</div>"
        f"<details><summary>{escape(text['values'])}</summary>{_table(head, rows)}</details>"
        "</figure></section>"
    )


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------


def render(sums: dict, language: str, station: str = "") -> str:
    """The page for the sums of ``stats.summary`` (30 days)."""
    text = TEXT.get(language, TEXT["en"])
    days, plays = sums["days"], sums["plays"]
    title = f"{station} – {text['title']}" if station else text["title"]
    head = (
        f'<!doctype html><html lang="{escape(language)}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex, nofollow">'
        '<meta name="referrer" content="no-referrer">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        "style-src 'unsafe-inline'\">"
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>"
        f"<h1>{escape(title)}</h1>"
    )
    counted = sums.get("counted") or sums["generated"]
    offset = timedelta(minutes=int(sums.get("utc_offset") or 0))
    try:
        local = from_iso(counted) + offset
        as_of = f"{_date(local.date().isoformat(), text)}, {local:%H:%M}"
    except ValueError:
        as_of = counted
    lead = text["lead"].format(since=_date(sums.get("since") or "", text), counted=as_of)
    out = [head, f'<p class="lead">{escape(lead)}</p>']
    if not any(day["plays"] or day["visitors"] for day in days):
        out.append(f"<section><p>{escape(text['nothing'])}</p></section>")

    # the last seven days, as a few numbers
    week = days[-7:]
    all_plays = sum(day["plays"] for day in days)
    phones = sum(day["mobile"] for day in days)
    tiles = [
        (_number(sum(day["plays"] for day in week), text), text["plays"], ""),
        (_hours(sum(day["seconds"] for day in week), text), text["hours"], ""),
        (
            _number(sum(day["listeners"] for day in week) / max(1, len(week)), text, 1),
            text["listeners"],
            text["on_average"],
        ),
        (
            _number(sum(day["visitors"] for day in week) / max(1, len(week)), text, 1),
            text["visitors"],
            text["on_average"],
        ),
        (
            f"{_number(100 * phones / all_plays, text)} %" if all_plays else "–",
            text["phones"],
            text["of_30"],
        ),
    ]
    out.append(f"<section><h2>{escape(text['week'])}</h2><div class=tiles>")
    for value, label, hint in tiles:
        hint = f"<span>{escape(hint)}</span>" if hint else ""
        out.append(f"<div class=tile><b>{escape(value)}</b>{escape(label)}{hint}</div>")
    out.append("</div></section>")

    # day by day: three measures, three charts on the same days
    labels = [
        _date(day["day"], text, "short") if (len(days) - 1 - index) % 5 == 0 else ""
        for index, day in enumerate(days)
    ]
    for key, digits, name in (
        ("plays", 0, text["plays"]),
        ("hours", 1, text["hours"]),
        ("listeners", 0, text["listeners"]),
    ):
        values = [day["seconds"] / 3600 if key == "hours" else day[key] for day in days]
        shown = [_number(value, text, digits) for value in values]
        tips = [f"{_date(day['day'], text)}: {shown[index]}" for index, day in enumerate(days)]
        rows = [[escape(_date(day["day"], text)), shown[index]] for index, day in enumerate(days)]
        out.append(
            _chart(
                text[f"per_day_{key}"],
                _columns(values, labels, tips, digits, text),
                [(text["day"], False), (name, True)],
                list(reversed(rows)),
                text,
                recent=True,
            )
        )

    # by show: ranked, the longest bar first
    shows: dict[int, dict] = {}
    for play in plays:
        entry = shows.setdefault(play["show_id"], {"name": play["show"], "plays": 0, "seconds": 0})
        entry["name"] = play["show"] or entry["name"]
        entry["plays"] += play["plays"]
        entry["seconds"] += play["seconds"]
    ranked = sorted(shows.values(), key=lambda entry: (-entry["plays"], -entry["seconds"]))
    if ranked:
        most = ranked[0]["plays"] or 1
        rows = ""
        for entry in ranked[:TOP_SHOWS]:
            share = f'style="width:{100 * entry["plays"] / most:.1f}%"'
            rows += (
                f'<tr><td class=name>{escape(entry["name"] or "–")}<i class=under {share}></i></td>'
                f"<td class=meter><i {share}></i></td>"
                f'<td class=n>{entry["plays"]}</td>'
                f'<td class=n>{_hours(entry["seconds"], text)}</td></tr>'
            )
        rest = ranked[TOP_SHOWS:]
        note = (
            f'<p class="note">'
            + escape(text["more_shows"].format(n=len(rest), plays=sum(e["plays"] for e in rest)))
            + "</p>"
            if rest
            else ""
        )
        out.append(
            f"<section><h2>{escape(text['by_show'])}</h2><table><thead><tr>"
            f"<th>{escape(text['show'])}</th><th class=meter></th>"
            f"<th class=n>{escape(text['plays'])}</th>"
            f"<th class=n>{escape(text['hours_short'])}</th></tr></thead><tbody>{rows}</tbody>"
            f"</table>"
            f"{note}</section>"
        )

    # when in the day, and how long after the broadcast
    hours = sums["hours"]
    out.append(
        _chart(
            text["by_hour"],
            _columns(
                hours,
                [f"{hour:02d}" if hour % 3 == 0 else "" for hour in range(24)],
                [f"{hour:02d}:00–{hour:02d}:59: {count}" for hour, count in enumerate(hours)],
                0,
                text,
            ),
            [(text["hour"], False), (text["plays"], True)],
            [[f"{hour:02d}:00", str(count)] for hour, count in enumerate(hours)],
            text,
        )
    )
    ages = [0] * 9
    for play in plays:
        ages[min(8, stats.age_in_days(play["day"], play["local_day"]))] += play["plays"]
    age_names = [text["same_day"]] + [str(age) for age in range(1, 8)] + ["8+"]
    out.append(
        _chart(
            text["by_age"],
            _columns(
                ages,
                ["0"] + age_names[1:],
                [f"{name}: {count}" for name, count in zip(age_names, ages)],
                0,
                text,
            ),
            [(text["age"], False), (text["plays"], True)],
            [[escape(name), str(count)] for name, count in zip(age_names, ages)],
            text,
        )
    )

    # the episodes that were played most
    episodes: dict[int, dict] = {}
    for play in plays:
        entry = episodes.setdefault(play["episode_id"], {**play, "plays": 0, "seconds": 0})
        entry["plays"] += play["plays"]
        entry["seconds"] += play["seconds"]
    listed = sorted(episodes.values(), key=lambda e: (-e["plays"], -e["seconds"], e["starts"]))
    if listed:
        rows = []
        for entry in listed[:TOP_EPISODES]:
            try:
                began = f"{from_iso(entry['starts']) + offset:%H:%M}"
            except ValueError:
                began = ""
            rows.append(
                [
                    escape(f"{_date(entry['local_day'], text)}, {began}"),
                    escape(entry["show"] or "–"),
                    str(entry["plays"]),
                    _hours(entry["seconds"], text),
                ]
            )
        rest = len(listed) - TOP_EPISODES
        note = ""
        if rest > 0:
            note = f'<p class="note">{escape(text["more_episodes"].format(n=rest))}</p>'
        table = _table(
            [(text["broadcast"], False), (text["show"], False), (text["plays"], True),
             (text["hours_short"], True)],
            rows,
        )
        out.append(f"<section><h2>{escape(text['episodes'])}</h2>{table}{note}</section>")

    out.append(f"<section><h2>{escape(text['method'])}</h2>")
    out.extend(f"<p>{escape(line)}</p>" for line in text["method_text"])
    out.append("</section></main></body></html>")
    return "".join(out)


def write(cfg: Config, sums: dict, station: str = "") -> Path:
    """Write the page into the folder of the report, in one step."""
    cfg.report_dir.mkdir(parents=True, exist_ok=True)
    target = cfg.report_dir / REPORT_NAME
    held = target.with_name(REPORT_NAME + ".new")
    held.write_text(render(sums, cfg.language, station), encoding="utf-8", newline="\n")
    os.replace(held, target)
    return target
