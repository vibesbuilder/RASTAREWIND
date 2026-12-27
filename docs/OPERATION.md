# Operation

How RASTAREWIND is set up on a server and kept running. The server is a
Windows Server; the commands are PowerShell, run as administrator. Host
names and addresses are examples.

Why things are the way they are is in the
[architecture notes](ARCHITECTURE.md); this page is about doing.

## 1. What is where

| Folder | What it holds |
|---|---|
| `C:\rastarewind-app` | the program: a clone of this repository at a fixed commit |
| `C:\rastarewind-data` | everything the program keeps, and its configuration |
| `C:\rastarewind-web` | the entry for the web server and its access log |

Only `C:\rastarewind-data\public` is served to the world; the page with the
sums of who listened (`C:\rastarewind-data\report`, section 6) is shown to
nobody until the web server is told to. All three folders
are closed to everyone but SYSTEM and Administrators; the SFTP account of
the studio may write in `C:\rastarewind-data\inbox` and nowhere else.
Where the scheduled task runs under an identity of its own (section 5), it
may change the data folder, read the program and the access log, and no
more.

What has to be on the machine:

- Python 3.11 or newer. Nothing is installed into it: the program uses the
  standard library only - but for a station that sends notifications
  (section 3), which need one package.
- `ffmpeg.exe` and `ffprobe.exe`.
- The OpenSSH server that comes with Windows, for the inbox.
- A web server with a certificate, for the folder `public\`.

Disk space: an hour of MP3 is 58 MB at 128 kbit/s and 86 MB at 192 kbit/s.
The recordings are kept `raw_retention_days` days around the clock,
the published episodes `publish_days` days and the day they were broadcast.
The cue files go by whole days: those of a day are deleted when that day
lies `raw_retention_days` and two more days back. So the folder `raw`
always holds the cue files of one to two days whose recordings are gone
already; they are a few kilobytes each.
Ten days of recordings and eight days of a programme that runs around the
clock are about 37 GB at 192 kbit/s; thirty days of recordings and 29 days
of that programme (`publish_days = 28`) about 122 GB.

## 2. The program folder

```powershell
git clone --no-checkout https://github.com/vibesbuilder/RASTAREWIND.git C:\rastarewind-app
git -C C:\rastarewind-app checkout --detach <commit>
icacls C:\rastarewind-app /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
```

The program runs from a folder of its own, at a commit somebody chose, and
not from a folder in which somebody develops: what a task starts every five
minutes must not change because a file was edited. Whoever can write in
this folder runs code as the account of the task - hence the permissions.

## 3. The data folder and the configuration

```powershell
New-Item -ItemType Directory C:\rastarewind-data
icacls C:\rastarewind-data /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
Copy-Item C:\rastarewind-app\config\rastarewind.example.toml C:\rastarewind-data\rastarewind.toml
```

In `rastarewind.toml`:

| Setting | Set it to |
|---|---|
| `enabled` | `false` for now - the master switch (section 7) |
| `data_dir` | `"C:/rastarewind-data"` |
| `public_base_url` | the address of the player, with a trailing slash |
| `language` | `"en"` or `"de"`: for a browser that asks for neither |
| `layout` | `"schedule"`, `"list"` or `"stage"`: how the player lays itself out (below) |
| `scheme` | `"light"`, `"dark"`, or `"auto"` - dark where the device of the listener asks for it |
| `play_on_hours` | for how many hours the player goes on from episode to episode while nobody touches it (below); `4` unless set, `0` for a player that stops at the end of every episode |
| `upcoming_days` | how many days ahead the player lists what is planned - the programme of every show, and with the app the dates of the favourite shows -, where the studio delivers it (below); `30` unless set, `0` for none, 60 at the most |
| `theme_css` | the style sheet with the looks of the station (below); empty for the looks of the player |
| `station_logo` | the logo of the station, shown where a show has no picture (below); empty for the one RASTATIME delivers |
| `favicon` | a picture for the tab of a browser (below); empty for one made from the logo of the station, where the app is switched on |
| `ffmpeg_dir` | the folder of `ffmpeg.exe` - a task does not have the search path of a user |
| `publish_days` | how long an episode stays online: the day of its broadcast and this many days more (7 unless changed, 30 at the most). Not more than the number of days the export of RASTATIME looks back |
| `raw_retention_days` | how long the recordings are kept (10 unless changed, 90 at the most): two days more than `publish_days` or longer, so that whatever is online can be cut again |
| `[notify]` | who is told when something is wrong, and how (section 9); nobody, until a way is set up |
| `[stats]` | `access_log`: the access log of the web server, to count who listened (section 6); nothing is counted until it is set |
| `[app]` | the player as an app on the home screen of a phone, with favourites (below); off until it is switched on |
| `[shows]` | shows the view "Shows" of the player leaves out: not in its list, or neither in the list nor found by its search - and then no favourites either (below); none until some are named |

The file is read at the start of every run; a change takes effect with the
next run and needs no restart. A key the program does not know is an error
and the run does nothing: look at the result of the task after every change.

The other folders (`inbox\`, `raw\`, `public\` and so on) are made by the
first run. Once RASTATIME delivers pictures of shows, two more appear:
`pictures\` with the pictures as they came - never served - and
`public\img\` with the files the program made of them for the player. A
picture that is not what its name says, or that cannot be made smaller, is
refused like any other delivered file (section 9). `public\img\` also
appears with a logo of the station set in the configuration (below).
With the player as an app (below) the run adds `public\manifest.json`
and `public\app\` with the symbols, and `public\favicon.png`, the symbol
for the tab of a browser (below) - that one also without the app, where a
picture is named for it.

### The looks of the station

Three layouts: `"schedule"` shows one day at a time, the episodes along a
rail of the day, the controls floating above the list; `"list"` shows the
days as a row of buttons, the episodes with a line of description, the
controls at the lower edge; `"stage"` shows the controls large at the top,
where they stay, the days as tiles and every episode as a card with its
time span and its name - how long it is and what it is about open when it
is chosen. With more than eight days to offer, every layout also steps by
weeks. Times are written as they are said: 0:00 – 5:00. To look at
them before deciding, add `?layout=schedule`, `?layout=list` or
`?layout=stage` to the address of the player, and `?scheme=dark` or
`?scheme=light` for the colours.

Every layout shows the colour a show has in the calendar of RASTATIME: the
mark of an episode on the rail of the schedule is filled with it, a row of
the list and a card of the stage have a stripe in it. Nothing is to be set
for it: the colours come with the data extract. After an update of the
program they appear with the next extract that arrives, not before; a show
without a colour, or with one that cannot be read, is drawn plain - an
empty mark, no stripe in the list, a grey one on a card.

At the end of an episode the player goes on with the episode that was
broadcast next, without a click: the next one in the order of the
broadcast that is online - whatever day or list the listener looks at,
and into the next day. It goes on like that while somebody is there.
`play_on_hours` says for how many hours it does so while the listener
touches nothing - no click, no key, no button of a headset or a lock
screen: 4 unless set, 24 at the most. After that it stops at the end of
the episode that plays and asks whether somebody is still listening;
play goes on with the next episode. With `0` the player stops at the end
of every episode.

- After the newest episode that is online there is none to go on with:
  the player stops there. It does not wait for the one after it.
- The number bounds what a page that was left playing draws from the web
  server: the hours of the setting, and what is left of the episode that
  plays when they are over.
- The report page (section 6) cannot tell an episode the player went on
  to from one that was chosen: both are plays. With this switched on, the
  episodes after much-heard ones count more plays than before.
- The player on a website follows the same setting. A change is online
  with the next run; a page that is open keeps what it was loaded with.

Colours, fonts, sizes, spacing and width go into a style sheet of the
station, in a folder of its own:

```powershell
New-Item -ItemType Directory C:\rastarewind-data\theme
Copy-Item C:\rastarewind-app\config\theme.example.css C:\rastarewind-data\theme\station.css
```

and in `rastarewind.toml`: `theme_css = "C:/rastarewind-data/theme/station.css"`.

- The template names every variable with the value of the player and says
  what it is for. Change what is to differ and delete the rest. There is
  one set of colours for light and one for dark; fill in both if the player
  can ever be dark - by `scheme`, or because a page asks for it.
- A change is online with the next run. Look at the page afterwards, in
  both sets of colours: a typing error in a value is passed over by the
  browser without a word, and nothing checks whether text can be read on
  its background.
- **A font of the station:** put its files (`.woff2`, `.woff`) into the
  same folder and name them in the style sheet, as the end of the template
  shows. Every run serves the font files of that folder next to the player
  and removes those that are gone from it. A file with another ending is
  not served. A name may hold letters, digits, dot, dash and underscore;
  a file may have up to 5 MB. Give a font that changes a new name. Whether
  a font may be handed out like this is a matter of its licence.
- If the style sheet or its folder cannot be read, the run says so (result
  1, and a line in the log) and leaves online what is there.

**The logo of the station.** Where a show has no picture of its own, the
player shows the logo of the station in its place: beside what is said
about an episode, in the stage of the stage layout and on the lock screen
of a phone. The same goes for a picture of a show that does not load. In
the stage layout the logo also stands in the stage before an episode is
chosen; the other two layouts show nothing of the player until then.

- Where RASTATIME delivers pictures, the logo set there arrives with them
  and nothing is to be done.
- To name one here - another one, or because nothing delivers one -, put
  the file next to the style sheet and name it in `rastarewind.toml`:
  `station_logo = "C:/rastarewind-data/theme/logo.png"`. It comes before
  the delivered one.
- A PNG, JPEG or WebP file of 2 MB at most; a drawing in lines (SVG) is
  saved as PNG first. It need not be a square: a logo is shown whole,
  never cut. A PNG one can see through stays one, so it stands on the
  background of the player in light and in dark - a logo with a white
  background is a white field in the dark player.
- The file is not served as it lies there. Every run makes a file for
  the player from it, 512 pixels at its longer side, as it does with a
  delivered picture. A change of the file is online with the next run.
- A file that cannot be read or is no picture is said by every run until
  it is put right (result 1, and a line in the log); the logo from before
  stays online meanwhile.
- With no logo at all, a show without a picture has none, as before.

**The symbol in the tab of a browser** (favicon). The page of the player
names one where there is one:

- With the app switched on (below) nothing is to be done. The run makes
  the symbol, `public\favicon.png`, from what the symbols of the app are
  made from: the picture named as `icon`, else the logo of the station.
  Whole, and without the square of a colour the symbols of the app stand
  on - a tab would show that as a box. Of a logo it is what can be seen:
  what is seen through around it is cut away, so that the logo is as
  large as a tab lets it be. A logo one cannot see through keeps its
  ground; a PNG with nothing behind the logo looks best.
- To name another - or one without an app -, put a picture next to the
  style sheet and name it in `rastarewind.toml`:
  `favicon = "C:/rastarewind-data/theme/favicon.png"`. It comes before
  the others and is taken as it is.
- A PNG, JPEG or WebP file of 2 MB at most, 16 pixels a side at the
  least; a square is best. The run makes `public\favicon.png` from it:
  the picture whole, and seen through around it where it is no square,
  96 pixels a side - or as large as the picture is, where that is less. A
  PNG one can see through stays one. A browser puts the symbol on a
  light tab and on a dark one: choose a picture that stands on both.
- The page names the symbol from the run after the one that made it;
  until then, with the app, the symbol of the app. A browser keeps such
  a symbol for a long time; the page names it with a mark of its
  content, so that a new one is taken.
- A file that cannot be read or is no picture is said by every run until
  it is put right; the symbol from before stays online meanwhile.
- It is the symbol of the page of the player. A website that takes the
  player in (section 8) keeps its own.

### Days, shows, favourites, programme

Above the list the player has a row of words, and each is a way through
what there is ("Tage", "Sendungen", "Favoriten", "Programm" in German).
The page opens with the first.

- **Days:** the episodes of one day, as the layout shows them.
- **Shows:** every show there is something to listen to of, in the order
  of the names, each with its picture and with how many episodes are
  online. A field above finds a show by a part of its name; capital
  letters and accents make no difference, and every word that is typed
  has to stand in the name. A show opens to its episodes of every day
  that is online, the newest first; "All shows" leads back. Where the
  studio keeps one programme as several shows of the same name, they
  are one row. Below the episodes of an opened show stands when it is
  on air next ("Next date"), where the studio delivers what it has
  planned.
- **Favourites:** on the page of the player and in the app, where the
  app is switched on (below).
- **Programme:** what is planned for the days ahead, of every show, a
  day at a time - where the studio delivers it
  ([RASTAREWIND_EXPORT_UPCOMING.md](RASTAREWIND_EXPORT_UPCOMING.md)).
  A date cannot be played; it says when to listen. `upcoming_days` says
  how far ahead it reaches: the rest of the day and that many days after
  it, 30 unless set. The page can only list what the studio delivers,
  so the studio has to look at least as far ahead; a change of plan
  there is on the page with its next extract. On the page of the player
  and in the app every date has the star of its show: a show can be
  marked where its date stands, also one nothing is online of yet. A
  show that is kept out of the shows altogether (below) has no star.

The player on the website has the row too, without the favourites. With
`upcoming_days = 0`, or while the studio delivers no dates, there is no
"Programme" and the public folder holds no `upcoming.json`. The shows
are the shows of what is online; which of them the view leaves out is
set as follows.

**Shows that are not in the list.** A station may not want every show in
the view "Shows" - the repeats of its shows, a news bulletin that is on
air every hour, the shows of a partner. Two lists in a section of their
own:

```toml
[shows]
# not in the list, but found by a listener who types its name
search_only_names = ["News"]
# neither in the list nor found
hidden_names = ["Night Mix", "Late Lounge"]
hidden_types = ["repeat"]
```

Each of the two takes names, ids and types - six keys in all:
`search_only_names`, `search_only_ids`, `search_only_types` and
`hidden_names`, `hidden_ids`, `hidden_types`. A show that both lists
name is hidden.

- **By its name** is the simplest: the exact name as the player shows
  it; upper and lower case do not matter. It holds for every show of
  that name - where the studio keeps one programme as several shows,
  one entry names them all.
- **By its id** (`hidden_ids = [41, 57]`) names one show alone, and
  holds when the show gets another name. The id is the number the show
  has in RASTATIME; the player has it too - in `programme.json` of the
  public folder every show stands under its number.
- **By its type** names every show of that type (below).

What the lists do, and what they leave as it is:

- **Published all the same.** Such a show is published like every
  other: the days show it, and so does the programme of the days ahead.
  Links to its episodes and their cards stay what they are.
- **Found by the search alone** (`search_only_...`): everywhere else a
  show like the others. It has its star, a listener who marked it has
  it among the favourites and is told of its episodes.
- **Hidden** (`hidden_...`): in the days and in the programme, and
  nowhere else. It is no favourite - it has no star, its episodes and
  dates are not among the favourites, and nobody gets a notification
  for it. That holds for a listener who marked it before it was hidden
  too; the mark is kept on the device and counts again when the show is
  let in.
- **Shows of one name.** Where a hidden show is called like one that is
  not - the repeat of a show under the name of the show - the row of
  that name stays, and it counts and opens the episodes of the other
  shows alone. So do the favourites: who marked the name has the
  episodes of the show, and is told of them, without those of its
  repeat.
- **No way leads to a hidden show** in that view: a link `?show=<name>`
  to it opens the days. The player of one show on a website
  (section 8) shows it all the same - there the website asks for the
  show by its name.
- **What was online before is not told later.** A show that is taken
  out of the hidden ones brings notifications for its episodes from
  then on, not for those that were online already.
- **Types** are the show types of the studio. RASTAREWIND learns them
  from the data extract, once the studio sends them
  ([RASTAREWIND_EXPORT_SHOW_TYPE.md](RASTAREWIND_EXPORT_SHOW_TYPE.md)).
  A type is named by its code or by its name, as the station calls it;
  upper and lower case do not matter. Until the studio sends types, a
  list of types leaves out nothing: name ids or names meanwhile.
- A change of the lists is on the page with the next run; a change of a
  type at the studio with its next extract.

Going back to a program from before the section: take `[shows]` out of
the configuration first.

Going back to a program from before the dates: take `upcoming_days` out
of the configuration first, and delete `upcoming.json` from the public
folder - the older program neither names nor removes it.

### Links, cards and the sleep timer

**A link that is handed on.** The button for the link copies a link to the
moment that plays; on a phone and a tablet it opens the share menu of the
device. Where links are shown as cards - a messenger, a social network, a
mail program - a link to the player shows what it leads to:

- the address of the player itself: the name of the station, a line of
  text ("The programme of the last 28 days, to listen to again."), the
  logo;
- a link to an episode: the name of the show, the day and the time, the
  first line of what is said about the episode or the show, the picture
  of the show - or the logo, where it has none.

For that the run writes a small page for every episode that is online
into the folder `public\e\` - its card -, and the link the player hands on
leads to it: `https://rewind.example.org/e/1234.html#t=600`. Followed in
a browser, the card leads on to the player at once, at that episode and
that moment. Nothing is to be set but `public_base_url`, which has to
begin with `http://` or `https://`: a picture is named by its whole
address. Without it the page still says its name and its line of text,
no episode has a card, and a link is the address of the player, as it
was. The cards speak the language of the configuration (`language`).

