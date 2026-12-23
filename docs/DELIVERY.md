# Delivering without RASTATIME

RASTAREWIND is built as the companion of RASTATIME, but its receiver reads
files and nothing else: it does not know who wrote them. Any automation
system that records the programme around the clock and knows its schedule
can deliver - with a small sender of its own, written at the station.

The interface is the contract,
[RASTAREWIND_EXPORT.md](RASTAREWIND_EXPORT.md). This page is the short way
through it for a sender that is not RASTATIME: what has to arrive at least,
in which order, and what may be left out. Where this page and the contract
differ, the contract counts.

What has been tried: deliveries of RASTATIME, the generator of test
recordings in this repository (`rastarewind.testdata`), and a delivery
written by hand from this page - audio pieces, their meta files and a data
extract, nothing else. No other automation system has delivered so far.

---

## 1. What the sender has to have

- **A recording of the programme around the clock, as MP3, in pieces on
  the clock.** A piece is 60, 30, 15 or 10 minutes long and begins on the
  clock: with 15 minutes at `14:00`, `14:15`, `14:30`, `14:45`. Every piece
  is a file of its own. RASTAREWIND cuts the episodes out of these files
  without encoding them anew, so what is online is what was recorded.
  Other formats are taken and kept, and not published. Tried is MP3 at a
  constant bit rate, 128 and 192 kbit/s, 44.1 kHz.
- **The moments each file was opened and closed by the recorder,** to the
  second or better. A file is placed in time by these two and by the audio
  counted in it. The three should agree within five seconds; where a file
  holds more audio than time lies between the two, its end counts and the
  beginning is counted back from it.
- **The schedule as data:** the shows, each with a whole number that stays
  the same for good and a name; the episodes - one airing of a show -,
  each with a number of its own that stays, the number of its show, its
  start and its end.
- **A clock that is right,** and the UTC offset of the station at every
  time it writes: `2026-12-06T14:00:00.000+01:00`.
- **A way into the inbox.** By SFTP with a key, into the account the
  operation guide sets up ([OPERATION.md](OPERATION.md), section 4) - or,
  where the sender runs on the same machine, straight into the folder. Both
  ways a file is written under the name `<name>.part` and renamed when it
  is complete. The receiver leaves `.part` files alone.

## 2. The least that has to arrive

```
<inbox>/
  rastatime-export.json
  2026-12-06/
    2026-12-06 14-00.mp3
    2026-12-06 14-00.mp3.meta.json
    2026-12-06 15-00.mp3
    2026-12-06 15-00.mp3.meta.json
```

Three kinds of files: the audio pieces, a meta file for each, and one data
extract. The names are part of the interface - the data extract is called
`rastatime-export.json` whoever writes it.

### 2.1 An audio piece

- In the folder of its day, `<YYYY-MM-DD>`, the calendar day of the
  station.
- Called after the beginning of its piece on the wall clock of the
  station: `<YYYY-MM-DD HH-MM>.mp3`, with a space in the name. `HH-MM` is a
  beginning, never a length.
- A recorder that started again within a piece writes a second file,
  `<YYYY-MM-DD HH-MM>.2.mp3` (up to `.9`). A file is never continued after
  it has been delivered.
- A piece that was not recorded has no file. The player shows the hole.

### 2.2 Its meta file

`<name of the audio file>.meta.json`, one for every audio file, uploaded
**after** it. Without its meta file an audio file is not taken; after 24
hours it is set aside.

```json
{
  "schema_version": 1,
  "file": "2026-12-06 14-00.mp3",
  "size": 57600670,
  "sha256": "3f5a...e9c1",
  "created": "2026-12-06T14:00:00.142+01:00",
  "modified": "2026-12-06T15:00:00.020+01:00",
  "segment_start": "2026-12-06T14:00:00.000+01:00",
  "segment_minutes": 60
}
```

| Key | What the receiver does with it |
|---|---|
| `schema_version` | has to be 1 |
| `file` | has to be the name of the audio file |
| `size`, `sha256` | checked against the file; one that differs is set aside and reported |
| `created` | the audio begins here: the moment the recorder opened the file |
| `modified` | the audio ends here: the moment the recorder closed it |
| `segment_minutes` | the length of the piece: 60, 30, 15 or 10. Left out, it is an hour |
| `segment_start` | the beginning of the piece, as the name says it. Not read today; the contract asks for it |

