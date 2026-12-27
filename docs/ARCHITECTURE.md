# Architecture notes

Short notes on what was decided and why. Newest stage last.

## 1. Shape of the application

RASTAREWIND is a job, not a server. A scheduled run reads its state, cuts
what is due and leaves static files in one folder; a web server that knows
nothing about RASTAREWIND serves that folder. The player is part of those
static files (section 5). There is no login, no database server and nothing
that listens on a port - but for a station that sends notifications, which
runs one small service behind its web server (section 5.16).

- Run time: Python standard library and ffmpeg/ffprobe; for notifications,
  and for them alone, the package `cryptography`. Tests: pytest. The
  player is one plain script, without a library and without a build step.
- State: one SQLite file (`state.sqlite`), layout version 3. A file of
  another layout is refused. There is no conversion yet: the next layout has
  to bring one, or the changelog has to say that the state starts afresh
  and everything is cut again. What came
  later and needed no table of its own - the colours of the shows (section
  5.9) - is kept as one value among the single values of the state, so that
  the layout stayed what it was. A table more - the planned episodes
  (section 3.10) - is no other layout either: a program from before does
  not look at it, and this one makes it in a file from before.
- Configuration: one TOML file, read at the start of every run.
- Everything lives below one data folder:

  ```
  inbox\     where RASTATIME delivers - the folder of the SFTP account
  raw\       recordings and cue files taken over - never served
  work\      files while they are cut
  public\    the player and the published episodes - the only folder a web
             server may see
  rejected\  delivered files that were refused, kept for a look
  extract\   the last data extract of RASTATIME
  log\       run log (rotating)
  ```

## 2. Stage 1 - core (cut, publish, expire)

### 2.1 An hour recording is a span, not a name

The recorder names a file by the clock hour of the studio
(`2026-06-05 14-00.mp3`) - or, where the studio has set pieces shorter than
an hour, by the piece of the hour it belongs to (`14-15.mp3`; section 3.9).
The name does not say where the audio begins: after
a restart a file begins anywhere in its hour, a continuation part
(`14-00.2.mp3`) later still, a part opened just before the top of the hour
runs past it, and the repeated hour of the autumn clock change has the same
clock hour twice.

RASTAREWIND therefore places every recording on the UTC time axis by three
numbers and never by its name:

| | |
|---|---|
| created | the recorder opened the file - the audio begins here |
| modified | the recorder closed the file - the audio ends here |
| duration | counted from the audio frames, exact |

The three must agree. When they do, the creation time is the beginning. When
there is more audio than time between the two file times, the creation time
cannot be right (a copied file gets a new one) and the beginning is counted
back from the modification time. A file with less audio than its file times
keeps its beginning and gets a note (`recordings.resolve_start`).

No time zone database is needed anywhere: file times are instants.

The duration is counted, not read: an MP3 without a length header only has an
estimate (`ffprobe -count_packets`, a quarter of a second for an hour).

### 2.2 The cut plan

`timeline.build_plan` is pure arithmetic: spans in, pieces and gaps out.

- The episode boundaries come from the programme (the schedule of RASTATIME).
  The cue sidecars do not move the cut; they carry the marks inside an hour
  and are meant for the sections of a later stage.
- Two recordings within 2 seconds of each other (distance or overlap) are
  seamless: file times are only good to about a second, so nothing is trimmed
  and no gap is reported. Beyond that, a distance is a gap and an overlap is
  cut out of the later file.
- An episode with gaps is published with what was recorded. The plan gives a
  `timeline` - for every piece its time in the episode and its position in
  the cut file - so that a player can seek by time although the file is
  shorter than the episode.
- An episode with less than `min_audio_seconds` of audio is not published.

### 2.3 Cutting

One ffmpeg call: concat demuxer, `-c copy`. Nothing is re-encoded, so cutting
an hour takes seconds and costs no quality. The price: MP3 can only be cut
between frames (26 ms at 44.1 kHz), and the first frames after a join may
lean on data that was cut away - a disturbance of a few hundredths of a
second at a join. The result is checked (MP3, length as planned) before it
is published.

### 2.4 Publishing and taking down

Order of a run (`publish.run_once`), one run at a time (lock file):

0. **Receiving** - always, also while the master switch is off: the inbox is
   emptied (section 3).
1. **Removal** - always, also while the master switch is off. A published
   episode goes offline when the switch is off, its show is on the exclusion
   list, RASTATIME no longer reports the episode, its times were changed
   (it is cut again), or it has expired. A file that a longer cut has
   replaced (section 4) goes when its hour is up, and at once when its
   episode goes offline.
