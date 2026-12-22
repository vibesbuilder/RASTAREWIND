/*
 * RASTAREWIND: the player as a part of a page of another website.
 *
 *   <div data-rastarewind></div>
 *   <script src="(the address of the player)/embed.js" async></script>
 *
 * Every element with that attribute becomes a player.  It lives in a shadow
 * root of the element: the style sheets of the page do not reach it, and
 * those of the player do not reach the page.  What the element holds before
 * - a link to the player, say - is what a browser without scripts shows.
 *
 * On the element, all optional: data-layout and data-scheme (otherwise what
 * the station has set), data-lang - and data-show with the name of a show,
 * for the player of that show alone.  A page that lets its visitors switch
 * between light and dark changes data-scheme, and the player follows.  The
 * font is the one of the page at the place of the element.
 *
 * The script has to be loaded from the folder of the player, as the file
 * it is: from there it takes everything else.  It touches nothing of the
 * page but the elements it was asked to fill.
 */
(function () {
  "use strict";

  var VERSION = "__VERSION__";
  var LAYOUT = "__LAYOUT__";
  var SCHEME = "__SCHEME__";
  /** for how many hours the player goes on by itself from episode to episode */
  var PLAY_ON = "__PLAY_ON__";
  /** where the app of the station starts, seen from the folder of the player; "" without one */
  var APP = "__APP__";

  var own = document.currentScript;
  if (!own || !own.src) {
    return;
  }
  var folder = new URL(".", own.src).href;

  function fileOf(name) {
    return folder + name + "?v=" + VERSION;
  }

  /** the elements of the players that wait for the script of the player */
  var waiting = [];
  var asked = false;

  function startThem() {
    var player = window.RastaRewind;
    if (!player || typeof player.start !== "function") {
      return;
    }
    while (waiting.length) {
      player.start(waiting.shift());
    }
  }

  function fetchPlayer() {
    if (window.RastaRewind && typeof window.RastaRewind.start === "function") {
      startThem();
      return;
    }
    if (asked) {
      return;
    }
    asked = true;
    var script = document.createElement("script");
    script.src = fileOf("player.js");
    script.async = true;
    script.addEventListener("load", startThem);
    document.head.appendChild(script);
  }

  function sheet(name) {
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = fileOf(name);
    return link;
  }

  function fill(host) {
    if (host.shadowRoot || typeof host.attachShadow !== "function") {
      // filled already, or a browser that cannot shield a part of a page:
      // there the element stays as the page wrote it
      return;
    }
    var shadow = host.attachShadow({ mode: "open" });
    var root = document.createElement("div");
    root.className = "rr";
    root.setAttribute("role", "region");
    root.setAttribute("data-in-page", "");
    root.setAttribute("data-programme", folder + "programme.json");
    root.setAttribute("data-layout", host.getAttribute("data-layout") || LAYOUT);
    root.setAttribute("data-scheme", host.getAttribute("data-scheme") || SCHEME);
    root.setAttribute("data-play-on", PLAY_ON);
    root.setAttribute("data-app", APP);
    if (host.getAttribute("data-lang")) {
      root.setAttribute("data-lang", host.getAttribute("data-lang"));
    }
    if (host.getAttribute("data-show")) {
      // one show alone, by its name
      root.setAttribute("data-show", host.getAttribute("data-show"));
    }
    // The font of the page, as it is at this place.  This script may run
    // before the page has its style sheets: it looks again when all of
    // them are there.
    function wearFont() {
      var family = window.getComputedStyle(host).fontFamily;
      if (family) {
        root.style.setProperty("--rr-font", family);
        root.style.setProperty("--rr-font-heading", family);
      }
    }
    wearFont();
    if (document.readyState !== "complete") {
      window.addEventListener("load", wearFont);
    }
    // nothing is shown before it has its looks
    root.hidden = true;
    var looks = sheet("player.css");
    function show() {
      root.hidden = false;
    }
    looks.addEventListener("load", show);
    looks.addEventListener("error", show);
    shadow.appendChild(looks);
    shadow.appendChild(sheet("theme.css"));
    shadow.appendChild(root);
    waiting.push(root);
    // the page switches between light and dark: it says so on its element
    if (typeof MutationObserver === "function") {
      new MutationObserver(function () {
        var asked = host.getAttribute("data-scheme");
        if (asked === "light" || asked === "dark") {
          root.setAttribute("data-scheme", asked);
        }
      }).observe(host, { attributes: true, attributeFilter: ["data-scheme"] });
    }
  }

  function fillAll() {
    var hosts = document.querySelectorAll("[data-rastarewind]");
    for (var i = 0; i < hosts.length; i += 1) {
      fill(hosts[i]);
    }
    if (waiting.length) {
      fetchPlayer();
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", fillAll);
  } else {
    fillAll();
  }
})();