`created` has to lie inside the piece the name stands for. A file that was
copied before it was delivered has lost these two times: take them from
the recorder, not from the copy.

### 2.3 The data extract

One JSON object at the top of the inbox, replaced as a whole - `.part`,
then renamed over the one before.

```json
{
  "schema_version": 1,
  "generated": "2026-12-06T16:02:10.000+01:00",
  "delivered_until": "2026-12-06T16:00:00.000+01:00",
  "window": {
    "start": "2026-11-29T00:00:00.000+01:00",
    "end": "2026-12-06T16:02:10.000+01:00"
  },
  "station": {"name": "Example Radio", "timezone": "Europe/Berlin"},
  "shows": [
    {"id": 12, "name": "Morning Show"}
  ],
  "episodes": [
    {
      "id": 4711,
      "show_id": 12,
      "starts": "2026-12-06T14:00:00.000+01:00",
      "ends": "2026-12-06T16:00:00.000+01:00"
    }
  ]
}
```

- **`generated`**: the moment it was written. One that lies more than ten
  minutes ahead of the clock of the server is refused, and one that is
  older than the extract in use is left out.
- **`window`**: what the extract speaks for - from midnight a number of
  days back until now. Choose the number at least as large as
  `publish_days` in `rastarewind.toml`.
- **`episodes`**: **every** episode that overlaps the window, in every
  extract - not only the new ones. An episode inside the window that an
  extract does not list has been removed at the station: it is taken
  offline. One whose start or end has changed is cut again.
- **`shows`**: the show of every listed episode. An episode whose show is
  missing makes the whole extract a wrong one. A show without a name is
  left out, and its episodes with it. Optional for a show: `description`,
  `genre`, `url` (text), `background_color` (six hex digits; the colour of
  the show in the player), `image` (section 3) and `type` - what kind of
  show it is, as `{"code": "repeat", "name": "Repeat"}`: a station can
  keep the shows of a type out of the list of the shows the player has
  ([RASTAREWIND_EXPORT_SHOW_TYPE.md](RASTAREWIND_EXPORT_SHOW_TYPE.md)).
- **The numbers** of shows and episodes are whole numbers and stay with
  what they stand for: a new number is a new episode. Keep them below
  9 007 199 254 740 992 - the player reads them in a browser. A system that
  has no numbers of its own keeps a table of those it gave.
- **`delivered_until`**: "every recording that ended before this moment is
  in the inbox, with its meta file". Never later than `generated`. It is
  optional in the contract and the simplest way for a sender without cue
  files to say what is complete. Without it the receiver takes a piece as
  complete only once audio of a later piece has arrived - the end of an
  episode then waits for the piece after it.
- **`station`**: `name` stands in the title of the player and on the lock
  screen of a phone; `timezone` is the IANA name of the zone.
- An extract that is not what is written here is refused as a whole and
  changes nothing; the one before stays in use.

Write it after the pieces it speaks for, and at least once an hour also
when nothing was delivered: the receiver takes the calendar day of the
station from it.

### 2.4 The order

For every finished piece, oldest first:

1. the audio file or files (`.part`, renamed),
2. the meta file of each,
3. the data extract, with `delivered_until` moved on.

- Only a finished piece is delivered: the recorder has closed the file.
- Every file once. The same file a second time does no harm; the same name
  with other content replaces what was there, and the episodes it belongs
  to are cut again.
- A piece that comes late - after an outage, say - is taken as long as the
  recordings of its day are still kept (`raw_retention_days`).
- **The sender never deletes or renames what it has delivered.** The
  receiver empties the inbox itself, with every run.

## 3. What may be left out

| | What it is | Without it |
|---|---|---|
| Cue files, `<piece>.cues.json` | what began and ended within a piece (contract, section 8) | `delivered_until` says what is complete |
| `history` in the extract | what was played, entry by entry | nothing is missing: of it only the covers are kept today |
| Pictures, `images/<sha256>.<jpg\|png\|webp>` | a picture per show and a logo of the station, named in the extract as `image` (contract, section 13) | a show has no picture; the logo can be set in `rastarewind.toml` instead (`station_logo`), and stands where a show has none |
| `upcoming` in the extract | the episodes that are planned for the days ahead ([RASTAREWIND_EXPORT_UPCOMING.md](RASTAREWIND_EXPORT_UPCOMING.md)) | the player has no programme of the days ahead, and lists no dates for the favourite shows of a listener |
| `outbox/stats.json` | the listening figures, written by RASTAREWIND for the sender to fetch (contract, section 14) | `studio_file = false` in `[stats]` switches the file off |

