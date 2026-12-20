# RASTAREWIND export - proposed addition: pictures of shows and tracks

**Proposal of the RASTAREWIND side (2026-12-10) for a revision d of
contract version 1.**  It adds to the
[interface contract](RASTAREWIND_EXPORT.md) (revision c) and changes
nothing in it: the version stays 1 (section 9 of the contract, additive
change).  It is in force once RASTATIME has taken it into its contract
document; until then nothing is sent and nothing is expected.  Section
numbers without a "P" are those of the contract.

**State on the RASTAREWIND side:** the receiver takes pictures as written
here, and the player shows those of shows - with the episode that has
been opened, in the stage of the stage layout and on the lock screen, not
in the rows of the lists.  RASTATIME sends the pictures of shows and
the logo.  Covers of tracks have been tried with generated deliveries
only.  A
RASTAREWIND from before leaves a folder `images/` in the inbox alone.

Terms: **MUST** / **MUST NOT** are binding, **SHOULD** is a strong
recommendation, **MAY** is optional.

---

## P1. What it is for

The player shall show the picture of a show - in its lists, beside the
controls, on the lock screen of a phone - and, once it shows what was
played within an episode, the cover of a track.  RASTATIME keeps both;
the export sends neither so far.

| | RASTATIME (sender) | RASTAREWIND (receiver) |
|---|---|---|
| Pictures | uploads every picture the extract names into `images/`, under the name its content gives it (P2, P4) | checks the name against the content, takes real pictures only, never serves a delivered file as it came (P7) |
| Data extract | names the picture of a show and of a history entry (P3) | shows no picture where none is named or where it has not arrived |
| Deleting | never | deletes a picture that the extract no longer names |

---

## P2. The folder `images/` (adds to section 4)

One folder at the top of the inbox, beside the day folders:

```
<inbox>/
  rastatime-export.json
  images/
    9f2c41d0...ab41.jpg
    0d77e8a3...53e0.png
  2026-12-06/
    ...
```

| File | Name | Content |
|---|---|---|
| Picture | `<sha256>.<ext>` - the SHA-256 of the file as 64 lowercase hex characters, and `jpg`, `png` or `webp` | the picture of a show, the cover of a track, or the logo of the station |

- **The name is the checksum of the file.**  So a picture needs no meta
  file; a picture used more than once (the cover of an album, a logo
  shared by two shows) exists once; a changed picture is a new file and
  an existing file never changes; and the name tells nothing about the
  studio - no path, no file id, no title.
- **Formats:** JPEG (`jpg`), PNG (`png`) or WebP (`webp`).  The
  extension MUST tell what the content is.  Nothing else is sent: a
  picture RASTATIME keeps in another format (GIF, BMP, TIFF) is
  converted before it is sent, or left out; SVG is never sent.  Of an
  animated picture only the first frame is used.
- **Size:** a file MUST NOT be larger than 2 MB (2,097,152 bytes).  Its
  longer side SHOULD be at most 1024 pixels: the receiver makes the
  sizes it shows itself, and more brings nothing.  For the cover of a
  track the 512 pixel version RASTATIME keeps is the right one.
- **Shape:** none is asked for.  A picture need not be square; the
  receiver cuts nothing off.
- **Embedded data** (camera, place, comments): the receiver carries none
  of it over (P7).  The studio MAY remove it before sending.
- The folder is made like a day folder (`mkdir`, an existing one is
  fine), and a picture is uploaded like every file: as `<name>.part`,
  then renamed (section 5).

---

## P3. In the data extract (adds to section 7)

Three keys, all optional; `null` or a missing key means "no picture".
The value is the file name of the picture in `images/`, without the
folder.

```json
{
  "station": {
    "name": "Example Radio",
    "timezone": "Europe/Berlin",
    "image": "5b1e09c7...77aa.png"
  },
  "shows": [
    {
      "id": 12,
      "name": "Morning Show",
      "image": "9f2c41d0...ab41.jpg"
    }
  ],
  "history": [
    {
      "id": 98765,
      "title": "Example Title",
      "artist": "Example Artist",
      "source": "library",
      "image": "0d77e8a3...53e0.png"
    }
  ]
}
```

(The other keys of section 7 are left out here; they stay as they are.)

| Key | Type | Meaning |
|---|---|---|
| `shows[].image` | string or null | the picture the station has set for the show in RASTATIME |
| `history[].image` | string or null | the cover RASTATIME keeps for the file that was played; only for `source` = `library` |
| `station.image` | string or null | the logo of the station; the receiver MAY show it where a show has no picture |

