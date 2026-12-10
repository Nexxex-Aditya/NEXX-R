/* Shared helpers for the scan workspace. The verdict, coverage and outcome come from the
   API; these only render them (always colour + a text label) and guard auth. */
(function () {
  if (!window.NEXXR) return;
  var E = NEXXR.esc;

  var ACCESS_MSG = {
    "requested": ["Access pending", "Your request is with the owner. Until it is approved this workspace cannot create projects, upload builds or run scans."],
    "denied": ["Access declined", "The owner declined this workspace's request. Contact the owner if you think this is a mistake."],
    "revoked": ["Access revoked", "The owner revoked this workspace's access. Its projects and results are no longer available."],
    "not requested": ["No access yet", "This workspace has not requested access to the scan workflow."],
  };

  // A workspace that is not approved sees its access status instead of the workspace.
  function accessScreen(me) {
    var box = document.querySelector(".content");
    if (!box) return;
    var m = ACCESS_MSG[me.access] || ["No access", "This workspace cannot use the scan workflow."];
    var canAsk = me.access === "requested" || me.access === "not requested";
    box.innerHTML = '<div class="page-head"><div><h1>' + E(m[0]) + '</h1><p>Workspace <span class="mono">' +
      E(me.name) + "</span> · access: <b>" + E(me.access) + "</b></p></div></div>" +
      '<div class="card" style="max-width:640px"><p style="color:var(--text-muted);font-size:0.9rem">' + E(m[1]) + "</p>" +
      (canAsk ? '<div class="field-inline" style="margin-top:14px"><label for="ar-note">What will you scan? (optional, shown to the owner)</label>' +
        '<input id="ar-note" maxlength="280" placeholder="e.g. our payments service before release" /></div>' +
        '<div style="margin-top:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">' +
        '<button class="btn btn--primary btn--sm" id="ar-send">' + (me.access === "requested" ? "Update request note" : "Request access") +
        '</button><span id="ar-msg" class="note-strip" role="status"></span></div>' : "") + "</div>";
    var send = document.getElementById("ar-send");
    if (!send) return;
    send.addEventListener("click", function () {
      var msg = document.getElementById("ar-msg");
      fetch(NEXXR.base + "/access-requests", {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + NEXXR.key() },
        body: JSON.stringify({ note: document.getElementById("ar-note").value }),
      }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) { msg.textContent = res.ok ? "Request recorded — access is " + res.j.state + "." : (res.j.detail || "Could not send the request."); })
        .catch(function () { msg.textContent = "Backend unreachable — try again shortly."; });
    });
  }

  function identify(me) {
    var n = document.getElementById("who-n");
    if (n && me.name) n.textContent = me.name;
    if (!me.owner) {   // the owner console is the owner's alone; don't offer it to others
      document.querySelectorAll('.sidebar a[href="owner.html"]').forEach(function (a) {
        var group = a.closest(".nav-group"); (group || a).style.display = "none";
      });
    }
  }

  function guard(then) {
    NEXXR.setConn("checking");
    NEXXR.me().then(function (me) {
      NEXXR.setConn("live");
      if (me) identify(me);
      if (me && me.access && me.access !== "approved") { accessScreen(me); return; }
      then(me);
    }).catch(function (e) {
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
