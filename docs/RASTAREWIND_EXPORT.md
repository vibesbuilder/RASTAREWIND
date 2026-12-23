# RASTAREWIND export - interface contract

**Contract version 1 (2026-12-06), confirmed for both sides on
2026-12-12 (section 12) as far as this copy went on that day; pictures (d), listening figures (e) and pieces (g) are not ticked
yet.**  Revision 2026-12-17 g (proposed by
RASTATIME, **to be confirmed by the RASTAREWIND side before the studio
uses it**): the 24/7 recording can be split into pieces of 30, 15 or 10
minutes instead of hours, named after their start `<YYYY-MM-DD HH-MM>`;
the export delivers each piece about two minutes after it ends, the meta
file names the piece (`segment_start`, `segment_minutes`) and
`delivered_until` follows the pieces (sections 4-8, 10-12).  With the
default of 60 minutes nothing changes: the names stay `<HH>-00`, the new
keys say 60.  Revision 2026-12-11 f (requested by the
RASTAREWIND side, taken over by RASTATIME): the extract carries
`delivered_until`, the instant before which every recording is on the
server in full, so an hour without a cue file need not wait for the next
hour (sections 5 and 7; additions to sections 1 and 12).  Revision
2026-12-10 e (proposed by the
RASTAREWIND side, taken over by RASTATIME): the sums of who listened go
the other way - RASTAREWIND leaves them in `outbox/stats.json`, the
export fetches the file with `get` (section 14; additions to sections
1, 3, 4, 10, 11, 12).  Revision 2026-12-10 d (proposed by the
RASTAREWIND side, taken over by RASTATIME): pictures of shows, the
station logo and the covers of tracks in a folder `images/`, named by
their checksum, and three optional `image` keys in the extract
(section 13; additions to sections 1, 4, 7, 10, 11, 12).  Draft
revision 2026-12-09 c: the 24/7
recording runs at MP3 192 kbps since 2026-12-06 (section 4), volume
figures for it and the extract size measured with a full 7-day window
(section 10).  Revision 2026-12-06 b: the window length is a studio
setting (default 7 days, section 2); hours without a cue file
(section 5); the sender is built (RASTATIME 23.151).

> Copy kept in the RASTAREWIND repository, taken from the document of
> RASTATIME at revision g (2026-12-17).  It differs from the document
> there in the confirmation (the line above and section 12) and otherwise
> in wording only: the description of RASTAREWIND in the first paragraph,
> the name of the settings section in RASTATIME (sections 2, 11 and 14),
> and the name of an external platform in section 9, which is replaced by
> a neutral description.  Sections 13 and 14 are RASTATIME's wording of
> what this side proposed in
> [RASTAREWIND_EXPORT_PICTURES.md](RASTAREWIND_EXPORT_PICTURES.md) and
> [RASTAREWIND_EXPORT_STATS.md](RASTAREWIND_EXPORT_STATS.md).  The
> receiver of RASTAREWIND reads the pieces of revision g since
> 2026-12-18.  Two further additions proposed by this side are not part
> of this copy: what is planned for the days ahead, in
> [RASTAREWIND_EXPORT_UPCOMING.md](RASTAREWIND_EXPORT_UPCOMING.md), and
> the type of a show, in
> [RASTAREWIND_EXPORT_SHOW_TYPE.md](RASTAREWIND_EXPORT_SHOW_TYPE.md).

RASTATIME (the studio) pushes the 24/7 recording and a data extract by
SFTP into an inbox on the VPS of RASTAREWIND, a listen-again player
("7 days back").  This document is the fixed interface between the two
projects, which are built by different people: everything the receiver
may rely on is written here, everything not written here may change.

Terms: **MUST** / **MUST NOT** are binding, **SHOULD** is a strong
recommendation, **MAY** is optional.

---

## 1. Responsibilities in one table

| | RASTATIME (sender) | RASTAREWIND (receiver) |
|---|---|---|
| Transport | connects by SFTP with its key, checks the pinned host key | runs the SFTP account (section 3) |
| Audio + cue files | uploads every finished hour of the window once (sections 4-6) | ignores `.part`, reads the meta file, tolerates a repeated delivery |
| Data extract | replaces `rastatime-export.json` after the hours it speaks for, with `delivered_until` (section 7) | reads it, ignores unknown keys; may take an hour as complete once it ended by `delivered_until` (section 5) |
| Pictures | uploads the pictures the extract names into `images/`, before the extract, each once (section 13) | checks name against content, takes real pictures only, deletes what no extract names any more |
| Listening figures | fetches `outbox/stats.json` when it wants to; never writes in `outbox/` (section 14) | writes the file while it counts: sums and the ids RASTATIME gave, nothing of a device |
| Deleting | **never deletes or renames anything it did not just upload** | deletes what falls out of its window and stale `.part` files |
| Window | uploads today + the N full days before (setting, default 7) | keeps at least that much (`window.start` of the extract) |

---

## 2. The window ("N days back")