2. **Sweep** - every file in `public\` named like a published episode that no
   row of the state stands for is deleted. The state is the truth and the
   sweep makes the folder agree, whatever happened before. Files with other
   names are not touched.
3. **List** - `programme.json` tells the player what is online (section
   5.2). Written here, so that what went offline leaves the list before the
   cutting begins, and again after publishing.
4. **Publish** - only while the switch is on.
5. **Retention** - recordings older than `raw_retention_days` go, with
   the cue files of their days and the refused files of that age.

Before all of that the files of the player are put into `public\`, also
while the switch is off: the page then says that there is nothing to listen
to.

Decisions:

- **Names.** A published file is `<32 hex digits>.mp3`, from the system's
  random source. Nothing in the name tells show or time; a name cannot be
  guessed from another one.
- **Row first.** When an episode goes offline, its row is changed before the
  file is deleted; when it is published, the file is moved into place before
  the row is written. A crash between the two steps leaves an orphan, which
  the sweep of the next run deletes - never a published file nobody knows of.
- **A file that cannot be deleted** (a download in progress holds it) is
  emptied on the spot and deleted by the sweep of the first run that finds
  it free. That is no error of a run: the log has a warning when the file
  is emptied and a line with every run while it waits, `status` a note,
  and the run ends as it would have. A download can last - a listener who
  has paused keeps the connection, and the web server the file, for
  hours. In that time nothing is wrong with the program, and nothing of
  the episode can be had from an empty file. It was an error once: then
  one such listener made every run of those hours fail, and the notifier
  told of runs that keep failing (section 6). An error is a file that can
  be neither deleted nor emptied. Seen in the trial of the player: an
  episode was taken down while the development server was sending it;
  the file was emptied, the player stopped, the next run deleted the
  file.
- **Expiry** goes by the calendar of the station (section 3.3): an episode
  stays online on the day it began and on the `publish_days` days after it,
  taken from the setting as it is at the run. Shortening the window takes
  effect with the next run.
- **A longer window brings back what had gone** - as far as there is
  something to cut it from. An expired episode that has days again under
  the setting as it is now is cut again when recordings lie around its
  time: at once for the days `raw\` still holds, later when the studio
  delivers older recordings once more. It gets a new name; the old one is
  gone. Without recordings its row stays as it is, and no run spends a cut
  on it. Not for a remainder of two hours or less: a report of the studio
  that moves a midnight by the hour of a clock change (section 3.3) must
  not bring a whole day back for the rest of that hour. An episode cut
  from what is left of
  its recordings may have a hole where the older ones are gone; it says so
  like any other.
- **Due.** An episode is cut as far as the recordings reach: up to its end,
  and not past the completeness mark set by the receiver (section 3.2) -
  every recording that ended before that instant has arrived. An episode
  that has ended is cut once all of it is there; one that is still running
  is cut in steps (section 4). Never when it has expired. Newest first, at
  most `max_episodes_per_run` per run.
- **Failure.** A failed cut is tried again after 5, 15, 60 and 240 minutes,
  then given up; `status` shows it. A recording that cannot be read counts as
  missing audio and gets a note.
- **Exclusion list** in the configuration, by show id or exact name. Unknown
  keys in the configuration are an error: a typing error must not publish a
  show that has to stay offline.
- **Master switch** off by default.

### 2.5 Where the data comes from

The run reads only the state: recordings with their studio file times, the
programme, the completeness mark. Who fills the state is a separate part:

- in operation: the receiver for the export of RASTATIME (section 3), which
  takes the studio file times from what RASTATIME sends, because a transfer
  does not keep them;
- for development: `dev-load` reads a folder of recordings (with the file
  times of this disk) and a programme file. It knows no day of the station,
  so its episodes expire by the clock alone (section 3.3).

### 2.6 Tests

The generated recordings carry a tone whose pitch tells the time: every
second has its own frequency. A test decodes a cut file and reads back which
second plays where, to a tenth of a second. So the tests show that a cut
holds the right audio, not only the right length.

The tests of the receiver deliver into an inbox folder the way the export
does (`.part` name, then renamed) and go through the whole run.

The script of the player is not run by pytest: that would need a JavaScript
engine, and nothing is installed for it. Instead:

- its functions that need no page (timeline, clock of the station, address,
  languages, choice of layout and colours, parts of the day, lengths, the
  clock times below a time line, the colour of a show) have
  a self-test page, `tests/web/selftest.html`, which runs in a browser and
  tells its result in the page and in its title;
- pytest reads the script, the page and the style sheet as text for what
  can be told that way: the same texts with the same placeholders in every
  language, no inline code, nothing loaded from elsewhere, text never set
  as markup, nothing kept in the browser; the layouts and colours of the
  configuration known to the script and the style sheet; every variable of
  the looks used, and named with its value in the template for stations;
- the page as a whole was tried by hand (section 5.7). No test looks at
  the page: that a layout is drawn right is seen by eye only.

Not covered by the test suite: running as a scheduled task, a real web
server in front of `public\`, and the export of RASTATIME itself - the
deliveries of the tests are made by `testdata` after the contract. All
three run in operation (section 3.7). Real recordings were cut in a
trial (section 3.6), not in the test suite.

## 3. Receiver for the RASTATIME export

The interface is the contract in [RASTAREWIND_EXPORT.md](RASTAREWIND_EXPORT.md)
(version 1, confirmed for both sides; the copy here stands at its
revision g of 17 December 2026). RASTATIME pushes its recording in
pieces - an hour each, or shorter
where the studio sets it so (section 3.9) -, one meta file per recording,
cue files and one data extract
by SFTP into the inbox. `receiver.receive` empties the inbox at the start of
every run; `export` reads and checks the two JSON files of the contract.

### 3.1 What is taken, and how

| Delivered | Taken when | Where it goes |
|---|---|---|
| audio part | its meta file is there, size and SHA-256 agree with it | `raw\`, and a row in the state with the file times of the studio from the meta file |
| cue file | the audio of its piece is in | `raw\` |
| data extract | it is what the contract describes, and newer than the last one | programme and day of the station into the state, the file into `extract\` |

- **Refused** means moved to `rejected\` and reported; the run then ends
  with exit code 1, once. Refused are: an audio part whose size or checksum
  differs from its meta file, a meta file or cue file that is not what the
  contract describes, and an extract with any broken entry. An extract is
  never half used: the episodes it does not name count as removed, so one
  wrong entry must not take the others down. An extract is also refused when
  an episode names a show that is not among its shows (the exclusion list by
  name could not be applied), and when it was made more than ten minutes
  ahead of this machine's clock: its day decides what expires, and expiry
  cannot be undone.
- **A show without a name** - RASTATIME allows one - is left out together
  with its episodes, with a warning in the log. There is nothing to list it
  under, and the exclusion list by name could not speak for it. The rest of
  the extract is used.
- **A schema version this program does not know** is not guessed at. Such a
  meta file stays in the inbox with its audio, nothing behind it counts as
  complete, and every run reports it. Such an extract is refused.
- **Uploads in progress** (`.part`) are not touched, and deleted when they
  are older than 24 hours. Audio whose meta file does not come, and a meta
  file whose audio does not come, wait 24 hours and are then refused.
- **Delivered twice.** The same file again (same checksum) is dropped.
  Another file under a name that is already here replaces the first, and the
  episodes over its time are cut again.
- **Delivered late.** A recording that arrives after later ones sends the
  episodes with a hole over its time back to be cut again. The new file has
  a new name.
- **Other formats** than MP3 are taken over, noted, and not cut.
- **Not ours.** Files that are not part of the export are left alone and
  counted in the log. An empty day folder is removed when its day lies ten
  days back.
- **A copy, not a rename.** A renamed file keeps its owner and the
  permissions it had in the inbox - those of the account that delivers. A
  copy belongs to this program and gets the permissions of the folder it is
  made in. The checksum is taken while copying. Order: the copy, the row,
  then the delivered audio is deleted, the meta file last - while the meta
  file lies in the inbox the part is not done, and the next run finishes it.
- The `history` of the extract is not read yet. The accepted extract is kept
  as a file for the stages that will need it.

### 3.2 When an hour is complete

What is said here of an hour holds for every piece of the recording, also
for one shorter than an hour (section 3.9).

The run cuts an episode once every recording that ended before the end of
the episode is here (one mark in the state). The contract leaves its own
mark to the sender (`delivered_until`, optional), so the order of the
delivery has to tell as well. RASTATIME delivers piece by piece, oldest
first, and inside a piece the audio parts, then their meta files, then the
cue file. So:

- a cue file is here - its piece and all pieces before it are complete;
- audio of a piece is here - all pieces before that piece are complete;
- the extract may say it itself (`delivered_until`, section 7 of the
  contract).

A piece without a cue file is therefore complete when the extract says so,
and without that word when the next piece has arrived, one piece later.
The mark only moves forward. It never passes
audio that still waits in the inbox, and never a piece that is not over on
this machine's clock. The extract is taken before the folders are listed,
and the folders newest day first: whatever the mark then speaks for was
delivered before the look at its folder.

The beginning of a piece as an instant comes from the name of a part (the
wall clock of the studio) and the UTC offset in its meta file; its end from
the length the meta file or the cue file states. No time zone database is
needed.

### 3.3 Expiry by the calendar of the station

An episode stays online on the day it began and on the `publish_days` days
after it (7: the day of the broadcast and seven more), counted in the time
of the station, and goes at the midnight that ends the last of them.

- **Where the days come from.** The times in the extract carry the UTC
  offset of the station. The date of `generated` in its own offset is the
  day of the station, the date of `starts` the day of an episode, and the
  next midnight after `generated`, with the same offset, the end of the
  station's day. A clock change lies hours after midnight, so that offset
  holds; an extract made on the day of a change before the change is
  corrected by the extract of the next hour, long before midnight.
- **Expiry does not wait for the studio.** From the last midnight RASTATIME
  reported, RASTAREWIND counts on in steps of 24 hours. With no word from
  the studio for days, episodes still go at midnight - an hour off across a
  clock change, until the next extract.
- **And by the clock, whatever was reported:** never later than
  `publish_days` plus one day and one hour after the episode began. The
  hour is for the day of a clock change, which is 25 hours long. This is
  the rule alone when no day is known (`dev-load`).
- The `window` of the extract is not used for expiry; it tells for which
  time the list of episodes is complete.

### 3.4 Points for the contract

What this side relies on, held against the export as released with
RASTATIME 1.16.0 (read in its source, and seen delivering: section 3.7).
None of the points changes version 1.

1. The receiver takes a delivered file out of the inbox right away, so the
   sender must not take a file that is no longer there for one that was not
   delivered. *Met:* the export keeps its own list of what it delivered and
   never lists the inbox.
2. The day of the station and of every episode is read from the UTC offsets
   of `generated` and `starts`. They have to be the offsets of the station,
   not UTC. *Met as long as RASTATIME has its time zone set;* without one it
   writes its times in UTC, and the days here would be UTC days.
3. `delivered_until` at the top of the extract (every recording that ended
   before it has been delivered) is used when it is there. *Not in
   release 1.16.0; in the contract since its revision of 12 December
   2026 - sections 5 and 7 of the copy here, which the document on the
   RASTATIME side has to follow.* Without it an hour that has no cue
   file counts as complete an hour later (section 3.2), and a long show
   without marks is an hour behind in the player while it is on air.
   As it is sent,
   it names the end of the hour just delivered, and the extract comes
   after the files of that hour. What this side relies on: the extract
   says so only when those files have arrived. A cue file for every hour,
   also one without marks, would do as well: the receiver reads it and
   takes its hour for complete (tried with the reader alone, not in a
   run).
4. A cue file exists only for an hour in which something started or ended.
   Such an hour is complete here when the next hour arrives.
5. The number of days the export looks back is a setting at the studio (1
   to 60, 7 unless changed). `publish_days` here should not be larger: an
   episode older than the window is no longer reported, so a change made to
   it at the studio - removed, moved - would not arrive, and it would stay
   online as it was until it expires. When that window is made longer, the
   export delivers again the recordings it still has of the older days.
   This side takes them like any late
   delivery (section 3.1) - and deletes them in the same run when they are
   older than `raw_retention_days`, which therefore has to be raised first
   ([OPERATION.md](OPERATION.md), section 10).
6. The export also hands on recordings named `.m4a`; the contract names
   mp3, aac, ogg and opus. Here an `.m4a` file is not part of the export:
   it is left in the inbox and counted in the log. To be settled between
   the two sides; the recorder writes MP3 today.

### 3.5 The inbox server

The inbox is an SFTP account on the OpenSSH server that comes with Windows.
Host, port, account and inbox path are handed to the studio directly and are
not written down in this repository. What the server is set up to do:

- one account may log in (`AllowUsers`), with an Ed25519 key only
  (`AuthenticationMethods publickey`, no passwords); the account belongs to
  no group and has a random password nobody knows;
- a session is SFTP inside the inbox folder and nothing else
  (`ChrootDirectory`, `ForceCommand internal-sftp -P remove,rmdir`): no
  shell, no forwarding, no deleting - the receiver deletes, the sender never;
- the key of the account lies outside its profile
  (`AuthorizedKeysFile __PROGRAMDATA__/ssh/authorized_keys/%u`), readable by
  SYSTEM and Administrators only;
- the data folder is closed to everyone but SYSTEM, Administrators and -
  where the scheduled task has one - the identity of that task (operation
  guide, section 5); the account may write in the inbox folder only; what
  the receiver takes over is a copy that the account has no permission on
  (section 3.1);
- the firewall rule for the port names the address of the studio.

Tried against the server over the loopback address with the OpenSSH client:
upload to a `.part` name, rename, rename over an existing file
(`posix-rename@openssh.com` is announced), names with a space; refused:
delete, rmdir, leaving the inbox, a shell, forwarding, a password, another
account, another key. Also tried that way: a generated delivery uploaded
through the server and taken over and published by a run; the files in
`raw\` then belong to the account of the run, not to the SFTP account.

Two things to know:

- Host keys made by hand with `ssh-keygen -A` carry a permission for the
  user who made them; the service then ends right after its start. The
  private host keys must belong to SYSTEM and be open to SYSTEM and
  Administrators only.
- A client built on libssh2 with the Windows crypto backend (the curl that
  comes with Git for Windows is one) cannot connect to a server that offers
  only an Ed25519 host key: the key exchange fails.

### 3.6 What real recordings showed

One day of real hour recordings (24 hours in 25 files, one hour broken by a
restart) was delivered into a trial inbox the way the export would deliver
it and cut by a run. The upload to the development machine had not kept
the file times, so the meta files of the trial were made from the cue
files and the counted durations.

- MP3, 128 kbit/s constant bitrate, 44.1 kHz stereo, no length header. A
  full hour holds 3600.0 seconds of audio, give or take 0.15. Adjoining
  hours lie within 0.15 seconds of each other and are joined without
  trimming; the restart left a hole of about three seconds, which the
  episode over it reports.
- 25 recordings (1.3 GB) were copied and checked in 4 seconds; 23 episodes,
  two of them five hours long, were cut in 74 seconds.
- **Every hour file begins with a new encoder.** Its first 25 milliseconds
  or so (about 1105 samples) are the lead-in of the encoder, near silence. A
  player that plays the hour file alone skips them; where the file is
  appended to the hour before, they sit in the middle of the episode. No
  audio is lost at the join, a short silence is added - at every hour
  boundary inside an episode. Copying frames cannot take it out: an MP3
  frame is 26 milliseconds long, and neighbouring frames lean on each
  other. **Decided: it stays for now.** Episodes are joined by copying, as
  before. The ways out, should it disturb, none of them built: encode a
  short bridge around every join anew (much work, easy to get wrong);
  encode whole episodes anew (a loss in quality, more computing time); or
  the recorder at the studio keeps one encoder running across the hour,
  which is a question to the RASTATIME side.
- The offsets of the parts in the cue files are whole seconds. They cannot
  place a recording; the file times in the meta file can.
- The cue files of that day carry `start` marks of tracks and no `end`
  marks. That matters for the sections of a later stage, not for the cut.

### 3.7 What the real export showed

RASTATIME 1.16.0 at a studio delivering into the inbox of section 3.5, a
run every five minutes:

- The export does what the contract says. Names, keys and times are as
  written down; the times carry the offset of the station. The first
  delivery is the whole window, and one run takes it over.
- Because the export delivers every hour once only, the first contact is
  worth a rehearsal on a copy of the inbox before the task is allowed to
  empty the real one.
- A finished hour arrives about three minutes after the hour and is taken
  by the next run.
- Where two recordings meet, an episode may have a hole below a second.
- A studio may change its bit rate. An episode cut across the change holds
  both rates; joining by copying does not mind. Not examined: how exactly
  browsers jump inside such a file.

### 3.8 Pictures of shows and tracks

RASTATIME keeps a picture per show and a cover per track. The addition
to the contract that brings them here is
[RASTAREWIND_EXPORT_PICTURES.md](RASTAREWIND_EXPORT_PICTURES.md), proposed
from this side. This side is built (`rastarewind/pictures.py`, and the
receiver); RASTATIME sends the pictures of shows and the logo. Covers of
tracks are a switch at the studio; here they are kept and not shown yet.

- **A picture is called after its content** (SHA-256 and the extension),
  so it needs no meta file and never changes under its name. The receiver
  takes one when the name has that form, the content has that checksum,
  ffprobe finds a picture of the kind the extension tells, the file has at
  most 2 MB and no side is longer than 8192 pixels. Anything else is
  refused the way a recording is: moved aside, reported, exit code 1.
- **Pictures are taken before the extract** in a run, because the export
  sends them before the extract that names them. A named picture that is
  not there is no picture, and the next run looks again.
- **A delivered file is never served.** A picture is a file of others
  that a browser will decode; so the player gets a file ffmpeg made -
  decoded and encoded anew, at most 512 pixels, without what was embedded.
  JPEG, or PNG where the picture can be seen through; both encoders are in
  every ffmpeg, which WebP is not. One size for now: it serves the lock
  screen and the block that tells about an episode.
- **Seen through is asked of the picture, not of its format.** A format
  that could say where one sees through - a palette, a fourth channel -
  mostly comes with a picture that uses none of it. So the picture is
  decoded in the size the player gets, and only where a point lets
  something through it stays a PNG: with all its colours and that
  channel, never with a palette, because ffmpeg writes a palette of its
  own, with grain. Everything else becomes a JPEG in which every point
  keeps its own colour: pictures of shows are mostly drawings and
  lettering, where colour kept at half the points shows at the edges
  ("What a real delivery showed", below, has the figures).
- **A file made with a palette is made anew.** That is what the program
  wrote at first for a picture that came with one. Such a file
  is known by its header; until the new one is there it stays the
  picture, then it goes. Where the new file has the same name - a picture
  with a palette that is seen through - and the web server is sending the
  old one at that moment, the next run tries again; nothing is refused
  for it.
- **The made file lies in `public\img\`** under the first half of the
  checksum and its size, so a browser may keep it for good, and outside
  the names the sweep of the public folder looks at. The delivered files
  lie in `pictures\` in the data folder.
- **Named in the state like the colours:** one stored value with the
  picture of every show, one with that of the station, one with the
  covers of tracks. No table, no new layout; a program from before passes
  them over.
- **`programme.json` names a picture only when its file is there.** The
  player shows the picture of the show of the chosen episode beside what
  is said about it, cut to a square, and hands it to the lock screen of a
  phone. A picture that does not load is taken out of the page.
- **Where a show has no picture, the logo of the station stands in its
  place** - beside what is said about the episode, in the stage and on
  the lock screen, and also where the picture of a show does not load.
  At first it stood on the lock screen only. The script asks in one
  place which pictures may stand for an episode, in the order they are
  tried, and each of the three places takes the next one when one
  fails. A logo is seldom a square and must not lose its edges: it is
  shown whole in the square of the picture (`object-fit: contain`),
  without rounded corners, and beside the text it begins at the top.
  The square stays, so an opened episode is as high with a logo as
  with a picture. In the stage the logo stands also before an episode
  is chosen: the place of the picture is there from the start, and the
  script asks then for what stands for the station alone. The other two
  layouts have no controls on the page until an episode is chosen, and
  they were not brought forward for the logo - in the schedule layout
  they would lie over a part of the list from the start. Not chosen: a
  logo in the head of the player - on a website it would stand below
  the logo of the website.
- **The station may name its logo in the configuration**
  (`station_logo`), and that one comes before the delivered one: a
  station can choose it here, and one that gets no pictures delivered
  has a logo all the same. The file goes the way of a delivered
  picture - checked by ffprobe against its extension, made anew by
  ffmpeg, called after its content - but it is no delivery: it never
  lies among the delivered pictures, and one that cannot be used is not
  moved aside. It is said by every run, like a style sheet that cannot
  be read, and the logo from before stays. The state keeps the name the
  content gave it (`station_logo`), next to the name the studio
  delivered; both made files are kept, so taking the key away brings
  the delivered logo back with the next run. No SVG: ffmpeg does not
  draw it, and a browser would run what such a file may carry.
- **In the stage layout the picture also stands in the stage,** at the
  end of the row with the name: a square as high
  as the name and its lines (4.9 em, 78 px), so the stage is as high with
  a picture as without - nothing jumps when an episode is chosen. A show
  without a picture loses no room: the picture has a column only when it
  is there. Where the player is narrow the picture is smaller, as large
  as the play button there (57 px); at first the narrow stage showed
  none, to leave the room to the name.
  The other layouts stay as they are: their bars are small, and the
  opened episode is where the picture is.
- **No pictures in the rows of the lists:** a
  picture belongs to the episode that has been opened, and the rows stay
  what they are - time, name, length. Not chosen: a small picture in
  every row, which would have made each of the three layouts another
  one and fetched a picture for every entry of a day.
- **Covers of tracks are kept and not shown.** The extract names them in
  `history`, which is not read otherwise yet; they are kept as long as
  they are named, for the stage that shows what was played.
- **Going:** what was made from a picture goes with the run in which no
  show names it any more; the delivered file a day after it came, if
  nothing names it - a picture arrives before the extract that names it.
- **A tool that does not answer is not a bad picture:** the picture waits.
  One that ffmpeg cannot make smaller is moved aside and said once.

Tried: the tests (`tests/test_pictures.py`) with pictures made by ffmpeg -
taken, refused for each reason, made smaller and never larger, a logo
that keeps being seen through, a comment in a file that is not in what
was made of it, a picture that comes after its extract, pictures nobody
names - and with pictures with a palette, written by hand: one that
becomes a JPEG whose plain areas stay plain, one that is seen through
and stays a PNG without a palette, a file made with a palette before
that is made anew, and one that cannot be replaced at that moment. A
generated delivery with pictures (`testdata --inbox --pictures`)
through a whole run, and the player with it in one browser of the
Chromium family: the three layouts, wide and at 375 px, and the picture
in what the page tells the system for the lock screen. The logo of the
configuration: the tests - made like a delivered picture and never among
the delivered ones, before the delivered logo and gone again when the key
goes, replaced, refused for each reason with the logo from before staying
- and, in the same browser, the same delivery with a logo wider than high
(900 x 360): a show without a picture showed it whole in the three
layouts, in the stage layout also at 375 px and in the dark colours, and
so did a show whose picture had been taken away from the server; a show
with a picture showed its own. The stage before an episode was chosen
showed the logo as well, wide and at 375 px in the dark colours, and was
as high then as with an episode; the other two layouts asked for no
picture before one was chosen. **Not tried:** WebP (the tests make JPEG
and PNG); a cover of a track from RASTATIME; the lock screen of a real
phone; other browsers.

**What a real delivery showed:**

- The pictures of shows are square, 600 to 1500 pixels a side, and shows
  share pictures. The logo of a station may be wider than high, and the
  only picture with whole areas that are seen through.
- Most PNG files come with a palette. Taken for "can be seen through",
  such a picture stayed PNG, and ffmpeg wrote the smaller picture with a
  palette of its own - grain in plain areas, coloured fringes at edges:
  21 to 29 dB against the delivered picture made smaller without a
  palette. Hardly seen at the size of the page, seen at full size.
- Made as the rules above say, the same pictures reach 36 to 41 dB as
  JPEG - with colour at half the points it would have been 29 to 34 - and
  take a third less room. A PNG with all colours for every picture would
  have been exact and taken almost three times as much.
- The web server answers a made file with its type; the folder of the
  delivered files answers 404.

### 3.9 Pieces shorter than an hour

Revision g of the contract (17 December 2026, proposed by RASTATIME): the
studio can split its recording every 30, 15 or 10 minutes instead of every
hour, and delivers each piece a few minutes after it ended. A studio
keeps the hour until the revision has been confirmed to it.

- **Names.** A piece is named after its beginning on the clock of the
  studio, `<day> <HH>-<MM>`; a whole hour is `<HH>-00` as before. A name is
  a recording when a piece of one of the four lengths can begin at its
  minute (00, 10, 15, 20, 30, 40, 45, 50); any other name is not part of
  the export and is left alone.
- **Length.** The name does not tell it. The meta file of every audio part
  and the cue file do (`segment_minutes`); a file that says nothing - an
  export from before the revision - speaks of an hour. The length may
  change from one piece to the next, at a full hour.
- **What the length is needed for:** the completeness mark (section 3.2). A
  cue file completes its piece up to its beginning plus its length; the
  audio of a piece completes everything before the beginning of that piece.
  The audio itself is placed by its file times, as ever (section 2.1), and
  cut the same: an episode is joined from as many pieces as it lies across.
- **A piece that tells nothing.** A length that is none of the four, a name
  at which no piece of the stated length begins (a quarter-hour name with a
  meta file that says nothing, so an hour), a part opened outside the piece
  of its name: the part is taken all the same - its audio is what it is -
  and a line in the log says that name, length and creation time do not go
  together. The mark is then moved by the next piece or by the extract. A
  cue file with a length nobody knows is taken and tells no end.
- **`segment_start` is not read.** The contract fills it from the name, and
  in the hour the autumn clock change repeats it names the earlier pass
  also for a part of the later one. Name and UTC offset of the creation
  time tell both passes apart.
- **A running episode** (section 4.1) is published again whenever ten
  minutes more have arrived. With pieces of ten minutes that is a new file
  every ten minutes and up to six replaced files online at a time.
- **The join.** Every file of the recorder begins with the lead-in of a new
  encoder (section 3.6). If that holds for every piece, the short silence
  comes at every join of two pieces - up to six times an hour instead of
  once. Not measured: no real piece shorter than an hour has been seen.
- **An older receiver** would take such a delivery badly: it knows the
  names of whole hours only, leaves the others in the inbox, and takes the
  cue file of the first piece of an hour for the whole hour - episodes
  would be cut before their audio is there. Hence the order: update the
  operation first, confirm the revision then
  ([OPERATION.md](OPERATION.md), section 10).

Tried with generated recordings only: the names and lengths in the tests of
the receiver, and two hours delivered in pieces of 15 and of 10 minutes,
with a restart of the recorder, cut and listened into at every join
(`pytest -m slow`). Not tried: a delivery of the real export.

### 3.10 What is planned for the days ahead

The extract ends at the moment it is made. For the programme of the days
ahead (section 5.17) and the dates of the shows a listener has marked
(section 5.15) the receiver reads one more key of it, `upcoming`: the
episodes that are planned from that moment up to an instant the studio
names. The key is this side's proposal for a revision
h of the contract
([RASTAREWIND_EXPORT_UPCOMING.md](RASTAREWIND_EXPORT_UPCOMING.md)); the
version stays 1, and a studio that does not send it changes nothing.

- **Read with patience** (`export._upcoming`). The episodes of the window
  are refused as a whole when one entry is wrong: what the list does not
  name counts as removed, and files are cut from it. Nothing is cut from
  a date. So an entry that cannot be read is left out - counted, and said
  in the log as a warning - and the others count; a key that is not what
  the addition describes counts as missing. Nothing in it makes the
  receiver refuse an extract.
- **One list only.** An entry whose id is among the episodes of the
  window is left out, and so is one whose show came without a name. What
  the state knows as begun is never told as a date either, whatever a
  list says that is older than the programme.
- **Kept as the latest extract says it** (`Store.set_upcoming`): a table
  `upcoming`, emptied and filled anew with every accepted extract, and
  the instant up to which the studio has looked as a single value. An
  extract without the key ends the dates. The table is no new layout of
  the state file (section 1).
- **Nothing else waits for it.** Completeness, cutting and expiry do not
  read the table.

Tried with generated deliveries only (`testdata --days-ahead`): the tests
of `export`, `store` and `receiver`, and runs over a delivery with 30 days
ahead. Not tried: a delivery of the real export - the studio side is not
built.

### 3.11 The type of a show

A station wants shows of a kind kept out of the list of the shows the
player has (section 5.17) - repeats above all -, and a name does not say
what kind a show is. The studio knows it: every show has a show type
there. The receiver reads one more key of a show in the extract, `type`,
with the code and the name of that type. The key is this side's proposal
for a revision i of the contract
([RASTAREWIND_EXPORT_SHOW_TYPE.md](RASTAREWIND_EXPORT_SHOW_TYPE.md)); the
version stays 1, and a studio that does not send it changes nothing.

- **Read with patience** (`export.kind_of`): an object with a word under
  `code`, under `name`, or both, each cut at 64 characters. Anything
  else - no object, no word, a control character - counts as no type.
  Nothing in it makes the receiver refuse an extract.
- **Kept like the colours** (`Store.show_types`): one value of the
  state, the types by the number of the show, written anew for the shows
  an extract reports. A show reported without a type has none from then
  on. A column would have been a new layout of the state file
  (section 1).
- **Asked in one place.** The configuration names types (`[shows]`), by
  code or by name; `Shows.listing` compares both without regard to upper
  and lower case and says where a show stands in the view of the shows.
  The documents of the player and the notifications ask it
  (sections 5.17 and 5.16). Cutting, publishing, expiry and counting do
  not read the type.
- **Not handed on.** The page gets the answer - the key `list` of a show
  (section 5.2) -, not the type.

Why the station names the types, and the extract does not say "this is a
repeat": the studio has such a mark for its own figures, but what a
station wants out of the list is its choice - repeats here, the shows of
a partner there -, and a list of types says it for every kind at once.

Tried with the tests of `export`, `store`, `receiver`, `player` and
`push`. Seen with the real export, once the studio sent the key: its
extract brought a type for nearly every show, code and name as proposed,
and the receiver kept them. Not tried there: a type that is renamed or
taken away at the studio.

## 4. An episode that is still on air

RASTATIME delivers a recording when its hour is over. If an episode were
published only when it has ended, the first minute of a two-hour show could
be heard more than two hours later. Two layers change that; the first is
built.

### 4.1 Layer 1: plain MP3, piece by piece - built

An episode that is still running is published as far as the recordings
reach, and published again, longer, as more arrives.

- **How far.** Up to the completeness mark (section 3.2), never past the end
  of the episode or the clock of this machine. What is not there yet does
  not count as missing audio.
- **When.** A first cut once ten minutes of the episode are there; a new one
  when ten minutes more have arrived, or when the episode is complete. With
  a delivery every hour that is one cut per finished hour; with shorter
  pieces (section 3.9) one per piece.
- **A new file every time,** under a new random name. The publication row
  and the entry for the replaced file change in one transaction.
- **The replaced file stays for 60 minutes:** somebody may be listening to
  it, and a browser fetches a file piece by piece. Then the run deletes it.
  When the episode goes offline - switch, exclusion list, removed at the
  studio, expired - its replaced files go in the same run. Taking down has
  no grace period.
- **A longer cut that fails** leaves the shorter one online and is tried
  again after 5, 15, 60 and 240 minutes, like any cut.
- **No audio so far** is not final: the episode is tried again when more has
  arrived.
- **The player** marks the episode ("On air - available up to 16:00"), draws
  on the timeline how much of it is there, and at the end of the file says
  that more will follow. It then asks for the programme once a minute; when
  the longer cut is listed it goes on by itself where the shorter one ended
  (section 5.5).
- **Over on air, and the last piece has not come:** that is so for minutes
  after every such episode, and for as long as a delivery fails. The
  episode is not on air then, and the player does not say so: from the end
  the programme gives, the mark is "Available up to 16:00 - the rest
  follows soon", and the word at the end of the file "The rest follows
  soon." The page looks at its clock for that every two seconds, so the
  word changes without the programme being read again - and when the
  programme was read in the moment between, the list is drawn again for it.
  Tried in one browser (Chromium engine) with a programme written by hand:
  an episode on air, one that was over, one whose end came while the page
  was open, and the word of the player at the end of what was there.

How far behind the broadcast: the hour has to end, RASTATIME has to deliver
it, a run has to cut it - up to about an hour, plus minutes. An hour without
a cue file is complete here an hour later still (section 3.4, point 3).
With pieces of 30, 15 or 10 minutes it is the piece that has to end: up to
its length, plus the same minutes.

`status` shows how far a running episode is published and how many replaced
files are still online.

### 4.2 Layer 2: near live - decided, not built

The server records the public stream of the station and offers the running
episode as HLS with AAC audio: natively where a browser plays HLS itself,
through a single-file library where it does not, and not at all where
neither works - layer 1 is always there. When the episode is over, the cut
from the studio recordings replaces the stream version. A stage of its own,
after the basis has run in operation: it brings a permanently running
process and a third-party library, and what browsers play has to be checked
against current documentation and real devices first.

The exclusion list holds for both layers. `programme.json` allows several
sources per episode from the start (section 5.2), so that layer 2 is an
addition and not a rebuild.

Order of the stages: receiver, player with layer 1 and the looks of the
station with three layouts (section 5.9) are built. Next comes embedding by
a script (section 5.10); sections and layer 2 follow later.

## 5. The player

### 5.1 Static files

In `public\`, next to the published episodes:

| File | What it is |
|---|---|
| `index.html` | the page: one element, no text of its own |
| `player.js` | the whole player, one plain script |
| `player.css` | its looks, for every layout and both sets of colours; everything a station may set is a variable |
| `embed.js` | for a website: puts the player into a page of it (section 5.10) |
| `lead.js` | leads from the card of an episode on to the player (section 5.21) |
| `theme.css` | the looks of the station (setting `theme_css`), empty by default |
| `*.woff2`, `*.woff` | font files of the station, where it has any (section 5.9) |
| `programme.json` | what is online - written by the run |
| `upcoming.json` | what is planned for the days ahead, for the favourites - written by the run where the studio tells it and the app is on (section 5.15) |
| `e\<id>.html` | the cards of the episodes: what a link looks like where links are shown as cards - written by the run where `public_base_url` is set (section 5.21) |
| `manifest.json`, `app\icon-*.png` | the player as an app, where the configuration asks for it (section 5.12) |
| `favicon.png` | the symbol in the tab of a browser, with the app or where the configuration names a picture for it (section 5.12) |

The first five come out of the package (`rastarewind/web/`) and are put
into `public\` by every run; a file that is already right is not touched.
The run writes the layout and the colours of the configuration into the
page and into `embed.js`, and for how long the player goes on by itself
(section 5.13); into the head of the page it writes what the station is,
for those that show a link as a card (section 5.21). Both name script
and style sheets with a short
checksum of the five files as they come out of the package and of the
style sheet of the station (`player.js?v=...`), so that a browser never
runs an old script with a new page. Nothing on the server answers
questions: any web server that hands out files will do, also one on
another machine.

What the page does not do, and why it cannot:

- A content security policy in the page allows scripts, styles, fonts,
  audio and requests from its own address only, and no inline code. Nothing
  is loaded from elsewhere - no font, no library, no counter.
- No cookie, no statistics. What a listener hears is known to the web
  server's log and to nobody else. Nothing is kept in the browser -
  but for the favourite shows and for where the listener stopped, where
  a station switches the app on (sections 5.12 and 5.18) -, and nothing
  of a listener reaches the server - but for the device of one who asks
  for notifications (section 5.16).
- Search engines are asked not to list the page (`noindex`); a link to the
  station's website is followed without telling where it came from.
- Everything shown is set as text, never as markup. Descriptions from
  RASTATIME are cleaned on the way into `programme.json` as well: tags
  taken out, entities resolved, line breaks kept; a web address is passed
  on only when it is http or https.

Written for the browsers of about 2018 and later: no syntax that needs
translating, and a fallback where a feature may be missing (clock by the
zone name, clipboard, media keys). The narrow form of the player asks for
the player's own width, which browsers can do since about 2023; an older
one gets the same rules by the width of the window.

### 5.2 `programme.json`

```json
{
  "format": 1,
  "updated": "2026-06-05T12:10:00.000Z",
  "station": {"name": "Example Radio", "timezone": "Europe/Berlin", "picture": null},
  "language": "en",
  "shows": {
    "3": {"name": "Morning Show", "description": "...", "genre": "...",
          "url": "https://example.org/morning", "colour": "c2410c",
          "picture": "img/9f2c41d09f2c41d09f2c41d09f2c41d0-512.jpg"}
  },
  "episodes": [
    {
      "id": 4711,
      "show": "3",
      "day": "2026-06-05",
      "starts": "2026-06-05T06:00:00.000Z",
      "ends": "2026-06-05T08:00:00.000Z",
      "offset": 120,
      "description": "...",
      "until": "2026-06-12T22:00:00.000Z",
      "sources": [
        {
          "type": "audio/mpeg",
          "file": "0f3a...c1.mp3",
          "duration": 7190.4,
          "bytes": 115046400,
          "covered": "2026-06-05T08:00:00.000Z",
          "timeline": [{"t": 0.0, "pos": 0.0, "len": 3600.0},
                       {"t": 3609.6, "pos": 3600.0, "len": 3590.4}]
        }
      ]
    }
  ]
}
```

- **Listed** are the episodes that are online, and those of the last hours
  that are not online yet but will be - the player shows them as "Available
  soon", without a file. An episode waits in the list for at most three
  hours after its end; one that has no audio at all, or whose cut has
  failed for good, is not listed.
- **Not listed,** whatever the state says: anything while the master switch
  is off, an episode of an excluded show, an expired one. The list is made
  from the same rules as the removal, asked again. The player on its part
  does not offer an episode past its `until`, even from a list it still
  holds.
- `day` is the calendar day of the station on which the episode began, as
  RASTATIME reported it; `offset` the minutes the station's clock was ahead
  of UTC at that moment.
- `covered` is the instant up to which the file holds the episode: its end,
  or less while it is still running. `timeline` maps the episode to the
  file: `len` seconds of audio that began `t` seconds after the start of
  the episode lie at `pos` seconds in the file. Between two entries the
  recording has a hole.
- `file` is a name next to `programme.json`, not an address, so the folder
  can be served from anywhere. `sources` is a list: the player takes the
  first entry whose type the browser plays.
- `colour` of a show is the colour it has in the calendar of RASTATIME: six
  hex digits in lower case, or `null` where the extract names none or
  something else than a colour. The key came later and the `format` stayed
  1: a player that does not know the key passes it over, and one that
  finds none draws the entry plain (section 5.9).
- `picture` of a show and of the station is the path of a file this
  program made, next to the document like the audio, or `null`: no
  picture named, not delivered yet, or refused (section 3.8). That of
  the station is the logo the configuration names, or else the one the
  studio delivered. Added the same way as `colour`. The script takes a
  value only when it has the form of such a path.
- `cards`, where the episodes have cards (section 5.21): the folder they
  lie in, next to this document. Added the same way. The script takes
  the value only when it has the form of such a folder.
- `list` of a show, where the station keeps it out of the view of the
  shows (section 5.17): `"search"` - not in the list, found by its
  search - or `"none"`. A show like the others has no such key. Added
  the same way, and `upcoming.json` carries it too. The script takes
  the two words and nothing else (`listingOf`).
- The file is written under another name and moved into place, and only
  when it says something new (`updated` then tells when). The public folder
  holds nothing that tells more than the page shows.

A player that meets a `format` it does not know says that the page is out
of date instead of guessing.

### 5.3 Time

The listener sees the clock of the station, not seconds into a file: the
time line runs from the start to the end of the episode by the schedule,
the position is a time of day, and a hole is a hole on the line. The
positions in the file come from `timeline`.

The clock is that of the station wherever the listener sits: by the name of
its time zone where the browser knows it (right across a clock change),
otherwise by the `offset` of the episode, otherwise by the listener's own
clock. Days are named with the month as a word; "6/5" is read two ways.

Jumping into a hole lands on the next audio and says so. Playing across a
hole says how much is missing. A join of two hour recordings is not a hole.

### 5.4 The address

`#e=<episode>&t=<seconds>` names an episode and a moment in it, counted from
its start by the schedule. The number is the id of the episode in RASTATIME:
it stays the same when the episode is cut again and its file gets a new
name. The page keeps its address up to date when an episode is chosen, at a
jump and at a pause; a button copies a link to the current moment, or hands
it to the share menu of a phone (section 5.21). A link to an episode that
has gone says so.