What to know of it:

- The web server serves the folder `e` like the rest of `public\`; no
  entry of its own is needed. A card may be kept by a browser for a
  short time or not at all - it is a few lines.
- Whoever shows a card fetches the page and the picture from the web
  server: such requests stand in the access log, from the addresses of
  those services, and they are no listeners. The counting of who
  listened (section 6) goes by the programme and the audio files, and
  takes no card.
- A card is fetched once and then kept by most of those services, for
  days with some. A changed picture or name shows there later, or not
  for a link that was handed on before.
- An episode that goes offline keeps its page for a year, with nothing
  of the episode in it: a link in an old conversation leads to the
  player, which says that the episode is no longer available. After
  that year the page is deleted. With `enabled = false`, or without
  `public_base_url`, the next run empties the folder.
- Links of the form the player handed on before
  (`https://rewind.example.org/#e=1234&t=600`) lead where they did. It
  is also what stands in the address of the page while somebody
  listens.
- Going back to a program from before the cards: delete the folder `e`
  and the file `lead.js` from the public folder - the older program
  neither writes nor removes them, and cards of episodes that go
  offline would stay as they are.

**A link to a show.** `https://rewind.example.org/?show=Morning%20Show`
opens the page of the player with that show - its episodes of every day
that is online. By the name of the show as the player shows it; capital
letters make no difference, a space is written `%20`. For the player of
one show on a page of the website, see section 8.