The window is **the current day plus the N full days before it**, in the
station time zone.  N is set in RASTATIME (Settings -> Local Machine,
the export section, "Window (days)", 1 to 60, **default 7**).  With N = 7,
on a Sunday the listener can still play the whole Sunday of the previous
week, from 00:00.

```
window start = 00:00 local time, N days before today
window end   = now (only finished hours are uploaded, section 5)
```

Example, N = 7, station time zone Europe/Berlin, now = Sunday 2026-12-06
18:20: the window starts on Sunday 2026-11-29 00:00 +01:00.  The hour
`2026-12-06 17-00` is uploaded after 18:01:30, `18-00` after 19:01:30.
With pieces of 15 minutes (revision g) `17-45` is uploaded after
18:01:30, `18-00` after 18:16:30.
With N = 30 the same window starts on Friday 2026-11-06 00:00 +01:00.

RASTATIME uploads nothing older than the window start.  The receiver
SHOULD delete what is older than its own window; RASTATIME never
deletes remotely.  The current window is always in the extract
(`window.start`, section 7), so the receiver can follow a change of N
without a separate message:

- **N raised**: on its next run RASTATIME uploads the older hours it
  still has (oldest first, like a backfill); hours the studio has
  already pruned are not sent.
- **N lowered**: RASTATIME stops uploading hours before the new start;
  the receiver MAY keep or delete them.

A change of N is agreed with the RASTAREWIND side beforehand (storage,
section 10).

---

## 3. Transport: SFTP

- Protocol SFTP (SSH 2) on the port the VPS names; authentication **by
  key only** (Ed25519).  The key pair is created on the studio machine;
  only the public half leaves it.  RASTATIME never asks for, stores or
  sends a password.
- RASTATIME pins the VPS host key (the fingerprint is handed over out
  of band, section 12) and refuses to connect when it does not match.
- The account **MUST** see only the inbox (chroot); RASTATIME addresses
  every path relative to it.
- Operations RASTATIME uses: `mkdir` (day folders; an existing folder is
  fine), `put` (to a `.part` name, overwriting its own leftover `.part`),
  `rename`, `get` of the one file `outbox/stats.json` (section 14), plus
  the `realpath` / `stat` queries the OpenSSH client makes
  along the way.  It never uses `rm` / `rmdir`.  The VPS MAY enforce
  that (OpenSSH: `ForceCommand internal-sftp -P remove,rmdir`).
- The inbox folder itself **MUST** exist; RASTATIME creates only the day
  folders inside it.
- The server **MUST** support the OpenSSH extension
  `posix-rename@openssh.com` (OpenSSH's `internal-sftp` / `sftp-server`
  do), so that a rename replaces an existing file in one step.  The data
  extract (section 7) is replaced that way.
- The VPS **SHOULD NOT** rely on file times or owners on its side: SFTP
  uploads do not carry the original times.  The meta file (section 6)
  is the source of the times.

---

## 4. Folder layout in the inbox

Exactly the layout of the studio's 24/7 folder, one folder per local
calendar day, plus the extract at the top:

```
<inbox>/
  rastatime-export.json
  images/
    9f2c41d0...ab41.jpg
  outbox/
    stats.json
  2026-12-06/
    2026-12-06 14-00.mp3
    2026-12-06 14-00.mp3.meta.json
    2026-12-06 14-00.cues.json
    2026-12-06 15-00.mp3
    2026-12-06 15-00.mp3.meta.json
    2026-12-06 15-00.cues.json
    ...
```

| File | Name | Content |
|---|---|---|
| Audio part | `<YYYY-MM-DD HH-MM>.<ext>`, further parts `<YYYY-MM-DD HH-MM>.2.<ext>`, `.3` ... | the recording, unchanged byte for byte |
| Meta file | `<audio file name>.meta.json` | times, size and checksum of that audio part, and its piece (section 6) |
| Cue file | `<YYYY-MM-DD HH-MM>.cues.json`, in the repeated autumn hour also `<YYYY-MM-DD HH-MM>.2.cues.json` | what played when (section 8); only for a piece in which something started or ended |
| Data extract | `rastatime-export.json` | station, shows, episodes, history (section 7) |
| Picture | `images/<sha256>.<jpg\|png\|webp>` | a picture of a show, the station logo or the cover of a track (section 13) |
| Listening figures | `outbox/stats.json` | written by RASTAREWIND, fetched by RASTATIME (section 14) |

- The date and hour in folder and file names are the **station's local
  wall clock** (the studio machine runs in the station time zone).  File
  names contain a space.
- **Pieces (revision g).**  The studio sets the length of a piece: 60
  minutes (default - one piece per clock hour, names `<HH>-00` as
  before), 30, 15 or 10 minutes.  A piece starts on the clock (with 15
  minutes at `14-00`, `14-15`, `14-30`, `14-45`) and is named after its
  start; `HH-MM` is the start, not a duration.  A change of the length
  takes effect at a full hour (all four lengths divide the hour), so
  every piece has its full length - pieces before the change keep the
  old one.  The meta file of every audio part says the start and the
  length of its piece (section 6); the receiver SHOULD take the length
  from there, not assume 60 minutes.  Consecutive pieces join without a
  gap, like consecutive hours before.  Below, "hour" means such a
  piece wherever it is about files.
