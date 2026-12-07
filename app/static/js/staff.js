/* Staff dashboard (Step 19 & Step 23): students on hold at MY office, student lookup, sign-off / hold actions, and slip verification.
   Every permission rule lives in the API. This page only calls it and shows what comes back. */
(function () {
  "use strict";
  var PAGE_SIZE = 10;
  var STUDENT_ID = /^\d{4}-\d{5}$/;
  var MAX_REASON = 200;

  var state = {user: null, office: null, officeName: "", page: 1, current: null, action: null, busy: false};

  function byId(id) { return document.getElementById(id); }
  function show(id) { byId(id).classList.remove("d-none"); }
  function hide(id) { byId(id).classList.add("d-none"); }
  function say(id, message) { var box = byId(id); box.textContent = message; box.classList.remove("d-none"); }

  function goToLogin() { Hub.clearToken(); window.location.replace("/login"); }

  /* ----- the list of students on hold at my office ----- */

  function loadHolds() {
    hide("holds-error");
    var url = "/api/clearance?hold_office=" + encodeURIComponent(state.office) + "&page=" + state.page + "&size=" + PAGE_SIZE;
    return Hub.request("GET", url).then(function (result) {
      if (result.status === 401) { goToLogin(); return; }
      if (result.status !== 200 || !result.data) { say("holds-error", Hub.errorMessage(result)); return; }
      var data = result.data;
      var pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
      if (data.items.length === 0 && state.page > 1) { state.page = pages; return loadHolds(); }   // the last page emptied out
      renderHolds(data, pages);
    });
  }

  function renderHolds(data, pages) {
    var body = byId("holds-body");
    var template = byId("hold-row-template");
    HubView.clearChildren(body);
    data.items.forEach(function (item) {
      var row = template.content.cloneNode(true);
      var mine = null;
      item.holds.forEach(function (hold) { if (hold.office_code === state.office) { mine = hold; } });
      row.querySelector(".hr-id").textContent = item.student_id;
      row.querySelector(".hr-name").textContent = item.name;
      row.querySelector(".hr-reason").textContent = mine && mine.reason ? mine.reason : "On hold";
      row.querySelector(".hr-open").addEventListener("click", function () { openStudent(item.student_id); });
      body.appendChild(row);
    });
    byId("holds-count").textContent = data.total + (data.total === 1 ? " student is" : " students are") + " on hold at " + state.officeName;
    byId("holds-empty").classList.toggle("d-none", data.items.length !== 0);
    byId("holds-table").classList.toggle("d-none", data.items.length === 0);
    byId("holds-page").textContent = "Page " + data.page + " of " + pages;
    byId("holds-prev").disabled = data.page <= 1;
    byId("holds-next").disabled = data.page >= pages;
  }

  /* ----- one student ----- */

  function openStudent(studentId) {
    hide("lookup-error");
    closeAction();
    hide("action-success");
    return Hub.request("GET", "/api/clearance/" + encodeURIComponent(studentId)).then(function (result) {
      if (result.status === 401) { goToLogin(); return; }
      if (result.status === 200 && result.data) { renderStudent(result.data); return; }
      hide("student-panel");
      say("lookup-error", Hub.errorMessage(result));
    });
  }

  function mineOf(data) {
    var found = null;
    data.offices.forEach(function (office) { if (office.office_code === state.office) { found = office; } });
    return found;
  }

  function renderStudent(data) {
    state.current = data;
    byId("sp-title").textContent = data.name;
    byId("sp-sub").textContent = data.student_id + " - " + data.program_code + ", year " + data.year_level;
    HubView.setBadge(byId("sp-badge"), data.overall_status, false);

    var list = byId("sp-cards");
    HubView.clearChildren(list);
    var template = byId("office-card-template");
    data.offices.forEach(function (office) {
      var card = HubView.renderOffice(office, template);
      if (office.office_code === state.office) { card.querySelector(".office-card").classList.add("office-mine"); }
      list.appendChild(card);
    });

    var mine = mineOf(data);
    byId("actions-title").textContent = "Your office: " + state.officeName;
    byId("btn-signoff").disabled = !!mine && mine.status === "CLEARED" && mine.has_record;
    byId("btn-hold").textContent = mine && mine.status === "HOLD" ? "Change hold reason" : "Place hold";
    show("student-panel");
  }

  /* ----- sign off / place hold (asks for confirmation first) ----- */

  function openAction(kind) {
    if (!state.current) { return; }
    state.action = kind;
    hide("action-error");
    hide("action-success");
    var who = state.current.name + " (" + state.current.student_id + ")";
    if (kind === "signoff") {
      byId("action-text").textContent = "Sign off " + who + " at " + state.officeName + "? This is recorded in the audit log under your name, " +
        "and nightly imports will not overwrite it.";
      hide("reason-group");
    } else {
      byId("action-text").textContent = "Place a hold on " + who + " at " + state.officeName + ". The student will see this reason.";
      byId("hold-reason").value = "";
      show("reason-group");
    }
    show("action-panel");
    (kind === "hold" ? byId("hold-reason") : byId("action-confirm")).focus();
  }

  function closeAction() { state.action = null; hide("action-panel"); hide("action-error"); }

  function setBusy(busy) {
    state.busy = busy;
    byId("action-confirm").disabled = busy;
    byId("action-cancel").disabled = busy;
  }

  function submitAction() {
    if (state.busy || !state.action || !state.current) { return; }
    hide("action-error");
    var id = encodeURIComponent(state.current.student_id);
    var path = "/api/clearance/" + id + "/" + encodeURIComponent(state.office) + "/" + state.action;
    var body = {};
    if (state.action === "hold") {
      var reason = byId("hold-reason").value.replace(/\s+/g, " ").trim();
      if (reason.length < 1 || reason.length > MAX_REASON) {
        say("action-error", "Enter a reason of 1 to " + MAX_REASON + " characters.");
        byId("hold-reason").focus();
        return;
      }
      body = {reason: reason};
    }
    var kind = state.action;
    setBusy(true);
    Hub.request("POST", path, body).then(function (result) {
      setBusy(false);
      if (result.status === 401) { goToLogin(); return; }
      if (result.status === 200 && result.data) {
        closeAction();
        renderStudent(result.data);
        say("action-success", (kind === "signoff" ? "Signed off at " : "Hold placed at ") + state.officeName + ". Saved and recorded in the audit log.");
        loadHolds();
        return;
      }
      say("action-error", Hub.errorMessage(result));
    });
  }

  /* ----- clearance slip verification (Step 23, R15) ----- */

  function verifySlip(event) {
    event.preventDefault();
    var box = byId("verify-slip-result");
    var heading = byId("verify-slip-heading");
    var detail = byId("verify-slip-detail");
    var token = byId("verify-slip-token").value.trim();
    if (!token) {
      box.className = "alert alert-danger mt-3 mb-0";
      heading.textContent = "Verification failed";
      detail.textContent = "Paste a signed clearance slip token first.";
      return;
    }

    var btn = byId("verify-slip-btn");
    btn.disabled = true;
    Hub.request("POST", "/api/slip/verify", {token: token}).then(function (result) {
      btn.disabled = false;
      if (result.status === 401) { goToLogin(); return; }
      if (result.status === 200 && result.data) {
        var d = result.data;
        box.className = d.valid ? "alert alert-success mt-3 mb-0" : "alert alert-danger mt-3 mb-0";
        heading.textContent = d.valid
          ? "VALID CLEARANCE SLIP (" + d.short_code + ")"
          : "NOT CLEARED / HOLD PLACED (" + d.short_code + ")";
        detail.textContent = d.name + " (" + d.student_id + ", " + d.program_code + " year " + d.year_level + ") — " + d.message;
        return;
      }
      box.className = "alert alert-danger mt-3 mb-0";
      heading.textContent = "Invalid or expired slip";
      detail.textContent = Hub.errorMessage(result);
    });
  }

  /* ----- start ----- */

  function start(user) {
    state.user = user;
    state.office = user.office_code;
    state.officeName = HubView.OFFICES[user.office_code] || user.office_code;
    byId("staff-title").textContent = state.officeName + " office";
    byId("staff-sub").textContent = "Signed in as " + user.username + ". You can look up any student and act on " + state.officeName + " only.";

    byId("lookup-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var value = byId("lookup-id").value.trim();
      if (!STUDENT_ID.test(value)) {
        hide("student-panel");
        say("lookup-error", "Student number must look like 2026-12345.");
        return;
      }
      openStudent(value);
    });
    byId("verify-slip-form").addEventListener("submit", verifySlip);
    byId("holds-prev").addEventListener("click", function () { if (state.page > 1) { state.page -= 1; loadHolds(); } });
    byId("holds-next").addEventListener("click", function () { state.page += 1; loadHolds(); });
    byId("holds-refresh").addEventListener("click", loadHolds);
    byId("btn-signoff").addEventListener("click", function () { openAction("signoff"); });
    byId("btn-hold").addEventListener("click", function () { openAction("hold"); });
    byId("action-confirm").addEventListener("click", submitAction);
    byId("action-cancel").addEventListener("click", closeAction);

    show("staff-dashboard");
    loadHolds();
  }

  window.HubStaff = {start: start};
})();