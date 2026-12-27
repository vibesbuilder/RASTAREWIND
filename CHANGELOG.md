# Changelog

## Unreleased

## 0.4.1 - 2026-12-27

### Changed

- Inside the app on an Android phone the Back key of the phone no
  longer ends at once what plays. That key closes the app, and the
  sound ends with it. While something plays, the page now takes the
  key once: the app stays open, the sound goes on, and a note at the
  lower edge of the screen, in the colour of the station, says that it
  still plays and that Back once more closes the app. The next key
  closes the app as before; the page takes another one only after it
  has been touched again. While nothing plays, in a tab of a browser
  and in the player on a website the key does what it did.
- On an iPhone or iPad the question whether to install the app shows
  the way of the browser the page is opened in, in three steps with
  the signs that browser draws. In Safari an arrow points to the bar
  that has the share button - on an iPad the question hangs at the top
  for it. Chrome, Edge and Firefox get the steps without an arrow.
  Brave, which has no "Add to Home Screen" there, is sent to Safari,
  with a button that copies the address of the player. Before, one
  sentence named "the share button", and the share button of the
  player was taken for it. The entry among the buttons opens the
  question again.

### Fixed

- An episode that went offline while somebody was still fetching its
  file made every run end with an error for as long as that lasted -
  with a listener who had paused, for hours -, and the notifier told
  of runs that keep failing. Nothing was wrong: the file could not be
  deleted, and it was emptied at once, as it is now. Such a file is no
  error of a run any more. The log has a line and `status` a note
  while it waits, and the first run that finds it free deletes it. A
  file that can be neither deleted nor emptied is an error as before.

## 0.4.0 - 2026-12-27

### Added

- "Programme": every date has the star of its show, on the page of the
  player and in the app. A show can be marked where its date stands -
  also one nothing is online of yet. A show that is kept out of the
  shows altogether (below) has none.
- "Shows": below the episodes of an opened show stands when the show is
  on air next, where the studio delivers what it has planned. The
  player of one show on a website says it too, also while nothing of
  the show is online.
- Shows can be kept out of the view "Shows". A new section `[shows]` of
  the configuration names shows that are not in its list but found by
  its search (`search_only_ids`, `search_only_names`,
  `search_only_types`), and shows that are neither in the list nor
  found (`hidden_ids`, `hidden_names`, `hidden_types`). Such a show is
  published like every other: the days show it, and so does the
  programme of the days ahead. Where shows of one name are partly kept
  out - the repeat of a show that is called like the show - the row of
  that name counts and opens the others alone. `programme.json` and
  `upcoming.json` say it with a key `list` of a show; a player from
  before passes it over.
- A show that is neither in the list nor found is no favourite either:
  it has no star, its episodes and dates are not among the favourites
  of a listener who marked a show of the same name, and nobody gets a
  notification for it. Who marked a show hears of the show, not of its
  repeat. A show that is found by the search alone stays a show like
  the others in all of that.
- The receiver takes the type a show has at the studio - `type` of a
  show in the data extract, with `code` and `name` - and keeps it, so
  that `[shows]` can name types: `hidden_types = ["repeat"]`. Proposed
  to RASTATIME as revision i of the contract
  (`docs/RASTAREWIND_EXPORT_SHOW_TYPE.md`); until the studio sends
  types, a list of types leaves out nothing. The state file keeps its
  layout.
- Who marks a show is asked whether the device shall get notifications:
  a sheet at the lower edge of the page with the name of the show,
  "Switch notifications on" and "Not now". At every mark, for as long
  as the device gets none - where the station sends notifications, the
  browser can show them and has not been told to block them. The sheet
  stays and says what came of the answer.

### Changed

- The switch for notifications is to be seen. In the view of the
  favourites it is a large button in the colour of the station, "Switch
  notifications on", while the device gets none, and a small button
  with a full bell once it does. The bell among the buttons of the
  stage wears the colour of the station and a dot at its corner
  (`--rr-alert`, a new colour of the style sheet). A bell that waits
  for a touch rings a few times when it appears - not on a device that
  asks for less movement.

