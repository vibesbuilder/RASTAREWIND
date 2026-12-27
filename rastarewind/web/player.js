/*
 * RASTAREWIND player.
 *
 * A plain script: no library, no build step.  The page loads programme.json
 * from its own folder and plays the files it names.  Everything the page
 * shows is set as text, never as HTML.
 *
 * The player is a page of its own (index.html), or a part of a page of
 * another website (embed.js).  There it leaves alone what belongs to that
 * page: its title, its language and its address.
 *
 * The functions under "core" know nothing about the page; the self-test
 * (tests/web/selftest.html) runs them in a browser.
 */
(function () {
  "use strict";

  var FORMAT = 1;
  /** how often the programme is asked for again (ms) */
  var REFRESH_MS = 120000;
  /** ... and while a listener waits for the next part of a running episode */
  var AWAITING_MS = 60000;
  /** What is planned for the days ahead is asked for again after this long. */
  var UPCOMING_MS = 300000;
  /** hours the player goes on from episode to episode untouched, where the page does not say */
  var PLAY_ON_HOURS = 4;
  /** the sleep timer stops what plays after so many minutes */
  var SLEEP_MINUTES = [15, 30, 60, 120, 180];
  /** so many seconds before its end an episode counts as heard to the end */
  var HEARD_REST = 30;
  /** ... and with less than so many seconds of it, as not begun */
  var HEARD_LEAST = 15;
  /** the most episodes the browser keeps a place of */
  var MOST_HEARD = 600;
  /** while it plays, the place in an episode is kept so often (ms) */
  var HEARD_EVERY_MS = 10000;
  var BACK_SECONDS = 15;
  var FORWARD_SECONDS = 30;
  /** a hole shorter than this is not worth a word (s) */
  var GAP_WORTH_TELLING = 1.5;
  /** a passing word ("Link copied.") goes again after this (ms) */
  var PASSING_MS = 6000;
  /** no audio for this long although it should play: look after the file (ms) */
  var STUCK_MS = 10000;
  /** ... and after so many looks at a file that is there, load it afresh */
  var STUCK_ROUNDS = 3;
  /** the word in an address that says: its visitor came to install the app */
  var INSTALL_WORD = "install";
  /** a row that is brought into sight keeps this far from the player (px) */
  var ROW_AIR = 8;
  /** the service of the station learns of changed marks after this long (ms) */
  var TELL_AFTER_MS = 1500;
  /** a browser that is asked for an address to be told at gets this long (ms) */
  var TELL_PATIENCE_MS = 20000;
  /** a word about the messages, said away from the favourites, goes again after this (ms) */
  var TELL_SAID_MS = 20000;
  /** a touch so soon after the question to install appeared is no answer (ms) */
  var OFFER_CALM_MS = 500;

  /** so many days stand in one row; with more, the player also steps by weeks */
  var ROW_DAYS = 8;
  var WEEK_DAYS = 7;
  /** the sheet of the days never shows more weeks than this, the newest ones */
  var SHEET_WEEKS = 8;

  /** how the player lays itself out; the first when nothing else is asked */
  var LAYOUTS = ["schedule", "list", "stage"];
  /** its colours: one of the two sets, or the one the device asks for */
  var SCHEMES = ["light", "dark", "auto"];
  /** what the list can show: the days, the shows, the favourites, what is planned */
  var VIEWS = ["days", "shows", "favourites", "programme"];

  var TEXT = {
    en: {
      title: "Listen again",
      loading: "Loading the programme…",
      load_failed: "The programme could not be loaded.",
      outdated: "This page is out of date. Please load it again.",
      retry: "Try again",
      nothing: "There is nothing to listen to at the moment.",
      days: "Day",
      episodes: "Episodes of the day",
      player: "Player",
      play: "Play",
      pause: "Pause",
      back: "Back 15 seconds",
      forward: "Forward 30 seconds",
      position: "Position in the episode",
      volume: "Volume",
      copy_link: "Copy a link to this moment",
      link_copied: "Link copied.",
      link_shown: "Link to this moment: {url}",
      own_window: "Open in a window of its own",
      on_air: "On air – available up to {time}",
      rest_soon: "Available up to {time} – the rest follows soon",
      pending: "Available soon",
      missing: "{minutes} min missing",
      gap: "{duration} are missing here.",
      not_yet: "This part is not available yet.",
      not_recorded: "This part was not recorded.",
      more_later: "To be continued: the next part follows as soon as it has been recorded.",
      rest_later: "The rest follows soon.",
      continued: "The next part is here.",
      press_play: "The next part is here. Press play to go on.",
      next_episode: "On to the next episode.",
      back_stays: "Still playing",
      back_again: "Back once more closes the app.",
      still_there: "Still listening? Press play to go on.",
      gone: "This episode is no longer available.",
      play_failed: "Playback failed.",
      show_page: "About the show",
      until: "Available until {date}",
      until_time: "until {time}",
      today: "Today",
      yesterday: "Yesterday",
      tomorrow: "Tomorrow",
      day_before: "Day before",
      day_after: "Day after",
      week_before: "Week before",
      week_after: "Week after",
      pick_day: "Choose a day",
      calendar: "Days to listen to",
      night: "Night",
      morning: "Morning",
      afternoon: "Afternoon",
      evening: "Evening",
      span_hours: "{h} h",
      span_minutes: "{m} min",
      span_both: "{h} h {m} min",
      choose: "Choose an episode",
      choose_hint: "The days and their episodes are in the list below.",
      seconds: "{n} seconds",
      minutes: "{n} minutes",
      favourites: "Favourites",
      favourite: "Favourite",
      favourite_add: "Add this show to your favourites",
      favourite_remove: "Take this show out of your favourites",
      favourites_none: "No favourites yet. Choose an episode, then the star.",
      favourites_nothing: "Nothing of your favourite shows is online at the moment.",
      tab_online: "Online",
      tab_upcoming: "Coming up",
      upcoming_nothing: "No date of your favourite shows is known at the moment.",
      upcoming_failed: "The dates could not be loaded.",
      views: "Views",
      view_days: "Days",
      view_shows: "Shows",
      view_programme: "Programme",
      search: "Search for a show",
      shows_none: "No show found.",
      all_shows: "All shows",
      count_one: "1 episode",
      count_many: "{n} episodes",
      programme_nothing: "No dates are known at the moment.",
      calendar_ahead: "Days of the programme",
      install: "Install as app",
      install_pad_1: "Tap {share} “Share” at the top, in the bar of Safari.",
      install_phone_1:
        "Tap {share} “Share” at the bottom, in the bar of Safari. " +
        "Not there? Tap {dots} first.",
      install_share_1:
        "Open the share menu of your browser: {share}. " +
        "It is in the address bar or in the menu {dots}.",
      install_step_2: "Choose {add} “Add to Home Screen”.",
      install_step_3: "Tap “Add”.",
      install_else:
        "No such entry? Then your browser cannot do it – " +
        "open this page in Safari.",
      install_none:
        "Brave cannot do that on an iPhone or iPad. Open this page in Safari – " +
        "there it is {share} “Share”, then “Add to Home Screen”.",
      install_copy: "Copy the address",
      install_copied: "Address copied",
      install_address: "The address of this page: {url}",
      install_menu: "In the menu of the browser: “Install app” or “Add to Home screen”.",
      install_offer: "Put this player on your device as an app?",
      not_now: "Not now",
      close: "Close",
      open_app: "Open as app",
      more_in_app: "More features in the app",
      share_link: "Share this moment",
      heard: "Heard",
      heard_left: "{n} min left",
      taken_up: "Going on where you stopped.",
      last_heard: "Last listened to. Press play to go on.",
      show_nothing: "Nothing of this show is online at the moment.",
      sleep: "Sleep timer",
      sleep_off: "Sleep timer off",
      sleep_minutes: "Stop in {n} minutes",
      sleep_hour: "Stop in 1 hour",
      sleep_hours: "Stop in {n} hours",
      sleep_end: "Stop at the end of the episode",
      sleep_left: "Sleep timer: {n} min left",
      sleep_until_end: "Sleep timer: until the end of the episode",
      sleep_done: "Sleep timer: playback stopped.",
      tell: "Notifications",
      tell_start: "Switch notifications on",
      tell_ask: "Never miss an episode",
      tell_done: "Notifications are on",
      tell_ask_show:
        "Get a message on this device as soon as " +
        "a new episode of “{show}” is online.",
      next_date: "Next date",
      tell_off: "Get a message on this device when a new episode of your favourites is online.",
      tell_on: "This device gets a message when a new episode of your favourites is online.",
      tell_blocked:
        "Notifications are blocked for this page. Allow them in the settings of the browser.",
      tell_failed: "Notifications could not be switched on. Please try again later.",
      tell_ios:
        "On an iPhone or iPad, notifications come with the app: " +
        "put this page on the Home Screen first.",
      tell_cannot: "This browser cannot show notifications of this page."
    },
    de: {
      title: "Nachhören",
      loading: "Das Programm wird geladen …",
      load_failed: "Das Programm konnte nicht geladen werden.",
      outdated: "Diese Seite ist veraltet. Bitte neu laden.",
      retry: "Erneut versuchen",
      nothing: "Zurzeit gibt es nichts zum Nachhören.",
      days: "Tag",
      episodes: "Episoden des Tages",
      player: "Player",
      play: "Abspielen",
      pause: "Pause",
      back: "15 Sekunden zurück",
      forward: "30 Sekunden vor",
      position: "Stelle in der Episode",
      volume: "Lautstärke",
      copy_link: "Link zu dieser Stelle kopieren",
      link_copied: "Link kopiert.",
      link_shown: "Link zu dieser Stelle: {url}",
      own_window: "In eigenem Fenster öffnen",
      on_air: "Läuft noch – bis {time} verfügbar",
      rest_soon: "Bis {time} verfügbar – der Rest folgt in Kürze",
      pending: "In Kürze verfügbar",
      missing: "{minutes} min fehlen",
      gap: "Hier fehlen {duration}.",
      not_yet: "Dieser Teil ist noch nicht verfügbar.",
      not_recorded: "Dieser Teil wurde nicht aufgezeichnet.",
      more_later: "Fortsetzung folgt, sobald der nächste Teil aufgezeichnet ist.",
      rest_later: "Der Rest folgt in Kürze.",
      continued: "Der nächste Teil ist da.",
      press_play: "Der nächste Teil ist da. Zum Weiterhören auf Abspielen drücken.",
      next_episode: "Weiter mit der nächsten Episode.",
      back_stays: "Die Wiedergabe läuft weiter",
      back_again: "Noch einmal Zurück schließt die App.",
      still_there: "Noch da? Zum Weiterhören auf Abspielen drücken.",
      gone: "Diese Episode ist nicht mehr verfügbar.",
      play_failed: "Die Wiedergabe ist fehlgeschlagen.",
      show_page: "Zur Sendung",
      until: "Verfügbar bis {date}",
      until_time: "bis {time}",
      today: "Heute",
      yesterday: "Gestern",
      tomorrow: "Morgen",
      day_before: "Tag davor",
      day_after: "Tag danach",
      week_before: "Woche davor",
      week_after: "Woche danach",
      pick_day: "Tag wählen",
      calendar: "Tage zum Nachhören",
      night: "Nacht",
      morning: "Morgen",
      afternoon: "Nachmittag",
      evening: "Abend",
      span_hours: "{h} Std.",
      span_minutes: "{m} min",
      span_both: "{h} Std. {m} min",
      choose: "Wähle eine Episode",
      choose_hint: "Die Tage und ihre Episoden stehen in der Liste darunter.",
      seconds: "{n} Sekunden",
      minutes: "{n} Minuten",
      favourites: "Favoriten",
      favourite: "Favorit",
      favourite_add: "Diese Sendung zu den Favoriten nehmen",
      favourite_remove: "Diese Sendung aus den Favoriten nehmen",
      favourites_none: "Noch keine Favoriten. Wähle eine Episode und dann den Stern.",
      favourites_nothing: "Von deinen Favoriten ist zurzeit nichts online.",
      tab_online: "Nachhören",
      tab_upcoming: "Demnächst",
      upcoming_nothing: "Für deine Favoriten ist zurzeit kein Termin bekannt.",
      upcoming_failed: "Die Termine konnten nicht geladen werden.",
      views: "Ansichten",
      view_days: "Tage",
      view_shows: "Sendungen",
      view_programme: "Programm",
      search: "Sendung suchen",
      shows_none: "Keine Sendung gefunden.",
      all_shows: "Alle Sendungen",
      count_one: "1 Episode",
      count_many: "{n} Episoden",
      programme_nothing: "Zurzeit sind keine Termine bekannt.",
      calendar_ahead: "Tage des Programms",
      install: "Als App installieren",
      install_pad_1: "Tippe oben in der Leiste von Safari auf {share} „Teilen“.",
      install_phone_1:
        "Tippe unten in der Leiste von Safari auf {share} „Teilen“. " +
        "Nicht zu sehen? Dann zuerst auf {dots}.",
      install_share_1:
        "Öffne das Teilen-Menü deines Browsers: {share}. " +
        "Es sitzt in der Adresszeile oder im Menü {dots}.",
      install_step_2: "Wähle {add} „Zum Home-Bildschirm“.",
      install_step_3: "Tippe auf „Hinzufügen“.",
      install_else:
        "Fehlt der Eintrag? Dann kann dein Browser das nicht – " +
        "öffne die Seite in Safari.",
      install_none:
        "Brave kann das auf iPhone und iPad nicht. Öffne diese Seite in Safari – " +
        "dort geht es über {share} „Teilen“ und „Zum Home-Bildschirm“.",
      install_copy: "Adresse kopieren",
      install_copied: "Adresse kopiert",
      install_address: "Die Adresse dieser Seite: {url}",
      install_menu: "Im Browser-Menü: „App installieren“ oder „Zum Startbildschirm hinzufügen“.",
      install_offer: "Diesen Player als App auf dein Gerät holen?",
      not_now: "Nicht jetzt",
      close: "Schließen",
      open_app: "Als App öffnen",
      more_in_app: "Mehr Funktionen in der App",
      share_link: "Diese Stelle teilen",
      heard: "Gehört",
      heard_left: "Noch {n} min",
      taken_up: "Weiter an der Stelle, an der du aufgehört hast.",
      last_heard: "Zuletzt gehört. Zum Weiterhören auf Abspielen drücken.",
      show_nothing: "Von dieser Sendung ist gerade nichts online.",
      sleep: "Schlaf-Timer",
      sleep_off: "Schlaf-Timer aus",
      sleep_minutes: "Stopp in {n} Minuten",
      sleep_hour: "Stopp in 1 Stunde",
      sleep_hours: "Stopp in {n} Stunden",
      sleep_end: "Stopp am Ende der Episode",
      sleep_left: "Schlaf-Timer: noch {n} min",
      sleep_until_end: "Schlaf-Timer: bis zum Ende der Episode",
      sleep_done: "Schlaf-Timer: Wiedergabe angehalten.",
      tell: "Benachrichtigungen",
      tell_start: "Benachrichtigungen einschalten",
      tell_ask: "Keine Episode mehr verpassen",
      tell_done: "Benachrichtigungen sind eingeschaltet",
      tell_ask_show:
        "Lass dir auf diesem Gerät Bescheid geben, " +
        "sobald eine neue Episode von „{show}“ online ist.",
      next_date: "Nächster Termin",
      tell_off:
        "Lass dir auf diesem Gerät Bescheid geben, " +
        "sobald eine neue Episode deiner Favoriten online ist.",
      tell_on:
        "Dieses Gerät erhält eine Nachricht, " +
        "sobald eine neue Episode deiner Favoriten online ist.",
      tell_blocked:
        "Benachrichtigungen sind für diese Seite gesperrt. " +
        "Erlaube sie in den Einstellungen des Browsers.",
      tell_failed:
        "Die Benachrichtigungen konnten nicht eingeschaltet werden. " +
        "Bitte versuche es später noch einmal.",
      tell_ios:
        "Auf iPhone und iPad kommen Benachrichtigungen mit der App: " +
        "Hol dir diese Seite zuerst auf den Home-Bildschirm.",
      tell_cannot: "Dieser Browser kann keine Benachrichtigungen dieser Seite anzeigen."
    }
  };

  // -------------------------------------------------------------------------
  // core: no page, no clock
  // -------------------------------------------------------------------------

  /** The first of the wanted languages ("de-AT", "en", ...) the player speaks, or null. */
  function pickLanguage(wanted, supported) {
    for (var i = 0; i < wanted.length; i += 1) {
      var tag = String(wanted[i] || "").toLowerCase().split("-")[0];
      if (tag && supported.indexOf(tag) >= 0) {
        return tag;
      }
    }
    return null;
  }

  /** The first of the wanted values that is one of the allowed, or the fallback. */
  function pickOne(wanted, allowed, fallback) {
    for (var i = 0; i < wanted.length; i += 1) {
      var value = String(wanted[i] || "").toLowerCase();
      if (allowed.indexOf(value) >= 0) {
        return value;
      }
    }
    return fallback;
  }

  /** The part of the day an hour of the clock belongs to. */
  function partOfDay(hour) {
    if (hour < 6) {
      return "night";
    }
    if (hour < 12) {
      return "morning";
    }
    return hour < 18 ? "afternoon" : "evening";
  }

  /** A length of time in whole hours and minutes, never less than a minute. */
  function hoursAndMinutes(seconds) {
    var minutes = Math.max(1, Math.round(seconds / 60));
    return { h: Math.floor(minutes / 60), m: minutes % 60 };
  }

  /** The calendar day ("2026-06-05") so many days after another, or before it. */
  function shiftDay(day, by) {
    var parts = String(day).split("-");
    var date = new Date(Date.UTC(+parts[0], +parts[1] - 1, +parts[2] + by));
    return date.getUTCFullYear() + "-" + pad(date.getUTCMonth() + 1) + "-" + pad(date.getUTCDate());
  }

  /** A calendar day ("2026-06-05") as the milliseconds of its midnight in UTC. */
  function dayMs(day) {
    var parts = String(day).split("-");
    return Date.UTC(+parts[0], +parts[1] - 1, +parts[2]);
  }

  /** How many days a calendar day lies after another; negative when before it. */
  function daysBetween(from, to) {
    return Math.round((dayMs(to) - dayMs(from)) / 86400000);
  }

  /** The day of the week of a calendar day: 0 is Monday, 6 Sunday. */
  function weekdayOf(day) {
    return (new Date(dayMs(day)).getUTCDay() + 6) % 7;
  }

  /**
   * The day a week before a day (``by`` -1) or after it (1), among the days
   * there are: the same day of the week where there is one, otherwise the
   * day nearest to it that way - past an end of the days, the last one.
   * Null when there is no day that way at all.
   */
  function weekFrom(days, day, by) {
    if (!day) {
      return null;
    }
    var wanted = shiftDay(day, WEEK_DAYS * by);
    var found = null;
    var off = 0;
    days.forEach(function (other) {
      if (daysBetween(day, other) * by <= 0) {
        return;
      }
      var distance = Math.abs(daysBetween(wanted, other));
      if (found === null || distance < off) {
        found = other;
        off = distance;
      }
    });
    return found;
  }

  /**
   * Where a row of ``size`` days begins so that it shows the day at
   * ``index`` of ``count``: rows counted from the first day, and the last
   * row moved up so that it is full.
   */
  function rowStart(count, index, size) {
    if (count <= size || index < 0) {
      return 0;
    }
    return Math.min(Math.floor(index / size) * size, count - size);
  }

  /**
   * The same with the rows counted from the last day: of what is planned
   * the days begin with today, and today is the last of them.  No day
   * chosen: the last row.
   */
  function rowStartBack(count, index, size) {
    if (count <= size) {
      return 0;
    }
    if (index < 0) {
      return count - size;
    }
    return count - size - rowStart(count, count - 1 - index, size);
  }

  /**
   * The sheet of a calendar from one day to another: whole weeks, Monday to
   * Sunday, oldest first; no more than ``most`` weeks, the newest ones.
   */
  function calendarWeeks(oldest, newest, most) {
    var last = shiftDay(newest, WEEK_DAYS - 1 - weekdayOf(newest));
    var first = shiftDay(oldest, -weekdayOf(oldest));
    var count = Math.max(1, Math.min(most, (daysBetween(first, last) + 1) / WEEK_DAYS));
    var weeks = [];
    for (var week = count - 1; week >= 0; week -= 1) {
      var row = [];
      for (var day = WEEK_DAYS - 1; day >= 0; day -= 1) {
        row.push(shiftDay(last, -(week * WEEK_DAYS + day)));
      }
      weeks.push(row);
    }
    return weeks;
  }

  var TICK_STEPS = [60, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200];

  /**
   * The moments of an episode (seconds after its start) to name below its
   * time line: round times of the clock, in the finest step that gives no
   * more than ``most``, and none close to an end, where the start and the
   * end are named anyway.  ``start`` is the second of the day at which the
   * episode begins, ``span`` its length.
   */
  function ticks(start, span, most) {
    var edge = span * 0.1;
    for (var i = 0; i < TICK_STEPS.length; i += 1) {
      var step = TICK_STEPS[i];
      var found = [];
      for (var t = step - (start % step); t < span; t += step) {
        if (t >= edge && t <= span - edge) {
          found.push(t);
        }
      }
      if (found.length <= most) {
        return found;
      }
    }
    return [];
  }

  /** "#e=4711&t=754" - an episode and a moment in it (seconds after its start). */
  /**
   * Did somebody follow a link to get here?  ``kind`` is how the browser
   * says the page was opened.  Loading the page again, or coming back to
   * it in the history, is not following a link: the page of the player
   * keeps the moment somebody listens to in its own address.
   */
  function byLink(kind) {
    return kind !== "reload" && kind !== "back_forward";
  }

  function parseHash(hash) {
    var found = { episode: null, t: null };
    String(hash || "").replace(/^#/, "").split("&").forEach(function (pair) {
      var parts = pair.split("=");
      if (parts.length !== 2 || !/^\d{1,12}$/.test(parts[1])) {
        return;
      }
      if (parts[0] === "e") {
        found.episode = parseInt(parts[1], 10);
      } else if (parts[0] === "t") {
        found.t = parseInt(parts[1], 10);
      }
    });
    return found;
  }

  function formatHash(episode, t) {
    return "#e=" + episode + "&t=" + Math.max(0, Math.floor(t || 0));
  }

  function fill(template, values) {
    return String(template).replace(/\{(\w+)\}/g, function (whole, key) {
      return Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : whole;
    });
  }

  function pad(number) {
    return (number < 10 ? "0" : "") + number;
  }

  /** Number of the piece of the timeline that holds the position in the file. */
  function pieceAt(timeline, pos) {
    var index = 0;
    for (var i = 0; i < timeline.length; i += 1) {
      if (timeline[i].pos <= pos + 0.001) {
        index = i;
      }
    }
    return index;
  }

  /** The moment of the episode (seconds after its start) that plays at ``pos`` in the file. */
  function posToT(timeline, pos) {
    if (!timeline.length) {
      return Math.max(0, pos);
    }
    var piece = timeline[pieceAt(timeline, pos)];
    return piece.t + Math.min(Math.max(0, pos - piece.pos), piece.len);
  }

  /**
   * Where in the file the moment ``t`` of the episode plays.  "audio": it is
   * there.  "hole": it was not recorded, the position is where the audio
   * goes on.  "beyond": nothing after it is in the file, the position is the
   * end of the file.
   */
  function tToPos(timeline, t) {
    if (!timeline.length) {
      return { pos: Math.max(0, t), kind: "audio" };
    }
    for (var i = 0; i < timeline.length; i += 1) {
      var piece = timeline[i];
      if (t < piece.t) {
        return { pos: piece.pos, kind: "hole" };
      }
      if (t < piece.t + piece.len) {
        return { pos: piece.pos + (t - piece.t), kind: "audio" };
      }
    }
    var last = timeline[timeline.length - 1];
    var slack = t - (last.t + last.len);
    return { pos: last.pos + last.len, kind: slack < GAP_WORTH_TELLING ? "audio" : "beyond" };
  }

  /** Seconds of audio in the file. */
  function audioSeconds(timeline) {
    var sum = 0;
    timeline.forEach(function (piece) {
      sum += piece.len;
    });
    return sum;
  }

  /** The hole that ends where piece ``index`` begins (seconds; 0 for the first piece). */
  function gapBefore(timeline, index) {
    if (index <= 0 || index >= timeline.length) {
      return 0;
    }
    var before = timeline[index - 1];
    return Math.max(0, timeline[index].t - (before.t + before.len));
  }

  /**
   * The wall clock of the station at an instant.  By the name of its time
   * zone where the browser knows it - right across a clock change -,
   * otherwise by the offset the episode began with, otherwise by the clock
   * of the listener.
   */
  function makeClock(zone) {
    var formatter = null;
    if (zone && typeof Intl === "object" && Intl.DateTimeFormat) {
      try {
        formatter = new Intl.DateTimeFormat("en-GB", {
          timeZone: zone,
          hourCycle: "h23",
          year: "numeric",
          month: "2-digit",
          day: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit"
        });
        if (typeof formatter.formatToParts !== "function") {
          formatter = null;
        }
      } catch (error) {
        formatter = null;
      }
    }
    return function (ms, offsetMinutes) {
      if (formatter) {
        var named = {};
        formatter.formatToParts(new Date(ms)).forEach(function (part) {
          named[part.type] = part.value;
        });
        return {
          year: +named.year,
          month: +named.month,
          day: +named.day,
          hour: +named.hour % 24,
          minute: +named.minute,
          second: +named.second
        };
      }
      if (typeof offsetMinutes === "number") {
        var shifted = new Date(ms + offsetMinutes * 60000);
        return {
          year: shifted.getUTCFullYear(),
          month: shifted.getUTCMonth() + 1,
          day: shifted.getUTCDate(),
          hour: shifted.getUTCHours(),
          minute: shifted.getUTCMinutes(),
          second: shifted.getUTCSeconds()
        };
      }
      var local = new Date(ms);
      return {
        year: local.getFullYear(),
        month: local.getMonth() + 1,
        day: local.getDate(),
        hour: local.getHours(),
        minute: local.getMinutes(),
        second: local.getSeconds()
      };
    };
  }

  /** "7:05" - the hour as it is said, without a nought before it. */
  function hhmm(parts) {
    return parts.hour + ":" + pad(parts.minute);
  }

  function hhmmss(parts) {
    return hhmm(parts) + ":" + pad(parts.second);
  }

  /** What stands between the two times of a span; a line never begins with the dash. */
  var UNTIL = "\u00a0\u2013 ";

  /** "9:00 – 10:30" - from one time of the clock to another. */
  function fromTo(from, to) {
    return hhmm(from) + UNTIL + hhmm(to);
  }

  /**
   * "Fri, Jun 5" in the language of the page, from a calendar day.  The
   * month as a word: 6/5 and 5/6 are read differently around the world.
   */
  function dayLabel(year, month, day, language, full) {
    var date = new Date(Date.UTC(year, month - 1, day));
    try {
      return date.toLocaleDateString(language, {
        weekday: full ? "long" : "short",
        day: "numeric",
        month: full ? "long" : "short",
        timeZone: "UTC"
      });
    } catch (error) {
      return year + "-" + pad(month) + "-" + pad(day);
    }
  }

  /**
   * A month in the language of the page: "June 2026", or as ``form`` asks
   * "June" ("long") or "Jun" ("short"); "" where the browser cannot say.
   */
  function monthLabel(year, month, language, form) {
    var date = new Date(Date.UTC(year, month - 1, 1));
    var how = { month: form || "long", timeZone: "UTC" };
    if (!form) {
      how.year = "numeric";
    }
    try {
      return date.toLocaleDateString(language, how);
    } catch (error) {
      return "";
    }
  }

  /** "Fri" in the language of the page, from a calendar day; "" where the browser cannot say. */
  function weekdayLabel(year, month, day, language) {
    var date = new Date(Date.UTC(year, month - 1, day));
    try {
      return date.toLocaleDateString(language, { weekday: "short", timeZone: "UTC" });
    } catch (error) {
      return "";
    }
  }

  /** A colour for the page from six hex digits, or "" for anything else. */
  function colourOf(value) {
    return /^[0-9a-f]{6}$/i.test(String(value || "")) ? "#" + String(value).toLowerCase() : "";
  }

  /**
   * Where a picture lies, if the value is what this program writes for
   * one: a file in the folder of the pictures, next to the programme.
   */
  function pictureOf(value) {
    var path = String(value || "");
    return /^img\/[0-9a-f]{32}-[0-9]{2,4}\.(jpg|png)$/.test(path) ? path : "";
  }

  /**
   * The pictures that may stand for a show, in the order they are tried:
   * its own, then that of the station - its logo.  Each says which of the
   * two it is: a picture of a show is cut to a square, a logo is not.
   */
  function picturesOf(show, station) {
    var own = pictureOf(show && show.picture);
    var general = pictureOf(station && station.picture);
    var found = [];
    if (own) {
      found.push({ path: own, station: false });
    }
    if (general && general !== own) {
      found.push({ path: general, station: true });
    }
    return found;
  }

  /** so many shows a listener may mark: what a browser keeps has an end */
  var MOST_FAVOURITES = 500;

  /**
   * The name of a show as it is compared.  To a listener a show is what
   * it is called: a studio may keep one programme as several shows - one
   * for every hour it is on air - and a mark is meant for all of them.
   * Capital letters and spaces make no other show.
   */
  function nameKey(name) {
    var said = typeof name === "string" ? name : "";
    if (said.normalize) {
      said = said.normalize("NFC");
    }
    return said.replace(/\s+/g, " ").trim().toLowerCase();
  }

  /**
   * What a listener has marked, from what the browser kept for the page:
   * the names of shows, each once (``names``) - and the numbers of shows
   * marked in a player from before, which kept numbers, as long as their
   * names are not known (``shows``).  Anything else that lies there -
   * written by hand, or of another kind - counts as nothing marked.
   */
  function favouritesFrom(kept) {
    var found = { names: [], shows: [] };
    var read = null;
    try {
      read = JSON.parse(String(kept || ""));
    } catch (error) {
      read = null;
    }
    if (!read || read.v !== 1) {
      return found;
    }
    // without names it was written by a player from before: all by number
    var named = Array.isArray(read.names);
    var keys = [];
    (named ? read.names : []).forEach(function (name) {
      var key = nameKey(name);
      if (key && keys.indexOf(key) < 0 && found.names.length < MOST_FAVOURITES) {
        keys.push(key);
        found.names.push(name);
      }
    });
    var shows = named ? read.old : read.shows;
    (Array.isArray(shows) ? shows : []).forEach(function (id) {
      var whole = typeof id === "number" && isFinite(id) && Math.floor(id) === id && id >= 0;
      if (whole && found.shows.indexOf(id) < 0 && found.shows.length < MOST_FAVOURITES) {
        found.shows.push(id);
      }
    });
    return found;
  }

  /**
   * Of the shows a programme names (by number): the numbers of those a
   * listener has marked - every show called like a marked name, and what
   * is still marked by number.  A show the station keeps out of the shows
   * altogether is no favourite, whatever is marked: the repeat of a show
   * is called like the show, and who marked the show did not ask for it
   * twice.
   */
  function markedShows(marked, shows) {
    var keys = marked.names.map(nameKey);
    return Object.keys(shows || {})
      .map(Number)
      .filter(function (id) {
        var key = nameKey(shows[id] && shows[id].name);
        return (
          listingOf(shows[id]) !== "none" &&
          (marked.shows.indexOf(id) >= 0 || (!!key && keys.indexOf(key) >= 0))
        );
      });
  }

  /**
   * The marks of a player from before, by name: where ``shows`` (of a
   * programme, by number) names a show that is marked by number, its name
   * is marked instead.  A number whose show is not named there waits.
   * Where nothing changes, what was given comes back.
   */
  function favouritesNamed(marked, shows) {
    var names = marked.names.slice();
    var keys = names.map(nameKey);
    var waiting = marked.shows.filter(function (id) {
      var name = shows && shows[id] && shows[id].name;
      var key = nameKey(name);
      if (!key) {
        return true;
      }
      if (keys.indexOf(key) < 0) {
        if (names.length >= MOST_FAVOURITES) {
          return true;
        }
        keys.push(key);
        names.push(name.replace(/\s+/g, " ").trim());
      }
      return false;
    });
    return waiting.length === marked.shows.length ? marked : { names: names, shows: waiting };
  }

  /**
   * The name of the file with what is planned for the days ahead, as the
   * programme gives it: a plain name, for a file beside the programme.
   * Nothing where the station tells no dates.
   */
  function upcomingName(programme) {
    var name = programme && programme.upcoming;
    return typeof name === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$/.test(name) ? name : "";
  }

  /**
   * What is planned (the document of that file): the episodes that begin
   * after ``nowMs``, the soonest first.  A date that has passed is none,
   * whatever the file says: it can be hours old.
   */
  function plannedOf(planned, nowMs) {
    if (!planned || planned.format !== FORMAT || !Array.isArray(planned.episodes)) {
      return [];
    }
    return planned.episodes
      .filter(function (episode) {
        return (
          !!episode &&
          Date.parse(episode.starts) > nowMs &&
          Date.parse(episode.ends) > Date.parse(episode.starts)
        );
      })
      .sort(function (a, b) {
        return Date.parse(a.starts) - Date.parse(b.starts) || a.id - b.id;
      });
  }

  /**
   * When the marked shows are on air next: of what is planned, the
   * episodes of the shows ``marked`` - without those of a show the
   * station keeps out of the shows altogether, also where it is still
   * marked by number.
   */
  function upcomingOf(planned, marked, nowMs) {
    var ahead = plannedOf(planned, nowMs);
    if (!ahead.length) {
      return [];
    }
    var named = planned.shows || {};
    var shows = markedShows(marked, named).concat(marked.shows);
    return ahead.filter(function (episode) {
      return (
        shows.indexOf(Number(episode.show)) >= 0 && listingOf(named[episode.show]) !== "none"
      );
    });
  }

  /**
   * Where a show stands in the view of the shows, as the station has it:
   * "" - in the list -, "search" - found there by the search only - or
   * "none".  Everywhere else such a show is a show like the others.
   */
  function listingOf(show) {
    var said = show && show.list;
    return said === "search" || said === "none" ? said : "";
  }

  /**
   * When a show is on air next: of what is planned, the soonest episode
   * of the shows called ``key`` (nameKey) - or null.  A show the station
   * keeps out of the view of the shows does not count; only where every
   * show of that name is such a one, and ``all`` asks for it, the soonest
   * of them is said.
   */
  function nextOf(planned, key, nowMs, all) {
    if (!key) {
      return null;
    }
    var shows = (planned && planned.shows) || {};
    var same = plannedOf(planned, nowMs).filter(function (episode) {
      return nameKey((shows[episode.show] || {}).name) === key;
    });
    var open = same.filter(function (episode) {
      return listingOf(shows[episode.show]) !== "none";
    });
    return (open.length ? open[0] : all ? same[0] : null) || null;
  }

  /**
   * The calendar days ("2026-06-05") a list of episodes names, each once,
   * the newest first.  What is no such day is left out.
   */
  function daysOf(episodes) {
    var found = [];
    (episodes || []).forEach(function (episode) {
      var day = episode && episode.day;
      if (typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day) && found.indexOf(day) < 0) {
        found.push(day);
      }
    });
    return found.sort().reverse();
  }

  /**
   * What the browser keeps for the page: the marked names, the numbers
   * that wait for their names (``old``) - and nothing else of a listener.
   * ``shows`` is there for a player from before, which reads numbers: the
   * shows that carry a mark (``carrying``), so that no mark is lost to it.
   */
  function favouritesText(marked, carrying) {
    var shows = marked.shows.slice();
    (carrying || []).forEach(function (id) {
      if (shows.indexOf(id) < 0 && shows.length < MOST_FAVOURITES) {
        shows.push(id);
      }
    });
    return JSON.stringify({ v: 1, shows: shows, names: marked.names, old: marked.shows });
  }

  /**
   * What a listener has heard, from what the browser kept for the page:
   * of an episode, by its number, the moment the listener came to (seconds
   * after its start), whether it was heard to its end once, and when that
   * was written (s) - and the episode listened to last.  Anything else
   * that lies there - written by hand, or of another kind - counts as
   * nothing heard.
   */
  function heardFrom(kept) {
    var found = { last: null, of: {} };
    var read = null;
    try {
      read = JSON.parse(String(kept || ""));
    } catch (error) {
      read = null;
    }
    var of = read && read.v === 1 ? read.of : null;
    if (!of || typeof of !== "object" || Array.isArray(of)) {
      return found;
    }
    var count = 0;
    Object.keys(of).forEach(function (id) {
      var entry = of[id];
      if (!/^\d{1,12}$/.test(id) || !Array.isArray(entry) || count >= MOST_HEARD) {
        return;
      }
      var plain = [entry[0], entry[2]].every(function (value) {
        return typeof value === "number" && isFinite(value) && value >= 0;
      });
      if (!plain) {
        return;
      }
      found.of[id] = { t: Math.floor(entry[0]), done: entry[1] === 1, when: Math.floor(entry[2]) };
      count += 1;
    });
    if (typeof read.last === "number" && found.of[String(read.last)]) {
      found.last = read.last;
    }
    return found;
  }

  /** What the browser keeps of it: the places, and nothing else of a listener. */
  function heardText(heard) {
    var of = {};
    Object.keys(heard.of).forEach(function (id) {
      var entry = heard.of[id];
      of[id] = [entry.t, entry.done ? 1 : 0, entry.when];
    });
    return JSON.stringify({ v: 1, last: heard.last, of: of });
  }

  /**
   * What was heard once a listener has come to the moment ``t`` of an
   * episode that is ``span`` seconds long: that episode is the one
   * listened to last.  Heard to its end once, it stays so.  Where there
   * are too many, those go that were listened to longest ago.
   */
  function heardWith(heard, id, t, span, nowMs) {
    var of = {};
    Object.keys(heard.of).forEach(function (key) {
      of[key] = heard.of[key];
    });
    var before = of[String(id)];
    var at = Math.max(0, Math.floor(t));
    of[String(id)] = {
      t: at,
      done: !!(before && before.done) || at >= span - HEARD_REST,
      when: Math.floor(nowMs / 1000)
    };
    var keys = Object.keys(of);
    if (keys.length > MOST_HEARD) {
      keys.sort(function (a, b) {
        return of[a].when - of[b].when;
      });
      keys.slice(0, keys.length - MOST_HEARD).forEach(function (key) {
        delete of[key];
      });
    }
    return { last: id, of: of };
  }

  /**
   * ... and without the episodes that are not online any more (``ids``:
   * those that are): of them nothing is kept.  The same thing back where
   * nothing went.
   */
  function heardOf(heard, ids) {
    var of = {};
    var gone = false;
    Object.keys(heard.of).forEach(function (key) {
      if (ids.indexOf(Number(key)) >= 0) {
        of[key] = heard.of[key];
      } else {
        gone = true;
      }
    });
    if (!gone) {
      return heard;
    }
    return { last: heard.last !== null && of[String(heard.last)] ? heard.last : null, of: of };
  }

  /**
   * Where to go on with an episode that is ``span`` seconds long: at the
   * moment the listener came to - from its start where nothing of it was
   * heard, hardly anything, or all of it.
   */
  function heardAt(heard, id, span) {
    var entry = heard.of[String(id)];
    return !entry || entry.t < HEARD_LEAST || entry.t >= span - HEARD_REST ? 0 : entry.t;
  }

  /**
   * The marks after the star of a show was pressed: without the show if it
   * was marked, with it if not.  A show is marked by its name, so the mark
   * holds for every show called the same.  ``same`` are the numbers of
   * those shows, as far as a programme names them: a mark still kept by
   * number goes with the name.  A show without a name is marked by number.
   */
  function favouritesWith(marked, id, name, same) {
    var key = nameKey(name);
    var numbers = (same || []).concat([id]);
    var names = marked.names.filter(function (kept) {
      return !key || nameKey(kept) !== key;
    });
    var shows = marked.shows.filter(function (kept) {
      return numbers.indexOf(kept) < 0;
    });
    if (names.length < marked.names.length || marked.shows.indexOf(id) >= 0) {
      return { names: names, shows: shows };
    }
    if (key) {
      return names.length < MOST_FAVOURITES
        ? { names: names.concat([name.replace(/\s+/g, " ").trim()]), shows: shows }
        : marked;
    }
    return shows.length < MOST_FAVOURITES ? { names: names, shows: shows.concat([id]) } : marked;
  }

  /**
   * A name as it is looked for: as it is compared, and without the marks
   * on its letters - who types "cafe" finds the "Café".
   */
  function searchKey(text) {
    var key = nameKey(text);
    return key.normalize ? key.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : key;
  }

  /**
   * The shows there is something of: of the shows of a programme (by
   * number) those that ``episodes`` belong to - one for every name, as a
   * listener reads it (nameKey).  Each says that name (``key``), how the
   * show is called (``name``: as most of the episodes write it), the
   * numbers of the shows called so - the one broadcast last first - and
   * how many of the episodes are theirs.
   * A show the station keeps out of this view (listingOf: "none") is not
   * among them, and its episodes are not counted - unless every show of
   * the name is such a one: then they are the row, and it says so
   * (``list``: "none").  Otherwise ``list`` says whether the row stands
   * in the list ("": one of its shows does) or is found by the search
   * only ("search").
   * In the order of the names, as ``language`` sorts them.  A show without
   * a name is none.
   */
  function showsNamed(shows, episodes, language) {
    var byKey = Object.create(null);
    var found = [];
    (episodes || []).forEach(function (episode) {
      var id = Number(episode && episode.show);
      var key = nameKey(shows && shows[id] && shows[id].name);
      if (!key) {
        return;
      }
      if (!byKey[key]) {
        byKey[key] = { key: key, last: {}, each: {}, count: 0 };
        found.push(byKey[key]);
      }
      var starts = Date.parse(episode.starts) || 0;
      var entry = byKey[key];
      entry.last[id] = Math.max(starts, entry.last[id] || 0);
      entry.each[id] = (entry.each[id] || 0) + 1;
      entry.count += 1;
    });
    var collator = null;
    try {
      collator = new Intl.Collator(language || undefined, { sensitivity: "base", numeric: true });
    } catch (error) {
      // a browser that cannot sort names: by their letters as they are compared
      collator = null;
    }
    return found
      .map(function (entry) {
        var every = Object.keys(entry.last).map(Number);
        var open = every.filter(function (id) {
          return listingOf(shows[id]) !== "none";
        });
        var listed = open.some(function (id) {
          return !listingOf(shows[id]);
        });
        var numbers = (open.length ? open : every).sort(function (a, b) {
          return entry.last[b] - entry.last[a] || a - b;
        });
        // written as most of its episodes are - of two ways as often, as the
        // show of the lower number is: the name does not change over a day
        var written = {};
        numbers.forEach(function (id) {
          var name = shows[id].name.replace(/\s+/g, " ").trim();
          written[name] = written[name] || { name: name, count: 0, first: id };
          written[name].count += entry.each[id];
          written[name].first = Math.min(written[name].first, id);
        });
        var named = Object.keys(written)
          .map(function (name) {
            return written[name];
          })
          .sort(function (a, b) {
            return b.count - a.count || a.first - b.first;
          })[0];
        return {
          key: entry.key,
          name: named.name,
          shows: numbers,
          count: numbers.reduce(function (sum, id) {
            return sum + entry.each[id];
          }, 0),
          list: !open.length ? "none" : listed ? "" : "search"
        };
      })
      .sort(function (a, b) {
        var order = collator ? collator.compare(a.name, b.name) : 0;
        return order || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0);
      });
  }

  /**
   * Of such shows those a listener looks for: every word that was typed
   * stands in the name.  Nothing typed: all that stand in the list.  A
   * show the station has for the search alone is found by a word, and
   * one it keeps out of the view by nothing.
   */
  function showsFound(named, typed) {
    var words = searchKey(typed).split(" ").filter(Boolean);
    return named.filter(function (show) {
      if (show.list === "none" || (show.list === "search" && !words.length)) {
        return false;
      }
      var name = searchKey(show.name);
      return words.every(function (word) {
        return name.indexOf(word) >= 0;
      });
    });
  }

  /**
   * Where the app of the station starts, from what the page says of it:
   * only what this program writes there, seen from the folder of the
   * player.  "" where the station offers no app.
   */
  function appStartOf(value) {
    var asked = String(value || "");
    return /^\.\/\?layout=[a-z]+$/.test(asked) ? asked : "";
  }

  /**
   * The public half of the key the station tells devices with, from what
   * the page says of it: only what this program writes there.  "" where
   * the station sends no messages.
   */
  function pushKeyOf(value) {
    var asked = String(value || "");
    return /^[A-Za-z0-9_-]{87}$/.test(asked) ? asked : "";
  }

  /** The bytes of a key as the page has it: base64 the way addresses write it. */
  function keyBytes(text) {
    var plain = String(text).replace(/-/g, "+").replace(/_/g, "/");
    var raw = window.atob(plain + "===".slice((plain.length + 3) % 4));
    var bytes = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i += 1) {
      bytes[i] = raw.charCodeAt(i);
    }
    return bytes;
  }

  /**
   * False where a browser says it asked for its address with another key
   * than ``bytes`` (``buffer`` is what it says).  A browser that does not
   * say is taken at its word.
   */
  function sameKey(buffer, bytes) {
    if (!buffer) {
      return true;
    }
    var has = new Uint8Array(buffer);
    if (has.length !== bytes.length) {
      return false;
    }
    for (var i = 0; i < has.length; i += 1) {
      if (has[i] !== bytes[i]) {
        return false;
      }
    }
    return true;
  }

  /**
   * What the service of the station is told of a device: the address the
   * browser gave it at its push service, its two keys, the names of the
   * marked shows, and the language of the page.  Nothing else.
   */
  function deviceText(told, names, language) {
    var said = told && typeof told.toJSON === "function" ? told.toJSON() : told || {};
    return JSON.stringify({
      endpoint: said.endpoint,
      keys: { p256dh: (said.keys || {}).p256dh, auth: (said.keys || {}).auth },
      names: names,
      lang: language
    });
  }

  /** ``promise``, or a refusal where it takes longer than ``ms``. */
  function within(promise, ms) {
    return new Promise(function (resolve, reject) {
      var timer = window.setTimeout(function () {
        reject(new Error("late"));
      }, ms);
      promise.then(
        function (value) {
          window.clearTimeout(timer);
          resolve(value);
        },
        function (error) {
          window.clearTimeout(timer);
          reject(error);
        }
      );
    });
  }

  /**
   * The address that leads from a page of another website to the app and
   * says there that the app is what its visitor came for.
   */
  function installLink(url) {
    var to = String(url);
    return to + (to.indexOf("?") < 0 ? "?" : "&") + INSTALL_WORD + "=1";
  }

  /** Whether the query of an address says its visitor came to install the app. */
  function wantsInstall(search) {
    return String(search || "")
      .replace(/^\?/, "")
      .split("&")
      .some(function (part) {
        return part === INSTALL_WORD + "=1";
      });
  }

  /** The query of an address without a word, the rest as it stood. */
  function withoutWord(search, word) {
    var kept = String(search || "")
      .replace(/^\?/, "")
      .split("&")
      .filter(function (part) {
        return part && part.split("=")[0] !== word;
      });
    return kept.length ? "?" + kept.join("&") : "";
  }

  function withoutInstall(search) {
    return withoutWord(search, INSTALL_WORD);
  }

  /**
   * Where the cards of the episodes lie, from what the programme says of
   * it: a folder next to the programme, by a plain name - or "".  A card
   * is a small page that says what a link leads to, for a messenger that
   * shows links as cards, and leads on to the player.
   */
  function cardsOf(value) {
    return typeof value === "string" && /^[a-z0-9]{1,20}\/$/.test(value) ? value : "";
  }

  /** The address of the card of an episode, seen from the programme, with a moment. */
  function cardLink(cards, id, t) {
    return cards + id + ".html#t=" + Math.max(0, Math.floor(t || 0));
  }

  /**
   * What the sleep timer is asked for, from what its list hands over: so
   * many minutes, "end" for the end of the episode, 0 for no timer - or
   * null for anything else.
   */
  function sleepOf(value) {
    if (value === "end") {
      return "end";
    }
    if (value === "0") {
      return 0;
    }
    var minutes = /^\d{1,3}$/.test(String(value)) ? Number(value) : 0;
    return SLEEP_MINUTES.indexOf(minutes) >= 0 ? minutes : null;
  }

  /** Whole minutes until a moment, counted up: never less than one. */
  function minutesLeft(untilMs, nowMs) {
    return Math.max(1, Math.ceil((untilMs - nowMs) / 60000));
  }

  /**
   * How a row is brought into sight: into the middle of the room there is
   * for it, or - a row higher than that room - with its beginning first.
   */
  function blockFor(height, room) {
    return height <= room ? "center" : "start";
  }

  /**
   * Whether a touch on the question to install is an answer.  The question
   * appears when the browser is ready for it, at no moment the listener
   * chose: a touch that was on its way to the page then is none.
   */
  function isAnswer(shownMs, nowMs) {
    return nowMs - shownMs >= OFFER_CALM_MS;
  }

  /**
   * Whether the page asks the browser for the next Back key of the phone.
   * Inside the app on an Android phone that key closes the app, and what
   * plays ends with it.  So the page takes it while something plays -
   * where it may ask for one, and one at a time.
   */
  function takesBack(inApp, device, playing, holds, may) {
    return !!inApp && device === "android" && !!playing && !holds && !!may;
  }

  /**
   * How an iPhone or iPad puts this page on its home screen.  No browser
   * there hands a page a question to ask with, and each has the entry in
   * another place - or not at all:
   *   "pad", "phone", "phone-end"  Safari, whose share button stands in its
   *              bar: at the top on an iPad, at the bottom on an iPhone -
   *              since Safari 26 behind three dots at the end of that bar
   *   "share"    another browser: in its share menu, wherever that is
   *   "none"     a browser without such an entry (Brave): the way leads
   *              through Safari
   * Brave says of itself what Safari says, so its own sign is handed in.
   */
  var NOT_SAFARI = /CriOS|EdgiOS|FxiOS|OPiOS|OPT\/|DuckDuckGo|GSA\/|YaBrowser|FBAN|FBAV|Instagram/;

  function iosWay(agent, tablet, brave) {
    var says = String(agent || "");
    if (brave || /\bBrave\b/.test(says)) {
      return "none";
    }
    var version = /\bVersion\/(\d+)/.exec(says);
    if (!version || !/\bSafari\//.test(says) || NOT_SAFARI.test(says)) {
      return "share";
    }
    if (tablet) {
      return "pad";
    }
    return Number(version[1]) >= 26 ? "phone-end" : "phone";
  }

  /**
   * For how many hours the player goes on by itself from one episode to the
   * next while the listener touches nothing, from what the page says of
   * it: only what this program writes there.  0: it stops at every end.
   */
  function playOnOf(value) {
    var asked = String(value === null || value === undefined ? "" : value);
    return /^([0-9]|1[0-9]|2[0-4])$/.test(asked) ? Number(asked) : PLAY_ON_HOURS;
  }

  /**
   * The episode that was broadcast next after ``current`` and has
   * something to play (``playable`` says so), or null: of those that began
   * later, the one that began first.
   */
  function nextEpisode(episodes, current, playable) {
    var from = Date.parse(current.starts);
    var next = null;
    var nextAt = 0;
    (episodes || []).forEach(function (episode) {
      var at = Date.parse(episode.starts);
      if (episode.id === current.id || !(at > from) || !playable(episode)) {
        return;
      }
      if (next === null || at < nextAt) {
        next = episode;
        nextAt = at;
      }
    });
    return next;
  }

  /**
   * Whether the time of an episode on air is over.  One that is not online
   * to its end is on air until then; after that the rest of it is on its
   * way.  An end that cannot be read is none that has passed.
   */
  function isOver(episode, nowMs) {
    var ends = Date.parse(episode && episode.ends);
    return isFinite(ends) && nowMs >= ends;
  }

  /**
   * The stretches of the episode a file holds, for drawing: pieces that
   * follow each other without a hole worth telling are one stretch.
   */
  function stretches(timeline) {
    var found = [];
    timeline.forEach(function (piece) {
      var last = found.length ? found[found.length - 1] : null;
      if (last && piece.t - last.to < GAP_WORTH_TELLING) {
        last.to = Math.max(last.to, piece.t + piece.len);
      } else {
        found.push({ from: piece.t, to: piece.t + piece.len });
      }
    });
    return found;
  }

  var core = {
    pickLanguage: pickLanguage,
    pickOne: pickOne,
    partOfDay: partOfDay,
    hoursAndMinutes: hoursAndMinutes,
    shiftDay: shiftDay,
    daysBetween: daysBetween,
    weekdayOf: weekdayOf,
    weekFrom: weekFrom,
    rowStart: rowStart,
    rowStartBack: rowStartBack,
    calendarWeeks: calendarWeeks,
    monthLabel: monthLabel,
    ticks: ticks,
    weekdayLabel: weekdayLabel,
    colourOf: colourOf,
    pictureOf: pictureOf,
    picturesOf: picturesOf,
    nameKey: nameKey,
    favouritesFrom: favouritesFrom,
    favouritesText: favouritesText,
    favouritesWith: favouritesWith,
    favouritesNamed: favouritesNamed,
    markedShows: markedShows,
    upcomingName: upcomingName,
    upcomingOf: upcomingOf,
    plannedOf: plannedOf,
    nextOf: nextOf,
    listingOf: listingOf,
    daysOf: daysOf,
    searchKey: searchKey,
    showsNamed: showsNamed,
    showsFound: showsFound,
    views: VIEWS,
    appStartOf: appStartOf,
    pushKeyOf: pushKeyOf,
    keyBytes: keyBytes,
    sameKey: sameKey,
    deviceText: deviceText,
    installLink: installLink,
    wantsInstall: wantsInstall,
    withoutInstall: withoutInstall,
    withoutWord: withoutWord,
    heardFrom: heardFrom,
    heardText: heardText,
    heardWith: heardWith,
    heardOf: heardOf,
    heardAt: heardAt,
    cardsOf: cardsOf,
    cardLink: cardLink,
    sleepOf: sleepOf,
    sleepMinutes: SLEEP_MINUTES,
    minutesLeft: minutesLeft,
    blockFor: blockFor,
    isAnswer: isAnswer,
    takesBack: takesBack,
    iosWay: iosWay,
    playOnOf: playOnOf,
    nextEpisode: nextEpisode,
    isOver: isOver,
    layouts: LAYOUTS,
    schemes: SCHEMES,
    byLink: byLink,
    parseHash: parseHash,
    formatHash: formatHash,
    fill: fill,
    pieceAt: pieceAt,
    posToT: posToT,
    tToPos: tToPos,
    audioSeconds: audioSeconds,
    gapBefore: gapBefore,
    stretches: stretches,
    makeClock: makeClock,
    hhmm: hhmm,
    hhmmss: hhmmss,
    fromTo: fromTo,
    dayLabel: dayLabel,
    languages: Object.keys(TEXT)
  };

  // -------------------------------------------------------------------------
  // the page
  // -------------------------------------------------------------------------

  var SVG = "http://www.w3.org/2000/svg";
  var ICONS = {
    play: "M7 4v16l13-8z",
    pause: "M6 4h4v16H6zM14 4h4v16h-4z",
    link:
      "M10.6 13.4a1 1 0 0 0 1.4 0l4.3-4.3a2.5 2.5 0 0 0-3.5-3.5l-1.5 1.5-1.4-1.4 1.5-1.5a4.5 " +
      "4.5 0 0 1 6.3 6.3l-4.3 4.3a3 3 0 0 1-4.2 0zM13.4 10.6a1 1 0 0 0-1.4 0l-4.3 4.3a2.5 2.5 0 " +
      "0 0 3.5 3.5l1.5-1.5 1.4 1.4-1.5 1.5a4.5 4.5 0 0 1-6.3-6.3l4.3-4.3a3 3 0 0 1 4.2 0z",
    window: "M5 5h6v2H7v10h10v-4h2v6H5zM13 5h6v6h-2V8.4l-5.3 5.3-1.4-1.4L15.6 7H13z",
    // an area where the show is a favourite, a line where it is not
    star: "M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z",
    // the app: a phone, and an arrow that goes onto it - lines, too
    phone:
      "M8.5 2.75h7a1.75 1.75 0 0 1 1.75 1.75v15a1.75 1.75 0 0 1-1.75 1.75h-7a1.75 1.75 0 0 " +
      "1-1.75-1.75v-15A1.75 1.75 0 0 1 8.5 2.75zM12 7.25v7M9.25 11.75L12 14.5l2.75-2.75",
    // messages: a bell - a line where they are off, an area where they are on
    bell: "M6.25 16.5V11a5.75 5.75 0 0 1 11.5 0v5.5l1.5 2H4.75zM10 21a2.2 2.2 0 0 0 4 0",
    // handing a link on: three points, and what joins them
    share:
      "M14.75 5.5a2.75 2.75 0 1 1 5.5 0a2.75 2.75 0 1 1-5.5 0zM3.75 12a2.75 2.75 0 1 1 5.5 " +
      "0a2.75 2.75 0 1 1-5.5 0zM14.75 18.5a2.75 2.75 0 1 1 5.5 0a2.75 2.75 0 1 1-5.5 " +
      "0zM6.09 11.31l11-6.5.82 1.38-11 6.5zM6.91 11.31l11 6.5-.82 1.38-11-6.5z",
    // the sleep timer: a moon
    moon: "M20.2 14.6A8.5 8.5 0 0 1 9.4 3.8a8.5 8.5 0 1 0 10.8 10.8z",
    // looking for a show: a glass, drawn as a line
    search: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.3 15.3L20 20",
    // drawn as lines, not as areas
    left: "M15 5l-7 7 7 7",
    right: "M9 5l7 7-7 7",
    leftmost: "M12 5l-7 7 7 7M19 5l-7 7 7 7",
    rightmost: "M5 5l7 7-7 7M12 5l7 7-7 7",
    down: "M6 9l6 6 6-6",
    // what a browser of an iPhone draws: its share button, the entry that
    // puts a page on the home screen, the three dots of a menu - lines
    share_out:
      "M12 3.25v11.5M8 7.25l4-4 4 4M8.5 10.25H7A1.75 1.75 0 0 0 5.25 12v7A1.75 1.75 0 0 0 " +
      "7 20.75h10A1.75 1.75 0 0 0 18.75 19v-7A1.75 1.75 0 0 0 17 10.25h-1.5",
    home_add:
      "M7.5 4.25h9a3.25 3.25 0 0 1 3.25 3.25v9a3.25 3.25 0 0 1-3.25 3.25h-9a3.25 3.25 0 0 " +
      "1-3.25-3.25v-9A3.25 3.25 0 0 1 7.5 4.25zM12 8.5v7M8.5 12h7",
    dots:
      "M5.5 11.4a0.6 0.6 0 1 0 0 1.2a0.6 0.6 0 0 0 0-1.2zM12 11.4a0.6 0.6 0 1 0 0 1.2a0.6 " +
      "0.6 0 0 0 0-1.2zM18.5 11.4a0.6 0.6 0 1 0 0 1.2a0.6 0.6 0 0 0 0-1.2z",
    // an arrow to where the bar of the browser is
    arrow_up: "M12 20V4.5M5.75 10.75L12 4.5l6.25 6.25",
    arrow_down: "M12 4v15.5M5.75 13.25L12 19.5l6.25-6.25"
  };

  // the signs in a sentence about the way of an iPhone onto its home screen,
  // and where the arrow of that way points: up to the bar of Safari on an
  // iPad, down to it on an iPhone - there at its end since Safari 26
  var WAY_SIGNS = { share: "share_out", add: "home_add", dots: "dots" };
  var WAY_POINTS = { pad: "up", phone: "down", "phone-end": "down-end" };

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }

  function icon(name) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var path = document.createElementNS(SVG, "path");
    path.setAttribute("d", ICONS[name]);
    svg.appendChild(path);
    return svg;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  /** how many players this page has got: a page of a website may hold several */
  var players = 0;

  function start(root) {
    players += 1;
    // a link starts one player, not a choir: the first one of the page
    var leads = players === 1;
    var programmeUrl = new URL(
      root.getAttribute("data-programme") || "programme.json",
      document.baseURI
    ).href;
    // As a part of a page of another website (embed.js), not as a page of
    // its own: what that page was asked for in its address is not meant
    // for the player, and the element says what the page wants of it.
    var inPage = root.hasAttribute("data-in-page");
    var query = new URLSearchParams(inPage ? "" : window.location.search);
    var wanted = [inPage ? root.getAttribute("data-lang") : query.get("lang")].concat(
      navigator.languages || [navigator.language]
    );
    var chosen = pickLanguage(wanted, core.languages);
    var embedded = false;
    try {
      embedded = window.self !== window.top;
    } catch (error) {
      embedded = true;
    }

    // The station offers its player as an app: this is where the app
    // starts.  On the page of the player itself - not as a part of another
    // page - it can be installed from here, and there the favourites live.
    var appStart = appStartOf(root.getAttribute("data-app"));
    var appUrl = appStart ? new URL(appStart, programmeUrl).href : "";
    var alone = !inPage && !embedded;
    // the Back key of a phone comes to a page as a request to close something
    var canStay = alone && typeof window.CloseWatcher === "function";
    // Somebody who took the way to the app on a page of another website
    // came to install it: the address says so.  It loses that word at
    // once - loaded again, or kept as a bookmark, the page does not ask
    // anew.
    var came = !inPage && wantsInstall(window.location.search);
    if (came) {
      try {
        window.history.replaceState(
          null,
          "",
          window.location.pathname + withoutInstall(window.location.search) + window.location.hash
        );
      } catch (error) {
        // a page that may not change its address offers the app all the same
      }
    }
    // One show alone: a page of another website asks for it by its name
    // on the element, and the player there is the one of that show.  The
    // page of the player itself takes a name from its address - a link to
    // a show - and opens that show among the others; the address loses
    // the word at once, like the one above.
    var only = inPage ? nameKey(root.getAttribute("data-show")) : "";
    var linkedShow = inPage ? "" : nameKey(query.get("show"));
    if (linkedShow) {
      try {
        window.history.replaceState(
          null,
          "",
          window.location.pathname +
            withoutWord(window.location.search, "show") +
            window.location.hash
        );
      } catch (error) {
        // a page that may not change its address opens the show all the same
      }
    }
    // Favourites: the shows a listener has marked, kept by the browser on
    // this device and sent nowhere.  A part of another website keeps
    // nothing in the browser of the visitors of that website.
    var kept = null;
    var keptAs = "rastarewind:" + new URL(".", programmeUrl).pathname + ":favourites";
    // ... and, kept in the same way, where the listener stopped in the
    // episodes that are online: to go on there another time
    var heardAs = "rastarewind:" + new URL(".", programmeUrl).pathname + ":heard";
    if (alone && appUrl) {
      try {
        kept = window.localStorage;
        kept.getItem(keptAs);
      } catch (error) {
        // a browser that keeps nothing for this page: no favourites there
        kept = null;
      }
    }
    // Messages: where the station sends them, a listener can have this
    // device told when a new episode of a marked show is online.  Only on
    // the page of the player, where the favourites are - and nothing of it
    // happens before the listener asks for it.
    var folder = new URL(".", programmeUrl).href;
    var pushKey = kept ? pushKeyOf(root.getAttribute("data-push")) : "";
    var canTell =
      "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
    // how this device puts a page on its home screen, where the browser
    // does not say so itself: by its share button, or by its menu
    var agent = String(navigator.userAgent || "");
    var handheld = /iPad|iPhone|iPod/.test(agent)
      ? "ios"
      : navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1
        ? "ios"
        : /Android/.test(agent)
          ? "android"
          : "";
    // an iPad says of itself that it is a Mac - one whose screen is touched
    var tablet =
      /iPad/.test(agent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    // the way of its browser onto the home screen; Brave shows one sign of its own
    var homeWay = handheld === "ios" ? iosWay(agent, tablet, !!navigator.brave) : "";

    // Layout and colours: the address first (a page that embeds the player
    // asks there), then the element (the configuration of the station).
    var layout = pickOne(
      [query.get("layout"), root.getAttribute("data-layout")],
      LAYOUTS,
      LAYOUTS[0]
    );
    var scheme = pickOne(
      [query.get("scheme"), root.getAttribute("data-scheme")],
      SCHEMES,
      SCHEMES[0]
    );
    // At the end of an episode the player goes on with the one broadcast
    // next - as long as the listener has touched it not too long ago: a
    // page nobody listens to any more shall not play for days.
    var playOnMs = playOnOf(root.getAttribute("data-play-on")) * 3600000;
    var darkDevice = null;
    if (scheme === "auto" && typeof window.matchMedia === "function") {
      darkDevice = window.matchMedia("(prefers-color-scheme: dark)");
    }
    // The bars of a phone around the app wear a colour the page names.
    // Where the page says they go with it, they wear what stands at its
    // upper edge - the stage, or the ground of the page - in the colours
    // the page wears.  Found once the parts are there (below).
    var bars = null;
    function wearBars() {
      if (!bars) {
        return;
      }
      var colour = window.getComputedStyle(stage ? player : root).backgroundColor;
      // a ground that is seen through says nothing: the bars keep what they wear
      if (colour && colour !== "transparent" && !/^rgba\([^)]*,\s*0(\.0+)?\)$/.test(colour)) {
        bars.setAttribute("content", colour);
      }
    }
    function wearScheme() {
      var worn = scheme;
      if (scheme === "auto") {
        worn = darkDevice && darkDevice.matches ? "dark" : "light";
      }
      root.setAttribute("data-scheme", worn);
      wearBars();
    }
    root.setAttribute("data-layout", layout);
    wearScheme();
    if (darkDevice) {
      if (typeof darkDevice.addEventListener === "function") {
        darkDevice.addEventListener("change", wearScheme);
      } else if (typeof darkDevice.addListener === "function") {
        darkDevice.addListener(wearScheme);
      }
    }

    var audio = new Audio();
    audio.preload = "none";

    var state = {
      language: chosen || "en",
      text: TEXT[chosen || "en"],
      programme: null,
      clock: makeClock(""),
      byId: {},
      days: [],
      day: null,
      /** id of the chosen episode, its entry and the source that is loaded */
      currentId: null,
      source: null,
      /** a position to go to as soon as the file is known to the browser */
      seekTo: null,
      wantPlay: false,
      dragging: false,
      /** the file has played to its end */
      atEnd: false,
      /** ... and more of the episode is still to come */
      awaiting: false,
      /** when the listener last did something to the player */
      touched: Date.now(),
      /** the Back key of the phone, held while something plays; null: not held */
      stays: null,
      /** a Back key was taken, and the page was not touched since */
      backTaken: false,
      // the note about that key, once it was needed, and the end of its time
      stayNote: null,
      stayTimer: 0,
      /** at an end, with an episode to go on with: asked whether somebody is there */
      held: false,
      recovering: false,
      retries: 0,
      lastPos: 0,
      lastPiece: -1,
      lastRefresh: 0,
      loaded: false,
      failed: false,
      /** a word about the chosen episode while there is nothing to play */
      notice: "",
      /** what the lists were drawn from; drawn again only when it changes */
      drawn: "",
      /** ... and what the buttons of the days were made from */
      madeDays: "",
      /** schedule: the sheet of the days is open, and what it was made from */
      sheetOpen: false,
      madeSheet: "",
      passing: 0,
      /** since when nothing plays although it should, and how often looked */
      stuckSince: 0,
      stuckRounds: 0,
      /** the file that was loaded afresh because it would not play: once is enough */
      afresh: null,
      /** stage: the pictures beside what plays were chosen from, and those still to be tried */
      art: "",
      artLeft: [],
      /**
       * what the list shows: the episodes of a day ("days"), the shows
       * there is something of ("shows"), what the listener has marked
       * ("favourites"), or what is planned for the days ahead
       * ("programme") - and what the row of these views was drawn from
       */
      view: only ? "shows" : VIEWS[0],
      madeNav: "",
      /**
       * of the shows: the one that is opened, by its name as it is compared
       * ("": the list of them all), what was typed to find one, where the
       * page stood when one was opened, and what was said of the opened one
       */
      show: only,
      query: "",
      showsAt: null,
      madeShow: "",
      /** one show: the date it is on air next, as the list was drawn with it */
      drawnNext: "",
      /** when the question about the messages was put above the page (0: it is not there) */
      askedAt: 0,
      /** ... and it was answered with yes: the sheet waits for what comes of it */
      asking: false,
      /** what the listener has marked */
      favourites: favouritesFrom(kept ? kept.getItem(keptAs) : null),
      /**
       * what the listener has heard: the place in every episode that is
       * online, and the one listened to last - whether the place in what
       * plays has moved since it was kept, and when it was kept (ms)
       */
      heard: heardFrom(kept ? kept.getItem(heardAs) : null),
      heardMoved: false,
      heardKept: 0,
      /**
       * the sleep timer: when it stops what plays (ms, 0: not by the
       * clock), whether it stops at the end of the episode - and what its
       * button and the choices of its list were made from
       */
      sleepAt: 0,
      sleepEnd: false,
      madeSleep: "",
      shapedSleep: "",
      /** the shows of the programme that carry a mark, by number */
      carrying: [],
      /** of the favourites: what is online ("online"), or when they are on air next */
      tab: "online",
      /** what is planned for the days ahead, when it was asked for, whether that failed */
      upcoming: null,
      upcomingAsked: 0,
      upcomingFailed: false,
      /** of what is planned: the days it reaches, the newest first, and the chosen one */
      aheadDays: [],
      aheadDay: null,
      /** what the list of the dates was drawn from, and the two buttons above it */
      drawnAhead: "",
      madeTabs: "",
      /**
       * messages of the station: what the browser gave this device to be
       * told at (null: it is not told), whether the browser has said so
       * yet, whether that is being changed, a word about what came of a
       * touch and the clock that takes it away again, and what the switch
       * was drawn from
       */
      told: null,
      tellLooked: !canTell,
      tellBusy: false,
      tellSays: "",
      tellSaid: 0,
      tellTimer: 0,
      madeTell: "",
      /**
       * of the episodes that are not online to their end: those whose time
       * on air is over, as the list says it - and when the next one ends
       * (ms, 0: none is on air), for what is said of it is another word then
       */
      over: "",
      turnsAt: 0,
      /** what the browser handed over to ask whether the page shall be installed */
      installer: null,
      /** how to install the page where the browser does not ask */
      hint: "",
      /** the browser said the page was installed, while it was open */
      installedNow: false,
      /** the listener came to install the app - and is asked whether to */
      came: came && alone && !!appUrl,
      /** on a phone or a tablet everybody is asked, once in an opening of the page */
      invite: alone && !!appUrl && !!handheld,
      /** the page asks whether to install; since when the question stands (ms, 0: not) */
      offer: false,
      offeredAt: 0,
      /** an iPhone: the way drawn in that question; the address, where none could be copied */
      wayDrawn: "",
      address: ""
    };

    // ---- skeleton ----------------------------------------------------------

    // The parts are the same in every layout; a layout puts them in its
    // order.  The order on the page is the order a keyboard walks.
    var schedule = layout === "schedule";
    var stage = layout === "stage";
    clear(root);
    var inner = element("div", "rr-inner");
    var days = element("nav", schedule ? "rr-step" : stage ? "rr-week" : "rr-days");
    // schedule: one day at a time
    var older = element("button", "rr-arrow");
    older.appendChild(icon("left"));
    var newer = element("button", "rr-arrow");
    newer.appendChild(icon("right"));
    // ... and a week at a time, once there are more days than a row holds.
    // The list begins with the newest day: there the way back leads right.
    var weekOlder = element("button", "rr-arrow rr-far");
    weekOlder.appendChild(icon(schedule ? "leftmost" : stage ? "left" : "right"));
    var weekNewer = element("button", "rr-arrow rr-far");
    weekNewer.appendChild(icon(schedule ? "rightmost" : stage ? "right" : "left"));
    var date = element("div", "rr-date");
    date.setAttribute("aria-live", "polite");
    var rel = element("span", "rr-rel");
    var dayname = element("span", "rr-dayname");
    // schedule, with more days than a row holds: the day is a button that
    // opens the sheet of the days; where the player is narrow it says the
    // day in short
    var pick = element("button", "rr-pick");
    var named = element("span", "rr-named");
    var dayshort = element("span", "rr-dayshort");
    var caret = element("span", "rr-caret");
    caret.appendChild(icon("down"));
    var sheet = element("div", "rr-cal");
    sheet.id = "rr-cal-" + players;
    sheet.setAttribute("role", "group");
    sheet.hidden = true;
    var dots = element("div", "rr-dots");
    dots.setAttribute("aria-hidden", "true");
    // list and stage: the buttons of the days stand in a row of their own
    var strip = element("div", "rr-strip");
    if (schedule) {
      named.appendChild(dayname);
      named.appendChild(dayshort);
      named.appendChild(caret);
      pick.setAttribute("aria-controls", sheet.id);
      pick.setAttribute("aria-expanded", "false");
      date.appendChild(rel);
      date.appendChild(named);
      days.appendChild(weekOlder);
      days.appendChild(older);
      days.appendChild(date);
      days.appendChild(newer);
      days.appendChild(weekNewer);
      days.appendChild(dots);
      days.appendChild(sheet);
    } else {
      days.appendChild(stage ? weekOlder : weekNewer);
      days.appendChild(strip);
      days.appendChild(stage ? weekNewer : weekOlder);
      if (stage) {
        // a tile says the day of the week and of the month; this line, the rest
        date.appendChild(dayname);
      }
    }
    // The app.  On the page of the player: the way to put the page on a
    // home screen.  As a part of another page: a link to that page, nothing
    // more.  The stage is always there and has it among its buttons, before
    // the one for the link; the other layouts have no player until an
    // episode is chosen, so there it stands in a row of its own.
    var appBar = element("div", "rr-app");
    var install = element("button", stage ? "rr-button rr-get rr-install" : "rr-chip rr-install");
    install.type = "button";
    install.hidden = true;
    var open = element("a", stage ? "rr-button rr-get rr-open" : "rr-open");
    open.target = "_blank";
    open.rel = "noopener";
    if (stage) {
      // a sign says it there, and the one button that is to be seen
      install.appendChild(icon("phone"));
      open.appendChild(icon("phone"));
    }
    var hint = element("p", "rr-hint");
    hint.setAttribute("role", "status");
    hint.hidden = true;
    // As a part of another page the stage has a sign for the app among
    // its buttons, and a sign says little: a line below says what for.
    var more = element("p", "rr-more");
    var moreLink = element("a");
    moreLink.target = "_blank";
    moreLink.rel = "noopener";
    more.appendChild(moreLink);
    // The ways through what there is: the episodes of a day, the shows by
    // their names, what the listener has marked - where the browser keeps
    // that - and what is planned for the days ahead, where the station
    // tells it.  One row of buttons, above whatever they lead to.
    var nav = element("div", "rr-nav");
    nav.setAttribute("role", "group");
    nav.hidden = true;
    var views = {};
    VIEWS.forEach(function (name) {
      views[name] = element("button", "rr-view");
      views[name].type = "button";
      nav.appendChild(views[name]);
    });
    views.favourites.hidden = !kept;
    // The shows: a field to find one by its name - and, once one is opened,
    // the way back to them all, what the show is, and its star.
    var find = element("label", "rr-find");
    find.hidden = true;
    find.appendChild(icon("search"));
    var search = element("input", "rr-search");
    search.type = "search";
    search.autocomplete = "off";
    search.spellcheck = false;
    search.setAttribute("enterkeyhint", "search");
    find.appendChild(search);
    var showHead = element("div", "rr-showhead");
    showHead.hidden = true;
    var allShows = element("button", "rr-chip rr-back");
    allShows.type = "button";
    allShows.appendChild(icon("left"));
    var allShowsLabel = element("span");
    allShows.appendChild(allShowsLabel);
    var showCard = element("div", "rr-showcard");
    var showPic = element("img", "rr-thumb");
    showPic.alt = "";
    showPic.decoding = "async";
    showPic.hidden = true;
    /** the pictures that may stand for the opened show: those still to be tried */
    var showPics = [];
    showPic.addEventListener("error", function () {
      showPics = showPics.slice(1);
      if (showPics.length) {
        wear(showPic, showPics[0]);
      } else {
        showPic.hidden = true;
      }
    });
    var showText = element("div", "rr-showtext");
    var showName = element("div", "rr-showname");
    showName.setAttribute("role", "heading");
    showName.setAttribute("aria-level", "2");
    var showLine = element("p", "rr-showline");
    var showStar = element("button", "rr-chip rr-fav");
    showStar.type = "button";
    showStar.appendChild(icon("star"));
    var showStarLabel = element("span");
    showStar.appendChild(showStarLabel);
    showStar.hidden = !kept;
    var showAbout = element("p", "rr-showabout");
    showText.appendChild(showName);
    showText.appendChild(showLine);
    [showPic, showText, showStar].forEach(function (part) {
      showCard.appendChild(part);
    });
    [allShows, showCard, showAbout].forEach(function (part) {
      showHead.appendChild(part);
    });
    // The favourites, twice: what is online of them, and when they are on
    // air next - where the station tells what it has planned.
    var tabs = element("div", "rr-tabs");
    tabs.setAttribute("role", "group");
    tabs.hidden = true;
    var tabOnline = element("button", "rr-tab");
    tabOnline.type = "button";
    var tabAhead = element("button", "rr-tab");
    tabAhead.type = "button";
    tabs.appendChild(tabOnline);
    tabs.appendChild(tabAhead);
    // The favourites can tell: a switch for the messages of the station,
    // and a line that says what it does.
    var tellBar = element("div", "rr-tell");
    tellBar.hidden = true;
    var bell = element("button", "rr-chip rr-bell");
    bell.type = "button";
    bell.appendChild(icon("bell"));
    var bellLabel = element("span");
    bell.appendChild(bellLabel);
    var tellLine = element("p", "rr-tell-says");
    tellLine.setAttribute("role", "status");
    tellBar.appendChild(bell);
    tellBar.appendChild(tellLine);
    // The stage has the switch among its buttons, too: a sign alone, and
    // there only for as long as this device is not told.
    var ring = element("button", "rr-button rr-ring");
    ring.type = "button";
    ring.appendChild(icon("bell"));
    ring.hidden = true;
    // Who can have the player as an app is asked by the page, in a sheet
    // above it: one touch before the browser asks itself.
    var offer = element("dialog", "rr-offer");
    var offerBox = element("div", "rr-offer-box");
    var offerHead = element("div", "rr-offer-head");
    var offerSign = element("img", "rr-offer-sign");
    offerSign.alt = "";
    offerSign.hidden = true;
    var offerText = element("p", "rr-offer-ask");
    var offerWay = element("p", "rr-offer-way");
    var offerButtons = element("div", "rr-offer-buttons");
    var offerNo = element("button", "rr-chip rr-no");
    offerNo.type = "button";
    var offerYes = element("button", "rr-chip rr-yes");
    offerYes.type = "button";
    offerHead.appendChild(offerSign);
    offerHead.appendChild(offerText);
    // an iPhone or iPad: the way of its browser, step by step, what to do where
    // the entry is missing, an arrow to the bar of Safari - and, for a browser
    // that cannot do it, a button that copies the address for Safari
    var offerSteps = element("ol", "rr-offer-steps");
    offerSteps.setAttribute("role", "list");
    offerSteps.hidden = true;
    var offerElse = element("p", "rr-offer-else");
    offerElse.hidden = true;
    var offerPoint = element("span", "rr-offer-point");
    offerPoint.setAttribute("aria-hidden", "true");
    offerPoint.hidden = true;
    var offerCopy = element("button", "rr-chip rr-yes");
    offerCopy.type = "button";
    offerCopy.hidden = true;
    offerButtons.appendChild(offerNo);
    offerButtons.appendChild(offerCopy);
    offerButtons.appendChild(offerYes);
    var offerParts = [offerHead, offerWay, offerSteps, offerElse, offerButtons, offerPoint];
    offerParts.forEach(function (part) {
      offerBox.appendChild(part);
    });
    offer.appendChild(offerBox);
    // Who marks a show is asked whether this device shall be told of its
    // new episodes: a sheet like the one above, with the name of the show.
    var ask = element("dialog", "rr-offer rr-ask");
    var askBox = element("div", "rr-offer-box");
    var askHead = element("div", "rr-offer-head");
    var askSign = element("span", "rr-ask-sign");
    askSign.setAttribute("aria-hidden", "true");
    askSign.appendChild(icon("bell"));
    var askText = element("p", "rr-offer-ask");
    var askWay = element("p", "rr-offer-way");
    var askButtons = element("div", "rr-offer-buttons");
    var askNo = element("button", "rr-chip rr-no");
    askNo.type = "button";
    var askYes = element("button", "rr-chip rr-yes");
    askYes.type = "button";
    askHead.appendChild(askSign);
    askHead.appendChild(askText);
    askButtons.appendChild(askNo);
    askButtons.appendChild(askYes);
    [askHead, askWay, askButtons].forEach(function (part) {
      askBox.appendChild(part);
    });
    ask.appendChild(askBox);
    // the symbol of the app, as the page names it for a home screen
    var symbol = alone && appUrl ? document.querySelector('link[rel="apple-touch-icon"]') : null;
    var ofApp = [];
    if (alone) {
      ofApp = stage ? [ring, install] : [install];
    } else if (appUrl) {
      // there the app is offered at once: that is what the link is for
      open.href = installLink(appUrl);
      moreLink.href = open.href;
      ofApp = [open];
    }
    if (!stage) {
      ofApp.forEach(function (part) {
        appBar.appendChild(part);
      });
    }
    var list = element("ol", "rr-list");
    var message = element("div", "rr-message");
    var player = element("section", "rr-player");
    // the stage is always there; the bars of the other layouts come with an episode
    player.hidden = !stage;
    var now = element("p", "rr-now");
    var kicker = element("span", "rr-kicker");
    var title = element("span", "rr-title");
    var sub = element("span", "rr-sub");
    // stage: the picture of the show, or that of the station where it has
    // none and while no episode is chosen
    var art = element("img", "rr-art");
    art.alt = "";
    art.decoding = "async";
    art.hidden = true;
    art.addEventListener("error", function () {
      // the next one stands in; with none left the place stays empty
      state.artLeft = state.artLeft.slice(1);
      if (state.artLeft.length) {
        wear(art, state.artLeft[0]);
      } else {
        art.hidden = true;
      }
    });
    var times = element("span", "rr-times");
    var seek = element("div", "rr-seek");
    var clock = element("span", stage ? "rr-clock rr-bubble" : "rr-clock", "-:--:--");
    var marks = element("div", "rr-ticks");
    marks.setAttribute("aria-hidden", "true");
    var track = element("div", "rr-track");
    var rail = element("div", "rr-rail");
    var have = element("div");
    var played = element("div", "rr-played");
    var range = element("input", "rr-range");
    range.type = "range";
    range.min = "0";
    range.max = "1";
    range.step = "5";
    range.value = "0";
    var end = element("span", "rr-end", "-:--");
    track.appendChild(rail);
    track.appendChild(have);
    track.appendChild(played);
    track.appendChild(range);
    if (schedule) {
      // the line alone; the clock stands below the title
      seek.appendChild(track);
      times.appendChild(clock);
      times.appendChild(document.createTextNode(" · "));
      times.appendChild(end);
      now.appendChild(title);
      now.appendChild(times);
    } else if (stage) {
      // the clock rides below the slider, on the row of the times to go by
      track.appendChild(clock);
      seek.appendChild(track);
      seek.appendChild(marks);
      // name and line about it share a box of one height, whatever plays
      var what = element("span", "rr-what");
      what.appendChild(title);
      what.appendChild(sub);
      now.appendChild(kicker);
      now.appendChild(what);
    } else {
      seek.appendChild(clock);
      seek.appendChild(track);
      seek.appendChild(end);
    }

    var controls = element("div", "rr-controls");
    var back = element("button", "rr-button", "−" + BACK_SECONDS + " s");
    var play = element("button", "rr-button rr-play");
    var forward = element("button", "rr-button", "+" + FORWARD_SECONDS + " s");
    var volume = element("input", "rr-volume");
    volume.type = "range";
    volume.min = "0";
    volume.max = "100";
    volume.value = "100";
    // a phone or a tablet has a menu that hands a link to another app
    var shares = !!handheld && typeof navigator.share === "function";
    var copy = element("button", "rr-button");
    copy.appendChild(icon(shares ? "share" : "link"));
    // The sleep timer: a sign, the minutes that are left - and, over all
    // of it and not to be seen, the list the device has for a choice.
    // The minutes stand first for the style sheet, which shows them after
    // the sign, or in its place where the row is narrow.
    var sleep = element("span", "rr-button rr-sleep");
    var sleepLeft = element("span", "rr-sleep-left");
    sleepLeft.setAttribute("aria-hidden", "true");
    sleep.appendChild(sleepLeft);
    sleep.appendChild(icon("moon"));
    var sleepPick = element("select", "rr-sleep-pick");
    sleep.appendChild(sleepPick);
    var own = element("button", "rr-button");
    own.appendChild(icon("window"));
    own.hidden = !embedded;
    [older, newer, weekOlder, weekNewer, pick, back, play, forward, copy, own].forEach(
      function (button) {
        button.type = "button";
      }
    );
    var spacer = element("span", "rr-spacer");
    var status = element("p", "rr-status");
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    // stage: the play button stands large next to what plays
    var top = element("div", "rr-top");
    // list and stage: the word to the listener stands among the buttons,
    // where there is room - no line of the player is kept free for it
    var row = [back, play, forward, status, spacer, volume, sleep, copy, own];
    var parts = [now, seek, controls];
    if (schedule) {
      row = [play, now, back, forward, volume, spacer, sleep, copy, own];
      parts = [seek, controls, status];
    } else if (stage) {
      top.appendChild(play);
      top.appendChild(now);
      top.appendChild(art);
      row = [back, forward, status, spacer, volume].concat(
        appUrl ? ofApp : [],
        [sleep, copy, own]
      );
      parts = [top, seek, controls];
    }
    row.forEach(function (part) {
      controls.appendChild(part);
    });
    parts.forEach(function (part) {
      player.appendChild(part);
    });
    var order = stage ? [player, days, date, message, list] : [days, message, list, player];
    // above the days: the row of the views, and what belongs to one of them
    var above = [nav, find, showHead];
    if (appUrl && alone) {
      // ... the two views of the favourites and their switch among it.  The
      // stage has the buttons of the app itself; how to install is said
      // below it, so the stage stays as high as it is.
      above = (stage ? [hint] : [appBar, hint]).concat([nav, tabs, tellBar, find, showHead]);
    } else if (appUrl && !stage) {
      order.splice(order.indexOf(list) + 1, 0, appBar);
    } else if (appUrl) {
      above = [more].concat(above);
    }
    above.forEach(function (part) {
      order.splice(order.indexOf(days), 0, part);
    });
    order.forEach(function (part) {
      inner.appendChild(part);
    });
    root.appendChild(inner);
    if (appUrl && alone) {
      root.appendChild(offer);
    }
    if (pushKey) {
      root.appendChild(ask);
    }
    if (!inPage) {
      // the page of the player itself: a page of another website has its own bars
      bars = document.querySelector('meta[name="theme-color"][data-follow]');
      wearBars();
    }

    // ---- small helpers -----------------------------------------------------

    /** A word below the player; a passing one goes again after a while. */
    function setStatus(text, passing) {
      window.clearTimeout(state.passing);
      status.textContent = text || "";
      if (text && passing) {
        state.passing = window.setTimeout(function () {
          if (status.textContent === text) {
            status.textContent = "";
          }
        }, PASSING_MS);
      }
    }

    function current() {
      return state.currentId === null ? null : state.byId[state.currentId] || null;
    }

    /** The first source of an episode this browser can play, or null. */
    function playable(episode) {
      var sources = (episode && episode.sources) || [];
      for (var i = 0; i < sources.length; i += 1) {
        if (audio.canPlayType(sources[i].type) !== "") {
          return sources[i];
        }
      }
      return null;
    }

    function startsMs(episode) {
      return Date.parse(episode.starts);
    }

    /** Seconds the episode is long by the schedule. */
    function spanOf(episode) {
      return Math.max(1, (Date.parse(episode.ends) - startsMs(episode)) / 1000);
    }

    /** Seconds of the episode the source holds, counted from its start. */
    function coveredOf(episode, source) {
      return Math.max(0, (Date.parse(source.covered) - startsMs(episode)) / 1000);
    }

    function isWhole(episode, source) {
      return coveredOf(episode, source) >= spanOf(episode) - 1;
    }

    /**
     * The episodes that are not online to their end: which of them are over
     * on air, and when the next one is (ms; 0: none of them is on air).
     */
    function unfinished(moment) {
      var over = [];
      var next = 0;
      ((state.programme && state.programme.episodes) || []).forEach(function (episode) {
        var source = state.byId[episode.id] ? playable(episode) : null;
        if (!source || isWhole(episode, source)) {
          return;
        }
        var ends = Date.parse(episode.ends);
        if (isOver(episode, moment)) {
          over.push(episode.id);
        } else if (isFinite(ends) && (!next || ends < next)) {
          next = ends;
        }
      });
      return { over: JSON.stringify(over), next: next };
    }

    /**
     * The time on air of such an episode is over: the list says the other
     * word of it - and so does the player, where a listener waits at the
     * end of what is there.
     */
    function turn() {
      var moment = Date.now();
      if (!state.turnsAt || moment < state.turnsAt) {
        return;
      }
      var short = unfinished(moment);
      state.turnsAt = short.next;
      if (short.over !== state.over) {
        state.over = short.over;
        renderList();
      }
      var episode = current();
      var waits = state.awaiting && status.textContent === state.text.more_later;
      if (waits && episode && isOver(episode, moment)) {
        setStatus(state.text.rest_later);
      }
    }

    function clockAt(episode, t) {
      return state.clock(startsMs(episode) + t * 1000, episode.offset);
    }

    function position() {
      return state.seekTo !== null ? state.seekTo : audio.currentTime || 0;
    }

    function momentNow() {
      return state.source ? posToT(state.source.timeline, position()) : 0;
    }

    function duration(seconds) {
      if (seconds < 120) {
        return fill(state.text.seconds, { n: Math.round(seconds) });
      }
      return fill(state.text.minutes, { n: Math.round(seconds / 60) });
    }

    function labelOfDay(day, full) {
      var parts = String(day).split("-");
      return dayLabel(+parts[0], +parts[1], +parts[2], state.language, full);
    }

    /** The calendar day at the station at this moment. */
    function today() {
      var parts = state.clock(Date.now());
      return parts.year + "-" + pad(parts.month) + "-" + pad(parts.day);
    }

    /** How long an episode is by the schedule: "45 min", "2 h", "1 h 30 min". */
    function spanLabel(episode) {
      var parts = hoursAndMinutes(spanOf(episode));
      if (!parts.h) {
        return fill(state.text.span_minutes, parts);
      }
      return fill(parts.m ? state.text.span_both : state.text.span_hours, parts);
    }

    function rangeOf(episode) {
      return fromTo(clockAt(episode, 0), clockAt(episode, spanOf(episode)));
    }

    function showOf(episode) {
      return (state.programme.shows || {})[episode.show] || { name: "" };
    }

    /** The pictures that may stand for an episode: of its show, then of the station. */
    function picturesFor(episode) {
      return picturesOf(showOf(episode), state.programme.station);
    }

    /**
     * Put a picture into its element.  A picture of a show is cut to a
     * square; the logo of the station is shown whole, and the style sheet
     * has to know which of the two it is.
     */
    function wear(image, picture) {
      if (picture.station) {
        image.setAttribute("data-station", "");
      } else {
        image.removeAttribute("data-station");
      }
      image.src = new URL(picture.path, programmeUrl).href;
    }

    /** A show is a favourite when it is called like a marked one. */
    function isFavourite(show) {
      var id = Number(show);
      return state.carrying.indexOf(id) >= 0 || state.favourites.shows.indexOf(id) >= 0;
    }

    /**
     * A show can be marked unless the station keeps it out of the shows
     * altogether: such a show is no favourite, so it has no star.
     */
    function canMark(show) {
      var id = Number(show);
      var planned = (state.upcoming && state.upcoming.shows) || {};
      var entry = (state.programme && state.programme.shows[id]) || planned[id];
      return listingOf(entry) !== "none";
    }

    function hasFavourites() {
      return state.favourites.names.length + state.favourites.shows.length > 0;
    }

    /** The browser keeps what is marked - as far as it keeps anything. */
    function keepFavourites() {
      try {
        kept.setItem(keptAs, favouritesText(state.favourites, state.carrying));
      } catch (error) {
        // the browser keeps no more: the mark holds as long as the page is open
      }
      marksChanged();
    }

    function writeHeard() {
      try {
        kept.setItem(heardAs, heardText(state.heard));
      } catch (error) {
        // the browser keeps no more: the places hold as long as the page is open
      }
    }

    /**
     * The browser keeps where the listener is in what plays, where it
     * keeps anything - and only when that place has moved since.
     */
    function keepHeard() {
      var episode = current();
      if (!kept || !state.heardMoved || !episode || !state.source) {
        return;
      }
      state.heardMoved = false;
      state.heardKept = Date.now();
      state.heard = heardWith(
        state.heard,
        episode.id,
        momentNow(),
        spanOf(episode),
        state.heardKept
      );
      writeHeard();
      var button = list.querySelector('.rr-episode[data-episode="' + episode.id + '"]');
      if (button) {
        wearHeard(button.parentNode, episode);
      }
    }

    /** The listener moved the place in what plays: kept at once while nothing plays. */
    function moved() {
      state.heardMoved = true;
      if (!state.wantPlay) {
        keepHeard();
      }
    }

    /** Where a chosen episode begins: where the listener stopped in it, if that is kept. */
    function goesOnAt(episode) {
      return kept ? heardAt(state.heard, episode.id, spanOf(episode)) : 0;
    }

    /**
     * What a row says of what was heard of its episode: a line as long as
     * that part of it, with the minutes that are left - or that it was
     * heard to its end.
     */
    function wearHeard(item, episode) {
      if (!kept) {
        return;
      }
      var span = spanOf(episode);
      var entry = state.heard.of[String(episode.id)];
      var at = heardAt(state.heard, episode.id, span);
      var done = !!entry && entry.done;
      item.setAttribute("data-heard", at > 0 ? "begun" : done ? "done" : "no");
      item.style.setProperty("--_heard", String(Math.min(1, at / span)));
      var word = item.querySelector(".rr-heard");
      if (word) {
        var minutes = Math.max(1, Math.round((span - at) / 60));
        var says = done ? state.text.heard : "";
        word.textContent = at > 0 ? fill(state.text.heard_left, { n: minutes }) : says;
        word.hidden = !word.textContent;
      }
    }

    /** Every row says anew what was heard of its episode. */
    function wearAllHeard() {
      var rows = list.querySelectorAll(".rr-episode[data-episode]");
      Array.prototype.forEach.call(rows, function (button) {
        var episode = state.byId[button.getAttribute("data-episode")];
        if (episode) {
          wearHeard(button.parentNode, episode);
        }
      });
    }

    /**
     * The page was opened without a link to an episode: the one listened
     * to last waits where the listener stopped in it.  The list stays at
     * the newest day.
     */
    function takeUp() {
      var last = kept ? state.heard.last : null;
      var episode = last === null ? null : state.byId[last];
      var from = episode && playable(episode) ? goesOnAt(episode) : 0;
      if (from && select(last, from, false, true)) {
        setStatus(state.text.last_heard, true);
      }
    }

    /** One word to the service of the station; refused where it does not take it. */
    function tellService(action, body, last) {
      return window
        .fetch(folder + "push/" + action, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: body,
          cache: "no-store",
          credentials: "omit",
          // the last word of a page that is being put away still goes
          keepalive: !!last
        })
        .then(function (answer) {
          if (!answer.ok) {
            throw new Error("push " + answer.status);
          }
        });
    }

    /** The service learns which shows this device is told of. */
    function tellMarks(last) {
      window.clearTimeout(state.tellTimer);
      state.tellTimer = 0;
      if (!state.told) {
        return;
      }
      var said = deviceText(state.told, state.favourites.names, state.language);
      tellService("subscribe", said, last).catch(function () {
        // not reached: the page says it again when it is opened next
      });
    }

    /** The marks are other ones: said to the service once the listener is done. */
    function marksChanged() {
      if (!state.told) {
        return;
      }
      window.clearTimeout(state.tellTimer);
      state.tellTimer = window.setTimeout(tellMarks, TELL_AFTER_MS);
    }

    /** Let the browser ask whether this page may show messages. */
    function askToTell() {
      return new Promise(function (resolve) {
        var asked = null;
        try {
          asked = window.Notification.requestPermission(resolve);
        } catch (error) {
          resolve("denied");
        }
        if (asked && typeof asked.then === "function") {
          asked.then(resolve, function () {
            resolve("denied");
          });
        }
      });
    }

    /** The worker of the page, and an address at the push service of this browser. */
    function addressHere() {
      return navigator.serviceWorker
        .register(new URL("sw.js", folder).href, { scope: folder })
        .then(function () {
          return navigator.serviceWorker.ready;
        })
        .then(function (registration) {
          return registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: keyBytes(pushKey)
          });
        });
    }

    /** Nothing of the messages stays in this browser. */
    function workerAway() {
      return navigator.serviceWorker
        .getRegistration(folder)
        .then(function (registration) {
          return registration ? registration.unregister() : false;
        })
        .catch(function () {
          return false;
        });
    }

    /** A word about the messages was for the view it was said in. */
    function hushTell() {
      window.clearTimeout(state.tellSaid);
      state.tellSaid = 0;
      state.tellSays = "";
    }

    /**
     * A word about the messages ("": none).  Among the favourites it stays
     * beside the switch; away from them there is no place kept for it, so
     * it goes again after a while.
     */
    function sayTell(says) {
      hushTell();
      state.tellSays = says;
      if (says && !inFavourites()) {
        state.tellSaid = window.setTimeout(function () {
          hushTell();
          renderTell();
        }, TELL_SAID_MS);
      }
      renderTell();
    }

    /** The switch: have this device told, or no more. */
    function switchTell() {
      if (state.tellBusy || !canTell || !pushKey) {
        return;
      }
      var done = function (says) {
        state.tellBusy = false;
        sayTell(says);
        answerAsk(says);
      };
      state.tellBusy = true;
      sayTell("");
      if (state.told) {
        var was = state.told;
        var gone = JSON.stringify({ endpoint: was.endpoint });
        window.clearTimeout(state.tellTimer);
        state.tellTimer = 0;
        state.told = null;
        was
          .unsubscribe()
          .catch(function () {
            return false;
          })
          .then(function () {
            // not reached: the push service says soon enough that the device is gone
            return tellService("unsubscribe", gone).catch(function () {});
          })
          .then(workerAway)
          .then(function () {
            done("");
          });
        return;
      }
      askToTell()
        .then(function (permission) {
          if (permission !== "granted") {
            // put away without an answer is no "no": nothing is said then
            throw new Error(permission === "denied" ? "blocked" : "unasked");
          }
          return within(addressHere(), TELL_PATIENCE_MS);
        })
        .then(function (told) {
          state.told = told;
          return tellService(
            "subscribe",
            deviceText(told, state.favourites.names, state.language)
          );
        })
        .then(
          function () {
            // said also where the switch is a sign that goes with this touch
            done("tell_on");
          },
          function (error) {
            var why = error && error.message;
            var had = state.told;
            state.told = null;
            if (had) {
              // the service does not know the device: the browser forgets it, too
              had.unsubscribe().catch(function () {});
            }
            done(why === "blocked" ? "tell_blocked" : why === "unasked" ? "" : "tell_failed");
          }
        );
    }

    /**
     * What this browser has of the messages from before: an address it is
     * told at - then the service hears the marks of today - or, where the
     * station sends no messages any more, a worker that goes.
     */
    function lookForWorker() {
      navigator.serviceWorker
        .getRegistration(folder)
        .then(function (registration) {
          if (!registration) {
            return null;
          }
          if (!pushKey) {
            return registration.unregister();
          }
          return registration.pushManager.getSubscription().then(function (told) {
            if (!told) {
              return null;
            }
            var asked = told.options && told.options.applicationServerKey;
            if (sameKey(asked, keyBytes(pushKey))) {
              return told;
            }
            // the station has another key: the address of before is worth nothing
            return told.unsubscribe().then(function () {
              return window.Notification.permission === "granted" ? addressHere() : null;
            });
          });
        })
        .then(function (told) {
          if (told && told.endpoint) {
            state.told = told;
            tellMarks();
          }
        })
        .catch(function () {
          // a browser that does not say: the switch shows "off"
        })
        .then(function () {
          // known now whether this device is told: the stage shows its bell, or not
          state.tellLooked = true;
          renderTell();
        });
    }

    /**
     * Which shows carry a mark is said anew - and a mark that a player
     * from before kept by the number of a show becomes one of its name,
     * where ``shows`` (of the programme, or of what is planned) names it.
     */
    function nameFavourites(shows) {
      var named = favouritesNamed(state.favourites, shows);
      var learnt = named !== state.favourites;
      state.favourites = named;
      state.carrying = markedShows(named, state.programme && state.programme.shows);
      if (learnt && kept) {
        keepFavourites();
      }
    }

    /** The list shows what the listener has marked. */
    function inFavourites() {
      return state.view === "favourites";
    }

    /** The station tells what it has planned. */
    function plans() {
      return !!upcomingName(state.programme);
    }

    /** ... and this page has favourites to tell it for. */
    function tells() {
      return !!kept && plans();
    }

    /** The list shows when the marked shows are on air next. */
    function showsAhead() {
      return inFavourites() && state.tab === "upcoming" && tells();
    }

    /** The list shows what is planned for a day ahead, of every show. */
    function showsPlan() {
      return state.view === "programme" && plans();
    }

    /** One of the two: the list shows dates, and nothing to play. */
    function showsDates() {
      return showsAhead() || showsPlan();
    }

    /** The dates of the marked shows that lie ahead, the soonest first. */
    function upcomingEpisodes() {
      return upcomingOf(state.upcoming, state.favourites, Date.now());
    }

    /**
     * What is planned has days of its own: those that lie ahead.  The
     * chosen one stays as long as it is among them; otherwise it is the
     * soonest - today, while something of today is still to come.
     */
    function lookAhead() {
      state.aheadDays = daysOf(plannedOf(state.upcoming, Date.now()));
      if (state.aheadDays.indexOf(state.aheadDay) < 0) {
        var last = state.aheadDays.length - 1;
        state.aheadDay = last < 0 ? null : state.aheadDays[last];
      }
    }

    /** The dates the list shows: of the marked shows, or of the chosen day ahead. */
    function aheadEpisodes() {
      if (!showsPlan()) {
        return upcomingEpisodes();
      }
      return plannedOf(state.upcoming, Date.now()).filter(function (episode) {
        return episode.day === state.aheadDay;
      });
    }

    /** What the list of the dates is drawn from. */
    function aheadKey() {
      var ids = aheadEpisodes().map(function (episode) {
        return episode.id;
      });
      return JSON.stringify([
        state.language,
        today(),
        !!state.upcoming,
        state.upcomingFailed,
        showsPlan() ? [state.aheadDays, state.aheadDay] : null,
        ids
      ]);
    }

    /**
     * The days the row of the days offers, the newest first: those there is
     * something to listen to of - or, of what is planned, those that lie
     * ahead.
     */
    function shownDays() {
      return showsPlan() ? state.aheadDays : state.days;
    }

    /** ... and the one of them that is chosen. */
    function shownDay() {
      return showsPlan() ? state.aheadDay : state.day;
    }

    /**
     * Ask for what is planned, unless it was asked for a moment ago.  The
     * file is fetched only here: by a listener who looks at the dates.
     */
    function loadUpcoming() {
      var name = upcomingName(state.programme);
      if (!name || Date.now() - state.upcomingAsked < UPCOMING_MS) {
        return;
      }
      state.upcomingAsked = Date.now();
      var url = new URL(name, programmeUrl).href + "?_=" + Date.now();
      window
        .fetch(url, { cache: "no-store", credentials: "omit" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("HTTP " + response.status);
          }
          return response.json();
        })
        .then(function (planned) {
          if (!planned || planned.format !== FORMAT || !Array.isArray(planned.episodes)) {
            throw new Error("not what is planned");
          }
          state.upcoming = planned;
          state.upcomingFailed = false;
          nameFavourites(planned.shows);
        })
        .catch(function () {
          // what was loaded before stays; the next look asks again
          state.upcomingFailed = !state.upcoming;
          state.upcomingAsked = 0;
        })
        .then(function () {
          lookAhead();
          var dates = showsDates() && aheadKey() !== state.drawnAhead;
          if (dates || nextKey() !== state.drawnNext) {
            renderMessage();
            renderDays();
            renderList();
          }
        });
    }

    /** The episodes of the marked shows that are online, the newest first. */
    function favouriteEpisodes() {
      if (!state.programme) {
        return [];
      }
      return state.programme.episodes
        .filter(function (episode) {
          return state.byId[episode.id] && isFavourite(episode.show);
        })
        .sort(function (a, b) {
          return startsMs(b) - startsMs(a);
        });
    }

    /** The episodes that are online, as the programme lists them. */
    function onlineEpisodes() {
      if (!state.programme) {
        return [];
      }
      return state.programme.episodes.filter(function (episode) {
        return !!state.byId[episode.id];
      });
    }

    /** The shows there is something to listen to of, one for every name. */
    function shownShows() {
      var shows = state.programme && state.programme.shows;
      return showsNamed(shows, onlineEpisodes(), state.language);
    }

    /** ... and of them those the listener looks for. */
    function foundShows() {
      return showsFound(shownShows(), state.query);
    }

    /** The show that is opened - or null: none is, or nothing of it is online any more. */
    function openedShow() {
      var found = null;
      if (state.view === "shows" && state.show) {
        shownShows().forEach(function (entry) {
          // a show the station keeps out of this view opens only where
          // a page asks for it alone, by its name
          if (entry.key === state.show && (entry.list !== "none" || only)) {
            found = entry;
          }
        });
      }
      return found;
    }

    /** The episodes of the opened show that are online, the newest first. */
    function showEpisodes() {
      var entry = openedShow();
      if (!entry) {
        return [];
      }
      return onlineEpisodes()
        .filter(function (episode) {
          return entry.shows.indexOf(Number(episode.show)) >= 0;
        })
        .sort(function (a, b) {
          return startsMs(b) - startsMs(a);
        });
    }

    /**
     * The list is of one show - an opened one, or the one a page asks for
     * alone: its name as it is compared.  "" otherwise.
     */
    function oneShow() {
      if (state.view !== "shows") {
        return "";
      }
      var entry = openedShow();
      return entry ? entry.key : only;
    }

    /** ... and below its episodes stands when it is on air next, where the station tells dates. */
    function showsNext() {
      return plans() && !!oneShow();
    }

    /** That date - or null: none is known, or the list is of no one show. */
    function nextEpisode() {
      return showsNext() ? nextOf(state.upcoming, oneShow(), Date.now(), !!only) : null;
    }

    /** What the list says of it is drawn from this. */
    function nextKey() {
      var next = nextEpisode();
      return next ? String(next.id) : "";
    }

    /**
     * What the shows of one name say of themselves - a picture, a colour,
     * an address: the one broadcast last is asked first.  "" where none
     * says it.
     */
    function saidOf(entry, key) {
      var shows = (state.programme && state.programme.shows) || {};
      for (var i = 0; i < entry.shows.length; i += 1) {
        var value = (shows[entry.shows[i]] || {})[key];
        if (value) {
          return value;
        }
      }
      return "";
    }

    /** How many episodes: "1 episode", "12 episodes". */
    function countOf(count) {
      return count === 1 ? state.text.count_one : fill(state.text.count_many, { n: count });
    }

    /** An episode is in what the list shows - or would be, on its day. */
    function inSight(episode) {
      if (state.view === "days") {
        return true;
      }
      if (inFavourites()) {
        return isFavourite(episode.show);
      }
      var entry = openedShow();
      return !!entry && entry.shows.indexOf(Number(episode.show)) >= 0;
    }

    /** Opened from a home screen, as an app: there is nothing to install. */
    function installed() {
      if (navigator.standalone === true) {
        return true;
      }
      return (
        typeof window.matchMedia === "function" &&
        window.matchMedia("(display-mode: standalone)").matches
      );
    }

    /** How the browser says this page was opened; "navigate" where it does not say. */
    function openedHow() {
      try {
        var entries = window.performance.getEntriesByType("navigation");
        return (entries && entries[0] && entries[0].type) || "navigate";
      } catch (error) {
        return "navigate";
      }
    }

    /** The address of this page at a moment of an episode. */
    function hereAt(episode, t) {
      return window.location.href.split("#")[0] + formatHash(episode.id, t);
    }

    /**
     * The link to a moment that is handed on.  Where the station has cards
     * for its episodes, it leads over the card of the episode: a messenger
     * shows what the link is about, and the card leads on to this page.  A
     * player in a page of another website hands on the address of that page.
     */
    function linkTo(episode, t) {
      var cards = inPage ? "" : cardsOf(state.programme && state.programme.cards);
      if (!cards) {
        return hereAt(episode, t);
      }
      return new URL(cardLink(cards, episode.id, t), programmeUrl).href;
    }

    function rememberInAddress() {
      var episode = current();
      // the address of another website's page is not written to: the link
      // to this moment is there to be copied
      if (!episode || inPage) {
        return;
      }
      try {
        window.history.replaceState(null, "", formatHash(episode.id, momentNow()));
      } catch (error) {
        // a page that may not change its address plays all the same
      }
    }

    // ---- drawing -----------------------------------------------------------

    function renderTexts() {
      var text = state.text;
      var station = state.programme && state.programme.station && state.programme.station.name;
      var title = station ? station + " – " + text.title : text.title;
      if (inPage) {
        // the title and the language of the page stay what that page says
        root.lang = state.language;
      } else {
        document.documentElement.lang = state.language;
        document.title = title;
      }
      root.setAttribute("aria-label", title);
      days.setAttribute("aria-label", text.days);
      older.setAttribute("aria-label", text.day_before);
      older.title = text.day_before;
      newer.setAttribute("aria-label", text.day_after);
      newer.title = text.day_after;
      weekOlder.setAttribute("aria-label", text.week_before);
      weekOlder.title = text.week_before;
      weekNewer.setAttribute("aria-label", text.week_after);
      weekNewer.title = text.week_after;
      player.setAttribute("aria-label", text.player);
      back.setAttribute("aria-label", text.back);
      back.title = text.back;
      forward.setAttribute("aria-label", text.forward);
      forward.title = text.forward;
      range.setAttribute("aria-label", text.position);
      volume.setAttribute("aria-label", text.volume);
      volume.title = text.volume;
      var hands = shares ? text.share_link : text.copy_link;
      copy.setAttribute("aria-label", hands);
      copy.title = hands;
      renderSleep();
      own.setAttribute("aria-label", text.own_window);
      own.title = text.own_window;
      renderApp();
      renderChrome();
    }

    /** The star of a show: an area where the show is a favourite. */
    function wearStar(button, show, on) {
      if (on === undefined) {
        // who draws a date says it: its show may be none of the programme
        on = isFavourite(show);
      }
      var says = on ? state.text.favourite_remove : state.text.favourite_add;
      button.setAttribute("aria-pressed", on ? "true" : "false");
      button.setAttribute("aria-label", says);
      button.title = says;
    }

    function renderApp() {
      if (!appUrl) {
        return;
      }
      var text = state.text;
      renderTabs();
      renderTell();
      if (stage) {
        // a sign alone: what it does is said to a pointer and to a screen reader
        open.setAttribute("aria-label", text.open_app);
        open.title = text.open_app;
        install.setAttribute("aria-label", text.install);
        install.title = text.install;
        moreLink.textContent = text.more_in_app;
      } else {
        // the link of another page says at once what it leads to
        open.textContent = text.more_in_app;
        install.textContent = text.install;
      }
      // Offered where the browser says it can install the page, and on a
      // phone, where its menu can.  Not inside the app.
      install.hidden =
        !alone || state.installedNow || installed() || !(state.installer || handheld);
      hint.textContent = state.hint;
      hint.hidden = !state.hint;
      // The question of the page: only while what follows can be done -
      // the browser can ask, or an iPhone, which never does, has its way.
      var byHand = handheld === "ios" && !state.installer;
      offer.setAttribute("aria-label", text.install);
      offerText.textContent = text.install_offer;
      showWay(byHand ? homeWay : "");
      offerYes.textContent = text.install;
      offerYes.hidden = !state.installer;
      offerNo.textContent = byHand ? text.close : text.not_now;
      showOffer(state.offer && !install.hidden && (!!state.installer || byHand));
      appBar.hidden = alone && install.hidden;
    }

    /** The row of the views: there once there is something to go through. */
    function renderNav() {
      var text = state.text;
      var there = state.loaded && (state.days.length > 0 || plans());
      var made = JSON.stringify([state.language, there, state.view, plans()]);
      if (made === state.madeNav) {
        return;
      }
      state.madeNav = made;
      nav.hidden = !there || !!only;
      nav.setAttribute("aria-label", text.views);
      var named = {
        days: text.view_days,
        shows: text.view_shows,
        favourites: text.favourites,
        programme: text.view_programme
      };
      VIEWS.forEach(function (name) {
        views[name].textContent = named[name];
        views[name].setAttribute("aria-pressed", name === state.view ? "true" : "false");
      });
      // what is planned: only where the station tells it
      views.programme.hidden = !plans();
    }

    /**
     * The shows: the field to find one - and, where one is opened, the way
     * back to them all, what the show is, and its star.
     */
    function renderShowBar() {
      var text = state.text;
      var entry = openedShow();
      find.hidden = state.view !== "shows" || !!entry || !!only;
      search.setAttribute("aria-label", text.search);
      search.placeholder = text.search;
      // the page that asks for one show says itself which show that is
      showHead.hidden = !entry || !!only;
      if (!entry) {
        return;
      }
      var station = state.programme.station;
      var pictures = picturesOf({ picture: saidOf(entry, "picture") }, station);
      var url = saidOf(entry, "url");
      var about = saidOf(entry, "description");
      // Said anew only when it is something else: a keyboard that is on the
      // link of the show must not lose its place.
      var made = JSON.stringify([state.language, entry.name, entry.count, pictures, url, about]);
      if (made !== state.madeShow) {
        state.madeShow = made;
        allShowsLabel.textContent = text.all_shows;
        showName.textContent = entry.name;
        clear(showLine);
        showLine.appendChild(document.createTextNode(countOf(entry.count)));
        if (/^https?:\/\//i.test(url)) {
          var link = element("a", null, text.show_page);
          link.href = url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          showLine.appendChild(document.createTextNode(" · "));
          showLine.appendChild(link);
        }
        showAbout.textContent = about;
        showAbout.hidden = !about;
        // the picture of the show, or the logo of the station where it has none
        showPics = pictures;
        showPic.hidden = !pictures.length;
        if (pictures.length) {
          wear(showPic, pictures[0]);
        }
        showStarLabel.textContent = text.favourite;
      }
      wearStar(showStar, entry.shows[0]);
    }

    /** What stands around the list and hangs on what the list shows. */
    function renderChrome() {
      var text = state.text;
      renderNav();
      renderTabs();
      renderTell();
      renderShowBar();
      var entry = openedShow();
      var named = {
        shows: text.view_shows,
        favourites: text.favourites,
        programme: text.view_programme
      };
      list.setAttribute("aria-label", entry ? entry.name : named[state.view] || text.episodes);
      sheet.setAttribute("aria-label", showsPlan() ? text.calendar_ahead : text.calendar);
    }

    /** Everything that hangs on what the list shows, and the list. */
    function renderView() {
      renderChrome();
      renderMessage();
      renderDays();
      renderList();
    }

    /**
     * The switch for the messages of the station.  In the view of the
     * favourites: a button with its name, and a line that says what it
     * does.  The stage has it among its buttons as well, as a sign alone,
     * until this device is told; what comes of a touch there is said in
     * the same line.
     */
    function renderTell() {
      var shown = !!pushKey && inFavourites();
      // an iPhone shows messages of a page only where the page is an app
      var byApp = !canTell && handheld === "ios" && !installed();
      // a sign that can do nothing in this browser is not shown
      var offered = stage && !!pushKey && state.tellLooked && !state.told && (canTell || byApp);
      var says = "";
      if (pushKey && state.tellSays) {
        says = state.tellSays;
      } else if (shown && !canTell) {
        says = byApp ? "tell_ios" : "tell_cannot";
      } else if (shown && state.told) {
        says = "tell_on";
      } else if (shown) {
        says = window.Notification.permission === "denied" ? "tell_blocked" : "tell_off";
      }
      // told of favourites, and none is marked: the list of them says how
      // to come by one, away from it this line does
      var none = says === "tell_on" && !shown && !hasFavourites();
      var made = JSON.stringify([
        state.language,
        shown,
        offered,
        says,
        none,
        !!state.told,
        state.tellBusy
      ]);
      if (made === state.madeTell) {
        return;
      }
      state.madeTell = made;
      var text = state.text;
      tellBar.hidden = !shown && !says;
      bell.hidden = !shown;
      // while this device is not told, the switch says what a touch does
      bellLabel.textContent = state.told ? text.tell : text.tell_start;
      bell.setAttribute("aria-pressed", state.told ? "true" : "false");
      bell.disabled = !canTell || state.tellBusy;
      tellLine.textContent = says ? text[says] + (none ? " " + text.favourites_none : "") : "";
      ring.hidden = !offered;
      ring.disabled = state.tellBusy;
      // a sign alone: what it does is said to a pointer and to a screen reader
      ring.setAttribute("aria-label", text.tell_start);
      ring.title = text.tell_start;
    }

    /** The two views of the favourites: there while the station tells dates. */
    function renderTabs() {
      var ahead = showsAhead();
      var made = JSON.stringify([state.language, inFavourites() && tells(), ahead]);
      if (made === state.madeTabs) {
        return;
      }
      state.madeTabs = made;
      tabs.hidden = !(inFavourites() && tells());
      tabs.setAttribute("aria-label", state.text.favourites);
      tabOnline.textContent = state.text.tab_online;
      tabAhead.textContent = state.text.tab_upcoming;
      tabOnline.setAttribute("aria-pressed", ahead ? "false" : "true");
      tabAhead.setAttribute("aria-pressed", ahead ? "true" : "false");
    }

    /** A sentence with the signs of a browser in it: {share}, {add}, {dots}. */
    function withSigns(node, sentence) {
      node.textContent = "";
      String(sentence).split(/\{(\w+)\}/).forEach(function (piece, index) {
        if (index % 2 === 0) {
          node.appendChild(document.createTextNode(piece));
        } else if (WAY_SIGNS[piece]) {
          var sign = icon(WAY_SIGNS[piece]);
          sign.setAttribute("class", "rr-sign");
          node.appendChild(sign);
        }
      });
    }

    /**
     * On an iPhone or iPad the question of the page says the way of the
     * browser it is opened in (iosWay): three steps with the signs that
     * browser draws, and an arrow to the bar of Safari, whose place is
     * known - or, where the browser has no such entry, the way through
     * Safari and a button that copies the address for it.
     */
    function showWay(way) {
      var none = way === "none";
      var point = WAY_POINTS[way] || "";
      offerWay.hidden = !none;
      offerSteps.hidden = !way || none;
      offerElse.hidden = !way || (none && !state.address);
      offerCopy.hidden = !none;
      offerPoint.hidden = !point;
      if (point) {
        offer.setAttribute("data-point", point);
      } else {
        offer.removeAttribute("data-point");
      }
      if (!way) {
        return;
      }
      var text = state.text;
      if (none && state.address) {
        // the address could not be copied: it is shown, to be typed
        offerElse.textContent = fill(text.install_address, { url: state.address });
      }
      if (state.wayDrawn === way) {
        return;
      }
      state.wayDrawn = way;
      if (none) {
        withSigns(offerWay, text.install_none);
        offerCopy.textContent = text.install_copy;
        return;
      }
      var first =
        way === "pad"
          ? text.install_pad_1
          : way === "share"
            ? text.install_share_1
            : text.install_phone_1;
      offerSteps.textContent = "";
      [first, text.install_step_2, text.install_step_3].forEach(function (step) {
        var item = element("li");
        withSigns(item.appendChild(element("span")), step);
        offerSteps.appendChild(item);
      });
      offerElse.textContent = text.install_else;
      offerPoint.textContent = "";
      if (point) {
        offerPoint.appendChild(icon(point === "up" ? "arrow_up" : "arrow_down"));
      }
    }

    /** Put the question of the page above the page, or take it away. */
    function showOffer(wanted) {
      var open = offer.hasAttribute("open");
      if (wanted && !open && state.offeredAt) {
        // Put away meanwhile - by a key, or by the way back of a phone -
        // and the page has not been told yet: that was "not now".
        state.offer = false;
        wanted = false;
      }
      if (!wanted) {
        state.offeredAt = 0;
        if (open && typeof offer.close === "function") {
          offer.close();
        } else if (open) {
          offer.removeAttribute("open");
        }
        return;
      }
      if (open) {
        return;
      }
      state.offeredAt = Date.now();
      if (symbol && symbol.href && offerSign.hidden) {
        // fetched when the question is asked, not with every page
        offerSign.src = symbol.href;
        offerSign.hidden = false;
      }
      try {
        // above everything, and nothing below it takes a touch meanwhile
        offer.showModal();
      } catch (error) {
        // a browser without such sheets: the question stands on the page
        offer.setAttribute("open", "");
      }
    }

    /**
     * A show was marked: the moment to ask whether this device shall be
     * told of its new episodes - where it can be told, is not yet, and
     * the listener has not said no to the browser.  Asked at every mark:
     * who puts the question away is asked again with the next show.
     */
    function askTell(name) {
      if (
        !pushKey ||
        !canTell ||
        !state.tellLooked ||
        state.told ||
        state.tellBusy ||
        window.Notification.permission === "denied" ||
        ask.hasAttribute("open") ||
        offer.hasAttribute("open")
      ) {
        return;
      }
      var text = state.text;
      var said = String(name || "")
        .replace(/\s+/g, " ")
        .trim();
      ask.setAttribute("aria-label", text.tell);
      askText.textContent = text.tell_ask;
      askWay.textContent = said ? fill(text.tell_ask_show, { show: said }) : text.tell_off;
      askNo.textContent = text.not_now;
      askNo.disabled = false;
      askYes.textContent = text.tell_start;
      askYes.disabled = false;
      askYes.hidden = false;
      state.asking = false;
      state.askedAt = Date.now();
      try {
        // above everything, like the question of the app
        ask.showModal();
      } catch (error) {
        ask.setAttribute("open", "");
      }
    }

    /**
     * What came of a yes to that question is said where it was asked:
     * the sheet stays until the listener has read it.  Nothing to say -
     * the browser asked, and got no answer - and the sheet goes.
     */
    function answerAsk(says) {
      if (!state.asking) {
        return;
      }
      state.asking = false;
      if (!says || !ask.hasAttribute("open")) {
        closeAsk();
        return;
      }
      var text = state.text;
      askText.textContent = says === "tell_on" ? text.tell_done : text.tell;
      askWay.textContent = text[says];
      askYes.hidden = true;
      askNo.textContent = text.close;
      askNo.disabled = false;
      try {
        askNo.focus();
      } catch (error) {
        // a browser that moves no focus: the button is there all the same
      }
    }

    /** Take that question away. */
    function closeAsk() {
      state.asking = false;
      state.askedAt = 0;
      if (!ask.hasAttribute("open")) {
        return;
      }
      if (typeof ask.close === "function") {
        ask.close();
      } else {
        ask.removeAttribute("open");
      }
    }

    /** Mark a show, or take the mark away; the browser keeps what is marked. */
    function toggleFavourite(show) {
      var id = Number(show);
      if (!canMark(id)) {
        return;
      }
      // a show that is only planned is named by what is planned
      var planned = (state.upcoming && state.upcoming.shows) || {};
      // the mark is one of the show's name: it holds for every show called so
      var name = (state.programme.shows[id] || planned[id] || {}).name;
      var called = { names: [name], shows: [] };
      var same = markedShows(called, state.programme.shows).concat(markedShows(called, planned));
      var one = {};
      one[id] = { name: name };
      var had = markedShows(state.favourites, one).length > 0;
      state.favourites = favouritesWith(state.favourites, id, name, same);
      state.carrying = markedShows(state.favourites, state.programme.shows);
      keepFavourites();
      // The list is not made anew: the listener is on the star.  An
      // episode whose show lost its mark stays in the list of the
      // favourites until that list is opened again.
      var ahead = markedShows(state.favourites, planned).concat(state.favourites.shows);
      Array.prototype.forEach.call(list.children, function (item) {
        var number = item.getAttribute("data-show");
        if (number === null) {
          return;
        }
        // a date goes by the shows of what is planned
        var on =
          item.getAttribute("data-ahead") === "true"
            ? ahead.indexOf(Number(number)) >= 0
            : isFavourite(number);
        item.setAttribute("data-favourite", on ? "true" : "false");
        var star = item.querySelector(".rr-fav");
        if (star) {
          wearStar(star, number, on);
        }
      });
      renderMessage();
      // a word that said "no favourites yet" is another one now
      renderTell();
      // ... and the star of an opened show says what it is
      renderShowBar();
      if (!had && markedShows(state.favourites, one).length > 0) {
        askTell(name);
      }
    }

    function renderControls() {
      var playing = state.wantPlay && !audio.ended;
      if (!state.wantPlay) {
        // nothing plays any more: the Back key of the phone closes the app again
        letBack();
      }
      clear(play);
      play.appendChild(icon(playing ? "pause" : "play"));
      play.setAttribute("aria-label", playing ? state.text.pause : state.text.play);
      play.title = playing ? state.text.pause : state.text.play;
      // the mark of the chosen episode in the list shows the same sign
      root.setAttribute("data-playing", playing ? "true" : "false");
    }

    function renderMessage() {
      clear(message);
      var text = "";
      if (state.failed && !state.loaded) {
        text = state.failed === "outdated" ? state.text.outdated : state.text.load_failed;
      } else if (!state.loaded) {
        text = state.text.loading;
      } else if (showsPlan()) {
        if (!state.upcoming) {
          text = state.upcomingFailed ? state.text.upcoming_failed : state.text.loading;
        } else if (!state.aheadDays.length) {
          text = state.text.programme_nothing;
        }
      } else if (showsAhead()) {
        if (!hasFavourites()) {
          text = state.text.favourites_none;
        } else if (!state.upcoming) {
          text = state.upcomingFailed ? state.text.upcoming_failed : state.text.loading;
        } else if (!upcomingEpisodes().length) {
          text = state.text.upcoming_nothing;
        }
      } else if (!state.days.length) {
        text = state.text.nothing;
      } else if (state.notice) {
        text = state.notice;
      } else if (inFavourites() && !favouriteEpisodes().length) {
        text = hasFavourites() ? state.text.favourites_nothing : state.text.favourites_none;
      } else if (only && !openedShow()) {
        text = state.text.show_nothing;
      } else if (state.view === "shows" && !openedShow() && !foundShows().length) {
        text = state.text.shows_none;
      }
      message.hidden = !text;
      if (!text) {
        return;
      }
      message.appendChild(element("div", null, text));
      if (state.failed && !state.loaded && state.failed !== "outdated") {
        var again = element("button", "rr-retry", state.text.retry);
        again.type = "button";
        again.addEventListener("click", function () {
          state.failed = false;
          renderMessage();
          refresh();
        });
        message.appendChild(again);
      }
    }

    function showDay(day) {
      if (showsPlan()) {
        // a day ahead: nothing of it is chosen, and nothing is said of an episode
        state.aheadDay = day;
        renderDays();
        renderList();
        return;
      }
      state.day = day;
      if (!current()) {
        state.notice = "";
        renderMessage();
      }
      renderDays();
      renderList();
    }

    /** Schedule: go so many days on in the list of days, which begins with the newest. */
    function stepDay(by) {
      var all = shownDays();
      var at = all.indexOf(shownDay()) + by;
      if (at >= 0 && at < all.length) {
        showDay(all[at]);
      }
    }

    /** Go a week back (-1) or on (1): to the same day of the week, or as far as the days go. */
    function stepWeek(by) {
      var to = weekFrom(shownDays(), shownDay(), by);
      if (to) {
        showDay(to);
      }
    }

    /** There are more days than a row holds: the player also steps by weeks. */
    function manyDays() {
      return shownDays().length > ROW_DAYS;
    }

    /** An arrow at an end is only said to be off: a keyboard that is on it must not lose its place. */
    function setOff(button, off) {
      button.setAttribute("aria-disabled", off ? "true" : "false");
    }

    /**
     * List: the row of the days begins with the newest.  Of what is planned
     * it runs the other way, the soonest first - and so do the arrows at
     * its ends.
     */
    function turned() {
      return !schedule && !stage && showsPlan();
    }

    function renderWeekArrows() {
      var many = manyDays();
      var earlier = turned() ? weekNewer : weekOlder;
      var later = turned() ? weekOlder : weekNewer;
      weekOlder.hidden = !many;
      weekNewer.hidden = !many;
      setOff(earlier, weekFrom(shownDays(), shownDay(), -1) === null);
      setOff(later, weekFrom(shownDays(), shownDay(), 1) === null);
      earlier.setAttribute("aria-label", state.text.week_before);
      earlier.title = state.text.week_before;
      later.setAttribute("aria-label", state.text.week_after);
      later.title = state.text.week_after;
      days.setAttribute("data-far", many ? "true" : "false");
    }

    /** "Today", "Yesterday", or nothing: a day as seen from the day of the station. */
    function relOf(day) {
      var station = today();
      if (day === station) {
        return state.text.today;
      }
      if (day === shiftDay(station, 1)) {
        return state.text.tomorrow;
      }
      return day === shiftDay(station, -1) ? state.text.yesterday : "";
    }

    /** When an episode is on air, for its row: from when, and until when. */
    function timesOf(episode) {
      var time = element("span", "rr-time");
      time.appendChild(element("span", "rr-from", hhmm(clockAt(episode, 0))));
      time.appendChild(element("span", "rr-to", UNTIL + hhmm(clockAt(episode, spanOf(episode)))));
      return time;
    }

    /** A heading in a list of many days: where the next day begins. */
    function dayHead(day) {
      var head = element("li", schedule ? "rr-part rr-dayhead" : "rr-dayhead");
      var said = relOf(day);
      head.appendChild(element("span", null, (said ? said + ", " : "") + labelOfDay(day, true)));
      return head;
    }

    /** Schedule: a heading where the next part of a day begins. */
    function partHead(name) {
      var heading = element("li", "rr-part");
      heading.appendChild(element("span", null, state.text[name]));
      return heading;
    }

    /**
     * Dates: when the marked shows are on air next - a row for a date, a
     * heading where a day begins - or what is planned for one day ahead, of
     * every show.  Nothing of it can be played - a date says when to come
     * back - so a row is no button.  In the programme of a day a row has
     * the star of its show, where the browser keeps favourites.  Returns
     * the star the keyboard was on (``held``: the number of its date), if
     * it is there.
     */
    function drawAhead(fresh, held) {
      var shows = (state.upcoming && state.upcoming.shows) || {};
      var marked = markedShows(state.favourites, shows).concat(state.favourites.shows);
      var byDay = showsPlan();
      var part = "";
      var again = null;
      aheadEpisodes().forEach(function (episode) {
        if (!byDay && episode.day !== part) {
          part = episode.day;
          fresh.appendChild(dayHead(episode.day));
        } else if (byDay && schedule && partOfDay(clockAt(episode, 0).hour) !== part) {
          part = partOfDay(clockAt(episode, 0).hour);
          fresh.appendChild(partHead(part));
        }
        var starred = marked.indexOf(Number(episode.show)) >= 0;
        var item = aheadItem(episode, shows, starred, !!kept && byDay);
        fresh.appendChild(item);
        if (held !== null && held === String(episode.id)) {
          again = item.querySelector(".rr-rowstar");
        }
      });
      return again;
    }

    /**
     * A date: a row like the one of an episode, of the show ``shows``
     * names for it.  With ``star`` it has the star of that show - the way
     * into the favourites, and out of them, where the date stands.  A show
     * that cannot be a favourite has none.
     */
    function aheadItem(episode, shows, starred, star) {
      var show = shows[episode.show] || { name: "" };
      var may = listingOf(show) !== "none";
      starred = starred && may;
      var item = element("li", "rr-item");
      item.setAttribute("data-current", "false");
      item.setAttribute("data-ahead", "true");
      item.setAttribute("data-show", String(episode.show));
      item.setAttribute("data-favourite", starred ? "true" : "false");
      var colour = colourOf(show.colour);
      if (colour) {
        item.style.setProperty("--_show", colour);
      }
      if (stage) {
        item.setAttribute("data-playable", "false");
      }
      var row = element("div", "rr-episode rr-ahead");
      row.appendChild(timesOf(episode));
      var main = element("span", "rr-main");
      main.appendChild(element("span", "rr-name", show.name));
      var about = episode.description || show.description;
      if (about) {
        main.appendChild(element("span", "rr-desc", String(about).split("\n")[0]));
      }
      row.appendChild(main);
      row.appendChild(element("span", "rr-dur", spanLabel(episode)));
      if (star && may) {
        // the star says it: no second one after the name
        item.setAttribute("data-starred", "true");
        var mark = element("button", "rr-fav rr-rowstar");
        mark.type = "button";
        mark.setAttribute("data-star", String(episode.id));
        mark.appendChild(icon("star"));
        wearStar(mark, episode.show, starred);
        mark.addEventListener("click", function () {
          toggleFavourite(episode.show);
        });
        row.appendChild(mark);
      }
      item.appendChild(row);
      return item;
    }

    /** One show: the heading above the date it is on air next. */
    function nextHead(day) {
      var head = dayHead(day);
      head.className += " rr-nexthead";
      var line = head.firstChild;
      line.textContent = state.text.next_date + " · " + line.textContent;
      return head;
    }

    /** The button of a day: a tile on the stage, a word in the list. */
    function dayButton(day) {
      var button = element("button", "rr-day");
      button.type = "button";
      button.setAttribute("data-day", day);
      if (stage) {
        var parts = String(day).split("-");
        var word = day === today() ? state.text.today : "";
        button.setAttribute("aria-label", (word ? word + ", " : "") + labelOfDay(day, true));
        button.appendChild(
          element(
            "span",
            "rr-wd",
            word || weekdayLabel(+parts[0], +parts[1], +parts[2], state.language)
          )
        );
        button.appendChild(element("span", "rr-dn", String(+parts[2])));
      } else {
        button.textContent = labelOfDay(day);
      }
      button.addEventListener("click", function () {
        showDay(day);
      });
      return button;
    }

    /** Schedule: the sheet of the days - every day there is, as in a calendar. */
    function renderSheet() {
      var open = state.sheetOpen && manyDays();
      state.sheetOpen = open;
      sheet.hidden = !open;
      pick.setAttribute("aria-expanded", open ? "true" : "false");
      if (!open) {
        return;
      }
      // Made anew only when the days are others: a keyboard that is in the
      // sheet must not lose its place.
      var station = today();
      var all = shownDays();
      var made = JSON.stringify([state.language, all, station]);
      if (made !== state.madeSheet) {
        state.madeSheet = made;
        clear(sheet);
        var oldest = all[all.length - 1];
        var newest = all[0];
        var from = String(oldest).split("-");
        var to = String(newest).split("-");
        var months = monthLabel(+to[0], +to[1], state.language);
        if (from[0] !== to[0]) {
          months = monthLabel(+from[0], +from[1], state.language) + " – " + months;
        } else if (from[1] !== to[1]) {
          // of one year: it is said once
          months = monthLabel(+from[0], +from[1], state.language, "long") + " – " + months;
        }
        sheet.appendChild(element("p", "rr-cal-months", months));
        var grid = element("div", "rr-cal-grid");
        for (var column = 0; column < WEEK_DAYS; column += 1) {
          // the first of January 2024 was a Monday
          var head = element("span", "rr-cal-wd", weekdayLabel(2024, 1, 1 + column, state.language));
          head.setAttribute("aria-hidden", "true");
          grid.appendChild(head);
        }
        var first = true;
        calendarWeeks(oldest, newest, SHEET_WEEKS).forEach(function (week) {
          week.forEach(function (day) {
            var parts = String(day).split("-");
            var there = all.indexOf(day) >= 0;
            var cell = element(there ? "button" : "span", there ? "rr-cal-day" : "rr-cal-off");
            if (first || +parts[2] === 1) {
              // where a month begins, and at the top of the sheet: its name
              cell.appendChild(
                element("span", "rr-cal-mo", monthLabel(+parts[0], +parts[1], state.language, "short"))
              );
            }
            first = false;
            cell.appendChild(element("span", "rr-cal-dn", String(+parts[2])));
            if (there) {
              cell.type = "button";
              cell.setAttribute("data-day", day);
              cell.setAttribute(
                "aria-label",
                (day === station ? state.text.today + ", " : "") + labelOfDay(day, true)
              );
              cell.setAttribute("data-today", day === station ? "true" : "false");
              cell.addEventListener("click", function () {
                showDay(day);
                closeSheet(true);
              });
            } else {
              cell.setAttribute("aria-hidden", "true");
            }
            grid.appendChild(cell);
          });
        });
        sheet.appendChild(grid);
      }
      // one of the days is in the way of the tabulator key: the chosen one
      Array.prototype.forEach.call(sheet.querySelectorAll(".rr-cal-day"), function (cell) {
        var pressed = cell.getAttribute("data-day") === shownDay();
        cell.setAttribute("aria-pressed", pressed ? "true" : "false");
        cell.tabIndex = pressed ? 0 : -1;
      });
    }

    /** The button of a day in the sheet, or null. */
    function sheetDay(day) {
      var found = null;
      Array.prototype.forEach.call(sheet.querySelectorAll(".rr-cal-day"), function (cell) {
        if (cell.getAttribute("data-day") === day) {
          found = cell;
        }
      });
      return found;
    }

    function openSheet() {
      if (!manyDays()) {
        return;
      }
      state.sheetOpen = true;
      renderSheet();
      var chosen = sheetDay(shownDay());
      if (chosen) {
        chosen.focus();
      }
    }

    /** Close the sheet; ``back`` puts the keyboard on the button that opened it. */
    function closeSheet(back) {
      if (!state.sheetOpen) {
        return;
      }
      state.sheetOpen = false;
      renderSheet();
      if (back) {
        pick.focus();
      }
    }

    /** In the sheet the arrow keys walk the days: left and right a day, up and down a week. */
    function walkSheet(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeSheet(true);
        return;
      }
      var cells = Array.prototype.slice.call(sheet.querySelectorAll(".rr-cal-day"));
      var at = cells.indexOf(event.target);
      if (at < 0) {
        return;
      }
      var to = null;
      if (event.key === "ArrowLeft") {
        to = cells[at - 1];
      } else if (event.key === "ArrowRight") {
        to = cells[at + 1];
      } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        var by = event.key === "ArrowUp" ? -WEEK_DAYS : WEEK_DAYS;
        to = sheetDay(shiftDay(event.target.getAttribute("data-day"), by));
      } else if (event.key === "Home") {
        to = cells[0];
      } else if (event.key === "End") {
        to = cells[cells.length - 1];
      } else {
        return;
      }
      event.preventDefault();
      if (to) {
        cells.forEach(function (cell) {
          cell.tabIndex = cell === to ? 0 : -1;
        });
        to.focus();
      }
    }

    function renderDays() {
      // The list goes by days where it shows what is online of one, or what
      // is planned for one.  The shows and the favourites come from every
      // day: there is no day to choose.
      var ahead = showsPlan();
      var byDays = state.view === "days" || ahead;
      var all = shownDays();
      var picked = shownDay();
      days.hidden = all.length < 1 || !byDays;
      var at = all.indexOf(picked);
      var many = manyDays();
      renderWeekArrows();
      if (schedule) {
        setOff(older, at < 0 || at >= all.length - 1);
        setOff(newer, at <= 0);
        rel.textContent = picked ? relOf(picked) : "";
        dayname.textContent = picked ? labelOfDay(picked, true) : "";
        dayshort.textContent = picked ? labelOfDay(picked) : "";
        // With a row of days at most there is nothing to choose in a sheet:
        // the day is said, and no button is offered that does nothing.
        if (many && named.parentNode !== pick) {
          pick.appendChild(named);
          date.appendChild(pick);
        } else if (!many && named.parentNode === pick) {
          date.appendChild(named);
          date.removeChild(pick);
        }
        pick.title = state.text.pick_day;
        clear(dots);
        for (var i = all.length - 1; i >= 0; i -= 1) {
          var dot = element("i");
          dot.setAttribute("data-on", i === at ? "true" : "false");
          // in sevens, counted from the day next to now - the newest, or of
          // what is planned the soonest: a step of a week keeps its place in them
          var seventh = (ahead ? all.length - i : i) % WEEK_DAYS === 0;
          if (many && i > 0 && seventh) {
            dot.setAttribute("data-last", "true");
          }
          dots.appendChild(dot);
        }
        renderSheet();
        return;
      }
      // A row holds eight days.  With more, it shows the seven around the
      // chosen day, and the arrows at its ends go a week back and on.  Of
      // what is planned the rows are counted from today, the last of its days.
      var start = ahead ? rowStartBack : rowStart;
      var from = many ? start(all.length, at, WEEK_DAYS) : 0;
      var shown = many ? all.slice(from, from + WEEK_DAYS) : all;
      // The buttons are made anew only when the days are others: a keyboard
      // that is on one must not lose its place by pressing it.
      var made = JSON.stringify([state.language, shown, ahead, stage ? today() : ""]);
      if (made !== state.madeDays) {
        state.madeDays = made;
        clear(strip);
        // the stage: a week that runs towards today; the list: the newest
        // first - and what is planned runs on from today in both
        (stage || ahead ? shown.slice().reverse() : shown).forEach(function (day) {
          strip.appendChild(dayButton(day));
        });
        if (stage) {
          strip.style.setProperty("--_days", String(Math.max(1, shown.length)));
        }
      }
      Array.prototype.forEach.call(strip.children, function (button) {
        var pressed = button.getAttribute("data-day") === picked;
        button.setAttribute("aria-pressed", pressed ? "true" : "false");
        if (pressed && !stage) {
          // the row of the list can be wider than the player: bring the day into it
          var box = strip.getBoundingClientRect();
          var spot = button.getBoundingClientRect();
          if (spot.left < box.left || spot.right > box.right) {
            strip.scrollLeft += spot.left - box.left - (box.width - spot.width) / 2;
          }
        }
      });
      if (stage) {
        date.hidden = !picked || !byDays;
        dayname.textContent = picked ? labelOfDay(picked, true) : "";
      }
    }

    function noteOf(episode, source) {
      var text = state.text;
      if (!source) {
        return { text: text.pending, kind: "" };
      }
      var covered = coveredOf(episode, source);
      if (!isWhole(episode, source)) {
        // on air - or over there, and the rest of it has not come yet
        var word = isOver(episode, Date.now()) ? text.rest_soon : text.on_air;
        return { text: fill(word, { time: hhmm(clockAt(episode, covered)) }), kind: "" };
      }
      var missing = Math.min(covered, spanOf(episode)) - audioSeconds(source.timeline);
      if (missing >= 60) {
        return { text: fill(text.missing, { minutes: Math.round(missing / 60) }), kind: "warn" };
      }
      return null;
    }

    function renderAbout(item, episode) {
      var about = element("div", "rr-about");
      var show = showOf(episode);
      var left = picturesFor(episode);
      if (left.length) {
        // the picture of the show, beside what is said about it - or the
        // logo of the station where the show has none, or where its own
        // does not load; with none that loads, no trace is left
        var image = element("img", "rr-pic");
        image.alt = "";
        image.decoding = "async";
        image.addEventListener("error", function () {
          left = left.slice(1);
          if (left.length) {
            wear(image, left[0]);
          } else if (image.parentNode) {
            image.parentNode.removeChild(image);
          }
        });
        wear(image, left[0]);
        about.appendChild(image);
      }
      // how long it is: for a layout that does not say so in the row
      var length = element("p", "rr-length", spanLabel(episode));
      about.appendChild(length);
      if (episode.description) {
        about.appendChild(element("p", null, episode.description));
      }
      if (show.description && show.description !== episode.description) {
        about.appendChild(element("p", null, show.description));
      }
      var line = element("p");
      if (show.url && /^https?:\/\//i.test(show.url)) {
        var link = element("a", null, state.text.show_page);
        link.href = show.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        line.appendChild(link);
        line.appendChild(document.createTextNode(" · "));
      }
      var last = state.clock(Date.parse(episode.until) - 1000, episode.offset);
      line.appendChild(
        document.createTextNode(
          fill(state.text.until, {
            date: dayLabel(last.year, last.month, last.day, state.language)
          })
        )
      );
      about.appendChild(line);
      if (kept && canMark(episode.show)) {
        // the star of the show: the way into the favourites, and out of them
        var star = element("button", "rr-chip rr-fav");
        star.type = "button";
        star.appendChild(icon("star"));
        star.appendChild(element("span", null, state.text.favourite));
        wearStar(star, episode.show);
        star.addEventListener("click", function () {
          toggleFavourite(episode.show);
        });
        if (stage) {
          // at the top of what opens, beside how long the episode is
          length.appendChild(star);
        } else {
          var marking = element("p", "rr-marking");
          marking.appendChild(star);
          about.appendChild(marking);
        }
      }
      item.appendChild(about);
    }

    /**
     * The shows, a row each: the picture of the show, its name, how many
     * episodes of it are online.  A row opens the show.  Returns the row
     * the keyboard was on (``held``: the name of its show), if it is there.
     */
    function drawShows(fresh, held) {
      var station = state.programme.station;
      var again = null;
      foundShows().forEach(function (entry) {
        var item = element("li", "rr-showitem");
        item.setAttribute("data-favourite", isFavourite(entry.shows[0]) ? "true" : "false");
        var colour = colourOf(saidOf(entry, "colour"));
        if (colour) {
          item.style.setProperty("--_show", colour);
        }
        var row = element("button", "rr-showrow");
        row.type = "button";
        row.setAttribute("data-name", entry.key);
        // the picture of the show, or the logo of the station; with none
        // that loads its place stays, so the names begin below one another
        var left = picturesOf({ picture: saidOf(entry, "picture") }, station);
        var image = element(left.length ? "img" : "span", "rr-thumb");
        if (left.length) {
          image.alt = "";
          image.decoding = "async";
          // fetched when the row comes into sight, not with the list
          image.loading = "lazy";
          image.addEventListener("error", function () {
            left = left.slice(1);
            if (left.length) {
              wear(image, left[0]);
            } else {
              image.setAttribute("data-none", "");
            }
          });
          wear(image, left[0]);
        } else {
          image.setAttribute("data-none", "");
        }
        row.appendChild(image);
        var main = element("span", "rr-main");
        main.appendChild(element("span", "rr-name", entry.name));
        main.appendChild(element("span", "rr-count", countOf(entry.count)));
        row.appendChild(main);
        var on = element("span", "rr-on");
        on.setAttribute("aria-hidden", "true");
        on.appendChild(icon("right"));
        row.appendChild(on);
        row.addEventListener("click", function () {
          openShow(entry.key);
        });
        item.appendChild(row);
        fresh.appendChild(item);
        if (held !== null && held === entry.key) {
          again = row;
        }
      });
      return again;
    }

    function renderList() {
      // the list is made anew; a keyboard that is on an episode stays on it
      // (inside a shielded part of a page, that part knows where the keyboard is)
      var scope = typeof root.getRootNode === "function" ? root.getRootNode() : document;
      var focused = scope.activeElement;
      var held = focused && list.contains(focused) ? focused.getAttribute("data-episode") : null;
      var heldName = focused && list.contains(focused) ? focused.getAttribute("data-name") : null;
      var heldStar = focused && list.contains(focused) ? focused.getAttribute("data-star") : null;
      if (!state.programme) {
        clear(list);
        return;
      }
      // The new rows are made beside the page and take the place of the old
      // ones in one step: a list that stands empty or half made for a
      // moment is shorter than the page was, and the page jumps.
      var fresh = document.createDocumentFragment();
      var again = null;
      // dates - of the favourites, or of a day ahead: nothing of it plays
      var ahead = showsDates();
      state.drawnAhead = ahead ? aheadKey() : "";
      if (ahead) {
        again = drawAhead(fresh, heldStar);
      }
      // one show: below its episodes, when it is on air next
      var next = nextEpisode();
      state.drawnNext = next ? String(next.id) : "";
      // the shows by their names, until one of them is opened
      var opened = openedShow();
      var names = state.view === "shows" && !opened && !only;
      if (names) {
        again = drawShows(fresh, heldName);
      }
      // one day - or the episodes of every day: of one show, of the marked ones
      var many = !!opened || inFavourites();
      var shown = [];
      if (opened) {
        shown = showEpisodes();
      } else if (inFavourites()) {
        shown = ahead ? [] : favouriteEpisodes();
      } else if (!ahead && !names && !only) {
        shown = state.programme.episodes.filter(function (episode) {
          return episode.day === state.day && state.byId[episode.id];
        });
      }
      var part = "";
      shown.forEach(function (episode) {
        if (many) {
          // a heading where the next day begins
          if (episode.day !== part) {
            part = episode.day;
            fresh.appendChild(dayHead(episode.day));
          }
        } else if (schedule) {
          // a heading where the next part of the day begins
          var name = partOfDay(clockAt(episode, 0).hour);
          if (name !== part) {
            part = name;
            fresh.appendChild(partHead(name));
          }
        }
        var source = playable(episode);
        var show = showOf(episode);
        var item = element("li", "rr-item");
        var chosen = episode.id === state.currentId;
        item.setAttribute("data-current", chosen ? "true" : "false");
        item.setAttribute("data-show", String(episode.show));
        item.setAttribute("data-favourite", isFavourite(episode.show) ? "true" : "false");
        // an episode wears the colour its show has in the calendar of the
        // station: the stripe of a card or of a row, the mark on the rail
        var colour = colourOf(show.colour);
        if (colour) {
          item.style.setProperty("--_show", colour);
        }
        if (stage) {
          item.setAttribute("data-playable", source ? "true" : "false");
        }
        var button = element("button", "rr-episode");
        button.type = "button";
        button.setAttribute("data-episode", String(episode.id));
        button.disabled = !source;
        if (chosen) {
          button.setAttribute("aria-current", "true");
        }
        // every layout gets the same parts and shows those it wants
        button.appendChild(timesOf(episode));
        var main = element("span", "rr-main");
        main.appendChild(element("span", "rr-name", show.name));
        var about = episode.description || show.description;
        if (about) {
          main.appendChild(element("span", "rr-desc", String(about).split("\n")[0]));
        }
        var note = noteOf(episode, source);
        if (note) {
          var line = element("span", "rr-note", note.text);
          line.setAttribute("data-kind", note.kind);
          main.appendChild(line);
        }
        if (kept) {
          // what was heard of it: said below, and anew while it plays
          main.appendChild(element("span", "rr-note rr-heard"));
        }
        button.appendChild(main);
        button.appendChild(element("span", "rr-dur", spanLabel(episode)));
        var go = element("span", "rr-go");
        go.setAttribute("aria-hidden", "true");
        go.appendChild(icon("play"));
        go.appendChild(icon("pause"));
        button.appendChild(go);
        button.addEventListener("click", function () {
          if (episode.id === state.currentId && state.source) {
            toggle();
          } else {
            // the listener chose this row: it stays in sight
            var stood = item.getBoundingClientRect().top;
            // on with it where the listener stopped, where that is kept
            var from = goesOnAt(episode);
            if (select(episode.id, from, true)) {
              settle(episode.id, stood);
              if (from) {
                setStatus(state.text.taken_up, true);
              }
            }
          }
        });
        item.appendChild(button);
        wearHeard(item, episode);
        if (chosen) {
          renderAbout(item, episode);
        }
        fresh.appendChild(item);
        if (held !== null && held === String(episode.id) && !button.disabled) {
          again = button;
        }
      });
      if (next) {
        var planned = state.upcoming.shows || {};
        var marks = markedShows(state.favourites, planned).concat(state.favourites.shows);
        fresh.appendChild(nextHead(next.day));
        fresh.appendChild(aheadItem(next, planned, marks.indexOf(Number(next.show)) >= 0, false));
      }
      clear(list);
      list.appendChild(fresh);
      if (again) {
        try {
          again.focus({ preventScroll: true });
        } catch (error) {
          again.focus();
        }
      }
    }

    /**
     * The row the listener has chosen stays where it was looked at, and
     * then comes into the middle of the room the list has: below the stage,
     * or above the bar of the other layouts.  Rows that closed above it
     * must not carry it away, and what opens with it shall be seen.
     */
    function settle(id, stood) {
      var button = list.querySelector('.rr-episode[data-episode="' + id + '"]');
      var item = button && button.parentNode;
      if (!item || typeof item.scrollIntoView !== "function") {
        return;
      }
      var moved = item.getBoundingClientRect().top - stood;
      if (Math.abs(moved) >= 1) {
        moveBy(moved);
      }
      // the player stays in sight while the page moves: where it stands
      // is no room for a row
      var worn = window.getComputedStyle(player);
      var bar =
        player.hidden || worn.position !== "sticky" ? 0 : player.getBoundingClientRect().height;
      var above = bar > 0 && worn.top !== "auto";
      var view = window.innerHeight || document.documentElement.clientHeight || 0;
      item.style.scrollMarginTop = (above ? bar : 0) + ROW_AIR + "px";
      item.style.scrollMarginBottom = (above ? 0 : bar) + ROW_AIR + "px";
      var calm =
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      try {
        item.scrollIntoView({
          block: blockFor(item.getBoundingClientRect().height, view - bar - 2 * ROW_AIR),
          inline: "nearest",
          behavior: calm ? "auto" : "smooth"
        });
      } catch (error) {
        // a browser that knows no such wishes: the row is where it stood
      }
    }

    /**
     * Stage: the picture of the show stands beside what plays - the logo
     * of the station where the show has none, and while no episode is
     * chosen.  One that does not load makes room for the next, and is not
     * asked for again until others are due.
     */
    function renderArt(episode) {
      var station = state.programme && state.programme.station;
      var wanted = episode ? picturesFor(episode) : picturesOf(null, station);
      var chosen = wanted
        .map(function (picture) {
          return picture.path;
        })
        .join(" ");
      if (chosen !== state.art) {
        state.art = chosen;
        state.artLeft = wanted;
        if (wanted.length) {
          wear(art, wanted[0]);
        } else {
          art.removeAttribute("src");
        }
      }
      art.hidden = !state.artLeft.length;
    }

    function renderPlayer() {
      var episode = current();
      var source = state.source;
      var empty = !episode || !source;
      player.hidden = empty && !stage;
      if (stage) {
        // without an episode the stage invites to choose one, at its full
        // height and with the logo of the station: nothing moves when one
        // is chosen
        player.setAttribute("data-empty", empty ? "true" : "false");
        renderArt(empty ? null : episode);
        [play, back, forward, copy].forEach(function (button) {
          button.disabled = empty;
        });
        // the sleep timer waits with them: there is nothing to stop
        sleepPick.disabled = empty;
        sleep.setAttribute("data-waits", empty ? "true" : "false");
        range.disabled = empty;
        clear(marks);
        if (empty) {
          kicker.textContent = state.text.title;
          title.textContent = state.text.choose;
          sub.textContent = state.text.choose_hint;
          player.setAttribute("aria-label", state.text.player);
          clear(have);
          played.style.width = "0";
          renderControls();
        }
      }
      if (empty) {
        return;
      }
      var name = showOf(episode).name;
      var when = labelOfDay(episode.day) + ", " + rangeOf(episode);
      var span = spanOf(episode);
      var ends = hhmm(clockAt(episode, span));
      if (schedule) {
        // little room: the day is in the label of the player and in the tip
        title.textContent = name;
        now.title = name + " – " + when;
        end.textContent = fill(state.text.until_time, { time: ends });
      } else if (stage) {
        kicker.textContent = (relOf(episode.day) || labelOfDay(episode.day)) + " · " + rangeOf(episode);
        title.textContent = name;
        var about = episode.description || showOf(episode).description;
        sub.textContent = about ? String(about).split("\n")[0] : "";
        // below the line: where it begins, round times on the way, where it ends
        var begins = clockAt(episode, 0);
        var mark = function (t, at) {
          var label = element("span", "rr-tick", hhmm(clockAt(episode, t)));
          if (at) {
            label.setAttribute("data-at", at);
          } else {
            label.style.left = (100 * t) / span + "%";
          }
          marks.appendChild(label);
        };
        mark(0, "start");
        ticks(begins.hour * 3600 + begins.minute * 60 + begins.second, span, 3).forEach(function (t) {
          mark(t, "");
        });
        mark(span, "end");
      } else {
        clear(now);
        now.appendChild(document.createTextNode(name + " "));
        now.appendChild(element("span", null, when));
        end.textContent = ends;
      }
      player.setAttribute("aria-label", state.text.player + ": " + name + ", " + when);
      range.max = String(Math.round(span));
      clear(have);
      stretches(source.timeline).forEach(function (stretch) {
        var from = Math.min(stretch.from, span);
        var bar = element("div", "rr-have");
        bar.style.left = (100 * from) / span + "%";
        bar.style.width = (100 * (Math.min(stretch.to, span) - from)) / span + "%";
        have.appendChild(bar);
      });
      renderControls();
      tick();
    }

    /** The clock, the bar and the slider follow the position in the file. */
    function tick() {
      var episode = current();
      if (!episode || !state.source || state.dragging) {
        return;
      }
      var t = momentNow();
      var span = spanOf(episode);
      clock.textContent = hhmmss(clockAt(episode, t));
      played.style.width = Math.min(100, (100 * t) / span) + "%";
      range.value = String(Math.round(t));
      range.setAttribute("aria-valuetext", clock.textContent);
      ride(t, span);
    }

    /** Stage: the clock stands below the slider, wherever that is. */
    function ride(t, span) {
      if (stage) {
        track.style.setProperty("--_at", String(Math.min(1, Math.max(0, t / span))));
        makeWay();
      }
    }

    /**
     * Stage: a time below the line makes way while the clock stands on it -
     * half a time looking out from behind the clock would be read wrongly.
     */
    function makeWay() {
      var box = clock.getBoundingClientRect();
      Array.prototype.forEach.call(marks.children, function (label) {
        var place = label.getBoundingClientRect();
        var under = box.width > 0 && place.right > box.left - 4 && place.left < box.right + 4;
        label.setAttribute("data-under", under ? "true" : "false");
      });
    }

    if (stage && typeof window.ResizeObserver === "function") {
      // the line has become wider or narrower, or has come into sight
      new window.ResizeObserver(makeWay).observe(track);
    }

    // ---- playing -----------------------------------------------------------

    function unload() {
      state.source = null;
      state.seekTo = null;
      state.wantPlay = false;
      state.atEnd = false;
      state.awaiting = false;
      state.held = false;
      letBack();
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    }

    /** Load a source and go to the moment ``t`` of the episode. */
    function use(episode, source, t, autoplay, keepRetries) {
      var target = tToPos(source.timeline, t || 0);
      state.source = source;
      state.atEnd = false;
      state.awaiting = false;
      state.held = false;
      state.wantPlay = !!autoplay;
      if (!keepRetries) {
        state.retries = 0;
      }
      state.seekTo = target.pos > 0.05 ? target.pos : null;
      state.lastPos = target.pos;
      state.lastPiece = pieceAt(source.timeline, target.pos);
      audio.preload = "metadata";
      audio.src = new URL(source.file, programmeUrl).href;
      audio.load();
      renderPlayer();
      tellSystem(episode);
      if (autoplay) {
        startPlaying();
      }
    }

    function select(id, t, autoplay, keepDay) {
      var episode = state.byId[id];
      if (!episode) {
        return false;
      }
      // the place in what played until now, before another episode is the chosen one
      keepHeard();
      state.currentId = id;
      if (!keepDay) {
        state.day = episode.day;
      }
      setStatus("");
      var source = playable(episode);
      state.notice = source ? "" : state.text.pending;
      if (source) {
        use(episode, source, t, autoplay);
      } else {
        unload();
        renderPlayer();
      }
      renderMessage();
      renderDays();
      renderList();
      rememberInAddress();
      return true;
    }

    function startPlaying() {
      state.wantPlay = true;
      state.atEnd = false;
      holdBack();
      renderControls();
      var promise = audio.play();
      if (promise && typeof promise.catch === "function") {
        promise.catch(function (error) {
          // the browser wants a click first; a broken file tells it itself
          if (error && error.name === "NotAllowedError") {
            state.wantPlay = false;
            renderControls();
          }
        });
      }
    }

    function stopPlaying() {
      state.wantPlay = false;
      audio.pause();
      renderControls();
      rememberInAddress();
      keepHeard();
    }

    function toggle() {
      if (!state.source) {
        return;
      }
      if (state.wantPlay) {
        stopPlaying();
        return;
      }
      if (state.atEnd) {
        // from the top again, unless more of the episode has come meanwhile
        // or the player waits for a word to go on with the next one
        var episode = current();
        var newest = playable(episode);
        if (newest && newest.file !== state.source.file) {
          use(episode, newest, coveredOf(episode, state.source), true);
          return;
        }
        if (state.held) {
          state.held = false;
          var next = nextEpisode(offered(), episode, playable);
          if (next) {
            goOn(next, episode);
            return;
          }
        }
        goTo(0);
      }
      startPlaying();
    }

    // ---- the Back key of a phone --------------------------------------------

    // Inside the app on an Android phone the Back key closes the app, and
    // what plays ends with it.  While something plays the page takes that
    // key once: the app stays open, the sound goes on, and a note says that
    // Back once more closes the app.  After a key was taken the page asks
    // for the next one only when it has been touched again - two keys in a
    // row always close the app.  A page cannot put its app into the
    // background as the Home key does.
    function holdBack() {
      var may = canStay && !state.backTaken;
      if (!takesBack(installed(), handheld, state.wantPlay, !!state.stays, may)) {
        return;
      }
      try {
        var watcher = new window.CloseWatcher();
        watcher.addEventListener("close", function () {
          if (state.stays !== watcher) {
            return;
          }
          state.stays = null;
          state.backTaken = true;
          if (state.wantPlay) {
            sayStay();
          }
        });
        state.stays = watcher;
      } catch (error) {
        // a browser that hands over no key closes the app, as before
      }
    }

    /** Nothing is held any more: the Back key is the browser's again. */
    function letBack() {
      var watcher = state.stays;
      state.stays = null;
      // nothing plays: what the note says is over
      hushStay();
      if (watcher) {
        try {
          watcher.destroy();
        } catch (error) {
          // gone already
        }
      }
    }

    /** The page was touched: it may ask for the Back key again. */
    function reach(event) {
      if (event && event.type === "keydown" && event.key === "Escape") {
        // on a keyboard this key asks to close, as Back does: no touch
        return;
      }
      state.backTaken = false;
      // the next key is taken again: the note would say what is not so
      hushStay();
      holdBack();
    }

    /** The key was taken: a note says so, above the page at its lower edge. */
    function sayStay() {
      var note = state.stayNote;
      if (!note) {
        note = element("div", "rr-stay");
        note.setAttribute("role", "status");
        // a layer of the browser: at the edge of the screen wherever the page
        // was moved to.  By hand - the Back key is not asked for such a one.
        note.setAttribute("popover", "manual");
        // three bars that move: something plays
        var sign = element("span", "rr-stay-sign");
        sign.setAttribute("aria-hidden", "true");
        for (var i = 0; i < 3; i += 1) {
          sign.appendChild(element("span"));
        }
        var says = element("span", "rr-stay-says");
        says.appendChild(element("strong", "rr-stay-head"));
        says.appendChild(element("span", "rr-stay-next"));
        note.appendChild(sign);
        note.appendChild(says);
        root.appendChild(note);
        state.stayNote = note;
      }
      hushStay();
      note.querySelector(".rr-stay-head").textContent = state.text.back_stays;
      note.querySelector(".rr-stay-next").textContent = state.text.back_again;
      note.setAttribute("data-open", "");
      try {
        note.showPopover();
      } catch (error) {
        // no such layer in this browser: the word stands in the player
        note.removeAttribute("data-open");
        setStatus(state.text.back_stays + ". " + state.text.back_again, true);
        return;
      }
      state.stayTimer = window.setTimeout(hushStay, PASSING_MS);
    }

    /** The note goes: its time is over, or what it says holds no longer. */
    function hushStay() {
      window.clearTimeout(state.stayTimer);
      var note = state.stayNote;
      if (!note || !note.hasAttribute("data-open")) {
        return;
      }
      note.removeAttribute("data-open");
      try {
        note.hidePopover();
      } catch (error) {
        // not above the page
      }
    }

    // ---- from one episode to the next ---------------------------------------

    /** The listener is there: something was done to the player. */
    function touch() {
      state.touched = Date.now();
    }

    /** The episodes that are offered at this moment. */
    function offered() {
      return ((state.programme && state.programme.episodes) || []).filter(function (episode) {
        // the player of one show goes on with that show
        return state.byId[episode.id] && (!only || inSight(episode));
      });
    }

    function goOn(next, from) {
      // the list follows where it showed the day of what played
      select(next.id, 0, true, state.day !== from.day);
      setStatus(state.text.next_episode, true);
    }

    /**
     * At the end of what there is of an episode: go on with the episode that
     * was broadcast next, where one is online.  Not for ever: when nothing
     * was done to the player for too long, it stops and asks.  Says whether
     * it went on.
     */
    function playOn() {
      var episode = current();
      var source = state.source;
      if (!playOnMs || !episode || !source || !state.atEnd || state.wantPlay || state.recovering) {
        return false;
      }
      // more of this episode has come: that first (reconcile)
      var newest = playable(episode);
      if (
        newest &&
        newest.file !== source.file &&
        coveredOf(episode, newest) > coveredOf(episode, source) + 1
      ) {
        return false;
      }
      var next = nextEpisode(offered(), episode, playable);
      if (!next) {
        return false;
      }
      if (Date.now() - state.touched >= playOnMs) {
        if (!state.held) {
          state.held = true;
          state.awaiting = false;
          setStatus(state.text.still_there);
        }
        return false;
      }
      goOn(next, episode);
      return true;
    }

    // ---- the sleep timer -------------------------------------------------------

    /** What a choice of the sleep timer is called: "Stop in 30 minutes". */
    function sleepWord(minutes) {
      var text = state.text;
      if (minutes < 60) {
        return fill(text.sleep_minutes, { n: minutes });
      }
      return minutes === 60 ? text.sleep_hour : fill(text.sleep_hours, { n: minutes / 60 });
    }

    /**
     * The button of the sleep timer and its list.  The list begins with a
     * line that says what holds and is no choice: whatever is chosen below
     * it is a new word - the same one once more, too.
     */
    function renderSleep() {
      var text = state.text;
      var left = state.sleepAt ? minutesLeft(state.sleepAt, Date.now()) : 0;
      var on = left > 0 || state.sleepEnd;
      var made = JSON.stringify([state.language, left, state.sleepEnd]);
      if (made === state.madeSleep) {
        return;
      }
      state.madeSleep = made;
      var says = text.sleep;
      if (left > 0) {
        says = fill(text.sleep_left, { n: left });
      } else if (state.sleepEnd) {
        says = text.sleep_until_end;
      }
      // made anew only when it holds other choices: a list that is open
      // stays as it is while the minutes go by
      var shape = JSON.stringify([state.language, on]);
      if (shape !== state.shapedSleep) {
        state.shapedSleep = shape;
        var choices = [["", says]];
        if (on) {
          choices.push(["0", text.sleep_off]);
        }
        SLEEP_MINUTES.forEach(function (minutes) {
          choices.push([String(minutes), sleepWord(minutes)]);
        });
        choices.push(["end", text.sleep_end]);
        clear(sleepPick);
        choices.forEach(function (choice, index) {
          var option = element("option", null, choice[1]);
          option.value = choice[0];
          option.disabled = index === 0;
          sleepPick.appendChild(option);
        });
      }
      sleepPick.firstChild.textContent = says;
      sleepPick.value = "";
      sleepPick.setAttribute("aria-label", says);
      sleep.title = says;
      sleep.setAttribute("data-on", on ? "true" : "false");
      sleepLeft.textContent = left > 0 ? String(left) : "";
    }

    /** The listener has chosen: so many minutes, the end of the episode, or no timer. */
    function setSleep(asked) {
      if (asked === null) {
        return;
      }
      state.sleepAt = typeof asked === "number" && asked > 0 ? Date.now() + asked * 60000 : 0;
      state.sleepEnd = asked === "end";
      renderSleep();
      var says = state.text.sleep_off;
      if (asked === "end") {
        says = state.text.sleep_end;
      } else if (asked) {
        says = sleepWord(asked);
      }
      setStatus(says + ".", true);
    }

    /** The minutes of the sleep timer are over: what plays stops. */
    function sleepDue() {
      if (!state.sleepAt || Date.now() < state.sleepAt) {
        return;
      }
      state.sleepAt = 0;
      renderSleep();
      if (state.wantPlay) {
        stopPlaying();
        setStatus(state.text.sleep_done);
      }
    }

    function goTo(pos) {
      state.atEnd = false;
      state.held = false;
      state.lastPos = pos;
      state.lastPiece = pieceAt(state.source.timeline, pos);
      if (audio.readyState >= 1) {
        state.seekTo = null;
        audio.currentTime = pos;
      } else {
        state.seekTo = pos;
      }
      tick();
    }

    /** Go to the moment ``t`` of the episode (seconds after its start). */
    function seekTo(t) {
      var episode = current();
      var source = state.source;
      if (!episode || !source) {
        return;
      }
      // a longer cut may have come meanwhile: a jump is the moment to change over
      var newest = playable(episode);
      if (newest && newest.file !== source.file) {
        use(episode, newest, t, state.wantPlay);
        source = newest;
      }
      var target = tToPos(source.timeline, t);
      if (target.kind === "hole") {
        setStatus(state.text.not_recorded);
      } else if (target.kind === "beyond") {
        setStatus(isWhole(episode, source) ? state.text.not_recorded : state.text.not_yet);
      } else {
        setStatus("");
      }
      var last = Math.max(0, source.duration - 1);
      if (source === state.source) {
        goTo(target.kind === "beyond" ? last : Math.min(target.pos, source.duration));
      }
      rememberInAddress();
      moved();
    }

    function skip(seconds) {
      if (!state.source) {
        return;
      }
      setStatus("");
      goTo(Math.min(Math.max(0, position() + seconds), Math.max(0, state.source.duration - 0.5)));
      rememberInAddress();
      moved();
    }

    function tellSystem(episode) {
      if (!("mediaSession" in navigator) || typeof window.MediaMetadata !== "function") {
        return;
      }
      try {
        var station = state.programme.station || {};
        var told = {
          title: showOf(episode).name,
          artist: station.name || "",
          album: labelOfDay(episode.day) + ", " + rangeOf(episode)
        };
        // on the lock screen: the picture of the show, or that of the station
        var shown = picturesFor(episode)[0];
        if (shown) {
          told.artwork = [
            {
              src: new URL(shown.path, programmeUrl).href,
              type: /\.png$/.test(shown.path) ? "image/png" : "image/jpeg"
            }
          ];
        }
        navigator.mediaSession.metadata = new window.MediaMetadata(told);
        navigator.mediaSession.setActionHandler("play", function () {
          touch();
          if (state.atEnd && state.held) {
            toggle();
          } else {
            startPlaying();
          }
        });
        navigator.mediaSession.setActionHandler("pause", function () {
          touch();
          stopPlaying();
        });
        navigator.mediaSession.setActionHandler("seekbackward", function () {
          touch();
          skip(-BACK_SECONDS);
        });
        navigator.mediaSession.setActionHandler("seekforward", function () {
          touch();
          skip(FORWARD_SECONDS);
        });
      } catch (error) {
        // the keys of the device are a comfort, not a need
      }
    }

    // ---- what the programme says, held against what plays -------------------

    function drop(text) {
      unload();
      state.currentId = null;
      state.notice = text || "";
      renderPlayer();
      renderMessage();
      if (inPage) {
        return;
      }
      try {
        // the address no longer leads anywhere
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      } catch (error) {
        // see rememberInAddress
      }
    }

    /**
     * After the programme was read again: the chosen episode may be gone, or
     * a longer cut of it may have taken the place of the file that is loaded.
     * What plays is left alone; the change is made at the end of the file,
     * at a jump, while paused, or when the file goes.
     */
    function reconcile() {
      if (state.currentId === null || state.recovering) {
        return;
      }
      var episode = current();
      if (!episode) {
        drop(state.text.gone);
        return;
      }
      var newest = playable(episode);
      var old = state.source;
      if (!old) {
        if (newest) {
          state.notice = "";
          use(episode, newest, 0, false);
        }
        return;
      }
      if (!newest) {
        return;
      }
      if (newest.file === old.file) {
        if (state.awaiting) {
          // nothing more has come of it, but the episode after it may be there
          playOn();
        } else if (state.atEnd && !isWhole(episode, newest) && !state.held) {
          state.awaiting = true;
          // on air, more is being recorded; after that the rest is on its way
          setStatus(isOver(episode, Date.now()) ? state.text.rest_later : state.text.more_later);
        }
        return;
      }
      if (state.atEnd && !state.held) {
        var from = coveredOf(episode, old);
        if (coveredOf(episode, newest) > from + 1) {
          use(episode, newest, from, true);
          setStatus(state.text.continued, true);
          return;
        }
      }
      if (audio.paused && !state.atEnd) {
        use(episode, newest, posToT(old.timeline, position()), false);
      }
    }

    function apply(document_) {
      if (!document_ || document_.format !== FORMAT || !Array.isArray(document_.episodes)) {
        state.failed = "outdated";
        renderMessage();
        return;
      }
      state.programme = document_;
      state.loaded = true;
      state.failed = false;
      nameFavourites(document_.shows);
      if (!chosen && TEXT[document_.language]) {
        state.language = document_.language;
        state.text = TEXT[document_.language];
        // what was drawn in the first language is drawn anew
        state.wayDrawn = "";
      }
      state.clock = makeClock((document_.station && document_.station.timezone) || "");
      var moment = Date.now();
      var seen = {};
      var offered = [];
      state.byId = {};
      state.days = [];
      document_.episodes.forEach(function (episode) {
        // never offered past its time, whatever the list says
        if (Date.parse(episode.until) <= moment) {
          return;
        }
        state.byId[episode.id] = episode;
        offered.push(episode);
        if (!seen[episode.day]) {
          seen[episode.day] = true;
          state.days.push(episode.day);
        }
      });
      state.days.sort().reverse();
      if (kept) {
        // of an episode that is not online any more, no place is kept
        var still = heardOf(state.heard, Object.keys(state.byId).map(Number));
        if (still !== state.heard) {
          state.heard = still;
          writeHeard();
        }
      }
      if (state.days.indexOf(state.day) < 0) {
        state.day = state.days.length ? state.days[0] : null;
      }
      var before = [state.currentId, state.source && state.source.file, state.day, state.notice];
      reconcile();
      var after = [state.currentId, state.source && state.source.file, state.day, state.notice];
      if (state.view === "programme" && !plans()) {
        // the station tells no more of what it has planned: back to the days
        state.view = VIEWS[0];
        state.drawn = "";
      }
      if (state.view === "shows" && state.show && !openedShow() && !only) {
        // nothing of the opened show is online any more: back to them all
        state.show = "";
      }
      // the dates are a file of their own: whether there is one is said here
      renderChrome();
      if (showsDates()) {
        // asked for again now and then; and a date that has begun goes
        loadUpcoming();
        lookAhead();
        if (aheadKey() !== state.drawnAhead) {
          state.drawn = "";
        }
      }
      if (showsNext()) {
        // one show: when it is on air next is asked for like the dates
        loadUpcoming();
        if (nextKey() !== state.drawnNext) {
          state.drawn = "";
        }
      }
      // drawn again only when there is something new: a list that is rebuilt
      // every two minutes takes the place a keyboard or a screen reader is at
      // (schedule and stage say "today" and "yesterday", which a midnight changes;
      // an episode that is not online to its end is "on air" only until it is over)
      var drawn = JSON.stringify([
        state.language,
        document_.station,
        document_.shows,
        offered,
        schedule || stage ? today() : ""
      ]);
      var short = unfinished(moment);
      state.turnsAt = short.next;
      var same = drawn === state.drawn && short.over === state.over;
      if (same && JSON.stringify(before) === JSON.stringify(after)) {
        return;
      }
      state.drawn = drawn;
      state.over = short.over;
      renderTexts();
      renderMessage();
      renderDays();
      renderList();
      if (state.source || stage) {
        renderPlayer();
      }
    }

    function refresh() {
      state.lastRefresh = Date.now();
      var url = programmeUrl + (programmeUrl.indexOf("?") < 0 ? "?" : "&") + "_=" + Date.now();
      return window
        .fetch(url, { cache: "no-store", credentials: "omit" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("HTTP " + response.status);
          }
          return response.json();
        })
        .then(function (document_) {
          apply(document_);
          return true;
        })
        .catch(function () {
          if (!state.loaded) {
            state.failed = true;
            renderMessage();
          }
          return false;
        });
    }

    // ---- what the audio element tells ---------------------------------------

    audio.addEventListener("loadedmetadata", function () {
      if (state.seekTo !== null) {
        var pos = state.seekTo;
        state.seekTo = null;
        try {
          audio.currentTime = pos;
        } catch (error) {
          state.seekTo = pos;
        }
      }
    });

    audio.addEventListener("timeupdate", function () {
      if (!state.source) {
        return;
      }
      var pos = audio.currentTime || 0;
      var piece = pieceAt(state.source.timeline, pos);
      var step = pos - state.lastPos;
      // played across a hole, not jumped over it
      if (piece === state.lastPiece + 1 && step >= 0 && step < 2) {
        var gap = gapBefore(state.source.timeline, piece);
        if (gap >= GAP_WORTH_TELLING) {
          setStatus(fill(state.text.gap, { duration: duration(gap) }));
        }
      }
      state.lastPos = pos;
      state.lastPiece = piece;
      tick();
      if (state.wantPlay && step !== 0) {
        // the place moves on: kept now and then, for the day the page is put away
        state.heardMoved = true;
        if (Date.now() - state.heardKept >= HEARD_EVERY_MS) {
          keepHeard();
        }
      }
      // a page in the background gets this moment sooner than its clock
      sleepDue();
    });

    audio.addEventListener("ended", function () {
      var ended = state.source;
      state.atEnd = true;
      state.wantPlay = false;
      state.heardMoved = true;
      keepHeard();
      if (state.sleepEnd) {
        // The sleep timer asked for this end: nothing follows by itself -
        // not the next episode, and not more of this one that comes
        // later.  Play goes on from here, as after a long time untouched.
        state.sleepEnd = false;
        state.held = true;
        renderSleep();
        renderControls();
        rememberInAddress();
        setStatus(state.text.sleep_done);
        return;
      }
      // On with the next episode at once, where it is known: a page in the
      // background may not get another moment to start it.
      var went = playOn();
      if (!went) {
        renderControls();
        rememberInAddress();
      }
      refresh().then(function () {
        // the programme as it is now may know an episode that followed
        if (!went && state.source === ended) {
          playOn();
        }
      });
    });

    /**
     * The file cannot be played.  It may have been replaced by a longer cut
     * or have gone with its episode: ask the programme, and go on with what
     * it names.  The same file is tried again twice before giving up.
     */
    function recover() {
      var episode = current();
      var failed = state.source;
      if (!episode || !failed || state.recovering) {
        return;
      }
      var t = posToT(failed.timeline, position());
      var want = state.wantPlay;
      state.recovering = true;
      state.stuckSince = 0;
      state.stuckRounds = 0;
      refresh().then(function () {
        state.recovering = false;
        var still = current();
        if (!still) {
          if (state.currentId !== null) {
            drop(state.text.gone);
          }
          return;
        }
        if (state.source !== failed) {
          return;
        }
        var newest = playable(still);
        if (newest && newest.file !== failed.file) {
          use(still, newest, t, want);
          return;
        }
        if (newest && state.retries < 2) {
          state.retries += 1;
          window.setTimeout(function () {
            if (state.source === failed) {
              use(still, newest, t, want, true);
            }
          }, 2000 * state.retries);
          return;
        }
        state.wantPlay = false;
        root.classList.remove("rr-busy");
        renderControls();
        setStatus(state.text.play_failed);
      });
    }

    /**
     * A browser does not always tell when a file has gone: asked for a part
     * of it, it may wait for ever.  So, when nothing has played for a while
     * although it should, the file is looked after.  It is there: the line
     * is slow, and the browser is left to it - only after several looks the
     * file is loaded afresh, once.  It is not there, or empty: recover.
     */
    function lookAfterTheFile() {
      var source = state.source;
      var episode = current();
      if (!source || !episode) {
        return;
      }
      window
        .fetch(new URL(source.file, programmeUrl).href, {
          method: "HEAD",
          cache: "no-store",
          credentials: "omit"
        })
        .then(
          function (response) {
            if (state.source !== source || state.recovering) {
              return;
            }
            // a file that could not be deleted while it was sent is emptied
            if (!response.ok || response.headers.get("Content-Length") === "0") {
              recover();
              return;
            }
            state.stuckRounds += 1;
            if (state.stuckRounds >= STUCK_ROUNDS && state.afresh !== source.file) {
              state.stuckRounds = 0;
              state.afresh = source.file;
              use(episode, source, posToT(source.timeline, position()), state.wantPlay, true);
            }
          },
          function () {
            // no line at all: nothing to be done but to wait
          }
        );
    }

    function watch() {
      var playing = audio.readyState >= 3 && !audio.seeking;
      if (!state.source || !state.wantPlay || state.recovering || audio.ended || playing) {
        state.stuckSince = 0;
        if (playing) {
          state.stuckRounds = 0;
        }
        return;
      }
      var moment = Date.now();
      if (!state.stuckSince) {
        state.stuckSince = moment;
      } else if (moment - state.stuckSince >= STUCK_MS) {
        state.stuckSince = 0;
        lookAfterTheFile();
      }
    }

    audio.addEventListener("error", recover);

    audio.addEventListener("playing", function () {
      state.retries = 0;
      root.classList.remove("rr-busy");
    });
    ["waiting", "stalled"].forEach(function (name) {
      audio.addEventListener(name, function () {
        if (state.wantPlay) {
          root.classList.add("rr-busy");
        }
      });
    });
    ["canplay", "pause", "emptied"].forEach(function (name) {
      audio.addEventListener(name, function () {
        root.classList.remove("rr-busy");
      });
    });
    audio.addEventListener("pause", function () {
      // paused by the system (a call, the keys of a headset), not by this page
      if (state.wantPlay && !audio.ended && !state.recovering && audio.readyState > 2) {
        state.wantPlay = false;
        renderControls();
      }
      keepHeard();
    });
    audio.addEventListener("play", function () {
      if (!state.wantPlay) {
        state.wantPlay = true;
        renderControls();
      }
    });

    // ---- what the listener does ---------------------------------------------

    // Whatever is done to the player says that somebody is there - also a
    // click or a new value that came without a pointer or a key, as from a
    // program that reads the page aloud.
    var TOUCHES = ["pointerdown", "mousedown", "touchstart", "keydown", "click", "input"];
    TOUCHES.forEach(function (name) {
      root.addEventListener(name, touch, { capture: true, passive: true });
      root.addEventListener(name, reach, { capture: true, passive: true });
    });

    older.addEventListener("click", function () {
      stepDay(1);
    });
    newer.addEventListener("click", function () {
      stepDay(-1);
    });
    weekOlder.addEventListener("click", function () {
      stepWeek(turned() ? 1 : -1);
    });
    weekNewer.addEventListener("click", function () {
      stepWeek(turned() ? -1 : 1);
    });
    pick.addEventListener("click", function () {
      if (state.sheetOpen) {
        closeSheet(false);
      } else {
        openSheet();
      }
    });
    sheet.addEventListener("keydown", walkSheet);
    pick.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && state.sheetOpen) {
        event.preventDefault();
        closeSheet(false);
      }
    });
    // the sheet goes when the listener turns to something else in the player
    root.addEventListener("click", function (event) {
      if (state.sheetOpen && !days.contains(event.target)) {
        closeSheet(false);
      }
    });
    play.addEventListener("click", toggle);
    back.addEventListener("click", function () {
      skip(-BACK_SECONDS);
    });
    forward.addEventListener("click", function () {
      skip(FORWARD_SECONDS);
    });
    range.addEventListener("input", function () {
      var episode = current();
      if (!episode) {
        return;
      }
      state.dragging = true;
      var t = +range.value;
      clock.textContent = hhmmss(clockAt(episode, t));
      played.style.width = Math.min(100, (100 * t) / spanOf(episode)) + "%";
      range.setAttribute("aria-valuetext", clock.textContent);
      ride(t, spanOf(episode));
    });
    range.addEventListener("change", function () {
      state.dragging = false;
      seekTo(+range.value);
    });
    volume.addEventListener("input", function () {
      audio.volume = Math.min(1, Math.max(0, +volume.value / 100));
    });
    copy.addEventListener("click", function () {
      var episode = current();
      if (!episode) {
        return;
      }
      var url = linkTo(episode, momentNow());
      var shown = function () {
        setStatus(fill(state.text.link_shown, { url: url }));
      };
      var copied = function () {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(function () {
            setStatus(state.text.link_copied, true);
          }, shown);
        } else {
          shown();
        }
      };
      if (!shares) {
        copied();
        return;
      }
      // The menu of the device hands the link to another app.  Put away by
      // the listener, there is nothing to say; where the browser refuses
      // it - a page in a frame may not ask for it - the link is copied.
      var station = state.programme.station && state.programme.station.name;
      var name = showOf(episode).name || state.text.title;
      var asked = null;
      try {
        asked = navigator.share({ title: station ? name + " – " + station : name, url: url });
      } catch (error) {
        asked = null;
      }
      if (!asked || typeof asked.then !== "function") {
        copied();
        return;
      }
      asked.then(null, function (error) {
        if (!error || error.name !== "AbortError") {
          copied();
        }
      });
    });
    sleepPick.addEventListener("change", function () {
      setSleep(sleepOf(sleepPick.value));
      sleepPick.value = "";
    });
    own.addEventListener("click", function () {
      var episode = current();
      var url = episode ? hereAt(episode, momentNow()) : window.location.href;
      window.open(url, "_blank", "noopener");
      if (state.source) {
        stopPlaying();
      }
    });
    function chooseTab(tab) {
      state.tab = tab;
      if (showsAhead()) {
        loadUpcoming();
      }
      renderTabs();
      renderMessage();
      renderList();
    }
    tabOnline.addEventListener("click", function () {
      chooseTab("online");
    });
    tabAhead.addEventListener("click", function () {
      chooseTab("upcoming");
    });
    bell.addEventListener("click", switchTell);
    ring.addEventListener("click", function () {
      if (state.told) {
        return;
      }
      if (canTell) {
        switchTell();
      } else {
        // an iPhone that has the page in its browser: how it comes by messages
        sayTell("tell_ios");
      }
    });

    /** Move the page so many pixels down - at once, not in a glide. */
    function moveBy(top) {
      try {
        window.scrollBy({ top: top, left: 0, behavior: "instant" });
      } catch (error) {
        window.scrollBy(0, top);
      }
    }

    /**
     * Bring a part of the player into sight where it lies above what is
     * seen: below the stage, which stays at the upper edge.
     */
    function rise(part) {
      var worn = window.getComputedStyle(player);
      var stays = !player.hidden && worn.position === "sticky" && worn.top !== "auto";
      var bar = stays ? player.getBoundingClientRect().height : 0;
      var above = part.getBoundingClientRect().top - bar - ROW_AIR;
      if (above < 0) {
        moveBy(above);
      }
    }

    /** Put the keyboard on a button; the page stays where it is. */
    function attend(button) {
      try {
        button.focus({ preventScroll: true });
      } catch (error) {
        button.focus();
      }
    }

    /** Open a show: its episodes of every day, in the place of the list of the shows. */
    function openShow(key) {
      state.showsAt = window.pageYOffset || 0;
      state.show = key;
      if (showsNext()) {
        // when it is on air next: the list says it once the dates are here
        loadUpcoming();
      }
      renderView();
      if (openedShow()) {
        rise(showHead);
        attend(allShows);
      }
    }

    /** Back to the shows: where the page stood, and on the row of the show that was open. */
    function closeShow() {
      var key = state.show;
      state.show = "";
      renderView();
      if (state.showsAt !== null) {
        moveBy(state.showsAt - (window.pageYOffset || 0));
      }
      state.showsAt = null;
      Array.prototype.forEach.call(list.querySelectorAll(".rr-showrow"), function (row) {
        if (row.getAttribute("data-name") === key) {
          attend(row);
        }
      });
    }

    /**
     * Another way through what there is.  The button of the view that is
     * shown leads back to its beginning: from an opened show to them all.
     */
    function chooseView(view) {
      if (view === state.view) {
        if (openedShow()) {
          closeShow();
        }
        return;
      }
      state.view = view;
      // a word about what came of the switch is said once
      hushTell();
      // the favourites begin with what can be listened to; the dates are a step on
      state.tab = "online";
      if (view === "shows" && !openedShow()) {
        state.show = "";
      }
      if (showsDates()) {
        loadUpcoming();
        lookAhead();
      } else if (showsNext()) {
        loadUpcoming();
      }
      renderView();
    }
    VIEWS.forEach(function (name) {
      views[name].addEventListener("click", function () {
        chooseView(name);
      });
    });
    function lookFor(typed) {
      state.query = typed;
      renderMessage();
      renderList();
    }
    search.addEventListener("input", function () {
      lookFor(search.value);
    });
    search.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && search.value) {
        // the key that puts things away empties the field first
        event.preventDefault();
        search.value = "";
        lookFor("");
      }
    });
    allShows.addEventListener("click", closeShow);
    showStar.addEventListener("click", function () {
      var entry = openedShow();
      if (entry) {
        toggleFavourite(entry.shows[0]);
      }
    });
    /**
     * Let the browser ask whether the page shall be installed.  False where
     * it has handed over nothing to ask with.
     */
    function askToInstall() {
      var asking = state.installer;
      if (!asking) {
        return false;
      }
      // the browser asks; what it was handed for that serves once
      state.installer = null;
      state.hint = "";
      state.offer = false;
      try {
        asking.prompt();
        if (asking.userChoice && typeof asking.userChoice.then === "function") {
          asking.userChoice.then(renderApp, renderApp);
        }
      } catch (error) {
        // the browser did not ask: its own menu is left
      }
      renderApp();
      return true;
    }
    install.addEventListener("click", function () {
      if (askToInstall()) {
        return;
      }
      if (handheld === "ios") {
        // an iPhone has no question to ask: the page shows the way of its browser
        state.offer = true;
        renderApp();
        return;
      }
      // no question the browser could ask: say where its own way is
      state.hint = state.hint ? "" : state.text.install_menu;
      renderApp();
    });
    offerYes.addEventListener("click", function () {
      if (isAnswer(state.offeredAt, Date.now())) {
        askToInstall();
      }
    });
    offerNo.addEventListener("click", function () {
      if (!isAnswer(state.offeredAt, Date.now())) {
        return;
      }
      // the button among the others offers it further on
      state.offer = false;
      renderApp();
    });
    offerCopy.addEventListener("click", function () {
      if (!isAnswer(state.offeredAt, Date.now())) {
        return;
      }
      // the address of the player, for the bar of Safari
      var done = function () {
        offerCopy.textContent = state.text.install_copied;
      };
      var shown = function () {
        state.address = folder;
        renderApp();
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(folder).then(done, shown);
      } else {
        shown();
      }
    });
    offer.addEventListener("close", function () {
      // put away by a key, or by the way back of a phone: not now
      if (state.offer) {
        state.offer = false;
        renderApp();
      }
    });
    askYes.addEventListener("click", function () {
      if (!isAnswer(state.askedAt, Date.now())) {
        return;
      }
      if (state.told || state.tellBusy) {
        closeAsk();
        return;
      }
      // the sheet stays and says what comes of it
      state.asking = true;
      askYes.disabled = true;
      askNo.disabled = true;
      // in this very touch: a browser lets a page ask only then
      switchTell();
    });
    askNo.addEventListener("click", function () {
      if (isAnswer(state.askedAt, Date.now())) {
        closeAsk();
      }
    });
    ask.addEventListener("close", function () {
      // put away by a key: what comes of a yes is said beside the switch
      state.asking = false;
      state.askedAt = 0;
    });
    if (appUrl && alone) {
      window.addEventListener("beforeinstallprompt", function (event) {
        // the question waits until the listener asks for it
        event.preventDefault();
        state.installer = event;
        state.hint = "";
        // The page asks once in an opening: who came to install, and on a
        // phone or a tablet everybody.  A browser lets a page ask only
        // right after a touch of that very page, so the button of the
        // page is that touch.  Who came to install and touched the page a
        // moment ago is asked by the browser at once.
        var cameFor = state.came;
        var asks = cameFor || state.invite;
        state.came = false;
        state.invite = false;
        if (cameFor && navigator.userActivation && navigator.userActivation.isActive) {
          askToInstall();
          return;
        }
        if (asks) {
          state.offer = true;
        }
        renderApp();
      });
      window.addEventListener("appinstalled", function () {
        state.installedNow = true;
        state.installer = null;
        state.hint = "";
        state.came = false;
        state.invite = false;
        state.offer = false;
        renderApp();
      });
    }
    if (kept) {
      // marked in another window of this browser: the same list here
      window.addEventListener("storage", function (event) {
        if (event.key === heardAs) {
          // listened to in another window of this browser: the rows say it here
          state.heard = heardFrom(event.newValue);
          wearAllHeard();
          return;
        }
        if (event.key !== keptAs) {
          return;
        }
        state.favourites = favouritesFrom(event.newValue);
        nameFavourites(state.programme && state.programme.shows);
        marksChanged();
        renderMessage();
        renderList();
      });
    }
    if (alone && canTell) {
      lookForWorker();
    }
    if (pushKey && canTell) {
      // A message of the station was touched while the player is open:
      // its worker says where to go.  The episode is news to the page as
      // well, so the programme is asked for first.
      navigator.serviceWorker.addEventListener("message", function (event) {
        var said = event.data || {};
        var hash = String(said.hash || "");
        if (said.rastarewind !== "go" || parseHash(hash).episode === null) {
          return;
        }
        refresh().then(function () {
          if (window.location.hash === hash) {
            followHash();
          } else {
            window.location.hash = hash;
          }
        });
      });
      document.addEventListener("visibilitychange", function () {
        if (document.hidden && state.tellTimer) {
          // put away before the service heard of the new marks: said now
          tellMarks(true);
        }
      });
    }
    window.addEventListener("hashchange", followHash);
    function followHash() {
      var asked = parseHash(window.location.hash);
      if (asked.episode === null || !state.loaded) {
        return;
      }
      // somebody followed a link in the open page: that is a wish to listen
      if (asked.episode !== state.currentId) {
        var wanted = state.byId[asked.episode];
        if (only && wanted && !inSight(wanted)) {
          // the player of one show plays nothing of another
          return;
        }
        if (wanted && !inSight(wanted)) {
          // not in what the list shows: back to the days, where it can be seen
          state.view = VIEWS[0];
          hushTell();
          renderChrome();
        }
        select(asked.episode, asked.t || 0, leads);
      } else {
        if (asked.t !== null && Math.abs(asked.t - momentNow()) > 2) {
          seekTo(asked.t);
        }
        if (leads && state.source && !state.wantPlay) {
          startPlaying();
        }
      }
    }
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && Date.now() - state.lastRefresh > AWAITING_MS) {
        refresh();
      }
      if (document.hidden) {
        // put away, perhaps for good: the place in what plays is kept
        keepHeard();
      }
    });
    window.addEventListener("pagehide", keepHeard);
    window.setInterval(function () {
      watch();
      turn();
      sleepDue();
      renderSleep();
    }, 2000);
    window.setInterval(function () {
      var due = state.awaiting ? AWAITING_MS : REFRESH_MS;
      if ((state.awaiting || !document.hidden) && Date.now() - state.lastRefresh >= due - 1000) {
        refresh();
      }
    }, AWAITING_MS / 2);

    // ---- go -----------------------------------------------------------------

    if (installed()) {
      // inside the app there is nothing to install
      state.came = false;
      state.invite = false;
    } else if (handheld === "ios" && (state.came || state.invite)) {
      // an iPhone never hands over a question to ask with: the page asks
      // at once, and says the way of that browser
      state.came = false;
      state.invite = false;
      state.offer = true;
    }
    renderTexts();
    renderControls();
    renderPlayer();
    renderMessage();
    refresh().then(function (ok) {
      var asked = parseHash(window.location.hash);
      if (ok && linkedShow) {
        // a link to a show: it is opened, where something of it is online
        // (a show the station keeps out of the view of the shows is not)
        var known = shownShows().some(function (entry) {
          return entry.key === linkedShow && entry.list !== "none";
        });
        if (known) {
          state.view = "shows";
          state.show = linkedShow;
          if (showsNext()) {
            loadUpcoming();
          }
          renderView();
        }
      }
      if (ok && asked.episode !== null) {
        var named = state.byId[asked.episode];
        if (only && named && !inSight(named)) {
          // the player of one show plays nothing of another
          return;
        }
        // A link starts what it names, where the browser lets a page play
        // without a click; where it does not, the episode waits as before
        // (startPlaying).  Not when the page was only loaded again: then
        // the episode waits where the listener stopped in it.
        var linked = byLink(openedHow());
        var from = asked.t || 0;
        if (!linked && named) {
          from = goesOnAt(named) || from;
        }
        if (!select(asked.episode, from, leads && linked)) {
          state.notice = state.text.gone;
          renderMessage();
        }
      } else if (ok) {
        takeUp();
      }
    });

    return { state: state, audio: audio, refresh: refresh, select: select, seekTo: seekTo };
  }

  window.RastaRewind = { core: core, start: start };

  function begin() {
    // the page of the player itself; on another website embed.js starts it
    var root = document.getElementById("rastarewind");
    if (root && root.hasAttribute("data-programme") && !window.RastaRewind.player) {
      window.RastaRewind.player = start(root);
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", begin);
  } else {
    begin();
  }
})();