- `<ext>` is the 24/7 recording format set in the studio: `mp3`
  (current setting, 192 kbps since 2026-12-06; 128 kbps before),
  `aac` (raw ADTS stream), `ogg` (Vorbis) or `opus`.  The format may
  change; the extension always tells.  A change of format or bitrate
  takes effect at the next track boundary (the studio restarts its
  recorder for it), so the hour in which it happens has two parts that
  differ (2026-12-06 22-00: part 1 128 kbps, part `.2` 192 kbps).
- A second part `.2` exists when the recorder restarted within the hour
  (the recorder never truncates an existing file) and in the repeated
  hour of the autumn clock change.  A normal hour has one part.
- In the spring clock change the hour 02 does not exist; there are no
  files for it.
- The first hour after the recorder started (e.g. after a restart of the
  playout) begins later than the top of the hour; the cue file says by
  how much (`audio_start_offset`).
- Hours may be missing altogether (recorder off, machine down).  The
  receiver MUST cope with gaps.

---

## 5. When and how a file arrives

**An hour is uploaded only after it is finished**: at the earliest 90 s
after the end of the hour (local wall clock, from the file name and the
length of the piece - revision g: the end of a 15-minute piece
`14-15` is 14:30), and
only when the recorder has closed the file and its last write is at
least 15 s old.  The export runs every minute, so an hour usually
arrives within about 2-3 minutes after its end, plus the transfer time.
All files of one hour are sent in one SFTP session.
After an outage (line down, VPS down, studio machine off) RASTATIME
catches up in chronological order; what has meanwhile fallen out of the
window is skipped.

Every file - audio, meta, cue and the extract - is uploaded as
**`<name>.part`** and renamed to `<name>` when it is complete:

1. `put` to `<name>.part` (an own leftover `.part` of an interrupted run
   is overwritten),
2. `rename` `<name>.part` -> `<name>`.

The receiver **MUST ignore every name ending in `.part`** and SHOULD
delete `.part` files older than 24 hours (RASTATIME never deletes).

**Order within an hour** (oldest hour first):

1. each audio part (`.part`, rename),
2. the meta file of each audio part,
3. the cue file(s) of the hour, last.

So: an audio file is complete and usable as soon as its **meta file**
exists.  A receiver that wants all parts and the marks of an hour waits
for its **cue file**.

**An hour can come without a cue file**: the studio writes one only when
something started or ended in that hour, so an hour in which one show or
stream ran through from start to end has none (the extract still covers
it); the same happens if the studio's cue writer failed or the cue file
is unreadable.  A receiver SHOULD treat an hour as complete once its
meta files exist and either **its end is at or before `delivered_until`
of an extract** (revision f, section 7) or the next hour's files have
arrived.  The extract goes in the same run right after the hours it
delivered, so an hour without a cue file is complete within minutes,
not an hour later.

**Each hour is delivered once.**  RASTATIME keeps a ledger of what it
delivered and writes it only after the whole session of an hour
succeeded.  A file can therefore arrive a second time - with the same
name and, for audio, the same checksum - after a session broke off in
the middle of an hour (the hour is sent again as a whole on the next
run) or after a loss of the ledger (e.g. a database restore or a new
target, section 11); the rename then replaces the identical file.  The
receiver MUST treat a repeated delivery as harmless.  Delivered audio
and cue files never change afterwards (the studio's cue file is final
when its hour is over).

---

## 6. Meta file (mandatory, one per audio part)

`<audio file name>.meta.json`, UTF-8 JSON object:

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

| Key | Type | Meaning |
|---|---|---|
| `schema_version` | integer | 1 for this contract |
| `file` | string | name of the audio part (without folder) |
| `size` | integer | bytes; equals the uploaded file |
| `sha256` | string | SHA-256 of the audio part, 64 lowercase hex characters |
| `created` | string | creation time of the file on the studio machine = the moment the recorder opened it (start of the audio) |
| `modified` | string | last write = the moment the recorder closed it (end of the audio) |
| `segment_start` | string | revision g: start of the piece the part belongs to (from the file name; the repeated autumn hour is read from its earlier instant, like `delivered_until`) |
| `segment_minutes` | integer | revision g: length of that piece, 60, 30, 15 or 10; the piece ends at `segment_start` + this |

Times are RFC 3339 with milliseconds and the station's UTC offset at
that instant (`+01:00` in winter, `+02:00` in summer for central
Europe), so they are unambiguous across the clock changes.  The receiver
SHOULD check `size` (and MAY check `sha256`) before it publishes the
hour.

---

## 7. Data extract `rastatime-export.json`

