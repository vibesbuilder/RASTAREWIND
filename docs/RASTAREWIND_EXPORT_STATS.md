# RASTAREWIND export - proposed addition: the sums of who listened

**Proposal of the RASTAREWIND side (2026-12-10) for contract version 1.**
It adds to the [interface contract](RASTAREWIND_EXPORT.md) (revision c)
and changes nothing in it: the version stays 1 (section 9 of the
contract, additive change).  It is the first thing that goes the other
way - from RASTAREWIND to RASTATIME - and it asks nothing of a RASTATIME
that does not want it: the file lies there, fetched or not.  Section
numbers without an "S" are those of the contract.

State: RASTATIME shows the sums under its Analytics.  The points of S11
have not been answered in writing.

Terms: **MUST** / **MUST NOT** are binding, **SHOULD** is a strong
recommendation, **MAY** is optional.

---

## S1. What it is for

RASTAREWIND counts who listened to what from the access log of its web
server.  The station wants to see that where it sees its other figures:
in RASTATIME, as a further item under Analytics.  So RASTAREWIND puts its
sums where the export can fetch them, in the session it opens anyway.

| | RASTAREWIND | RASTATIME |
|---|---|---|
| The file | writes `outbox/stats.json` at every run while it counts (S2) | fetches it, when it wants to (S3) |
| What is in it | sums and the ids RASTATIME gave; no name, no address, nothing of a device (S4, S7) | joins the ids with its own shows and episodes |
| Keeping | the last 30 days in the file; its own sums longer | keeps what it fetched, as long as it likes (S5) |
| Showing | a page of its own for the people of the station | an item under Analytics (S9) |

---

## S2. The folder `outbox/` (adds to section 4)

One folder at the top of the inbox, beside the day folders:

```
<inbox>/
  rastatime-export.json
  outbox/
    stats.json
  2026-12-10/
    ...
```

- `outbox/` belongs to RASTAREWIND.  RASTATIME **MUST NOT** write, rename
  or create anything in it.
- `stats.json` is complete under its name at every moment: RASTAREWIND
  writes `stats.json.part` and renames it, as RASTATIME does with its own
  files (section 5).  RASTATIME **MUST NOT** fetch a `.part` name.
- The file is written anew at every run of RASTAREWIND - every few minutes
  - while the station has the counting switched on.  It is **absent**
  while the station does not count or does not hand the sums out; the
  folder may be absent with it.  An absent file is no error.
- `generated` in the file (S4) tells how old it is.  A file that is not
  written any more stays as it was; RASTATIME **SHOULD** show the age of
  what it shows.

---

## S3. Fetching (adds to section 3)

One more operation in the SFTP session: `get` of `outbox/stats.json`.

- RASTATIME **MAY** fetch the file in any session; once an hour, with the
  delivery, is enough - the sums of a day move slowly.  It **SHOULD NOT**
  open a session for this more often than every 15 minutes.
- A failed `get` (no file, no folder) **MUST NOT** fail the delivery of
  the hour.  With the OpenSSH client in batch mode: `-get`, with the
  leading minus, after the uploads.
- RASTATIME fetches to a temporary name on its side and takes the file
  only when it is complete, is JSON and says `"format":
  "rastarewind-stats"` with a `version` it knows (S6).
- RASTATIME **MUST NOT** rely on listing the folder; it asks for the one
  name.
- The account needs to read in `outbox/`.  On a server set up as
  RASTAREWIND describes it, it can: reading is not among what the server
  refuses (`remove`, `rmdir`), and the folder takes its permissions from
  the inbox.

---

## S4. The file `stats.json`

UTF-8, one JSON object.  An example with invented numbers:

```json
{
  "format": "rastarewind-stats",
  "version": 1,
  "generated": "2026-12-10T23:03:00.000Z",
  "counted_until": "2026-12-10T23:03:00.000Z",
  "counted_since": "2026-11-12",
  "first_day": "2026-11-12",
  "last_day": "2026-12-11",
  "utc_offset": 60,
  "rules": { "play_gap_seconds": 1800, "play_min_seconds": 30 },
  "days": [
    { "day": "2026-12-10", "plays": 31, "seconds": 65760,
      "mobile_plays": 20, "listeners": 23, "visitors": 31 },
    { "day": "2026-12-11", "plays": 1, "seconds": 3600,
      "mobile_plays": 1, "listeners": 1, "visitors": 0 }
  ],
  "episodes": [
    { "day": "2026-12-10", "episode_id": 4711, "show_id": 12,
      "starts": "2026-12-10T16:00:00.000Z", "plays": 2, "seconds": 5100 }
  ],
  "hours": [3, 0, 0, 0, 0, 0, 0, 34, 65, 38, 4, 1, 37, 30, 5, 0, 0, 40, 39, 37, 46, 84, 34, 43]
}
```

### Top level

| Key | Type | Meaning |
|---|---|---|
| `format` | text | always `rastarewind-stats` |
| `version` | integer | 1 (S6) |
| `generated` | instant, UTC | when the file was written |
| `counted_until` | instant, UTC | the access log was read up to here |
| `counted_since` | day | the first day anything was counted.  Before it there are no figures - which is not the same as zero |
| `first_day`, `last_day` | day | the days the file covers, both included: the last 30 days of the station, or fewer where the counting is younger |
| `utc_offset` | integer | minutes the clock of the station is ahead of UTC; days and hours in the file are by that clock |
| `rules` | object | the two numbers behind a play (below), so that a change shows |
| `days` | array | one entry for **every** day from `first_day` to `last_day`, oldest first, zeros included |
| `episodes` | array | one entry per day and episode with at least one play; ordered by day, then by the start of the episode |
| `hours` | array of 24 integers | plays by the hour of the day in which they began (index 0 = 00:00 to 00:59), over all days of the file |