A value that is not the name of a picture as P2 describes it is treated
like `null`.

**What may go out is decided at the studio.**  The pictures of shows are
the station's own.  Covers of releases are the work of others; whether
they may be shown on the web is a matter of rights, and of the station.
RASTATIME therefore SHOULD have two switches, both off until the station
sets them: one for the pictures of shows (and the logo), one for the
covers of tracks.  With a switch off, the keys it governs are `null` and
their pictures are not uploaded.

---

## P4. When a picture arrives (adds to section 5)

- A picture SHOULD be uploaded **before the extract that names it**: the
  pictures first, the extract last, in the session that replaces the
  extract.
- The receiver **MUST cope with a name whose file is not there** (not
  yet, or never): it shows no picture for it and looks again at its next
  run.
- **A picture is delivered when an extract names it and the extract
  before did not** - the extract before being the last one RASTATIME
  delivered.  So the studio has to remember only the names of its last
  delivered extract; a picture that stays named is not sent again.
- RASTAREWIND keeps a picture as long as the extract in use names it and
  MAY delete it after that.  A show that comes back after a pause, or a
  track played again after it had left the window, gets its picture
  delivered again by the rule above.
- **A repeated delivery is harmless**: the same name is the same
  content, the rename replaces the identical file.  After a broken
  session, a loss of the ledger or a new target (section 11) the studio
  sends every named picture again.
- RASTATIME never deletes or replaces a picture remotely (section 1).

---

## P5. Versions and switching on (adds to section 9)

- The addition is additive: `schema_version` stays 1.  A sender without
  it sends as before; a receiver without it ignores the three keys and
  leaves the folder `images/` alone.
- The switches of P3 are set at the studio **after the RASTAREWIND side
  has said that its receiver takes pictures**.  Pictures sent earlier do
  no harm - they wait in the inbox -, but nothing is done with them.

---

## P6. Volume (adds to section 10)

Estimated, not measured:

- Shows: one picture each, 2 MB at most; with about a hundred shows in a
  window, well below 100 MB at the first delivery and next to nothing
  after it.
- Tracks: a 512 pixel JPEG is about 30 to 100 KB.  A full 7-day window
  has about 2,800 history entries (measured for revision c); tracks that
  are played again and tracks of one album share a picture, so the first
  delivery stays below about 150 MB, and a day adds a few MB.

The upload limit of the studio (section 10) holds for pictures too.

---

## P7. Receiver side (for information)

- A delivered picture is **refused** - moved aside and reported, the
  show or track then has no picture - when its name is not as in P2,
  when the SHA-256 of its content is not its name, when its content is
  not a picture of the format its extension tells, when it is larger
  than 2 MB, or when a side is longer than 8192 pixels.
- RASTAREWIND **makes its own files** from a picture it has taken, in
  the sizes the player shows, with the tool it cuts the recordings with.
  Only these are public; nothing embedded in the delivered file is
  carried over.  At present that is one file per picture, at most 512
  pixels on its longer side, never larger than the picture came: JPEG, or
  PNG where one really sees through the picture - a format that could
  say so (a palette, a fourth channel) is not enough.  Of a picture with
  several frames the first is taken.
- The pictures of shows are shown by the player.  The covers of tracks
  are taken and kept from the start, and shown once the player shows
  what was played within an episode - a later stage.
- A picture is deleted, with what was made from it, when the extract in
  use no longer names it: what the player got at once, the delivered file
  a day later.

---

## P8. Studio side (for information)

What the sender would have to do, as far as it can be seen from here:

- find the picture of a show (the path kept with the show) and the cover
  of a file (its 512 pixel version), and the logo of the station;
- convert a picture that is not JPEG, PNG or WebP, or leave it out; a
  converted picture should be kept, so that its name stays the same from
  one extract to the next;
- name each picture by its SHA-256, write the names into the extract,
  and upload those the last delivered extract did not name;
- the two switches of P3; a way to send all named pictures again is
  useful (a new target does it already).

---

## P9. To confirm

- The formats and the limit of 2 MB: do they fit what RASTATIME keeps?
  The first real delivery fits: PNG and JPEG, the largest file 1.3 MB,
  the longest side 1459 pixels.
- Is there a 512 pixel version for every file that has a cover?
- Which pictures may go public - the station's decision, made with the
  switches of P3.
- The RASTAREWIND side reports when its receiver takes pictures (P5).