**The sleep timer.** Among the buttons of the player, in every layout and
on the website: a button with a moon. It offers to stop in 15, 30 or 60
minutes, in 2 or 3 hours, or at the end of the episode, and shows how
many minutes are left while a timer runs. Nothing is to be set, and
nothing of it is kept.

### The player as an app

A phone can put the page of the player on its home screen. Opened from
there it fills the screen like an app, without the bars of a browser - it
is the same page, and needs a connection as the page does. With it the
page of the player keeps the favourite shows of its listener, and where
the listener stopped. Off until it is switched on, in a section of its own
in `rastarewind.toml`:

```toml
[app]
enabled = true
name = ""
icon = ""
colour = "#ffffff"
bars = ""
layout = "stage"
```

| Setting | What it is |
|---|---|
| `enabled` | `true` switches it on: manifest, symbols, the entry to install, the favourites |
| `name` | the name below the symbol, 45 characters at most - a home screen shows about twelve. Empty: the name of the station as RASTATIME gives it |
| `icon` | a picture of one's own for the symbol. Empty: the logo of the station |
| `colour` | behind the symbol: `"#rrggbb"`, white unless set |
| `bars` | the colour of the bars of the phone around the app, and of its screen while it starts: `"#rrggbb"`. Empty: they go with the page (below) |
| `layout` | how the app lays itself out: `"stage"` unless set. The page and the website keep their layout |

