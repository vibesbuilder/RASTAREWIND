/*
 * Self-test of the functions of the player that need no page: languages,
 * addresses, the timeline, the clock of the station.
 *
 * It runs in a browser, because that is where the script runs.  The result
 * is in the page, in its title ("selftest: 41 passed, 0 failed") and in
 * window.selftest.
 */
(function () {
  "use strict";

  var core = window.RastaRewind && window.RastaRewind.core;
  var passed = 0;
  var failures = [];
  var results = document.getElementById("results");

  function same(left, right) {
    return JSON.stringify(left) === JSON.stringify(right);
  }

  function check(name, got, expected) {
    var ok = same(got, expected);
    var line = document.createElement("li");
    line.textContent = (ok ? "ok    " : "FAILED ") + name;
    if (!ok) {
      line.textContent += ": got " + JSON.stringify(got) + ", expected " + JSON.stringify(expected);
      line.style.color = "#b00020";
      failures.push(name);
    } else {
      passed += 1;
    }
    results.appendChild(line);
  }

  function near(name, got, expected) {
    check(name, Math.abs(got - expected) < 0.001 ? expected : got, expected);
  }

  function run() {
    // -- languages -----------------------------------------------------------
    var speaks = ["en", "de"];
    check("languages of the player", core.languages, speaks);
    check("language: the first one spoken", core.pickLanguage(["de-AT", "en"], speaks), "de");
    check("language: skips what is not spoken", core.pickLanguage([null, "fr", "EN-us"], speaks), "en");
    check("language: none spoken", core.pickLanguage(["fr", "it"], speaks), null);
    check("language: nothing asked", core.pickLanguage([null, ""], speaks), null);

    // -- layout and colours ---------------------------------------------------
    check("layouts of the player", core.layouts, ["schedule", "list", "stage"]);
    check("colours of the player", core.schemes, ["light", "dark", "auto"]);
    check("layout: the address before the element", core.pickOne(["list", "schedule"], core.layouts, "schedule"), "list");
    check("layout: nothing in the address", core.pickOne([null, "list"], core.layouts, "schedule"), "list");
    check("layout: an unknown one is passed over", core.pickOne(["tiles", "__LAYOUT__"], core.layouts, "schedule"), "schedule");
    check("layout: the stage", core.pickOne(["stage"], core.layouts, "schedule"), "stage");
    check("layout: upper case", core.pickOne(["LIST"], core.layouts, "schedule"), "list");
    check("colours: nothing asked", core.pickOne([null, ""], core.schemes, "light"), "light");

    // -- the day in parts, lengths, days ---------------------------------------
    check(
      "part of the day by the hour",
      [0, 5, 6, 11, 12, 17, 18, 23].map(core.partOfDay),
      ["night", "night", "morning", "morning", "afternoon", "afternoon", "evening", "evening"]
    );
    check("length: minutes", core.hoursAndMinutes(2700), { h: 0, m: 45 });
    check("length: whole hours", core.hoursAndMinutes(7200), { h: 2, m: 0 });
    check("length: hours and minutes", core.hoursAndMinutes(5400), { h: 1, m: 30 });
    check("length: rounded to the minute", core.hoursAndMinutes(3629), { h: 1, m: 0 });
    check("length: never nothing", core.hoursAndMinutes(10), { h: 0, m: 1 });
    check("day: the one before", core.shiftDay("2026-06-05", -1), "2026-06-04");
    check("day: across a month", core.shiftDay("2026-03-01", -1), "2026-02-28");
    check("day: across a year", core.shiftDay("2026-12-31", 1), "2027-01-01");
    check("day: itself", core.shiftDay("2026-06-05", 0), "2026-06-05");

    // -- weeks: days newest first, as the player keeps them -----------------------
    check("days between: on", core.daysBetween("2026-06-05", "2026-06-12"), 7);
    check("days between: back, across a month", core.daysBetween("2026-03-01", "2026-02-27"), -2);
    check("days between: the night the clocks change", core.daysBetween("2026-10-24", "2026-10-26"), 2);
    check(
      "day of the week: Monday is the first",
      ["2026-06-01", "2026-06-05", "2026-06-07"].map(core.weekdayOf),
      [0, 4, 6]
    );
    var month = [];
    for (var back = 0; back < 29; back += 1) {
      month.push(core.shiftDay("2026-12-18", -back));
    }
    check("week: before, the same day of the week", core.weekFrom(month, "2026-12-18", -1), "2026-12-11");
    check("week: after", core.weekFrom(month, "2026-12-04", 1), "2026-12-11");
    check("week: none after the newest day", core.weekFrom(month, "2026-12-18", 1), null);
    check("week: none before the oldest day", core.weekFrom(month, "2026-11-20", -1), null);
    check("week: near the end, as far as the days go", core.weekFrom(month, "2026-11-24", -1), "2026-11-20");
    check("week: near the newest, as far as the days go", core.weekFrom(month, "2026-12-15", 1), "2026-12-18");
    check("week: four steps back and one more", [1, 2, 3, 4, 5].reduce(function (day) {
      return core.weekFrom(month, day, -1) || day;
    }, "2026-12-18"), "2026-11-20");
    var holes = month.filter(function (day) {
      return ["2026-12-09", "2026-12-08"].indexOf(day) < 0;
    });
    check("week: the nearest day where that one is missing", core.weekFrom(holes, "2026-12-15", -1), "2026-12-07");
    var hole = month.filter(function (day) {
      return day !== "2026-12-09";
    });
    check("week: of two equally near, the newer", core.weekFrom(hole, "2026-12-16", -1), "2026-12-10");
    check("week: always a step on", core.weekFrom(["2026-12-18", "2026-12-17"], "2026-12-18", -1), "2026-12-17");
    check("week: no day chosen", core.weekFrom(month, null, -1), null);
    check("week: no days", core.weekFrom([], "2026-12-18", -1), null);
    check("row: all days fit", core.rowStart(8, 5, 8), 0);
    check("row: the newest seven", [0, 3, 6].map(function (at) {
      return core.rowStart(29, at, 7);
    }), [0, 0, 0]);
    check("row: a week back, the day keeps its place", [7, 10, 13, 14].map(function (at) {
      return core.rowStart(29, at, 7);
    }), [7, 7, 7, 14]);
    check("row: the last one is full", [27, 28].map(function (at) {
      return core.rowStart(29, at, 7);
    }), [21, 22]);
    check("row: no day chosen", core.rowStart(29, -1, 7), 0);
    // of what is planned the days begin with today, the last of them
    check("row back: all days fit", core.rowStartBack(8, 2, 8), 0);
    check("row back: the soonest seven", [28, 25, 22].map(function (at) {
      return core.rowStartBack(29, at, 7);
    }), [22, 22, 22]);
    check("row back: a week on, the day keeps its place", [21, 18, 15, 14].map(function (at) {
      return core.rowStartBack(29, at, 7);
    }), [15, 15, 15, 8]);
    check("row back: the last one is full", [1, 0].map(function (at) {
      return core.rowStartBack(29, at, 7);
    }), [1, 0]);
    check("row back: no day chosen, the soonest", core.rowStartBack(29, -1, 7), 22);
    var sheet = core.calendarWeeks("2026-11-20", "2026-12-18", 8);
    check("sheet: whole weeks", sheet.map(function (week) {
      return week.length;
    }), [7, 7, 7, 7, 7]);
    check("sheet: from the Monday of the oldest day", sheet[0][0], "2026-11-16");
    check("sheet: to the Sunday of the newest", sheet[4][6], "2026-12-20");
    check("sheet: a day stands below its day of the week", sheet[2].map(core.weekdayOf), [0, 1, 2, 3, 4, 5, 6]);
    check("sheet: one day is one week", core.calendarWeeks("2026-06-05", "2026-06-05", 8), [
      ["2026-06-01", "2026-06-02", "2026-06-03", "2026-06-04", "2026-06-05", "2026-06-06", "2026-06-07"]
    ]);
    var long = core.calendarWeeks("2026-01-01", "2026-12-18", 8);
    check("sheet: no more weeks than asked for, the newest", [long.length, long[0][0], long[7][6]], [
      8,
      "2026-10-26",
      "2026-12-20"
    ]);
    check("month: written out with its year", core.monthLabel(2026, 12, "de"), "Dezember 2026");
    check("month: written out", core.monthLabel(2026, 11, "en", "long"), "November");
    check("month: in short", /^Dez\.?$/.test(core.monthLabel(2026, 12, "de", "short")), true);

    // -- times to go by below the time line (seconds of the day, length, at most) ----
    var H = 3600;
    check("ticks: two hours from the full hour", core.ticks(13 * H, 2 * H, 3), [1800, 3600, 5400]);
    check("ticks: an hour", core.ticks(8 * H, H, 3), [900, 1800, 2700]);
    // 06:07 - 07:00: quarter past, half past, quarter to
    check("ticks: round times of the clock, not of the episode", core.ticks(6 * H + 420, 3180, 3), [480, 1380, 2280]);
    // 00:00 - 05:00: every hour would be four
    check("ticks: no more than asked for", core.ticks(0, 5 * H, 3), [7200, 14400]);
    check("ticks: seven minutes", core.ticks(7 * H, 420, 3), [300]);
    // 12:00 - 12:15: five past and ten past
    check("ticks: a quarter of an hour", core.ticks(12 * H, 900, 3), [300, 600]);
    check("ticks: none close to an end", core.ticks(10 * H + 3300, H, 3), [1200, 2100, 3000]);
    check("ticks: a minute has none", core.ticks(9 * H, 60, 3), []);
    check("ticks: none asked for", core.ticks(9 * H, H, 0), []);

    // -- the colour of a show ----------------------------------------------------
    check("colour: six hex digits", core.colourOf("3366cc"), "#3366cc");
    check("colour: upper case", core.colourOf("3366CC"), "#3366cc");
    check("colour: nothing", [core.colourOf(null), core.colourOf(""), core.colourOf(undefined)], ["", "", ""]);
    check("colour: a name is none", core.colourOf("red"), "");
    check("colour: more than a colour is none", core.colourOf("3366cc; background: url(x)"), "");
    check("colour: with a hash it is none", core.colourOf("#3366cc"), "");

    // -- the picture of a show -----------------------------------------------------
    var made = "img/0123456789abcdef0123456789abcdef-512.jpg";
    check("picture: a made file", core.pictureOf(made), made);
    check("picture: a png", core.pictureOf(made.replace(".jpg", ".png")), made.replace(".jpg", ".png"));
    check("picture: nothing", [core.pictureOf(null), core.pictureOf(""), core.pictureOf(undefined)], ["", "", ""]);
    check("picture: an address elsewhere is none", core.pictureOf("https://example.org/a.jpg"), "");
    check("picture: another folder is none", core.pictureOf("../raw/" + made.slice(4)), "");
    check("picture: more than a name is none", core.pictureOf(made + "?x=1"), "");

    // -- the logo of the station where a show has no picture ------------------------
    var logo = "img/fedcba9876543210fedcba9876543210-512.png";
    check(
      "pictures: of the show, then of the station",
      core.picturesOf({ picture: made }, { picture: logo }),
      [{ path: made, station: false }, { path: logo, station: true }]
    );
    check(
      "pictures: a show without one has the logo",
      core.picturesOf({ picture: null }, { picture: logo }),
      [{ path: logo, station: true }]
    );
    check(
      "pictures: with no show, the logo alone",
      core.picturesOf(null, { picture: logo }),
      [{ path: logo, station: true }]
    );
    check("pictures: with no show and no logo, none", core.picturesOf(null, {}), []);
    check(
      "pictures: without a logo only its own",
      core.picturesOf({ picture: made }, {}),
      [{ path: made, station: false }]
    );
    check("pictures: neither", core.picturesOf({ name: "" }, undefined), []);

    // -- favourites: what the browser keeps for the page ---------------------
    var none = { names: [], shows: [] };
    check("favourites: nothing kept, nothing marked", core.favouritesFrom(null), none);
    check(
      "favourites: what is kept is read",
      core.favouritesFrom('{"v":1,"shows":[3,12],"names":["Morning Show"],"old":[7]}'),
      { names: ["Morning Show"], shows: [7] }
    );
    check(
      "favourites: of a player from before, numbers that wait for their names",
      core.favouritesFrom('{"v":1,"shows":[3,12]}'),
      { names: [], shows: [3, 12] }
    );
    check(
      "favourites: written and read again",
      core.favouritesFrom(
        core.favouritesText({ names: ["Night Mix", "Morning Show"], shows: [40] }, [7, 2])
      ),
      { names: ["Night Mix", "Morning Show"], shows: [40] }
    );
    check(
      "favourites: the names are written, and the shows that carry them",
      core.favouritesText({ names: ["Morning Show"], shows: [9] }, [7, 2, 9]),
      '{"v":1,"shows":[9,7,2],"names":["Morning Show"],"old":[9]}'
    );
    check(
      "favourites: a name counts once, however it is written, and only a text is one",
      core.favouritesFrom(
        '{"v":1,"names":["Morning Show","morning  show "," ",7,null,"Night Mix"],"old":[]}'
      ),
      { names: ["Morning Show", "Night Mix"], shows: [] }
    );
    check(
      "favourites: a show counts once, and only a number is one",
      core.favouritesFrom('{"v":1,"shows":[3,3,"4",null,2.5,-1,{"id":9},5]}'),
      { names: [], shows: [3, 5] }
    );
    check("favourites: no list is no favourite", core.favouritesFrom('{"v":1,"shows":"3"}'), none);
    check("favourites: of another kind, none", core.favouritesFrom('{"v":2,"shows":[3]}'), none);
    check("favourites: not what was written here, none", core.favouritesFrom("[3"), none);
    check("favourites: a list alone, none", core.favouritesFrom("[3,4]"), none);
    // a show is what it is called
    check("favourites: a name as it is compared", core.nameKey("  Morning   SHOW "), "morning show");
    check(
      "favourites: no name compares to nothing",
      [core.nameKey(""), core.nameKey(null), core.nameKey(7)],
      ["", "", ""]
    );
    var called = {
      1: { name: "Morning Show" },
      2: { name: "Night Mix" },
      3: { name: "morning show" },
      4: { name: "Morning Show Extra" },
      5: { name: "" }
    };
    check(
      "favourites: every show called like a marked one is marked",
      core.markedShows({ names: ["Morning Show"], shows: [] }, called),
      [1, 3]
    );
    check(
      "favourites: and what is still marked by number",
      core.markedShows({ names: ["Night Mix"], shows: [4] }, called),
      [2, 4]
    );
    check("favourites: nothing marked, no show", core.markedShows(none, called), []);
    var some = {
      1: { name: "Morning Show" },
      2: { name: "Morning Show", list: "none" },
      3: { name: "Night Mix", list: "search" },
      4: { name: "Late Lounge", list: "none" }
    };
    check(
      "favourites: a show kept out of the shows is none, called like a marked one or not",
      core.markedShows({ names: ["Morning Show", "Late Lounge", "Night Mix"], shows: [] }, some),
      [1, 3]
    );
    check(
      "favourites: nor one that is still marked by number",
      core.markedShows({ names: [], shows: [4, 1] }, some),
      [1]
    );
    check(
      "favourites: no programme, no show",
      core.markedShows({ names: ["Night Mix"], shows: [4] }, null),
      []
    );
    check(
      "favourites: a show without a name is like no other",
      core.markedShows({ names: ["Night Mix"], shows: [] }, { 5: { name: "" }, 6: {} }),
      []
    );
    check(
      "favourites: one more, by its name",
      core.favouritesWith({ names: ["Night Mix"], shows: [] }, 1, " Morning  Show", [1, 3]),
      { names: ["Night Mix", "Morning Show"], shows: [] }
    );
    check(
      "favourites: one less, whichever show of the name it is taken from",
      core.favouritesWith(
        { names: ["Night Mix", "Morning Show"], shows: [] },
        3,
        "morning show",
        [1, 3]
      ),
      { names: ["Night Mix"], shows: [] }
    );
    check(
      "favourites: a mark kept by number goes with the show",
      core.favouritesWith({ names: ["Night Mix"], shows: [3, 8] }, 3, "morning show", [1, 3]),
      { names: ["Night Mix"], shows: [8] }
    );
    check(
      "favourites: ... and is one of the name once the name is marked",
      core.favouritesWith({ names: ["Night Mix"], shows: [3, 8] }, 1, "Morning Show", [1, 3]),
      { names: ["Night Mix", "Morning Show"], shows: [8] }
    );
    check(
      "favourites: the last one less",
      core.favouritesWith({ names: ["Night Mix"], shows: [] }, 2, "Night Mix", [2]),
      none
    );
    check(
      "favourites: a show without a name is marked by its number",
      core.favouritesWith(none, 5, "", []),
      { names: [], shows: [5] }
    );
    check(
      "favourites: ... and loses the mark the same way",
      core.favouritesWith({ names: ["Night Mix"], shows: [5] }, 5, "", []),
      { names: ["Night Mix"], shows: [] }
    );
    var many = [];
    for (var show = 0; show < 500; show += 1) {
      many.push("Show " + show);
    }
    var full = { names: many, shows: [] };
    check(
      "favourites: there is an end to them",
      core.favouritesWith(full, 900, "One more", [900]).names.length,
      500
    );
    check(
      "favourites: and one of them can still go",
      core.favouritesWith(full, 4, "show 4", [4]).names.length,
      499
    );
    check(
      "favourites: more than that is not read",
      core.favouritesFrom(core.favouritesText({ names: many.concat(["a", "b"]), shows: [] }, []))
        .names.length,
      500
    );
    // marks of a player from before get their names
    check(
      "favourites: a mark by number becomes one of the name",
      core.favouritesNamed({ names: [], shows: [1, 2] }, called),
      { names: ["Morning Show", "Night Mix"], shows: [] }
    );
    check(
      "favourites: two shows of one name are one mark",
      core.favouritesNamed({ names: [], shows: [1, 3] }, called),
      { names: ["Morning Show"], shows: [] }
    );
    check(
      "favourites: a name that is marked already is not marked twice",
      core.favouritesNamed({ names: ["MORNING SHOW"], shows: [3] }, called),
      { names: ["MORNING SHOW"], shows: [] }
    );
    check(
      "favourites: a show the programme does not name waits",
      core.favouritesNamed({ names: [], shows: [2, 77, 5] }, called),
      { names: ["Night Mix"], shows: [77, 5] }
    );
    var waiting = { names: ["Night Mix"], shows: [77] };
    check(
      "favourites: nothing to name, nothing changes",
      core.favouritesNamed(waiting, called) === waiting,
      true
    );
    check(
      "favourites: no programme, nothing changes",
      core.favouritesNamed(waiting, null) === waiting,
      true
    );
    var before = { names: ["Night Mix"], shows: [3] };
    core.favouritesWith(before, 3, "Morning Show", [1, 3]);
    core.favouritesNamed(before, called);
    core.favouritesText(before, [1, 2]);
    check("favourites: what is handed over stays as it is", before, {
      names: ["Night Mix"],
      shows: [3]
    });

    // -- the app: where it starts ---------------------------------------------
    check("app: where it starts", core.appStartOf("./?layout=stage"), "./?layout=stage");
    check("app: none", core.appStartOf(""), "");
    check("app: nothing said, none", core.appStartOf(null), "");
    check("app: a mark nobody filled in, none", core.appStartOf("__APP__"), "");
    check("app: another address, none", core.appStartOf("//example.org/?layout=stage"), "");
    check("app: a script, none", core.appStartOf("javascript:alert(1)"), "");
    check("app: more than the layout, none", core.appStartOf("./?layout=stage&next=x"), "");

    // -- messages of the station -------------------------------------------------
    var stationKey =
      "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8";
    check("messages: the key of the station", core.pushKeyOf(stationKey), stationKey);
    check("messages: no key, no messages", core.pushKeyOf(""), "");
    check("messages: nothing said, none", core.pushKeyOf(null), "");
    check("messages: a mark nobody filled in, none", core.pushKeyOf("__PUSH__"), "");
    check("messages: a key too short, none", core.pushKeyOf(stationKey.slice(1)), "");
    check("messages: other signs, none", core.pushKeyOf(stationKey.slice(1) + "+"), "");
    var keyBytes = core.keyBytes(stationKey);
    check("messages: the key as bytes", [keyBytes.length, keyBytes[0], keyBytes[1], keyBytes[64]], [
      65,
      4,
      254,
      15
    ]);
    check("messages: bytes of a short text", Array.prototype.slice.call(core.keyBytes("_-8")), [
      255,
      239
    ]);
    check("messages: asked with this key", core.sameKey(keyBytes.buffer, keyBytes), true);
    var otherKey = core.keyBytes(stationKey);
    otherKey[64] = 0;
    check("messages: asked with another key", core.sameKey(otherKey.buffer, keyBytes), false);
    check(
      "messages: asked with a shorter key",
      core.sameKey(new Uint8Array(64).buffer, keyBytes),
      false
    );
    check("messages: a browser that does not say", core.sameKey(null, keyBytes), true);
    var handed = {
      endpoint: "https://push.example.org/abc",
      expirationTime: null,
      keys: { p256dh: "point", auth: "secret", other: "x" }
    };
    var deviceSays = {
      endpoint: "https://push.example.org/abc",
      keys: { p256dh: "point", auth: "secret" },
      names: ["Morning Show"],
      lang: "de"
    };
    check(
      "messages: what the service is told of a device",
      JSON.parse(core.deviceText(handed, ["Morning Show"], "de")),
      deviceSays
    );
    check(
      "messages: ... as the browser hands it over",
      JSON.parse(
        core.deviceText(
          {
            toJSON: function () {
              return handed;
            }
          },
          ["Morning Show"],
          "de"
        )
      ),
      deviceSays
    );
    check("messages: ... and of none", JSON.parse(core.deviceText(null, [], "en")), {
      keys: {},
      names: [],
      lang: "en"
    });

    // -- the worker of the page: what it shows for a message ----------------------
    var worker = window.rastarewindWorker;
    var news = {
      v: 1,
      id: 20,
      show: " Morning Show ",
      starts: "2026-06-05T07:00:00.000Z",
      offset: 120,
      lang: "en",
      url: "./?layout=stage#e=20&t=0",
      icon: "app/icon-192.png"
    };
    check("worker: the clock of the station", worker.when(news.starts, 120, "en"), "Fri, Jun 5, 9:00");
    check("worker: ... in German", worker.when(news.starts, 120, "de"), "Fr., 5. Juni, 9:00");
    check("worker: ... behind UTC", worker.when(news.starts, -420, "en"), "Fri, Jun 5, 0:00");
    check("worker: ... across midnight", worker.when(news.starts, -480, "en"), "Thu, Jun 4, 23:00");
    check("worker: no start, no time", worker.when("soon", 120, "en"), "");
    check("worker: a new episode", worker.notice(news), {
      title: "Morning Show",
      options: {
        body: "New episode online: Fri, Jun 5, 9:00",
        lang: "en",
        data: { url: "./?layout=stage#e=20&t=0" },
        icon: "app/icon-192.png",
        tag: "rastarewind-e20"
      }
    });
    var german = worker.notice({ id: 20, show: "Morning Show", starts: news.starts, offset: 120, lang: "de" });
    check("worker: ... in German", [german.title, german.options.body, german.options.lang], [
      "Morning Show",
      "Neue Episode online: Fr., 5. Juni, 9:00",
      "de"
    ]);
    check("worker: ... without a symbol and an address", [german.options.icon, german.options.data], [
      undefined,
      { url: "./" }
    ]);
    check(
      "worker: the first message of a device",
      worker.notice({ welcome: true, lang: "de", url: "./?layout=stage", icon: "app/icon-192.png" }),
      {
        title: "Nachhören",
        options: {
          body: "Die Benachrichtigungen sind eingeschaltet.",
          lang: "de",
          data: { url: "./?layout=stage" },
          icon: "app/icon-192.png",
          tag: "rastarewind-welcome"
        }
      }
    );
    check(
      "worker: ... in English, and it names no show",
      [
        worker.notice({ welcome: true, lang: "en", show: "Morning Show" }).title,
        worker.notice({ welcome: true, lang: "en", show: "Morning Show" }).options.body
      ],
      ["Listen again", "Notifications are switched on."]
    );
    check("worker: the message that tries", worker.notice({ test: true, lang: "de", url: "./" }), {
      title: "Nachhören",
      options: {
        body: "Die Benachrichtigungen funktionieren auf diesem Gerät.",
        lang: "de",
        data: { url: "./" }
      }
    });
    var unread = { title: "Listen again", options: { body: "A new episode of your favourites is online.", lang: "en", data: { url: "./" } } };
    check("worker: a message that cannot be read is shown", worker.notice(null), unread);
    check("worker: ... and one that is no message", worker.notice("x"), unread);
    check("worker: ... and one in a language nobody speaks", worker.notice({ lang: "fr", url: 7 }), unread);
    var scope = "https://rewind.example.org/listen/";
    check(
      "worker: a touched message leads to the episode",
      worker.target("./?layout=stage#e=20&t=0", scope).href,
      scope + "?layout=stage#e=20&t=0"
    );
    check("worker: ... its sign for the page", worker.target("./?layout=stage#e=20&t=0", scope).hash, "#e=20&t=0");
    check("worker: nothing said: the player", worker.target(null, scope).href, scope);
    check("worker: never out of the folder", worker.target("../other/", scope).href, scope);
    check("worker: never to another place", worker.target("https://example.org/x", scope).href, scope);
    check("worker: ... however it is written", worker.target("//example.org/listen/", scope).href, scope);
    check("worker: no address at all", worker.target("http://[", scope).href, scope);
    check(
      "worker: a folder that begins alike is another one",
      worker.target("/listen-more/", scope).href,
      scope
    );
    check(
      "app: the way to it says what its visitor came for",
      core.installLink("https://rewind.example.org/hoeren/?layout=stage"),
      "https://rewind.example.org/hoeren/?layout=stage&install=1"
    );
    check("app: ... also where the address asks nothing", core.installLink("/hoeren/"), "/hoeren/?install=1");
    check("app: came to install", core.wantsInstall("?layout=stage&install=1"), true);
    check("app: came to install, the word first", core.wantsInstall("?install=1&layout=stage"), true);
    check("app: came for the page", core.wantsInstall("?layout=stage"), false);
    check("app: nothing asked", core.wantsInstall(""), false);
    check("app: another value is no wish", core.wantsInstall("?install=0"), false);
    check("app: a word that only ends like it", core.wantsInstall("?reinstall=1"), false);
    check("app: the word goes, the rest stays", core.withoutInstall("?layout=stage&install=1"), "?layout=stage");
    check("app: ... wherever it stood", core.withoutInstall("?install=1&layout=stage&lang=de"), "?layout=stage&lang=de");
    check("app: nothing left", core.withoutInstall("?install=1"), "");
    check("app: nothing there, nothing taken", core.withoutInstall("?layout=stage"), "?layout=stage");
    check("app: back and forth", core.withoutInstall("?" + core.installLink("x?layout=stage").split("?")[1]), "?layout=stage");

    // -- a chosen row comes into sight -------------------------------------------
    check("row: room enough, into the middle", core.blockFor(200, 596), "center");
    check("row: as high as the room, into the middle", core.blockFor(596, 596), "center");
    check("row: higher than the room, its beginning first", core.blockFor(604, 596), "start");
    check("row: no room at all, its beginning first", core.blockFor(120, 0), "start");

    // -- the question to install ----------------------------------------------
    check("install: a touch as the question appears is no answer", core.isAnswer(1000, 1000), false);
    check("install: ... nor one a moment later", core.isAnswer(1000, 1499), false);
    check("install: half a second later it is", core.isAnswer(1000, 1500), true);
    check("install: and any time after", core.isAnswer(1000, 60000), true);

    // -- the Back key of a phone ----------------------------------------------
    check("back: in the app on an Android phone, while it plays, the key is taken", core.takesBack(true, "android", true, false, true), true);
    check("back: not while nothing plays", core.takesBack(true, "android", false, false, true), false);
    check("back: not in a tab of the browser", core.takesBack(false, "android", true, false, true), false);
    check("back: not on an iPhone", core.takesBack(true, "ios", true, false, true), false);
    check("back: not on a computer", core.takesBack(true, "", true, false, true), false);
    check("back: one at a time", core.takesBack(true, "android", true, true, true), false);
    check("back: not where the page may not ask for one", core.takesBack(true, "android", true, false, false), false);

    // -- the way of an iPhone or iPad onto its home screen ----------------------
    var iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) ";
    var asMac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) ";
    check("way: Safari on an iPhone, its bar at the bottom", core.iosWay(iphone + "Version/17.5 Mobile/15E148 Safari/604.1", false, false), "phone");
    check("way: Safari 26 on an iPhone, at the end of that bar", core.iosWay(iphone + "Version/26.0 Mobile/15E148 Safari/604.1", false, false), "phone-end");
    check("way: Safari on an iPad, which says it is a Mac", core.iosWay(asMac + "Version/18.0 Safari/605.1.15", true, false), "pad");
    check("way: Chrome has it in its share menu", core.iosWay(iphone + "CriOS/131.0 Mobile/15E148 Safari/604.1", false, false), "share");
    check("way: Edge says Version, too", core.iosWay(iphone + "Version/17.0 EdgiOS/131.0 Mobile/15E148 Safari/604.1", false, false), "share");
    check("way: Firefox on an iPad", core.iosWay(iphone + "FxiOS/133.0 Mobile/15E148 Safari/605.1.15", true, false), "share");
    check("way: a page inside another app", core.iosWay(iphone + "Mobile/15E148", false, false), "share");
    check("way: Brave by its own sign - through Safari", core.iosWay(asMac + "Version/18.0 Safari/605.1.15", true, true), "none");
    check("way: Brave by its name", core.iosWay(iphone + "Version/18.0 Brave/1 Mobile/15E148 Safari/604.1", false, false), "none");
    check("way: nothing said", core.iosWay("", false, false), "share");

    // -- what is planned for the days ahead -----------------------------------
    var planned = {
      format: 1,
      shows: { 1: { name: "Morning Show" }, 2: { name: "Night Mix" } },
      episodes: [
        { id: 31, show: "2", starts: "2026-03-03T21:00:00Z", ends: "2026-03-03T23:00:00Z" },
        { id: 30, show: "1", starts: "2026-03-03T07:00:00Z", ends: "2026-03-03T09:00:00Z" },
        { id: 32, show: "1", starts: "2026-03-04T07:00:00Z", ends: "2026-03-04T09:00:00Z" },
        { id: 33, show: "3", starts: "2026-03-04T12:00:00Z", ends: "2026-03-04T13:00:00Z" },
        { id: 34, show: "1", starts: "2026-03-05T07:00:00Z", ends: "2026-03-05T07:00:00Z" },
        { id: 35, show: "1", starts: "soon", ends: "2026-03-05T09:00:00Z" },
        null
      ]
    };
    var early = Date.parse("2026-03-03T06:00:00Z");
    function idsOf(list) {
      return list
        .map(function (episode) {
          return episode.id;
        })
        .join(",");
    }
    var both = { names: ["night mix", "Morning Show"], shows: [] };
    var one = { names: ["Morning Show"], shows: [] };
    check("dates: of the marked shows, the soonest first", idsOf(core.upcomingOf(planned, both, early)), "30,31,32");
    check("dates: of one show", idsOf(core.upcomingOf(planned, { names: ["Night Mix"], shows: [] }, early)), "31");
    check("dates: of a show still marked by number", idsOf(core.upcomingOf(planned, { names: [], shows: [2] }, early)), "31");
    var partly = {
      format: 1,
      shows: {
        1: { name: "Morning Show" },
        2: { name: "Night Mix", list: "none" },
        3: { name: "morning show", list: "none" }
      },
      episodes: planned.episodes
    };
    check(
      "dates: none of a show kept out of the shows",
      idsOf(core.upcomingOf(partly, both, early)),
      "30,32"
    );
    check(
      "dates: nor of one still marked by number",
      idsOf(core.upcomingOf(partly, { names: [], shows: [2, 3] }, early)),
      ""
    );
    check(
      "dates: of every show that is called like a marked one",
      idsOf(
        core.upcomingOf(
          { format: 1, shows: { 1: { name: "Morning Show" }, 3: { name: "morning show" } }, episodes: planned.episodes },
          one,
          early
        )
      ),
      "30,32,33"
    );
    check("dates: no show marked, none", core.upcomingOf(planned, none, early).length, 0);
    check(
      "dates: one that has begun is none",
      idsOf(core.upcomingOf(planned, both, Date.parse("2026-03-03T07:00:00Z"))),
      "31,32"
    );
    check("dates: all passed", core.upcomingOf(planned, both, Date.parse("2026-03-09T00:00:00Z")).length, 0);
    check("dates: nothing loaded", core.upcomingOf(null, one, early).length, 0);
    check("dates: a file of another layout", core.upcomingOf({ format: 2, episodes: planned.episodes }, one, early).length, 0);
    check("dates: a file without a list", core.upcomingOf({ format: 1 }, one, early).length, 0);
    check("dates: the file the programme names", core.upcomingName({ upcoming: "upcoming.json" }), "upcoming.json");
    check("dates: a programme that names none", core.upcomingName({ episodes: [] }), "");
    check("dates: no programme yet", core.upcomingName(null), "");
    check("dates: a name that leads elsewhere is none", core.upcomingName({ upcoming: "https://example.org/x.json" }), "");
    check("dates: ... nor one in another folder", core.upcomingName({ upcoming: "../upcoming.json" }), "");
    check("dates: ... nor what is no name", core.upcomingName({ upcoming: 5 }), "");
    // ... of every show: the programme of the days ahead
    check("programme: of every show, the soonest first", idsOf(core.plannedOf(planned, early)), "30,31,32,33");
    check(
      "programme: one that has begun is none",
      idsOf(core.plannedOf(planned, Date.parse("2026-03-03T07:00:00Z"))),
      "31,32,33"
    );
    check("programme: all passed", core.plannedOf(planned, Date.parse("2026-03-09T00:00:00Z")).length, 0);
    check("programme: nothing loaded", core.plannedOf(null, early).length, 0);
    check("programme: a file of another layout", core.plannedOf({ format: 2, episodes: planned.episodes }, early).length, 0);
    check("programme: a file without a list", core.plannedOf({ format: 1 }, early).length, 0);
    check(
      "days: each once, the newest first",
      core.daysOf([{ day: "2026-03-03" }, { day: "2026-03-05" }, { day: "2026-03-03" }, { day: "2026-03-04" }]),
      ["2026-03-05", "2026-03-04", "2026-03-03"]
    );
    check(
      "days: what is no day is left out",
      core.daysOf([{ day: "soon" }, {}, null, { day: 20260303 }, { day: "2026-03-03" }]),
      ["2026-03-03"]
    );
    check("days: of nothing, none", [core.daysOf([]), core.daysOf(null)], [[], []]);

    // -- the views, and the shows by their names --------------------------------
    check("views: the days come first", core.views, ["days", "shows", "favourites", "programme"]);
    check("search: as a name is compared, without the marks on its letters", core.searchKey("  Café   GLOBAL "), "cafe global");
    check("search: nothing of nothing", [core.searchKey(""), core.searchKey(null)], ["", ""]);
    var station = {
      1: { name: "Morning Show" },
      2: { name: "Night Mix" },
      3: { name: "morning  show" },
      4: { name: "Café Global" },
      5: { name: "" },
      6: { name: "Top 20" },
      7: { name: "Top 100" }
    };
    var aired = [
      { id: 1, show: "1", starts: "2026-03-02T06:00:00Z" },
      { id: 2, show: "3", starts: "2026-03-02T07:00:00Z" },
      { id: 3, show: "1", starts: "2026-03-03T06:00:00Z" },
      { id: 4, show: "2", starts: "2026-03-02T21:00:00Z" },
      { id: 5, show: "4", starts: "2026-03-02T12:00:00Z" },
      { id: 6, show: "5", starts: "2026-03-02T13:00:00Z" },
      { id: 7, show: "9", starts: "2026-03-02T14:00:00Z" },
      { id: 8, show: "7", starts: "2026-03-02T15:00:00Z" },
      { id: 9, show: "6", starts: "2026-03-02T16:00:00Z" },
      null
    ];
    function namesOf(list) {
      return list.map(function (show) {
        return show.name;
      });
    }
    var named = core.showsNamed(station, aired, "en");
    check(
      "shows: one for every name, in the order of the names",
      namesOf(named),
      ["Café Global", "Morning Show", "Night Mix", "Top 20", "Top 100"]
    );
    check(
      "shows: the shows called the same are one, with all their episodes",
      [named[1].key, named[1].shows, named[1].count],
      ["morning show", [1, 3], 3]
    );
    var spellings = { 1: { name: "News" }, 2: { name: "NEWS" }, 3: { name: " News " } };
    var spelled = core.showsNamed(
      spellings,
      [
        { show: "1", starts: "2026-03-02T08:00:00Z" },
        { show: "1", starts: "2026-03-03T08:00:00Z" },
        { show: "3", starts: "2026-03-02T12:00:00Z" },
        { show: "3", starts: "2026-03-03T12:00:00Z" },
        { show: "2", starts: "2026-03-01T17:00:00Z" },
        { show: "2", starts: "2026-03-02T17:00:00Z" },
        { show: "2", starts: "2026-03-03T17:00:00Z" }
      ],
      "en"
    );
    // four episodes are written "News", three "NEWS" - by the show with the most of them
    check(
      "shows: called as most of its episodes are, the one broadcast last first",
      [spelled.length, spelled[0].name, spelled[0].shows, spelled[0].count],
      [1, "News", [2, 3, 1], 7]
    );
    var even = core.showsNamed(
      spellings,
      [
        { show: "2", starts: "2026-03-02T17:00:00Z" },
        { show: "1", starts: "2026-03-02T08:00:00Z" }
      ],
      "en"
    );
    check("shows: of two ways as often, that of the lower number", even[0].name, "News");
    check("shows: of no episodes, none", core.showsNamed(station, [], "en"), []);
    check("shows: no programme, none", core.showsNamed(null, aired, "en"), []);
    check("shows: a language nobody knows sorts all the same", namesOf(core.showsNamed(station, aired, "")).length, 5);
    check("shows: found by a part of the name", namesOf(core.showsFound(named, "top")), ["Top 20", "Top 100"]);
    check("shows: every typed word, in any order", namesOf(core.showsFound(named, "show  morn")), ["Morning Show"]);
    check("shows: without the marks on the letters", namesOf(core.showsFound(named, "CAFE")), ["Café Global"]);
    check("shows: typed with them, found too", namesOf(core.showsFound(named, "café")), ["Café Global"]);
    check("shows: nothing typed, all", core.showsFound(named, "  ").length, 5);
    check("shows: none is called so", core.showsFound(named, "jazz").length, 0);

    // -- shows the station keeps out of the view of the shows ------------------
    check("listing: a show like the others", core.listingOf({ name: "Morning Show" }), "");
    check("listing: for the search alone", core.listingOf({ list: "search" }), "search");
    check("listing: out of the view", core.listingOf({ list: "none" }), "none");
    check(
      "listing: a word nobody knows says nothing",
      [core.listingOf({ list: "all" }), core.listingOf({ list: 1 }), core.listingOf(null)],
      ["", "", ""]
    );
    var kept = {
      1: { name: "Morning Show" },
      2: { name: "Night Mix", list: "search" },
      3: { name: "morning  show", list: "none" },
      4: { name: "Café Global", list: "none" },
      6: { name: "Top 20", list: "search" },
      7: { name: "Top 100" }
    };
    var out = core.showsNamed(kept, aired, "en");
    check(
      "listing: every name has its row, and the row says where it stands",
      out.map(function (show) {
        return [show.name, show.list];
      }),
      [
        ["Café Global", "none"],
        ["Morning Show", ""],
        ["Night Mix", "search"],
        ["Top 20", "search"],
        ["Top 100", ""]
      ]
    );
    check("listing: a row of shows like the others says so", named[1].list, "");
    check(
      "listing: a show that is kept out is none of the row of its name",
      [out[1].shows, out[1].count],
      [[1], 2]
    );
    check(
      "listing: ... unless every show of the name is kept out",
      [out[0].shows, out[0].count],
      [[4], 1]
    );
    var both = core.showsNamed(
      { 1: { name: "News" }, 2: { name: "NEWS", list: "search" }, 3: { name: " News ", list: "none" } },
      [
        { show: "1", starts: "2026-03-02T08:00:00Z" },
        { show: "3", starts: "2026-03-02T12:00:00Z" },
        { show: "3", starts: "2026-03-03T12:00:00Z" },
        { show: "2", starts: "2026-03-03T17:00:00Z" }
      ],
      "en"
    );
    check(
      "listing: one show of the name in the list, and the row is in the list",
      [both.length, both[0].list, both[0].shows, both[0].count],
      [1, "", [2, 1], 2]
    );
    check(
      "listing: nothing typed, what stands in the list",
      namesOf(core.showsFound(out, " ")),
      ["Morning Show", "Top 100"]
    );
    check(
      "listing: a word finds what is there for the search",
      namesOf(core.showsFound(out, "top")),
      ["Top 20", "Top 100"]
    );
    check("listing: ... each by its name", namesOf(core.showsFound(out, "night")), ["Night Mix"]);
    check("listing: what is kept out is found by no word", core.showsFound(out, "cafe").length, 0);

    // -- when a show is on air next ---------------------------------------------
    check("next: the soonest date of the show", core.nextOf(planned, "morning show", early).id, 30);
    check(
      "next: one that has begun is none",
      core.nextOf(planned, "morning show", Date.parse("2026-03-03T07:00:00Z")).id,
      32
    );
    check("next: of another show", core.nextOf(planned, "night mix", early).id, 31);
    check("next: a show nothing is planned of", core.nextOf(planned, "top 20", early), null);
    check(
      "next: all passed",
      core.nextOf(planned, "morning show", Date.parse("2026-03-09T00:00:00Z")),
      null
    );
    check("next: no name, no date", core.nextOf(planned, "", early), null);
    check("next: nothing loaded", core.nextOf(null, "morning show", early), null);
    var halfOut = {
      format: 1,
      shows: {
        1: { name: "Morning Show", list: "none" },
        2: { name: "Night Mix", list: "none" },
        3: { name: "morning  SHOW", list: "search" }
      },
      episodes: planned.episodes
    };
    check(
      "next: of every show called so, but not of one that is kept out",
      core.nextOf(halfOut, "morning show", early).id,
      33
    );
    check("next: a name of shows that are all kept out", core.nextOf(halfOut, "night mix", early), null);
    check(
      "next: ... is said to a page that asks for that name alone",
      core.nextOf(halfOut, "night mix", early, true).id,
      31
    );
    check(
      "next: ... which gets the others first all the same",
      core.nextOf(halfOut, "morning show", early, true).id,
      33
    );

    // -- from one episode to the next -----------------------------------------
    check("playing on: the hours the page says", core.playOnOf("6"), 6);
    check("playing on: none at all", core.playOnOf("0"), 0);
    check("playing on: a whole day at the most", core.playOnOf("24"), 24);
    check("playing on: nothing said, four", core.playOnOf(null), 4);
    check("playing on: a mark nobody filled in, four", core.playOnOf("__PLAY_ON__"), 4);
    check("playing on: more than a day, four", core.playOnOf("25"), 4);
    check("playing on: no whole number, four", core.playOnOf("2.5"), 4);
    check("playing on: less than nothing, four", core.playOnOf("-1"), 4);
    var evening = [
      { id: 4, starts: "2026-03-02T21:00:00Z", sources: [] },
      { id: 1, starts: "2026-03-02T18:00:00Z", sources: [1] },
      { id: 5, starts: "2026-03-03T05:00:00Z", sources: [1] },
      { id: 3, starts: "2026-03-02T20:00:00Z", sources: [1] },
      { id: 2, starts: "2026-03-02T19:00:00Z", sources: [1] }
    ];
    function heard(episode) {
      return episode.sources.length > 0;
    }
    function idOf(episode) {
      return episode ? episode.id : null;
    }
    check("next: the one broadcast after it", idOf(core.nextEpisode(evening, evening[1], heard)), 2);
    check("next: whatever the order of the list", idOf(core.nextEpisode(evening, evening[4], heard)), 3);
    check("next: one without audio is passed", idOf(core.nextEpisode(evening, evening[3], heard)), 5);
    check("next: the day after, where the day ends", idOf(core.nextEpisode(evening, evening[0], heard)), 5);
    check("next: none after the newest", idOf(core.nextEpisode(evening, evening[2], heard)), null);
    function unheard() {
      return false;
    }
    check("next: none where nothing can be played", idOf(core.nextEpisode(evening, evening[1], unheard)), null);
    check("next: never the same again", idOf(core.nextEpisode([evening[1]], evening[1], heard)), null);
    check("next: no list, none", idOf(core.nextEpisode(null, evening[1], heard)), null);

    // -- an episode that is not online to its end: on air, or over there -------
    var onAir = { ends: "2026-06-05T17:00:00.000Z" };
    var endsAt = Date.parse(onAir.ends);
    check("over: not while the episode is on air", core.isOver(onAir, endsAt - 1), false);
    check("over: from its end on", core.isOver(onAir, endsAt), true);
    check("over: and any time after", core.isOver(onAir, endsAt + 600000), true);
    check(
      "over: an end that cannot be read has not passed",
      core.isOver({ ends: "soon" }, endsAt),
      false
    );
    check("over: nor one that is not said", core.isOver({}, endsAt), false);
    check("over: no episode, none that is over", core.isOver(null, endsAt), false);
    check(
      "pictures: the same file is tried once",
      core.picturesOf({ picture: made }, { picture: made }),
      [{ path: made, station: false }]
    );
    check(
      "pictures: what is no made file is none",
      core.picturesOf({ picture: "https://example.org/a.jpg" }, { picture: "logo.png" }),
      []
    );

    // -- the address ----------------------------------------------------------
    check("hash: episode and moment", core.parseHash("#e=4711&t=754"), { episode: 4711, t: 754 });
    check("hash: without the sign", core.parseHash("e=7"), { episode: 7, t: null });
    check("hash: empty", core.parseHash(""), { episode: null, t: null });
    check("hash: no number", core.parseHash("#e=abc&t=1e3"), { episode: null, t: null });
    check("hash: no negative moment", core.parseHash("#e=1&t=-5"), { episode: 1, t: null });
    check("hash: other keys left out", core.parseHash("#x=1&e=2&e"), { episode: 2, t: null });
    check("hash: written", core.formatHash(4711, 754.9), "#e=4711&t=754");
    check("hash: never before the start", core.formatHash(1, -3), "#e=1&t=0");
    check("hash: there and back", core.parseHash(core.formatHash(12, 3599)), { episode: 12, t: 3599 });
    check(
      "link: followed, or only loaded again",
      ["navigate", "reload", "back_forward", "prerender", undefined].map(core.byLink),
      [true, false, false, true, true]
    );

    // -- texts ---------------------------------------------------------------
    check("fill: values", core.fill("{a} and {b}", { a: 1, b: "two" }), "1 and two");
    check("fill: unknown stays", core.fill("{a} and {b}", { a: 1 }), "1 and {b}");

    // -- the timeline: 30 s of audio, a hole of 60 s, 60 s of audio ------------
    var holed = [
      { t: 0, pos: 0, len: 30 },
      { t: 90, pos: 30, len: 60 }
    ];
    check("piece: at the start", core.pieceAt(holed, 0), 0);
    check("piece: before the join", core.pieceAt(holed, 29.9), 0);
    check("piece: at the join", core.pieceAt(holed, 30), 1);
    check("piece: past the end", core.pieceAt(holed, 500), 1);
    near("moment: in the first piece", core.posToT(holed, 10), 10);
    near("moment: at the join", core.posToT(holed, 30), 90);
    near("moment: in the second piece", core.posToT(holed, 45), 105);
    near("moment: not past the audio", core.posToT(holed, 95), 150);
    near("moment: without a timeline", core.posToT([], 5), 5);
    check("position: audio", core.tToPos(holed, 10), { pos: 10, kind: "audio" });
    check("position: in the hole", core.tToPos(holed, 50), { pos: 30, kind: "hole" });
    check("position: after the hole", core.tToPos(holed, 100), { pos: 40, kind: "audio" });
    check("position: the last moment", core.tToPos(holed, 150.5), { pos: 90, kind: "audio" });
    check("position: beyond the file", core.tToPos(holed, 200), { pos: 90, kind: "beyond" });
    check("position: without a timeline", core.tToPos([], 5), { pos: 5, kind: "audio" });
    var late = [{ t: 20, pos: 0, len: 40 }];
    check("position: before the first audio", core.tToPos(late, 0), { pos: 0, kind: "hole" });
    near("moment: of a file that begins late", core.posToT(late, 0), 20);
    check("audio seconds", core.audioSeconds(holed), 90);
    check("hole before the second piece", core.gapBefore(holed, 1), 60);
    check("no hole before the first piece", core.gapBefore(holed, 0), 0);
    check("no hole behind the last piece", core.gapBefore(holed, 2), 0);
    var wrong = [];
    for (var pos = 0; pos < 90; pos += 1) {
      var back = core.tToPos(holed, core.posToT(holed, pos));
      if (Math.abs(back.pos - pos) > 0.001 || back.kind !== "audio") {
        wrong.push(pos);
      }
    }
    check("every position there and back", wrong, []);

    // -- the clock of the station ----------------------------------------------
    var noon = Date.UTC(2026, 5, 5, 12, 0, 9);
    var berlin = core.makeClock("Europe/Berlin");
    check("clock: by the name of the zone", berlin(noon, 0), {
      year: 2026,
      month: 6,
      day: 5,
      hour: 14,
      minute: 0,
      second: 9
    });
    var midnight = berlin(Date.UTC(2026, 5, 5, 22, 0, 0));
    check("clock: midnight is 00, on the next day", [midnight.hour, midnight.day], [0, 6]);
    // the night the clocks go back: 02:30 comes twice
    check("clock: before the change", core.hhmm(berlin(Date.UTC(2026, 9, 25, 0, 30, 0))), "2:30");
    check("clock: after the change", core.hhmm(berlin(Date.UTC(2026, 9, 25, 1, 30, 0))), "2:30");
    check("clock: by the offset without a zone", core.hhmm(core.makeClock("")(noon, 120)), "14:00");
    check(
      "clock: by the offset with an unknown zone",
      core.hhmm(core.makeClock("No/Such_Zone")(noon, -90)),
      "10:30"
    );
    var here = new Date(noon);
    check(
      "clock: of the listener when nothing is known",
      core.hhmmss(core.makeClock("")(noon)),
      core.hhmmss({ hour: here.getHours(), minute: here.getMinutes(), second: here.getSeconds() })
    );
    check(
      "clock: the hour as it is said, the rest in two digits",
      core.hhmmss({ hour: 7, minute: 5, second: 9 }),
      "7:05:09"
    );
    check("clock: midnight", core.hhmm({ hour: 0, minute: 0 }), "0:00");
    check("clock: an hour of two digits", core.hhmm({ hour: 14, minute: 5 }), "14:05");
    // no-break space, dash, space: a line never begins with the dash
    check(
      "clock: from one time to another",
      core.fromTo({ hour: 0, minute: 0 }, { hour: 5, minute: 0 }),
      "0:00\u00a0\u2013 5:00"
    );
    check(
      "clock: a span across noon",
      core.fromTo({ hour: 9, minute: 30 }, { hour: 13, minute: 0 }),
      "9:30\u00a0\u2013 13:00"
    );

    // -- days ------------------------------------------------------------------
    var english = core.dayLabel(2026, 6, 5, "en");
    var german = core.dayLabel(2026, 6, 5, "de");
    check("day: English names the weekday", /^Fri/.test(english), true);
    check("day: German names the weekday", /^Fr/.test(german) && german !== english, true);
    check("day: the month is a word", /Jun/.test(english) && /Jun/.test(german), true);
    check("day: the day is in it", /5/.test(english) && /5/.test(german), true);
    var full = core.dayLabel(2026, 6, 5, "de", true);
    check("day: written out", /Freitag/.test(full) && /Juni/.test(full) && /5/.test(full), true);
    check("day: written out in English", /Friday/.test(core.dayLabel(2026, 6, 5, "en", true)), true);
    check("day of the week: English", core.weekdayLabel(2026, 6, 5, "en"), "Fri");
    check("day of the week: German", /^Fr\.?$/.test(core.weekdayLabel(2026, 6, 5, "de")), true);

    // -- what is drawn of a file ---------------------------------------------------
    check("stretches: a hole parts them", core.stretches(holed), [
      { from: 0, to: 30 },
      { from: 90, to: 150 }
    ]);
    var joined = [
      { t: 0, pos: 0, len: 1800.02 },
      { t: 1800, pos: 1800.02, len: 3600 }
    ];
    check("stretches: a join of two recordings does not", core.stretches(joined), [
      { from: 0, to: 5400 }
    ]);
    check("stretches: nothing of nothing", core.stretches([]), []);

    // where the listener stopped
    var none = { last: null, of: {} };
    check("heard: nothing kept", core.heardFrom(null), none);
    check("heard: not what this player writes", core.heardFrom('{"v":2,"of":{"7":[5,0,1]}}'), none);
    check("heard: a list is no such thing", core.heardFrom('{"v":1,"of":[[5,0,1]]}'), none);
    check("heard: broken", core.heardFrom("{"), none);
    var keptText = '{"v":1,"last":7,"of":{"7":[640.9,0,1000],"8":[3600,1,900],"x":[1,0,1],"9":"no"}}';
    var keptHeard = core.heardFrom(keptText);
    check("heard: what was kept, and nothing else", keptHeard, {
      last: 7,
      of: { 7: { t: 640, done: false, when: 1000 }, 8: { t: 3600, done: true, when: 900 } }
    });
    check(
      "heard: an episode listened to last that is not among them",
      core.heardFrom('{"v":1,"last":5,"of":{"7":[10,0,1]}}').last,
      null
    );
    check("heard: a moment before the start is none", core.heardFrom('{"v":1,"of":{"7":[-1,0,1]}}'), none);
    check(
      "heard: written as it is read",
      core.heardFrom(core.heardText(keptHeard)),
      keptHeard
    );
    check(
      "heard: the text the browser keeps",
      core.heardText(keptHeard),
      '{"v":1,"last":7,"of":{"7":[640,0,1000],"8":[3600,1,900]}}'
    );
    var on = core.heardWith(keptHeard, 9, 120.7, 3600, 2000500);
    check("heard: a moment in another episode", on.of[9], { t: 120, done: false, when: 2000 });
    check("heard: ... which is the one listened to last", on.last, 9);
    check("heard: ... and the others stay", [on.of[7].t, on.of[8].done], [640, true]);
    check("heard: what was kept is not changed", keptHeard.last, 7);
    check("heard: near its end an episode is heard", core.heardWith(none, 4, 3571, 3600, 0).of[4].done, true);
    check("heard: a little before that it is not", core.heardWith(none, 4, 3569, 3600, 0).of[4].done, false);
    check(
      "heard: heard once, it stays so when it is begun again",
      core.heardWith(keptHeard, 8, 60, 3600, 5000).of[8],
      { t: 60, done: true, when: 5 }
    );
    var many = none;
    for (var heardId = 1; heardId <= 601; heardId += 1) {
      many = core.heardWith(many, heardId, 100, 3600, heardId * 1000);
    }
    check("heard: no more than six hundred", Object.keys(many.of).length, 600);
    check("heard: the one listened to longest ago goes", [!!many.of[1], !!many.of[2], !!many.of[601]], [
      false,
      true,
      true
    ]);
    check("heard: of what is online everything stays", core.heardOf(keptHeard, [7, 8, 9]) === keptHeard, true);
    check("heard: an episode that went offline goes", core.heardOf(keptHeard, [8]), {
      last: null,
      of: { 8: { t: 3600, done: true, when: 900 } }
    });
    check("heard: ... the one listened to last stays if it is online", core.heardOf(keptHeard, [7]).last, 7);
    check("go on: where the listener stopped", core.heardAt(keptHeard, 7, 3600), 640);
    check("go on: heard to its end, from the start", core.heardAt(keptHeard, 8, 3600), 0);
    check("go on: nothing heard of it", core.heardAt(keptHeard, 3, 3600), 0);
    check("go on: hardly begun, from the start", core.heardAt(core.heardWith(none, 3, 14, 3600, 0), 3, 3600), 0);
    check("go on: begun", core.heardAt(core.heardWith(none, 3, 15, 3600, 0), 3, 3600), 15);
    check(
      "go on: begun again after it was heard",
      core.heardAt(core.heardWith(keptHeard, 8, 60, 3600, 0), 8, 3600),
      60
    );

    // cards, the sleep timer, a word of the address
    check("cards: a folder next to the programme", core.cardsOf("e/"), "e/");
    check(
      "cards: nothing else",
      [null, undefined, "", "e", "/e/", "../e/", "https://example.org/e/", "E/", 5].map(core.cardsOf),
      ["", "", "", "", "", "", "", "", ""]
    );
    check("cards: the link to a moment", core.cardLink("e/", 1234, 61.9), "e/1234.html#t=61");
    check("cards: the link to the start", core.cardLink("e/", 1234), "e/1234.html#t=0");
    check("sleep: the minutes of the timer", core.sleepMinutes, [15, 30, 60, 120, 180]);
    check(
      "sleep: what its list hands over",
      ["15", "30", "60", "120", "180", "end", "0"].map(core.sleepOf),
      [15, 30, 60, 120, 180, "end", 0]
    );
    check(
      "sleep: anything else is no choice",
      ["", "45", "1e1", "-15", " 15", "END", null, undefined].map(core.sleepOf),
      [null, null, null, null, null, null, null, null]
    );
    check("sleep: minutes left, counted up", core.minutesLeft(1000 + 29 * 60000 + 1, 1000), 30);
    check("sleep: whole minutes", core.minutesLeft(1000 + 30 * 60000, 1000), 30);
    check("sleep: never none", [core.minutesLeft(1500, 1000), core.minutesLeft(900, 1000)], [1, 1]);
    check("address: without a word", core.withoutWord("?show=Morning%20Show&layout=stage", "show"), "?layout=stage");
    check("address: without the only word", core.withoutWord("?show=News", "show"), "");
    check("address: a word that is not there", core.withoutWord("?layout=list", "show"), "?layout=list");
    check("address: another word that begins the same", core.withoutWord("?shows=1", "show"), "?shows=1");
  }

  try {
    if (!core) {
      throw new Error("player.js did not load");
    }
    run();
  } catch (error) {
    failures.push("the self-test itself: " + error);
    var line = document.createElement("li");
    line.textContent = "FAILED " + error;
    results.appendChild(line);
  }
  var summary = passed + " passed, " + failures.length + " failed";
  document.getElementById("summary").textContent = summary;
  document.title = "selftest: " + summary;
  window.selftest = { passed: passed, failed: failures.length, failures: failures };
})();