### Updating

- `[shows]` goes into the configuration only after the program has been
  updated, and comes out of it before a way back: a program from before
  refuses a section it does not know.
- Where notifications are on, start the task of their service again
  after the update, as after every update (operation guide, section
  10).

## 0.3.0 - 2026-12-22

### Added

- A row of views above the list, in every layout and in the player on a
  website: "Days" - the player as it was -, "Shows", "Favourites" and
  "Programme". The page opens with the days.
- "Shows": every show there is something to listen to of, by its name
  and with its picture, and a field that finds one by a part of its
  name - with or without the accents on its letters. A show opens to
  its episodes of every day that is online, the newest first, with its
  star where the page keeps favourites. Shows of the same name are one,
  as with the favourites. What is typed stays in the page.
- "Programme": what is planned for the days ahead, of every show - a day
  at a time, with the days, the steps of a week and the sheet of the
  days the player has for what is online. There where the studio
  delivers what it has planned. A date cannot be played.
- The stage has the switch for notifications among its buttons as well,
  before the way to the app: a bell without a word, there for as long as
  the device gets no notifications and gone once it does. What comes of
  a touch is said in a line below the stage, which goes again after
  twenty seconds. The switch in the view of the favourites stays as it
  is. A browser that can show no notifications has no bell; an iPhone
  that has the page in Safari has it, and a touch says that
  notifications come with the app.
- The page of the player and the app go on where a listener stopped,
  where the app is switched on. A row says how much of its episode is
  left - "45 min left", with a line as long as what was heard - or
  "Heard". An episode that was begun goes on at that moment when it is
  chosen, and one that was heard to its end starts anew. Opened without
  a link, the page shows the episode listened to last at its moment,
  ready to go on. The moments are kept by the browser, on the device,
  for as long as their episodes are online, and are sent nowhere.
- A sleep timer among the buttons of the player, in every layout and in
  the player on a website: stop in 15, 30 or 60 minutes, in 2 or 3
  hours, or at the end of the episode. The button with the moon opens
  the list the device has for a choice; while a timer runs, the button
  says how many minutes are left.
- On a phone and a tablet the button for the link opens the share menu
  of the device, with the name of the show and the link to the moment.
  A computer copies the link as before.
- A link shows as a card where links are shown so - in a messenger, a
  social network, a mail program. The page of the player says in its
  head what the station is: its name, what there is to listen to, its
  logo. And every episode that is online has a small page of its own,
  `e/<id>.html`, that says what the episode is: the show, the day and
  the time, the first line of its description, the picture of the
  show. The link the player hands on leads to that page, and the page
  leads on to the player at the moment the link names. The pages are
  written where `public_base_url` is set; nothing else is to be set.
  Links of the form that was handed on before lead where they did.
- The player of one show on a website: `data-show="Morning Show"` on
  the element of the player shows the episodes of that show alone, of
  every day that is online, and goes on from one of them to the next.
  And a link to a show on the page of the player:
  `?show=Morning%20Show` opens it among the shows.

### Changed

- The favourites are one of the views: the button with the star among
  the buttons of the stage, and above the days in the other layouts, is
  gone. The star of a show stays where it was, and an opened show has
  one too.
- What is planned for the days ahead is published without the app as
  well: `upcoming.json` is written wherever the studio delivers dates
  and `upcoming_days` is not 0, and the player - also the one on a
  website - shows it as "Programme". A station that wants no dates on
  its page sets `upcoming_days = 0`.
- A link to an episode that is followed while the list shows something
  else leads back to the days, where the episode can be seen.
- What the browser keeps on the page of the player, where the app is
  switched on, is two things now: the names of the favourite shows, and
  where the listener stopped in the episodes that are online. The
  operation guide has the words for a station that tells its listeners
  what is kept on their devices (section 3, "The player as an app").
