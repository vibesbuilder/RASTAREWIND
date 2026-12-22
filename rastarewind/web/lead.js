/*
 * RASTAREWIND: the way from the card of an episode on to the player.
 *
 * A card is a small page that says what a link leads to - the show, the
 * day, a picture - for a messenger that shows links as cards.  Such a
 * program runs no script; a browser does, and is led on at once: to the
 * player, at the episode the card names (data-episode) and at the moment
 * the link carries after "#t=".  The card takes no place in the history of
 * the browser.
 *
 * Opened inside the app of the station, the way leads to where the app
 * starts (data-app), so that the player wears what the app wears.
 */
(function () {
  "use strict";

  var own = document.currentScript;
  var episode = own ? own.getAttribute("data-episode") : "";
  if (!/^\d{1,12}$/.test(episode || "")) {
    return;
  }
  var moment = /^#t=(\d{1,12})$/.exec(window.location.hash);
  var start = "./";
  var app = own.getAttribute("data-app") || "";
  var asApp =
    window.navigator.standalone === true ||
    (typeof window.matchMedia === "function" &&
      window.matchMedia("(display-mode: standalone)").matches);
  // only what this program writes there
  if (asApp && /^\.\/\?layout=[a-z]{1,20}$/.test(app)) {
    start = app;
  }
  // the card lies one folder below the player
  window.location.replace("." + start + "#e=" + episode + "&t=" + (moment ? moment[1] : "0"));
})();
