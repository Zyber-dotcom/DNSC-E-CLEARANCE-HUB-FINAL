/* Admin dashboard (Step 20 & Step 22): summary numbers, Registrar report downloads, and read-only tables.
   Admins cannot sign off or place holds (separation of duties), so there are no action buttons here at all.
   Every table is the same machine: a list of column names, a way to turn one API item into cells, and optional filters. */
(function () {
  "use strict";
  var PAGE_SIZE = 15;
  var OFFICE_OPTIONS = [["", "Any"], ["LIBRARY", "Library"], ["ACCOUNTING", "Accounting / Cashier"], ["STUDENT_AFFAIRS", "Student Affairs"]];

  function when(iso) { return HubView.formatTime(iso); }
  function bold(text, cls) { return [text, cls]; }          // a cell with a style class

  var TABS = [
    {id: "students", label: "All students", path: "/api/clearance",
     filters: [{name: "status", label: "Status", options: [["", "Any"], ["HOLD", "On hold"], ["CLEARED", "Cleared"]]},
               {name: "hold_office", label: "Hold at office", options: OFFICE_OPTIONS}],
     columns: ["Student no.", "Name", "Program", "Registrar", "Overall", "Holds at"],
     row: function (i) {
       return [i.student_id, i.name, i.program_code + ", year " + i.year_level, i.registrar_status,
               i.overall_status === "HOLD" ? bold("ON HOLD", "fw-bold text-danger") : bold("CLEARED", "fw-bold text-success"),
               i.holds.map(function (h) { return h.office_name; }).join(", ") || "-"];
     }},
    {id: "imports", label: "Import history", path: "/api/imports",
     filters: [{name: "source", label: "Source", options: [["", "Any"], ["LIBRARY", "Library"], ["ACCOUNTING", "Accounting"]]}],
     columns: ["Batch", "Source", "File", "Records", "Accepted", "Rejected", "Imported", "SHA-256"],
     row: function (i) {
       return [String(i.batch_id), i.source, i.file_name, String(i.total_records), String(i.accepted_count),
               i.rejected_count > 0 ? bold(String(i.rejected_count), "fw-bold text-warning-emphasis") : String(i.rejected_count),
               when(i.imported_at), i.file_sha256.slice(0, 12) + "..."];
     }},
    {id: "rejects", label: "Rejected records", path: "/api/rejects",
     filters: [{name: "batch_id", label: "Batch number", placeholder: "e.g. 3"}],
     columns: ["Batch", "Row", "Why it was refused", "Raw row", "Logged"],
     row: function (i) {
       var raw = String(i.raw_data || "");
       return [String(i.batch_id), i.row_ref, i.reason, raw.length > 80 ? raw.slice(0, 80) + "..." : raw, when(i.logged_at)];
     }},
    {id: "audit", label: "Audit log", path: "/api/audit",
     filters: [{name: "action", label: "Action", placeholder: "e.g. SIGNOFF"},
               {name: "student_id", label: "Student no.", placeholder: "2026-12345"},
               {name: "office_code", label: "Office", options: OFFICE_OPTIONS}],
     columns: ["When", "Who", "Action", "Student", "Office", "Detail"],
     row: function (i) {
       return [when(i.created_at), i.username || "(unknown)", i.action, i.student_id || "-", i.office_code || "-", i.detail || ""];
     }}
  ];

  var state = {tab: TABS[0], page: 1};

  function byId(id) { return document.getElementById(id); }
  function show(id) { byId(id).classList.remove("d-none"); }
  function hide(id) { byId(id).classList.add("d-none"); }
  function say(id, message) { var box = byId(id); box.textContent = message; box.classList.remove("d-none"); }
  function goToLogin() { Hub.clearToken(); window.location.replace("/login"); }

  function make(tag, className, text) {
    var element = document.createElement(tag);
    if (className) { element.className = className; }
    if (text !== undefined) { element.textContent = text; }   // text only, never HTML
    return element;
  }

  /* ----- summary numbers ----- */

  function loadSummary() {
    return Hub.request("GET", "/api/summary").then(function (result) {
      if (result.status === 401) { goToLogin(); return; }
      if (result.status !== 200 || !result.data) { return; }
      var data = result.data;
      var tiles = [["Students", data.students], ["Cleared", data.cleared], ["On hold", data.hold]];
      Object.keys(data.holds_by_office).forEach(function (code) {
        tiles.push(["Holds: " + (HubView.OFFICES[code] || code), data.holds_by_office[code]]);
      });
      var row = byId("admin-summary");
      HubView.clearChildren(row);
      tiles.forEach(function (tile) {
        var col = make("div", "col-6 col-md-4 col-lg");
        var box = make("div", "summary-tile");
        box.appendChild(make("div", "summary-number", String(tile[1])));
        box.appendChild(make("div", "summary-label", tile[0]));
        col.appendChild(box);
        row.appendChild(col);
      });
    });
  }

  /* ----- Registrar reports (Step 22, R10 & R16) ----- */

  function filenameFromHeader(header, fallback) {
    if (!header) { return fallback; }
    var match = /filename="([^"]+)"/.exec(header);
    return match ? match[1] : fallback;
  }

  function downloadReport(format) {
    hide("report-error");
    say("report-message", "Preparing " + format.toUpperCase() + " report...");

    var status = byId("report-status").value.trim();
    var masked = byId("report-masked").value.trim() || "true";
    var parts = ["format=" + encodeURIComponent(format), "masked=" + encodeURIComponent(masked)];
    if (status !== "") { parts.push("status=" + encodeURIComponent(status)); }

    var token = Hub.getToken();
    return fetch("/api/reports/registrar?" + parts.join("&"), {
      method: "GET",
      headers: token ? {Authorization: "Bearer " + token} : {}
    }).then(function (response) {
      if (response.status === 401) { goToLogin(); return null; }
      if (!response.ok) {
        return response.json().catch(function () { return null; }).then(function (data) {
          hide("report-message");
          say("report-error", (data && data.error && data.error.message) || "Could not download the report.");
          return null;
        });
      }
      var filename = filenameFromHeader(
        response.headers.get("Content-Disposition"),
        "registrar_clearance_report." + format
      );
      return response.blob().then(function (blob) {
        var url = URL.createObjectURL(blob);
        var link = document.createElement("a");
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
        say("report-message", "Downloaded " + filename + ".");
      });
    }).catch(function () {
      hide("report-message");
      say("report-error", "Could not reach the server to download the report.");
    });
  }

  /* ----- tabs and filters ----- */

  function buildTabs() {
    var bar = byId("admin-tabs");
    HubView.clearChildren(bar);
    TABS.forEach(function (tab) {
      var button = make("button", "btn btn-sm admin-tab" + (tab === state.tab ? " active" : ""), tab.label);
      button.type = "button";
      button.addEventListener("click", function () { selectTab(tab); });
      bar.appendChild(button);
    });
  }

  function buildFilters() {
    var form = byId("admin-filters");
    HubView.clearChildren(form);
    state.tab.filters.forEach(function (filter) {
      var group = make("div", "col-12 col-sm-6 col-lg-3");
      var id = "filter-" + filter.name;
      var label = make("label", "form-label small mb-1", filter.label);
      label.htmlFor = id;
      var input;
      if (filter.options) {
        input = make("select", "form-select form-select-sm");
        filter.options.forEach(function (option) { input.appendChild(make("option", "", option[1])).value = option[0]; });
      } else {
        input = make("input", "form-control form-control-sm");
        input.type = "text";
        input.maxLength = 30;
        input.placeholder = filter.placeholder || "";
        input.autocomplete = "off";
      }
      input.id = id;
      input.name = filter.name;
      group.appendChild(label);
      group.appendChild(input);
      form.appendChild(group);
    });
    var actions = make("div", "col-12 col-lg-auto d-flex align-items-end gap-2");
    var apply = make("button", "btn btn-hub btn-sm", "Apply");
    apply.type = "submit";
    var clear = make("button", "btn btn-outline-secondary btn-sm", "Clear");
    clear.type = "button";
    clear.addEventListener("click", function () { buildFilters(); state.page = 1; load(); });
    actions.appendChild(apply);
    actions.appendChild(clear);
    form.appendChild(actions);
  }

  function selectTab(tab) {
    state.tab = tab;
    state.page = 1;
    buildTabs();
    buildFilters();
    hide("admin-error");
    load();
  }

  /* ----- the table ----- */

  function queryString() {
    var parts = ["page=" + state.page, "size=" + PAGE_SIZE];
    state.tab.filters.forEach(function (filter) {
      var value = byId("filter-" + filter.name).value.trim();
      if (value !== "") { parts.push(encodeURIComponent(filter.name) + "=" + encodeURIComponent(value)); }
    });
    return parts.join("&");
  }

  function load() {
    hide("admin-error");
    byId("admin-count").textContent = "Loading...";
    return Hub.request("GET", state.tab.path + "?" + queryString()).then(function (result) {
      if (result.status === 401) { goToLogin(); return; }
      if (result.status !== 200 || !result.data) {
        byId("admin-count").textContent = "";
        HubView.clearChildren(byId("admin-body"));
        say("admin-error", Hub.errorMessage(result));
        return;
      }
      render(result.data);
    });
  }

  function render(data) {
    var tab = state.tab;
    var head = byId("admin-head");
    var body = byId("admin-body");
    HubView.clearChildren(head);
    HubView.clearChildren(body);
    var headRow = make("tr");
    tab.columns.forEach(function (name) { var th = make("th", "", name); th.scope = "col"; headRow.appendChild(th); });
    head.appendChild(headRow);

    data.items.forEach(function (item) {
      var tr = make("tr");
      tab.row(item).forEach(function (cell) {
        var td = Array.isArray(cell) ? make("td", cell[1], cell[0]) : make("td", "", cell);
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });

    var pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
    byId("admin-count").textContent = data.total + (data.total === 1 ? " record" : " records") + " in " + tab.label.toLowerCase();
    byId("admin-empty").classList.toggle("d-none", data.items.length !== 0);
    byId("admin-table").classList.toggle("d-none", data.items.length === 0);
    byId("admin-page").textContent = "Page " + data.page + " of " + pages;
    byId("admin-prev").disabled = data.page <= 1;
    byId("admin-next").disabled = data.page >= pages;
  }

  /* ----- start ----- */

  function start(user) {
    byId("admin-sub").textContent = "Signed in as " + user.username + ". You can see everything here, but only office staff can sign students off or place holds.";
    byId("report-download-csv").addEventListener("click", function () { downloadReport("csv"); });
    byId("report-download-json").addEventListener("click", function () { downloadReport("json"); });
    byId("report-download-xml").addEventListener("click", function () { downloadReport("xml"); });
    byId("admin-filters").addEventListener("submit", function (event) { event.preventDefault(); state.page = 1; load(); });
    byId("admin-prev").addEventListener("click", function () { if (state.page > 1) { state.page -= 1; load(); } });
    byId("admin-next").addEventListener("click", function () { state.page += 1; load(); });
    byId("admin-refresh").addEventListener("click", function () { loadSummary(); load(); });
    show("admin-dashboard");
    loadSummary();
    selectTab(TABS[0]);
  }

  window.HubAdmin = {start: start};
})();