- The public folder has one more file of the player, `lead.js`, and,
  where `public_base_url` is set, a folder `e` with a page for every
  episode. The page of an episode that went offline says nothing of the
  episode any more and stays for a year: a link in an old conversation
  still leads to the player, which says that the episode is gone.

### Fixed

- An episode that is not online to its end was said to be on air for as
  long as its last piece had not come, also after its end. From the end
  of the episode on the list now says "Available up to 16:00 - the rest
  follows soon" in place of "On air - available up to 16:00", and a
  listener who waits at the end of what is there reads "The rest follows
  soon." The word changes at the end of the episode by itself; the
  programme need not be read again for it.

## 0.2.0 - 2026-12-22

### Added

- Notifications, switched on by a new section `[push]` of the
  configuration (off unless set; it needs `[app]` and `public_base_url`
  with https). In the view of the favourites the page of the player and
  the app have a switch "Notifications"; a device that is switched on is
  told of every episode of a marked show, once, as soon as the whole of
  it is online, and a touch on the message opens the player at that
  episode. What it takes on a server: the Python package `cryptography`
  (the first package the program asks for, and only for this), a service
  that runs all the time and takes in the devices
  (`python -m rastarewind push-serve`, on this machine only, behind one
  path of the web server), and outgoing connections to the push services
  of the browsers. `python -m rastarewind push-test` sends a message to
  the device that was switched on last; `status` says how many devices
  are told. The operation guide has the steps and what is kept of a
  device (section 3, "Notifications").
- Devices that are none do not fill the list of notifications. The
  first thing a device gets, with the next run, is a message that says
  notifications are on; a device for which its push service does not
  take that message is forgotten again. The service lets one network
  address bring five new devices in ten minutes - counted in memory,
  written nowhere - beside the twenty a minute for all, and no more
  than 500 devices wait to be confirmed at a time. The notifier tells
  when more new devices ask than usual and when the list is four fifths
  full. `status` says how many devices wait to be confirmed.
- The logo of the station can be set in the configuration: `station_logo`
  names a PNG, JPEG or WebP file. It is made for the player like a
  delivered picture and comes before the logo RASTATIME delivers. A file
  that cannot be used is said by every run, and the logo from before
  stays.
- `docs/DELIVERY.md`: delivering without RASTATIME - what a sender of
  another automation system has to send at least, in which order, and
  what may be left out.
- The player as an app, switched on by a new section `[app]` of the
  configuration (off unless set). The run writes a manifest and symbols
  for the home screen of a phone - from a picture named there or from
  the logo of the station, on a square of a colour that can be set -,
  and the app starts in a layout of its own (`stage` unless set). The
  page of the player offers to be installed where a browser can do it;
  the player on a website shows a link to the app instead, "More
  features in the app".
- Favourites, with the app switched on: a listener marks shows with a
  star, and the list can show the episodes of the marked shows alone,
  from every day that is online. A show is marked by its name, so the
  mark holds for every show called the same - a studio may keep one
  programme as several shows, one for every hour it is on air. They are
  kept in the browser, on the device, and only on the page of the
  player itself.
- `bars` in `[app]`: the colour of the bars a phone shows around the app
  and of its screen while it starts. Empty - as it is unless set -, the
  bars go with the page: its script names what stands at the upper edge
  of the page, in light and in dark.
- A symbol for the tab of a browser, `favicon.png`, made by the run:
  from the picture named as `favicon`, with or without the app; else,
  with the app, from what its symbols are made from - of a logo what can
  be seen of it, without the room around it and with nothing behind it.
- `docs/OPERATION.md`, section 6: moving the player to another address -
  what belongs to the address, and the order of the steps.
- When the favourite shows are on air next: where the studio delivers
  what it has planned, the list of the favourites has a second view,
  "Coming up", with the dates of the marked shows day by day - on the
  page of the player and in the app. The receiver reads a new, optional
  key `upcoming` of the data extract for it
  (`docs/RASTAREWIND_EXPORT_UPCOMING.md`, proposed to RASTATIME as
  revision h of the contract; the contract version stays 1), and the run
  writes the dates as `upcoming.json` next to `programme.json`. A new
  setting `upcoming_days` says how many days ahead they reach (30 unless
  set, 0 for none). Nothing changes until a studio delivers the key. The
  state file gets a table more and keeps its layout.