One UTF-8 JSON object at the top of the inbox, **replaced as a whole**
(`.part` + rename over the old file): after every export run that
delivered at least one hour, and at least once an hour.  It covers the
window of section 2; `window.start` is the current window start, i.e.
it moves when the studio changes N.

```json
{
  "schema_version": 1,
  "generated": "2026-12-06T18:05:12.000+01:00",
  "delivered_until": "2026-12-06T18:00:00.000+01:00",
  "window": {
    "start": "2026-11-29T00:00:00.000+01:00",
    "end": "2026-12-06T18:05:12.000+01:00"
  },
  "station": {
    "name": "Example Radio",
    "timezone": "Europe/Berlin",
    "image": "5b1e09c7...77aa.png"
  },
  "shows": [
    {
      "id": 12,
      "name": "Morning Show",
      "description": "News, music and guests.",
      "genre": "Talk",
      "url": "https://example.org/morning",
      "color": "ffffff",
      "background_color": "3366cc",
      "image": "9f2c41d0...ab41.jpg"
    }
  ],
  "episodes": [
    {
      "id": 4711,
      "show_id": 12,
      "starts": "2026-12-06T08:00:00.000+01:00",
      "ends": "2026-12-06T10:00:00.000+01:00",
      "description": "With a guest from the city council."
    }
  ],
  "history": [
    {
      "id": 98765,
      "starts": "2026-12-06T08:03:12.500+01:00",
      "ends": "2026-12-06T08:06:40.100+01:00",
      "episode_id": 4711,
      "title": "Example Title",
      "artist": "Example Artist",
      "album": "Example Album",
      "composer": "Example Composer",
      "track_type": "music",
      "source": "library",
      "image": "0d77e8a3...53e0.jpg"
    }
  ]
}
```

**`delivered_until`** (revision f; left out while the window has no
hour): RFC 3339 like `generated`, never later than it (a later value
MUST be ignored).  **Every recording of the window that ended before
this instant is on the server in full**: each audio part renamed, its
meta file there, and the cue file(s) if the hour has any.  It is the
start of the earliest hour of the window that is not completely
delivered - the hour still running, an hour held back because a file is
not settled yet, or an hour not sent yet - and otherwise the end of the
latest delivered hour.  An hour without any file (recorder off) is no
gap.  Hour boundaries come from the file names in the station's zone
and, since revision g, the length of each piece (a piece ends at
`segment_start` + `segment_minutes`, section 6);
the repeated autumn hour, whose two passes share one stamp, is read
from its earlier instant, so the value is never too late.  The extract
is uploaded after the files of the hours it speaks for, in the same
run; a run that fails on an hour sends no extract.

**`station`**: `name` = station name as set in RASTATIME;
`timezone` = IANA time zone of the station (also the zone of the file
names); `image` = the station logo or null (section 13).

**`shows`**: the shows of the episodes in the extract.

| Key | Type | Meaning |
|---|---|---|
| `id` | integer | stable show id |
| `name` | string | show name (the same name the cue file uses) |
| `description`, `genre`, `url` | string or null | as published by the station |
| `color`, `background_color` | string or null | calendar colours, hex without `#` |
| `image` | string or null | the picture of the show in `images/` (section 13) |

**`episodes`**: every episode (one airing of a show) that overlaps the
window, ordered by `starts`.  Deleted episodes are not listed.

| Key | Type | Meaning |
|---|---|---|
| `id` | integer | stable episode id |
| `show_id` | integer | -> `shows[].id` |
| `starts`, `ends` | string | scheduled start / end (RFC 3339 as in section 6) |
| `description` | string or null | text of this episode |

**`history`**: what was played (the broadcast log) within the window,
ordered by `starts`.  It lists files and streams of the schedule; a live
DJ or a line input without a log entry does not appear here (the cue
file has the line-in and webstream marks).  Entries can be corrected in
RASTATIME after the fact; the next extract carries the correction.

| Key | Type | Meaning |
|---|---|---|
| `id` | integer | id of the log entry; stable while the entry exists |
| `starts`, `ends` | string | as in section 6; `ends` may be null for an entry without an end |
| `episode_id` | integer or null | -> `episodes[].id`; null outside an episode |
| `title`, `artist`, `album`, `composer` | string or null | credit information; for a stream entry `title` is the name of the stream |
| `track_type` | string or null | short code of the track type as defined by the station (e.g. `music`, `jngl`, `news`, `ads`, `teasr`); null for streams and untyped files |
| `source` | string | `library` = a file of the media library, `external` = webstream / line input |
| `image` | string or null | the cover of the file in `images/`; only for `source` = `library` (section 13) |

**Never in the extract** (data protection, §23.90 of the RASTATIME
architecture): persons (hosts, DJs, users, logins, e-mail addresses),
server paths, file ids, owners, comments, stream URLs, internal
settings.  The track and show fields are a subset of what the station's
public widgets already show.

---

## 8. Cue file `.cues.json`

The studio's cue sidecar of the hour (written by the playout while the
hour runs), with one change on export: **only the keys listed here are
sent** - in particular the `uri` of a webstream mark (a stream address
may carry an access token) and the `name` of a line-in mark (an internal
label) are removed.

