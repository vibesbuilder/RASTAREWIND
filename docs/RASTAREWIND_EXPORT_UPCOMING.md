# RASTAREWIND export - proposed addition: what is planned for the days ahead

**Proposal of the RASTAREWIND side (2026-12-22) for a revision h of
contract version 1.**  It adds to the
[interface contract](RASTAREWIND_EXPORT.md) (revision g) and changes
nothing in it: the version stays 1 (section 9 of the contract, additive
change).  It is in force once RASTATIME has taken it into its contract
document; until then nothing is sent and nothing is expected.  Section
numbers without a "U" are those of the contract.

**State on the RASTAREWIND side:** the receiver takes the key as written
here, and the player shows what it brings: the programme of the days
ahead, of every show, and the dates of the shows a listener has marked,
in a list "Coming up" beside the favourites - those on the page of the
player and in the app.  A RASTAREWIND from before ignores the key.

Terms: **MUST** / **MUST NOT** are binding, **SHOULD** is a strong
recommendation, **MAY** is optional.

---

## U1. What it is for

A listener marks shows as favourites.  The player shall also say when
they are on air next: the dates of the days ahead, as the calendar of the
station has them - and the same dates of every show, as the programme of
those days.  Nothing is played from a date - it says when to come back.
The extract so far ends at the moment it is made (`window.end`), so the
receiver knows nothing of tomorrow.

| | RASTATIME (sender) | RASTAREWIND (receiver) |
|---|---|---|
| Data extract | lists the episodes that are planned from now to the end of the days ahead, with their shows (U2) | shows them as dates; plays nothing from them |
| A change of plan | none of its own: every extract carries the whole list anew | uses the list of the latest extract only (U6) |
| How far ahead | a setting of the studio, 0 = off (U3) | shows at most the days its own configuration says, 30 unless set |

---

## U2. In the data extract (adds to section 7)

One key at the top of the extract, optional:

```json
{
  "schema_version": 1,
  "generated": "2026-12-22T18:05:12.000+01:00",
  "window": {
    "start": "2026-11-24T00:00:00.000+01:00",
    "end": "2026-12-22T18:05:12.000+01:00"
  },
  "upcoming": {
    "end": "2027-01-22T00:00:00.000+01:00",
    "episodes": [
      {
        "id": 4790,
        "show_id": 12,
        "starts": "2026-12-23T08:00:00.000+01:00",
        "ends": "2026-12-23T10:00:00.000+01:00",
        "description": null
      }
    ]
  },
  "shows": [
    { "id": 12, "name": "Morning Show" }
  ]
}
```

(The other keys of section 7 are left out here; they stay as they are.)

| Key | Type | Meaning |
|---|---|---|
| `upcoming` | object or null | what is planned from now on; null or a missing key means "nothing is said" - the receiver then shows no dates at all |
| `upcoming.end` | string | the instant up to which the studio has looked ahead (below); RFC 3339 as in section 6; MUST be later than `generated` |
| `upcoming.episodes` | array | every episode whose scheduled start lies **at or after `window.end` and before `upcoming.end`**, ordered by `starts`; an empty array means "nothing is planned" |
| `upcoming.episodes[]` | object | the keys of an entry of `episodes` (section 7), with the same meaning: `id`, `show_id`, `starts`, `ends`, `description` |

- **The days ahead mirror the window** (section 2): the rest of the
  current day plus the X full days after it, in the station time zone.
  `upcoming.end` is 00:00 local time of the day after the last of them.
  With X = 30 on Tuesday 2026-12-22 that is 2027-01-22 00:00 +01:00.
- **An episode is in one list only.**  One that has begun - its start
  lies before `window.end` - is in `episodes`, as it is today; one that
  has not is in `upcoming.episodes`.  An episode that begins on the last
  day ahead and ends after `upcoming.end` is listed: its start counts.
- **The `id` is the id the episode keeps.**  When the episode is on air,
  the entry of `episodes` MUST carry the same `id`, so that a receiver
  never shows one airing twice.
- **What `episodes` would list, and nothing else.**  The same rule that
  decides today what an episode is decides it ahead: an episode that was
  deleted or cancelled is not listed; a repeat that the extract lists as
  an episode once it is on air is listed ahead too.
- **`shows` covers both lists**: a show that has no episode in the window
  but one ahead is in `shows`, with all its keys - also `image`
  (section 13), which is uploaded like every picture the extract names.
- **Times carry the offset of their own day.**  A date after a clock
  change has the UTC offset that holds then, not the one of today.
- **Nothing else is new.**  No file is uploaded for a planned episode -
  no audio, no meta file, no cue file - and `history` stays what was
  played.