A link that is followed starts what it names: the link that opened the page,
and a link followed in the open page (at first the episode stood at its
moment and waited). The browser has the last word. Many let a page play only
after a click in it - a link out of a message or from another website is the
usual case, and one family of browsers never starts without a touch - and
there the episode waits as it did before, the button to play in sight.
Loading the page again, or coming back to it in the history, starts nothing:
the page keeps the moment somebody listens to in its own address, and would
otherwise begin to play at every reload. Where a page of a website holds
several players, the first one starts.

The page of the player reads one more word of its address: `?show=<name>`
opens that show among the shows (section 5.20).

### 5.5 What changes while somebody listens

The page reads `programme.json` again every two minutes (every minute while
it waits for the next part of a running episode), and when it comes back to
the front.

- **The episode has gone** (taken down, expired): playing stops, the page
  says that it is no longer available.
- **A longer cut is listed** for the episode that plays: what plays is left
  alone. The page changes over at the end of the file, at a jump, while
  paused - and when the file it plays goes.
- **The file has played to its end** and nothing more of the episode is
  listed: the page goes on with the episode that was broadcast next
  (section 5.13).
- **The file fails.** The browser reports an error, or it does not: asked
  for a part of a file that is gone, a browser may wait for ever without a
  word (seen with the Chromium engine: no error after the server refused the
  range). So when nothing has played for ten seconds although it should,
  the page asks the server for the head of the file. Gone or empty - a file
  that could not be deleted is emptied (section 2.4): the programme is read
  again and playing goes on with the file it names, at the same moment of
  the episode. Still there: the line is slow and the browser is left to it;
  after three such looks the file is loaded afresh, once.

### 5.6 On a website, languages, colours

- **Embedding** is by iframe: the address of the player as its source. The
  page fills the frame, the controls stay at its lower edge - in the stage
  layout at its upper one. Inside a frame
  a button opens the player in a window of its own. A link copied in the
  frame leads to the player itself, not to the page that embeds it; the
  embedding page decides the height. Embedding by a script solves both
  (section 5.10).
- **Languages:** English and German. Asked in this order: `?lang=` in the
  address (for the embedding page), the languages of the browser, the
  setting `language`, English. Texts from RASTATIME are shown as they are.
- **Layout and colours:** the settings `layout` and `scheme` say how the
  player lays itself out and whether it is light or dark. A page that
  embeds it may ask for something else: `?layout=`, `?scheme=`. Asked in
  this order: the address, the element in the page (written by the run from
  the settings), then `schedule` and `light`.