```json
{
  "version": 1,
  "recording": "2026-12-06 14-00.mp3",
  "hour_start": "2026-12-06T14:00:00",
  "hour_start_utc": "2026-12-06T13:00:00+00:00",
  "utc_offset": "+01:00",
  "audio_start": "2026-12-06T14:00:00",
  "audio_start_offset": 0.0,
  "parts": [
    {"file": "2026-12-06 14-00.mp3", "start": "2026-12-06T14:00:00", "offset": 0.0}
  ],
  "marks": [
    {"t": 0.0, "kind": "show", "event": "start", "name": "Morning Show"},
    {"t": 0.0, "kind": "track", "event": "start", "show": "Morning Show", "item": 36852,
     "title": "Example Title", "artist": "Example Artist"},
    {"t": 208.4, "kind": "track", "event": "end", "item": 36852},
    {"t": 1800.0, "kind": "webstream", "event": "start", "show": "Morning Show", "item": 36855}
  ]
}
```

| Key | Meaning |
|---|---|
| `version` | cue format version (1) |
| `recording` | first audio part of the hour |
| `hour_start` | top of the hour, local wall clock without offset - with pieces shorter than 60 minutes the start of the piece (the key keeps its name) |
| `segment_minutes` | revision g: length of the piece in minutes (60, 30, 15, 10); missing in cue files written before 2026-12-17 (= 60) |
| `hour_start_utc`, `utc_offset` | the same instant in UTC and the offset - tells the two passes of the repeated autumn hour apart |
| `audio_start`, `audio_start_offset` | when the first part really begins (local), and seconds after `hour_start` |
| `parts[]` | every audio part of this hour: `file`, `start` (local), `offset` (s after `hour_start`) |
| `marks[].t` | seconds after `hour_start` |
| `marks[].kind` | `show`, `track`, `webstream`, `linein` (further kinds may come - ignore unknown ones) |
| `marks[].event` | `start` or `end` |
| `marks[].name` | show name (only for `kind = show`) |
| `marks[].show` | show the item belongs to |
| `marks[].item` | schedule row id - pairs an `end` with its `start` |
| `marks[].title`, `artist` | credit information of a track |

To play a mark at `t`: take the last part whose `offset <= t` and seek
to `t - offset` in it.  A track spanning the top of the hour - or the
boundary of a piece - has its `start` in the previous piece's cue file
and its `end` in this one; an `end` without a `start` means "continued
from the previous piece".

---

## 9. Versions and changes

- `schema_version` (meta, extract) and `version` (cue file) are integers.
- **Additive changes** (a new key, a new `kind`, a new array) do not
  change the version.  The receiver **MUST ignore unknown keys and
  values**.
- An **incompatible change** (a key removed or its meaning changed, a
  new layout) raises the version and is agreed in a new version of this
  document before it is deployed.
- Revision g keeps the version: its keys are additive and the length of
  60 minutes keeps the layout.  Shorter pieces change the names a
  receiver sees, so the studio switches to them only after the
  RASTAREWIND side has confirmed revision g (section 12).
- Planned additive extension: `segments` in the extract (chapters of an
  episode: start / end, music or spoken word, title, artist - the same
  sections that go to an external archive platform), once RASTATIME keeps them in sync with
  the broadcast log.

---

## 10. Volume

At the current setting (MP3 192 kbps): about 86 MB per hour, 2.1 GB per
day, plus a few KB per hour for meta and cue files.  Shorter pieces
(revision g) change the number of files, not the volume: per day 24
pieces at 60 minutes, 48 at 30, 96 at 15, 144 at 10 (each with its meta
file, and a cue file when something started or ended in it).  The extract is
replaced every hour, so only one copy is stored; it grows with N -
about 1 MB for a full 7-day window (measured 2026-12-09: 207 episodes,
2,824 history rows), so roughly 4 MB at 30 days and 8 MB at 60 days.

| Window N | Days stored | 128 kbps | 192 kbps (current) | 320 kbps |
|---|---|---|---|---|
| 7 (default) | 8 | about 11 GB | about 17 GB | about 28 GB |
| 30 | 31 | about 43 GB | about 64 GB | about 107 GB |
| 60 (maximum) | 61 | about 85 GB | about 127 GB | about 211 GB |

Hours recorded before 2026-12-06 22:35 are 128 kbps; at a 7-day window
they have all left the window by 2026-12-14.

Pictures (section 13), measured 2026-12-10 for a 7-day window: the
pictures of 88 shows are 32 files (shows share pictures) plus the
logo, 6.6 MB; the covers of the played library files are 902 files of
about 160 KB, 142 MB at the first delivery, then a few MB per day.  The
`image` keys make the extract about 13 % larger (1.18 MB instead of
1.05 MB).

Listening figures (section 14): one file of a few kB - 3.2 kB on
2026-12-10 with two counted days, about 50 kB for 30 days with a few
hundred plays - fetched at most once an hour.

