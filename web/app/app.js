/* NEXX-R workspace shell behaviour: theme, mobile nav, search shortcut.
   Theme key is shared with the public site so the preference carries across both. */
(function () {
  var root = document.documentElement, KEY = "nexxr-theme";
  try { var s = localStorage.getItem(KEY); if (s) root.setAttribute("data-theme", s); } catch (e) {}

  function app() { return document.querySelector(".app"); }

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-theme-toggle]")) {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem(KEY, next); } catch (_) {}
      return;
    }
    if (e.target.closest("[data-menu]")) { var a = app(); if (a) a.classList.toggle("nav-open"); return; }
    if (e.target.closest(".scrim") || e.target.closest(".sidebar .nav-item")) {
      var b = app(); if (b) b.classList.remove("nav-open");
    }
  });

  document.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
      var inp = document.querySelector(".search input"); if (inp) { e.preventDefault(); inp.focus(); }
    }
    if (e.key === "Escape") { var a = app(); if (a) a.classList.remove("nav-open"); }
  });
})();