- **The looks** are variables in `player.css`. A station sets its own in a
  style sheet, named by `theme_css`; the run copies it into `public\` as
  `theme.css`. A file that cannot be read is reported and the looks that
  are there stay. Section 5.9 says what can be set, and why this way.

### 5.7 What was tried, and what was not

Tried by hand in one browser (Chromium engine, version 156; desktop width
and an emulated phone width), against the development server, with
generated recordings delivered the way the export does:

- the list by day, descriptions, the link to the show, "available until";
- playing, pausing, jumping by the line and by the buttons, a link to a
  moment opened afresh, German by `?lang=de`, the page inside an iframe;
- a hole: drawn on the line, announced when played across, jumped over;
- an episode still on air: playing to the end of the file, the word that
  more follows, a delivery of the next hour, the page going on by itself;
- an episode taken down while it played;
- a file replaced and gone while it played: the page went on with the new
  one after about twelve seconds.

Not tried: Firefox, Safari, any real phone or tablet, a screen reader, a
real web server in front of the folder, real recordings in the player, the
page inside the station's own website. Copying a link to the clipboard was
refused by the trial browser; the page then shows the link, which is what
was seen. The self-test of the script (section 2.6) passed in the same
browser.

Since then, with real recordings behind a real web server (Caddy):

- the page and a five-hour episode on the development server: listening,
  and a jump across a join of two hour recordings;
- the public address, asked without a browser: content types, ranges, the
  end of a file, a name that does not exist;
- the public address in a second browser of the same family, without a
  window: the script runs and lists days and episodes;
- on a phone: listening and jumping in the time line.

Still not tried: Firefox, Safari, a screen reader.

The looks (section 5.9) were tried by hand on the development server, with
an invented programme and test tones, in two browsers of the same family
(Chromium engine; one with a window, one without a window, by pictures of
the page):

- both layouts, light and dark, with the colours of the player and with a
  style sheet of a station that changes colours, type, spacing, rounding
  and width;
- the widths of a phone (360 to 390 pixels), one in between (520) and a
  desktop; the page inside a frame, also a narrow one;
- the schedule: stepping through the days by pointer and by keyboard,
  today and yesterday, the parts of the day, an episode that waits and one
  that is still on air, playing, pausing, a link to a moment;
- `scheme = "auto"`: the page followed the device when that changed;
- font files next to the style sheet: copied, served, loaded by the page,
  and gone again with the style sheet. They were a system font under
  another name, not a real web font.

Not tried of the looks: Firefox and Safari; the rules for a browser that
cannot ask for the width of the player (no browser at hand needed them - a
test only keeps them equal to the others); a real phone; a screen reader.

The stage layout was tried the same way - development server, invented
programme with invented colours of the shows, test tones, the style sheet
of a station - in one browser with a window (Chromium engine) and by
pictures of the page from a second of the same family:

- the stage before an episode is chosen and with one: playing, pausing,
  jumping, the time of day riding above the handle, the clock times below
  the line, a link to a moment opened afresh;
- the stage as high for a long name as for a short one, with and without a
  line of description, empty and chosen: 282 pixels high on a desktop, 222
  in the narrow form, which is about a quarter of a phone's screen;
- staying at the top while the list moves, and not staying in a window less
  than 520 pixels high;
- light and dark; the width of a phone (375 pixels) by emulation; the page
  inside a frame;
- the tiles and the cards by keyboard: the pressed tile and the chosen
  episode keep the focus;
- a show without a colour, an episode that waits and one that is still on
  air;
- the other two layouts once more, since they share the script.

With a copy of the programme a station had online and the colours of its
shows as the delivered extract names them: every day drawn, nothing sticking
out at the width of a desktop or of a phone, a name of a show on two lines
at most, the stage of one height for every episode tried. Nothing was played
there: the copy holds no audio. From the inbox to the stripe, the way of a
colour was gone once with generated deliveries.

Not tried by hand of the stage: Firefox, Safari, a real phone - on one, the
address bar of the browser comes and goes while the stage stays - and a
screen reader. Listened to in the stage on a public page: on a phone and
on a desktop computer.

The colours in the list and in the schedule were looked at with the same
invented programme, in the same two browsers: light and dark, wide and at
the width of a phone (375 pixels, by emulation); a show without a colour
and one whose colour cannot be read; the chosen episode in both; the stage
once more, which now gets its stripe the same way. Nothing was played for
it: what plays did not change.

The lower stage, the times without a nought and the cards that say when
and what were tried with an invented programme - shows at
hours of one digit and of two, a name too long for one line, descriptions,
pictures, an episode still on air - on the development server, in one
browser with a window (Chromium engine), at 800 and at 375 pixels by
emulation, and as a part of the page of another website 360 pixels wide:
the heights named above, measured empty and with an episode; the clock on
the row of the times, at the start, in the middle and at the end of the
line, and the times it stands on out of sight; a card before and after it
is chosen; the picture in the narrow stage; a notice among the buttons
and, narrow, below them; the list wide and narrow, the schedule. An
episode was started and paused; nothing was listened to. With a copy of
the programme a station had online and of its pictures, without audio:
every time written the new way, nothing sticking out at 800 and at 375
pixels, the stage of one height for each episode chosen, and the length
first in what opens. Not tried:
another browser, a real phone, a screen reader, and a finger on the
handle - which covers the clock, now that it rides below.

**The link that starts** (section 5.4) was tried by hand, with generated
recordings, in one browser of the Chromium family
that lets every page play without a click: a link followed from another
page played at its moment; the same address loaded again stood at the
moment and waited; a link followed in the open page changed the episode
and played, and one to another moment of a paused episode went there and
played; a page opened without a link chose nothing; a player taken in by
the script played from the link in the address of the page around it, and
left the title of that page alone; of two players in one page the first
played and the second only went to the moment. The refusal of a browser
was put on, not met: with a start that is refused the episode waited at
its moment, the button to play in sight. Not tried: a browser that
refuses by itself, a link out of a message, another family of browsers, a
phone - so where a link really starts, and where it only opens, is not
known from a trial.

### 5.8 The development server

`python -m rastarewind.devserver` serves the public folder to this machine
only (127.0.0.1) and answers range requests, which the web server that comes
with Python does not - without them a browser cannot jump inside a file.
`/embed-test` shows the player inside an iframe, `/embed-script-test`
inside a page that takes it in by a script and has rules of its own for
everything the player is made of. With `--allow-origin` the server lets a
page at another address fetch from it, so that page and player can stand
at two addresses as in real life. Started with the configuration of a
station that sends notifications, it also answers what the page sends for
their service (section 5.16), which in operation the web server passes
on. It is a tool for the developer's desk and no part of the operation.

### 5.9 Looks of the station

Two wishes of a station in operation: to set everything about the
looks of the player - all colours, fonts, sizes, spacing, the best width -
and to put the player into a page by a script, not only in a frame. The
second decides how the first has to be built, so both were decided
together. Both are built; the script is section 5.10.

**Layouts**

The station saw three drafts and wanted all of them to choose from. They
are built, chosen by the setting `layout`:

- `schedule`, the default: one day at a time, stepped through by two
  arrows - and by weeks and a sheet of the days once there are more than
  eight (section 5.11); the day is named in full and, where that is true,
  as today or yesterday by the clock of the station. The episodes stand along a rail of
  the day under four headings - night until 6, morning until 12, afternoon
  until 18, evening - by the hour an episode begins, each with its
  beginning, its name and its length. The controls float above the lower
  edge: the time line, below it play, the name with clock and end, the
  jumps, the link.
- `list`: the days as a row of buttons; every episode with beginning and
  end, name, one line of its description and its length; the controls in a
  bar at the lower edge.
- `stage`: the controls large at the top - a big play button, the day and
  the time span, the name of the show, a line of its description, the time
  line, the jumps, the volume, the link. Below it the days as tiles of a
  week, the oldest first and today last, and every episode as a card with
  its time span and its name.

In the first two the controls appear once an episode is chosen. In all
three, description, link to the show and "available until" stand at the
chosen episode only. On the stage the length of the episode stands there
as well, above the description: a card says when and what, and the rest
opens with the choice (at first a card carried the length and up to two
lines of description).

Times of the clock are written as they are said, the hour without a nought
before it - 0:00, 7:05, 14:30 -, and a span of time with room around its
dash: 0:00 – 5:00 (at first: 00:00–05:00). That
holds for every layout and for everything that names a time - rows, the
clock, the times below the line of the stage, the label of the player, the
lock screen of a phone. The space before the dash does not break, so a
line never begins with it. In the list the beginnings end below one
another, so the colons of a day stand in a column, and the column of the
times is wide enough for a span in a wide font.

What was decided for the stage:

- **It is there from the start.** Before an episode is chosen the stage
  stands at its full height and invites to choose one; its buttons are
  there and do nothing, and the logo of the station stands where the
  picture of a show will (section 3.8). So nothing jumps when the first
  episode is chosen.
  For the same reason the stage is as high for one episode as for the
  next: the name has room for two lines, a line of description takes the
  second where the name leaves it free. A notice stands in the free room
  among the buttons, so no line waits for it; in the narrow form, where
  the buttons leave no room, it takes a line below them while there is
  one. Not chosen: a stage that
  appears with the first episode, as the controls of the other layouts do.
- **It stays at the top** while the list moves. In the narrow form it is
  smaller - the play button, the name, the picture; no line of
  description, no volume control, since a phone has one of its own - and
  takes about a quarter of a
  phone's screen. In a window less than 520 pixels high (a phone held
  sideways) it does not stay: it would leave no room for the list.
- **The time of day rides below the handle** of the time line, on the row
  where its start, its end and up to three round times of the clock
  between them stand - quarter past, half past, the full hour, as the
  length of the episode allows. They are times of the station's clock, not
  parts of the episode: an episode from 6:07 to 7:00 is marked at 6:15,
  6:30 and 6:45. A time the clock stands on makes way for it - half a time
  looking out from behind the clock would be read wrongly -, and at an end
  of the line the clock covers the time that stands there. At first the
  clock rode above the handle and needed a row of its own. The price of
  having it below: on a phone the finger
  that drags the handle covers the clock.
- **As low as it can be** (at first the stage was too
  high). The clock below the line instead of above it, the notice among
  the buttons instead of on a line of its own, a name of 26 pixels
  instead of 30 and a picture to match: 222 pixels high on a desktop
  instead of 282, 200 instead of 222 in the narrow form. The bar of the
  list lost its line for a notice the same way: 125 pixels instead of
  151, and it grows only for a notice too long for the room among the
  buttons. The bar of the schedule is as it was (95 pixels): it never
  kept a line free.
- **The stripe of a card is the colour of its show** in the calendar of
  RASTATIME, which listeners may know from the programme on the station's
  website. The extract delivers two colours per show, a background and one
  for writing on it; the background is used, the other is not. It is no
  variable of the looks: a station sets it where it sets the colours of its
  calendar. A stripe and nothing more - text never stands on that colour,
  so no colour of a calendar can make a card unreadable. Not chosen: one
  colour for all cards from the looks of the station, and colours given
  out by the player.
- **The other two layouts show the colour as well:**
  the list as a stripe at the edge of a row, the schedule as the
  fill of the mark an episode has on the rail of the day. The script hangs
  the colour on the entry as a value of its own (`--_show`), and each
  layout draws it where it has a place for it; an entry without one falls
  back to what the layout drew before. The place was taken in both: the
  list marked the chosen row with a stripe there, the schedule filled the
  mark of the chosen episode with the accent. Now the chosen row has the
  wider stripe - in the colour of its show, or in that of the mark where
  the show has none -, and the chosen mark keeps its ring and its halo
  around the colour of the show. Here too no text stands on the colour.
- **Where the colours are kept:** the receiver takes them from the extract
  into the state, as one value among its single values, and the run writes
  them into `programme.json` (section 5.2). A column of the table of shows
  would have been a new layout of the state file, and that needs a
  conversion (section 1). A colour is checked three times - on the way
  into the state, into the list and into the page - and has to be six hex
  digits each time; anything else is no colour. The page sets it as a
  property of the element, which the content security policy allows,
  while a style written into the markup would be refused.
- **No new variable.** The stage is drawn from the 26 there are.

The script draws the day buttons anew only when the days or the language
change, and after choosing an episode it gives the focus back to the button
that was pressed. Before, a pressed button was replaced by a new one and a
keyboard lost its place. That holds for every layout.

There is one script and one style sheet for all layouts. The script builds
the same parts for each and puts them into the order of the layout, which
is also the order a keyboard walks; which parts are shown, and how, is the
matter of the style sheet (`data-layout` on the element of the player). The
layout is fixed when the page starts.

**Light and dark**

The setting `scheme` is `light`, `dark` or `auto`. The style sheet carries
two sets of colours, the dark one under `.rr[data-scheme="dark"]`. With
`auto` the script asks what the device wants and follows when that changes;
in every case it writes the set in use onto the element. So the style sheet
of a station has one place for dark, whoever asked for it - the station,
the device, or the page that embeds the player. A rule of the style sheet
that asks the device itself would have had to be written twice.

**The variables**

- **Where they are set:** in the style sheet of the station (`theme_css`).
  `config/theme.example.css` is the template: every variable with the value
  of the player and a line on what it is for. Not in the configuration
  file: every new knob would need code there, and free rules could not be
  written at all. The price: a typing error in a value is passed over by
  the browser without a word.
- **How fine:** 26 variables. Thirteen colours (background, raised areas,
  text, second-rank text, lines, accent, text on the accent, the accent as
  a line, links, warning, the time line, its audible part, shadow), each
  for light and for dark; six for the type (font of the text and of names,
  base size, line height, two weights); seven for space and shape (one unit
  of spacing from which the distances follow, inner margin, greatest width,
  rounding, thickness of lines, size of the buttons, thickness of the time
  line). Every size of type follows the base size. Not a variable for every
  element: that cannot be kept consistent, and every change to the player
  would break a station's style sheet. Free rules in the same file stay
  possible; only the variables are promised to last.
- **Accent and mark are two.** A station's accent may be bright - a yellow.
  As a filled area it carries dark text and is fine; as a thin line on a
  light background, or as the frame of the keyboard focus, it cannot be
  seen. So the accent as a line has a variable of its own.
- **On the element, not on the page.** The variables are set on the element
  of the player (`.rr`), not on `:root`: in a page the root belongs to the
  website, and inside a shadow root (section 5.10) it is out of reach. A
  style sheet written for the player before this (`:root { ... }`) has no
  effect any more; two names changed as well (see the changelog).
- Tests hold the template to the style sheet (same names, same values),
  every variable to being used, and the dark set to colours only.

**Width**

One value, the greatest width. The element of the player spans what it is
given and carries the background; its content stands in the middle and
becomes narrower by itself. The narrow form follows the width of the
player, not that of the window, since in a page it may sit in a column
(a container query at 480 pixels; at 560 the schedule already drops the
volume control; at 480 the stage takes its smaller form). For a browser
that cannot ask this, the same rules stand
once more by the width of the window; a test keeps the two copies equal.

**Fonts**

Fonts that are on the listener's device stay the rule. A station may
deliver font files of its own: files ending in `.woff2` or `.woff` that lie
in the folder of its style sheet are put into `public\` by every run, under
their own names, and the style sheet names them by `@font-face`. A name
has to be made of letters, digits, dot, dash and underscore, and a file may
have up to 5 MB; another one is reported and not served. A font file in
`public\` that no longer lies next to the style sheet is removed; while
that folder cannot be read, what is there stays. The content security
policy of the page allows fonts from its own address only. Fonts from
foreign servers are not offered: the addresses of the listeners would go to
a third party. The licence of a font is the station's matter.

The checksum in the page does not cover font files. A font that changes
should get a new name.

### 5.10 Embedding by a script

A website takes the player in with two lines:

```html
<div data-rastarewind><a href="https://rewind.example.org/">Listen again</a></div>
<script src="https://rewind.example.org/embed.js" async></script>
```

- **How:** `embed.js` lies with the files of the player. It fills every
  element that carries `data-rastarewind`: a shielded part of the page (a
  shadow root) is attached to the element, the two style sheets and the
  element of the player go into it, `player.js` is loaded once, and the
  player starts on that element. The style sheets of the page and of the
  player do not touch each other. Considered and not chosen: the player's
  markup straight in the page (the least work, but every rule of the
  website's theme for buttons, links and lists would change the player,
  and an update of that theme could break it); a script that only makes
  and sizes a frame (keeps the separation, but stays a frame and cannot
  take the font of the page).
- **An element and a script.** Considered: one line of script that puts
  the player where it stands (shorter, but website systems move scripts
  to the end of a page, and the player would follow them there); an
  element with a name of its own (tidier, but editors of website systems
  remove what they do not know). What the element holds is what shows
  until the script has run, and in a browser that runs none or cannot
  shield a part of a page: a link to the player, say.
- **The frame stays** as the second way, from the same files.
- **Told by the run.** Like `index.html`, `embed.js` is told by every run
  the checksum of the player's files and the layout and the colours the
  station has set (section 5.1). The page of the website holds none of
  it: an update of the player and a changed setting reach the website by
  themselves. For that, browsers must not keep `embed.js`
  ([OPERATION.md](OPERATION.md), section 6).
- **What the element may ask for:** a language, a layout, colours
  (`data-lang`, `data-layout`, `data-scheme`), and the player of one
  show (`data-show`, section 5.20). The script passes them on to the
  element of the player and follows a change of the colours.
- **What the player leaves alone.** In a page that is not its own - the
  element says so, `data-in-page` - the title, the language and the
  address belong to the website. The player sets its language on its own
  element. It does not write the chosen episode into the address, and
  does not tidy an address that leads nowhere. It does not read what the
  page was asked for (`?lang=`, `?layout=`, `?scheme=`): the element says
  it, as `data-lang`, `data-layout`, `data-scheme`. It does read an
  anchor of its own form (`#e=...&t=...`), at the start and whenever it
  changes, and no other anchor. A copied link is the address of the
  website's page with that anchor: it leads to the page that holds the
  player.
- **Looks.** The style sheet of the station (section 5.9) holds here as on
  the page of the player - with one exception, the font. What a page
  hands down to everything in it crosses into a shadow root; the player
  sets back what would change it (how text is aligned, spaced and
  written) and takes one thing on purpose: `embed.js` reads the font of
  the page at the place of the element and sets it as `--rr-font` and
  `--rr-font-heading` - when it fills the element, and once more when the
  page has all its style sheets. The font files of a station are for the
  page of the player. The size of the type stays the player's own, and no
  size in its style sheet hangs on the page. The narrow form follows the
  width of the element, not of the window. Light or dark: `data-scheme`
  on the element, and when a page changes it - a website with a switch -
  the player follows; `auto` follows the device of the listener, not the
  website.