The first start - and every raise of N - uploads the part of the window
still present at the studio (backfill, oldest first); RASTATIME can
limit the upload rate (setting "Upload limit", kbit/s).  The studio
keeps its own 24/7 files as long as its "Delete after (days)" setting
says; for a window of N days that setting must be N + 1 or more (or 0 =
keep), otherwise the oldest hours are gone before they could be sent
after an outage.

---

## 11. Studio side (for information)

- The export runs every minute in its own thread of the RASTATIME
  worker service, configured under Settings -> Local Machine (the export
  section) in the RASTATIME web interface (on/off, host, port, user, inbox,
  host key fingerprint, window N, upload limit); its status line shows the
  last delivery, the hours still waiting and the last error.
- The length of a piece is the setting "Split every" of the 24/7
  recording (revision g; 60 / 30 / 15 / 10 minutes, default 60).  A
  change takes effect at the first full hour at least ten minutes after
  it was saved; the studio keeps every change with its instant, so the
  copy, the export and the meta files know the length of each piece.
- A change of host, port, user or inbox counts as a new target: the
  studio starts its ledger afresh and sends the whole window again.
- If the studio deletes its own 24/7 originals after copying them to a
  network folder, it waits until the hour has been delivered here (or
  has left the window).
- Two switches decide about the pictures (section 13): "Send show
  pictures and the station logo" and "Send track covers", both off
  until the station sets them.
- A third switch, "Statistics" ("Fetch the listening figures"),
  decides whether the export fetches `outbox/stats.json` (section 14);
  off until the station sets it.
- The key pair is created on the studio machine from the settings page;
  the private key never leaves it and is never shown or logged.  The
  host key is checked with `ssh-keyscan` + the configured fingerprint and
  then pinned for `sftp` (`StrictHostKeyChecking=yes`).

---

## 12. To confirm before go-live

From the RASTAREWIND side to the studio (none of it is a secret, but
host, user and inbox should not be published):

1. SFTP host and port.
2. User name of the inbox account.
3. Inbox path as the account sees it (`/` when chrooted).
4. Fingerprint of the server's host key (SHA256, e.g. from
   `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`).
5. Whether the account is limited to the studio's public IP address.

From the studio to the RASTAREWIND side: the public key (one line,
`ssh-ed25519 AAAA... rastatime-export`).

For the pictures (section 13): the RASTAREWIND side reports when the
receiver in operation takes them; the station then decides which of
the two switches it sets.

For the listening figures (section 14; S11 of the proposal): the names
`outbox/` and `stats.json` are taken over; the export fetches with
`-get` at the end of the session of the extract, at most every 15
minutes (in practice once an hour); a `get` by hand with the studio
account from the studio machine worked on 2026-12-10; RASTATIME asks
for nothing more in the file for now.

Points both sides confirm:

- [x] Window length N (default 7) and the storage it needs (sections 2, 10).
- [x] Layout and names (section 4).
- [x] `.part` + rename, order, "usable when the meta file exists", hours
      without a cue file (section 5).
- [x] Meta file fields (section 6).
- [x] Extract fields and update rhythm (section 7).
- [x] Cue file sent with the reduced key set, without `uri` and
      line-in `name` (section 8).
- [x] `posix-rename@openssh.com` available on the VPS (section 3).
- [x] Deleting is done by the VPS only, including stale `.part` files.
- [ ] Pictures: names, formats, the 2 MB limit and the delivery rule
      (section 13).
- [ ] Listening figures: `outbox/stats.json`, its fields and the
      replace rule (section 14).
- [x] `delivered_until` in the extract and its rule for hours without a
      cue file (sections 5, 7; revision f).
- [ ] Revision g: pieces of 30 / 15 / 10 minutes named
      `<YYYY-MM-DD HH-MM>`, their length from `segment_minutes`, joined
      without a gap; `delivered_until` per piece (sections 4-8).  Until
      this is confirmed the studio keeps 60 minutes.

| | Name / date |
|---|---|
| RASTATIME (studio) | confirmed, 2026-12-12 |
| RASTAREWIND | confirmed, 2026-12-12 |

The three points without a tick were not in this copy on that day:
pictures (revision d), listening figures (revision e) and the pieces of
revision g.

---

## 13. Pictures (revision d)

The player shows the picture of a show - in its lists, beside the
controls, on the lock screen of a phone - and, at a later stage, the
cover of a track that was played.  RASTATIME keeps both; since
revision d the export sends them.

### 13.1 The folder `images/`

| File | Name | Content |
|---|---|---|
| Picture | `<sha256>.<ext>` - the SHA-256 of the file as 64 lowercase hex characters, and `jpg`, `png` or `webp` | the picture of a show, the cover of a track or the logo of the station |

- **The name is the checksum of the file.**  A picture needs no meta
  file; a picture used more than once (the cover of an album, a picture
  shared by several shows) exists once; a changed picture is a new
  file and an existing file never changes; the name tells nothing about
  the studio - no path, no file id, no title.