- `testdata --days-ahead N`: a generated delivery whose extract says what
  is planned for N days ahead.

### Changed

- Where a show has no picture, the player shows the logo of the station
  in its place: beside what is said about an episode and in the stage,
  as on the lock screen before. The same where the picture of a show
  does not load. A logo is shown whole, never cut to a square.
- In the stage layout the logo of the station also stands in the stage
  before an episode is chosen.
- In the stage layout the app has its place among the buttons of the
  stage, before the one for the link: the list of the favourites - a
  star alone where the player is narrow -, the entry to install and, on
  a website, the link to the app, the last two as a button with the sign
  of a phone in the colour of the player; on a website a line below the
  stage says what the button is for. The star of a show stands
  beside how long the opened episode is. The other two layouts are as
  before.
- The colour of `[app]` is the colour behind the symbol only; it used to
  be the colour of the bars of the app as well. An app that is installed
  shows the change when the phone reads its manifest again.
- The player no longer keeps nothing at all in the browser, where a
  station switches the app on: the favourite shows are kept there. With
  the app off - as it is unless set - nothing has changed.
- At the end of an episode the player no longer stops where a later
  episode is online: it goes on with the one that was broadcast next,
  whatever list is open. It does so for `play_on_hours` - a new setting,
  4 unless set - while the listener touches nothing, then stops at the
  end of an episode and asks; play goes on. `play_on_hours = 0` keeps
  the player as it was. An episode gone on to is counted as a play.
- On a phone or a tablet the page of the player asks its visitors
  whether to install the app: a sheet at the lower edge of the screen,
  once in every opening of the page until the app is installed, never
  inside the app. It comes when the browser is ready to ask its own
  question, which the button of the sheet then brings; on an iPhone it
  comes at once and says the way of Safari.
- The link to the app in the player on a website leads to installing:
  who follows it is asked by the same sheet, on a computer too - one
  touch before the browser asks its own question, which a browser lets a
  page ask only after a touch of the page itself.
- A row a listener chooses stays where it was looked at and then comes
  into the middle of the room the list has, below the stage or above the
  bar of the other layouts; a row higher than that room shows its
  beginning.
- In the stage layout the star of a show is a button like those of the
  stage, which is seen on a card.
- The buttons in the colour of the player are brighter under a pointer
  only. After a touch on a phone such a button stayed brighter than the
  same button on the next page.

### Fixed

- Choosing an episode in a long list could put the page to its top, the
  chosen row far below what could be seen: the list stood empty for a
  moment while it was made anew. The same could happen when the
  programme was read anew. The list is now made beside the page.

## 0.1.0 - 2026-12-18

The first release.

### Added

- Core of stage 1: cut plan over hour recordings, cutting without
  re-encoding, state in SQLite, publishing under random names, hard expiry,
  removal of withdrawn, changed and excluded episodes, orphan sweep, retention
  of hour recordings, single-run lock.
- Configuration file (TOML) with master switch and exclusion list.
- Command line: `run`, `status`, `dev-load`.
- Development input: a folder of recordings and a programme file.
- Generator for test recordings whose tone tells the time.
- Interface contract for the RASTATIME export (version 1; confirmed for
  both sides on 12 December 2026).
- Receiver for the RASTATIME export: the inbox is emptied at the start of
  every run. Audio parts are checked against their meta file (size,
  SHA-256) and copied into the raw folder with the file times of the
  studio; cue files and the data extract are taken over; what fails its
  check is moved aside and reported. Repeated, replaced and late deliveries
  are handled; uploads in progress are left alone.
- Completeness of an hour is told from what has arrived (cue file, or audio
  of a later hour), or from `delivered_until` in the extract when present.
