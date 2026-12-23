# RASTAREWIND export - proposed addition: the type of a show

**Proposal of the RASTAREWIND side (2026-12-23) for a revision i of
contract version 1.**  It adds to the
[interface contract](RASTAREWIND_EXPORT.md) - as it stands with what is
planned for the days ahead, revision h - and changes nothing in it: the
version stays 1 (section 9 of the contract, additive change).  It is
in force once RASTATIME has taken it into its contract document; until
then nothing is sent and nothing is expected.  Section numbers without a
"T" are those of the contract.

**State on the RASTAREWIND side:** the receiver takes the key as written
here and keeps the type of every show.  A station names types in its
configuration to keep the shows of such a type out of the list of the
shows the player has, or out of that list, its search, the favourites
and the notifications.  A RASTAREWIND from before ignores the key.
RASTATIME sends the key since 2026-12-23, and the receiver reads it.

Terms: **MUST** / **MUST NOT** are binding, **SHOULD** is a strong
recommendation, **MAY** is optional.

---

## T1. What it is for

The studio gives every show a type out of a list the station keeps:
music, live, recording, repeat, news, partner show, or what a station
has made of them.  The player has a view "Shows" - every show there is
something to listen to of, by its name, with a field to find one.  A
station wants to keep some kinds of shows out of that view, repeats
above all: to a listener the repeat of a show is no show of its own.
The extract so far does not say what kind a show is, and a name does not
tell it.

| | RASTATIME (sender) | RASTAREWIND (receiver) |
|---|---|---|
| Data extract | says for every show which type it has (T2) | keeps the type of every show as the latest extract says it |
| Which types are left out | nothing: the studio decides nothing about the player | the station names them in its configuration, by code or by name (T4) |
| Audio, episodes, dates | unchanged | unchanged: a show that is left out of the view is published like every other |

---

## T2. In the data extract (adds to section 7)

One key in every entry of `shows`, optional:

```json
{
  "shows": [
    {
      "id": 12,
      "name": "Morning Show",
      "type": { "code": "live", "name": "Live" }
    },
    {
      "id": 57,
      "name": "Morning Show",
      "type": { "code": "repeat", "name": "Repeat" }
    },
    { "id": 13, "name": "Night Mix", "type": null }
  ]
}
```

(The other keys of the extract and of a show are left out here; they
stay as they are.)

| Key | Type | Meaning |
|---|---|---|
| `shows[].type` | object or null | the show type the show has at the studio; null or a missing key means "the show has none" |
| `shows[].type.code` | string | the code of the type: the short word the studio keeps it by, which stays when a station gives the type another name (`repeat`) |
| `shows[].type.name` | string | the name of the type as the station calls it ("Repeat", or a word of its own language) |

- **The type of the show, as it is when the extract is made.**  One type
  for a show, none for a single episode: every episode of the show is of
  that type, also those that were on air before the type was set.
- **Every show the extract lists** carries the key - the shows of the
  window and those that are only planned (`upcoming`, revision h): they
  are one list.
- **Both words SHOULD be sent.**  A receiver compares what a station
  wrote with both, without regard to upper and lower case, so a station
  may write the code or the name.  A type with one of the two alone is a
  type; one with neither counts as none.
- **Plain, short words:** no control characters, 64 characters at the
  most each - the lengths the studio allows today lie within that.
- **A type that is changed** - another type for the show, or another
  name for the type - is in the next extract, and the receiver goes by
  that one alone.  A show whose type is taken away is sent with `null`.
- **Nothing else is new.**  No file is uploaded for it, and `episodes`,
  `upcoming` and `history` stay what they are.
- **Data protection** as in section 7: a type is a word of the
  programme, it names no person.

---

## T3. Versions and switching on (adds to section 9)

- The addition is additive: `schema_version` stays 1.  A sender without
  it sends as before; a receiver without it ignores the key.  So either
  side can go first, and neither has to wait for the other.
- No setting is asked for at the studio: the key MAY simply be part of
  every extract.  Where RASTATIME prefers a switch, the receiver treats
  an extract without the key like one whose shows have no type.
- Further keys inside `type` are passed over by a receiver that does not
  know them (section 9).

---

## T4. What the receiver does with it

- **Kept, not shown.**  The type of every show is kept in the state of
  the receiver, as the latest accepted extract says it.  It is not
  written into what the player loads: the page learns only whether a
  show stands in the list of the shows, is found there by the search
  alone, or neither.
- **The station decides,** in its configuration: lists of types - by
  code or by name - whose shows are not in the list of the shows, or
  neither in the list nor found by its search.  The same lists take ids
  and names of shows, so a station can begin before the studio sends
  types.
- **Published all the same.**  Such a show is cut, published, listed
  among the days and in the programme of the days ahead, and counted
  like every other.
- **No favourite, where it is kept out altogether.**  A show that is
  neither in the list nor found has no star, is not among the favourites
  of a listener who marked a show of the same name, and brings no
  notification: who marked a show hears of the show, and not again of
  its repeat.
- **A type the receiver cannot read** - not an object, no word in it, a
  control character - counts as none.  The show and the extract count
  all the same: nothing in this addition makes the receiver refuse an
  extract.

---

## T5. Not part of it

- **Whether a type counts as a repeat.**  The studio keeps such a mark
  for its own figures.  The receiver does not ask for it: a station
  names the types it wants out of the view, and "repeat" is one of them
  where it wants that.
- **A type for a single episode.**  Where one show has first runs and
  repeats among its episodes, this addition cannot tell them apart.

---

## T6. Volume (adds to section 10)

Estimated, not measured: about 50 bytes for a show.  A station with 300
shows sends about 15 KB more in an extract of several megabytes.

---

## T7. On the side of the sender

Not binding - what the RASTAREWIND side knows of it:

- the export reads the shows of the extract in one place, for the window
  and for the days ahead; the type of a show is one more value of that
  query, by the show type the show points to;
- `code` and `name` are the two words the list of the show types keeps
  for a type.  A station changes the name; the code stays;
- a show without a show type, and a show whose type was deleted from the
  list, has none: `null`.

---

## T8. Cases for trying the sender

| Case | What the extract shows |
|---|---|
| A show with the type "Repeat" | `"type": {"code": "repeat", "name": "Repeat"}` |
| The station has renamed that type | the same `code`, the new `name` |
| A show without a type | `"type": null` |
| The type of a show is changed | the new type in the next extract |
| A type is deleted from the list | its shows carry `null` in the next extract |
| A show with nothing in the window and a date ahead | in `shows`, with its type |
| Two shows of the same name, one of them a repeat | two entries, each with its own type |

---

## T9. To confirm

- Is the code of a show type the word that stays when the type is
  renamed - and can a station change it?
- Is one type for a show right, or can a single episode of a show be a
  repeat (T5)?
- Does RASTATIME want a switch for it in its settings, or is the key
  part of every extract (T3)?
- The RASTAREWIND side reports when its receiver takes the key - see
  "State" at the top.
