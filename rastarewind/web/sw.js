/*
 * RASTAREWIND - the worker of the player.
 *
 * A browser runs it for one thing: to show the messages of the station - a
 * new episode of a show the listener has marked can be listened to - and to
 * open the player at that episode when such a message is touched.  It is
 * there only where a listener has switched messages on.
 *
 * It answers no request of the page and keeps nothing: the page comes from
 * the network as it does without it.
 */
(function () {
  "use strict";

  var WORDS = {
    en: {
      title: "Listen again",
      fresh: "New episode online: {when}",
      news: "A new episode of your favourites is online.",
      welcome: "Notifications are switched on.",
      test: "Notifications work on this device."
    },
    de: {
      title: "Nachhören",
      fresh: "Neue Episode online: {when}",
      news: "Eine neue Episode deiner Favoriten ist online.",
      welcome: "Die Benachrichtigungen sind eingeschaltet.",
      test: "Die Benachrichtigungen funktionieren auf diesem Gerät."
    }
  };

  function pad(number) {
    return number < 10 ? "0" + number : String(number);
  }

  /** "Fri, Jun 5, 9:00" - the start of an episode on the clock of the station. */
  function when(starts, offsetMinutes, language) {
    var ms = Date.parse(starts);
    if (isNaN(ms)) {
      return "";
    }
    var there = new Date(ms + (typeof offsetMinutes === "number" ? offsetMinutes : 0) * 60000);
    var time = there.getUTCHours() + ":" + pad(there.getUTCMinutes());
    try {
      var day = there.toLocaleDateString(language, {
        weekday: "short",
        day: "numeric",
        month: "short",
        timeZone: "UTC"
      });
      return day + ", " + time;
    } catch (error) {
      return time;
    }
  }

  /**
   * What is shown for a message of the station: a title and what the
   * browser is told with it.  A message that cannot be read is shown all
   * the same - a browser wants every one of them shown.
   */
  function notice(said) {
    said = said && typeof said === "object" ? said : {};
    var language = Object.prototype.hasOwnProperty.call(WORDS, said.lang) ? said.lang : "en";
    var words = WORDS[language];
    var show = typeof said.show === "string" ? said.show.trim() : "";
    var at = typeof said.starts === "string" ? when(said.starts, said.offset, language) : "";
    // the first message of a device says that messages are on (and tells
    // the station that there is such a device); the one that tries says so
    var plain = said.welcome ? words.welcome : said.test ? words.test : "";
    var body = plain || (at ? words.fresh.replace("{when}", at) : words.news);
    var options = {
      body: body,
      lang: language,
      data: { url: typeof said.url === "string" ? said.url : "./" }
    };
    if (typeof said.icon === "string" && said.icon) {
      options.icon = said.icon;
    }
    if (said.welcome) {
      // switched on twice, it stands there once
      options.tag = "rastarewind-welcome";
    } else if (typeof said.id === "number") {
      // the same episode told twice stands there once
      options.tag = "rastarewind-e" + said.id;
    }
    return { title: plain ? words.title : show || words.title, options: options };
  }

  /** Where a touched message leads: into the folder of the player, never out of it. */
  function target(url, scope) {
    try {
      var asked = new URL(typeof url === "string" ? url : "./", scope);
      return asked.href.indexOf(scope) === 0 ? asked : new URL(scope);
    } catch (error) {
      return new URL(scope);
    }
  }

  self.rastarewindWorker = { notice: notice, target: target, when: when };

  if (typeof self.registration === "undefined" || typeof self.clients === "undefined") {
    // not run as a worker: a page that tries the words above
    return;
  }

  self.addEventListener("install", function () {
    self.skipWaiting();
  });

  self.addEventListener("activate", function (event) {
    event.waitUntil(self.clients.claim());
  });

  self.addEventListener("push", function (event) {
    var said = null;
    try {
      said = event.data ? event.data.json() : null;
    } catch (error) {
      said = null;
    }
    var made = notice(said);
    var scope = self.registration.scope;
    if (made.options.icon) {
      made.options.icon = target(made.options.icon, scope).href;
    }
    event.waitUntil(self.registration.showNotification(made.title, made.options));
  });

  self.addEventListener("notificationclick", function (event) {
    event.notification.close();
    var scope = self.registration.scope;
    var to = target(event.notification.data && event.notification.data.url, scope);
    event.waitUntil(
      self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (open) {
        var ours = open.filter(function (client) {
          return String(client.url).indexOf(scope) === 0;
        });
        if (!ours.length) {
          return self.clients.openWindow(to.href);
        }
        // the player is open: it goes to the episode itself
        var seen = ours.filter(function (client) {
          return client.visibilityState === "visible";
        });
        var client = seen[0] || ours[0];
        client.postMessage({ rastarewind: "go", hash: to.hash });
        return client.focus();
      })
    );
  });
})();
