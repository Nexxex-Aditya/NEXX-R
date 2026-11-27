/* NEXX-R API client for the workspace UI.
   Talks to the FastAPI backend (nexxr serve) with the org security key.
   Pages call these helpers and fall back to their built-in sample data when the
   backend is unreachable or no key is stored, so the UI is always presentable. */
(function () {
  function ls(get, k, v) {
    try { return get ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch (e) { return null; }
  }
  var BASE = ls(true, "nexxr-api") || "http://127.0.0.1:8787";

  function key() { return ls(true, "nexxr-key") || ""; }

  async function get(path) {
    var res = await fetch(BASE + path, {
      headers: key() ? { Authorization: "Bearer " + key() } : {},
      mode: "cors",
    });
    if (!res.ok) { var err = new Error("HTTP " + res.status); err.status = res.status; throw err; }
    return res.json();
  }

  // Update the shared connection pill (an element with id="conn"), if present.
  function setConn(state) {
    var el = document.getElementById("conn");
    if (!el) return;
    if (state === "live") { el.className = "badge badge--ok"; el.innerHTML = '<span class="dot"></span>live data'; }
    else if (state === "offline") { el.className = "badge badge--warn"; el.innerHTML = '<span class="dot"></span>sample data'; }
    else if (state === "representative") { el.className = "badge"; el.innerHTML = '<span class="dot"></span>representative'; }
    else { el.className = "badge"; el.innerHTML = '<span class="dot"></span>connecting'; }
  }

  window.NEXXR = {
    base: BASE,
    key: key,
    setKey: function (k) { ls(false, "nexxr-key", k); },
    clearKey: function () { try { localStorage.removeItem("nexxr-key"); } catch (e) {} },
    get: get,
    me: function () { return get("/me"); },
    overview: function () { return get("/overview"); },
    runs: function () { return get("/runs"); },
    sandboxes: function () { return get("/sandboxes"); },
    artifacts: function () { return get("/artifacts"); },
    report: function (id) { return get("/runs/" + id + "/report"); },
    setConn: setConn,
  };
})();