- **What it costs in trust.** Inside a frame the player can do nothing to
  the page around it. As a script it is part of that page, with all its
  rights: whoever can change the files in `public\` can change what the
  visitors of the station's website see. The account that writes
  `public\` therefore has to be one with few rights before a script goes
  onto a website ([OPERATION.md](OPERATION.md), section 5). A page can
  pin a script by its checksum; `embed.js` changes with every update and
  with every changed setting, and the page would have to be changed each
  time. Decided: no pinning.
- **What the web server has to do** ([OPERATION.md](OPERATION.md),
  section 6): allow the website to fetch from the address of the player
  (`Access-Control-Allow-Origin`). The player fetches `programme.json`
  and looks after an audio file that does not go on (section 5.5); the
  scripts, the style sheets, the pictures and the audio itself need no
  such word. Without it the player says that the programme could not be
  loaded.
- **What a website has to do** beyond the two lines: if it has a content
  security policy, allow the address of the player for scripts, styles,
  requests, media and pictures.
- **Limits.** The script fills the elements that are there when the page
  has been read, not one a website puts in later. It has to be loaded
  from the folder of the player as the file it is: joined into another
  file by a website system, it does not know where the player is.
  Several elements in one page become a player each, and a link to a
  moment opens in all of them and starts in the first (section 5.4). The
  controls stay at the edge of the
  window while the player is in view, as on its own page; a bar that a
  website keeps at the upper edge of the window would cover the stage of
  the stage layout there.

Tried by hand with generated data, in one browser: the page of a pretend
website and the player at two addresses of this machine, the page with
rules of its own for buttons, links, lists, pictures and hidden parts,
centred, in capitals, with wide letter spacing and a serif font
(`/embed-script-test` of the development server, section 5.8). The player
looked as on its own page, in the font of the page; the page kept its
title, its language, its address and its looks while an episode was
chosen, played and paused; the copied link named the page and opened the
episode at its moment; another anchor of the page changed nothing, an
anchor of the player's form did; a link to an episode that is gone gave
the message and left the address alone; an element 360 pixels wide in a
wide window showed the narrow form; the stage layout, dark and German by
attributes; light and dark switched by the page; without the word of the
web server the player said so and offered to try again. The page of the
player and the frame were looked at again: as before.

Not tried: a real website and a website system, a website with a content
security policy, Firefox, Safari, a phone, a screen reader; a page whose
style sheets arrive after the script - the second look at the font was
tried by changing the font of the page and sending the event by hand.

### 5.11 More days than a row holds

At first the player was made for eight days: the day of the broadcast
and seven more. With `publish_days` raised there can be up to 31, which
asks for steps of a week besides those of a day. Of three drafts - double
arrows, a strip of weeks, a sheet of a calendar - the first and the third
were chosen, together.

**Eight days or fewer: nothing changes.** Every layout looks and works as
before. What follows appears with the ninth day.

- **A step of a week** goes to the same day of the week, seven days back
  or on. Where that day is not among the days there are, to the nearest
  one that way; past an end, to the oldest or the newest day. At an end
  the arrow is said to be off and stays where it is, like the arrows of
  the days (`weekFrom`).
- **`schedule`:** two arrows on either side of the day - the inner ones a
  day, the outer ones, drawn double, a week. The marks below, one a day,
  stand in sevens counted from the newest day, so that a step of a week
  keeps its place in its group; they give way to one another instead of
  running out of the player. Where the player is narrow the day is named
  in short ("Fri, Dec 18"), so that four arrows have room beside it.
- **The sheet of the days** (`schedule`): the name of the day is a button
  that opens a calendar of the days there are - whole weeks from Monday to
  Sunday, the month named above and where it changes. A day there is
  nothing of (before the oldest, after today, or without a programme) is
  drawn pale and is no button. Choosing a day closes the sheet; so do
  Escape, the button itself, and a click anywhere else in the player. It
  stands in the flow of the page and pushes the list down: nothing floats
  above a website the player is a part of. In the sheet the arrow keys
  walk the days - left and right a day, up and down a week, Home and End
  to the ends - and the tabulator key meets one day only, the chosen one.
  No more than eight weeks are drawn, the newest.
- **`stage` and `list`:** the row shows seven days, the ones around the
  chosen day - rows counted from the newest day, the last one moved up so
  that it is full (`rowStart`). An arrow at either end of the row goes a
  week back and on, and the row follows the chosen day. On the stage the
  week runs towards today, so the way back is the left arrow; the list
  begins with the newest day, so there it is the right one. The row of the
  list can be wider than the player, as before; a day chosen by a step is
  brought into view.
- A link to a moment of an older episode opens its day, wherever it lies.
- What is planned for the days ahead has days of its own and the same
  steps, counted from today (section 5.17).

Tried by hand, in one browser (Chromium engine) at
desktop width and at an emulated phone width, light and dark, with an
invented programme of 29 days and one file to play: the steps of a week in
all three layouts up to both ends, days missing in between, the sheet with
mouse and keyboard, a link to an episode twenty days back, eight days and
three days (as before), two players in a page of a website by the script.
The self-test covers the reckoning (`weekFrom`, `rowStart`,
`calendarWeeks`). Not tried: Firefox, Safari, a real phone - four arrows
and a finger -, a screen reader.

### 5.12 The player as an app

A station wants its listeners to have the player on the home screen of
their phone, and to find their shows there. Decided: the page itself is
the app. Nothing is built for a store, and nothing is added that somebody
who only opens the page has to load. To put a page on a home screen and
open it without the bars of a browser a phone needs a manifest and
symbols; the run makes both when the configuration asks for them (`[app]`,
`rastarewind/app.py`).

- **Off unless it is switched on**, because with it the page keeps
  something in the browser (below). A station that switches it on has
  decided that.
- **The manifest** (`manifest.json`) says the name, the colours, the
  symbols and the address the app starts at. The name is the
  one of the configuration; else the name of the station as RASTATIME
  gives it, with what the page is called; else that alone. `id` is the
  path of `public_base_url`, where that is set: who the app is must not
  change when the address it starts at does.
- **A layout of its own** (`layout` in `[app]`, `stage` unless set). The
  address the app starts at is the page with `?layout=` - the way an
  embedding page asks (section 5.6) -, so the page and the website keep
  theirs. Stage unless set: an app is opened to listen, and what plays
  stands at the top there.
- **The symbols** are made with ffmpeg like the pictures (section 3.8),
  into `public\app\`: 192 and 512 pixels, and 180 for the phones that ask
  the page and not the manifest. Always on a square of the colour of the
  app and never seen through - a home screen puts a colour of its own
  behind what lets it through, mostly black. The square is made in red,
  green and blue from the start, so that it has the colour that was asked
  for and not one beside it.
- **A logo is no symbol.** The symbols are made from the picture the
  configuration names (`icon`), else from the logo of the station as the
  player shows it. A picture of one's own fills the square. A logo stands
  whole in the middle with room around it - and once more with more room
  and the purpose `maskable`, for the systems that cut a symbol to a
  shape of their own, where only the middle is sure to be seen. For a
  picture of one's own there is no such second file: nobody knows what of
  it may be cut.
- **The colour of the symbol is not the colour of the bars.** A logo
  wants a ground it stands well on, often white; the bars of a phone in
  that colour glare around a dark page. So the bars have a setting of
  their own (`bars`). Empty, they go with the page: the page names the
  colour of the symbol in its head, marked `data-follow`, and the script
  puts in its place what stands at the upper edge of the page - the
  stage, or the ground of the page - as the browser has worked it out,
  and again when the device changes between light and dark. The program
  cannot do that itself: the colours are those of the style sheet of the
  station, which only a browser reads. The manifest holds one colour for
  the bars and one for the screen at the start, and cannot tell light
  from dark; it keeps the colour of the symbol there. With a colour in
  `bars`, manifest and page name that one and the script leaves it
  alone. Never in a page of another website: its bars are its own.
- **The symbol in the tab of a browser is not the symbol of the app.** A
  symbol for a home screen is a square of a colour with the logo small
  in its middle. At the 16 points of a tab that is a box with a speck in
  it, and a white box on a dark tab. So the tab has a file of its own,
  `favicon.png` in the folder of the player: made from the picture the
  configuration names for it (`favicon`), with or without an app; else,
  with the app, from what its symbols are made from. Whole, seen through
  around it, 96 pixels a side and never larger than the picture is - a
  station that has a symbol of 32 pixels names that one. A picture
  somebody named is taken as it is. A logo is made for a page, with room
  around it: what is seen through around it is cut away first - the box
  around the points that hide more than a little, asked of ffmpeg -, so
  that the logo reaches from edge to edge. Nothing is guessed about a
  ground one cannot see through: such a logo keeps it.
- **The page names that file** with a checksum of it as it lies there.
  So the line appears with the run after the one that made the file, and
  a changed symbol has another address; as long as the file is not
  there, the page names the symbol of the app. A picture nobody named
  for the tab that no symbol can be made from is said once, in the log,
  and tried again when it changes. No `.ico` file: every browser that
  runs the player takes a PNG, and a web server set up for the pictures
  sends its type already.
- **Not in `public\img\`.** That folder holds what the programme names,
  and what nobody names there goes. The symbols keep their names - a
  phone asks for them again -, and the manifest names them with a mark of
  what they were made from, so that new ones are taken.
- **Nothing is made twice.** The state holds the kind of the source and a
  checksum of its content, the colour and the way of making. With no
  picture at all the run says so every time and the manifest names no
  symbol. A picture that cannot be used is said every time, and the
  symbols from before stay.
- **Nothing runs in the background** - but where a listener asks for
  notifications (section 5.16), and there a worker shows them and does
  nothing else. No service worker keeps the page: nothing is kept
  for a time without a connection, and the app never shows a programme
  older than the web server has it. A browser of the Chromium family
  offers to install without one; whether it also hands the page its
  question to ask is not the same in every version, so the page does not
  count on it.

**Installing.** On the page of the player itself an entry "Install as
app", where it can be done. Where the browser has handed over its
question, the entry asks it. On a phone without that, the entry says
where the menu of the browser has it; on an iPhone or iPad it opens the
question of the page, which shows the way of that browser (below). A
browser on a computer that hands nothing over gets no entry,
and inside the app there is none. As a part of a website - by a script or
in a frame - the player has a link, "More features in the app", to the
address the app starts at, in a new window: a part of another page cannot
be installed, and a frame may not ask.

**The page asks.** The page cannot let the browser ask by itself: a
browser takes that only right after a touch of the very page. So the page
asks first, and its button is that touch: "Put this player on your device
as an app?", with a button that lets the browser ask and one that says
not now. It asks two kinds of visitors, each once in an opening of the
page:

- **Everybody on a phone or a tablet:** there the app is what the page
  is for. Nothing is kept about having asked; the next opening asks
  again, until the app is installed. On a computer nobody is asked
  unasked.
- **Who came from a website.** The link of the player there carries a
  word in its address (`install=1`): who follows it came for the app, on
  any device. The page takes the word out of its address at once - loaded
  again or kept as a bookmark, a computer does not ask anew. Where such a
  visitor touched the page a moment before the browser was ready, the
  browser asks at once, without the question of the page.

The question appears when the browser has handed over its own, and that
is not when the page opens: Chrome and its relatives want the page
touched once and looked at for half a minute first, on this visit or an
earlier one. An iPhone never hands anything over: there the page asks at
once and shows the way of its browser instead of offering a button
(below). It asks there in every opening of the page in a browser, also
who has the app - a page in a browser cannot know. Inside the app, and
where no app is offered, nobody is asked.

The question stands in a sheet of the browser (`dialog`, opened as a
modal one) at the lower edge of the window, with the symbol of the app:
it is above everything in every layout, the page below takes no touch
meanwhile, and a key or the way back of a phone puts it away - that is
"not now", like the button; the entry among the buttons stays. It
appears at no moment the visitor chose, so a touch in its first half
second is no answer: it was on its way to the page. The symbol is
fetched when the question is asked, not with every page.

**The way of an iPhone or iPad.** No browser there lets a page ask, and
"Add to Home Screen" is an entry of the browser's own share menu - not
of the menu a page can open (`navigator.share`), which hands a link to
another app. A sentence that named "the share button" was taken for the
share button of the player, which waits for an episode. So the sheet
shows the way, by the browser the page is opened in (`iosWay`):

- **Safari:** three steps - the share button of its bar, "Add to Home
  Screen", "Add" - with the two signs drawn as Safari draws them, and
  an arrow in the colour of the station to that bar. On an iPad the bar
  is at the top and the button near its end: the sheet hangs at the top
  of the window, at its end, the arrow first. On an iPhone the bar is
  at the bottom: the sheet stays at the lower edge, the arrow last - in
  the middle, and at the end since Safari 26, which keeps the button
  behind three dots there in its narrow bar; the first step says so.
  The arrow points to the bar, not to the button: where exactly that
  stands depends on the version, the width of the window and what a
  listener has set.
- **Another browser** - Chrome, Edge, Firefox and whatever says of
  itself that it is not Safari: the same steps, the first one naming
  the share menu of the browser, in its address bar or its menu. No
  arrow: each has it elsewhere.
- **A browser without the entry:** Brave has none (looked up in
  December 2026). The sheet says so, and that the way leads through
  Safari, with a button that copies the address of the player; where
  nothing can be copied, the address is shown.
- **A last line in every sheet with steps:** "No such entry? Then your
  browser cannot do it – open this page in Safari." It is for a browser
  the page takes for Safari: Brave says of itself what Safari says. The
  page knows it by a sign of its own (`navigator.brave`, or its name in
  what it says of itself). On an iPad Brave is known that way (seen on
  one); whether it shows either on an iPhone is not known.
- **An iPad says of itself that it is a Mac;** it is one whose screen is
  touched (`maxTouchPoints`).
- **The entry among the buttons opens the sheet again** on an iPhone or
  iPad; elsewhere it says a line below the stage.

Tried by hand with generated data, in one browser, on pages of the trial
that say of themselves what those browsers say: Safari on an iPad - the
sheet at the top, its arrow up; Brave on an iPad - the way through
Safari, the address handed to a stand-in for the clipboard, and shown
where the browser of the trial refused to copy; Safari 17 and Safari 26
on an iPhone - the arrow down, in the middle and at the end; Chrome on
an iPhone - steps without an arrow, in English; the sheet put away and
opened again by the entry among the buttons. The self-test covers the
rule (`iosWay`).

Tried on an iPad: in Safari the sheet hangs at the top and its arrow
points to the bar of Safari; in Brave the page knows the browser, and
the sheet shows the way through Safari.

Not tried: an iPhone - where the bar of Safari and its button stand
there; the steps gone through to the end on a device, and whether the
entry is where they say; copying the address on a device; Edge,
Firefox and other browsers there; a screen reader.

**Where they stand.** The stage is on the page from the start, so it has
the app among its buttons, between the volume and the button for the
link: the bell for notifications while the device gets none (section
5.16) and the entry to install - in a website the link in its place.
With both of them five buttons stand in that row, and they do so as they
are down to a width of 320. Entry and link are a button with the sign of
a phone, filled with the colour of the player: the way to the app is to
be seen among the other buttons, and a word would not fit a narrow
stage. What it does is said as its name and to a pointer. How to
install, where the browser of an Android phone does not ask, is said
below the stage and not in it: the stage stays as high as it is; an
iPhone gets the question of the page instead. The other two layouts have no
player before an episode is chosen, so there the entry stands in a row
above the days, and the link of a website below the episodes. The list
of the favourites was a button of that row, with a star, until the
player got its row of views: it is one of them now (section 5.17).

**What the app is for.** A visitor of a website does not know that there
is an app, nor what a sign of a phone would give them. So the link says
it in words, "More features in the app": in the other two layouts these
are the words of the link, and in the stage layout a line below the
stage - a link of its own to the same address, at the end where the
button is. Below the stage for the reason the word on installing stands
there. The words name no feature: what the app can do is one station's
choice and grows, and a line that promises what is not there is worse
than one that promises little. The page of the player has no such line;
it is the app.

**Favourites.** A listener marks shows, and the list can show the episodes
of the marked shows alone: from every day that is online, the newest
first, with a heading where a day begins.

- **A show is what it is called.** A studio may keep one programme as
  several shows - the news, as one show for every hour they are on air -,
  and nothing a listener sees tells them apart. So a mark is one of a
  name: the star of one show marks every show called the same, in the
  list, among the dates ahead (section 5.15), and a show that comes
  under that name later - but for a show the station keeps out of the
  shows altogether, which is no favourite (section 5.17). Names are
  compared without regard to capital
  letters and to the spaces in and around them (`nameKey`); nothing else
  makes two names one. The cost: a show that gets another name loses its
  mark.
- **Kept by the browser, on the device** (`localStorage`, one entry named
  after the folder of the player): the names of the marked shows.
  The server learns of them only where the listener asks for
  notifications (section 5.16). A second entry keeps where the listener
  stopped in the episodes that are online (section 5.18). The player
  keeps nothing else in a browser.
- **A player from before kept the numbers of shows**, and what it wrote
  is read: a number becomes the name of its show as soon as the
  programme, or what is planned, names that show, and waits until then
  (`old`) - still a mark of that one show. And what is written carries
  `shows` as before: the numbers of the shows that carry a mark. That is
  what a player from before reads, so a way back to it loses no mark;
  what it writes then is taken over by name again.
- **Only on the page of the player, and only with the app switched on.**
  As a part of a website the script would keep its entry under the
  address of that website, in the browser of its visitors; and what a
  frame keeps is kept apart from the page of the player, or not at all.
  So the player on a website has no star, and its link leads to where
  there is one.
- **The star stands with the opened episode**, not in every row: a row is
  a button, and a button inside a button is none. In the stage layout it
  stands at the top of what opens, beside how long the episode is; in the
  other two, where the row says how long, below what is said about the
  episode. A row of a marked show wears a small star after its name.
  A show that is opened by its name has a star of its own (section
  5.17).
- **Taking a mark away does not rebuild the list.** The listener is on
  the star at that moment and may put it back. The list of the favourites
  is made anew when it is opened the next time.
- **What is kept is read with suspicion**: only names and whole numbers
  written this way count, 500 of each at the most. A browser that keeps
  nothing for the page has no favourites, and nothing else is different
  there.
- **A link to an episode outside the favourites** leaves their list: the
  days come back, where the episode can be seen.
- A browser may empty what a page keeps after a time without a visit.
  Favourites are a comfort, not a record; nothing else depends on them.

Tried by hand, in one browser (Chromium engine) at desktop width and at an
emulated phone width, light and dark, with generated recordings: the
buttons of the app in the stage and their row in the other two layouts,
nothing sticking out at 375 pixels, the stage as high as before; the
colour the page names for the bars, which followed the stage in light
and in dark and the ground of the page in the other layouts;
marking a show in the opened episode, the marks there again after loading
anew; the list of the favourites, its words with no favourite and with
none online; a link to an episode outside the favourites; a change made in
another window, sent by hand; something else lying where the list is
kept, counted as no favourite. The entry to install with the question of
a browser put on by hand - asked once, then gone -, on the emulated phone
with its words on where the menu has it, and inside an app, put on by
hand: no entry. A page with the player by a script and in a frame: the
link in both, no star and no mark, though favourites were kept for the
same address. With the app switched off again: no button of the app, no
star, no mark and no link, and what the browser had kept was left where
it lay, unread.
The symbols were looked at, and their corners measured: the colour that
was asked for. The symbol for the tab, made from a logo with room around
it that one can see through, was looked at at 16 and 32 points on a light
and on a dark ground: the logo from edge to edge, nothing behind it. The self-test covers reading and writing the
list (`favouritesFrom`, `favouritesWith`) and the address the app starts
at (`appStartOf`).

Marks by name were tried in the same browser with a generated programme
in which two shows were given one name by hand: what a player from
before had kept, the number of one of them and a number of no show,
became a mark of the name when the page opened, and the other number
waited; both shows wore the star, in the days, in the list of the
favourites and among the dates ahead; the star of either took the mark
from both and gave it back. The self-test covers the names as they are
compared, which shows carry a mark, the numbers of a player from before
and what such a player reads of what is written now (`nameKey`,
`markedShows`, `favouritesNamed`, `favouritesText`). The line below the
stage was looked at on a page with the player by a script and in a
frame, at desktop width and at an emulated phone width, and the words
of the link in the other two layouts; the page of the player had no
line. Not tried: a phone, and a player from before opened in a browser
after this one had written.

The question of the page, with the question of a browser put on by
hand: on the emulated phone it came in every layout, in light and in
dark, above the bar of the player; its button let the browser ask once, a
touch right as it appeared did nothing, "not now" and putting it away
left the entry among the buttons, and a second question of the browser
in the same opening brought none of the page. On a computer it came only
by the address with the word, which the link of the player in a page of
another website named; the address lost the word, with and without an
episode named in it. With the name of an iPhone's browser put on by
hand: asked at once, the way of Safari and one button to close. Put on
as opened from a home screen: nobody asked. In a page of another
website: no sheet, and the question of the browser left alone. The
self-test covers the word in the address (`installLink`, `wantsInstall`,
`withoutInstall`) and the touch that is no answer (`isAnswer`). Not
tried: a real phone and a real browser handing over its question - when
it does so on a first visit above all -, an iPhone, and the question
asked at once after a touch.

Installed on one Android phone: the symbol on the home screen, and the
app without the bars of a browser.

Not tried: installing on an iPhone and in a browser on a computer;
whether a browser hands over its question without a file in the
background; what the bars of a phone wear with `bars` empty and with a
colour in it - only a phone shows that, and the lower bar is not the
same matter in every browser. A browser that refuses to keep anything;
Firefox, Safari, a screen reader.

### 5.13 From one episode to the next

A radio does not stop at the end of a show, and a listener who started an
episode in the evening expects the next one after it. So at the end of an
episode the player goes on with the following one by itself. Decided:

- **The following one is the next in the order of the broadcast:** of the
  episodes that are offered and have a file this browser can play, the
  one that began first after the one that ended (`nextEpisode`). Not the
  next row of what the listener looks at: with the list of the favourites
  open, or another day, the player would otherwise jump about in time, or
  stop for no reason a listener can see. An episode without a file is
  passed over, and so is a time nothing was broadcast in; midnight is no
  border.
- **Nothing is waited for.** Where no later episode is online - after the
  newest one - the player stops, as it always did. Going on into what is
  still on air is another matter (section 4.2). The one exception follows
  from what was there before: an episode whose file ends before the
  episode does waits for its next part (section 5.5), and where that part
  never comes - the end was not recorded - the player goes on as soon as
  a later episode is listed.
- **More of the same episode comes first:** where a longer cut is listed
  at the end of a file, the page changes over to it as before, and goes
  on to the next episode at the end of that.
- **Not for ever.** A page that was left playing would draw audio until
  the newest episode, up to four weeks of it, and be counted as a
  listener all that time. So the page notes when something was last done
  to the player - a pointer, a key or a click on it, a button of the
  device handed over by the browser (play, pause, the two jumps) - and
  goes on only while that is less than `play_on_hours` ago (4 unless
  set, 24 at the most). After that it stops at the end of the file, says
  so, and play goes on with the next episode. A jump back into the
  episode takes the question away. `0` switches going on off altogether.
  The run writes the number into the page and into `embed.js`
  (`data-play-on` on the element); a page that says nothing readable
  there takes 4.
- **The same audio element, at once.** The page gives the element the
  next file in the handler of its `ended` event and starts it there, from
  the programme it has in memory, and only then reads the programme
  again. A browser lets a page in the background, or behind a locked
  screen, start audio only then and there; one more look at the server
  first could be the end of it. What the programme in memory does not
  know yet is tried once more when the new one has arrived. The price: a
  page whose programme is old may go on to an episode that has just gone;
  it then finds the file missing and says so, as with any episode that
  goes while it plays (section 5.5).
- **No second element, nothing fetched ahead.** Between two episodes
  there is the time a browser needs to get the first part of the next
  file. A second element that loads ahead would close that gap, at the
  price of audio fetched for nothing whenever the listener stops before
  the end - and of a play counted for it (section 7). Two shows are two
  files with a border anyway; the gap is not inside a broadcast.
- **The list follows where it was with the episode:** it changes to the
  day of the next episode only if it showed the day of the one that
  ended. A listener who looks through another day is left there. The
  address of the page names the new episode, the lock screen of a phone
  its show and picture.
- **A browser that refuses** to start audio without a click leaves the
  next episode chosen and waiting, like a link that is followed
  (section 5.4).
- **For the counting an episode gone on to is a play** like one that was
  chosen (section 7): the log of the web server cannot tell them apart,
  and the page tells nobody.

Tried by hand in one browser (Chromium engine), against the development
server, with generated recordings: the end of an episode in all three
layouts, the next one playing some hundredths of a second later - on the
same machine, with no network in between; the list left on another day;
the list of the favourites open, with the next episode not among them;
the end of the newest episode; nothing done to the player for longer
than the setting - the question, no start by a new programme meanwhile,
then play; an episode whose file ended early, waiting, and going on when
a later episode was listed; `play_on_hours = 0`; the player in a page of
another website, by the script. The self-test covers the choice of the
next episode (`nextEpisode`) and the reading of the number (`playOnOf`).

Not tried: a real phone - above all a locked screen, where it shows
whether the browser lets the next episode start -, an iPhone, Firefox,
Safari; a browser that refuses to start audio; the gap over a real
connection; the buttons of a headset or of a lock screen as a sign that
somebody is there.

### 5.14 The chosen row stays in sight

A row a listener chooses opens - what is said about the episode, its
picture - and the row that was open before closes. The list is made anew
for that.

- **Made beside the page.** The new rows are built apart and take the
  place of the old ones in one step. Built in the page, the list stood
  empty and then half made for a moment; a browser that had to lay the
  page out in that moment - asking where the keyboard is does that -
  found it shorter than it was moved, and put it to its top. On a phone
  the chosen row was then far below what could be seen.
- **Kept where it was looked at.** A row that closes above the chosen one
  makes the list shorter above it. The page is moved by that much at
  once, before anything is drawn.
- **Then into the middle** of the room the list has: the window without
  the player, which stays in sight - the stage above, the bar of the
  other layouts below. A row higher than that room shows its beginning.
  The page glides there; it is put there at once for those whose device
  asks for less movement. The browser does the moving (`scrollIntoView`,
  with the height of the player as a margin of the row), so in a page of
  another website it is that page that moves.
- **Only for a row the listener chose.** Playing on to the next episode
  (section 5.13), a link that is followed and a programme that is read
  anew move nothing.

Tried in one browser (Chromium engine) with 24 episodes a day: at the
size of a phone, rows near the top, in the middle and at the end of a
day, with a high row open above and below them - stage (the player
above), schedule and list (the bar below), and the player in a page of
another website; the stage also in a wide window. The last rows of a day
cannot come into the middle: the page ends there. The self-test covers
the choice between middle and beginning (`blockFor`).

Not tried: the gliding itself - the browser used asked for less
movement -, a real phone, a website that shows the player inside a box
that is moved by itself.

### 5.15 When the favourites are on air next

Where the studio tells what it has planned (section 3.10), the page of
the player lists the dates of the marked shows: a second view of the
favourites, "Coming up" beside "Online". The same file is the programme
of the days ahead, of every show (section 5.17).

- **A file of its own.** The run writes `upcoming.json` next to
  `programme.json`: the planned episodes that have not begun, the soonest
  first, with their shows - the keys of `programme.json`, without files
  and without an end of a time online. `programme.json` names the file
  (`"upcoming": "upcoming.json"`) while it is there. A date takes about
  150 bytes: a station with 25 episodes a day and 30 days ahead writes
  about 110 KB. A listener who does not look at the dates never loads
  them.
- **Only where the page shows it.** The file is written while the
  configuration asks for days ahead (`upcoming_days`, 30 unless set) and
  the studio tells dates. Otherwise the run takes it away, and the page
  shows neither the second view nor the programme. A show that is never
  published has no dates. At first the file was written with the app
  alone, because the favourites were the one place that showed it; with
  the programme of the days ahead every player shows it.
- **How far ahead** is counted in days of the station: the rest of the
  day and `upcoming_days` after it. A date carries the UTC offset of its
  own day, so a clock change within the days ahead moves nothing.
- **What has begun is no date** - for the run, which writes the file anew
  when one has, and for the page, which goes by its own clock: the list
  of a studio that has been offline for hours gets shorter by itself.
- **The view.** Two buttons above the list, there while it shows the
  favourites. The favourites begin with what can be listened to; the
  dates are a step on. A date is a row like an episode - when, the show,
  how long - under a heading for its day, and no button: nothing of it
  can be played. The page fetches the file when the listener chooses the
  view, and again every five minutes at the most while it is shown.
- **Nothing new is kept, nothing new is told.** The dates are picked on
  the device, by the numbers of the marked shows. Every listener gets
  the same file: which shows somebody marked reaches no server by it.

Tried in one browser (Chromium engine) with a generated delivery of 30
days ahead: the three layouts in a wide window, the stage in dark at the
size of a phone; no show marked, shows marked that have no date, the file
missing; the player in a page of another website and in a frame, which
have no favourites and so no second view. The self-test covers the
picking (`upcomingOf`) and the name of the file (`upcomingName`).

Not tried: dates of a real studio, a real phone, a screen reader.

### 5.16 Notifications

A station wants its listeners told when a new episode of a favourite show
can be listened to. Decided: Web Push, the way every browser has for it
(RFC 8030, the encryption of RFC 8291, RFC 8292 for saying who sends) -
sent by this program itself, to the push service of each browser. Off
unless a station switches it on (`[push]`).

It is the one part of RASTAREWIND that does not fit the shape of
section 1, in three ways, and each was taken because there is no way
around it:

- **A package.** The encryption needs elliptic curves and AES-GCM, which
  the standard library of Python does not have. Taken: `cryptography`,
  and nothing on top of it - the sending is some hundred lines of this
  program (`rastarewind/push.py`). Not taken: a package that does the
  sending, which brings an HTTP library and three more packages with it;
  and a service of others that sends for the station, which would need
  its script in the page and would know every device - against "nothing
  comes from a third party". The package is loaded where a station that
  switched notifications on needs it, and a station without them never
  asks for it. Checked against the worked example of RFC 8291 (appendix
  A): the same keys and salt give the same bytes.
- **Something that listens.** A device has to hand over the address its
  browser was given, and static files cannot take anything. Taken: a
  small service of its own (`rastarewind/pushserve.py`,
  `python -m rastarewind push-serve`), which does this one thing. It
  listens on 127.0.0.1; the web server stands before it and passes it
  one path. It needs neither the key of the station nor the package.
  Not taken: letting the run do it - a run comes every five minutes, and
  a listener who touches a switch wants an answer.
- **Something is known of a listener** - of the one who asked for it:
  below.

**What a run does** (`push.tell`, the last pass of a run, after the
programme was written):

- An episode is news when it is online from its start to its end
  (`covered_utc` has reached `ends_utc`). Not before: an episode that is
  still on air is online in pieces, and a message for every piece, or
  one for the first, would send a listener to a third of an episode.
- Once. The numbers of the episodes that were whole at a look are kept
  (`told`), marked or not, told or not - so an episode that is delivered
  again, cut again or marked later is no news.
- Nothing at the start: the first look, and the first after more than
  two hours without one, takes what is online as known. Otherwise the
  day notifications are switched on - or a server comes back - would
  bring a message for every episode of four weeks.
- What comes late is told for 48 hours after its end. That is long
  enough for a delivery that stood still over a night, and short enough
  that a day delivered again by the studio stays silent even where its
  episodes were never whole before.
- Every episode singly, at once, at any hour - decided by the station
  this was built for. Not built: a rest at night, one message for
  several episodes of a show, a limit for one device in a day. A show
  that is on air every hour gives 24 messages a day to who marked it.
- For whom: every device whose listener marked a show of that name. The
  names are compared the way the page compares them (`name_key`, the
  twin of `nameKey` in the script; a test holds the two together).
- For nobody: an episode of a show the station keeps out of the shows
  altogether (`_open`; section 5.17). It is remembered as told like the
  others, so a show that is let in later brings no news of what was
  online before.
- What is told and the messages for it are written in one step: a run
  that is cut short tells in the next one, and never twice.
- The messages wait in a list of their own (`queue`) and are handed
  over eight at a time, one for a device at a time, for a minute at the
  most; what is left waits for the next run. An answer of the push
  service decides: taken; gone (404, 410) - the device is forgotten;
  not now (no answer, 429, 5xx) - tried again with the next runs, for
  twelve hours; refused (anything else) - dropped and said in the log,
  and a device that is refused ten times in a row is forgotten.
- Never in the way: what goes wrong here is a note of the run, and the
  run is good all the same. A package that is missing is an error of
  the configuration and is said by every run, like a logo that cannot
  be read.

**A message** is a small text for the worker of the page, not the words
a listener reads: the number of the episode, the name of the show, its
start with the offset of the clock of the station, the language of the
device, where the app opens, and its symbol. The worker makes the words
("New episode online: Fri, Jun 5, 9:00") in the language the page had
when the device was switched on. It is encrypted for the one device with
the two keys its browser made; the push service passes it on and cannot
read it. With it goes a signed line that says who sends - the key of the
station, whose public half the page handed to the browser when it asked
for the address, so that nobody else can send to that address - and
`contact` of the configuration. A push service keeps a message for a
device that is not there for a day.

**The key of the station** (`push/key.pem` in the data folder) is made by
the first run and never again: with another key no device of before can
be reached. The page compares the key it is told with the one its browser
asked with, and asks for a new address by itself where they differ - no
question to the listener, who has said yes to this page already.

**What is kept of a device** (`push/service/devices.sqlite`, a file of
its own - the state of the run is not written by a program that takes
input from the network - in a folder of its own, so that this program can
be given that folder and nothing of the key beside it): the address at
the push service, the two keys, the language, the names of the marked
shows, the day it came, the day its page was opened last, and whether a
message was taken for it yet (below). The address is what a device is
known by; who knows it may say what has changed, or take the device
away - it is long and random, and nobody but the browser and this server
has it. No address of a network is written anywhere - the service holds
one in its memory while it counts by it (below) -, and no finer time
than a day. Forgotten: when the listener switches off; when the push
service says the address is gone; after 180 days without the page being
opened.

**What the service is careful about.**

- It answers a page of the player and no other: the `Origin` of a
  request has to be the address of `public_base_url`, and its content
  has to be called JSON - which a page of another website cannot send
  without asking first, and the service gives no leave.
- An address must lie at a push service of a browser
  (`push.SERVICES`: Google, Mozilla, Apple, Microsoft), encrypted. So
  the run, which sends there, cannot be made to call any other place,
  and it follows no redirection. A browser with a push service that is
  not on the list cannot be told; the page says that notifications
  could not be switched on.
- 64 KiB for a request, 500 names for a device, 10,000 devices, ten
  seconds for a request to arrive.
- New devices: 20 in a minute, whoever asks, and of one network address
  5 in ten minutes (`pushserve.Gate`) - without the second, one sender
  could use up the first and keep everybody out. The address is the one
  the web server names: the last entry of `X-Forwarded-For`, which it
  wrote itself; of IPv6 the first 64 bits, since a device there has as
  many addresses as it likes. It is held in memory for the ten minutes
  it is counted, and only for addresses that were let through - so
  there are never more of them than were let through -, and written
  nowhere. A web server that names none: nothing is counted by address.
  Who shares an address shares the number; that is the price.

**A device is counted on once a message was taken for it.** Whether an
address that looks right is one, the service cannot tell: only the push
service knows, and it says so when a message is sent. Without more,
who wanted to could fill the list with devices that do not exist, and
they would stay until one of them was told of an episode, or for 180
days.

- So every device that came is written to by the next run (`_greet`):
  "Notifications are switched on." A browser wants every message shown
  to its listener, so the question cannot be put silently - and a
  listener who has just touched the switch sees by it that it works.
- A device has a stage (`CAME`, `ASKED`, `SURE`): it came; its first
  message is on its way; a push service has taken a message for it. Any
  message that is taken makes it sure. Until then an answer that is
  neither "yes" nor "not now" - gone, refused, whatever its number -
  forgets the device at once, where a sure one is given ten refusals
  because what is wrong may be on this side. No answer at all - the
  push service cannot be reached, or says "later": tried in three runs,
  then forgotten too. The cost: a listener who switches on while a push
  service is down for a quarter of an hour is forgotten, and comes back
  when the page is opened next, which hands its device in every time.
- No more than 500 wait to be confirmed at a time (`MAX_WAITING`), and a
  run empties that pool: with 20 new ones a minute and runs five minutes
  apart it holds 100, and 300 where none of them gets an answer.
- The news of a run go to devices of every stage. The first message was
  written before them and is sent before them, and with a device that
  is none its news go as well.
- Somebody is told (section 6) when more devices come than usual - ten
  a minute over the time since the last look: half of what the service
  lets through, and more than one address can bring - and when the list
  is four fifths full.
- What stays: a sender with many addresses can use up the 20 a minute
  for as long as he sends, and new listeners are turned away meanwhile.
  He fills nothing, and nobody who is told loses anything. A sender who
  hands in real addresses of real browsers, made for a page of his own,
  is found the same way: a push service refuses a message signed with
  another key than the one an address was made for (RFC 8292, 4.2).

**The page.** The switch is in the view of the favourites, on the page of
the player and in the app, where the favourites are.

- The browser asks its listener only after a touch on the switch. A
  question that is put away without an answer is no "no", and nothing is
  said then.
- Whether a device is switched on is what the browser says
  (`getSubscription`); the page keeps nothing for it.
- The service hears the names of the marked shows when the switch is
  touched, a moment after a star was touched - once for several touches,
  and at once when the page is put away meanwhile -, and every time the
  page is opened. So the day of the last opening is right, and a server
  that lost its list gets it back.
- Switched off, the browser gives the address up, the service is told,
  and the worker goes. A station that switches notifications off: the
  page takes the worker out of a browser when it is opened there next.
- An iPhone gives a page such an address only where the page is on the
  Home Screen. In Safari the switch cannot be pressed, and a line says
  where notifications are to be had.
- The stage has the switch a second time, among its buttons before the
  star: a bell without a word, which only switches on. It is shown while
  this device is not told and the browser could change that - not before
  the browser has said whether the device is told, since a bell that is
  there for a moment and goes again is touched by mistake, and not in a
  browser that can show no notifications. An iPhone in Safari has it; a
  touch says where notifications are to be had. What came of a touch -
  on, blocked, failed - is said in the line of the switch, which stands
  below the stage for that also away from the favourites and goes again
  after twenty seconds. With no show marked it adds how to come by a
  favourite: a device that is told of nothing would wait in vain.
- As a part of another page there is no switch, no worker and no request
  to the service (`embed.js` knows nothing of it).

**Asking for it.** A switch that waits to be found is switched on by
few. Decided: the page asks at the moment a listener says what they
care for, and the two switches are made to be seen. Not taken: a line
across the top of the page, which is there for everybody all the time,
and a sheet at every opening, which the page already has for the app
(section 5.12).

- **A question after a star** (`askTell`): who marks a show gets a sheet
  at the lower edge of the page - "Never miss an episode", the name of
  the show, "Switch notifications on" and "Not now". It is the sheet of
  the app with other words, and a bell where that one has the symbol.
  Asked at every mark for as long as the device is not told: a "not
  now" is kept nowhere. Not asked where it could come to nothing - a
  browser that shows no notifications, one that was told to block them
  for the page, an iPhone that has the page in Safari -, not before the
  browser has said whether the device is told, and not when a mark is
  taken away.
- **The yes is the touch the browser wants.** It may ask its listener
  only from a touch, so the button of the sheet does what the switch
  does (`switchTell`), in that touch. A touch that was on its way when
  the sheet appeared is no answer, as with the sheet of the app.
- **The sheet says what came of it** (`answerAsk`) - on, blocked, failed
  - and stays until it is closed: the line of the switch stands at the
  upper end of the list, and who marks a show far down would not see it.
  A question of the browser that is put away without an answer takes
  the sheet with it.
- **The switch of the favourites** says what a touch does while the
  device is not told - "Switch notifications on" - and is then the one
  button of the view in the colour of the station, as high as the
  buttons of the player. Once the device is told it is a small button
  with a full bell. It is a button that says whether it is pressed, as
  before.
- **The bell of the stage** wears the colour of the station and a dot at
  its corner, in a colour of its own (`--rr-alert`) with a ring of the
  ground around it. The way to the app is of that colour too; the dot
  tells the two apart.
- **A bell that waits rings**: three short swings, four seconds apart,
  when it appears - the bell of the stage, the one in the switch while
  it is off, the one of the sheet. Not for a listener whose device asks
  for less movement, and not on and on: a page that moves while
  somebody listens for an hour is a nuisance.

**The worker** (`sw.js`, in the public folder while notifications are
on) shows a message and, when it is touched, opens the player at the
episode - or tells an open player to go there, which then asks for the
programme first, since the episode is news to it as well. It leads into
the folder of the player and nowhere else, whatever a message says. A
message that cannot be read is shown as "A new episode of your
favourites is online.", because a browser takes the address away from a
page whose worker shows nothing. It answers no request of the page and
keeps nothing: the page comes from the network as it does without it.

Tried: the encryption against the example of the standard, and read back
by a device that is played by a test; the answers of a push service that
runs on the machine of the test; the service over a real connection; a
run from a running episode to a whole one; a device from its coming to
its first message, with every answer a push service may give, and the
counting by address with a clock that is set. In one browser (Chromium
engine), on a generated station: the worker is registered, runs and goes
again; the switch in both states, at the width of a phone; the marks
reach the service, once for several touches; a page that is opened with
a device from before, and with another key; a touched message that finds
the player open; the bell of the stage - there, its words below the stage
after a refusal and after a yes, their going, gone once the device is
told - and one row of buttons at widths of 320, 344, 352, 360 and 375.
That browser refuses notifications, so its answers to "may this page"
and "give me an address" were stood in for.

Seen at one real push service, that of Google: an address that is made
up - in the form a browser hands over, with keys that are real ones -
was taken in by the service, written to by the next run and forgotten in
that run. The push service answered that there is no such device (404
or 410; the log does not tell them apart).

Not tried: a message that a real push service takes; what the other
three answer for an address that is none - that is taken from what they
document -; a real phone, a message on a screen, an iPhone, many
devices.

### 5.17 Days, shows, favourites, programme

The player went by days: to find a show, a listener had to know when it
was on air. With 28 days online that is a long way. Decided: one row of
buttons above the list - "Days", "Shows", "Favourites", "Programme" -,
each a way through what there is (`VIEWS`). The other draft, a field to
search above the days, would have found a show but shown none to somebody
who does not know what to type, and had no place for the programme.

- **The page opens with the days**, as ever, and nothing of the row is
  kept: not in the address, not in the browser. A link to a moment of an
  episode stays what it was. Followed while the list shows something the
  episode is not in, it leads back to the days.
- **In every layout, and in the player on a website.** The row stands
  above the days - below the stage, which stays at the upper edge. The
  favourites are there only where the browser keeps them (section 5.12),
  the programme only where the station tells what it has planned; a
  station without either has "Days" and "Shows".
- **The favourites moved into the row.** They were a button with a star
  among the buttons of the stage, and above the days elsewhere: a switch
  that turned the list into another one. That is what a view is. The
  stage has five buttons since, and they need no narrower form on a
  phone.
- **Buttons, not tabs.** A group of buttons of which one says that it is
  pressed, like the two views of the favourites: the keyboard goes from
  one to the next with the tabulator, and nothing has to be learnt. The
  button of the view that is shown leads back to its beginning - from an
  opened show to all of them.
- **Four words in the width of a phone.** They are written strong whether
  chosen or not, so that a word is as wide either way and the row does
  not move. Narrow, the words share the width; below 350 they are set
  smaller. A word that still does not fit is cut with three dots, not
  wrapped.

**Shows.** The shows there is something to listen to of (`showsNamed`):
a row for every name, in the order of the names as the language of the
page sorts them, with the picture of the show - or the logo of the
station - and how many episodes are online.

- **Of what is online, and of nothing else.** A show that is planned but
  has nothing online is not listed: every row leads to something to
  listen to.
- **One row for every name**, for the reason a favourite is one
  (section 5.12): a studio may keep one programme as several shows. The
  row is called as most of its episodes are, so the name does not change
  over a day; picture, colour and address are those of the show
  broadcast last that has one.
- **Found by its name.** A field above the rows; every word that is
  typed has to stand in the name, in any order, without regard to
  capital letters, spaces and the marks on letters (`searchKey`: "cafe"
  finds the "Café"). Only the name is searched: descriptions are not
  delivered for every show, and a hit nobody can see the reason of is
  none. What is typed stays in the page - no address, no storage, no
  request - and the list answers with every letter. The field has
  letters of 16 pixels at least: a phone draws the page nearer to a
  smaller one.
- **Pictures come when their row is in sight** (`loading="lazy"`). The
  run makes one size of a picture, 512 pixels, and a list of a hundred
  shows would fetch them all at once otherwise. A picture that does not
  load leaves its place empty, so that the names begin below one
  another.
- **An opened show** takes the place of the rows: the way back, its
  picture, its name as a heading, how many episodes are online, the
  address of its page where the studio has one - only an address that
  begins with http or https becomes a link -, its description, and its
  star where favourites are kept. Below, its episodes of every day, the
  newest first, with a heading where a day begins: the list of the
  favourites, for one show. The page is moved so that the head is seen
  below the stage; the way back puts it where it stood, and the keyboard
  on the row that was opened.
- **When it is on air next** stands below the episodes of an opened
  show: a heading - "Next date", with the day - and a row like those of
  the programme, of the soonest date of the shows of that name
  (`nextOf`). The next one alone: the rest is in the programme. The
  dates are asked for when a show is opened, like those of the
  programme, and the list is made anew when they arrive and when that
  date has begun. The player of one show (section 5.20) says it too,
  also while nothing of the show is online.
- When the last episode of an opened show goes offline, the list is that
  of all shows again.

**Kept out of the view.** A station does not want every show in that
list: the repeat of a show is no show of its own to a listener, and a
bulletin that is on air every hour fills a row nobody looks for.
Decided: two lists in the configuration (`[shows]`) - shows that are not
in the list but found by its search, and shows that are neither -, each
by the number of a show, by its name, or by the type it has at the
studio (section 3.11).

- **Said by the run, done by the page.** `programme.json` and
  `upcoming.json` carry `list` for such a show (section 5.2), and the
  script leaves it out (`showsNamed`, `showsFound`). Leaving the show
  out of the documents was no way: the days and the programme show it.
- **The days and the programme show it as before**, and links to its
  episodes lead where they led.
- **Kept out altogether, a show is no favourite** (`markedShows`,
  `upcomingOf`, `canMark`; for the notifications `push._open`). First
  built the other way - a show that somebody marked is theirs -, and
  changed on the word of the station this was built for: the repeat of
  a show is called like the show, a mark is one of a name
  (section 5.12), and so who marked the show had every episode twice
  among the favourites and two messages for it. Such a show has no
  star - not in what opens of an episode, not at its date -, its
  episodes and dates are not among the favourites, and nobody is told
  of them. The mark of a name stays what it is: it holds for the shows
  of that name that are not kept out, and for a show that is let in
  again. A show that is found by the search alone stays a favourite
  like any other: who looks for it finds it, so who finds it may mark
  it.
- **No star rather than a star that marks the name.** The star at a
  repeat could have marked the show it repeats. But a star that is
  filled says "you are told of this one", and of the repeat nobody is;
  and where every show of a name is kept out, it would promise
  something that never comes.
- **A name with shows of both kinds** - the repeat that is called like
  its show - is one row of the shows that are not kept out: their
  episodes are counted and opened, and the next date is one of theirs.
  A name whose shows are all kept out has a row that says so, and
  nothing opens it but the player of one show, where a website asks
  for the name.
- **For the search alone** means: nothing typed, no row; a word that
  stands in the name finds it. A row is in the list as soon as one of
  its shows is.
- **No link opens what is kept out:** `?show=<name>` leads to the days
  then.
- **Nothing is hidden by it.** The documents name every show that is
  online. The lists tidy a view; a show that must not be heard belongs
  on the list of the shows that are never published.

**Programme.** What is planned for the days ahead, of every show - the
file of section 5.15, not picked by the marks.

- **A day at a time**, with the row of the days, the steps of a week and
  the sheet of the schedule (section 5.11) - of the days that lie ahead
  (`daysOf`, `plannedOf`), today first while something of today is still
  to come. Stage and list show today at the left and go on to the right;
  the list layout begins with the newest day otherwise, so there the
  arrows at the ends of its row change sides. Rows of seven are counted
  from today (`rowStartBack`), and so are the marks of the schedule.
- **A date is no button**, as among the favourites: nothing of it can be
  played. The schedule sets the dates under the parts of the day, like
  its episodes.
- **Every date has the star of its show** (`aheadItem`), where the
  browser keeps favourites: who reads the programme marks a show where
  it stands - also one nothing is online of, which is named by what is
  planned. A show that is kept out of the shows altogether has none
  (above). The star is the one thing to press in the row. The list is
  not made anew by a touch, and one that is made anew leaves the
  keyboard on its star. Among the dates of the favourites there is no
  star: every row there is marked, and a mark taken away would leave a
  row that should be gone.
- **Nothing is chosen by it.** The chosen day of what is online stays
  what it is, and so does the episode that plays.
- **Fetched by who looks at it**: when the view is chosen, and again
  every five minutes at the most while it is shown. The player on a
  website fetches it the way it fetches the programme, from the address
  of the player.
- **For every station that delivers dates**, with the app or without:
  `upcoming.json` is written wherever `upcoming_days` is not 0
  (section 5.15). With it the public folder says what the station has
  planned, to anybody who asks for the file - which is what the page
  shows. A station that does not want that sets `upcoming_days = 0`.

Tried in one browser (Chromium engine) with an invented station of
twenty shows, thirteen days online and four weeks ahead: the four views
in the three layouts at the width of a phone, the stage also at 320 and
in a wide window; the search with and without accents, several words, no
hit; three shows of one name in two spellings; opening a show from far
down the list and going back, with page and keyboard where they were;
the star of an opened show; the programme up to both ends in steps of a
week, in the list layout with its arrows turned, in the schedule with
its marks and its sheet; the favourites with their two views; a link to
an episode followed from the shows and from the programme; the player
in a page of another website, which has three views and no star. The
self-test covers the reckoning (`showsNamed`, `showsFound`, `searchKey`,
`plannedOf`, `daysOf`, `rowStartBack`).

Tried later, in the same browser, with an invented station of which two
shows are for the search alone and three are kept out - one of them
called like shows that are not: the list, the search with words that
find a show, find one for the search alone and find one that is kept
out; the number of episodes in the row of the shared name; a link to a
show of each kind; the next date below an opened show, in the player of
one show, of a show that is kept out and of one nothing is online of;
the stars of the programme in the three layouts, at the width of a
phone in the stage, in light and dark; a show marked that is only
planned. The question after a star and what it says after a yes, a no
and a refusal; the switch and the bell in their colours. That browser
refuses notifications, so its answers were stood in for, as before. The
self-test covers `listingOf`, `nextOf` and the rows of shows of both
kinds. After the change that takes such shows from the favourites: a
name marked that has a show kept out and two that are not - the
episodes and the dates of the two alone among the favourites, no star
at the third in the programme and in what opens of its episode. The
self-test covers the marks (`markedShows`, `upcomingOf`), the tests of
`push` who is told.

Not tried there either: a real phone, Firefox, Safari, a screen reader;
types of a real studio - it does not send them yet.

Not tried: a real phone, a finger on four words in a row, the keyboard
of a phone over the field; Firefox, Safari; a screen reader; a station
with many hundred shows; dates of a real studio in this view.

### 5.18 Going on where a listener stopped

An episode of two hours is seldom heard in one go, and a page that was
opened again knew nothing of the time before. Decided: the page of the
player keeps the moment a listener came to in every episode, on the
device, and goes on there.

- **Only where the browser keeps the favourites:** on the page of the
  player and in the app, where the app is switched on (section 5.12) -
  the same condition, for the same reasons. The player in a page of
  another website keeps nothing and says nothing of what was heard.
- **What is kept** (`localStorage`, a second entry named after the folder
  of the player): of an episode its number, the second in it, whether it
  was heard to its end, and when that was written; and which episode
  was listened to last -
  `{"v":1,"last":2105,"of":{"2105":[640,0,1797970000]}}`. No name of a
  show, and nothing of what was looked at. It is sent nowhere, and
  nothing on the server is counted from it.
- **For as long as the episode is online.** With every programme that
  is read, what belongs to an episode that is not in it goes
  (`heardOf`). So the entry holds no more than what is online - and
  never more than 600 episodes: beyond that the one listened to longest
  ago goes (`MOST_HEARD`).
- **When it is written:** while it plays, every ten seconds
  (`HEARD_EVERY_MS`); and at once at a pause, at the end, at a jump
  while nothing plays, before another episode becomes the chosen one,
  and when the page is hidden or put away - a phone may give a page no
  later moment. A place that has not moved is not written again.
- **Heard to its end** is an episode whose last 30 seconds were reached
  (`HEARD_REST`): the last words of a show are seldom waited for. It
  stays so when it is begun again. **Begun** is one of which 15 seconds
  were heard (`HEARD_LEAST`): a touch on the wrong row leaves no mark.
- **A row says it** (`wearHeard`): "45 min left", by the length the
  episode had on air, and a thin line below the row, as long as what
  was heard; "Heard" for one that was heard to its end. The chosen row
  has no line: the time line of the player says the same.
- **A row that is chosen goes on where the listener stopped**
  (`heardAt`), and the line of the status says so, so that nobody
  wonders why an episode does not begin at its beginning; the time line
  leads back to the start. An episode that was heard to its end starts
  anew. The other draft - from the start, with a question whether to go
  on - asks at every touch for what is nearly always wanted.
- **A link has its own moment** (section 5.4), and the episode begins
  there. A page that was only loaded again takes the kept place in
  place of the moment in its address: the address is written at a pause
  and at a jump, the place every ten seconds.
- **Opened without a link, the page shows the episode listened to last**
  (`takeUp`): chosen, at its moment, not playing, and the list stays at
  the newest day. Not when that episode was heard to its end or is
  gone.
- **Going on by itself** (section 5.13) begins the following episode at
  its start, whatever was heard of it before.
- **Several windows:** what another window of the browser writes is read
  at once, like the favourites; the window that writes last decides.

Tried by hand with generated data, in one browser: the place kept while
an episode played and at a pause; the row with its minutes and its line;
another episode chosen and the first one taken up again at its place,
with the word of the status; the page opened anew without a link, the
episode listened to last waiting at its moment and the list at the
newest day; an episode played to its end, its row saying so; the three
layouts, light and dark; the player in a page of another website, which
says nothing of it. The self-test covers the reckoning (`heardFrom`,
`heardText`, `heardWith`, `heardOf`, `heardAt`).

Not tried: a real phone, and what a phone does to a page in the
background; two windows of one browser; a browser that keeps nothing
(private windows of some); Firefox, Safari; a screen reader.

### 5.19 The sleep timer

Who listens in bed wants the player to stop by itself. Decided: a button
among the buttons of the player - a moon - with the choices the
operator named: stop in 15, 30, 60, 120 or 180 minutes
(`SLEEP_MINUTES`), or at the end of the episode.

- **Everywhere:** in the three layouts, before the button for the link,
  and in the player on a website as well - it keeps nothing and asks
  nothing of the page around it.
- **The list is the one the device has for a choice:** a `select` that
  lies over the button and cannot be seen. A phone opens its wheel or
  its sheet, a computer its list; the keyboard and a screen reader meet
  an element they know. A list drawn by the player would have needed a
  layer above the stage, its own way out by key and by touch, and room
  on the narrowest phones.
- **Its first line says what holds** - "Sleep timer", "Sleep timer: 23
  min left", "Sleep timer: until the end of the episode" - and is no
  choice: whatever is chosen below it is a new word, the same one once
  more too, which begins the minutes anew. "Sleep timer off" is a
  choice only while a timer runs.
- **While a timer runs the button wears the colour of the station** and
  says how many minutes are left, counted up to the whole minute
  (`minutesLeft`). On a narrow stage, where six buttons share a row,
  the minutes stand in place of the moon.
- **By minutes:** the moment is looked at while the audio moves and
  every two seconds by the clock of the page (`sleepDue`); then the
  player stops as by its button, and the status says "Sleep timer:
  playback stopped." A timer that ends while nothing plays ends
  without a word. A page in the background is given fewer moments by a
  phone: the stop may come a little late there, never early.
- **At the end of the episode** nothing follows by itself (section
  5.13): not the next episode, and not the rest of this one when it
  comes later (section 5.5). The button to play then goes on with the
  next episode, as after any end.
- **Not kept:** a timer belongs to the page that is open. Loaded again,
  the page has none.
- **In the empty stage** the button waits, dimmed, like the two beside
  it: there is nothing to stop.

Tried by hand with generated data, in one browser: 30 minutes chosen,
the button and its number, the word of the status, "off" in the list;
the moment brought forward by hand - stopped, with its word, the button
as before; the end of the episode chosen - stopped there, the next
episode not begun, and begun by the button to play; the three layouts,
light and dark, widths of 320, 360, 390 and 1024 pixels with six
buttons in the row of the stage. The self-test covers the reckoning
(`sleepOf`, `minutesLeft`).

Not tried: the list a real phone opens - the choice was made by script;
a page in the background of a phone, the locked screen; Firefox,
Safari; a screen reader.

### 5.20 The player of one show

A station has pages of its shows, and the player there should hold that
show and nothing else. Decided: the element of the player on a website
names the show, `data-show="Morning Show"`, and `embed.js` passes it on.

- **By its name,** as a listener reads it - not by a number, which
  nobody at a website knows, and of which one programme may have
  several (section 5.12). Names are compared as with the favourites
  (`nameKey`): capital letters and spaces make no difference, and shows
  of the same name are one.
- **What such a player is:** the list of that show as "Shows" opens it
  (section 5.17) - its episodes of every day that is online, the newest
  first - without the row of the views, without the field to find a
  show, without the head of the show: the page around it says what it
  is. Going on by itself (section 5.13) stays within the show. A link
  to an episode of another show is not followed there. Where the
  station offers its app, the way to it stays (section 5.12).
- **Nothing of it online:** the player says so and stays that show; the
  next programme that has an episode of it shows it. Where the station
  tells dates, the next one of the show stands below (section 5.17).
- **A show the station keeps out of the view of the shows** is shown
  here all the same: the website asked for it by its name. Where shows
  of the name are of both kinds, the player is of those that are not
  kept out, as the row of that name is.
- **The cost of a name:** a show that is renamed at the studio is gone
  from its page until the website names it anew.
- **On the page of the player the same word is a link:** `?show=<name>`
  opens the show among the others, with its head and the way back to
  all shows. The word leaves the address as soon as it is read
  (`withoutWord`), like the one of who came to install the app: the
  address the page keeps is that of the player. A frame may carry the
  word in its address too.

Tried by hand with generated data, in one browser: pages of a pretend
website with the stage and the list, a show kept as two shows of one
name in different spelling - both in one list -, playing and going on
to the next of them; a name nothing is online of - the word, and no
row; the link on the page of the player, the show opened and the
address without the word.

Not tried: a real website; the schedule layout of such a player was
looked at only as far as its list; Firefox, Safari; a phone.

### 5.21 A link that is handed on

A link to a moment was copied and pasted. On a phone that is a detour,
and wherever a link is shown as a card - a messenger, a social network,
a mail program - the one of the player showed nothing but its address.

- **The share menu of the device,** on a phone and a tablet, where the
  browser has one (`navigator.share`): the button for the link hands
  over the name of the show with that of the station, and the link.
  What the listener does with it is theirs. Put away, nothing is said;
  refused by the browser, the link is copied as before. On a computer
  the button copies: the share menu there is a list of few programs,
  and the link is usually wanted in a field that is open already.
- **Why the page of the player cannot be the card of an episode:**
  whoever shows a card fetches the page behind the link and reads its
  head. It runs no script, and the part of an address after `#` never
  leaves the device that follows the link. The player is one page for
  everything, and what it shows is named after `#` (section 5.4).
