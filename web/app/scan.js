/* Shared helpers for the scan workspace. The verdict, coverage and outcome come from the
   API; these only render them (always colour + a text label) and guard auth. */
(function () {
  if (!window.NEXXR) return;
  var E = NEXXR.esc;

  function guard(then) {
    NEXXR.setConn("checking");
    NEXXR.me().then(function (me) { NEXXR.setConn("live"); then(me); })
      .catch(function (e) {
        if (e && e.status === 401) { window.location.href = "login.html"; return; }
        NEXXR.setConn("offline"); then(null);   // backend unreachable: pages show an explicit error state
      });
  }

  var VEXPL = {
    PASS: "All required checks completed and passed.",
    FAIL: "A required check found a verified high-severity issue.",
    INSUFFICIENT: "A required check did not complete, so coverage is incomplete — this is not a pass.",
  };
  function vclass(v) { return v === "PASS" ? "pass" : v === "FAIL" ? "fail" : "insufficient"; }

  function vchip(v) {
    if (!v) return '<span class="vchip vchip--none">— none</span>';
    return '<span class="vchip vchip--' + vclass(v) + '">' + E(v) + "</span>";
  }

  function verdictBanner(v, coverageText) {
    var mark = v === "PASS" ? "PASS" : v === "FAIL" ? "FAIL" : "INCL";
    var sub = (VEXPL[v] || "") + (coverageText ? " " + coverageText : "");
    return '<div class="verdict verdict--' + vclass(v) + '"><div class="mark">' +
      (v === "PASS" ? "OK" : v === "FAIL" ? "NO" : "?") + "</div><div>" +
      '<div class="label">' + E(v) + '</div><div class="explain">' + E(sub) + "</div></div></div>";
  }

  function coverageHtml(done, req) {
    var pct = req ? Math.round((done / req) * 100) : 0, full = done === req && req > 0;
    return '<div class="coverage"><div class="cov-top"><span class="cov-text">' + done +
      " of " + req + ' required checks completed</span><span class="cov-sub">' +
      (full ? "full coverage" : "INCOMPLETE COVERAGE") + "</span></div>" +
      '<div class="cov-bar' + (full ? " full" : "") + '"><div class="done" style="width:' + pct + '%"></div></div></div>';
  }

  function ocChip(o) { return '<span class="oc oc--' + E(o) + '">' + E(o) + "</span>"; }

  var CS = { fixed: "fixed", present: "still present", new: "new", could_not_verify: "could not verify" };
  function csChip(s) { return '<span class="cs cs--' + E(s) + '">' + E(CS[s] || s) + "</span>"; }

  function sev(s) { return '<span class="sev sev-' + (/(critical|high|medium|low|info)/.test(s) ? s : "info") + '">' + E(s) + "</span>"; }

  function fmtAgo(ts) {
    if (!ts) return "—";
    var s = Math.max(0, Math.floor(Date.now() / 1000 - ts));
    if (s < 60) return s + "s ago";
    if (s < 3600) return Math.floor(s / 60) + "m ago";
    if (s < 86400) return Math.floor(s / 3600) + "h ago";
    return Math.floor(s / 86400) + "d ago";
  }

  function qs(name) { return new URLSearchParams(location.search).get(name); }

  function download(name, obj) {
    try {
      var blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
      var url = URL.createObjectURL(blob), a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    } catch (e) {}
  }

  window.SCAN = {
    guard: guard, vchip: vchip, verdictBanner: verdictBanner, coverageHtml: coverageHtml,
    ocChip: ocChip, csChip: csChip, sev: sev, fmtAgo: fmtAgo, qs: qs, download: download, E: E,
  };
})();