- **Formats:** JPEG, PNG or WebP; the extension tells what the content
  is (the studio reads it from the first bytes of the file, not from
  its old name).  A picture the studio keeps in another format (GIF,
  BMP, TIFF) is left out - it is not converted; SVG is never sent.  Of
  an animated picture the receiver uses the first frame.
- **Size:** a file **MUST NOT** be larger than 2 MB (2,097,152 bytes);
  a larger picture is left out.  Its longer side SHOULD be at most 1024
  pixels; the studio does not scale - a few show pictures are larger
  (up to about 1700 pixels, all below 2 MB), the receiver makes its own
  sizes.  For the cover of a track the studio sends the 512-pixel
  version it keeps (JPEG).
- **Shape:** none is asked for; the receiver cuts nothing off.
- **Embedded data** (camera, place, comments) is sent as the file has
  it; the receiver carries none of it over (13.5).
- The folder is made like a day folder (`-mkdir`, an existing one is
  fine), and every picture is uploaded like every file: as
  `<name>.part`, then renamed (section 5).

### 13.2 In the data extract

Three keys (section 7), `null` meaning "no picture": `station.image`
(the logo of the station), `shows[].image` (the picture the station set
for the show), `history[].image` (the cover of the file that was
played; only for `source` = `library`).  The value is the file name in
`images/`, without the folder.  A value that is not a name as in 13.1
is treated like `null`.  The keys are always there; with a switch off
(13.4) the keys it governs are `null`.

### 13.3 When a picture arrives

- The pictures are uploaded **before the extract that names them**, in
  sessions of their own right before the session that replaces the
  extract (at most 32 MB or 200 pictures per session).
- **A picture is sent when the extract names it and it is not known to
  be on the server.**  The studio remembers the names that are on the
  server *and* named by its last delivered extract (a file next to its
  key pair, per target); a name counts as on the server once the
  session that uploaded it succeeded.  So a picture that stays named is
  not sent again, and a picture that left the extract (a show that
  paused, a track that left the window) is sent again when it comes
  back.
- After a **broken picture session** its pictures are sent again with
  the next extract; the extract itself still goes out, so it can name
  a picture that has not arrived yet.  The receiver **MUST cope with a
  name whose file is not there** (not yet, or never): it shows no
  picture for it and looks again at its next run.  Pictures that are
  sent before an extract names them do no harm; the receiver keeps
  them at least until the next extract.
- A **new target** (section 11), a lost studio file or switching a
  switch off and on again sends every named picture again.  **A
  repeated delivery is harmless**: the same name is the same content,
  and the rename replaces the identical file.
- RASTATIME never deletes or replaces a picture remotely (section 1).
  RASTAREWIND keeps a picture as long as the extract in use names it
  and MAY delete it after that.
- A picture the studio cannot read, or that changed between being
  named and being sent, is left out of that round; a picture problem
  never holds up an hour or the extract.

### 13.4 What may go out is decided at the studio

The pictures of shows are the station's own.  Covers of releases are
the work of others; whether they may be shown on the web is a matter
of rights, and of the station.  RASTATIME therefore has two switches,
both off until the station sets them: **Send show pictures and the
station logo** (`shows[].image`, `station.image`) and **Send track
covers** (`history[].image`).  With a switch off, the keys it governs
are `null` and their pictures are not uploaded.

The addition is additive: `schema_version` stays 1.  A receiver
without it ignores the three keys and leaves `images/` alone.  The
station sets the switches **after the RASTAREWIND side has said that
its receiver in operation takes pictures** (section 12).

### 13.5 Receiver side (for information, from the proposal)

- A delivered picture is refused - moved aside and reported, the show
  or track then has no picture - when its name is not as in 13.1, when
  the SHA-256 of its content is not its name, when its content is not a
  picture of the format its extension tells, when it is larger than
  2 MB, or when a side is longer than 8192 pixels.
- RASTAREWIND makes its own files from a picture it has taken, in the
  sizes the player shows (at present at most 512 pixels on the longer
  side, JPEG, or PNG where the picture can be seen through).  Only
  these are public; nothing embedded in the delivered file is carried
  over.
- The player shows the pictures of shows.  The covers of tracks are
  taken and kept from the start and shown once the player shows what
  was played within an episode - a later stage.

---

## 14. Listening figures (revision e)

The first thing that goes the other way.  RASTAREWIND counts who
listened to what from the access log of its web server and leaves the
sums where the export can fetch them, in the session it opens anyway;
RASTATIME shows them under Analytics -> Listen Again.  A RASTATIME that
does not fetch loses nothing - the file just lies there.

### 14.1 The folder `outbox/`

- `outbox/` at the top of the inbox belongs to RASTAREWIND.  RASTATIME
  **MUST NOT** write, rename or create anything in it, and **MUST NOT**
  rely on listing it: it asks for the one name `outbox/stats.json`.
- RASTAREWIND writes `stats.json.part` and renames it, so the name is
  complete at every moment; RASTATIME never fetches a `.part` name.