- **So the page says what the station is** (`cards.head`): its name with
  "Listen again", "The programme of the last 28 days, to listen to
  again.", and - where the address of the player is known - that
  address and the logo of the station. Written into the head of
  `index.html` by the run (section 5.1), in the language of the
  configuration: a card has one language.
- **And every episode has a page of its own, its card**
  (`e\<id>.html`, `rastarewind/cards.py`): the name of the show, "Broadcast
  of 18 December 2026, 14:00–15:00" by the clock of the station with the
  first line of what is said about the episode or the show, the picture
  of the show - or the logo -, the address of the card. Nothing the
  list of the player does not say. Considered and not chosen: a card
  for every moment (there is no end of them, and nothing to show for
  one), and a service that answers by the address (section 1: static
  files).
- **The link that is handed on leads to the card:**
  `.../e/<id>.html#t=<seconds>`, where the programme names the folder of
  the cards (`cards`, section 5.2). The card leads on by a script of
  its own, `lead.js`, which reads the moment after `#` - a word the
  server never sees - and replaces the card in the history of the
  browser by the player, `../#e=<id>&t=<seconds>`. No `refresh` in the
  head: it could not carry the moment, and some who show cards follow
  it. A browser that runs no script shows a link. Inside the installed
  app the way leads to where the app starts, so that the player wears
  what the app wears.
