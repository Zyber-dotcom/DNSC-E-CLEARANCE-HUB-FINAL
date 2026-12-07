/* Drawing helpers shared by the student and staff dashboards: badges, office cards, times. Text only, never HTML. */
(function () {
  "use strict";
  var OFFICES = {LIBRARY: "Library", ACCOUNTING: "Accounting / Cashier", STUDENT_AFFAIRS: "Student Affairs"};

  /* '2026-11-23T00:00:00Z' -> the reader's own local date and time. */
  function formatTime(iso) {
    var moment = new Date(iso);
    return isNaN(moment.getTime()) ? String(iso) : moment.toLocaleString([], {dateStyle: "medium", timeStyle: "short"});
  }

  function setBadge(element, status, small) {
    // Swap only the status classes, so classes the page put on the element (like office-status) stay.
    element.classList.remove("status-cleared", "status-hold", "status-unknown");
    element.classList.add("status-badge", status === "CLEARED" ? "status-cleared" : status === "HOLD" ? "status-hold" : "status-unknown");
    element.classList.toggle("status-badge-sm", !!small);
    element.textContent = status === "CLEARED" ? "CLEARED" : status === "HOLD" ? "ON HOLD" : String(status);
  }

  function updatedText(office) {
    if (!office.has_record) { return "No record on file yet"; }
    var who = office.source === "MANUAL" ? "Updated by office staff" : "Imported from the office's records";
    return who + " - " + formatTime(office.updated_at);
  }

  /* One office card, copied from the page's <template>. */
  function renderOffice(office, template) {
    var card = template.content.cloneNode(true);
    var cleared = office.status === "CLEARED";
    var box = card.querySelector(".office-card");
    box.classList.add(cleared ? "office-cleared" : "office-hold");
    box.setAttribute("data-office", office.office_code);
    card.querySelector(".office-name").textContent = office.office_name;
    setBadge(card.querySelector(".office-status"), office.status, true);
    card.querySelector(".office-reason").textContent = cleared ? "Nothing owed to this office." : (office.reason || "On hold.");
    card.querySelector(".office-updated").textContent = updatedText(office);
    return card;
  }

  /* '2026-12-09' -> 'Wednesday, December 9, 2026'. Built from the parts, so the reader's time zone cannot shift the date. */
  function formatDay(iso, short) {
    var parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso));
    if (!parts) { return String(iso); }
    var day = new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]));
    return day.toLocaleDateString([], short ? {weekday: "short", month: "short", day: "numeric"}
                                            : {weekday: "long", year: "numeric", month: "long", day: "numeric"});
  }

  function workingDays(count) { return count + (count === 1 ? " working day" : " working days"); }

  /* The clearance deadline card (R6), from GET /api/deadline. */
  function renderDeadline(data) {
    var badge = document.getElementById("deadline-badge");
    var text, kind;
    if (data.status === "OPEN") {
      text = workingDays(data.working_days_remaining) + " left";
      kind = data.working_days_remaining <= 3 ? "status-warning" : "status-cleared";
    } else if (data.status === "DUE_TODAY") {
      text = "Due today"; kind = "status-hold";
    } else if (data.status === "PAST_DUE") {
      text = "Past due by " + workingDays(data.working_days_overdue); kind = "status-hold";
    } else {
      text = "Opens " + formatDay(data.start_date, true); kind = "status-unknown";
    }
    badge.classList.remove("status-cleared", "status-hold", "status-warning", "status-unknown");
    badge.classList.add("status-badge", kind);
    badge.textContent = text;

    document.getElementById("deadline-label").textContent = data.label + " - deadline";
    document.getElementById("deadline-date").textContent = formatDay(data.deadline_date);
    var note = data.note;
    if (data.skipped_holidays.length) {
      note += " Skipped for this deadline: " + data.skipped_holidays.map(function (h) { return formatDay(h.date, true) + " " + h.name; }).join("; ") + ".";
    }
    document.getElementById("deadline-note").textContent = note;
    var warning = document.getElementById("deadline-warning");
    warning.textContent = data.warnings.join(" ");
    warning.classList.toggle("d-none", data.warnings.length === 0);
    document.getElementById("deadline-card").classList.remove("d-none");
  }

  function clearChildren(element) { while (element.firstChild) { element.removeChild(element.firstChild); } }

  window.HubView = {OFFICES: OFFICES, formatTime: formatTime, setBadge: setBadge, updatedText: updatedText,
                    renderOffice: renderOffice, clearChildren: clearChildren,
                    formatDay: formatDay, renderDeadline: renderDeadline};
})();