**The symbol.** Every run looks whether the symbols in `public\app\` are
still made from what the configuration names, and makes them anew if not.
They are never seen through: a home screen puts a colour of its own behind
what lets it through.

- From the logo of the station, with `icon` empty: the logo stands whole
  in the middle of a square of `colour`, with room around it. Choose a
  colour the logo stands well on - for a logo one can see through, this
  colour is its background.
- From a picture of one's own: a PNG, JPEG or WebP file, 2 MB at most,
  512 pixels a side or more (192 at the least). It fills the symbol as it
  is; one that is no square stands whole on the colour. Phones round the
  corners or cut a circle: keep what matters away from the edges.
- With neither a picture nor a logo every run says so (result 1), and a
  phone makes a symbol of its own, mostly of the first letter.
- A file that cannot be read or is no picture is said by every run until
  it is put right; the symbols from before stay meanwhile.

**The bars of the phone.** Above the app a phone shows a bar of its own
- the time, the battery - and below it, on many, the bar with its
buttons. On Android they wear a colour the app names.

- With `bars` empty they go with the page: the page names what stands at
  its upper edge - the stage, or its background - in light and in dark,
  as it is at that moment. While the app starts and the page is not there
  yet, they wear `colour`, the one behind the symbol.
- With a colour in `bars` they wear that one, always, and so does the
  screen while the app starts: `bars = "#000000"` for black bars, around
  a light page too.
- What the lower bar wears is the business of the browser that installed
  the app, and not the same in every version: some take it from what the
  app named when it was installed, some from the page. Where it does not
  go with the page, name a colour in `bars`.
- A phone that has the app reads its colours again only now and then
  (below). To see a change at once, remove the app from the home screen
  and install it anew.

**The web server** needs nothing new if it is set up as in section 6: the
manifest is a `.json` file and the symbols are `.png` files in the folder
of the player, and HTTPS is asked for there already.

**Installing**, as a listener does it:

- Android (Chrome, Edge and others): the entry "Install as app" on the
  page of the player, or "Install app" / "Add to Home screen" in the menu
  of the browser.
- iPhone and iPad: the share button of the browser, then "Add to Home
  Screen" - in Safari, Chrome, Edge and Firefox. The page cannot do it;
  its entry shows the way of the browser it is opened in. Brave has no
  such entry there: the way leads through Safari.
- Chrome and Edge on a computer: the entry on the page, where the browser
  offers it, or the sign in the address bar.

The entry is shown on the page of the player only, and not inside the app.

**The page asks.** On a phone or a tablet the page of the player asks its
visitors whether to install the app: a sheet at the lower edge of the
screen - "Put this player on your device as an app?" - with "Install as
app" and "Not now". One touch on the first, and the browser asks its own
question. The sheet comes once in every opening of the page until the app
is installed, and never inside the app. Good to know:

- Chrome and its relatives let a page ask only when they are ready for
  it: after the visitor has touched the page once and has looked at it for
  about half a minute. On a first visit the sheet comes then, not at
  once. A browser that never gets ready - Firefox - shows no sheet.
- An iPhone or iPad hands a page nothing to ask with: the sheet comes at
  once and shows the way of the browser, in three steps with the signs
  that browser draws - the share button, "Add to Home Screen", "Add". In
  Safari an arrow in the colour of the station points to the bar where
  the button is: on an iPad the sheet hangs at the top for that, on an
  iPhone it stays at the lower edge. In Chrome, Edge or Firefox the steps
  come without an arrow. Brave cannot do it: there the sheet says so and
  offers to copy the address of the player for Safari. Where a browser is
  not known for what it is, the last line of the sheet helps: "No such
  entry? Then your browser cannot do it – open this page in Safari." A
  browser there also cannot tell a page that the app is installed, so the
  sheet comes for those who have the app as well.
- On a computer nobody is asked unasked; the entry is there.

The player on the website (section 8) shows a link to the app: it
opens the page of the player and tells it what its visitor came for. That
visitor is asked by the same sheet, on a computer too. Nearer a website
cannot bring its visitors: a browser lets a page ask its question only
right after a touch of that very page. Tell the listeners the address of
the player, or show the link.

In the stage layout both are a button with the sign of a phone, in the
colour of the player, among the buttons of the stage and before the one
for the link; a pointer on it, and a screen reader, are told what it does.
The other two layouts have no player before an episode is chosen: there
the entry stands in a row above the days, and the link below the
episodes.

The link says what the app is good for: "More features in the app"
("Mehr Funktionen in der App" in German). In the other two layouts these
are the words of the link. In the stage layout, where the link is a sign,
they stand as a line below the stage, and the line leads where the
button leads.

**Favourites.** With the app switched on, an opened episode has a star for
its show, and so has a show opened under "Shows"; the view "Favourites"
(above) shows the episodes of the marked shows alone, from every day that
is online. A show is marked by its name: where the studio keeps one
programme as several shows of the same name - the news, as one show for
every hour they are on air -, the star of one marks them all, and one
that is added later under that name is marked too. Capital letters and
spaces make no other name. A show the station hides (`[shows]`, above)
is none of them: it has no star and is no favourite, whatever it is
called. This is on the page of the player and in the
app - not in the player on the website. In the stage layout the star of
a show stands beside how long the opened episode is, in the other two
below what is said about the episode.

**Going on where one stopped.** With the app switched on, the page of the
player and the app keep the moment a listener came to in an episode. A row
says how much is left ("45 min left", with a thin line as long as what was
heard) or that the episode was heard to its end ("Heard"). An episode that
was begun goes on at that moment when it is chosen - the page says so -,
and one that was heard to its end starts anew. Opened without a link, the
page shows the episode listened to last at its moment, ready to go on; the
list stays at the newest day. Like the favourites, this is on the page of
the player and in the app, not in the player on the website.

**The Back key of a phone.** The app has one page, so the Back key of an
Android phone closes the app - and what plays ends with it. The Home key
and a change to another app do not: they leave the app open in the
background, where it plays on. While something plays, the app takes the
Back key once: it stays open, the sound goes on, and a note says so that
is hard to overlook - at the lower edge of the screen, in the colour of
the station (`--rr-accent` of the theme): "Still playing", and below it
"Back once more closes the app." ("Die Wiedergabe läuft weiter", "Noch
einmal Zurück schließt die App."). The note goes after six seconds or
with a touch of the page. The next Back closes the app, as before; once
the page has been touched again, it takes one key more. A browser lets a
page take that key and no more than that: an app
of this kind cannot put itself into the background as the Home key does.
While nothing plays, in a tab of a browser and in the player on the
website the key does what it always did. There is no setting for it.

Where the sound ends although the app was only left by the Home key, look
at the phone: a battery saver, or a limit on what the browser may do in
the background, ends it there. The page cannot change that.

**Coming up.** Where the studio delivers what it has planned
([RASTAREWIND_EXPORT_UPCOMING.md](RASTAREWIND_EXPORT_UPCOMING.md)), the
list of the favourites has two buttons above it: "Online" - the episodes
that can be listened to - and "Coming up" - when the marked shows are on
air next, day by day ("Nachhören" and "Demnächst" in German). A date
cannot be played; it says when to come back. The dates reach as far
ahead as the programme does (`upcoming_days`, above). With
`upcoming_days = 0`, or while the studio delivers no dates, there is no
second button.

What is kept, for a station that tells its listeners what is kept on their
devices - in the storage a browser has for the address of the player (local
storage, two entries):

- the names of the marked shows. They go when the listener takes the stars
  away;
- for the episodes a listener began: the number of the episode, the second
  the listener came to, whether it was heard to its end, and when that was
  noted; and which episode was listened to last. What belongs to an
  episode goes when the episode is no longer online - with the next
  opening of the page after that.

Neither is sent to the server; nobody but the listener sees it, and nothing
is counted. Both go when the listener clears what the browser keeps for
the address. A browser may clear it by itself after a time without a
visit.

**Changing and switching off.** A changed name, colour or symbol is in the
manifest with the next run. A phone that has the app takes it over when it
reads the manifest again - with some that is days later, with others only
when the app is put on the home screen anew. With `enabled = false` the
next run removes the manifest and the symbols, and the page offers nothing
any more; an app that is on a home screen stays there until its owner
removes it, and what a browser kept stays until it is cleared there.

### Notifications

A listener can have a device told when a new episode of a favourite show
is online - on the page of the player and in the app, not in the player
on the website. The player offers it in three places:

- **In the view of the favourites** there is a switch, with a line that
  says what it does. While the device gets no notifications it is a
  large button in the colour of the station, "Switch notifications on"
  ("Benachrichtigungen einschalten" in German); once it does, a small
  button "Notifications" with a full bell.
- **With the layout `stage`** the player has the switch among its
  buttons as well: a bell in the colour of the station with a dot at
  its corner, there for as long as the device gets no notifications and
  gone once it does.
- **When a show is marked,** the page asks: a sheet at its lower edge,
  "Never miss an episode", with the name of the show, "Switch
  notifications on" and "Not now". It asks at every mark for as long as
  the device gets none - not where the browser has been told to block
  notifications of the page, and not on an iPhone that has the page in
  Safari, where notifications come with the app. After a yes the sheet
  stays and says what came of it.

A bell that waits for a touch rings a few times when it appears; a
device that asks for less movement shows it still. The dot wears a
colour of its own, `--rr-alert` in the style sheet of the looks.

The browser asks whether the page may show notifications when one of
the three is touched, and not before. From then on
the device gets a message for every episode of a marked show: the name of
the show, and the day and the time the episode began. A touch on the
message opens the player at that episode.

Off until it is switched on, and it needs the app (`[app]`): the
favourites come with it.

**What is told, and when.**

- First of all that notifications are on: the next run after the switch
  was touched - five minutes at the most, where runs are five minutes
  apart - sends the device "Notifications are switched on." The listener
  sees by it that it works, and the station learns that there is such a
  device ("Devices that are none", below).
- Every episode singly and once: when it is online from its start to its
  end. An episode that is still on air is not told of while it grows.
- At once, at any hour. There is no rest at night, and several episodes
  are not gathered into one message: a show that is on air every hour
  gives a message every hour.
- By the name of the show, as the favourites go: one mark holds for every
  show of that name - but for a show the station hides (`[shows]`,
  above): of its episodes nobody is told.
- Nothing at the start. The first run with notifications on tells of
  nothing that is online already, and so does the first run after a pause
  of more than two hours.
- What comes late is still told: an episode that becomes whole within 48
  hours of its end - after a delivery that stood still for a night, the
  episodes of the night follow one another. Later than that, never.
  Delivered again, an episode is not told of again.
- A device that is switched off or without a network gets the message
  when it is back, for a day; then its push service drops it.

**What it needs on the server** - five things, in this order:

1. *A package.* The encryption of the messages is not in the standard
   library of Python. Into the Python the scheduled task runs with:

   ```powershell
   & 'C:\Program Files\Python311\python.exe' -m pip install "cryptography>=42"
   ```

   It is the one package the program asks for, and only a station that
   sends notifications needs it. Where the task has an identity of its
   own (section 5), that identity has to read the folder the package
   lies in, as it reads Python. Without the package every run says so,
   the page offers no switch, and everything else goes on as before.

2. *The configuration.*

   ```toml
   [push]
   enabled = true
   contact = "mailto:tech@example.org"
   port = 8791
   ```

   `contact` is handed to the push services with every message: whom to
   write to when something is wrong with the messages of the station -
   `mailto:` and an address, or the address of a page (`https://...`).
   Listeners do not see it. `public_base_url` has to be set and to begin
   with `https://`. `port` is where the service of the next step listens
   on this machine.

   After the next run the public folder holds `sw.js` - the worker a
   browser runs to show the messages -, and the data folder a folder
   `push\` with `key.pem` - the key the devices know the station by -
   and a folder `service\` for what the service of the next step
   writes.

3. *A service that runs all the time.* It takes in what the page sends
   when a listener switches notifications on or off or marks another
   show. A task that starts with the machine and is started again when
   it fails:

   ```powershell
   $action = New-ScheduledTaskAction `
       -Execute 'C:\Program Files\Python311\python.exe' `
       -Argument '-m rastarewind push-serve --config C:\rastarewind-data\rastarewind.toml' `
       -WorkingDirectory 'C:\rastarewind-app'
   $trigger = New-ScheduledTaskTrigger -AtStartup
   $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
       -ExecutionTimeLimit ([TimeSpan]::Zero) `
       -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
   $principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\LOCAL SERVICE' `
       -LogonType ServiceAccount -RunLevel Limited `
       -ProcessTokenSidType Unrestricted -RequiredPrivilege SeChangeNotifyPrivilege
   Register-ScheduledTask -TaskName 'RASTAREWIND push' -Action $action `
       -Trigger $trigger -Settings $settings -Principal $principal
   ```

   It listens on this machine alone (127.0.0.1) and needs neither the
   key nor the package. It is the one part that takes what comes from
   outside, so under an identity of its own, as here (section 5), it
   gets far less than a run - one folder to write into, and nothing of
   the key beside it:

   ```powershell
   $task = 'NT TASK\RASTAREWIND push'
   icacls C:\rastarewind-app /grant "${task}:(OI)(CI)RX"
   icacls C:\rastarewind-data\rastarewind.toml /grant "${task}:R"
   icacls C:\rastarewind-data\push\service /grant "${task}:(OI)(CI)M"
   # what a run makes there belongs to the account both tasks share: its
   # owner may read the rights and no more (section 5)
   icacls C:\rastarewind-data\push /grant "*S-1-3-4:(OI)(CI)(RC)"
   Start-ScheduledTask -TaskName 'RASTAREWIND push'
   ```

   Where Python is not open to the group Users - a Python in the profile
   of a user -, the name of this task needs to read and execute its
   folder as well, as the task of the runs does (section 5).

   Its log is `push\service\service.log`: that it listens, when a
   device came or left and how many there are, and that devices are
   turned away, should that happen. It names no device and no address.

4. *One path of the web server.* The page sends to `push/` below its own
   address, and the web server passes that on. For Caddy one line in the
   entry of section 6, above `file_server`:

   ```
       # the devices of listeners: to the service of RASTAREWIND
       reverse_proxy /push/* 127.0.0.1:8791
   ```

   Where the player lies in a folder of its address, the path begins
   with that folder (`/listen/push/*`). From outside:

   ```powershell
   curl.exe -i https://rewind.example.org/push/
   ```

   answers `204` when the service is reached, `502` when it does not
   run, and `404` when the web server does not pass the path on. The
   service answers a page of the player and no other: a request without
   the address of the player as its `Origin` gets `403`.

   With a request the web server has to say from which network address
   it was asked, in `X-Forwarded-For` - Caddy does so by itself. The
   service counts the new devices of an address by it (below) and
   writes it nowhere. Where a web server says nothing, nothing is
   counted by address.

5. *The way out.* The run sends the messages, to the push service of
   each browser: `fcm.googleapis.com` (Chrome and most browsers on
   Android), `*.push.services.mozilla.com` (Firefox), `*.push.apple.com`
   (Safari, iPhone, iPad) and `*.notify.windows.com` (Edge on Windows),
   all on port 443. The program sends to no other place, whatever a
   device hands in.

   Python trusts the authorities the store of Windows holds, and a
   Windows that has not been used much holds few ("Being told" in
   section 9 says more, and what it means to add one). So one push
   service may be reached and another not - and the test below asks one
   device, at one of them. A message that cannot be handed over is tried
   again for twelve hours and then given up; the log of the run names
   the reason, `SSLCertVerificationError`. Letting Windows ask each once
   settles it:

   ```powershell
   foreach ($name in 'fcm.googleapis.com', 'updates.push.services.mozilla.com',
           'web.push.apple.com') {
       try { Invoke-WebRequest "https://$name/" -UseBasicParsing | Out-Null } catch {}
   }
   ```

**Trying it.** Switch notifications on in the app of a phone. With the
next run the phone shows "Notifications are switched on." - that alone
says that everything works. For a message at once:

```powershell
cd C:\rastarewind-app
python -m rastarewind push-test --config C:\rastarewind-data\rastarewind.toml
```

It sends "Notifications work on this device." to the device that was
switched on last, and says how its push service answered - `201` is
"taken". `cannot be reached (SSLCertVerificationError)`: see "Being told"
in section 9, with the address of the push service in place of the one
there. `status` says how many devices are told, how many wait to be
confirmed and how many messages are on their way. The log of the run has
a line whenever a device came and whenever it told somebody:

```
push: 3 new device(s) written to; 3 confirmed, 0 forgotten as none
push: 2 new episode(s), 14 message(s) written; 14 sent, 0 waiting, 0 device(s) gone, 0 message(s) given up
```

**Which devices.** Android: in the app and in the browser. iPhone and
iPad: only in the app on the Home Screen (iOS 16.4 or newer) - in Safari
the switch cannot be pressed, and the line beside it says why; the bell
of the stage says the same when it is touched. A browser on a computer:
yes, while the browser runs. A browser that can show no notifications of
a page has no bell. Whether and how a device
shows a message - with a sound, on the lock screen, at night - is set on
the device.

**What is kept,** for a station that tells its listeners what it keeps.
Of every device that switched notifications on, in
`push\service\devices.sqlite`: the address its browser was given at its
push service - it names the push service, and a long number for the
device -, the two keys the browser made for the encryption, the language
of the page, the names of the marked shows, the day the device came and
the day its page was opened last. No name of a person, no address of a
network, nothing of what was heard. The push service of the browser -
Google, Mozilla, Apple or Microsoft - passes a message on and cannot read
it; it learns that this station sent this device a message, and when.
The requests to `push/` stand in the access log of the web server like
every other (section 6). The service itself is told by the web server
from which network address a new device comes, counts by it for ten
minutes - in its memory - and writes it nowhere.

A device is forgotten at once when its listener switches notifications
off; with the next message after its browser has given the address up -
the push service says so; and after 180 days in which its page was not
opened. Words a privacy notice can start from:

> If you switch on notifications in our player, your browser gives us an
> address at its push service (Google, Mozilla, Apple or Microsoft,
> depending on the browser) and two keys. We keep them with the names of
> the shows you marked and the language of the page, to send your device
> a message when a new episode of one of these shows is online. We keep
> no name and no IP address with them; the address your device comes
> from is used for a few minutes to keep misuse away, and is not
> stored. The push service passes the
> encrypted message on and cannot read it. When you switch the
> notifications off in the player we delete this data at once; otherwise
> we delete it when your browser gives the address up, or after 180 days
> in which you did not open the player.

**Devices that are none.** Whether an address a page hands in belongs
to a device, only the push service of the browser knows - and somebody
who wants to can hand in addresses that are made up. So no device is
counted on before a message was taken for it: the next run writes to
every device that came (above), and one for which its push service does
not take that message is forgotten at once. Where no answer comes at
all, the message is tried in three runs; then the device is forgotten
too, and a real one comes back when its page is opened next. What keeps
such a sender small:

- 10,000 devices at the most, and 500 at a time that wait to be
  confirmed; 500 shows for one device.
- 20 new devices in a minute, whoever asks - and of one network address
  no more than 5 in ten minutes, so that one sender cannot take the
  places of everybody. Listeners who share an address - a mobile
  network, an office - share that number. Beyond these a device is
  turned away, and the page says that notifications could not be
  switched on; a while later it works.
- Somebody is told (section 9, "Being told") when more new devices ask
  than usual - ten a minute over the time since the last run, more than
  one address can bring - and when the list is four fifths full.

What stays: a sender with many addresses can keep new listeners out for
as long as he sends. The list he cannot fill, and nobody who is told
loses anything by it.

**Keeping it.** `push\` belongs into the backup. Without
`service\devices.sqlite` in it nobody is told until each device has
opened the player again - the page hands the device in anew when it is
opened. Without `key.pem` the next run makes a new key; a device then
gets nothing until its page was opened, which asks its browser for a new
address. The same holds for a player that moves to another address: a
browser gives an address for the page it came from, so every device has
to be switched on again there.

**Switching off.** With `enabled = false` the next run takes `sw.js` out
of the public folder and nobody is told any more; the page takes the
worker out of a browser when it is opened there next. Stop the task of
the service and take the line out of the entry of the web server. The
devices stay in `push\service\devices.sqlite` for the day notifications
are switched on again; delete the file to forget them.

Going back to a program from before the notifications: take `[push]` out
of the configuration first - the older program refuses a section it does
not know -, stop the task of the service, and delete `sw.js` from the
public folder, which the older program does not remove.

## 4. The inbox

A station without RASTATIME delivers the same files with a sender of its
own: [DELIVERY.md](DELIVERY.md) says which, and in which order. The
account below is the same for it.

The studio delivers by SFTP. How the server is set up for that, and what it
refuses, is in the architecture notes, section 3.5. What the studio needs
for the settings of the export in RASTATIME: host, port, account, and the
fingerprint of the host key:

```powershell
ssh-keygen -lf C:\ProgramData\ssh\ssh_host_ed25519_key.pub
```

What the server needs from the studio: the public key that RASTATIME made
(into the key file of the account) and the address the studio connects
from (into the firewall rule). The export then delivers the days of its
window, oldest first, and every finished hour a few minutes after it ended
- or every finished piece, where the studio splits its recording into
pieces shorter than an hour (section 10).

The inbox is the folder `inbox` in the data folder, with one folder for
each day (`inbox\2026-12-06\`). What is delivered does not stay there:
every run takes what is complete - audio and cue files into `raw`, the
pictures into `pictures`, the extract into `extract`; a meta file is read
and removed - so the day folders are empty between two deliveries. A name
that ends in `.part` is an upload that is running. One that stays is an
upload that broke off: the run leaves it alone for 24 hours, then deletes
it and writes `stale upload ... deleted` into the log. To look for them:

```powershell
Get-ChildItem C:\rastarewind-data\inbox -Recurse -File -Filter *.part
```

No line means none.

## 5. The scheduled task

```powershell
$action = New-ScheduledTaskAction `
    -Execute 'C:\Program Files\Python311\python.exe' `
    -Argument '-m rastarewind run --config C:\rastarewind-data\rastarewind.toml' `
    -WorkingDirectory 'C:\rastarewind-app'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Minutes 5)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' `
    -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName 'RASTAREWIND run' -Action $action `
    -Trigger $trigger -Settings $settings -Principal $principal
```

- **Every five minutes.** A run that finds nothing to do takes a second.
- **One at a time.** The task does not start a second run while one is
  going, and the program holds a lock file of its own (`run.lock`).
- **The path of `python.exe` in full.** The working directory is the
  program folder, so that `-m rastarewind` finds the program.
- **The account.** SYSTEM is the simplest choice and has far more rights
  than the job needs: a run reads files that come from outside, with
  ffmpeg, and a fault there would have the whole machine. Better is an
  identity of its own, as described below.

Try it once by hand and look at the result:

```powershell
Start-ScheduledTask -TaskName 'RASTAREWIND run'
Get-ScheduledTaskInfo -TaskName 'RASTAREWIND run'    # LastTaskResult 0
Get-Content C:\rastarewind-data\log\rastarewind.log -Tail 20
```

### An identity of its own for the task

Windows gives every scheduled task a name to hang rights on,
`NT TASK\<name of the task>`, when the task runs as the built-in account
LOCAL SERVICE and asks for it. No account is made and there is no
password. The process then is LOCAL SERVICE - an account with few rights
that services of Windows use as well - and carries the name of the task in
addition: what is granted to that name, no other process has.

```powershell
$principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\LOCAL SERVICE' `
    -LogonType ServiceAccount -RunLevel Limited `
    -ProcessTokenSidType Unrestricted -RequiredPrivilege SeChangeNotifyPrivilege
Set-ScheduledTask -TaskName 'RASTAREWIND run' -Principal $principal
```

`SeChangeNotifyPrivilege` lets a process reach a folder through folders it
may not read. A run needs no other privilege.

The rights the name of the task needs:

| Where | Right | |
|---|---|---|
| `C:\rastarewind-app` | read and execute | a run cannot change the program |
| `C:\rastarewind-data` | modify | everything a run keeps |
| `secrets\` and `rastarewind.toml` in it | read | closed to what the data folder hands down |
| the folder of the access log | read | for the counting (section 6); not the folder above it, where the entry of the web server and the passwords of the report page lie |
| the folders of Python and of ffmpeg | read and execute | only where they are not open to the group Users anyway: a Python in the profile of a user, an ffmpeg unpacked by a package manager |

```powershell
$task = 'NT TASK\RASTAREWIND run'
icacls C:\rastarewind-app /grant "${task}:(OI)(CI)RX"
icacls C:\rastarewind-data /grant "${task}:(OI)(CI)M"
icacls C:\rastarewind-data\secrets /inheritance:r `
    /grant "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "${task}:(OI)(CI)R"
icacls C:\rastarewind-data\rastarewind.toml /inheritance:r `
    /grant "*S-1-5-18:F" "*S-1-5-32-544:F" "${task}:R"
icacls C:\rastarewind-web\log /grant "${task}:(OI)(CI)R"
```

What a run makes belongs to LOCAL SERVICE, and an owner may hand out
rights on what is theirs - so may every other process of that account. An
entry for the owner that allows reading the rights and no more takes that
away. It goes on the files at the top of the data folder and on the
folders a run writes into, which are there after the first run; not on
the inbox, whose files belong to the account of the studio and are left
as they are:

```powershell
icacls C:\rastarewind-data /grant "*S-1-3-4:(OI)(IO)(NP)(RC)"
foreach ($folder in 'extract', 'log', 'pictures', 'public', 'raw', 'report', 'work',
        'inbox\outbox') {
    icacls "C:\rastarewind-data\$folder" /grant "*S-1-3-4:(OI)(CI)(RC)"
}
```

- **Windows knows the name only while the task runs that way.** Before,
  `icacls` refuses it (error 1332). On a new server: register the task
  with this principal, give the rights, then let it run. For a task that
  runs as SYSTEM: give the rights first and switch between two runs. The
  rights then go to the SID that
  `schtasks /ShowSid /TN "RASTAREWIND run"` prints, with a tool that takes
  a SID without a name - in PowerShell `GetAccessControl` and
  `SetAccessControl` of the folder with a `FileSystemAccessRule` for that
  SID. A task that is renamed has another name and another SID.
- **Write the rights down before changing them** (`icacls <folder> /save
  <file>`, or the SDDL that `Get-Acl` gives) and compare afterwards. A
  folder that was unpacked elsewhere and moved carries rights from there
  that look inherited; the first change makes Windows work them out anew
  from the place where the folder lies. For an ffmpeg below
  `C:\Program Files` that opens the folder to the group Users.
- **A new version of ffmpeg or Python may lie in a new folder.** The right
  has to be given there again; until then the runs fail.
- **The configuration stays read-only for the task as long as it is
  written in place.** An editor that writes a new file and renames it
  gives the file the rights of the folder again:
  `icacls C:\rastarewind-data\rastarewind.toml` shows it.
- **No compiled files.** The task cannot write into the program folder;
  Python then compiles the program at every start, which took about half
  a second where it was measured. Nothing is to be done at an update
  (section 10): new files take the rights of the folder.
- **What stays.** The process can do what LOCAL SERVICE can: read what is
  open to the group Users, and write the profile of that account.
- **The way back** is the principal from the top of this section, with
  `Set-ScheduledTask`. The rights can stay.

## 6. The web server

RASTAREWIND does not serve anything itself. Any web server will do that

- serves `C:\rastarewind-data\public` and no other folder, over HTTPS;
- shows no list of the folder;
- answers range requests - without them a browser cannot jump in a file;
- does not let browsers keep `index.html`, `embed.js` and
  `programme.json`: the page asks for the programme again and again, and
  the two others name the files of the player as they are now (the audio
  files never change under their name and may be kept);
- for a website that takes the player in by a script (section 8): allows
  that website, and no other, to fetch from here;
- sends the right content types, also for `.js`, `.json`, `.mp3` and font
  files.

An entry for [Caddy](https://caddyserver.com) 2, as
`C:\rastarewind-web\rastarewind.caddy`:

```
rewind.example.org {
	root * C:/rastarewind-data/public
	encode zstd gzip

	header {
		# only the website of the station may put the player into a frame
		Content-Security-Policy "frame-ancestors https://www.example.org"
		# ... and only it may take the player in by a script (section 8)
		Access-Control-Allow-Origin "https://www.example.org"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "no-referrer"
		X-Robots-Tag "noindex"
	}

	# On Windows Caddy takes content types from the registry, which knows
	# none for .js on a server.  Set them here.
	@page path / *.html
	header @page Content-Type "text/html; charset=utf-8"
	@script path *.js
	header @script Content-Type "text/javascript; charset=utf-8"
	@style path *.css
	header @style Content-Type "text/css; charset=utf-8"
	@data path *.json
	header @data Content-Type "application/json"
	@mp3 path *.mp3
	header @mp3 Content-Type "audio/mpeg"
	# pictures of shows, once RASTATIME delivers them
	@jpg path *.jpg
	header @jpg Content-Type "image/jpeg"
	@png path *.png
	header @png Content-Type "image/png"
	# font files of the station, if it has any
	@woff2 path *.woff2
	header @woff2 Content-Type "font/woff2"
	@woff path *.woff
	header @woff Content-Type "font/woff"

	# the page, the script for the website and the programme: the browser
	# asks every time
	@fresh path / /index.html /embed.js /programme.json
	header @fresh Cache-Control "no-cache"

	# without "browse": no list of the folder
	file_server

	log {
		output file C:/rastarewind-web/log/access.log {
			roll_size 100MiB
			roll_keep 200
			roll_keep_for 1440h
		}
		format filter {
			wrap json
			fields {
				request>remote_ip ip_mask {
					ipv4 24
					ipv6 48
				}
				request>client_ip ip_mask {
					ipv4 24
					ipv6 48
				}
				request>headers>X-Forwarded-For delete
				request>headers>Forwarded delete
				request>headers>X-Real-Ip delete
			}
		}
	}
}
```

`Access-Control-Allow-Origin` names one address, and a browser takes no
list there. For a website that answers at two addresses - with and without
`www` - the entry tells each the one it asked from; in place of the line
in the `header` block:

```
	header {
		+Vary "Origin"
	}
	@www {
		header Origin https://www.example.org
		not path /<path> /<path>/*
	}
	header @www Access-Control-Allow-Origin "https://www.example.org"
	@bare {
		header Origin https://example.org
		not path /<path> /<path>/*
	}
	header @bare Access-Control-Allow-Origin "https://example.org"
```

The line with `not path` keeps the page with the sums ("Who listened",
below, where `<path>` is chosen) out of it; an entry without that page
does not need it.

Both forms were tried with a Caddy 2.11 started for it on one machine, asked
with and without the address of a website, for the programme, the scripts,
the page with the sums and an audio file by its head and in part.

Where Caddy already serves other sites, keep this entry in its own file and
add one line to the main configuration - with a `*`, so that a missing file
cannot keep the other sites from starting:

```
import C:/rastarewind-web/*.caddy
```

Check first, then load without an interruption:

```powershell
caddy validate --config <main configuration> --adapter caddyfile
caddy reload --config <main configuration> --adapter caddyfile
```

Two things to know:

- A site address like `http://127.0.0.1:8139` does not keep Caddy from
  listening on every address of the machine. A Caddy started for a trial
  needs `bind 127.0.0.1` in the site.
- In Windows PowerShell 5.1 a script with `$ErrorActionPreference = 'Stop'`
  ends at the first line Caddy writes to its error output, which is where
  it writes everything. Run it as `cmd /c "caddy validate ... > file 2>&1"`
  and look at `$LASTEXITCODE`.

### The access log

The player counts nothing, and what it keeps in a browser - the favourite
shows and where a listener stopped, where the app is switched on (section
3) - stays there. The log of the
web server is the only record of who listened to what, and what it keeps is
a decision of the station. A new host name is found by strangers within
minutes of its certificate being issued, so most of the first lines are
theirs.

The addresses of the listeners can be kept out of the log in two ways. Both
were tried with Caddy 2.11; both leave the browser's description of itself
(`User-Agent`) in the log.

| Filter | The log holds | Good for | Price |
|---|---|---|---|
| `ip_mask` (as above) | the address without its last part: `192.168.1.0`, `2001:db8:1234::` | no single connection can be told from the log | listeners of the same network with the same browser count as one |
| `hash` in place of the `ip_mask` blocks | eight characters made from the address, the same for the same address | counting different addresses exactly | no secret is mixed in: who has the log can try all addresses and find the one behind a value |

`roll_keep_for` is how long the log is kept: `1440h` is 60 days.

A changed filter holds for new lines only. The lines already written can
be removed while Caddy runs - it goes on writing at the beginning of the
file:

```powershell
Clear-Content C:\rastarewind-web\log\access.log
```

### Who listened

With `access_log` in `[stats]` set to the log above, every run reads what
the log has got since the run before and adds it up. Nothing else has to
run, and the player still counts nothing.

| File | What it is |
|---|---|
| `C:\rastarewind-data\stats.sqlite` | the sums: plays and seconds per day and episode, devices per day, plays per hour of the day. Kept `keep_days` days. Deleting the file costs the sums and nothing else |
| `C:\rastarewind-data\report\index.html` | one page with the sums of the last 30 days, written by every run, in the language of `language`. It needs no script and fetches nothing, so it can also be opened from the disk |
| `C:\rastarewind-data\inbox\outbox\stats.json` | the same sums as numbers, for RASTATIME to fetch with its SFTP account and show under its Analytics ([the proposal](RASTAREWIND_EXPORT_STATS.md)). No name, no address, nothing of a device. `studio_file = false` in `[stats]` removes it, and so does a run without `access_log` |

How it counts - the page says the same at its end:

- A **play** is what one device fetches of one episode without a pause
  longer than half an hour, once it amounts to half a minute of audio.
- The **hours** are the audio that was sent, reckoned from the bytes: an
  upper bound of what was heard. A browser fetches ahead of what it plays,
  and some fetch a whole episode at once.
- A **device** is the address as the log has it together with what the
  browser calls itself. With `ip_mask`, listeners of one network with the
  same browser count as one. **Listeners** are devices with a play,
  **visitors** devices whose player fetched the programme.
- Programs that say what they are - search engines, monitors, command
  line tools - are left out. One that pretends to be a browser is counted.
- The web server writes a request down when it has ended: audio that is
  still being sent is not in the sums yet.

What is kept of a device is a value made from that address, the name of
the browser and a random secret of this installation, which lies in
`stats.sqlite`. It is kept for the day and the day after, then deleted; a
day is a number from then on.

A request is matched to its episode by the name of the file, which is
known only while the episode is online. Lines from before `access_log` was
set are counted for the episodes that are still online, and for no others.
A log that Caddy has rolled over is read to its end first, compressed or
not; a log that was emptied (`Clear-Content`) is read from its beginning.

What goes wrong with the counting - the log is not there, it cannot be
read - is a note in the log of the program and in `status`. The run is
good all the same: the result of the task stays 0 and nobody is told.

To switch the counting off, take `access_log` or the whole section out of
the configuration. The next run removes the file for the studio; the sums
and the page stay as they were written last - the page says its day -
until somebody deletes them.

The page is not below `public\`, so nobody sees it until the web server is
told to serve it. Behind a password, in the entry above, before the last
`file_server`:

```
	# the page with the sums: for the people of the station
	redir /<path> /<path>/
	handle_path /<path>/* {
		root * C:/rastarewind-data/report
		basic_auth {
			<name> <hash>
		}
		header Content-Type "text/html; charset=utf-8"
		header Cache-Control "no-store"
		file_server
	}
```

`<path>` is the path of the page at the address of the player, `<name>`
the name to log in with. **Choose both yourself** and tell them to the
people of the station only: Caddy does not count failed attempts, so a
path and a name nobody can look up are worth as much as a long password.
The hash is printed by `caddy hash-password`, which asks for the
password; the password itself is in no file.

The line with the name and the hash can lie in a file of its own, so that
whoever sets the password does not have to edit the entry:

```
		basic_auth {
			import C:/rastarewind-web/<file>.txt
		}
```

with one line in that file - the name, a blank, the hash. Caddy reads the
file when the configuration is loaded: after a change there, reload.
**Mind the name of that file.** Where the configuration of the web server
takes in every file of a folder by a pattern (`import .../*.caddy`), a
file of that folder that fits the pattern is read as a site, and with a
name and a hash in it the whole configuration is invalid - which nobody
notices until the web server is reloaded or started again. So: a name the
pattern does not fit, and `caddy validate` over the whole configuration
after the file is made, not only after the entry is changed.

Validate and reload as above, then:

```powershell
curl.exe -s -o NUL -w "%{http_code}" https://rewind.example.org/<path>/    # 401
```

In a browser the address asks for the name and the password and shows the
page. Without the entry the page is read on the server itself.

### Looking at it from outside

```powershell
curl.exe -sI https://rewind.example.org/                      # 200, text/html, no-cache
curl.exe -sI https://rewind.example.org/programme.json        # 200, application/json, no-cache
curl.exe -s -o NUL -w "%{http_code}" -r 0-99 https://rewind.example.org/<name>.mp3   # 206
curl.exe -s -o NUL -w "%{http_code}" https://rewind.example.org/state.sqlite        # 404
curl.exe -s -o NUL -w "%{http_code}" https://rewind.example.org/raw/                 # 404
```

The names of the audio files are in `programme.json`.

### Another address for the player

The player can move to another address - to a name of its own, for one.
Some things belong to the address and do not move with it:

- **An installed app** (section 3) belongs to the address it was installed
  from. Under the new address it is another app: it is installed anew, and
  the one from before is removed by its owner.
- **Favourites,** and where a listener stopped, are kept by a browser for
  the address. They do not come along; a listener marks the shows again.
- **Links that were handed on** (section 3) name the address they were
  made under. Cards are written for the address in `public_base_url`
  alone.
- **Notifications** (section 3) are given by a browser to the page that
  asked. A device has to be switched on again under the new address; under
  the old one it is told for as long as that address is in
  `public_base_url`, and not after.
- **The lines on the website** (section 8) name the address of the player.
- **A link** to an episode that somebody copied names the old address.

So move before many listeners have the app, and in this order:

1. The new name gets its record in the DNS, pointing at the web server.
   Wait until it answers from outside.
2. The web server serves the folder under both names: in the entry
   (above) the new name stands beside the old one -
   `old.example.org, rewind.example.org {` -, checked and loaded as ever.
   Caddy fetches the certificate for the new name by itself, which it can
   only do once the name points at it. Nothing else in the entry changes:
   the lines for the website name the website, not the player.
3. `public_base_url` in `rastarewind.toml` gets the new address.
4. The lines on the website get the new address (section 8) - and a
   content security policy of the website, if it has one.
5. Tell the listeners. Who has the app installs it anew from the new
   address.
6. Once the access log shows nobody asking under the old name any more
   (`request>host`), let that name lead on to the new one - a site of its
   own in the entry, in place of the old name beside the new:

   ```
   old.example.org {
   	redir https://rewind.example.org{uri} permanent
   }
   ```

   Not before step 4: the answer that leads on carries no permission for
   the website, so the script in its page gets nothing through it. And
   keep the old name in the DNS as long as anything else needs it - the
   delivery of the studio, if it names the machine by it.

Both forms were tried with a Caddy started for it on one machine: under
two names the same files, types and permissions, the page with the sums
closed under both; then the old name leading on, path and query kept. The
move of a player that listeners use was not tried.

## 7. Going online

1. **Receive only.** With `enabled = false` every run empties the inbox and
   checks what arrived; nothing is cut. `status` shows the recordings, up
   to when they are complete, and the data extract in use. A delivered file
   that fails its check lies in `rejected\` and the run ends with code 1.
2. **The exclusion list.** `[exclude]` in the configuration names the shows
   that must never be online, by their id in RASTATIME (`show_ids`) or
   their exact name (`show_names`). The ids are in the data extract,
   `extract\rastatime-export.json`. Think of programmes taken over from
   others: whether they may be offered again is a matter of rights.
3. **Switch on:** `enabled = true`. Every run cuts at most
   `max_episodes_per_run` episodes, newest first, so the first fill takes a
   while: about 220 episodes at five per run are three and a half hours.
4. **Embed** (section 8).

To take everything offline again: `enabled = false`. The next run removes
every published file. A show put on the exclusion list goes offline with
the next run as well.

## 8. On the website

There are two ways. By a script the player is a part of the page: as high
as its content, in the font of the website, and a copied link leads to the
page of the website - where it starts the episode it names, if the browser
of the listener lets a page play without a click. In a frame it is a window onto the page of the
player: of a fixed height, and it can do nothing to the page around it.

### By a script

```html
<div data-rastarewind><a href="https://rewind.example.org/">Listen again</a></div>
<script src="https://rewind.example.org/embed.js" async></script>
```

The element stands where the player is to be; the line of script may stand
anywhere in the page. What the element holds shows until the script has
run, and where no script runs.

On the element, all optional: `data-lang="de"`, `data-layout="list"`,
`data-scheme="dark"`. Without them the browser of the listener decides the
language and the settings of the station the rest. With `scheme = "auto"`
the player follows the device of the listener, not the website: a website
of one look names `light` or `dark`, and one that lets its visitors switch
changes `data-scheme` on the element when they do - the player follows.

**The player of one show,** for the page a website has for it:

```html
<div data-rastarewind data-show="Morning Show">
  <a href="https://rewind.example.org/">Listen again</a>
</div>
<script src="https://rewind.example.org/embed.js" async></script>
```

It shows the episodes of that show alone, of every day that is online,
the newest first, and goes on from one of them to the next; the row of
the views and the field to find a show are not there. The name is the one
the player shows; capital letters and spaces make no difference, and
where the studio keeps one programme as several shows of the same name,
they are one. While nothing of the show is online the player says so.
Below the episodes it says when the show is on air next, where the
studio delivers what it has planned. A show that the view "Shows" leaves
out (section 3) is shown here all the same. A
show that gets another name at the studio has to get it on the website
too. One line of script serves every such element of a page.

What has to be right for it:

- The entry of the player (section 6) names the address of the website in
  `Access-Control-Allow-Origin` - as a browser writes it, with `https://`
  and without a slash at the end; `www.example.org` and `example.org`
  are two addresses, and section 6 shows the entry for both. Without it
  the player says that the programme could not be loaded.
- If the website has a content security policy of its own, it has to
  allow the address of the player in `script-src`, `style-src`,
  `connect-src`, `media-src` and `img-src`.
- The script has to come from the address of the player, as the file it
  is. A website system that joins scripts into one file, or keeps a copy
  of them, has to leave this one out.
- A script is part of the page it runs in, with all its rights: whoever
  can change the files in `public\` can change what the visitors of the
  website see. The task that writes them should be one with few rights
  (section 5).

The web server of the player is told by the browser from which website it
was asked - the address of the website, not the page, unless the website
has decided otherwise. The counting of who listened does not read it.

Where the player is offered as an app (section 3), the player on the
website has a link to it, "More features in the app" - by a script and
in a frame alike: below the episodes, and in the stage layout a button
of the stage with a line of these words below it. It opens the page of
the player in a new window, which asks there whether the app shall be
installed. The website itself gets no star and keeps nothing in the
browser of its visitors.

Not for this way: an element that a website puts into the page after it
has been read; a bar that the website keeps at the upper edge of the
window covers the stage of the stage layout while the list moves.

### In a frame

```html
<iframe src="https://rewind.example.org/?lang=de" title="Listen again"
        style="width: 100%; height: 640px; border: 0"
        allow="autoplay; clipboard-write"></iframe>
```

The address may ask for a language (`?lang=de`), for a layout
(`?layout=list`) and for colours (`?scheme=dark`); several are joined by
`&`. Without them the settings of the station hold. A website that lets its
visitors switch between light and dark has to write the frame anew with the
other address when they do: the player in a frame cannot see the choice.

Two policies have to agree: the entry of the player names the website that
may put it into a frame (`frame-ancestors`, section 6), and if the website
has a content security policy of its own, its `frame-src` has to name the
address of the player.

## 9. Day to day

```powershell
cd C:\rastarewind-app
python -m rastarewind status --config C:\rastarewind-data\rastarewind.toml
```

| Where | What it tells |
|---|---|
| `status` | the switch, recordings, complete until, episodes published, waiting, failed |
| `C:\rastarewind-data\log\rastarewind.log` | one line per run, and every error |
| result of the task | 0 fine; 1 something failed or a file was refused; 2 the configuration is wrong |
| `C:\rastarewind-data\rejected\` | delivered files that were refused |
| `C:\rastarewind-data\report\index.html` | who listened: the sums of the last 30 days (section 6) |

- **Nothing new online.** Look at "complete until" in `status`: if it
  stands still, nothing is arriving - a matter of the export at the studio
  or of the way to the inbox.
- **An episode has to go.** Remove or move it in RASTATIME; the next data
  extract takes it offline here. A whole show: the exclusion list.
- **A file that is held by another program.** An episode that goes
  offline while somebody fetches its file cannot be deleted in that
  moment: the web server has the file open, and with a listener who has
  paused that can last for hours. The file is emptied at once - nothing
  of the episode can be had from it -, and the first run that finds it
  free deletes it. Till then the log has a line with every run and
  `status` a note; the run is fine (result 0), and nobody is told.
- **Something is wrong and nobody looks.** Let the program tell somebody:
  below.

### Being told

With a way to send messages set up, a run tells somebody when

- no recording has arrived for `silence_minutes` (100 unless changed: the
  delivery of an hour comes a few minutes after its end; where the studio
  delivers in shorter pieces the number can go down, to 30 at the least),
- three runs in a row ended with errors,
- a delivered file was refused,
- the drive of the data folder has less than `min_free_gb` free,
- more devices than usual ask for notifications (section 3) - over when
  an hour has passed without that,
- the list of those devices is four fifths full.

Each is told once when it begins, again every `repeat_hours` while it
lasts, and once when it is over; refused files at most once an hour. A
message says that something is wrong, not what - no file name, no name of a
show. The log has the rest. The times in a message are those of the clock
of the server.

Two ways, one or both, in the section `[notify]` of the configuration:

| Way | What it needs | To know |
|---|---|---|
| Telegram (`[notify.telegram]`) | a bot, made with the BotFather of Telegram; its token in a file of its own (`token_file`); the number of the chat it writes into (`chat_id`); the bot has to be a member of that chat, and a person has to have written to it first | a push message within seconds, also to a group. The text passes a service of others |
| Mail (`[notify.email]`) | the mail server of the station that takes messages for sending (`host`, `port`, `security`), a mailbox on it (`user`, its password in `password_file`), `sender`, `recipients` | no further service, but no push, and a mail may end among the unwanted ones. A password of a mailbox lies on the server: use a mailbox made for this |

The secrets lie in files that hold the secret and nothing else, so the
configuration can be shown without them:

```powershell
New-Item -ItemType Directory C:\rastarewind-data\secrets
icacls C:\rastarewind-data\secrets /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
notepad C:\rastarewind-data\secrets\telegram-token.txt
```

Where the task runs under an identity of its own (section 5), that
identity has to read the folder as well - the third entry of the command
for `secrets` there. Without it the task cannot send, and the test below,
which an administrator starts, does not show that.

Then, as the account of the task would:

```powershell
cd C:\rastarewind-app
python -m rastarewind notify-test --config C:\rastarewind-data\rastarewind.toml
```

It sends a test message through every way and says per way `sent` or what
went wrong - never the secret. `status` names the ways that are set up and
the troubles somebody has been told of. The server has to reach
`api.telegram.org` on port 443, or the mail server on its port.

**When the test says `SSLCertVerificationError`:** the program trusts the
authorities the store of Windows holds, and a Windows that has not been
used much holds few - it fetches the others when one of its own programs
needs them, and Python is none of them. Let Windows ask the address once,
without any secret; what it answers does not matter:

```powershell
Invoke-WebRequest https://api.telegram.org/ -UseBasicParsing | Out-Null
```

Then test again. This adds an authority to the ones the machine trusts,
one Microsoft has on its list: decide it as what it is. The same will
happen again on the day the service changes its authority - the log and
`status` say so then, and nobody is told. A second way, by mail, is what
helps against that.

What this cannot tell: a server that is down, and a task that no longer
runs - then no run is there to send anything. The export at the studio
sees a failed upload first hand; a message from there, or a watcher
outside, would close that gap. Neither is built.

## 10. Updating

```powershell
git -C C:\rastarewind-app fetch
git -C C:\rastarewind-app checkout --detach <commit>
```

Read the [changelog](../CHANGELOG.md) first. The player in `public\` is
replaced by the next run. A new layout of the state file is refused by the
program until the old file is dealt with as the changelog says.

A setting that came with a version goes into the configuration only after
the program has been updated: an older program refuses a key it does not
know, and its runs do nothing until the key is gone.

Where notifications are on (section 3), the service that takes in the
devices goes on with the program it was started with. Start its task
again after an update:

```powershell
Stop-ScheduledTask -TaskName 'RASTAREWIND push'
Start-ScheduledTask -TaskName 'RASTAREWIND push'
```

### A longer time online

Episodes can stay online up to 30 days after the day of their broadcast
(`publish_days`). To make the window longer - from 7 to 28 days, say -, in
this order:

1. Disk space (section 1): the published episodes and the recordings grow
   with the days.
2. In `rastarewind.toml`, in one go: `raw_retention_days` to two more than
   the new `publish_days` or above (30 for 28), then `publish_days`. The
   retention first matters: a run deletes every recording older than
   `raw_retention_days`, also one it has taken over a moment before.
3. Only then at the studio: the window of the export to at least
   `publish_days` days, and the days after which RASTATIME deletes its own
   recordings to at least one more than that window.

What happens then:

- Nothing goes offline at the next midnights until the oldest episodes
  online are `publish_days` old.
- Episodes that had expired come back as far as `raw\` still holds their
  recordings - with ten days of retention the two or three days before the
  ones online. Newest first, `max_episodes_per_run` per run; the log says
  "published" for each. Older ones stay gone.
- After its window was made longer the studio delivers again the older
  hours it still has, the oldest first and before the newest hour.
  A recording that lies here already is dropped as
  repeated; of any other the episodes are cut as it arrives - twenty
  days around the clock are about 41 GB at 192 kbit/s and some hours of
  cutting. While the studio is at it the newest episodes come late, and
  the notifier may tell of a silence: a repeated recording is no
  delivery to it. Both end by themselves.
- The data extract of the studio then names the episodes of its whole
  window. One whose recordings are neither here nor delivered again is
  tried once and stays offline - the log says "not published, too
  little audio" -, `max_episodes_per_run` per run and after the newest
  ones. It is not listed and nobody is told of it; a day older than
  `publish_days` is not tried at all.

- The player offers more than eight days: it then steps by weeks as well
  as by days, and the schedule gets a calendar of the days ([architecture
  notes](ARCHITECTURE.md), section 5.11). Nothing is to be set for it.

The way back: a smaller `publish_days` takes the older episodes offline
with the next run.

### Pieces shorter than an hour

The studio can split its recording every 30, 15 or 10 minutes instead of
every hour (RASTATIME: the setting "Split every" of the 24/7 recording;
revision g of the contract). A piece is then online a few minutes after it
ended instead of after the hour. Nothing is set on this side: the length of
every piece comes with it. The order matters:

1. Update the program here to a version that reads pieces (the changelog
   says from which on). An older one leaves pieces it does not know in the
   inbox and cuts episodes before their audio is there.
2. Look at one run: `status`, and the log without a line about files that
   are not part of the export.
3. Only then confirm revision g to the studio, which sets the length. The
   change takes effect there at a full hour.
4. Afterwards: recordings in `raw\` named `<HH>-15` and the like, the line
   "complete until" of `status` moving in steps of the piece, and a running
   episode growing in the player in those steps.

The way back is the same setting at the studio. Recordings of both lengths
lie side by side and are cut together.

Every piece begins with a new file of the recorder. Whether the short
silence known from the join of two hours ([architecture
notes](ARCHITECTURE.md), section 3.6) then comes at every join of two
pieces has to be listened for once real pieces are here.