- **The address of the page stays what it was:** `#e=...&t=...` is what
  the page writes into its own address, what a notification opens and
  what an old link says. A player in a page of another website hands on
  the address of that page (section 5.10), which has no card of this
  program.
- **Only with `public_base_url`:** a picture has to be named by its
  whole address, and a card without one is hardly worth the detour.
  Without that setting, or with the master switch off, no episode has a
  card, the programme names no folder, and a link is the address of the
  player. No setting of its own.
- **An episode that is gone keeps its page for a year** (`LEAD_DAYS`),
  with nothing of the episode in it: what the station is, and the way
  on to the player, which says that the episode is no longer available.
  A link in an old conversation leads somewhere. What the public folder
  tells of an episode that is offline is its number, which the link
  carried anyway. The year counts from the day the episode left the
  list; a page that is only said anew - another name of the station -
  keeps its day.
- **Written before the list names them** (`list_pass`): a link the
  player hands on finds its card. A card that is already right is not
  touched; one appears whole or not at all.
- **A card is a page of the station's address,** and what it says comes
  from the studio: every word is written as text, and the page allows
  one script, that of the player's own address (its content security
  policy), and no other source. Search engines are asked not to list
  it.
- **What those who show cards ask for** differs and changes. Looked up
  in December 2026: one large messenger wants the picture by its whole
  address, a few hundred kilobytes at the most and at least 300 pixels
  wide; the pictures here are 512 pixels at their longer side and are
  never made larger (section 3.8), so a small picture of a show may be
  passed over there.