- Pieces shorter than an hour (revision g of the contract, 17 December
  2026): the receiver takes recordings named after the minute a piece
  begins at (`<HH>-15`, `<HH>-30` ...), reads the length of a piece from
  the meta file and the cue file (`segment_minutes`; an hour where they say
  nothing) and moves the completeness mark piece by piece. A piece whose
  name, length and creation time do not go together is taken and tells
  nothing about what has been delivered. The contract copy stands at
  revision g and now holds the pictures and the listening figures as its
  sections 13 and 14. The test data generator delivers in pieces
  (`testdata --inbox ... --piece-minutes 15`). **An update to this version
  comes before the studio shortens its pieces** (operation guide, section
  10).
- The player steps by weeks once there are more than eight days to offer
  (`publish_days` above 7). `schedule`: a second pair of arrows goes a week
  back and on, the marks of the days stand in sevens, and the name of the
  day opens a calendar of the days there are, for mouse and keyboard.
  `list` and `stage`: the row shows seven days, with an arrow at either
  end for a week. A step of a week lands on the same day of the week, or
  as near to it as the days go. With eight days or fewer nothing changes.
  New texts in both languages; the self-test covers the reckoning.
- Setting `inbox_dir`; `status` shows the inbox, the data extract in use,
  the day of the station and refused files.
- The test data generator can deliver the way the export does
  (`testdata --inbox`).
- The player: a page of static files in the public folder, put there by
  every run. Days, the episodes of a day, listening, a time line in the
  clock times of the station that shows holes in the recording, jumping,
  links to a moment of an episode (`#e=...&t=...`), English and German.
  No library, no build step, nothing loaded from elsewhere, no cookies.
- `programme.json` in the public folder tells the player what is online; it
  lists nothing while the master switch is off, nothing of an excluded show
  and nothing expired.
- An episode that is still on air is published as far as the recordings
  reach and again, longer, as more arrives. The replaced file stays online
  for an hour for who is listening to it; the player goes on with the
  longer one by itself.
- Settings `language` (English or German when the browser asks for neither)
  and `theme_css` (colours and font of the station).
- `python -m rastarewind.devserver`: a web server for development that
  serves the public folder to this machine only and answers range requests;
  `/embed-test` shows the player inside a frame.
- Self-test page for the script of the player (`tests/web/selftest.html`).
- `status` shows how far a running episode is published and how many
  replaced files are still online.
- Operation guide (`docs/OPERATION.md`): folders, configuration, scheduled
  task, an entry for the web server, what to keep in its access log, going
  online, day to day, updating.
- Two layouts of the player, setting `layout`: `"schedule"` (the default:
  one day at a time, the episodes along a rail of the day under night,
  morning, afternoon and evening, the controls floating above the list) and
  `"list"` (the days as a row of buttons, the episodes with a line of
  description and their length, the controls at the lower edge).
- Dark colours, setting `scheme`: `"light"` (the default), `"dark"`, or
  `"auto"`, which follows the device of the listener.
- A page that embeds the player can ask for a layout and for colours:
  `?layout=list`, `?scheme=dark`.
- Looks of a station: 26 variables - 13 colours each for light and dark,
  six for the type, seven for space and shape. `config/theme.example.css`
  is a template that names all of them.
- Font files (`.woff2`, `.woff`) in the folder of the station's style sheet
  are served next to the player; the page allows fonts from its own address.
- The narrow form of the player follows the width of the player, not that
  of the window.
- A third layout, `layout = "stage"`: the controls large at the top, where
  they stay while the list moves - a big play button, the name of the
  show, the time of day above the handle of the time line and clock times
  below it. Before an episode is chosen the stage invites to choose one.
  Below it the days as tiles of a week and every episode as a card. A page
  that embeds the player can ask for it: `?layout=stage`.
- The colours the shows have in the calendar of RASTATIME
  (`background_color` in the data extract) are taken over and listed in
  `programme.json` as `colour` of a show. The stage layout draws them as
  the stripe of a card. They appear with the first extract that arrives
  after the update; the state file keeps its layout.