- **Data protection** as in section 7: no persons, no internal texts.
  `description` is the text the station publishes for that episode, or
  null; the texts of episodes ahead are often not written yet.

---

## U3. How far ahead, and when (adds to sections 2 and 5)

- **X is set at the studio**, like the window N: "Days ahead", 0 to 60.
  **0 means off**: the key is left out, and that is the default.  The
  receiver shows 30 days unless its station sets another number.
- The list is part of every extract, so it is sent whenever the extract
  is: after every export run that delivered a recording, and at least
  once an hour (section 7).  A change of plan - an episode moved,
  cancelled or added - reaches the receiver with the next extract, at the
  latest an hour later.  RASTATIME MAY send an extract sooner after such
  a change; it need not.
- The receiver MAY show fewer days than it gets.

---

## U4. Versions and switching on (adds to section 9)

- The addition is additive: `schema_version` stays 1.  A sender without
  it sends as before; a receiver without it ignores the key.  So either
  side can go first, and neither has to wait for the other.
- Switched off again at the studio, the key is gone from the next
  extract, and the receiver shows no dates from then on.

---

## U5. Volume (adds to section 10)

Estimated, not measured: an entry is about 150 bytes.  A station with 25
episodes a day and 30 days ahead sends about 750 entries, about 110 KB
more in an extract that is about 4 MB at a window of 30 days.  Shows that
are only ahead add their entry in `shows`, and a picture each where the
pictures of shows are sent.

---

## U6. Receiver side (for information)

- **Read with patience.**  An entry that cannot be read - no id, a show
  that `shows` does not name, a time that is none, an end not after its
  start, an id that the list had before - is left out and said in the
  log; the others count.  A key `upcoming` that is no object, has no
  `end` later than `generated` or no list `episodes` counts as missing.
  Nothing in it makes the receiver refuse an extract: the recordings do
  not wait for the dates.
- An entry whose `id` is also in `episodes` is left out: what has begun
  wins.  An entry of a show without a name is left out with that show
  (section 7).
- **Only the latest list is kept.**  It replaces the one before as a
  whole; an extract without the key ends the dates.
- **A date is shown while its start lies ahead** by the clock of the
  receiver, and by that of the device that shows it.  So the list of an
  extract that is hours old - the studio offline - gets shorter by
  itself and shows nothing that has passed.
- A show the RASTAREWIND side excludes from publishing is not shown
  ahead either.
- The dates are written for the player as a file of their own, fetched
  only where a listener looks at them: under "Programme", or among the
  favourites.

---

## U7. Studio side (for information)

What the sender would have to do, as far as it can be seen from here:

- the setting "Days ahead" beside the window (U3);
- **make sure the calendar is filled up to `upcoming.end`.**  Repeated
  shows exist as single dates only as far ahead as they have been made
  - in the code read from here (RASTATIME 1.17.1), up to the value
  `shows_populated_until`, which moves when somebody looks at later days
  in the calendar or the playout asks for them.  An export that only
  reads the table of dates would send a list that thins out, or ends,
  before `upcoming.end`;
- read the episodes with a start from `window.end` up to `upcoming.end`
  with the query that fills `episodes`, and add their shows to `shows`;
- keep the two lists apart at `window.end`, which is `generated`: an
  episode moves from one to the other by the clock alone.

---

## U8. Cases for trying the sender

| Case | What the extract shows |
|---|---|
| "Days ahead" is 0 | no key `upcoming` |
| X = 30, made on a day D at 18:05 | `upcoming.end` = 00:00 of D + 31 days; the first entry starts at 18:05 or later |
| An episode is on air while the extract is made | in `episodes`, not in `upcoming.episodes` |
| An episode ahead is cancelled or moved | gone, or with its new times, in the next extract |
| A show with nothing in the window and a date ahead | in `shows`; its episode in `upcoming.episodes` |
| Nothing is planned for the days ahead | `"episodes": []` - not a missing key |
| A clock change lies within the days ahead | the entries after it carry the other UTC offset |
| An episode begins at 23:00 on the last day ahead | listed, though it ends after `upcoming.end` |
| The same episode, an hour after it began | in `episodes`, under the same `id` |

---

## U9. To confirm

- Is the id of a planned episode the id it keeps when it is on air (U2)?
- Are repeats listed as episodes today - and so ahead as well?
- "Days ahead": is 0 to 60 with a default of 0 right for the settings
  page?
- How far ahead is the calendar filled, and does the export extend it
  (U7)?
- The RASTAREWIND side reports when its receiver takes the key - see
  "State" at the top.
