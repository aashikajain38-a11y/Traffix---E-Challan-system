/* Fetch-based UI for the FastAPI-backed traffic challan demonstration. */
(function () {
  "use strict";

  var PAGES = {
    dashboard: { title: "Dashboard", crumb: "Home / Overview" },
    challans: { title: "All Challans", crumb: "Enforcement / Records" },
    check: { title: "Citizen Dashboard", crumb: "Public desk / Lookup" },
    issue: { title: "Issue Challan", crumb: "Enforcement / New challan" },
    audit: { title: "Audit history", crumb: "Enforcement / Audit report" }
  };
  var state = {
    user: null,
    violations: [],
    page: 1,
    pageSize: 10,
    detailId: "",
    cancelId: "",
    editId: "",
    lastLookup: "",
    debounce: 0,
    focusStack: []
  };

  document.addEventListener("DOMContentLoaded", init);

  async function init() {
    bindEvents();
    applySidebarState();
    try {
      var inspector = await api("/api/demo/inspector");
      setInspector(inspector);
      state.violations = (await api("/api/meta")).violations;
      populateViolationTypes();
      showPage(pageFromLocation(), false);
      if (state.user) await refreshInspectorViews();
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function bindEvents() {
    document.getElementById("skipLink").addEventListener("click", function () {
      document.getElementById("content").focus();
    });
    document.getElementById("menuBtn").addEventListener("click", openSidebar);
    document.getElementById("sidebarClose").addEventListener("click", function () { closeSidebar(true); });
    document.getElementById("backdrop").addEventListener("click", function () { closeSidebar(true); });
    window.addEventListener("resize", onResize);
    window.addEventListener("hashchange", function () { showPage(pageFromLocation(), true); });
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("click", onActionClick);

    document.getElementById("filterForm").addEventListener("submit", function (event) {
      event.preventDefault();
      state.page = 1;
      loadChallans();
    });
    ["filterStatus", "filterClearance", "filterRecordStatus", "filterType", "sortChallans", "dateFrom", "dateTo"].forEach(function (id) {
      document.getElementById(id).addEventListener("change", function () {
        state.page = 1;
        loadChallans();
      });
    });
    document.getElementById("challanSearch").addEventListener("input", function () {
      window.clearTimeout(state.debounce);
      state.page = 1;
      state.debounce = window.setTimeout(loadChallans, 250);
    });
    document.getElementById("previousPage").addEventListener("click", function () {
      if (state.page > 1) { state.page -= 1; loadChallans(); }
    });
    document.getElementById("nextPage").addEventListener("click", function () {
      state.page += 1;
      loadChallans();
    });

    document.getElementById("checkForm").addEventListener("submit", lookupVehicle);
    document.getElementById("checkVehicle").addEventListener("input", function () { setCheckError(""); });
    document.getElementById("issueForm").addEventListener("submit", submitIssue);
    document.getElementById("issueForm").addEventListener("input", clearIssueError);
    document.getElementById("issueForm").addEventListener("change", clearIssueError);
    document.getElementById("violationType").addEventListener("change", suggestFine);
    document.getElementById("vehicleNumber").addEventListener("blur", function (event) {
      event.target.value = formatVehicle(event.target.value);
    });
    document.getElementById("checkVehicle").addEventListener("blur", function (event) {
      event.target.value = formatVehicle(event.target.value);
    });
    document.getElementById("cancelIssue").addEventListener("click", cancelIssueForm);
  }

  async function api(path, options) {
    options = options || {};
    var headers = new Headers(options.headers || {});
    if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    var response;
    try {
      response = await fetch(path, {
        method: options.method || "GET",
        headers: headers,
        body: options.body,
        credentials: "same-origin"
      });
    } catch (error) {
      throw new Error("The application server could not be reached. Start it with the README PowerShell command.");
    }
    var result;
    if (response.status === 204) result = null;
    else if ((response.headers.get("content-type") || "").includes("application/json")) result = await response.json();
    else result = await response.text();
    if (!response.ok) {
      var detail = result && typeof result === "object" ? result.detail : "";
      if (Array.isArray(detail)) detail = detail.map(function (item) { return item.msg; }).join(" ");
      throw new Error(detail || "Request failed (" + response.status + ").");
    }
    return result;
  }

  function setInspector(inspector) {
    state.user = inspector;
    document.getElementById("profileName").textContent = inspector.name;
    document.getElementById("profileRole").textContent = "Traffic Inspector";
    document.getElementById("profileAvatar").textContent = initials(inspector.name);
    document.querySelectorAll(".inspector-only").forEach(function (element) { element.hidden = false; });
    showPage(pageFromLocation(), false);
  }

  function pageFromLocation() {
    var page = location.hash.replace(/^#/, "");
    return Object.prototype.hasOwnProperty.call(PAGES, page) ? page : "dashboard";
  }

  function showPage(page, focus) {
    if (!Object.prototype.hasOwnProperty.call(PAGES, page)) page = "dashboard";
    document.querySelectorAll("[data-page-panel]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-page-panel") !== page;
    });
    document.querySelectorAll("[data-nav]").forEach(function (link) {
      if (link.getAttribute("data-nav") === page) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    document.getElementById("pageTitle").textContent = PAGES[page].title;
    document.getElementById("breadcrumb").textContent = PAGES[page].crumb;
    document.title = PAGES[page].title + " · E-Challan Desk";
    document.getElementById("content").scrollTop = 0;
    closeSidebar(false);
    if (page === "issue" && !state.editId) prepareIssueForm();
    if (page === "dashboard" && state.user) refreshInspectorViews();
    if (page === "challans" && state.user) loadChallans();
    if (page === "audit" && state.user) loadAudit();
    if (page === "check" && state.lastLookup) fetchVehicleLookup(state.lastLookup);
    if (focus) document.getElementById("pageTitle").focus();
  }

  async function refreshInspectorViews() {
    if (!state.user) return;
    try {
      var stats = await api("/api/dashboard/stats");
      renderDashboard(stats);
      if (!document.getElementById("page-challans").hidden) await loadChallans();
      if (state.detailId && !document.getElementById("detailModal").hidden) await openDetail(state.detailId, false);
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function renderDashboard(stats) {
    document.getElementById("statTotal").textContent = stats.total;
    document.getElementById("statPending").textContent = stats.pending;
    document.getElementById("statPaid").textContent = stats.paid;
    document.getElementById("statFine").textContent = money(stats.outstanding_amount);
    document.getElementById("statCancelled").textContent = stats.cancelled;
    var body = document.getElementById("recentTableBody");
    body.replaceChildren();
    stats.recent.forEach(function (record) {
      var row = document.createElement("tr");
      row.append(
        cell("Challan ID", idButton(record), "nowrap"),
        cell("Vehicle Number", record.vehicle_number, "nowrap"),
        cell("Violation Type", record.violation_type),
        cell("Violation Date", formatDate(record.violation_date), "nowrap"),
        cell("Fine Amount", money(record.fine_amount), "num"),
        cell("Payment Status", badge(record.payment_status))
      );
      body.append(row);
    });
    document.getElementById("recentTableWrap").hidden = stats.recent.length === 0;
    document.getElementById("recentEmpty").hidden = stats.recent.length !== 0;
    document.getElementById("recentCount").textContent = stats.recent.length
      ? "Latest " + stats.recent.length + " of " + stats.total : "";
    var chart = document.getElementById("typeChart");
    chart.replaceChildren();
    var max = Math.max(1, ...stats.violation_types.map(function (item) { return item.count; }));
    stats.violation_types.forEach(function (item) {
      var row = document.createElement("div");
      row.className = "chart-row";
      var label = document.createElement("span");
      label.className = "chart-label";
      label.textContent = item.type;
      var track = document.createElement("div");
      track.className = "chart-track";
      var bar = document.createElement("div");
      bar.className = "chart-bar";
      bar.style.width = (item.count / max * 100) + "%";
      track.append(bar);
      var count = document.createElement("span");
      count.className = "chart-value";
      count.textContent = item.count;
      row.append(label, track, count);
      chart.append(row);
    });
  }

  async function loadChallans() {
    if (!state.user) return;
    var params = new URLSearchParams({
      page: state.page,
      page_size: state.pageSize,
      sort: document.getElementById("sortChallans").value,
      status: document.getElementById("filterRecordStatus").value
    });
    var search = document.getElementById("challanSearch").value.trim();
    var payment = document.getElementById("filterStatus").value;
    var clearance = document.getElementById("filterClearance").value;
    var violation = document.getElementById("filterType").value;
    if (search) params.set("q", search);
    if (payment) params.set("payment_status", payment);
    if (clearance) params.set("clearance_status", clearance);
    if (violation) params.set("violation_type", violation);
    var dateFrom = document.getElementById("dateFrom").value;
    var dateTo = document.getElementById("dateTo").value;
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    try {
      var result = await api("/api/challans?" + params.toString());
      var body = document.getElementById("challanTableBody");
      body.replaceChildren();
      result.items.forEach(function (record) { body.append(buildChallanRow(record)); });
      document.getElementById("resultCount").textContent =
        "Showing " + result.items.length + " of " + result.total + " challans";
      document.getElementById("challanTableWrap").hidden = result.items.length === 0;
      document.getElementById("challansEmpty").hidden = result.items.length !== 0;
      document.getElementById("pagination").hidden = result.total === 0;
      document.getElementById("previousPage").disabled = state.page <= 1;
      document.getElementById("nextPage").disabled = state.page * state.pageSize >= result.total;
      document.getElementById("pageSummary").textContent =
        "Page " + state.page + " of " + Math.max(1, Math.ceil(result.total / state.pageSize));
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function buildChallanRow(record) {
    var row = document.createElement("tr");
    row.append(
      cell("Challan ID", idButton(record), "nowrap"),
      cell("Vehicle Number", record.vehicle_number, "nowrap"),
      cell("Violation Type", record.violation_type),
      cell("Violation Date", formatDate(record.violation_date), "nowrap"),
      cell("Fine Amount", money(record.fine_amount), "num"),
      cell("Payment Status", badge(record.payment_status)),
      cell("Clearance", badge(record.clearance_status)),
      cell("Actions", actionButtons(record), "actions-cell")
    );
    return row;
  }

  function actionButtons(record) {
    var wrap = document.createElement("div");
    wrap.className = "row-actions";
    wrap.append(actionButton("View", "view", record.id));
    if (record.status === "Active") {
      wrap.append(actionButton("Edit", "edit", record.id));
      if (record.payment_status === "Pending") wrap.append(actionButton("Demo payment", "toggle", record.id));
      wrap.append(actionButton("Cancel", "delete", record.id, "danger"));
    }
    return wrap;
  }

  async function openDetail(id, showModal) {
    try {
      var record = await api("/api/challans/" + encodeURIComponent(id));
      state.detailId = id;
      document.getElementById("detailTitle").textContent = record.challan_number;
      document.getElementById("detailVehicle").textContent = record.vehicle_number;
      document.getElementById("detailType").textContent = record.violation_type;
      document.getElementById("detailDate").textContent = formatDate(record.violation_date);
      document.getElementById("detailLocation").textContent = record.location;
      document.getElementById("detailFine").textContent = money(record.fine_amount);
      document.getElementById("detailStatus").replaceChildren(badge(record.payment_status));
      document.getElementById("detailClearance").replaceChildren(badge(record.clearance_status));
      document.getElementById("detailRecordStatus").textContent = record.status;
      document.getElementById("detailRemarks").textContent = record.description || "None";
      document.getElementById("detailIssued").textContent = formatDateTime(record.created_at);
      document.getElementById("detailEdit").dataset.id = id;
      document.getElementById("detailDelete").dataset.id = id;
      document.getElementById("detailToggle").dataset.id = id;
      document.getElementById("detailClearance").dataset.id = id;
      document.getElementById("detailToggle").disabled = record.payment_status === "Paid" || record.status !== "Active";
      document.getElementById("detailToggle").textContent = record.payment_status === "Paid" ? "Paid" : "Record demo payment";
      document.getElementById("detailClearance").disabled =
        record.clearance_status === "Cleared" || record.payment_status !== "Paid" || record.status !== "Active";
      document.getElementById("detailDelete").disabled = record.status !== "Active";
      document.getElementById("detailEdit").disabled = record.status !== "Active";
      if (showModal !== false) openModal(document.getElementById("detailModal"), document.getElementById("detailDialog"));
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function openConfirm(id) {
    state.cancelId = id;
    document.getElementById("confirmMessage").textContent =
      "The record will be retained and marked cancelled, with this reason stored in its audit history.";
    document.getElementById("cancelReason").value = "";
    document.getElementById("cancelReasonError").textContent = "";
    if (!document.getElementById("detailModal").hidden) document.getElementById("detailDialog").setAttribute("inert", "");
    openModal(document.getElementById("confirmModal"), document.getElementById("confirmDialog"));
    document.getElementById("confirmCancel").focus();
  }

  async function confirmCancelChallan() {
    var reason = document.getElementById("cancelReason").value.trim();
    if (reason.length < 5) {
      document.getElementById("cancelReasonError").textContent = "Enter a cancellation reason of at least 5 characters.";
      return;
    }
    try {
      await api("/api/challans/" + encodeURIComponent(state.cancelId) + "/cancel", {
        method: "POST", body: JSON.stringify({ reason: reason })
      });
      closeModal(document.getElementById("confirmModal"));
      state.cancelId = "";
      if (state.detailId) closeDetail();
      await refreshInspectorViews();
      await loadChallans();
      showToast("Challan cancelled and retained in the audit history.");
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  async function recordPayment(id) {
    if (!window.confirm("Record a demo/manual payment? No payment gateway will be contacted.")) return;
    try {
      await api("/api/challans/" + encodeURIComponent(id) + "/payments/demo", { method: "POST" });
      await refreshInspectorViews();
      await loadChallans();
      if (!document.getElementById("detailModal").hidden) await openDetail(id, false);
      showToast("Demo payment recorded (not gateway-verified).");
    } catch (error) { showToast(error.message, "error"); }
  }

  async function clearRecord(id) {
    try {
      await api("/api/challans/" + encodeURIComponent(id) + "/clearance", { method: "PATCH" });
      await refreshInspectorViews();
      await loadChallans();
      await openDetail(id, false);
      showToast("Challan clearance recorded.");
    } catch (error) { showToast(error.message, "error"); }
  }

  function beginEdit(id) {
    api("/api/challans/" + encodeURIComponent(id)).then(function (record) {
      state.editId = id;
      closeDetail();
      document.getElementById("vehicleNumber").value = record.vehicle_number;
      document.getElementById("violationType").value = record.violation_type;
      document.getElementById("violationDate").value = toLocalDateTime(record.violation_date);
      document.getElementById("location").value = record.location;
      document.getElementById("fineAmount").value = record.fine_amount;
      document.getElementById("remarks").value = record.description;
      document.getElementById("issueFormHeading").textContent = "Edit the authorized challan details. Payment and clearance are managed separately.";
      document.getElementById("submitIssue").textContent = "Save changes";
      showPage("issue", true);
    }).catch(function (error) { showToast(error.message, "error"); });
  }

  async function submitIssue(event) {
    event.preventDefault();
    var values = issueValues();
    var error = validateIssue(values);
    if (error) { showToast(error, "error"); return; }
    var payload = {
      vehicle_number: values.vehicle_number,
      violation_type: values.violation_type,
      fine_amount: Number(values.fine_amount),
      violation_date: new Date(values.violation_date).toISOString(),
      location: values.location,
      description: values.description
    };
    var submitButton = document.getElementById("submitIssue");
    submitButton.disabled = true;
    try {
      var saved;
      if (state.editId) {
        saved = await api("/api/challans/" + encodeURIComponent(state.editId), {
          method: "PATCH",
          body: JSON.stringify({
            violation_type: payload.violation_type,
            fine_amount: payload.fine_amount,
            violation_date: payload.violation_date,
            location: payload.location,
            description: payload.description
          })
        });
      } else {
        saved = await api("/api/challans", { method: "POST", body: JSON.stringify(payload) });
      }
      resetIssueForm();
      showPage("dashboard", false);
      await refreshInspectorViews();
      await loadChallans();
      showToast((state.editId ? "Updated " : "Issued ") + saved.challan_number + ".");
      state.editId = "";
    } catch (error) { showToast(error.message, "error"); }
    finally { submitButton.disabled = false; }
  }

  function issueValues() {
    return {
      vehicle_number: document.getElementById("vehicleNumber").value.trim(),
      violation_type: document.getElementById("violationType").value,
      violation_date: document.getElementById("violationDate").value,
      location: document.getElementById("location").value.trim(),
      fine_amount: document.getElementById("fineAmount").value,
      description: document.getElementById("remarks").value.trim()
    };
  }

  function validateIssue(values) {
    if (!formatVehicle(values.vehicle_number)) return "Enter a valid vehicle number, such as MH12 AB 4582 or 22 BH 4581 AA.";
    if (!values.violation_type) return "Select a violation type.";
    if (!values.violation_date || Number.isNaN(new Date(values.violation_date).getTime())) return "Enter a valid violation date and time.";
    if (new Date(values.violation_date) > new Date()) return "Violation date and time cannot be in the future.";
    if (!values.location || values.location.length < 3 || values.location.length > 120) return "Enter a location between 3 and 120 characters.";
    if (!/^\d+$/.test(values.fine_amount) || Number(values.fine_amount) < 1 || Number(values.fine_amount) > 50000) return "Fine must be a whole amount between ₹1 and ₹50,000.";
    if (values.description.length > 500) return "Keep remarks within 500 characters.";
    return "";
  }

  function cancelIssueForm() {
    state.editId = "";
    resetIssueForm();
    showPage("challans", true);
  }

  function resetIssueForm() {
    document.getElementById("issueForm").reset();
    document.getElementById("issueFormHeading").textContent = "Fields marked * are required.";
    document.getElementById("submitIssue").textContent = "Issue Challan";
    prepareIssueForm();
  }

  function prepareIssueForm() {
    var now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    document.getElementById("violationDate").max = now.toISOString().slice(0, 16);
    if (!document.getElementById("violationDate").value) document.getElementById("violationDate").value = now.toISOString().slice(0, 16);
  }

  function suggestFine() {
    var violation = state.violations.find(function (item) {
      return item.type === document.getElementById("violationType").value;
    });
    if (violation) document.getElementById("fineAmount").value = violation.suggested_fine;
  }

  function populateViolationTypes() {
    ["filterType", "violationType"].forEach(function (id) {
      var select = document.getElementById(id);
      var keepFirst = select.options[0];
      select.replaceChildren(keepFirst);
      state.violations.forEach(function (item) { select.append(new Option(item.type, item.type)); });
    });
  }

  async function lookupVehicle(event) {
    event.preventDefault();
    var value = document.getElementById("checkVehicle").value.trim();
    if (!formatVehicle(value)) {
      setCheckError("Enter a valid vehicle registration number.");
      return;
    }
    setCheckError("");
    state.lastLookup = value;
    await fetchVehicleLookup(value);
  }

  async function fetchVehicleLookup(value) {
    var results = document.getElementById("checkResults");
    results.textContent = "Searching…";
    try {
      var result = await api("/api/public/vehicles/" + encodeURIComponent(value) + "/challans");
      document.getElementById("checkVehicle").value = result.vehicle_number;
      var panel = document.createElement("div");
      panel.className = "panel";
      var head = document.createElement("div");
      head.className = "panel-head";
      var title = document.createElement("h2");
      title.textContent = result.vehicle_number;
      head.append(title);
      panel.append(head);
      var summary = document.createElement("p");
      summary.className = "result-count";
      summary.textContent = "Total outstanding amount: " + money(result.total_outstanding);
      panel.append(summary);
      if (!result.items.length) {
        var empty = document.createElement("div");
        empty.className = "empty";
        var text = document.createElement("p");
        text.textContent = "No active challans were found for this vehicle.";
        empty.append(text);
        panel.append(empty);
      } else {
        var tableWrap = document.createElement("div");
        tableWrap.className = "table-wrap";
        var table = document.createElement("table");
        table.className = "data-table";
        var thead = document.createElement("thead");
        var tr = document.createElement("tr");
        ["Challan", "Violation", "Date", "Location", "Fine", "Payment", "Clearance"].forEach(function (label) {
          var th = document.createElement("th");
          th.scope = "col";
          th.textContent = label;
          tr.append(th);
        });
        thead.append(tr);
        var tbody = document.createElement("tbody");
        result.items.forEach(function (item) {
          var row = document.createElement("tr");
          row.append(
            cell("Challan", item.challan_number),
            cell("Violation", item.violation_type),
            cell("Date", formatDate(item.violation_date)),
            cell("Location", item.location),
            cell("Fine", money(item.fine_amount), "num"),
            cell("Payment", badge(item.payment_status)),
            cell("Clearance", badge(item.clearance_status))
          );
          tbody.append(row);
        });
        table.append(thead, tbody);
        tableWrap.append(table);
        panel.append(tableWrap);
      }
      results.replaceChildren(panel);
    } catch (error) {
      results.replaceChildren();
      showToast(error.message, "error");
    }
  }

  async function loadAudit() {
    try {
      var entries = await api("/api/audit?limit=100");
      var body = document.getElementById("auditTableBody");
      body.replaceChildren();
      entries.forEach(function (item) {
        var row = document.createElement("tr");
        row.append(
          cell("Time (UTC)", formatDateTime(item.created_at)),
          cell("Actor", item.actor || "System"),
          cell("Action", item.action),
          cell("Record", item.record_type + " " + item.record_id),
          cell("Summary", item.summary)
        );
        body.append(row);
      });
      document.getElementById("auditEmpty").hidden = entries.length !== 0;
    } catch (error) { showToast(error.message, "error"); }
  }

  function onActionClick(event) {
    var trigger = event.target.closest("[data-action]");
    if (!trigger) return;
    var id = trigger.dataset.id;
    if (trigger.dataset.action === "view") openDetail(id, true);
    else if (trigger.dataset.action === "edit") beginEdit(id);
    else if (trigger.dataset.action === "toggle") recordPayment(id);
    else if (trigger.dataset.action === "clearance") clearRecord(id);
    else if (trigger.dataset.action === "delete") openConfirm(id);
    else if (trigger.dataset.action === "close-detail") closeDetail();
    else if (trigger.dataset.action === "close-confirm") closeConfirm();
    else if (trigger.dataset.action === "confirm-delete") confirmCancelChallan();
    else if (trigger.dataset.action === "reset-filters") resetFilters();
  }

  function resetFilters() {
    ["challanSearch", "filterStatus", "filterClearance", "filterType", "dateFrom", "dateTo"].forEach(function (id) {
      document.getElementById(id).value = "";
    });
    document.getElementById("filterRecordStatus").value = "Active";
    document.getElementById("sortChallans").value = "date-desc";
    state.page = 1;
    loadChallans();
  }

  function openModal(modal, dialog) {
    state.focusStack.push(document.activeElement);
    modal.hidden = false;
    document.body.classList.add("modal-open");
    document.getElementById("app").setAttribute("inert", "");
    dialog.focus();
  }

  function closeModal(modal) {
    modal.hidden = true;
    if (document.getElementById("detailModal").hidden && document.getElementById("confirmModal").hidden) {
      document.body.classList.remove("modal-open");
      document.getElementById("app").removeAttribute("inert");
    }
    var previous = state.focusStack.pop();
    if (previous && previous.isConnected) previous.focus();
  }

  function closeDetail() {
    state.detailId = "";
    closeModal(document.getElementById("detailModal"));
  }

  function closeConfirm() {
    state.cancelId = "";
    document.getElementById("detailDialog").removeAttribute("inert");
    closeModal(document.getElementById("confirmModal"));
  }

  function onKeyDown(event) {
    var confirm = document.getElementById("confirmModal");
    var detail = document.getElementById("detailModal");
    if (event.key === "Tab") {
      var modal = !confirm.hidden ? confirm : (!detail.hidden ? detail : null);
      if (modal) trapFocus(modal.querySelector(".modal-dialog"), event);
      return;
    }
    if (event.key === "Escape") {
      if (!confirm.hidden) closeConfirm();
      else if (!detail.hidden) closeDetail();
      else if (document.getElementById("sidebar").classList.contains("is-open")) closeSidebar(true);
    }
  }

  function trapFocus(container, event) {
    var items = Array.from(container.querySelectorAll("a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])"));
    if (!items.length) return;
    if (event.shiftKey && document.activeElement === items[0]) {
      event.preventDefault();
      items[items.length - 1].focus();
    } else if (!event.shiftKey && document.activeElement === items[items.length - 1]) {
      event.preventDefault();
      items[0].focus();
    }
  }

  function openSidebar() {
    document.getElementById("sidebar").classList.add("is-open");
    document.getElementById("backdrop").hidden = false;
    document.getElementById("menuBtn").setAttribute("aria-expanded", "true");
    applySidebarState();
  }

  function closeSidebar(restore) {
    var sidebar = document.getElementById("sidebar");
    var wasOpen = sidebar.classList.contains("is-open");
    sidebar.classList.remove("is-open");
    document.getElementById("backdrop").hidden = true;
    document.getElementById("menuBtn").setAttribute("aria-expanded", "false");
    applySidebarState();
    if (restore && wasOpen) document.getElementById("menuBtn").focus();
  }

  function onResize() {
    if (window.innerWidth > 860) closeSidebar(false);
    else applySidebarState();
  }

  function applySidebarState() {
    var sidebar = document.getElementById("sidebar");
    if (window.innerWidth <= 860 && !sidebar.classList.contains("is-open")) {
      sidebar.setAttribute("inert", "");
      sidebar.setAttribute("aria-hidden", "true");
    } else {
      sidebar.removeAttribute("inert");
      sidebar.removeAttribute("aria-hidden");
    }
  }

  function showToast(message, kind) {
    var region = document.getElementById("toastRegion");
    var toast = document.createElement("div");
    toast.className = kind === "error" ? "toast is-error" : "toast";
    toast.setAttribute("role", kind === "error" ? "alert" : "status");
    var text = document.createElement("p");
    text.textContent = message;
    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.textContent = "Close";
    close.addEventListener("click", function () { toast.remove(); });
    toast.append(text, close);
    region.append(toast);
    while (region.children.length > 3) region.firstElementChild.remove();
    window.setTimeout(function () { toast.remove(); }, 5000);
  }

  function setCheckError(message) {
    var input = document.getElementById("checkVehicle");
    document.getElementById("checkVehicleError").textContent = message;
    input.classList.toggle("is-invalid", Boolean(message));
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }

  function clearIssueError(event) {
    var id = event.target.id;
    if (id) {
      var error = document.getElementById(id + "Error");
      if (error) error.textContent = "";
    }
  }

  function cell(label, value, className) {
    var td = document.createElement("td");
    td.setAttribute("data-label", label);
    if (className) td.className = className;
    if (value instanceof Node) td.append(value);
    else td.textContent = value == null ? "" : String(value);
    return td;
  }

  function idButton(record) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "link-btn";
    button.textContent = record.challan_number;
    button.dataset.action = "view";
    button.dataset.id = record.id;
    return button;
  }

  function actionButton(label, action, id, extraClass) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "text-btn" + (extraClass ? " " + extraClass : "");
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.id = id;
    return button;
  }

  function badge(text) {
    var span = document.createElement("span");
    span.className = "badge " + (text === "Paid" || text === "Cleared" ? "badge-paid" : "badge-pending");
    span.textContent = text;
    return span;
  }

  function formatVehicle(value) {
    var compact = String(value || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
    var standard = compact.match(/^([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{4})$/);
    var bharat = compact.match(/^(\d{2})(BH)(\d{4})([A-Z]{1,2})$/);
    if (standard) return standard[1] + standard[2] + " " + standard[3] + " " + standard[4];
    if (bharat) return bharat[1] + " BH " + bharat[3] + " " + bharat[4];
    return "";
  }

  function formatDate(value) {
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value || "—");
    return date.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  }

  function formatDateTime(value) {
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value || "—");
    return date.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function toLocalDateTime(value) {
    var date = new Date(value);
    date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
    return date.toISOString().slice(0, 16);
  }

  function money(value) {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);
  }

  function initials(name) {
    return name.split(/\s+/).slice(0, 2).map(function (part) { return part.charAt(0); }).join("").toUpperCase();
  }
})();