Tried by hand with generated data, in one browser: the head of the page
and cards of episodes, read as text, with names that hold `<`, `"` and
`&`; a card opened with a moment - the player at that episode and that
moment, the card not in the history; the card of an episode that is
gone - the player and its word; the share menu, put in the place of the
browser's by a page of the trial: what was handed over, put away,
refused; a computer copying. `tests/test_cards.py` covers what is
written and when it goes, the self-test the links (`cardsOf`,
`cardLink`).

Not tried: what a real messenger, a social network or a mail program
shows of a card - none has fetched one; the share menu of a real phone;
a card opened inside the installed app; Firefox, Safari.

### 5.22 The Back key of a phone

Inside the app (section 5.12) the Back key of an Android phone ended
what played: the app has one page and writes nothing into its history
(section 5.4), so the key means "leave", the browser closes the page,
and the sound goes with it. The Home key and a change to another app
leave the page open - the browser plays on in the background, with its
card among the notifications. Decided: while something plays, the page
takes the key once.

- **A page cannot do what the Home key does.** It has no way to put its
  app into the background. What a browser offers is a request to close
  something, which the Back key of a phone raises before it leaves the
  page (`CloseWatcher`): a page that holds one gets the key, and the
  key is used up by it.
- **Held while something plays:** asked for when play begins
  (`holdBack` in `startPlaying`), given back without a word when
  nothing plays any more (`letBack`) - by the button to pause, at an
  end without a next episode, by the sleep timer, by a pause of the
  system, with a file that cannot be played. While nothing plays the
  key closes the app as it always did.
- **The key that was taken:** the app stays open, the sound goes on,
  and a note says so: "Still playing", and below it "Back once more
  closes the app."
- **The note is not to be overlooked** - the key after it closes the
  app. A word in the line of the status, tried first, was too quiet on
  a phone. The note stands above the page at the lower edge of the
  screen, near the thumb that gave the key, in the colour of the
  station (`--rr-accent`, the writing in `--rr-on-accent`), with three
  bars that move as long as it shows; who asks the device for no
  movement sees them stand. It is a layer of the browser (`popover`,
  set by hand): at the edge of the screen wherever the page was moved
  to, and none the Back key is asked for - the next key closes the
  app, as the note says. It goes after six seconds, with a touch of
  the page - the page takes a key again then - and when nothing plays
  any more. A browser that has no such layer says the two sentences in
  the line of the status.
- **Once for a touch.** After a key was taken the page asks for the
  next one only when it has been touched again (`reach`, on the events
  that say somebody is there, section 5.13): two keys in a row always
  close the app. This is the page's own rule - nobody is to be kept in
  an app, and what a browser allows a page here is not the same in
  every browser. The keys of a headset and the card of the system are
  no touch; nor is the key of a keyboard that asks to close.
- **Only there:** in the app (`installed`), on an Android phone or
  tablet, on the page of the player itself, in a browser that has
  `CloseWatcher` - the rule is `takesBack`. Not in a tab of a browser,
  where the key leads back to the page before; not on a website; not on
  an iPhone, which has no such key; not on a computer.
- **Nothing is written into the history** for it: a link to a moment
  and the way out of the app stay what they were.

Tried on one Android phone with the three keys of the system, inside
the installed app, while the word still stood in the line of the
status: the Back key was taken once while it played, and the sound
went on.

Tried by hand with generated data, in one browser, on a page of the
trial that believes it is the app on an Android phone - the key of the
keyboard that asks to close standing in for the Back key: taken once
while it played, with its note, the sound going on; a second key
without a touch not taken; taken again after a touch; not taken while
paused; not taken on the page that is not the app. The note: at the
lower edge of the screen with the page moved down; gone after its time
and with a touch of the page; in German; at widths of 320, 375 and 768
pixels; light and dark; its bars standing - the browser of the trial
asks for no movement. The self-test covers the rule (`takesBack`).

Not tried: the note on a real phone, and its bars moving; the gesture
that stands for the Back key on other phones; a pause that is no touch
of the page while the note shows; a sheet of the page open while
something plays, which the browser asks first; other browsers on
Android; a tablet with a keyboard; a screen reader.

## 6. Telling somebody

Without it nobody is told when deliveries stop: the log and the result of
the task have to be looked at. A message goes out by Telegram or by mail,
each off until it is set up (`rastarewind/notify.py`).

- **It rides on the run.** There is no second task and no service: after
  its work a run looks at how it ended and at what it has received, and
  sends what there is to send. So the check is as often as the run, and as
  absent: a server that is down or a task that no longer runs tells
  nobody. That gap can only be closed from outside - by the export at the
  studio, which sees a failed upload first hand, or by a watcher
  elsewhere. Neither is built.
- **Four troubles:** no recording for `silence_minutes`; three runs in a
  row with errors (one bad run between good ones is the file somebody was
  listening to, not a trouble); a refused file; little space on the drive.
  A run that broke off counts as a bad run.
- **Two more where a station sends notifications** (section 5.16): more
  new devices than usual, and a list of devices that is nearly full.
  The run hands the notifier what its look at the devices found. A rush
  is one run; it is told as a trouble that is over when an hour has
  passed without another, so that a sender who comes and goes makes one
  message and not a row of them. A run that did not look - it broke
  off, or the look went wrong - neither tells nor calls off.
- **Told when it begins, when it lasts, when it is over.** Every run would
  be every five minutes. A trouble that ended before anybody could be told
  is not called off. One message per run carries everything.
- **What it remembers lies in a file of its own** (`notify.json` in the
  data folder), not in the state file: a run that cannot open its state
  must still be able to say so, and the layout of the state stays as it
  is. The time of the last delivery is kept there too - the run tells the
  notifier how many recordings it took.
- **A message counts as told when one way has taken it;** when none has,
  the next run tries again. Sending has ten seconds per way and can
  neither fail a run nor hold it up for long; what goes wrong is a warning
  in the log.
- **The messages carry no particulars** - no file name, no name of a
  show, no text of an error: with Telegram they pass a service of others,
  and the log is where the particulars are.
- **Secrets in files of their own.** The configuration names the file
  with the token of the bot and the one with the password of the mailbox,
  and can be shown without them. The address of a call to the Bot API
  holds the token, so no error repeats an address, and nothing hangs on an
  error that could. A mail server is spoken to encrypted (STARTTLS or
  TLS); unencrypted only on the machine itself.
- **No library:** one HTTPS call for Telegram, the mail client of the
  standard library for mail.

Tried: the logic with ways that only keep what they are given; the call to
the Bot API against a stand-in on this machine (the form it gets, its
errors, an address nobody answers); the mail against a stand-in that
speaks as much of the protocol as one message needs, with and without a
login.

The real Bot API showed what the stand-in could not: the certificate of
the service is checked against the authorities the store of Windows
holds, which on a server are few until a program of Windows itself has
asked for more. The program names that failure and does not send without
the check; that it cannot mend it is a weakness of a notifier, and the
remedy so far is a second way. **Never sent for real:** anything by
mail - no encrypted connection to a mail server has been spoken to.

## 7. Counting who listened

A station wants a place to see who listens. Decided: no web application,
no login in this program, no service on the server -
a counting step in the run (`rastarewind/stats.py`) and one page the run
writes (`rastarewind/report.py`). Who may see the page is a matter of the
web server. Settings stay in the configuration file.

- **The source is the access log of the web server.** The player sends
  nothing home, and that stays so - what it keeps in a browser, the
  favourites (section 5.12) and where a listener stopped (section
  5.18), never leaves it. What
  the log holds of an address is decided where the log is written
  (operation guide, section 6); the counting takes the address as it
  finds it.
- **It is the first pass of a run**, before anything is taken offline: a
  request is matched to its episode by the random name of its file, and
  the state forgets a name with the file. For the same reason a log can
  only be counted while its episodes are online - there is no counting
  backwards.
- **A file of its own** (`stats.sqlite`): the layout of the state file
  stays as it is, and the sums can be deleted without touching the
  operation. It keeps its own copy of what an episode was (show, start),
  because the state forgets episodes after a while.
- **Counting is no part of the work of a run.** What goes wrong is a note
  (`notes` in the result of a run): in the log, in `status`, not in the
  result of the task and not a reason to tell somebody.
- **Reading goes on where it stopped:** the place is an offset together
  with a checksum of the first line of the file. Another first line, or a
  file shorter than the offset, means the log was rolled over or emptied:
  the rolled file that begins with the known line is read to its end
  (also when it is compressed), then the new one from its beginning. A
  last line without its end is left for the next run. Nothing is written
  down before a reading is complete, so a reading that breaks off is
  simply done again.
- **A play:** the requests of one device for one episode, with no pause
  longer than 30 minutes, once they amount to 30 seconds of audio -
  whether the listener chose the episode or the player went on to it
  (section 5.13). A
  browser fetches an episode in a few large requests, and a jump is a new
  request: counting requests would count jumps. Half a minute keeps out
  what only looked at a file; half an hour lets a pause be a pause. Both
  are constants, not settings.
- **Seconds from bytes:** bytes sent, at the bit rate of the file, at most
  the length of the episode. This is what was delivered, not what was
  heard - browsers fetch ahead, some a whole episode at once - and the
  page says so and calls it "delivered". Hearing could only be measured
  by the player reporting it, which it does not do.
- **Caddy writes a request down when it has ended,** with how long it
  took. A play begins when its first request began (time of the line
  minus its duration); audio that is still being sent is not counted yet.
- **A device** is a checksum over a random secret of the installation,
  the address as logged and the `User-Agent`. It is kept per day, for the
  day and the day after, to count listeners and visitors of a day; then
  the rows go and the day is two numbers. A play that may still go on is
  kept under a checksum of device and episode until half an hour has
  passed. No address and no `User-Agent` is written anywhere.
- **Visitors** are devices that fetched `programme.json` - the script of
  the player does that, a program that only asks for the page does not.
- **Left out:** requests whose `User-Agent` says it is a program.
  Strangers asking for files that do not exist - half of all lines of a
  young address - never reach the counting because they name no episode.
- **Days and hours are those of the station:** the offset from UTC of the
  newest episode the extract reported.
- **The page:** one file, no script, nothing fetched, its style inside it
  (its own policy allows inline style and nothing else). Numbers of the
  last seven days; plays, delivered hours and listening devices per day;
  shows ranked; the hour of the day; the days since the broadcast; the
  episodes played most. One measure per chart, all in one colour, each
  with its values as a table below it and the value of a column in its
  tooltip. Light and dark follow the device. Names of shows are written
  as text. Thirty days, twenty shows, forty episodes: fixed.

- **RASTATIME shall see the sums too,** under its Analytics. The studio can
  reach this server only as the SFTP account of the inbox, and this server
  cannot reach the studio at all. So the run puts the sums into a folder of
  the inbox, `outbox/`, as one file the export may fetch in the session it
  opens anyway ([RASTAREWIND_EXPORT_STATS.md](RASTAREWIND_EXPORT_STATS.md)):
  numbers and the ids RASTATIME gave, no names. Written to a `.part` name
  and renamed, like a delivery; the receiver knows the folder and does not
  call it foreign. A setting (`studio_file`) takes the file away again, and
  so does a run that counts nothing: sums from the time the counting was on
  must not stand for today. (At first only the setting did, and taking the
  whole section out of the configuration left the last file lying.) Nothing
  is opened on this server for it and nothing is sent: a RASTATIME that does
  not fetch loses nothing.

Tried: the tests (`tests/test_stats.py`) with generated log lines - plays,
pauses, replaced files, programs left out, the day of the station, what
is kept and for how long, a log rolled over and emptied, an unfinished
line. Thirty invented days, written and counted day by day (6,144 lines,
540 plays), and the page of them looked at in one browser of the Chromium
family: wide and at 375 px, light and dark. The entry for the web server
(operation guide, section 6) with Caddy 2.11 at an address of the machine
only: 401 without the password, the page with it, nothing else of the
data folder.

**Not tried:** a log that Caddy itself has rolled over; any browser of
another family for the page; fetching the file for the studio through
the SFTP server.

## 8. Open

- Of section 3.4: `.m4a` in the pattern of the export. The document on
  the RASTATIME side has to take over `delivered_until` and the
  confirmation of revision g as the copy here has them.
- The short silence at the join of two recordings stays for now (section
  3.6). Asked of the RASTATIME side: can the recorder keep its encoder
  running across the hour? With pieces shorter than an hour (section
  3.9): whether every piece begins with the lead-in of a new encoder.
- When its window is made longer the studio delivers the older hours
  again, the oldest first and before the newest, and the notifier takes
  the wait for a silence. Open with it: whether a repeated recording is
  a sign of life to the notifier, and the order in which RASTATIME
  delivers again.
- Nobody is told of a server that is down, nor of a message that cannot
  be sent (section 6).
- Pictures (section 3.8): the covers of tracks are kept and not shown.
- A conversion of the state file for the next layout (section 1).
- Other browsers and real devices (section 5.7). The app (section 5.12)
  has not been installed on a phone by this side.
- What a real messenger shows of a card, and the share menu of a real
  phone (section 5.21).
- Later stages: sections inside an episode; layer 2 (section 4.2); a
  delivery target other than a local folder (upload to external web
  space); formats other than MP3.