- The programme file for development (`dev-load`) and the test data
  generator can name a colour for a show.
- The colours of the shows in the other two layouts: the list draws them
  as a stripe at the edge of a row, wider on the chosen one; the schedule
  fills the mark of an episode on the rail of the day with them, and the
  chosen episode keeps its ring. A show without a colour looks as before.
- Messages when something is wrong, and when it is over: no recording
  for `silence_minutes`, three runs in a row with errors, a refused file,
  little space on the drive. By Telegram and by mail, each off until it is
  set up in the new section `[notify]`; the secrets lie in files of their
  own. `python -m rastarewind notify-test` sends a test message, `status`
  names the ways. The notifier keeps a file `notify.json` in the data
  folder.
- A proposal for an addition to the interface contract: pictures of shows
  and covers of tracks, delivered into a folder `images/` under the name
  their content gives them and named in the data extract
  (`docs/RASTAREWIND_EXPORT_PICTURES.md`).
- Counting who listened, from the access log of the web server (the JSON
  log of Caddy), switched on by `access_log` in the new section `[stats]`:
  every run reads what the log has got and adds it to sums in a file of
  its own, `stats.sqlite` - plays and delivered audio per day and episode,
  listening and visiting devices per day, plays per hour of the day.
  Nothing that leads back to a device is kept longer than two days. The
  player still counts nothing.
- A page with the sums of the last 30 days, written by every run into
  `report\` in the data folder - beside the public folder, not in it; one
  file without a script. The operation guide has an entry for Caddy that
  serves it behind a password. `status` says whether counting is on and
  where the page is.
- The sums also go into the inbox, as `outbox/stats.json`, for RASTATIME
  to fetch and show under its Analytics: numbers and the ids RASTATIME
  gave, nothing else. `studio_file = false` in `[stats]` takes the file
  away. The receiver leaves the folder alone. Proposed to the RASTATIME
  side as an addition to the interface contract
  (`docs/RASTAREWIND_EXPORT_STATS.md`).
- Pictures of shows, as the proposed addition to the contract describes
  them: the receiver takes pictures from `images/` in the inbox when
  their content is what their name says, and refuses the others; the run
  makes a file of each for the player (`public\img\`, at most 512
  pixels, nothing embedded carried over) and removes what no show names
  any more. The player shows the picture of the show with the chosen
  episode and hands it to the lock screen. Covers of tracks are kept and
  not shown yet. `testdata --inbox --pictures` delivers pictures.
- A run can end with notes: what went wrong beside its work - the
  counting - is in the log and in `status`, and the run is good all the
  same.
- Embedding by a script: `embed.js`, put into the public folder with the
  player, makes the player a part of a page of a website - an element
  with `data-rastarewind` and one line of script. The player lives in a
  shielded part of the page, wears the font of the page, and leaves its
  title, its language and its address alone; a copied link leads to the
  page of the website. The frame stays. For this way the web server of
  the player has to allow the website to fetch from it
  (`Access-Control-Allow-Origin`) and must not let browsers keep
  `embed.js` (operation guide, sections 6 and 8).
- The development server shows a page that takes the player in by a
  script (`/embed-script-test`) and can let a page at another address
  fetch from it (`--allow-origin`).
- The licence: GNU Affero General Public License, version 3 (`LICENSE`).
  How a security problem is reported: `SECURITY.md`.

### Changed

- An episode that has expired comes back when `publish_days` is made
  longer, as far as recordings lie around its time - at once for what the
  raw folder still holds, later when the studio delivers older recordings
  again. It gets a new name. Before, an expired episode was final. Not for
  a remainder of two hours or less, and no cut is spent on an episode
  without recordings. The operation guide, section 10, says in which order
  to raise `raw_retention_days`, `publish_days` and the window at the
  studio.
- A link to a moment (`#e=...&t=...`) starts the episode it names: the
  link that opened the page, and a link followed in the open page. Before,
  the episode stood at its moment and waited for a click - it still does
  where the browser lets no page play by itself. A page that is loaded
  again, or come back to in the history, starts nothing; of several
  players in one page of a website the first one starts.
