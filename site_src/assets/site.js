/* Runs on every page: remembers the language, and makes "back to the list"
   return to the list as the reader left it. */
(function () {
  "use strict";
  var lang = document.documentElement.lang;
  try { localStorage.setItem("ott-lang", lang); } catch (e) { /* private mode: nothing to remember */ }

  var back = document.querySelector("[data-back]");
  if (back) {
    back.addEventListener("click", function (event) {
      var from = document.referrer ? new URL(document.referrer) : null;
      var list = new URL(back.getAttribute("href"), location.href);
      if (from && from.origin === location.origin && from.pathname === list.pathname && history.length > 1) {
        event.preventDefault();
        history.back();
      }
    });
  }
})();