- The file is written anew at every counting run (every few minutes)
  while the station counts.  It is **absent** while the counting is off
  - RASTAREWIND removes it, so that an old file does not stand for the
  present - and the folder may be absent with it.  An absent file is no
  error.

### 14.2 Fetching

- The export appends `-get "<inbox>/outbox/stats.json" <temporary
  file>` to the session of the extract, after its `rename`.  The
  leading minus keeps the session successful when the file or the
  folder is missing.  At most every 15 minutes; in practice once an
  hour, with the extract.  No session is opened for the figures alone.
- RASTATIME takes the file only when it is complete, is JSON, says
  `"format": "rastarewind-stats"` with a `version` it knows (1), and
  every day in it lies within `first_day` .. `last_day`; otherwise it
  keeps what it has and shows the reason.  Nothing about the figures
  can fail the delivery of an hour or of the extract.

### 14.3 The file `stats.json`

UTF-8, one JSON object.  Instants are ISO 8601 in UTC with `Z`; a day
is `YYYY-MM-DD`, the calendar day at the station.

| Key | Type | Meaning |
|---|---|---|
| `format` | text | always `rastarewind-stats` |
| `version` | integer | 1 (section 14.5) |
| `generated` | instant | when the file was written |
| `counted_until` | instant | the access log was read up to here |
| `counted_since` | day | the first day anything was counted; before it there are no figures, which is not the same as zero |
| `first_day`, `last_day` | day | the days the file covers, both included: the last 30 days of the station, or fewer while the counting is younger |
| `utc_offset` | integer | minutes the station clock is ahead of UTC; days and hours in the file are by that clock |
| `rules` | object | `play_gap_seconds`, `play_min_seconds` - the numbers behind a play, so that a change shows |
| `days` | array | one entry for **every** day from `first_day` to `last_day`, oldest first, zeros included: `day`, `plays` (plays that began that day), `seconds`, `mobile_plays` (on a phone or tablet, by what the browser calls itself), `listeners`, `visitors` |
| `episodes` | array | one entry per day and episode with at least one play, by day and start: `day` (the day the plays began, not the day of the broadcast), `episode_id` and `show_id` (the ids of the extract, section 7), `starts` (as the extract had it), `plays`, `seconds` |
| `hours` | 24 integers | plays by the hour of the day in which they began (index 0 = 00:00-00:59), over all days of the file |

What the numbers mean:

- A **play** is what one device fetches of one episode without a pause
  longer than `play_gap_seconds`, once it amounts to `play_min_seconds`
  of audio.  Jumping within an episode is no new play; coming back
  after the pause is.
- **Seconds** are audio that was sent, never more per play than the
  episode is long - an **upper bound of what was heard**, because
  browsers fetch ahead.  A page **SHOULD** call them delivered, not
  listened.
- A **device** is the address as the web server logs it (cut short if
  the station set that up) with what the browser calls itself.
  `listeners` (devices with at least one play that day) and `visitors`
  (devices whose player fetched the programme that day) are counted
  **per day** and **MUST NOT** be added up over days.  `plays` and
  `seconds` may be.
- The sum of `episodes[].plays` of a day is `days[].plays` of that day.
  Programs that say what they are (search engines, monitors, command
  line tools) are not counted.  A request is logged when it ends, so
  today's and yesterday's figures can still grow.
- The file holds no address, no browser name, no value that stands for
  a device and no names: only sums, the ids RASTATIME gave and times of
  its own programme.  RASTAREWIND keeps nothing that leads back to a
  device longer than two days.

### 14.4 Keeping what was fetched

The file is complete for its days.  For `first_day` .. `last_day` what
it says **replaces** what RASTATIME kept - an entry RASTATIME has and
the file has not is gone.  Days before `first_day` stay; that is how
RASTATIME builds a history longer than 30 days.  A `counted_since`
later than a day RASTATIME has figures for means the counting was begun
afresh; RASTATIME keeps the days before.  An `episode_id` RASTATIME no
longer knows stays an entry; `show_id` and `starts` say what it was.

### 14.5 Versions

As in section 9: new keys do not change `version`, and RASTATIME
ignores keys it does not know.  A file with a version RASTATIME does
not know is not taken; RASTATIME shows what it has, with its age.

### 14.6 Studio side (for information)

- Switch **Statistics** -> "Fetch the listening figures (Analytics ->
  Listen Again)" under Settings -> Local Machine (the export section),
  off until the station sets it; it works only with the export on.
- The figures go into two tables of the studio database, the rest of
  the file (`generated`, `counted_until`, `counted_since`, `hours`,
  `rules`) into a state record; the status line of the export shows the
  last fetch or the last problem.
- Analytics -> Listen Again shows plays and delivered hours per day,
  the shows ranked by plays, the episodes played most, how many days
  after the broadcast they are played, plays by the hour of the day,
  and listeners per day as an average and the busiest day - never as a
  sum over days - with the age of the figures.
