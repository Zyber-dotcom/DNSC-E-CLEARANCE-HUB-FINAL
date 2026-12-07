/* Home page. Students see their clearance dashboard (Step 18) and signed QR slip (Step 23),
   staff get theirs from staff.js (Step 19), admin from admin.js (Step 20). */
(function () {
  "use strict";
  var LABELS = {student: "Student", staff: "Office staff", admin: "Administrator"};

  function byId(id) { return document.getElementById(id); }
  function show(id) { byId(id).classList.remove("d-none"); }
  function hide(id) { byId(id).classList.add("d-none"); }

  function showError(message) {
    var box = byId("home-error");
    box.textContent = message;                     // plain text, never HTML
    box.classList.remove("d-none");
  }

  function goToLogin() { Hub.clearToken(); window.location.replace("/login"); }

  function renderSlip(slip) {
    var qrBox = byId("slip-qr");
    while (qrBox.firstChild) { qrBox.removeChild(qrBox.firstChild); }
    if (slip.qr_svg) {
      var parsed = new DOMParser().parseFromString(slip.qr_svg, "image/svg+xml");
      if (parsed.documentElement && parsed.documentElement.nodeName === "svg") {
        qrBox.appendChild(document.importNode(parsed.documentElement, true));
      }
    }
    byId("slip-code").textContent = slip.short_code;
    byId("slip-meta").textContent = "Issued " + HubView.formatTime(slip.issued_at) + " · Valid until " + HubView.formatTime(slip.expires_at);
    byId("slip-token").value = slip.token;
    byId("slip-copy-status").textContent = "";
    show("slip-card");
  }

  function loadSlip(studentId) {
    return Hub.request("GET", "/api/slip/" + encodeURIComponent(studentId)).then(function (result) {
      if (result.status === 401) { goToLogin(); return; }
      if (result.status === 200 && result.data) { renderSlip(result.data); return; }
      hide("slip-card");
    });
  }

  function renderDashboard(data) {
    byId("dash-title").textContent = data.name;
    byId("dash-sub").textContent = data.student_id + " - " + data.program_code + ", year " + data.year_level;
    HubView.setBadge(byId("overall-badge"), data.overall_status, false);

    var holds = data.holds.length;
    byId("overall-message").textContent = data.overall_status === "CLEARED"
      ? "Good news: every office has cleared you."
      : "You have " + holds + (holds === 1 ? " hold" : " holds") + ". Settle each one with the office shown below, then press Refresh to check again.";

    var list = byId("office-cards");
    var template = byId("office-card-template");
    while (list.firstChild) { list.removeChild(list.firstChild); }
    data.offices.forEach(function (office) { list.appendChild(HubView.renderOffice(office, template)); });

    byId("checked-at").textContent = "Checked " + HubView.formatTime(new Date().toISOString());
    show("student-dashboard");

    if (data.overall_status === "CLEARED") {
      loadSlip(data.student_id);
    } else {
      hide("slip-card");
    }
  }

  function loadDashboard(studentId) {
    var button = byId("refresh-button");
    button.disabled = true;
    return Hub.request("GET", "/api/clearance/" + encodeURIComponent(studentId)).then(function (result) {
      button.disabled = false;
      hide("home-error");
      if (result.status === 401) { goToLogin(); return; }
      if (result.status === 200 && result.data) { renderDashboard(result.data); return; }
      hide("student-dashboard");
      showError(Hub.errorMessage(result));
    });
  }

  function loadDeadline() {
    Hub.request("GET", "/api/deadline").then(function (result) {
      if (result.status === 200 && result.data) { HubView.renderDeadline(result.data); }
    });
  }

  byId("logout-button").addEventListener("click", function () {
    // Tell the server to end the session, then forget the token whatever the answer was.
    Hub.request("POST", "/api/logout").then(goToLogin);
  });

  if (!Hub.getToken()) { goToLogin(); return; }

  Hub.request("GET", "/api/me").then(function (result) {
    hide("home-loading");
    if (result.status === 401) { goToLogin(); return; }
    if (result.status !== 200 || !result.data) { showError(Hub.errorMessage(result)); return; }

    var user = result.data;
    var role = LABELS[user.role] || user.role;
    byId("whoami").textContent = user.username + " (" + role + ")";
    show("logout-button");
    loadDeadline();                      // the same deadline card for every role; if it fails the rest of the page still works

    if (user.role === "student") {
      byId("refresh-button").addEventListener("click", function () { loadDashboard(user.student_id); });
      byId("slip-copy").addEventListener("click", function () {
        var field = byId("slip-token");
        field.select();
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(field.value).then(function () {
            byId("slip-copy-status").textContent = "Signed token copied to clipboard.";
          });
        } else {
          byId("slip-copy-status").textContent = "Token selected. Press Ctrl+C to copy.";
        }
      });
      byId("slip-print").addEventListener("click", function () { window.print(); });
      loadDashboard(user.student_id);
      return;
    }
    if (user.role === "staff") { HubStaff.start(user); return; }
    if (user.role === "admin") { HubAdmin.start(user); return; }
    byId("welcome").textContent = "Welcome, " + user.username;      // a role with no dashboard of its own
    byId("role-line").textContent = role;
    byId("coming-soon").textContent = "There is nothing to show for this account yet.";
    show("home-content");
  });
})();