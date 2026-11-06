/* School administrator dashboard (B05).
 * Renders aggregate-only data from /api/essay/school-admin/*.
 * The client never receives or displays student names or individual records.
 */
(function () {
  "use strict";

  var ENDPOINTS = {
    session: "/api/essay/school-admin/session",
    login: "/api/essay/school-admin/login",
    logout: "/api/essay/school-admin/logout",
    dashboard: "/api/essay/school-admin/dashboard",
    hosts: "/api/essay/school-admin/external-hosts"
  };

  var METRIC_LABELS = {
    active_classes: "활성 학급",
    active_teachers: "활성 교사",
    active_students: "활성 학생",
    assignments_published: "게시 과제",
    assignments_with_submissions: "제출 있는 과제",
    submission_count: "제출 답안",
    participating_students: "제출 학생",
    game_events: "게임 활동 기록",
    game_students: "게임 활동 학생"
  };

  var CLASS_COLUMNS = [
    ["student_count", "학생 수"],
    ["assignments_published", "게시 과제"],
    ["submission_count", "제출 답안"],
    ["participating_students", "제출 학생"],
    ["game_events", "게임 활동 기록"]
  ];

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

  function cell(value, suppressedLabel) {
    var text = formatNumber(value);
    return text === null ? (suppressedLabel || "표시 안 함") : text;
  }

  function monthDay(value) {
    var date = new Date(value);
    if (isNaN(date.getTime())) return value || "";
    return (date.getMonth() + 1) + "/" + date.getDate();
  }

  function renderMetrics(metrics, suppressedNames) {
    suppressedNames = suppressedNames || [];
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
        detail.title = suppressedNames.indexOf(key) >= 0
          ? "보완 억제 또는 불완전한 집계로 값을 표시하지 않습니다."
          : "집계 최소 인원 미만이라 값을 표시하지 않습니다.";
      } else {
        detail.textContent = formatted;
      }
      wrapper.appendChild(term);
      wrapper.appendChild(detail);
      grid.appendChild(wrapper);
    });
  }

  function renderTrend(trend) {
    var chart = $("trend-chart");
    var body = $("trend-table-body");
    chart.textContent = "";
    body.textContent = "";

    var max = 0;
    trend.forEach(function (bucket) {
      if (typeof bucket.assignments_published === "number") {
        max = Math.max(max, bucket.assignments_published);
      }
      if (typeof bucket.submission_count === "number") {
        max = Math.max(max, bucket.submission_count);
      }
    });
    if (max === 0) max = 1;

    trend.forEach(function (bucket) {
      var group = document.createElement("div");
      group.className = "trend-group";

      var bars = document.createElement("div");
      bars.className = "trend-bars";

      var assignments = typeof bucket.assignments_published === "number"
        ? bucket.assignments_published : null;
      var submissions = typeof bucket.submission_count === "number" ? bucket.submission_count : null;

      var assignmentBar = document.createElement("div");
      assignmentBar.className = "trend-bar assignment" +
        (assignments ? "" : " is-empty");
      assignmentBar.style.height = assignments === null
        ? "2px"
        : Math.max(2, Math.round((assignments / max) * 150)) + "px";
      assignmentBar.title = assignments === null
        ? "게시 과제: 집계 기준에 따라 표시하지 않음"
        : "게시 과제 " + assignments + "개";

      var submissionBar = document.createElement("div");
      submissionBar.className = "trend-bar submission" + (submissions ? "" : " is-empty");
      submissionBar.style.height = submissions
        ? Math.max(2, Math.round((submissions / max) * 150)) + "px"
        : "2px";
      submissionBar.title = submissions === null
        ? "제출 답안: 집계 기준에 따라 표시하지 않음"
        : "제출 답안 " + submissions + "건";

      bars.appendChild(assignmentBar);
      bars.appendChild(submissionBar);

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
      if (assignments === null) {
        published.textContent = "표시 안 함";
        published.className = "is-suppressed";
      } else {
        published.textContent = String(assignments);
      }
      row.appendChild(published);
      var submittedCell = document.createElement("td");
      if (submissions === null) {
        submittedCell.textContent = "표시 안 함";
        submittedCell.className = "is-suppressed";
      } else {
        submittedCell.textContent = String(submissions);
      }
      row.appendChild(submittedCell);
      body.appendChild(row);
    });

    var publishedKnown = trend.every(function (bucket) {
      return typeof bucket.assignments_published === "number";
    });
    var totalAssignments = trend.reduce(function (sum, bucket) {
      return sum + (typeof bucket.assignments_published === "number"
        ? bucket.assignments_published : 0);
    }, 0);
    var knownSubmissions = trend.filter(function (bucket) {
      return typeof bucket.submission_count === "number";
    }).reduce(function (sum, bucket) {
      return sum + bucket.submission_count;
    }, 0);
    var hiddenBuckets = trend.filter(function (bucket) {
      return typeof bucket.submission_count !== "number";
    }).length;

    var summary;
    if (!publishedKnown) {
      summary = "선택한 기간의 과제·제출 수는 집계를 완전히 처리하지 못해 표시하지 않습니다.";
    } else if (trend.length && trend.every(function (bucket) { return bucket.suppressed; })) {
      summary = "선택한 기간에 과제 " + totalAssignments +
        "개를 게시했습니다. 제출 수는 보완 억제 또는 불완전한 집계로 표시하지 않습니다.";
    } else {
      summary = "선택한 기간에 과제 " + totalAssignments + "개를 게시했고, " +
        "표시 가능한 제출 답안은 " + knownSubmissions + "건입니다.";
      if (hiddenBuckets) {
        summary += " " + hiddenBuckets + "개 구간은 집계 기준에 따라 제출 수를 표시하지 않습니다.";
      }
    }
    $("trend-summary").textContent = summary;
  }

  function renderClasses(classes) {
    var body = $("class-table-body");
    var empty = $("class-empty");
    body.textContent = "";
    if (!classes.length) {
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    classes.forEach(function (row) {
      var tr = document.createElement("tr");
      var name = document.createElement("td");
      var parts = [row.grade, row.section].filter(function (part) {
        return typeof part === "string" && part.trim();
      });
      name.textContent = row.name + (parts.length ? " (" + parts.join(" ") + ")" : "");
      tr.appendChild(name);
      CLASS_COLUMNS.forEach(function (column) {
        var key = column[0];
        var td = document.createElement("td");
        var formatted = formatNumber(row[key]);
        if (formatted === null) {
          // null means the server withheld the value (small group or an
          // incomplete assignment scan); never render it as a real zero.
          td.textContent = "표시 안 함";
          td.className = "is-suppressed";
          td.title = "집계 최소 인원 미만이거나 집계를 완전히 처리하지 못해 값을 표시하지 않습니다.";
        } else {
          td.textContent = formatted;
        }
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
  }

  function renderDefinitions(definitions) {
    var list = $("definitions");
    list.textContent = "";
    Object.keys(definitions || {}).forEach(function (key) {
      var wrapper = document.createElement("div");
      var term = document.createElement("dt");
      term.textContent = key === "trend" ? "추세(7일 구간)" : (METRIC_LABELS[key] || key);
      var detail = document.createElement("dd");
      detail.textContent = definitions[key];
      wrapper.appendChild(term);
      wrapper.appendChild(detail);
      list.appendChild(wrapper);
    });
  }

  function renderDashboard(data) {
    var period = data.period || {};
    $("period-meta").textContent =
      "최근 " + (period.days || state.period) + "일 · " +
      monthDay(period.start) + " ~ " + monthDay(period.end) +
      (data.generated_at ? " · " + new Date(data.generated_at).toLocaleString("ko-KR") + " 기준" : "");

    var privacy = data.privacy || {};
    var suppressed = Array.isArray(privacy.suppressed_metrics)
      ? privacy.suppressed_metrics : [];
    renderMetrics(data.metrics || {}, suppressed);
    renderTrend(data.trend || []);
    renderClasses(data.classes || []);
    renderDefinitions(data.definitions || {});

    var completeness = $("completeness-note");
    var warnings = Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : [];
    if (completeness) {
      if (warnings.length) {
        completeness.textContent = warnings.join(" ");
        completeness.hidden = false;
      } else if (data.complete === false) {
        completeness.textContent =
          "일부 집계를 완전히 처리하지 못했습니다. 표시 안 함으로 표시된 값은 전체 통계가 아닙니다.";
        completeness.hidden = false;
      } else {
        completeness.textContent = "";
        completeness.hidden = true;
      }
    }

    var note = privacy.note || "";
    if (typeof privacy.hidden_class_count === "number" && privacy.hidden_class_count > 0) {
      note += " 이번 집계에서 " + privacy.hidden_class_count + "개 학급이 이 기준으로 제외되었습니다.";
    }
    $("privacy-note").textContent = note ||
      "학생 개인을 식별할 수 있는 값은 표시하지 않습니다.";

    $("disclaimer").textContent = data.disclaimer ||
      "게임 이용 기록은 출결·학습 성취·평가 결과가 아닙니다.";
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
    $("external-host-refresh").addEventListener("click", loadExternalHosts);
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
