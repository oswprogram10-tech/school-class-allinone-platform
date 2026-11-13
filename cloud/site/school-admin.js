/* School administrator dashboard (B05).
 * Renders school and class counts from /api/essay/school-admin/*, and a
 * read-only roster and seating plan for one class on request. No answers or
 * individual learning records are requested or shown.
 */
(function () {
  "use strict";

  var ENDPOINTS = {
    session: "/api/essay/school-admin/session",
    login: "/api/essay/school-admin/login",
    logout: "/api/essay/school-admin/logout",
    dashboard: "/api/essay/school-admin/dashboard",
    classDetail: "/api/essay/school-admin/class",
    hosts: "/api/essay/school-admin/external-hosts",
    teacherRequests: "/api/essay/school-admin/teacher-requests",
    teacherDecision: "/api/essay/school-admin/teacher-requests/decision",
    teachers: "/api/essay/school-admin/teachers",
    teacherDeactivate: "/api/essay/school-admin/teachers/deactivate",
    teacherReactivate: "/api/essay/school-admin/teachers/reactivate"
  };

  var METRIC_LABELS = {
    active_classes: "활성 학급",
    active_teachers: "활성 교사",
    active_students: "활성 학생",
    assignments_published: "게시 과제",
    game_events: "게임 활동 기록"
  };

  var CLASS_COLUMNS = ["student_count", "assignments_published", "game_events"];

  var state = {
    period: 28,
    loading: false
  };

  function $(id) {
    return document.getElementById(id);
  }

  function setStatus(element, message, kind) {
    if (!element) return;
    element.textContent = message || "";
    element.classList.toggle("is-error", kind === "error");
    element.classList.toggle("is-ok", kind === "ok");
  }

  async function request(url, options) {
    var response = await fetch(url, Object.assign({
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }, options || {}));
    var payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }
    if (!response.ok) {
      var message = payload && payload.error ? payload.error : "요청을 처리하지 못했습니다.";
      var failure = new Error(message);
      failure.status = response.status;
      failure.code = payload && payload.code;
      throw failure;
    }
    return payload;
  }

  function showLogin() {
    $("login-panel").hidden = false;
    $("dashboard").hidden = true;
    $("class-detail").hidden = true;
    $("roster-body").textContent = "";
    $("seat-grid").textContent = "";
    $("seat-groups").textContent = "";
    $("teacher-request-list").textContent = "";
    $("teacher-list").textContent = "";
    $("logout-button").hidden = true;
    $("school-label").hidden = true;
    $("school-label").textContent = "";
  }

  function showDashboard(profile) {
    $("login-panel").hidden = true;
    $("dashboard").hidden = false;
    $("logout-button").hidden = false;
    if (profile && profile.school_name) {
      $("school-label").textContent = profile.school_name;
      $("school-label").hidden = false;
    }
  }

  function formatNumber(value) {
    if (typeof value !== "number" || !isFinite(value)) return null;
    return value.toLocaleString("ko-KR");
  }

  function monthDay(value) {
    var date = new Date(value);
    if (isNaN(date.getTime())) return value || "";
    return (date.getMonth() + 1) + "/" + date.getDate();
  }

  function withheldCell(td, title) {
    td.textContent = "표시 안 함";
    td.className = "is-suppressed";
    td.title = title || "집계를 완전히 처리하지 못해 값을 표시하지 않습니다.";
  }

  function renderMetrics(metrics, definitions) {
    var grid = $("metric-grid");
    grid.textContent = "";
    Object.keys(METRIC_LABELS).forEach(function (key) {
      var wrapper = document.createElement("dl");
      wrapper.className = "metric";
      var term = document.createElement("dt");
      term.textContent = METRIC_LABELS[key];
      var detail = document.createElement("dd");
      var formatted = formatNumber(metrics[key]);
      if (formatted === null) {
        detail.textContent = "표시 안 함";
        detail.className = "is-suppressed";
        detail.title = "집계를 완전히 처리하지 못해 값을 표시하지 않습니다.";
      } else {
        detail.textContent = formatted;
      }
      wrapper.appendChild(term);
      wrapper.appendChild(detail);
      if (definitions && definitions[key]) {
        var note = document.createElement("dd");
        note.className = "metric-note";
        note.textContent = definitions[key];
        wrapper.appendChild(note);
      }
      grid.appendChild(wrapper);
    });
  }

  function renderTrend(trend) {
    var chart = $("trend-chart");
    var body = $("trend-table-body");
    chart.textContent = "";
    body.textContent = "";

    var max = 1;
    trend.forEach(function (bucket) {
      if (typeof bucket.assignments_published === "number") {
        max = Math.max(max, bucket.assignments_published);
      }
    });

    trend.forEach(function (bucket) {
      var assignments = typeof bucket.assignments_published === "number"
        ? bucket.assignments_published : null;

      var group = document.createElement("div");
      group.className = "trend-group";
      var bars = document.createElement("div");
      bars.className = "trend-bars";
      var bar = document.createElement("div");
      bar.className = "trend-bar assignment" + (assignments ? "" : " is-empty");
      bar.style.height = assignments
        ? Math.max(2, Math.round((assignments / max) * 150)) + "px" : "2px";
      bar.title = assignments === null
        ? "게시 과제: 집계를 완전히 처리하지 못해 표시하지 않음"
        : "게시 과제 " + assignments + "개";
      bars.appendChild(bar);
      var label = document.createElement("span");
      label.className = "trend-label";
      label.textContent = monthDay(bucket.start);
      group.appendChild(bars);
      group.appendChild(label);
      chart.appendChild(group);

      var row = document.createElement("tr");
      var range = document.createElement("td");
      range.textContent = monthDay(bucket.start) + " ~ " + monthDay(bucket.end);
      row.appendChild(range);
      var published = document.createElement("td");
      if (assignments === null) withheldCell(published);
      else published.textContent = String(assignments);
      row.appendChild(published);
      body.appendChild(row);
    });

    var known = trend.every(function (bucket) {
      return typeof bucket.assignments_published === "number";
    });
    var total = trend.reduce(function (sum, bucket) {
      return sum + (typeof bucket.assignments_published === "number" ? bucket.assignments_published : 0);
    }, 0);
    $("trend-summary").textContent = known
      ? "선택한 기간에 과제 " + total + "개를 게시했습니다."
      : "선택한 기간의 게시 과제 수는 집계를 완전히 처리하지 못해 표시하지 않습니다.";
  }

  function className(row) {
    var parts = [row.grade, row.section].filter(function (part) {
      return typeof part === "string" && part.trim();
    });
    return (row.name || "학급") + (parts.length ? " (" + parts.join(" ") + ")" : "");
  }

  function renderClasses(classes) {
    var body = $("class-table-body");
    var empty = $("class-empty");
    body.textContent = "";
    empty.hidden = classes.length > 0;
    classes.forEach(function (row) {
      var tr = document.createElement("tr");
      var name = document.createElement("td");
      name.textContent = className(row);
      tr.appendChild(name);
      CLASS_COLUMNS.forEach(function (key) {
        var td = document.createElement("td");
        var formatted = formatNumber(row[key]);
        if (formatted === null) withheldCell(td);
        else td.textContent = formatted;
        tr.appendChild(td);
      });
      var actionCell = document.createElement("td");
      var open = document.createElement("button");
      open.type = "button";
      open.className = "secondary small";
      open.textContent = "보기";
      open.setAttribute("aria-label", className(row) + " 명단과 좌석 보기");
      open.addEventListener("click", function () {
        loadClassDetail(row);
      });
      actionCell.appendChild(open);
      tr.appendChild(actionCell);
      body.appendChild(tr);
    });
  }

  function renderDashboard(data) {
    var period = data.period || {};
    $("period-meta").textContent =
      "최근 " + (period.days || state.period) + "일 · " +
      monthDay(period.start) + " ~ " + monthDay(period.end) +
      (data.generated_at ? " · " + new Date(data.generated_at).toLocaleString("ko-KR") + " 기준" : "");

    renderMetrics(data.metrics || {}, data.definitions || {});
    renderClasses(data.classes || []);
    renderTrend(data.trend || []);

    var completeness = $("completeness-note");
    var warnings = Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : [];
    if (warnings.length) {
      completeness.textContent = warnings.join(" ");
      completeness.hidden = false;
    } else {
      completeness.textContent = "";
      completeness.hidden = true;
    }
    $("disclaimer").textContent = data.disclaimer ||
      "게임 이용 기록은 출결·학습 성취·평가 결과가 아닙니다.";
  }

  function seatLabel(seat) {
    return (seat.number !== "" && seat.number != null ? seat.number + "번 " : "") + seat.name;
  }

  function renderClassDetail(data) {
    var room = data.class || {};
    var students = Array.isArray(data.students) ? data.students : [];
    $("class-detail-title").textContent = className(room) + " 명단과 좌석";
    $("class-detail-meta").textContent = "학생 " + students.length + "명";

    var body = $("roster-body");
    body.textContent = "";
    students.forEach(function (student) {
      var tr = document.createElement("tr");
      var number = document.createElement("td");
      number.textContent = student.number !== "" && student.number != null ? String(student.number) : "-";
      var name = document.createElement("td");
      name.textContent = student.name;
      tr.appendChild(number);
      tr.appendChild(name);
      body.appendChild(tr);
    });

    var grid = $("seat-grid");
    var groups = $("seat-groups");
    grid.textContent = "";
    groups.textContent = "";
    var seating = data.seating;
    $("seating-empty").hidden = !!seating;
    grid.hidden = !seating;
    if (!seating) return;

    var layout = seating.layout || { rows: 0, cols: 0, blocked: [] };
    var blocked = {};
    (layout.blocked || []).forEach(function (key) { blocked[key] = true; });
    var bySeat = {};
    (seating.seats || []).forEach(function (seat) { bySeat[seat.row + "-" + seat.col] = seat; });
    grid.style.gridTemplateColumns = "repeat(" + layout.cols + ", minmax(64px, 1fr))";
    for (var r = 1; r <= layout.rows; r += 1) {
      for (var c = 1; c <= layout.cols; c += 1) {
        var key = r + "-" + c;
        var seatCell = document.createElement("div");
        seatCell.setAttribute("role", "gridcell");
        if (blocked[key]) {
          seatCell.className = "seat is-blocked";
          seatCell.textContent = "";
          seatCell.setAttribute("aria-label", r + "행 " + c + "열 빈 자리");
        } else if (bySeat[key]) {
          seatCell.className = "seat";
          seatCell.textContent = seatLabel(bySeat[key]);
        } else {
          seatCell.className = "seat is-empty";
          seatCell.textContent = "-";
          seatCell.setAttribute("aria-label", r + "행 " + c + "열 배정 없음");
        }
        grid.appendChild(seatCell);
      }
    }
    (seating.groups || []).forEach(function (group) {
      var item = document.createElement("li");
      var title = document.createElement("strong");
      title.textContent = group.name || "모둠";
      item.appendChild(title);
      item.appendChild(document.createTextNode(" " + (group.members || []).map(seatLabel).join(", ")));
      groups.appendChild(item);
    });
  }

  async function loadClassDetail(row) {
    var panel = $("class-detail");
    panel.hidden = false;
    setStatus($("class-detail-status"), "명단을 불러오는 중입니다.", "");
    try {
      var data = await request(ENDPOINTS.classDetail + "?class_id=" + encodeURIComponent(row.id));
      renderClassDetail(data);
      setStatus($("class-detail-status"), "", "");
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      setStatus($("class-detail-status"), error.message, "error");
    }
  }

  function hostText(value, fallback) {
    return typeof value === "string" && value ? value : (fallback || "");
  }

  function hostActionButton(label, kind, host, className) {
    var action = document.createElement("button");
    action.type = "button";
    action.textContent = label;
    if (className) action.className = className;
    action.addEventListener("click", function () {
      handleHostAction(kind, host, action);
    });
    return action;
  }

  function renderHosts(data) {
    var pending = $("external-host-pending");
    var active = $("external-host-active");
    pending.textContent = "";
    active.textContent = "";
    var hosts = Array.isArray(data.hosts) ? data.hosts : [];
    var waiting = hosts.filter(function (host) { return host.status === "pending"; });
    var approved = hosts.filter(function (host) { return host.status === "active"; });

    var pendingTitle = document.createElement("h3");
    pendingTitle.textContent = "승인 대기 " + waiting.length + "건";
    pending.appendChild(pendingTitle);
    if (!waiting.length) {
      var pendingEmpty = document.createElement("p");
      pendingEmpty.className = "empty-state";
      pendingEmpty.textContent = "승인을 기다리는 요청이 없습니다.";
      pending.appendChild(pendingEmpty);
    }
    waiting.forEach(function (host) {
      var row = document.createElement("div");
      row.className = "host-row";
      var info = document.createElement("div");
      var name = document.createElement("strong");
      name.textContent = hostText(host.host, "호스트 확인 필요");
      var meta = document.createElement("p");
      meta.className = "host-meta";
      meta.textContent = "요청: " + hostText(host.requested_by_name, "교사") +
        (host.requested_at ? " · " + new Date(host.requested_at).toLocaleString("ko-KR") : "");
      var purpose = document.createElement("p");
      purpose.className = "host-meta";
      purpose.textContent = "목적: " + hostText(host.purpose, "입력 없음");
      info.appendChild(name);
      info.appendChild(meta);
      info.appendChild(purpose);
      row.appendChild(info);
      var actions = document.createElement("div");
      actions.className = "host-actions";
      actions.appendChild(hostActionButton("승인", "approve", host));
      actions.appendChild(hostActionButton("반려", "reject", host, "secondary"));
      row.appendChild(actions);
      pending.appendChild(row);
    });

    var activeTitle = document.createElement("h3");
    activeTitle.textContent = "승인된 사이트 " + approved.length + "개";
    active.appendChild(activeTitle);
    if (!approved.length) {
      var activeEmpty = document.createElement("p");
      activeEmpty.className = "empty-state";
      activeEmpty.textContent = "승인된 사이트가 없습니다.";
      active.appendChild(activeEmpty);
    }
    approved.forEach(function (host) {
      var row = document.createElement("div");
      row.className = "host-row";
      var info = document.createElement("div");
      var name = document.createElement("strong");
      name.textContent = hostText(host.host, "호스트 확인 필요");
      var meta = document.createElement("p");
      meta.className = "host-meta";
      meta.textContent = "승인: " + (host.decided_at ? new Date(host.decided_at).toLocaleString("ko-KR") : "기록 없음") +
        (host.decision_note ? " · " + host.decision_note : "");
      info.appendChild(name);
      info.appendChild(meta);
      row.appendChild(info);
      var actions = document.createElement("div");
      actions.className = "host-actions";
      actions.appendChild(hostActionButton("사용 중지", "revoke", host));
      row.appendChild(actions);
      active.appendChild(row);
    });
  }

  var REQUEST_STATUS_LABELS = {
    pending: "승인 대기",
    approved: "승인됨(가입 전)",
    completed: "가입 완료",
    rejected: "반려됨",
    revoked: "승인 취소"
  };

  function shortDate(value) {
    if (!value) return "";
    var date = new Date(value);
    return isNaN(date.getTime()) ? "" : date.toLocaleString("ko-KR");
  }

  function postJson(path, payload) {
    return request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(payload)
    });
  }

  function renderTeacherRequests(data) {
    var list = $("teacher-request-list");
    list.textContent = "";
    var rows = Array.isArray(data.requests) ? data.requests : [];
    if (!rows.length) {
      var empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = (REQUEST_STATUS_LABELS[data.status] || "해당") + " 상태의 신청이 없습니다.";
      list.appendChild(empty);
      return;
    }
    rows.forEach(function (row) {
      var item = document.createElement("div");
      item.className = "host-row";
      var info = document.createElement("div");
      var name = document.createElement("strong");
      name.textContent = (row.name || "이름 없음") + " · " + (row.email || "");
      var meta = document.createElement("p");
      meta.className = "host-meta";
      meta.textContent = "신청: " + shortDate(row.created_at) +
        (row.approval_expires_at && row.status === "approved" ? " · 가입 기한: " + shortDate(row.approval_expires_at) : "") +
        (row.public_reason ? " · 사유: " + row.public_reason : "");
      info.appendChild(name);
      info.appendChild(meta);
      item.appendChild(info);

      var actions = document.createElement("div");
      actions.className = "host-actions";
      if (row.status === "pending") {
        var reason = document.createElement("input");
        reason.type = "text";
        reason.maxLength = 500;
        reason.placeholder = "반려 사유(선택, 신청자에게 표시)";
        reason.setAttribute("aria-label", (row.name || "") + " 반려 사유");
        actions.appendChild(teacherRequestButton("승인", "approve", row, null, ""));
        actions.appendChild(reason);
        actions.appendChild(teacherRequestButton("반려", "reject", row, reason, "secondary"));
      } else if (row.status === "approved") {
        actions.appendChild(teacherRequestButton("승인 취소", "revoke", row, null, "secondary"));
      }
      item.appendChild(actions);
      list.appendChild(item);
    });
  }

  function teacherRequestButton(label, decision, row, reasonInput, className) {
    var button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    if (className) button.className = className;
    button.addEventListener("click", async function () {
      if (decision === "revoke" && !(await window.appConfirm(
        "이 교사의 가입 승인을 취소할까요? 아직 가입을 마치지 않은 경우에만 취소됩니다.",
        { title: "승인 취소", okLabel: "승인 취소", danger: true }))) return;
      button.disabled = true;
      var payload = { request_id: row.request_id, decision: decision, expected_revision: row.revision };
      if (reasonInput) payload.public_reason = reasonInput.value.trim();
      try {
        await postJson(ENDPOINTS.teacherDecision, payload);
        setStatus($("teacher-request-status-text"),
          decision === "approve" ? "가입 신청을 승인했습니다."
            : decision === "reject" ? "가입 신청을 반려했습니다." : "승인을 취소했습니다.", "ok");
        await loadTeacherRequests();
      } catch (error) {
        button.disabled = false;
        setStatus($("teacher-request-status-text"), error.message, "error");
      }
    });
    return button;
  }

  async function loadTeacherRequests() {
    var status = $("teacher-request-status").value || "pending";
    setStatus($("teacher-request-status-text"), "가입 신청을 불러오는 중입니다.", "");
    try {
      var data = await request(ENDPOINTS.teacherRequests + "?status=" + encodeURIComponent(status));
      renderTeacherRequests(data);
      setStatus($("teacher-request-status-text"), "", "");
    } catch (error) {
      $("teacher-request-list").textContent = "";
      setStatus($("teacher-request-status-text"), error.message, "error");
    }
  }

  function renderTeachers(data) {
    var list = $("teacher-list");
    list.textContent = "";
    var rows = Array.isArray(data.teachers) ? data.teachers : [];
    if (!rows.length) {
      var empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "이 학교에 소속된 교사가 없습니다.";
      list.appendChild(empty);
      return;
    }
    rows.forEach(function (row) {
      var item = document.createElement("div");
      item.className = "host-row";
      var info = document.createElement("div");
      var name = document.createElement("strong");
      name.textContent = row.name + (row.email ? " · " + row.email : "");
      var meta = document.createElement("p");
      meta.className = "host-meta";
      meta.textContent = row.state === "active" ? "활성"
        : "비활성" + (row.deactivated_at ? " · " + shortDate(row.deactivated_at) : "");
      info.appendChild(name);
      info.appendChild(meta);
      item.appendChild(info);
      var actions = document.createElement("div");
      actions.className = "host-actions";
      if (row.state === "active") {
        var button = document.createElement("button");
        button.type = "button";
        button.className = "secondary";
        button.textContent = "비활성화";
        button.addEventListener("click", async function () {
          if (!(await window.appConfirm(
            row.name + " 교사를 비활성화할까요? 이 교사는 로그인할 수 없게 됩니다. 학급과 학생 자료는 남습니다.",
            { title: "교사 비활성화", okLabel: "비활성화", danger: true }))) return;
          button.disabled = true;
          try {
            await postJson(ENDPOINTS.teacherDeactivate, { teacher_id: row.teacher_id });
            setStatus($("teacher-list-status"), row.name + " 교사를 비활성화했습니다.", "ok");
            await loadTeachers();
          } catch (error) {
            button.disabled = false;
            setStatus($("teacher-list-status"), error.message, "error");
          }
        });
        actions.appendChild(button);
      } else {
        var restore = document.createElement("button");
        restore.type = "button";
        restore.className = "secondary";
        restore.textContent = "다시 활성화";
        restore.addEventListener("click", async function () {
          if (!(await window.appConfirm(
            row.name + " 교사를 다시 활성화할까요? 이 교사는 다시 로그인해 기존 학급을 쓸 수 있습니다.",
            { title: "교사 다시 활성화", okLabel: "다시 활성화" }))) return;
          restore.disabled = true;
          try {
            await postJson(ENDPOINTS.teacherReactivate, { teacher_id: row.teacher_id });
            setStatus($("teacher-list-status"), row.name + " 교사를 다시 활성화했습니다.", "ok");
            await loadTeachers();
          } catch (error) {
            restore.disabled = false;
            setStatus($("teacher-list-status"), error.message, "error");
          }
        });
        actions.appendChild(restore);
      }
      item.appendChild(actions);
      list.appendChild(item);
    });
  }

  async function loadTeachers() {
    setStatus($("teacher-list-status"), "교사 목록을 불러오는 중입니다.", "");
    try {
      renderTeachers(await request(ENDPOINTS.teachers));
      setStatus($("teacher-list-status"), "", "");
    } catch (error) {
      $("teacher-list").textContent = "";
      setStatus($("teacher-list-status"), error.message, "error");
    }
  }

  async function loadExternalHosts() {
    setStatus($("external-host-status"), "사이트 승인 목록을 불러오는 중입니다.", "");
    try {
      var data = await request(ENDPOINTS.hosts, { method: "GET" });
      renderHosts(data);
      setStatus($("external-host-status"), "사이트 승인 목록을 갱신했습니다.", "ok");
    } catch (error) {
      setStatus($("external-host-status"), error.message, "error");
    }
  }

  async function handleHostAction(kind, host, button) {
    if (!host || !host.id) return;
    var payload = { host_id: host.id };
    var path = ENDPOINTS.hosts;
    if (kind === "approve" || kind === "reject") {
      payload.decision = kind;
      path += "/decision";
    } else {
      if (!(await window.appConfirm("이 사이트를 사용 중지할까요? 같은 학교의 관련 학급 링크도 더 이상 열 수 없습니다.", { title: "사이트 사용 중지", okLabel: "사용 중지", danger: true }))) return;
      payload.reason = "학교 관리자 사용 중지";
      path += "/revoke";
    }
    button.disabled = true;
    try {
      await request(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify(payload)
      });
      setStatus($("external-host-status"), kind === "approve" ? "사이트를 승인했습니다."
        : kind === "reject" ? "사이트 요청을 반려했습니다." : "사이트 사용을 중지했습니다.", "ok");
      await loadExternalHosts();
    } catch (error) {
      button.disabled = false;
      setStatus($("external-host-status"), error.message, "error");
    }
  }

  async function loadDashboard() {
    if (state.loading) return;
    state.loading = true;
    setStatus($("dashboard-status"), "집계를 불러오는 중입니다.", "");
    try {
      var data = await request(ENDPOINTS.dashboard + "?days=" + encodeURIComponent(state.period));
      renderDashboard(data);
      setStatus($("dashboard-status"), "집계를 갱신했습니다.", "ok");
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        showLogin();
        setStatus($("login-status"), "로그인이 만료되었거나 권한이 없습니다. 다시 로그인해 주세요.", "error");
      } else {
        setStatus($("dashboard-status"), error.message, "error");
      }
    } finally {
      state.loading = false;
    }
  }

  async function checkSession() {
    try {
      var profile = await request(ENDPOINTS.session, { method: "GET" });
      if (profile && profile.role === "school_admin") {
        showDashboard(profile);
        await loadDashboard();
        await loadTeacherRequests();
        await loadTeachers();
        await loadExternalHosts();
        return;
      }
      showLogin();
    } catch (error) {
      showLogin();
    }
  }

  async function handleLogin(event) {
    event.preventDefault();
    var email = $("login-email").value.trim();
    var password = $("login-password").value;
    if (!email || !password) {
      setStatus($("login-status"), "이메일과 비밀번호를 입력해 주세요.", "error");
      return;
    }
    setStatus($("login-status"), "로그인 중입니다.", "");
    try {
      var profile = await request(ENDPOINTS.login, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ login: email, password: password })
      });
      $("login-form").reset();
      setStatus($("login-status"), "", "");
      showDashboard(profile);
      await loadDashboard();
      await loadTeacherRequests();
      await loadTeachers();
      await loadExternalHosts();
    } catch (error) {
      setStatus($("login-status"), error.message, "error");
    }
  }

  async function handleLogout() {
    try {
      await request(ENDPOINTS.logout, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({})
      });
    } catch (error) {
      /* Clear the view even when the server session already expired. */
    }
    showLogin();
    setStatus($("login-status"), "로그아웃했습니다.", "ok");
  }

  document.addEventListener("DOMContentLoaded", function () {
    $("login-form").addEventListener("submit", handleLogin);
    $("logout-button").addEventListener("click", handleLogout);
    $("refresh-button").addEventListener("click", loadDashboard);
    $("class-detail-close").addEventListener("click", function () {
      $("class-detail").hidden = true;
      $("roster-body").textContent = "";
      $("seat-grid").textContent = "";
      $("seat-groups").textContent = "";
    });
    $("external-host-refresh").addEventListener("click", loadExternalHosts);
    $("teacher-request-refresh").addEventListener("click", loadTeacherRequests);
    $("teacher-request-status").addEventListener("change", loadTeacherRequests);
    $("teacher-list-refresh").addEventListener("click", loadTeachers);
    $("period-select").addEventListener("change", function (event) {
      var days = parseInt(event.target.value, 10);
      if (days === 7 || days === 28 || days === 90) {
        state.period = days;
        loadDashboard();
      }
    });
    checkSession();
  });
})();