- Operation guide, section 5: how the scheduled task runs under an
  identity of its own - LOCAL SERVICE with the name Windows gives the
  task - instead of SYSTEM, which rights that name needs, and what was
  learned in doing it. The program is unchanged.
- In the stage layout the picture of the show stands in the stage too,
  beside the name of what plays: a square no higher than the name and its
  lines, so the stage keeps its height. Where the player is narrow it is
  smaller, as large as the play button there. The schedule and the list
  are as before.
- Times of the clock are written as they are said, the hour without a
  nought before it, in every layout: 0:00, 7:05:09. A span of time has
  room around its dash: 0:00 – 5:00 instead of 00:00–05:00. In the list
  the beginnings end below one another.
- The stage is lower: 222 pixels instead of 282 on a desktop, 200 instead
  of 222 where the player is narrow. The time of day rides below the
  handle of the time line, on the row of the clock times, and a time it
  stands on makes way; a notice stands among the buttons, not on a line
  kept free for it; the name of the show is a little smaller. The bar of
  the list lost its line for a notice the same way: 125 pixels instead
  of 151.
- A card of the stage says when and what: time span and name. How long the
  episode is and what it is about open with the chosen episode, the
  length first.
- Expiry goes by the calendar days of the station: an episode stays online
  on the day it began and on `publish_days` days after it and goes at the
  station's midnight; never later than `publish_days` plus one day and one
  hour after it began. Before, it was the end of the episode plus
  `publish_days` times 24 hours.
- State file layout 3 (checksum of a recording, day and UTC offset of an
  episode, how far a cut reaches, replaced files). There is no conversion:
  a state file of an earlier trial has to be deleted.
- `index.html` in the public folder is the player; before, it was an empty
  file that kept a web server from listing the folder.
- The copy of the interface contract follows the revision released with
  RASTATIME 1.16.0, and since then the one of 1.17.0 (revision c: the
  recordings at 192 kbps, figures of the volume). Nothing in it changes
  what the receiver does.
- A show without a name in the data extract is left out with its episodes;
  before, the whole extract was refused.
- The player looks different: without the settings above it now shows the
  schedule layout. `layout = "list"` is nearest to what it was.
- A style sheet of a station (`theme_css`) has to set its variables on the
  element of the player, `.rr { ... }`. Set on `:root`, as before, they have
  no effect any more. Two variables have new names: `--rr-soft` is
  `--rr-surface`, `--rr-track` is `--rr-rail`. New is `--rr-mark`, the
  accent as a line; a style sheet that sets `--rr-accent` should set it too.
- An update of the program comes before the new settings: an older program
  refuses a configuration that names `layout` or `scheme`, and one of the
  step before refuses `layout = "stage"`.
- The development server names the content types of the files of a public
  folder itself, fonts included.
- The contract names `delivered_until` in the data extract (sections 5 and
  7 of the copy in this repository): how far the studio has delivered, and
  what the sender promises with it. The receiver has read the key from the
  start; nothing changes in the program.

### Fixed

- Pictures that came with a palette - most logos and drawings - were made
  smaller with a palette of ffmpeg's own: grain in plain areas and
  coloured fringes at edges, seen at full size. Whether a picture is seen
  through is now asked of the picture and not of its format: where it is,
  the player gets a PNG with all its colours, otherwise a JPEG in which
  every point keeps its own colour. Files made with a palette before are
  made anew by the next run, without a setting.
- The file with the sums for the studio no longer stays behind when the
  counting is switched off by taking `access_log` or the section `[stats]`
  out of the configuration: a run that counts nothing removes it. Before,
  only `studio_file = false` did.
- A keyboard keeps its place in the player: a day button stays the same
  button when it is pressed, and after choosing an episode the focus is on
  its button again. Before, both were replaced by new ones.
