# RASTAREWIND

Listen again to the programme of a radio station. RASTAREWIND puts the
last days of the programme online, episode by episode: a listener picks a
day, picks a show, listens, and jumps to any moment inside it.

RASTAREWIND is the companion of
[RASTATIME](https://github.com/vibesbuilder/RASTATIME), the automation
system of the station, and runs on a server of its own. RASTATIME delivers
its 24/7 recordings and the programme data. RASTAREWIND cuts one audio
file per episode out of them, keeps it online for a set number of days and
deletes it afterwards. The player is a page of static files; a website
takes it in by a script or in a frame.

A station with another automation system delivers the same files with a
sender of its own: [docs/DELIVERY.md](docs/DELIVERY.md).

Version 0.4.1 - what changed is in the [changelog](CHANGELOG.md).

## Features

**The archive**

- One audio file per episode, cut out of the recordings without
  re-encoding: what is online is what was broadcast.
- Online for 1 to 30 days, counted in calendar days of the station, then
  deleted.
- An episode that is still on air is online hour by hour - or every 30, 15
  or 10 minutes where the studio splits its recording so.
- What changes at the studio follows: an episode that was moved is cut
  again, one that was removed is taken down.
- A hole in a recording is not hidden: the player shows where it is.
- A master switch, and a list of shows that are never published.

**The player**

- Days, episodes and a time line that tells the time of day; a link leads
  to a moment of an episode.
- Three layouts - `schedule`, `list`, `stage` -, each in light and dark.
- The looks of the station in one style sheet: colours, fonts, sizes,
  spacing, width.
- The colours and pictures the shows have in RASTATIME; the picture of a
  show is also handed to the lock screen of a phone.
- A logo of the station, delivered or set in the configuration, where a
  show has no picture - and in the stage layout before an episode is
  chosen.
- With more than eight days online: steps of a week and a calendar of the
  days.
- Every show by its name, with a field to find one, and its episodes of
  every day that is online - and when it is on air next. A station
  keeps shows out of that list, or out of the list, its search, the
  favourites and the notifications: by name, or by the type they have
  at the studio, such as repeats.
- The programme of the days ahead, where the studio delivers what it has
  planned.
- At the end of an episode the next one of the broadcast follows by
  itself - for a set number of hours without a touch, or not at all.
- A sleep timer: stop in 15 minutes to 3 hours, or at the end of the
  episode.
- A link to a moment goes to the share menu of a phone, and shows as a
  card where links are shown so: the show, the day and the time, the
  picture of the show.
- As an app, where a station switches it on: a phone puts the page of
  the player on its home screen and opens it without the bars of a
  browser, and the page keeps the favourite shows of its listener on
  the device - and says when they are on air next, where the studio
  delivers what it has planned. An episode goes on where its listener
  stopped, and the Back key of an Android phone does not end at once
  what plays.
- Notifications, where a station switches them on: a device tells its
  listener when a new episode of a favourite show can be listened to.
  The player asks for them when a show is marked.
- English and German, chosen by the browser of the listener.
- One plain script: no library, no build step, nothing loaded from
  elsewhere, no cookies.
- On a website as a part of the page, shielded from its style sheets, or
  in a frame.

**Running it**

- No web application. A job writes static files and a web server serves
  them; there is no login and no database server.
- Python with its standard library, ffmpeg, and SQLite for the state.
  Notifications alone need more: the package `cryptography`, and a small
  service of this program behind the web server that takes in the
  devices to tell.
- Every delivery is checked against its size and SHA-256 before it is
  taken; what fails is set aside and reported.
- Messages by Telegram or by mail when recordings stop arriving, runs keep
  failing, a file is refused or the drive fills up - and when it is over.
- Listening figures from the access log of the web server: plays and
  hours per day and episode, listeners per day - as a page for the people
  of the station and as a file for the Analytics of RASTATIME.

Not part of it yet: sections inside an episode, and listening near-live
from the stream.

## How it works

```
 studio                         server of RASTAREWIND
+-----------+   SFTP   +-------+     +------+     +---------+
| RASTATIME | -------> | inbox | --> | raw\ | --> | public\ | --> web server
+-----------+          +-------+     +------+     +---------+
 recordings, cue files,  checked      kept, never   one file per episode,
 programme data          and taken    public        the player, the list
```

`python -m rastarewind run` is one complete pass: put the player into
`public\`, empty the inbox, take down what must not be online, cut and
publish what is due, tell the player what is online, delete old
recordings. A scheduled task starts it every five minutes.

The rules it keeps:

- **Fail closed.** The master switch is off by default. A show on the
  exclusion list is never published. Published files have random names and
  are deleted when their days are over. The recordings themselves are never
  reachable from outside.
- **Static.** The web server sees one folder and needs nothing but to
  serve files from it.

## Requirements

- Windows, Python 3.11 or newer - no further packages at run time
- ffmpeg and ffprobe
- RASTATIME 1.16.0 or newer with its export to RASTAREWIND, delivering by
  SFTP - or another sender that delivers what
  [docs/DELIVERY.md](docs/DELIVERY.md) describes
- a web server that serves a folder over HTTPS - the operation guide has an
  entry for Caddy

## Trying it without a studio

Copy `config\rastarewind.example.toml` to `config\rastarewind.toml`, set
`data_dir` to a folder for the trial and `enabled = true`.

A generator makes recordings whose tone tells the time and delivers them
into the inbox the way the export of RASTATIME does (about 40 seconds per
hour of audio). With `data_dir = "C:/rastarewind-demo"`:

```powershell
python -m rastarewind.testdata --inbox C:\rastarewind-demo\inbox --hours 2
python -m rastarewind run
python -m rastarewind status
python -m rastarewind.devserver
```

The last line serves the player at `http://127.0.0.1:8137/`, to this
machine only. `http://127.0.0.1:8137/embed-script-test` shows it inside a
page that takes it in by a script, `http://127.0.0.1:8137/embed-test`
inside a frame.

`--pictures` adds a picture for every show that has a colour, and
`--piece-minutes 30`, `15` or `10` delivers the same hours in pieces of
that length.

`run` ends with exit code 0 when all is fine, with 1 when something failed
or a delivered file was refused (see `log\rastarewind.log` in the data
folder), and with 2 when the configuration is wrong.

## The player on a website

As a part of the page, put there by a script:

```html
<div data-rastarewind><a href="https://rewind.example.org/">Listen again</a></div>
<script src="https://rewind.example.org/embed.js" async></script>
```

The style sheets of the website do not reach the player, and those of the
player do not reach the website; the player wears the font of the page
around it. The element may ask for a language, a layout and colours:
`data-lang="de"`, `data-layout="list"`, `data-scheme="dark"` - and for
the player of one show: `data-show="Morning Show"`.

Or in a frame:

```html
<iframe src="https://rewind.example.org/?lang=de" title="Listen again"
        style="width: 100%; height: 640px; border: 0"
        allow="autoplay; clipboard-write"></iframe>
```

An address like `https://rewind.example.org/#e=4711&t=754` opens an episode
at a moment; the player has a button that copies such a link. In a page of
a website the link is the address of that page with the same ending.

### Layouts

| `layout` | What it looks like |
|---|---|
| `"schedule"` (the default) | One day at a time, with arrows. The episodes stand along a rail of the day, under the headings night, morning, afternoon, evening. The controls float above the list once an episode is chosen. |
| `"list"` | The days as a row of buttons. The episodes as a list with their time span and one line of description. The controls at the lower edge. |
| `"stage"` | The controls large at the top, where they stay while the list moves: a big play button, the name of the show, its picture, the time line with clock times. Below it the days as tiles and every episode as a card. |

With more than eight days online every layout steps by weeks as well as by
days, and `schedule` opens a calendar of the days.

The setting `scheme` chooses the colours: `"light"`, `"dark"`, or `"auto"` -
dark where the device of the listener asks for it. A page that embeds the
player may ask for something else than the station has set:
`?layout=stage`, `?scheme=dark`.

### The looks of the station

They go into a style sheet of its own, named by the setting `theme_css`.
Everything is a variable - colours for light and for dark, the type, space
and shape:

```css
.rr {
  --rr-accent: #b3261e;      /* filled areas: the play button, the chosen day */
  --rr-on-accent: #ffffff;   /* text and signs on it */
  --rr-font: Georgia, serif;
  --rr-font-size: 17px;      /* every other size follows it */
  --rr-max-width: 640px;
  --rr-radius: 0;            /* square corners */
}
.rr[data-scheme="dark"] {
  --rr-accent: #ff8a80;
  --rr-on-accent: #1c1c1e;
}
```

[config/theme.example.css](config/theme.example.css) is the template: every
variable with the value of the player and a line on what it is for. Font
files that lie in the folder of the style sheet are served with it, so a
station can use a font of its own without a third party.

## Privacy

RASTAREWIND is built to know as little about listeners as it can:

- **The player keeps nothing in the browser** - no cookies, no counting
  script. One thing a station can switch on: with the player as an app,
  the page of the player keeps the favourite shows of its listener on
  the device. The names of the shows and nothing of what was heard, and
  never as a part of another website. They stay on the device unless
  its listener asks for notifications.
- **Notifications are asked for, device by device.** Where a station
  sends them and a listener switches them on, the server of the station
  keeps for that device: the address its browser was given at its push
  service, two keys, the language of the page and the names of the
  marked shows. No name of a person, no address of a network, nothing
  of what was heard. The address a new device comes from is counted by
  for ten minutes, in memory, to keep misuse away, and written nowhere.
  A message goes through the push service of the browser - Google,
  Mozilla, Apple or Microsoft -, encrypted for the device, so that the
  push service cannot read it. Switched off, the device is forgotten at
  once.
- **Nothing comes from a third party.** Script, style sheet, fonts,
  pictures and audio all come from the address of the player.
- **Listening figures are sums.** They are read from the access log of the
  web server. What tells one device from another is kept as a value that
  cannot be turned back into an address, for two days at most; after that
  a day is a number.
- **The access log belongs to the station.** What the web server writes
  down and for how long is set there. The operation guide shows how to cut
  addresses short and how to limit the days the log is kept (section 6).
- **The figures are not public.** The page with them lies outside the
  public folder; the web server shows it to nobody unless it is told to.
- **Audio goes when its days are over,** and a show on the exclusion list
  never goes online.

A browser that opens the player - on its own address or inside a website -
talks to the server of the player, which sees its address as every web
server does. A station that runs RASTAREWIND says so in its privacy
notice.

## Operation

In short - the whole of it is in [docs/OPERATION.md](docs/OPERATION.md):

1. The program in a folder of its own, at a fixed version; the data folder
   with the configuration next to it; both closed to ordinary accounts.
2. The studio delivers by SFTP into the inbox.
3. A scheduled task starts `python -m rastarewind run --config ...` every
   five minutes.
4. A web server serves `public\` over HTTPS and nothing else.
5. With the master switch off the server only receives. Fill in the
   exclusion list, then switch on.
6. For notifications, if they are wanted: the package `cryptography`, a
   second task that keeps `python -m rastarewind push-serve` running, and
   one path of the web server passed on to it.

## Documentation

| | |
|---|---|
| [docs/OPERATION.md](docs/OPERATION.md) | setting it up on a server and keeping it running: folders, configuration, scheduled task, web server, access log, going online, updating |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | what was decided and why |
| [docs/DELIVERY.md](docs/DELIVERY.md) | delivering without RASTATIME: what a sender of another automation system has to send |
| [docs/RASTAREWIND_EXPORT.md](docs/RASTAREWIND_EXPORT.md) | the interface contract with RASTATIME |
| [docs/RASTAREWIND_EXPORT_PICTURES.md](docs/RASTAREWIND_EXPORT_PICTURES.md) | addition to the contract: pictures of shows and tracks |
| [docs/RASTAREWIND_EXPORT_STATS.md](docs/RASTAREWIND_EXPORT_STATS.md) | addition to the contract: the listening figures RASTATIME may fetch |
| [docs/RASTAREWIND_EXPORT_UPCOMING.md](docs/RASTAREWIND_EXPORT_UPCOMING.md) | proposed addition to the contract: what is planned for the days ahead |
| [docs/RASTAREWIND_EXPORT_SHOW_TYPE.md](docs/RASTAREWIND_EXPORT_SHOW_TYPE.md) | proposed addition to the contract: the type of a show |
| [config/rastarewind.example.toml](config/rastarewind.example.toml) | every setting, with its explanation |
| [CHANGELOG.md](CHANGELOG.md) | what changed |

## Development

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install "pytest>=8,<9" "cryptography>=42"
.venv\Scripts\python.exe -m pytest            # the suite, about 900 tests
.venv\Scripts\python.exe -m pytest -m slow    # full-hour recordings, takes minutes
```

Tests that need ffmpeg are skipped when it is not found.

The script of the player runs in a browser, so its self-test does too:

```powershell
.venv\Scripts\python.exe -m rastarewind.devserver --dir .
```

and open `http://127.0.0.1:8137/tests/web/selftest.html`. The result is in
the page and in its title.

```
rastarewind/     the application (Python package)
rastarewind/web/ the player: page, script, style sheet
tests/           pytest suite
tests/web/       self-test of the player's script, for a browser
config/          example configuration, template for the looks of a station
docs/            operation, architecture notes, the interface to RASTATIME
```

Code, comments and documentation are in English.

## Security

A security problem is reported in private, not as an issue:
[SECURITY.md](SECURITY.md) says how.

## Author

RASTAREWIND is developed and maintained by
[vibesbuilder](https://github.com/vibesbuilder).

## Licence

Copyright (C) 2026 vibesbuilder.

RASTAREWIND is free software under the GNU Affero General Public License,
version 3 (AGPL-3.0) - see [LICENSE](LICENSE). It comes without any
warranty. Whoever runs a changed version for listeners has to offer them
the source of that version (section 13 of the licence).