## 4. A sender in a few lines

The two steps that carry the rules of section 2, as Python with nothing
but its standard library. Over SFTP they are the same two steps: `put` to
the `.part` name, then `rename`.

```python
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path


def put(folder: Path, name: str, content: bytes) -> None:
    """As a part first, then under its name: the receiver ignores *.part."""
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (name + ".part")
    part.write_bytes(content)
    os.replace(part, folder / name)


def deliver(inbox: Path, audio: Path, opened: datetime, closed: datetime, minutes: int = 60) -> None:
    """One finished piece: the audio, then its meta file.  Both times carry the UTC offset."""
    start = opened.replace(minute=opened.minute - opened.minute % minutes, second=0, microsecond=0)
    name = start.strftime("%Y-%m-%d %H-%M") + ".mp3"
    content = audio.read_bytes()
    meta = {
        "schema_version": 1,
        "file": name,
        "size": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "created": opened.isoformat(timespec="milliseconds"),
        "modified": closed.isoformat(timespec="milliseconds"),
        "segment_start": start.isoformat(timespec="milliseconds"),
        "segment_minutes": minutes,
    }
    day = inbox / start.strftime("%Y-%m-%d")
    put(day, name, content)
    put(day, name + ".meta.json", json.dumps(meta).encode())
```

The data extract goes the same way: `put(inbox, "rastatime-export.json",
json.dumps(extract).encode())`, after the pieces it speaks for.

## 5. Trying it

Without a studio and without a web server, on any machine with Python and
ffmpeg:

1. Copy `config\rastarewind.example.toml` to `config\rastarewind.toml`, set
   `data_dir` to a folder for the trial and `enabled = true`.
2. Make the folder `inbox\` below it and let the sender deliver into it: a
   few pieces of the last hours and a data extract with an episode that
   lies in them.
3. Run once, and look at what it says:

   ```powershell
   python -m rastarewind run
   python -m rastarewind status
   python -m rastarewind.devserver
   ```

A run says what it took (`inbox: 2 recording(s) ... taken`), what it
published (`episode 4711 published: 1200 s, 2 piece(s), 0 s missing`) and
what it refused, with the reason; a refused file lies in `rejected\` below
the data folder. `status` shows up to which moment the recordings count as
complete, the extract in use and every episode with its state. The last
line serves the player of the trial at `http://127.0.0.1:8137/`, to this
machine only.

For a look at a delivery that is right, file by file, let the generator
write one and do not run afterwards:

```powershell
python -m rastarewind.testdata --inbox C:\rastarewind-demo\inbox --hours 2 --pictures
```

With `--days-ahead 30` its extract also says what is planned for the next
30 days.

## 6. When something does not arrive

| What the run says | What it means |
|---|---|
| `... refused: its meta file never came` | an audio file lay in the inbox for 24 hours without its meta file |
| `... refused: meta file names another file` | `file` in the meta file is not the name of the audio file |
| `... refused: ... bytes, the meta file says ...` / `checksum differs from the meta file` | the upload was cut short, or the meta file was written from another file |
| `... refused: meta file created: time without UTC offset` | a time without `+01:00` at its end |
| `rastatime-export.json refused: episode 4711: show 12 is not among the shows` | every episode needs its show in the same extract |
| `rastatime-export.json refused: generated lies in the future ...` | the clock of the sender is ahead |
| `... format aac is not published` | the file was taken; only MP3 is cut |
| `... name, length of the piece and creation time do not go together` | `created` lies outside the piece of the name: the file is taken, but its name tells nothing about what is complete |
| `... file(s) in the inbox are not part of the export; left alone` | a name the contract does not know |
| nothing is published although audio has arrived | no extract lists an episode at that time, or nothing says the piece is complete (section 2.3, `delivered_until`) |

Whoever is told when a file is refused, and when recordings stop
arriving, is set in `[notify]` of `rastarewind.toml`.