Instants are ISO 8601 in UTC with a `Z`; a day is `YYYY-MM-DD`, the
calendar day at the station.

### `days[]`

| Key | Type | Meaning |
|---|---|---|
| `day` | day | |
| `plays` | integer | plays that began on that day |
| `seconds` | integer | seconds of audio delivered in those plays |
| `mobile_plays` | integer | of the plays, those on a phone or tablet, by what the browser calls itself |
| `listeners` | integer | devices with at least one play that day |
| `visitors` | integer | devices whose player fetched the programme that day |

### `episodes[]`

| Key | Type | Meaning |
|---|---|---|
| `day` | day | the day the plays began - not the day of the broadcast |
| `episode_id` | integer | `episodes[].id` of the data extract (section 7) |
| `show_id` | integer | `shows[].id` of the data extract |
| `starts` | instant, UTC | start of the episode, as the extract had it |
| `plays` | integer | plays of that episode that began on `day` |
| `seconds` | integer | seconds of audio delivered in them |

An episode that was played on three days has three entries.

### What the numbers mean

- A **play** is what one device fetches of one episode without a pause
  longer than `play_gap_seconds`, once it amounts to `play_min_seconds`
  of audio.  Jumping within an episode does not make a new play; coming
  back after the pause does.
- **Seconds** are audio that was sent, reckoned from the bytes, and never
  more per play than the episode is long.  That is an **upper bound of
  what was heard**: browsers fetch ahead of what they play, and some
  fetch a whole episode at once.  A page that shows them **SHOULD** call
  them delivered, not listened.
- A **device** is the address as the web server logs it - cut short, if
  the station set that up - together with what the browser calls itself.
  Two people behind one address with the same browser are one device, one
  person on a phone and a computer is two.
- `listeners` and `visitors` are counted **per day**.  They **MUST NOT**
  be added up over days and called the listeners of a week: who listens
  on five days is in five of the numbers.  `plays` and `seconds` can be
  added up.
- Programs that say what they are (search engines, monitors, command line
  tools) are not counted.
- The web server writes a request down when it has ended.  Audio that is
  still being sent is missing; the numbers of today and of yesterday can
  still grow.
- The sum of `episodes[].plays` of a day is `days[].plays` of that day.

---

## S5. Keeping what was fetched

The file is **complete for its days**: for every day from `first_day` to
`last_day` it says all there is.

- For those days, what the file says **replaces** what RASTATIME kept: an
  entry for (day, episode) that RASTATIME has and the file has not is
  gone.
- Days before `first_day` are not in the file any more.  What RASTATIME
  kept of them stays - that is how it gets a history longer than 30 days.
- A `counted_since` later than a day RASTATIME has figures for means the
  sums on the RASTAREWIND side were begun afresh.  RASTATIME keeps what it
  has of the days before.
- An `episode_id` RASTATIME no longer knows (the episode was deleted
  there) is still an entry; `show_id` and `starts` say what it was.

---

## S6. Versions and changes

As in section 9: new keys do not change `version`, and RASTATIME **MUST
ignore keys it does not know**.  A changed meaning or a removed key
raises `version`; RASTATIME **MUST NOT** take a file with a version it
does not know, and shows what it has, with its age.

---

## S7. What is not in the file

No address, cut or not; no name of a browser; no value that stands for a
device; no name of a show or an episode; nothing of a single request.
The file holds sums, the ids RASTATIME itself gave, and times of its own
programme.  On the RASTAREWIND side nothing that leads back to a device
is kept longer than two days.

---

## S8. Volume

One file, written again and again under the same name.  With invented
figures - 30 days, 540 plays on 419 pairs of day and episode - it has
50 kB; a station whose every episode of eight days is played every day
would reach a few hundred kB.  Fetched once an hour, that is little
beside the recordings.

---

## S9. Studio side (for information)

What RASTATIME makes of the file is its own matter.  What the RASTAREWIND
side had in mind:

- an item under Analytics - "Listen again" - beside the listener
  statistics of the stream;
- plays and delivered hours per day; the shows ranked by plays, with
  their names; the episodes played most; plays by the hour of the day; how
  many days after the broadcast an episode is played (`day` against the
  day of `starts`);
- the age of the figures (`generated`) on the page, and a word that the
  hours are delivered audio;
- no sums of `listeners` over days (S4).

RASTAREWIND shows the same on a page of its own; nothing is lost when
RASTATIME takes its time.

---

## S10. RASTAREWIND side (for information)

- The file is written by the run that counts, from the same sums as the
  page of RASTAREWIND.  The setting is `studio_file` in `[stats]`; it is
  on when the counting is on.  Switched off, the file is removed, so that
  an old one does not stand for the present - also when the counting
  itself is switched off.
- When the file cannot be replaced because it is being read just then,
  the next run writes it.
- The receiver leaves `outbox/` alone: it is no delivery.
- **Built on the RASTAREWIND side with this proposal:** the file is
  written anew by every run.

---

## S11. To confirm

1. The names `outbox/` and `stats.json`.
2. That the export fetches with `-get` in the session of the hour, and
   how often at most.
3. That the account of the studio can read `outbox/stats.json` on the
   server in operation - one `get` by hand from the studio machine tells.
4. Whether RASTATIME wants anything more in the file.  Names it has;
   figures per show follow from the entries per episode.
