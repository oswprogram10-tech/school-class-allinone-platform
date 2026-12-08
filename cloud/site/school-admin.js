/* School administrator pages (B05), redesigned 2026-12-07 as a "school plant plate".
 *
 * The left plate is the whole navigation menu: a real WAI-ARIA tree (ul role="tree")
 * is the source of truth for keyboard and screen readers; the stem, twigs and leaves
 * are an aria-hidden SVG drawn behind it. Only the APG Tree View keyboard rules are
 * followed (no APG example code is copied). No new dependency: the branches are few,
 * so hand-written cubic Bezier curves place them.
 *
 * Data comes from /api/essay/school-admin/* only. Counts, a read-only roster and the
 * seating plan are shown; answers and individual learning records are never requested.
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
    teacherReactivate: "/api/essay/school-admin/teachers/reactivate",
    status: "/api/cloud/status"
  };

  var METRICS = [
    { key: "active_classes", label: "운영 중인 학급" },
    { key: "active_teachers", label: "로그인할 수 있는 교사" },
    { key: "active_students", label: "등록된 학생" },
    { key: "assignments_published", label: "게시한 과제" },
    { key: "game_events", label: "게임 활동 기록" }
  ];

  var REQUEST_STATUSES = [
    { id: "pending", label: "대기" },
    { id: "approved", label: "승인됨" },
    { id: "completed", label: "가입 완료" },
    { id: "rejected", label: "반려" },
    { id: "revoked", label: "승인 취소" }
  ];

  var WITHHELD = "집계를 끝까지 하지 못해 값을 표시하지 않습니다.";
  var MAINTENANCE_BLOCKED = "점검 중에는 할 수 없습니다.";

  /* Plate geometry, in a 520 x 620 drawing. Branch order is the figure order. */
  var STEM = [
    [120, 600, 150, 500, 150, 430, 220, 360],
    [220, 360, 290, 290, 330, 250, 350, 170],
    [350, 170, 365, 110, 380, 70, 420, 40]
  ];
  var BRANCHES = [
    { id: "todo", name: "할 일", fig: 1, icon: "bud", seg: 2, t: 0.15, twig: [-54, -24], side: "l",
      dir: [-0.6, -0.8], step: 54, kidSide: "l", kidIcon: "bud" },
    { id: "sites", name: "외부 사이트·앱", fig: 2, icon: "tendril", seg: 0, t: 0.75, twig: [60, 10], side: "r" },
    { id: "teachers", name: "교사", fig: 3, icon: "leaf", seg: 1, t: 0.12, twig: [56, -2], side: "r",
      dir: [0.45, -0.89], step: 42, kidSide: "r", kidIcon: "leaf" },
    { id: "classes", name: "학급", fig: 4, icon: "bud", seg: 1, t: 0.3, twig: [-62, 12], side: "l",
      dir: [-0.36, -0.93], step: 44, kidSide: "l", kidIcon: "round" },
    { id: "stats", name: "학교 현황", fig: 5, icon: "fruit", seg: 0, t: 0.35, twig: [62, 6], side: "r" }
  ];
  /* How far a label sits from its icon, so leaves pointing at the label do not run under it. */
  var LABEL_GAP = { leaf: 38, "leaf-muted": 38, round: 30, tendril: 28, bud: 16, "bud-open": 16, fruit: 18 };
  var MAX_TEACHER_LEAVES = 4;
  var KID_LABEL_ROOM = 46;

  var state = {
    profile: null,
    period: 28,
    branch: null,
    classId: null,
    classTab: "seats",
    expanded: null,
    maintenance: false,
    requestStatus: "pending",
    rejecting: {},
    data: { dashboard: null, requests: null, pendingRequests: null, teachers: null, hosts: null, classDetail: null },
    errors: {},
    loading: {},
    zooming: false
  };
  /* Every screen draws the big plate. Phones are too narrow for kids to fan out along a twig, so there
     the stem grows a straight piece under the open branch and the kids hang in a column, one row each. */
  var PHONE_KID_ROW = 48;
  var phoneQuery = window.matchMedia ? window.matchMedia("(max-width: 767.98px)") : { matches: false };
  /* Login: plant beside the card from 1024px up; below that the plant stands above the card. */
  var loginWideQuery = window.matchMedia ? window.matchMedia("(min-width: 1024px)") : { matches: true };
  var reducedMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
  var toastTimer = null;
  var lastDrawnExpanded = null;

  function $(id) {
    return document.getElementById(id);
  }

  /* Small element builder: text always goes through textContent. */
  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (name) {
      var value = attrs[name];
      if (value === null || value === undefined || value === false) return;
      if (name === "text") node.textContent = value;
      else if (name === "className") node.className = value;
      else if (name === "on") Object.keys(value).forEach(function (type) { node.addEventListener(type, value[type]); });
      else if (name === "hidden") node.hidden = !!value;
      else if (name === "disabled") node.disabled = !!value;
      else node.setAttribute(name, value === true ? "" : String(value));
    });
    (children || []).forEach(function (child) {
      if (child === null || child === undefined || child === false) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function svgEl(tag, attrs) {
    var node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs || {}).forEach(function (name) { node.setAttribute(name, String(attrs[name])); });
    return node;
  }

  /* ------------------------------------------------------------------ requests */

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
      var message = payload && payload.error ? payload.error : "요청을 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요.";
      var failure = new Error(message);
      failure.status = response.status;
      failure.code = payload && payload.code;
      throw failure;
    }
    return payload;
  }

  function postJson(path, payload) {
    return request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(payload)
    });
  }

  /* ------------------------------------------------------------------ formats */

  function formatNumber(value) {
    if (typeof value !== "number" || !isFinite(value)) return null;
    return value.toLocaleString("ko-KR");
  }

  function clock(date) {
    var hours = date.getHours();
    var minutes = date.getMinutes();
    return (hours < 12 ? "오전 " : "오후 ") + (hours % 12 === 0 ? 12 : hours % 12) + ":" + (minutes < 10 ? "0" : "") + minutes;
  }

  function dayLabel(date, now) {
    var start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    var day = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    var diff = Math.round((start - day) / 86400000);
    if (diff === 0) return "오늘";
    if (diff === 1) return "어제";
    var text = (date.getMonth() + 1) + "월 " + date.getDate() + "일";
    return date.getFullYear() === now.getFullYear() ? text : date.getFullYear() + "년 " + text;
  }

  /* "오늘 오후 2:35", "어제 오전 9:02", "12월 5일 오후 12:32" — never seconds. */
  function when(value) {
    if (!value) return "";
    var date = new Date(value);
    if (isNaN(date.getTime())) return "";
    return dayLabel(date, new Date()) + " " + clock(date);
  }

  /* "12월 5일" (with the year only when it is not this year). */
  function dateOnly(value) {
    if (!value) return "";
    var date = new Date(value);
    if (isNaN(date.getTime())) return "";
    var now = new Date();
    var text = (date.getMonth() + 1) + "월 " + date.getDate() + "일";
    return date.getFullYear() === now.getFullYear() ? text : date.getFullYear() + "년 " + text;
  }

  function gradeLabel(grade) {
    var text = typeof grade === "string" ? grade.trim() : (typeof grade === "number" ? String(grade) : "");
    if (!text) return "학년 정보 없음";
    return /^[0-9]+$/.test(text) ? text + "학년" : text;
  }

  function gradeOrder(grade) {
    var number = parseInt(grade, 10);
    return isNaN(number) ? 99 : number;
  }

  function classTitle(room) {
    var name = typeof room.name === "string" && room.name.trim() ? room.name.trim() : "";
    if (name) return name;
    var parts = [];
    if (room.grade) parts.push(gradeLabel(room.grade));
    if (room.section) parts.push(/^[0-9]+$/.test(String(room.section)) ? room.section + "반" : String(room.section));
    return parts.join(" ") || "이름 없는 학급";
  }

  /* ------------------------------------------------------------------ toast */

  function closeToast() {
    clearTimeout(toastTimer);
    $("toast").hidden = true;
  }

  function toast(message, kind) {
    var box = $("toast");
    clearTimeout(toastTimer);
    $("toast-text").textContent = message;
    box.classList.toggle("is-error", kind === "error");
    box.hidden = false;
    var live = $(kind === "error" ? "toast-alert" : "toast-live");
    live.textContent = "";
    window.setTimeout(function () { live.textContent = message; }, 30);
    if (kind !== "error") toastTimer = window.setTimeout(closeToast, 6000);
  }

  /* ------------------------------------------------------------------ counts */

  function pendingHosts() {
    var hosts = state.data.hosts && Array.isArray(state.data.hosts.hosts) ? state.data.hosts.hosts : null;
    return hosts ? hosts.filter(function (host) { return host.status === "pending"; }) : null;
  }

  function activeHosts() {
    var hosts = state.data.hosts && Array.isArray(state.data.hosts.hosts) ? state.data.hosts.hosts : null;
    return hosts ? hosts.filter(function (host) { return host.status === "active"; }) : null;
  }

  function pendingRequestCount() {
    var data = state.data.pendingRequests;
    if (!data) return null;
    if (typeof data.pending_count === "number") return data.pending_count;
    return Array.isArray(data.requests) ? data.requests.length : null;
  }

  function teacherRows() {
    return state.data.teachers && Array.isArray(state.data.teachers.teachers) ? state.data.teachers.teachers : null;
  }

  function classRows() {
    return state.data.dashboard && Array.isArray(state.data.dashboard.classes) ? state.data.dashboard.classes : null;
  }

  function todoCount() {
    if (state.errors.requests || state.errors.hosts) return null;
    var requests = pendingRequestCount();
    var hosts = pendingHosts();
    if (requests === null && hosts === null) return null;
    return (requests || 0) + (hosts ? hosts.length : 0);
  }

  function studentTotal() {
    var rows = classRows();
    if (!rows) return null;
    return rows.reduce(function (sum, row) { return sum + (typeof row.student_count === "number" ? row.student_count : 0); }, 0);
  }

  function gradeGroups() {
    var rows = classRows() || [];
    var groups = {};
    rows.forEach(function (row) {
      var key = gradeLabel(row.grade);
      if (!groups[key]) groups[key] = { label: key, order: gradeOrder(row.grade), classes: [] };
      groups[key].classes.push(row);
    });
    return Object.keys(groups).map(function (key) { return groups[key]; }).sort(function (a, b) {
      return a.order - b.order || a.label.localeCompare(b.label, "ko");
    });
  }

  function branchCount(id) {
    var teachers = teacherRows();
    var classes = classRows();
    var active = activeHosts();
    if (id === "todo") {
      var count = todoCount();
      return count === null ? null : { text: count + "건", alert: count > 0, spoken: "대기 " + count + "건" };
    }
    if (id === "teachers" && teachers) return { text: teachers.length + "명", spoken: teachers.length + "명" };
    if (id === "classes" && classes) return { text: classes.length + "개", spoken: classes.length + "개" };
    if (id === "sites" && active) return { text: active.length + "개", spoken: "승인된 사이트 " + active.length + "개" };
    return null;
  }

  /* Children shown on the plate for one branch. */
  function branchKids(id) {
    if (id === "todo") {
      var requests = pendingRequestCount();
      var hosts = pendingHosts();
      return [
        { id: "todo:requests", text: "교사 가입 신청", count: requests, alert: requests > 0, target: "requests" },
        { id: "todo:sites", text: "외부 사이트 승인", count: hosts ? hosts.length : null, alert: hosts && hosts.length > 0, target: "host-requests" }
      ];
    }
    if (id === "teachers") {
      var rows = teacherRows() || [];
      var kids = rows.slice(0, MAX_TEACHER_LEAVES).map(function (row) {
        return { id: "teacher:" + row.teacher_id, text: row.name || "이름 없음", muted: row.state !== "active",
          suffix: row.state !== "active" ? "비활성" : "", target: "teacher:" + row.teacher_id };
      });
      if (rows.length > MAX_TEACHER_LEAVES) {
        kids.push({ id: "teacher:more", text: "외 " + (rows.length - MAX_TEACHER_LEAVES) + "명", target: "teacher-table" });
      }
      return kids;
    }
    if (id === "classes") {
      return gradeGroups().map(function (group) {
        return { id: "grade:" + group.label, text: group.label, count: group.classes.length, countUnit: "개",
          target: "grade:" + group.label };
      });
    }
    return [];
  }

  /* ------------------------------------------------------------------ tree */

  function branchById(id) {
    for (var i = 0; i < BRANCHES.length; i += 1) if (BRANCHES[i].id === id) return BRANCHES[i];
    return BRANCHES[0];
  }

  function countBadge(count, alert, unit) {
    if (count === null || count === undefined) return null;
    var text = typeof count === "number" ? String(count) + (unit || "") : count;
    return el("span", { className: "sa-count" + (alert ? " is-alert" : ""), text: text, "aria-hidden": "true" });
  }

  function buildTree() {
    var tree = $("plate-tree");
    var focusedId = document.activeElement && document.activeElement.getAttribute
      ? document.activeElement.getAttribute("data-node") : null;
    tree.textContent = "";
    BRANCHES.forEach(function (branch) {
      var kids = branchKids(branch.id);
      var count = branchCount(branch.id);
      var expanded = state.expanded === branch.id && kids.length > 0;
      var current = state.branch === branch.id;
      var label = branch.name + (count ? ", " + count.spoken : "");
      var item = el("li", {
        role: "treeitem", "data-node": branch.id, "data-branch": branch.id, "aria-label": label,
        "aria-current": current ? "page" : null, "aria-expanded": kids.length ? String(expanded) : null,
        tabindex: "-1", className: "sa-ti is-main" + (current ? " is-current" : "")
      }, [
        el("span", { className: "sa-node", "data-side": branch.side }, [
          el("span", { className: "sa-node-icon", "data-icon": branch.icon, "aria-hidden": "true" }),
          el("span", { className: "sa-node-text", text: branch.name }),
          count ? countBadge(count.text, count.alert) : null
        ])
      ]);
      if (kids.length) {
        var group = el("ul", { role: "group", className: "sa-tg", hidden: !expanded });
        kids.forEach(function (kid) {
          var kidLabel = kid.text + (kid.suffix ? ", " + kid.suffix : "") +
            (kid.count !== null && kid.count !== undefined ? ", " + kid.count + (kid.countUnit || "건") : "");
          group.appendChild(el("li", {
            role: "treeitem", "data-node": kid.id, "data-branch": branch.id, "data-target": kid.target,
            "aria-label": kidLabel, tabindex: "-1", className: "sa-ti is-kid" + (kid.muted ? " is-muted" : "")
          }, [
            el("span", { className: "sa-node", "data-side": branch.kidSide }, [
              el("span", { className: "sa-node-icon", "data-icon": branch.kidIcon, "aria-hidden": "true" }),
              el("span", { className: "sa-node-text", text: kid.text, title: kid.text }),
              kid.suffix ? el("span", { className: "sa-node-note", text: kid.suffix, "aria-hidden": "true" }) : null,
              countBadge(kid.count, kid.alert, kid.countUnit)
            ])
          ]));
        });
        item.appendChild(group);
      }
      tree.appendChild(item);
    });
    var focusable = (focusedId && tree.querySelector('[data-node="' + cssEscape(focusedId) + '"]')) ||
      tree.querySelector('[aria-current="page"]') || tree.querySelector('[role="treeitem"]');
    if (focusable) focusable.tabIndex = 0;
    if (focusedId && focusable && focusable.getAttribute("data-node") === focusedId) focusable.focus({ preventScroll: true });
    drawPlate();
  }

  function cssEscape(value) {
    return window.CSS && CSS.escape ? CSS.escape(value) : String(value).replace(/["\\]/g, "\\$&");
  }

  function visibleItems() {
    return Array.prototype.filter.call($("plate-tree").querySelectorAll('[role="treeitem"]'), function (item) {
      var group = item.parentElement && item.parentElement.closest('[role="group"]');
      return !group || !group.hidden;
    });
  }

  function focusItem(item) {
    if (!item) return;
    Array.prototype.forEach.call($("plate-tree").querySelectorAll('[role="treeitem"]'), function (other) {
      other.tabIndex = other === item ? 0 : -1;
    });
    item.focus();
  }

  function setExpanded(id, open) {
    state.expanded = open ? id : (state.expanded === id ? null : state.expanded);
    buildTree();
  }

  function activateItem(item) {
    if (state.zooming) return;
    var branch = item.getAttribute("data-branch");
    var target = item.getAttribute("data-target");
    var icon = $("plate-art").querySelector('[data-node="' + cssEscape(item.getAttribute("data-node")) + '"]');
    zoomInto(icon, function () {
      navigate(branch, { target: target || null, focusContent: true, arriving: true });
    });
  }

  function onTreeKey(event) {
    var item = event.target.closest('[role="treeitem"]');
    if (!item) return;
    var items = visibleItems();
    var index = items.indexOf(item);
    var isMain = item.classList.contains("is-main");
    var expandable = item.hasAttribute("aria-expanded");
    var handled = true;
    switch (event.key) {
      case "ArrowDown": focusItem(items[Math.min(items.length - 1, index + 1)]); break;
      case "ArrowUp": focusItem(items[Math.max(0, index - 1)]); break;
      case "Home": focusItem(items[0]); break;
      case "End": focusItem(items[items.length - 1]); break;
      case "ArrowRight":
        if (expandable && item.getAttribute("aria-expanded") === "false") {
          setExpanded(item.getAttribute("data-node"), true);
          focusItem($("plate-tree").querySelector('[data-node="' + cssEscape(item.getAttribute("data-node")) + '"]'));
        } else if (expandable) {
          focusItem(item.querySelector('[role="group"] [role="treeitem"]'));
        }
        break;
      case "ArrowLeft":
        if (expandable && item.getAttribute("aria-expanded") === "true") {
          setExpanded(item.getAttribute("data-node"), false);
          focusItem($("plate-tree").querySelector('[data-node="' + cssEscape(item.getAttribute("data-node")) + '"]'));
        } else if (!isMain) {
          focusItem(item.parentElement.closest('[role="treeitem"]'));
        }
        break;
      case "Enter":
      case " ":
        activateItem(item);
        break;
      default:
        handled = false;
    }
    if (handled) {
      event.preventDefault();
      event.stopPropagation();
    }
  }

  function onTreeClick(event) {
    var item = event.target.closest('[role="treeitem"]');
    if (!item || !event.target.closest(".sa-node")) return;
    event.stopPropagation();
    activateItem(item);
  }

  /* ------------------------------------------------------------------ plate drawing */

  function bezier(points, t) {
    var u = 1 - t;
    return [
      u * u * u * points[0] + 3 * u * u * t * points[2] + 3 * u * t * t * points[4] + t * t * t * points[6],
      u * u * u * points[1] + 3 * u * u * t * points[3] + 3 * u * t * t * points[5] + t * t * t * points[7]
    ];
  }

  function pct(value, total) {
    return (value / total * 100).toFixed(2) + "%";
  }

  /* Plate symbols, drawn as a botanical plate: outline, a shaded lower half,
   * midrib and side veins, a thin highlight, and a stalk. Origin = twig end,
   * leaves point along +x. Sizes match the earlier plain symbols so label
   * gaps (LABEL_GAP) still hold. */
  var ICON_PARTS = {
    leaf: [
      ["path", { d: "M-5.5 1.8 C -3.4 0.9, -1.6 0.2, 0 0", "class": "sa-petiole" }],
      ["path", { d: "M0 0 C 4 -7, 13 -11.5, 22 -8.5 C 26 -7, 29 -3.5, 31 0 C 27 5, 19 10, 10 9 C 5 8.5, 1.5 4.5, 0 0 Z", "class": "sa-leaf-shape" }],
      ["path", { d: "M0.6 0.4 C 10 0.9, 21 0.7, 30.4 0.2 C 26.4 5, 18.8 9.4, 10 8.4 C 5.2 7.9, 2 4.4, 0.6 0.4 Z", "class": "sa-shade" }],
      ["path", { d: "M0.5 -0.75 C 10 -1.1, 21 -0.6, 30.5 0 C 21 0.6, 10 1.1, 0.5 0.75 Z", "class": "sa-midrib" }],
      ["path", { d: "M6 -0.8 C 8 -3.6, 10.6 -5.6, 13.6 -7.3 M12.6 -0.8 C 15 -3.6, 17.6 -5.6, 20.6 -6.8 M19 -0.6 C 21 -2.8, 23 -4, 25.6 -4.6 M5.6 0.8 C 7.6 3.6, 9.6 5.6, 12 7.6 M12 0.8 C 14.6 3.6, 17 5.6, 19.6 6.8 M18.6 0.6 C 21 2.8, 23 4, 25.6 4.4", "class": "sa-vein-side" }],
      ["path", { d: "M5 -4.4 C 9.6 -8.2, 15.6 -9.8, 21 -8.2", "class": "sa-light" }]
    ],
    round: [
      ["path", { d: "M-5 1.6 C -3.2 0.8, -1.5 0.2, 0 0", "class": "sa-petiole" }],
      ["path", { d: "M0 0 C -0.4 -6.4, 5 -11.6, 11.6 -11.6 C 18.2 -11.6, 22.6 -6.4, 22.6 0 C 22.6 6.6, 17.6 11.6, 11 11.6 C 4.6 11.6, 0.4 6.2, 0 0 Z", "class": "sa-round-shape" }],
      ["path", { d: "M0.5 0.4 L 22 0.4 C 21.8 6.4, 17.2 11, 11 11 C 5 11, 1 6, 0.5 0.4 Z", "class": "sa-shade" }],
      ["path", { d: "M0.5 -0.65 C 8 -0.8, 15 -0.5, 21.6 0 C 15 0.5, 8 0.8, 0.5 0.65 Z", "class": "sa-midrib" }],
      ["path", { d: "M1 -0.6 C 4 -4.4, 8 -7.6, 12.6 -9.4 M1 0.6 C 4 4.4, 8 7.6, 12.6 9.4 M8.6 -0.6 C 11.6 -3.2, 14.6 -5, 18.4 -6.2 M8.6 0.6 C 11.6 3.2, 14.6 5, 18.4 6.2", "class": "sa-vein-side" }],
      ["path", { d: "M3.2 -5.6 C 5.2 -9, 8.6 -10.6, 12.6 -10.4", "class": "sa-light" }]
    ],
    bud: [
      ["path", { d: "M0 -15 C 4.6 -11, 7.6 -6, 7 -1 C 6.6 3.6, 3.6 5.6, 0 5.6 C -3.6 5.6, -6.6 3.6, -7 -1 C -7.6 -6, -4.6 -11, 0 -15 Z", "class": "sa-bud-shape" }],
      ["path", { d: "M0.4 -14.2 C 4.6 -10.6, 7.2 -5.8, 6.6 -1 C 6.2 3.2, 3.4 5.2, 0.4 5.2 C 2.4 0.6, 2.6 -8, 0.4 -14.2 Z", "class": "sa-shade" }],
      ["path", { d: "M0 -14.6 C -2.6 -9, -2.6 -2, -0.6 5 M0 -14.6 C 2.6 -8, 3.8 -2, 3.2 4.8", "class": "sa-bud-seam" }],
      ["path", { d: "M-4.6 -5.6 C -4.4 -8.8, -3 -11.4, -1.4 -13", "class": "sa-light" }],
      ["path", { d: "M0.4 6.6 C -4.4 7.2, -8.4 4.4, -9 -2.6 C -6.4 -0.4, -3.6 1.8, 0.4 3.2 Z M-0.4 6.6 C 4.4 7.2, 8.4 4.4, 9 -2.6 C 6.4 -0.4, 3.6 1.8, -0.4 3.2 Z", "class": "sa-sepal" }]
    ],
    fruit: [
      ["path", { d: "M0 -9.4 C 0 -12, 0.8 -13.8, 2.8 -14.8", "class": "sa-petiole" }],
      ["path", { d: "M2.4 -13.8 C 4.4 -16.4, 8 -16.6, 10 -15 C 8 -12.8, 4.6 -12.6, 2.4 -13.8 Z", "class": "sa-leaf-shape is-tiny" }],
      ["circle", { cx: 0, cy: 0.6, r: 9.6, "class": "sa-fruit-shape" }],
      ["path", { d: "M6.6 -5.6 C 10.6 -1, 9.6 7, 3 9.6 C -2 11.4, -7 9.4, -8.4 5.4 C -3.6 8.4, 3.4 7.4, 6.6 -5.6 Z", "class": "sa-shade" }],
      ["path", { d: "M0 -6.4 L -3.8 -8.4 L -1.2 -8.9 L -1.6 -11.4 L 0 -9.6 L 1.6 -11.4 L 1.2 -8.9 L 3.8 -8.4 Z", "class": "sa-calyx" }],
      ["path", { d: "M-5.8 -2.4 C -5.4 -5, -3.6 -6.6, -1.6 -7", "class": "sa-fruit-gloss" }],
      ["path", { d: "M-2.6 3.6 h0.01 M2.2 5.4 h0.01 M3.6 0.4 h0.01", "class": "sa-fruit-dots" }]
    ],
    tendril: [
      ["path", { d: "M2.6 -1.2 C 1.6 -5.8, 4.2 -9.4, 8 -10.6 C 8.8 -6.8, 6.6 -3.2, 2.6 -1.2 Z", "class": "sa-leaf-shape is-tiny" }],
      ["path", { d: "M3 -1.8 C 4.4 -4.6, 5.8 -7, 7.6 -9.4", "class": "sa-vein-side" }],
      ["path", { d: "M0 0 C 12 -6, 22 4, 14 12", "class": "sa-tendril" }],
      ["path", { d: "M14 12 C 9 17, 2 12, 6 7 C 8 4.6, 11 6, 9.6 8.4", "class": "sa-tendril is-fine" }]
    ]
  };
  ICON_PARTS["leaf-muted"] = ICON_PARTS.leaf;
  ICON_PARTS["bud-open"] = ICON_PARTS.bud.slice(0, 4).concat([
    ["path", { d: "M-2.4 -12.6 C -1.8 -17, 1.8 -17, 2.4 -12.6 C 1.2 -11.6, -1.2 -11.6, -2.4 -12.6 Z", "class": "sa-bloom-tip" }]
  ], ICON_PARTS.bud.slice(4));

  function iconGroup(type, x, y, rotate, extra) {
    var group = svgEl("g", { transform: "translate(" + x.toFixed(1) + " " + y.toFixed(1) + ") rotate(" + (rotate || 0) + ")" + (extra || ""),
      "class": "sa-ic sa-ic-" + type, "data-icon": type, "data-rotate": String(rotate || 0) });
    (ICON_PARTS[type] || []).forEach(function (part) {
      var attrs = {};
      Object.keys(part[1]).forEach(function (key) { attrs[key] = part[1][key]; });
      if (type === "bud-open" && attrs["class"] === "sa-bud-shape") attrs["class"] += " is-alert";
      group.appendChild(svgEl(part[0], attrs));
    });
    return group;
  }

  function growPath(path, delay) {
    if (reducedMotion.matches || typeof path.getTotalLength !== "function") return;
    var length = path.getTotalLength();
    path.style.strokeDasharray = length + " " + length;
    path.style.strokeDashoffset = String(length);
    path.getBoundingClientRect();
    path.style.transition = "stroke-dashoffset 0.6s ease-out " + (delay || 0) + "s";
    path.style.strokeDashoffset = "0";
  }

  function drawPlate() {
    var tree = $("plate-tree");
    if ($("plate").hidden) return;
    drawWidePlate(tree);
  }

  var CURL = "M420 40 C 440 26, 462 34, 452 50 C 446 58, 436 54, 438 46";

  function twigPath(anchor, tx, ty) {
    return "M" + anchor[0].toFixed(1) + " " + anchor[1].toFixed(1) + " Q " + ((anchor[0] + tx) / 2).toFixed(1) + " " +
      ((anchor[1] + ty) / 2 - 8).toFixed(1) + " " + tx.toFixed(1) + " " + ty.toFixed(1);
  }

  function mainRotate(branch) {
    return branch.icon === "leaf" || branch.icon === "tendril" ? (branch.twig[0] < 0 ? 200 : -20) : 0;
  }

  /* Login: the school's plant without labels (no data before sign-in). Drawn once. */
  function drawLoginPlant() {
    var art = $("login-art");
    if (!art || art.firstChild) return;
    art.appendChild(svgEl("path", { d: "M40 604 C 160 598, 300 600, 470 606", "class": "sa-ground" }));
    art.appendChild(svgEl("path", { d: stemPath(null), "class": "sa-stem-line" }));
    art.appendChild(svgEl("path", { d: CURL, "class": "sa-curl" }));
    BRANCHES.forEach(function (branch) {
      var anchor = bezier(STEM[branch.seg], branch.t);
      var tx = anchor[0] + branch.twig[0];
      var ty = anchor[1] + branch.twig[1];
      art.appendChild(svgEl("path", { d: twigPath(anchor, tx, ty), "class": "sa-twig" }));
      art.appendChild(iconGroup(branch.icon, tx, ty, mainRotate(branch)));
    });
  }

  /* Login: a twig from the stem to the ring on the login card, measured from where both are on screen. */
  function drawLoginTwig() {
    var section = $("login-panel");
    var svg = $("login-twig");
    var art = $("login-art");
    var ring = $("login-ring");
    if (!svg || !art || !ring || section.hidden) return;
    svg.textContent = "";
    var box = section.getBoundingClientRect();
    var ctm = art.getScreenCTM && art.getScreenCTM();
    if (!box.width || !ctm) return;
    svg.setAttribute("viewBox", "0 0 " + box.width.toFixed(1) + " " + box.height.toFixed(1));
    var stacked = !loginWideQuery.matches;
    var unit = bezier(STEM[1], stacked ? 0.42 : 0.62);
    var point = art.createSVGPoint();
    point.x = unit[0];
    point.y = unit[1];
    point = point.matrixTransform(ctm);
    var px = point.x - box.left;
    var py = point.y - box.top;
    var spot = ring.getBoundingClientRect();
    var rx = spot.left + spot.width / 2 - box.left;
    var ry = spot.top + spot.height / 2 - box.top;
    var d = "M" + px.toFixed(1) + " " + py.toFixed(1) + " C " + (stacked
      ? (px + (rx - px) * 0.8).toFixed(1) + " " + (py - 6).toFixed(1) + ", " + (rx + 4).toFixed(1) + " " + (py + (ry - py) * 0.45).toFixed(1)
      : (px + (rx - px) * 0.35).toFixed(1) + " " + (py - 60).toFixed(1) + ", " + (rx - (rx - px) * 0.5).toFixed(1) + " " + (ry - 10).toFixed(1)) +
      ", " + rx.toFixed(1) + " " + ry.toFixed(1);
    var twig = svgEl("path", { d: d, "class": "sa-twig sa-login-twig-line" });
    svg.appendChild(twig);
    if (typeof twig.getTotalLength === "function") {
      var at = twig.getPointAtLength(twig.getTotalLength() * (stacked ? 0.38 : 0.42));
      svg.appendChild(iconGroup("leaf", at.x, at.y, stacked ? -15 : -40, stacked ? " scale(0.7)" : " scale(0.85)"));
    }
    svg.appendChild(svgEl("circle", { cx: rx.toFixed(1), cy: ry.toFixed(1), r: "6.5", "class": "sa-login-ring-dot" }));
  }

  function showLoginPlant() {
    drawLoginPlant();
    drawLoginTwig();
  }

  /* Phones: where the stem grows a straight piece for the open branch's kids (null when nothing is open). */
  function phoneOpening(tree, unit) {
    var opening = null;
    BRANCHES.forEach(function (branch) {
      var item = tree.querySelector('[data-node="' + branch.id + '"]');
      if (!item || item.getAttribute("aria-expanded") !== "true") return;
      var anchor = bezier(STEM[branch.seg], branch.t);
      var ty = anchor[1] + branch.twig[1];
      var count = item.querySelectorAll('[role="group"] > [role="treeitem"]').length;
      opening = { id: branch.id, cut: Math.max(ty + 26 * unit, anchor[1] + 4), rows: count,
        extra: count * PHONE_KID_ROW * unit + 8 * unit };
    });
    return opening;
  }

  /* The stem as a polyline; below the cut it is moved down by extra, joined by a straight upright piece. */
  function stemPath(opening) {
    if (!opening) return "M120 600 C150 500 150 430 220 360 C290 290 330 250 350 170 C365 110 380 70 420 40";
    var cut = opening.cut;
    var extra = opening.extra;
    var d = "";
    var prev = null;
    STEM.forEach(function (seg, segIndex) {
      for (var i = segIndex ? 1 : 0; i <= 24; i += 1) {
        var point = bezier(seg, i / 24);
        if (prev && (prev[1] > cut) !== (point[1] > cut)) {
          var k = (prev[1] - cut) / (prev[1] - point[1]);
          var x = prev[0] + (point[0] - prev[0]) * k;
          var low = (cut + extra).toFixed(1);
          var high = cut.toFixed(1);
          /* The new piece of stem sways a little instead of standing as a ruler-straight line. */
          var sway = " C" + (x + 7).toFixed(1) + " " + (cut + extra * 0.66).toFixed(1) + " " + (x - 7).toFixed(1) + " " +
            (cut + extra * 0.33).toFixed(1) + " ";
          d += prev[1] > cut ? " L" + x.toFixed(1) + " " + low + sway + x.toFixed(1) + " " + high
            : " L" + x.toFixed(1) + " " + high + " C" + (x - 7).toFixed(1) + " " + (cut + extra * 0.33).toFixed(1) + " " +
              (x + 7).toFixed(1) + " " + (cut + extra * 0.66).toFixed(1) + " " + x.toFixed(1) + " " + low;
        }
        d += (d ? " L" : "M") + point[0].toFixed(1) + " " + (point[1] > cut ? point[1] + extra : point[1]).toFixed(1);
        prev = point;
      }
    });
    return d;
  }

  /* The botanical plate. Labels are placed in % of the 520 x 620 stage (taller on a phone with an open branch). */
  function drawWidePlate(tree) {
    var art = $("plate-art");
    var stage = $("plate-stage");
    var phone = phoneQuery.matches;
    var stageWidth = stage.getBoundingClientRect().width || window.innerWidth;
    var unit = 520 / stageWidth;
    var opening = phone ? phoneOpening(tree, unit) : null;
    var extra = opening ? opening.extra : 0;
    var height = 620 + extra;
    art.textContent = "";
    art.setAttribute("viewBox", "0 0 520 " + height.toFixed(1));
    art.removeAttribute("width");
    art.removeAttribute("height");
    stage.style.aspectRatio = opening ? "520 / " + height.toFixed(1) : "";
    var grow = state.expanded !== lastDrawnExpanded;
    lastDrawnExpanded = state.expanded;
    /* Seconds since login; the tree is rebuilt as data arrives, so the fade carries on from where it was. */
    var sinceLogin = state.loginAt ? (Date.now() - state.loginAt) / 1000 : 9;
    var popLabels = sinceLogin < 1.2;
    art.appendChild(svgEl("path", { d: "M40 " + (604 + extra) + " C 160 " + (598 + extra) + ", 300 " + (600 + extra) + ", 470 " + (606 + extra),
      "class": "sa-ground" }));
    art.appendChild(svgEl("path", { d: stemPath(opening), "class": "sa-stem-line" }));
    art.appendChild(svgEl("path", { d: CURL, "class": "sa-curl" }));
    var nodes = [];
    var stageMin = 360;
    BRANCHES.forEach(function (branch) {
      var item = tree.querySelector('[data-node="' + branch.id + '"]');
      if (!item) return;
      var anchor = bezier(STEM[branch.seg], branch.t);
      var tx = anchor[0] + branch.twig[0];
      var ty = anchor[1] + branch.twig[1];
      if (opening && branch.id !== opening.id && anchor[1] > opening.cut) {
        anchor = [anchor[0], anchor[1] + extra];
        ty += extra;
      }
      var open = item.getAttribute("aria-expanded") === "true";
      var current = state.branch === branch.id;
      art.appendChild(svgEl("path", { d: twigPath(anchor, tx, ty), "class": "sa-twig" + (current || open ? " is-open" : "") }));
      var count = branch.id === "todo" ? todoCount() : null;
      var icon = branch.icon === "bud" && branch.id === "todo" && count > 0 ? "bud-open" : branch.icon;
      var mainIcon = iconGroup(icon, tx, ty, mainRotate(branch));
      mainIcon.setAttribute("data-node", branch.id);
      art.appendChild(mainIcon);
      placeNode(item, tx, ty, branch.side, LABEL_GAP[icon], height);
      /* Right after login the same plant stands there; its labels come in one by one. */
      if (popLabels && !reducedMotion.matches) {
        item.style.animationDelay = (nodes.length * 0.07 - sinceLogin).toFixed(2) + "s";
        item.classList.add("sa-pop");
      }
      nodes.push(item);
      if (!open) return;
      /* Kid labels are 44px tall and sit step units apart: keep the stage wide enough that they never touch. */
      if (!phone) stageMin = Math.max(stageMin, Math.ceil(KID_LABEL_ROOM * 520 / (Math.abs(branch.dir[1]) * branch.step)));
      var kids = item.querySelectorAll('[role="group"] > [role="treeitem"]');
      var d = "M" + tx.toFixed(1) + " " + ty.toFixed(1);
      var px = tx;
      var py = ty;
      var kidIcons = [];
      Array.prototype.forEach.call(kids, function (kid, index) {
        var kx = tx + branch.dir[0] * branch.step * (index + 1);
        var ky = ty + branch.dir[1] * branch.step * (index + 1);
        var room = null;
        if (opening) {
          /* Phone: a column straight under the branch, one 48px row per kid, labels kept on screen. */
          kx = tx;
          ky = opening.cut + 4 * unit + PHONE_KID_ROW * unit * (index + 0.5);
          d += " Q " + (kx + 7).toFixed(1) + " " + ((py + ky) / 2).toFixed(1) + " " + kx.toFixed(1) + " " + ky.toFixed(1);
        } else {
          d += " Q " + ((px + kx) / 2 + 6).toFixed(1) + " " + ((py + ky) / 2 + 4).toFixed(1) + " " + kx.toFixed(1) + " " + ky.toFixed(1);
        }
        px = kx;
        py = ky;
        var type = branch.kidIcon;
        if (kid.classList.contains("is-muted")) type = "leaf-muted";
        if (branch.kidIcon === "bud") type = kid.querySelector(".sa-count.is-alert") ? "bud-open" : "bud";
        var kidIcon = iconGroup(type, kx, ky, type === "bud" || type === "bud-open" ? 0 : (branch.kidSide === "r" ? -25 : 205));
        kidIcon.setAttribute("data-node", kid.getAttribute("data-node"));
        kidIcons.push(kidIcon);
        if (opening) {
          var gap = LABEL_GAP[type] || 16;
          room = Math.floor(branch.kidSide === "r" ? stageWidth - (kx + gap) / unit - 6 : (kx - gap) / unit - 6);
        }
        placeNode(kid, kx, ky, branch.kidSide, LABEL_GAP[type], height, room);
      });
      var twig = svgEl("path", { d: d, "class": "sa-twig sa-kid-twig" });
      art.appendChild(twig);
      kidIcons.forEach(function (icon, index) {
        if (grow && !reducedMotion.matches) {
          icon.style.animationDelay = (0.12 + index * 0.08) + "s";
          icon.classList.add("sa-pop");
        }
        art.appendChild(icon);
      });
      if (grow) {
        growPath(twig, 0);
        Array.prototype.forEach.call(kids, function (kid, index) {
          if (reducedMotion.matches) return;
          kid.style.animationDelay = (0.12 + index * 0.08) + "s";
          kid.classList.add("sa-pop");
        });
      }
    });
    stage.style.setProperty("--sa-stage-min", stageMin + "px");
    var root = $("plate-root");
    root.textContent = state.profile && state.profile.school_name ? state.profile.school_name : "";
    root.style.top = opening ? pct(591.5 + extra, height) : "";
  }

  function placeNode(item, x, y, side, gap, height, room) {
    var node = item.querySelector(".sa-node");
    gap = gap || 16;
    node.style.left = pct(side === "r" ? x + gap : x - gap, 520);
    node.style.top = pct(y, height || 620);
    node.style.maxWidth = room ? room + "px" : "";
  }



  /* ------------------------------------------------------------------ navigation */

  function hashFor(branch, classId) {
    if (!branch) return "";
    return "#" + branch + (classId ? "/" + encodeURIComponent(classId) : "");
  }

  function parseHash() {
    var raw = (window.location.hash || "").replace(/^#/, "");
    var parts = raw.split("/");
    var branch = parts[0];
    var known = BRANCHES.some(function (item) { return item.id === branch; });
    if (!known) return null;
    var classId = null;
    if (branch === "classes" && parts[1]) {
      try { classId = decodeURIComponent(parts.slice(1).join("/")); } catch (error) { classId = null; }
    }
    return { branch: branch, classId: classId };
  }

  function navigate(branch, options) {
    options = options || {};
    var classId = branch === "classes" ? (options.classId || null) : null;
    var hash = hashFor(branch, classId);
    if (window.location.hash !== hash) {
      var url = hash || window.location.pathname + window.location.search;
      if (options.replace) history.replaceState(null, "", url);
      else history.pushState(null, "", url);
    }
    show(branch, classId, options);
  }

  function show(branch, classId, options) {
    options = options || {};
    if (!branch) {
      showPlant(options);
      return;
    }
    var changed = state.branch !== branch || state.classId !== classId;
    var entering = !state.branch || state.branch !== branch;
    state.branch = branch;
    state.classId = classId;
    if (branchKids(branch).length) state.expanded = branch;
    else if (changed) state.expanded = null;
    setView(false);
    if (entering) setBackdrop(branch);
    if (options.arriving && !reducedMotion.matches) {
      var main = $("main");
      main.classList.remove("is-arriving");
      main.getBoundingClientRect();
      main.classList.add("is-arriving");
    }
    if (classId && (!state.data.classDetail || state.data.classDetail.id !== classId)) loadClassDetail(classId);
    Array.prototype.forEach.call(document.querySelectorAll(".sa-panel"), function (panel) {
      panel.hidden = panel.getAttribute("data-branch") !== branch;
    });
    renderPanel(branch);
    renderChrome();
    buildTree();
    if (options.target) revealTarget(options.target);
    else if (options.focusContent) focusHeading();
  }

  /* ------------------------------------------------------------------ plant view and zoom */

  /* The first screen holds the plant alone. Opening an item hides it, and the
   * item's leaf (or bud, fruit) stays enlarged behind the item's content. */
  function setView(plant) {
    document.body.classList.toggle("is-plant", plant);
    document.body.classList.toggle("is-item", !plant);
    $("plate").hidden = !plant;
    $("item-bar").hidden = plant;
    $("item-backdrop").hidden = plant;
    if (plant) $("main").classList.remove("is-arriving");
  }

  function showPlant(options) {
    var from = state.branch;
    state.branch = null;
    state.classId = null;
    Array.prototype.forEach.call(document.querySelectorAll(".sa-panel"), function (panel) { panel.hidden = true; });
    setView(true);
    renderChrome();
    buildTree();
    if (options.returning && !reducedMotion.matches) {
      var plate = $("plate");
      plate.classList.remove("is-returning");
      plate.getBoundingClientRect();
      plate.classList.add("is-returning");
    }
    if (options.focusContent || options.returning) {
      var tree = $("plate-tree");
      var item = (from && tree.querySelector('[data-node="' + cssEscape(from) + '"]')) || tree.querySelector('[role="treeitem"]');
      if (item) focusItem(item);
      window.scrollTo(0, 0);
    }
  }

  function goPlant() {
    if (state.zooming) return;
    navigate(null, { returning: true });
  }

  function backdropIcon(branchId) {
    var branch = branchById(branchId);
    if (branch.id === "todo") return todoCount() > 0 ? "bud-open" : "bud";
    return branch.icon;
  }

  function setBackdrop(branchId) {
    var art = $("backdrop-art");
    art.textContent = "";
    var type = backdropIcon(branchId);
    var rotate = type === "leaf" ? -18 : (type === "tendril" ? -10 : 0);
    var outer = svgEl("g", {});
    outer.appendChild(iconGroup(type, 0, 0, rotate));
    art.appendChild(outer);
    $("item-backdrop").setAttribute("data-icon", type);
    var box = outer.getBBox();
    if (!box.width) return;
    /* Crop to the middle of the symbol so its body, not the empty corners, fills the screen. */
    var cropX = box.width * 0.12;
    var cropY = box.height * 0.12;
    art.setAttribute("viewBox", [box.x + cropX, box.y + cropY, box.width - cropX * 2, box.height - cropY * 2].map(function (n) { return n.toFixed(2); }).join(" "));
  }

  /* The clicked leaf grows from where it sits on the plant until its colour
   * fills the screen; then the item's content comes in on top of it. */
  function zoomInto(icon, done) {
    if (!icon || reducedMotion.matches || typeof document.body.animate !== "function") {
      done();
      return;
    }
    var from = icon.getBoundingClientRect();
    if (!from.width || !from.height) {
      done();
      return;
    }
    state.zooming = true;
    var ns = "http://www.w3.org/2000/svg";
    var layer = el("div", { className: "sa-zoom", "aria-hidden": "true" });
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "sa-zoom-art");
    var outer = svgEl("g", {});
    var inner = svgEl("g", { transform: "rotate(" + (icon.getAttribute("data-rotate") || 0) + ")", "class": icon.getAttribute("class") || "" });
    Array.prototype.forEach.call(icon.childNodes, function (child) { inner.appendChild(child.cloneNode(true)); });
    outer.appendChild(inner);
    svg.appendChild(outer);
    var wash = el("div", { className: "sa-zoom-wash" });
    var shape = icon.querySelector(".sa-leaf-shape, .sa-round-shape, .sa-bud-shape, .sa-fruit-shape, .sa-tendril");
    var paint = shape ? getComputedStyle(shape) : null;
    wash.style.background = paint ? (shape.classList.contains("sa-tendril") ? paint.stroke : paint.fill) : "";
    layer.appendChild(svg);
    document.body.appendChild(layer);
    document.body.appendChild(wash);
    var box = outer.getBBox();
    svg.setAttribute("viewBox", [box.x, box.y, box.width, box.height].join(" "));
    layer.style.left = from.left + "px";
    layer.style.top = from.top + "px";
    layer.style.width = from.width + "px";
    layer.style.height = from.height + "px";
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    var dx = vw / 2 - (from.left + from.width / 2);
    var dy = vh / 2 - (from.top + from.height / 2);
    var peak = Math.hypot(vw, vh) / Math.min(from.width, from.height) * 1.5;
    var grow = layer.animate([
      { transform: "translate(0px, 0px) scale(1)" },
      { transform: "translate(" + dx + "px, " + dy + "px) scale(" + peak + ")" }
    ], { duration: 560, easing: "cubic-bezier(.55, 0, .7, .2)", fill: "forwards" });
    wash.animate([{ opacity: 0 }, { opacity: 0, offset: 0.55 }, { opacity: 1 }], { duration: 560, easing: "ease-in", fill: "forwards" });
    var finished = false;
    var finish = function () {
      if (finished) return;
      finished = true;
      try {
        done();
      } finally {
        state.zooming = false;
        var fade = [{ opacity: 1 }, { opacity: 0 }];
        layer.animate(fade, { duration: 200, fill: "forwards" });
        var out = wash.animate(fade, { duration: 420, easing: "ease-out", fill: "forwards" });
        out.onfinish = function () {
          layer.remove();
          wash.remove();
        };
        window.setTimeout(function () { layer.remove(); wash.remove(); }, 900);
      }
    };
    grow.onfinish = finish;
    window.setTimeout(finish, 900);
  }

  function focusHeading() {
    var panel = $("panel-" + state.branch);
    var heading = panel && panel.querySelector("h1");
    if (!heading) return;
    heading.setAttribute("tabindex", "-1");
    heading.focus({ preventScroll: true });
    /* The item view starts at the top of the page, with 「전체 식물 보기」 above the heading. */
    window.scrollTo(0, 0);
  }

  function scrollToContent(node) {
    var behavior = reducedMotion.matches ? "auto" : "smooth";
    if (node.getBoundingClientRect().top >= 0 && node.getBoundingClientRect().top < window.innerHeight - 80) return;
    node.scrollIntoView({ behavior: behavior, block: "start" });
  }

  function revealTarget(target) {
    var node = null;
    if (target === "requests") node = $("requests-title");
    else if (target === "host-requests") node = $("host-requests-title");
    else if (target === "teacher-table") node = $("teachers-title");
    else if (target.indexOf("teacher:") === 0) node = document.querySelector('[data-teacher="' + cssEscape(target.slice(8)) + '"]');
    else if (target.indexOf("grade:") === 0) node = document.querySelector('[data-grade="' + cssEscape(target.slice(6)) + '"]');
    if (!node) {
      focusHeading();
      return;
    }
    node.setAttribute("tabindex", "-1");
    node.classList.add("is-flash");
    window.setTimeout(function () { node.classList.remove("is-flash"); }, 1600);
    node.focus({ preventScroll: true });
    scrollToContent(node);
  }

  function renderChrome() {
    var school = state.profile && state.profile.school_name ? state.profile.school_name : "우리 학교";
    var trail = $("crumb-trail");
    var crumbSchool = $("crumb-school");
    trail.textContent = "";
    crumbSchool.textContent = "";
    renderFootCounts();
    if (!state.branch) {
      $("fig-no").textContent = "도판";
      $("fig-name").textContent = school;
      crumbSchool.appendChild(el("strong", { text: school, "aria-current": "page" }));
      $("crumb").classList.add("is-plant");
      $("bar-count").hidden = true;
      document.title = "학교 학습 현황 | 생각쑥쑥";
      return;
    }
    var branch = branchById(state.branch);
    $("crumb").classList.remove("is-plant");
    var home = el("a", { href: window.location.pathname + window.location.search, text: school, title: "전체 식물 보기" });
    home.addEventListener("click", function (event) {
      event.preventDefault();
      goPlant();
    });
    crumbSchool.appendChild(home);
    $("item-fig-no").textContent = "그림 " + branch.fig;
    $("item-fig-name").textContent = branch.name;
    if (state.classId) {
      trail.appendChild(el("a", { href: "#classes", text: "학급" }));
      trail.appendChild(el("span", { className: "sa-crumb-sep", "aria-hidden": "true", text: "/" }));
      var room = state.data.classDetail && state.data.classDetail.id === state.classId && state.data.classDetail.data
        ? classTitle(state.data.classDetail.data["class"] || {}) : "학급 보기";
      trail.appendChild(el("strong", { text: room, "aria-current": "page" }));
    } else {
      trail.appendChild(el("strong", { text: branch.name, "aria-current": "page" }));
    }
    var count = branchCount(state.branch);
    $("bar-count").textContent = count ? count.spoken : "";
    $("bar-count").hidden = !count;
    document.title = branch.name + " | 학교 학습 현황 | 생각쑥쑥";
  }

  function renderFootCounts() {
    var parts = [];
    var teachers = teacherRows();
    var classes = classRows();
    var todo = todoCount();
    if (teachers) parts.push("교사 " + teachers.length + "명");
    if (classes) parts.push("학급 " + classes.length + "개");
    if (classes) parts.push("학생 " + studentTotal() + "명");
    if (todo !== null) parts.push("대기 " + todo + "건");
    $("foot-counts").textContent = parts.join(" · ");
  }

  /* ------------------------------------------------------------------ panel parts */

  function panelHead(id, title, extra, lead) {
    return el("header", { className: "sa-panel-head" }, [
      el("div", { className: "sa-title-row" }, [el("h1", { id: id, text: title })].concat(extra || [])),
      lead ? el("p", { className: "sa-lead", text: lead }) : null
    ]);
  }

  function stamp(text) {
    return el("span", { className: "sa-stamp", text: text });
  }

  function button(label, kind, onClick, attrs) {
    return el("button", Object.assign({
      type: "button", className: "sa-btn" + (kind ? " is-" + kind : ""), text: label, on: { click: onClick }
    }, attrs || {}));
  }

  function blockedNote() {
    return el("p", { className: "sa-blocked-note", text: MAINTENANCE_BLOCKED });
  }

  function maintenanceAttrs() {
    return state.maintenance ? { disabled: true, "aria-describedby": "maintenance-text" } : {};
  }

  /* Empty branch: a dashed stem with one pale leaf, one line, and what happens next. */
  function emptyState(text, next) {
    var art = svgEl("svg", { viewBox: "0 0 64 64", width: 56, height: 56, "aria-hidden": "true", focusable: "false", "class": "sa-empty-art" });
    art.appendChild(svgEl("path", { d: "M8 58 C 22 56, 42 56, 56 58", "class": "sa-ground" }));
    art.appendChild(svgEl("path", { d: "M32 57 C 30 44, 34 34, 32 22", "class": "sa-stem-line is-dashed" }));
    art.appendChild(svgEl("path", { d: "M32 30 C 40 24, 48 24, 52 28 C 46 34, 38 34, 32 30 Z", "class": "sa-leaf-shape is-pale" }));
    return el("div", { className: "sa-empty" }, [
      art,
      el("div", {}, [
        el("p", { className: "sa-empty-text", text: text }),
        next ? el("p", { className: "sa-empty-next", text: next }) : null
      ])
    ]);
  }

  function errorState(message, retry) {
    var box = el("div", { className: "sa-error", role: "alert" }, [
      el("p", { className: "sa-error-title", text: "불러오지 못했습니다." }),
      el("p", { className: "sa-error-text", text: message || "잠시 뒤 다시 시도해 주세요." }),
      button("다시 시도", "", retry)
    ]);
    var art = svgEl("svg", { viewBox: "0 0 40 40", width: 36, height: 36, "aria-hidden": "true", focusable: "false", "class": "sa-error-art" });
    art.appendChild(svgEl("path", { d: "M20 36 C 19 28, 21 22, 20 14", "class": "sa-stem-line is-withered" }));
    art.appendChild(svgEl("path", { d: "M20 18 C 26 12, 34 14, 36 20 C 30 24, 24 22, 20 18 Z", "class": "sa-leaf-shape is-withered" }));
    box.insertBefore(art, box.firstChild);
    return box;
  }

  function loadingState(text) {
    return el("p", { className: "sa-loading", role: "status", text: text || "불러오는 중입니다." });
  }

  function card(children, attrs) {
    return el("article", Object.assign({ className: "sa-card" }, attrs || {}), children);
  }

  /* ------------------------------------------------------------------ todo panel */

  function renderTodo() {
    var panel = $("panel-todo");
    panel.textContent = "";
    var count = todoCount();
    panel.appendChild(panelHead("todo-title", "처리할 일", count !== null ? [stamp("대기 " + count + "건")] : [],
      "승인하면 그 선생님은 정해진 기간 안에 비밀번호를 정해 가입을 마칩니다. 반려 사유를 쓰면 신청한 분에게 보입니다."));
    panel.appendChild(renderRequestsSection());
    panel.appendChild(renderHostRequestsSection());
  }

  function renderRequestsSection() {
    var section = el("section", { className: "sa-section", "aria-labelledby": "requests-title" });
    var pending = pendingRequestCount();
    section.appendChild(el("h2", { id: "requests-title" }, [
      "교사 가입 신청 ",
      pending !== null ? el("span", { className: "sa-h-count", text: pending + "건 대기" }) : null
    ]));
    var tabs = el("div", { className: "sa-filter", role: "group", "aria-label": "신청 상태" });
    REQUEST_STATUSES.forEach(function (status) {
      var selected = state.requestStatus === status.id;
      tabs.appendChild(el("button", {
        type: "button", id: "request-filter-" + status.id, className: "sa-filter-btn", "aria-pressed": String(selected),
        text: status.label + (status.id === "pending" && pending !== null ? " " + pending : ""),
        on: { click: function () {
          if (state.requestStatus === status.id) return;
          state.requestStatus = status.id;
          loadTeacherRequests();
        } }
      }));
    });
    section.appendChild(tabs);
    var list = el("div", { className: "sa-list", id: "teacher-request-list" });
    section.appendChild(list);
    if (state.loading.requests && !state.data.requests) list.appendChild(loadingState("가입 신청을 불러오는 중입니다."));
    else if (state.errors.requests) list.appendChild(errorState(state.errors.requests, loadTeacherRequests));
    else if (state.data.requests) {
      var rows = Array.isArray(state.data.requests.requests) ? state.data.requests.requests : [];
      if (!rows.length) {
        var label = REQUEST_STATUSES.filter(function (item) { return item.id === state.requestStatus; })[0];
        list.appendChild((emptyState(
          state.requestStatus === "pending" ? "기다리는 가입 신청이 없습니다." : "「" + label.label + "」 상태인 신청이 없습니다.",
          state.requestStatus === "pending" ? "선생님이 학교 초대 코드로 가입을 신청하면 여기에 봉오리가 생깁니다." : null)));
      }
      rows.forEach(function (row) { list.appendChild(requestCard(row)); });
    }
    return section;
  }

  function requestCard(row) {
    var name = (row.name || "이름 없음") + " 선생님";
    var meta = [];
    if (row.created_at) meta.push(when(row.created_at) + " 신청");
    if (row.status === "approved" && row.approval_expires_at) meta.push("가입 기한 " + when(row.approval_expires_at));
    if (row.status !== "pending" && row.status !== "approved" && row.decided_at) meta.push(when(row.decided_at) + " 처리");
    var info = el("div", { className: "sa-card-info" }, [
      el("h3", { text: name }),
      el("p", { className: "sa-card-mail", text: row.email || "" }),
      el("p", { className: "sa-card-meta", text: meta.join(" · ") }),
      row.public_reason ? el("p", { className: "sa-card-meta", text: "반려 사유: " + row.public_reason }) : null
    ]);
    var actions = el("div", { className: "sa-actions" });
    var article = card([info, actions], { "data-request": row.request_id });

    if (row.status === "pending" && state.rejecting[row.request_id] !== undefined) {
      article.classList.add("is-rejecting");
      var inputId = "reject-reason-" + row.request_id;
      var input = el("input", { id: inputId, type: "text", maxlength: "500", value: state.rejecting[row.request_id] || "",
        on: { input: function (event) { state.rejecting[row.request_id] = event.target.value; } } });
      var field = el("label", { className: "sa-field", "for": inputId }, [
        el("span", { text: "반려 사유 (선택, 신청한 분에게 보입니다)" }), input
      ]);
      article.insertBefore(field, actions);
      actions.appendChild(button("반려 확정", "danger", function (event) {
        decideRequest(row, "reject", event.currentTarget, input.value.trim());
      }));
      actions.appendChild(button("취소", "", function () {
        delete state.rejecting[row.request_id];
        renderPanel("todo");
        var again = document.querySelector('[data-request="' + cssEscape(row.request_id) + '"] .sa-btn');
        if (again) again.focus();
      }));
      window.setTimeout(function () { if (document.body.contains(input) && !input.dataset.focused) { input.dataset.focused = "1"; input.focus(); } }, 0);
    } else if (row.status === "pending") {
      actions.appendChild(button("승인", "primary", async function (event) {
        var target = event.currentTarget;
        var ok = await window.appConfirm(
          name + " (" + (row.email || "이메일 없음") + ")의 가입 신청을 승인할까요?\n승인하면 정해진 기간 안에 비밀번호를 정해 가입을 마칩니다.",
          { title: "가입 신청 승인", okLabel: "승인" });
        if (ok) decideRequest(row, "approve", target);
      }, { "aria-label": name + " 가입 승인" }));
      actions.appendChild(button("반려", "", function () {
        state.rejecting[row.request_id] = "";
        renderPanel("todo");
      }, { "aria-label": name + " 가입 반려" }));
    } else if (row.status === "approved") {
      actions.appendChild(button("승인 취소", "danger", async function (event) {
        var target = event.currentTarget;
        var ok = await window.appConfirm(
          name + "의 가입 승인을 취소할까요? 아직 가입을 마치지 않은 경우에만 취소됩니다.",
          { title: "승인 취소", okLabel: "승인 취소", danger: true });
        if (ok) decideRequest(row, "revoke", target);
      }, { "aria-label": name + " 승인 취소" }));
    } else {
      var label = REQUEST_STATUSES.filter(function (item) { return item.id === row.status; })[0];
      actions.appendChild(el("span", { className: "sa-state", text: label ? label.label : row.status }));
    }
    return article;
  }

  async function decideRequest(row, decision, control, reason) {
    if (control) control.disabled = true;
    var payload = { request_id: row.request_id, decision: decision, expected_revision: row.revision };
    if (decision === "reject") payload.public_reason = reason || "";
    var name = (row.name || "이름 없음") + " 선생님";
    try {
      await postJson(ENDPOINTS.teacherDecision, payload);
      delete state.rejecting[row.request_id];
      toast(decision === "approve" ? name + "의 가입 신청을 승인했습니다."
        : decision === "reject" ? name + "의 가입 신청을 반려했습니다." : name + "의 가입 승인을 취소했습니다.", "ok");
      await Promise.all([loadTeacherRequests(), loadPendingCount()]);
    } catch (error) {
      if (control) control.disabled = false;
      handleActionError(error);
    }
  }

  function renderHostRequestsSection() {
    var section = el("section", { className: "sa-section", "aria-labelledby": "host-requests-title" });
    var waiting = pendingHosts();
    section.appendChild(el("h2", { id: "host-requests-title" }, [
      "외부 수업 사이트 승인 ",
      waiting ? el("span", { className: "sa-h-count", text: waiting.length + "건 대기" }) : null
    ]));
    section.appendChild(el("p", { className: "sa-note", text: "승인은 이 학교의 모든 학급에 적용되고, 입력한 주소와 정확히 같은 사이트에만 적용됩니다. 승인만으로 학급 링크가 게시되지는 않습니다." }));
    var list = el("div", { className: "sa-list" });
    section.appendChild(list);
    if (state.errors.hosts) list.appendChild(errorState(state.errors.hosts, loadExternalHosts));
    else if (!waiting) list.appendChild(loadingState("사이트 승인 요청을 불러오는 중입니다."));
    else if (!waiting.length) list.appendChild((emptyState("기다리는 사이트 승인 요청이 없습니다.",
      "선생님이 학급 링크에 쓸 외부 사이트를 요청하면 여기에 표시됩니다.")));
    else waiting.forEach(function (host) { list.appendChild(hostRequestCard(host)); });
    return section;
  }

  function hostName(host) {
    return typeof host.host === "string" && host.host ? host.host : "주소 확인 필요";
  }

  function hostRequestCard(host) {
    var info = el("div", { className: "sa-card-info" }, [
      el("h3", { className: "sa-host", text: hostName(host) }),
      el("p", { className: "sa-card-meta", text: (host.requested_by_name ? host.requested_by_name + " 선생님 요청" : "요청한 선생님 정보 없음") +
        (host.requested_at ? " · " + when(host.requested_at) : "") }),
      el("p", { className: "sa-card-meta", text: "목적: " + (host.purpose || "입력 없음") })
    ]);
    var actions = el("div", { className: "sa-actions" });
    actions.appendChild(button("승인", "primary", async function (event) {
      var target = event.currentTarget;
      var ok = await window.appConfirm(hostName(host) + " 사이트를 승인할까요?\n이 학교 학급에서 이 주소의 링크를 쓸 수 있게 됩니다.",
        { title: "외부 사이트 승인", okLabel: "승인" });
      if (ok) hostAction("approve", host, target);
    }, Object.assign({ "aria-label": hostName(host) + " 승인" }, maintenanceAttrs())));
    actions.appendChild(button("반려", "", async function (event) {
      var target = event.currentTarget;
      var ok = await window.appConfirm(hostName(host) + " 사이트 요청을 반려할까요?", { title: "외부 사이트 반려", okLabel: "반려" });
      if (ok) hostAction("reject", host, target);
    }, Object.assign({ "aria-label": hostName(host) + " 반려" }, maintenanceAttrs())));
    var article = card([info, actions]);
    if (state.maintenance) article.appendChild(blockedNote());
    return article;
  }

  async function hostAction(kind, host, control) {
    if (!host || !host.id) return;
    var payload = { host_id: host.id };
    var path = ENDPOINTS.hosts;
    if (kind === "approve" || kind === "reject") {
      payload.decision = kind;
      path += "/decision";
    } else {
      payload.reason = "학교 관리자 사용 중지";
      path += "/revoke";
    }
    if (control) control.disabled = true;
    try {
      await postJson(path, payload);
      toast(kind === "approve" ? hostName(host) + " 사이트를 승인했습니다."
        : kind === "reject" ? hostName(host) + " 사이트 요청을 반려했습니다." : hostName(host) + " 사이트 사용을 중지했습니다.", "ok");
      await loadExternalHosts();
    } catch (error) {
      if (control) control.disabled = false;
      handleActionError(error);
    }
  }

  /* ------------------------------------------------------------------ sites panel */

  function renderSites() {
    var panel = $("panel-sites");
    panel.textContent = "";
    var active = activeHosts();
    panel.appendChild(panelHead("sites-title", active ? "승인된 외부 사이트 " + active.length + "개" : "승인된 외부 사이트", [],
      "입력한 주소와 정확히 같은 사이트에만 적용됩니다. 사용을 중지하면 그 사이트로 가는 학급 링크도 열리지 않습니다. 생각쑥쑥은 사이트 내용을 불러오거나 검사하지 않습니다."));
    var list = el("div", { className: "sa-list" });
    panel.appendChild(list);
    if (state.errors.hosts) {
      list.appendChild(errorState(state.errors.hosts, loadExternalHosts));
      return;
    }
    if (!active) {
      list.appendChild(loadingState("승인된 사이트를 불러오는 중입니다."));
      return;
    }
    if (!active.length) {
      list.appendChild((emptyState("승인된 사이트가 없습니다.", "「할 일」에서 선생님이 요청한 사이트를 승인하면 여기에 덩굴이 뻗습니다.")));
    }
    active.forEach(function (host) {
      var info = el("div", { className: "sa-card-info" }, [
        el("h3", { className: "sa-host", text: hostName(host) }),
        el("p", { className: "sa-card-meta", text: [
          host.decided_at ? dateOnly(host.decided_at) + " 승인" : "승인일 기록 없음",
          host.requested_by_name ? host.requested_by_name + " 선생님 요청" : ""
        ].filter(Boolean).join(" · ") }),
        host.purpose ? el("p", { className: "sa-card-meta", text: "목적: " + host.purpose }) : null
      ]);
      var actions = el("div", { className: "sa-actions" }, [
        button("사용 중지", "danger", async function (event) {
          var target = event.currentTarget;
          var ok = await window.appConfirm(hostName(host) + " 사이트를 사용 중지할까요?\n이 학교 학급의 관련 링크도 더 이상 열 수 없습니다.",
            { title: "사이트 사용 중지", okLabel: "사용 중지", danger: true });
          if (ok) hostAction("revoke", host, target);
        }, Object.assign({ "aria-label": hostName(host) + " 사용 중지" }, maintenanceAttrs()))
      ]);
      var article = card([info, actions]);
      if (state.maintenance) article.appendChild(blockedNote());
      list.appendChild(article);
    });
    var hosts = state.data.hosts && Array.isArray(state.data.hosts.hosts) ? state.data.hosts.hosts : [];
    var past = hosts.filter(function (host) { return host.status === "rejected" || host.status === "revoked"; });
    if (past.length) {
      var details = el("details", { className: "sa-history" }, [el("summary", { text: "반려·사용 중지한 사이트 " + past.length + "개" })]);
      var ul = el("ul", {});
      past.forEach(function (host) {
        ul.appendChild(el("li", {}, [
          el("span", { className: "sa-host", text: hostName(host) }),
          el("span", { className: "sa-card-meta", text: (host.status === "rejected" ? "반려" : "사용 중지") +
            (host.revoked_at || host.decided_at ? " · " + dateOnly(host.revoked_at || host.decided_at) : "") })
        ]));
      });
      details.appendChild(ul);
      panel.appendChild(details);
    }
  }

  /* ------------------------------------------------------------------ teachers panel */

  function renderTeachers() {
    var panel = $("panel-teachers");
    panel.textContent = "";
    var rows = teacherRows();
    var active = rows ? rows.filter(function (row) { return row.state === "active"; }).length : 0;
    panel.appendChild(panelHead("teachers-title", rows ? "교사 " + rows.length + "명" : "교사",
      rows && rows.length ? [el("span", { className: "sa-title-note", text: "활성 " + active + " · 비활성 " + (rows.length - active) })] : [],
      "비활성화하면 그 선생님은 로그인할 수 없고 학교 소속이 끝납니다. 학급·학생·과제 자료는 그대로 남습니다."));
    if (state.errors.teachers) {
      panel.appendChild(errorState(state.errors.teachers, loadTeachers));
      return;
    }
    if (!rows) {
      panel.appendChild(loadingState("교사 목록을 불러오는 중입니다."));
      return;
    }
    if (!rows.length) {
      panel.appendChild((emptyState("이 학교에 소속된 교사가 없습니다.",
        "선생님이 학교 초대 코드로 가입을 신청하고, 「할 일」에서 승인하면 여기에 잎이 돋습니다.")));
      return;
    }
    var table = el("table", { className: "sa-table" }, [
      el("caption", { className: "visually-hidden", text: "교사 목록" }),
      el("thead", {}, [el("tr", {}, [
        el("th", { scope: "col", text: "이름과 이메일" }),
        el("th", { scope: "col", text: "상태" }),
        el("th", { scope: "col" }, [el("span", { className: "visually-hidden", text: "동작" })])
      ])])
    ]);
    var body = el("tbody", {});
    rows.forEach(function (row) {
      var isActive = row.state === "active";
      var name = row.name || "이름 없음";
      var action = isActive
        ? button("비활성화", "danger", async function (event) {
          var target = event.currentTarget;
          var ok = await window.appConfirm(name + " 선생님을 비활성화할까요?\n이 선생님은 로그인할 수 없게 됩니다. 학급과 학생 자료는 남습니다.",
            { title: "교사 비활성화", okLabel: "비활성화", danger: true });
          if (ok) teacherAction("deactivate", row, target);
        }, Object.assign({ "aria-label": name + " 비활성화" }, maintenanceAttrs()))
        : button("다시 활성화", "", async function (event) {
          var target = event.currentTarget;
          var ok = await window.appConfirm(name + " 선생님을 다시 활성화할까요?\n다시 로그인해 기존 학급을 쓸 수 있습니다.",
            { title: "교사 다시 활성화", okLabel: "다시 활성화" });
          if (ok) teacherAction("reactivate", row, target);
        }, Object.assign({ "aria-label": name + " 다시 활성화" }, maintenanceAttrs()));
      body.appendChild(el("tr", { "data-teacher": row.teacher_id, className: isActive ? "" : "is-inactive" }, [
        el("th", { scope: "row" }, [
          el("span", { className: "sa-person", text: name }),
          row.email ? el("span", { className: "sa-mail", text: row.email }) : null
        ]),
        el("td", { "data-label": "상태" }, [el("span", { className: "sa-badge" + (isActive ? " is-on" : "") }, [
          el("span", { className: "sa-dot", "aria-hidden": "true" }),
          isActive ? "활성" : "비활성" + (row.deactivated_at ? " · " + dateOnly(row.deactivated_at) + "부터" : "")
        ])]),
        el("td", { className: "sa-cell-action" }, [action, state.maintenance ? blockedNote() : null])
      ]));
    });
    table.appendChild(body);
    panel.appendChild(el("div", { className: "sa-table-wrap" }, [table]));
  }

  async function teacherAction(kind, row, control) {
    if (control) control.disabled = true;
    var name = (row.name || "이름 없음") + " 선생님";
    try {
      await postJson(kind === "deactivate" ? ENDPOINTS.teacherDeactivate : ENDPOINTS.teacherReactivate, { teacher_id: row.teacher_id });
      toast(kind === "deactivate" ? name + "을 비활성화했습니다." : name + "을 다시 활성화했습니다.", "ok");
      await loadTeachers();
    } catch (error) {
      if (control) control.disabled = false;
      handleActionError(error);
    }
  }

  /* ------------------------------------------------------------------ classes panel */

  function renderClasses() {
    var panel = $("panel-classes");
    panel.textContent = "";
    if (state.classId) {
      renderClassDetail(panel);
      return;
    }
    var rows = classRows();
    var students = studentTotal();
    panel.appendChild(panelHead("classes-title", rows ? "학급 " + rows.length + "개 · 학생 " + students + "명" : "학급", [],
      "학급을 고르면 좌석 배치와 명단을 볼 수 있습니다. 읽기 전용이며 열람 기록이 남습니다."));
    if (state.errors.dashboard) {
      panel.appendChild(errorState(state.errors.dashboard, loadDashboard));
      return;
    }
    if (!rows) {
      panel.appendChild(loadingState("학급을 불러오는 중입니다."));
      return;
    }
    if (!rows.length) {
      panel.appendChild((emptyState("운영 중인 학급이 없습니다.", "선생님이 학급을 만들면 여기에 학년별 봉오리가 생깁니다.")));
      return;
    }
    gradeGroups().forEach(function (group) {
      var section = el("section", { className: "sa-section sa-grade", "data-grade": group.label, "aria-label": group.label });
      section.appendChild(el("h2", {}, [group.label + " ", el("span", { className: "sa-h-note", text: group.classes.length + "개 학급" })]));
      var grid = el("div", { className: "sa-class-grid" });
      group.classes.forEach(function (row) {
        var title = classTitle(row);
        var tasks = formatNumber(row.assignments_published);
        var studentsText = formatNumber(row.student_count);
        grid.appendChild(card([
          el("h3", { text: title }),
          el("p", { className: "sa-card-meta", text: "학생 " + (studentsText === null ? "-" : studentsText) + "명 · 게시한 과제 " +
            (tasks === null ? "표시 안 함" : tasks + "개") }),
          row.incomplete ? el("p", { className: "sa-card-meta", text: "과제 자료가 많아 게시 과제 수를 다 세지 못했습니다." }) : null,
          el("a", { className: "sa-btn", href: hashFor("classes", row.id), "aria-label": title + " 좌석과 명단 보기", text: "좌석·명단 보기",
            on: { click: function (event) {
              event.preventDefault();
              navigate("classes", { classId: row.id, focusContent: true });
            } } })
        ], { className: "sa-card sa-class-card" }));
      });
      section.appendChild(grid);
      panel.appendChild(section);
    });
  }

  function seatLabel(seat) {
    return (seat.number !== "" && seat.number != null ? seat.number + "번 " : "") + (seat.name || "");
  }

  function renderClassDetail(panel) {
    var entry = state.data.classDetail;
    var back = el("a", { className: "sa-back", href: "#classes", text: "학급 목록으로" });
    panel.appendChild(back);
    if (!entry || entry.id !== state.classId || (!entry.data && !entry.error)) {
      panel.appendChild(panelHead("classes-title", "학급 보기", [], null));
      panel.appendChild(loadingState("명단과 좌석을 불러오는 중입니다."));
      return;
    }
    if (entry.error) {
      panel.appendChild(panelHead("classes-title", "학급 보기", [], null));
      panel.appendChild(errorState(entry.error, function () { loadClassDetail(state.classId); }));
      return;
    }
    var data = entry.data;
    var room = data["class"] || {};
    var students = Array.isArray(data.students) ? data.students : [];
    panel.appendChild(panelHead("classes-title", classTitle(room), [el("span", { className: "sa-title-note", text: "학생 " + students.length + "명" })],
      "읽기 전용입니다. 열람 기록이 남습니다. 학생 명단과 좌석은 학교 업무에만 사용해 주세요."));

    var tabs = el("div", { className: "sa-tabs", role: "tablist", "aria-label": "학급 보기 방식" });
    var seatsPanel = el("div", { className: "sa-tabpanel", id: "class-tab-seats", role: "tabpanel", "aria-labelledby": "class-tabbtn-seats" });
    var rosterPanel = el("div", { className: "sa-tabpanel", id: "class-tab-roster", role: "tabpanel", "aria-labelledby": "class-tabbtn-roster" });
    [["seats", "좌석"], ["roster", "명단"]].forEach(function (pair) {
      var selected = state.classTab === pair[0];
      tabs.appendChild(el("button", {
        type: "button", role: "tab", id: "class-tabbtn-" + pair[0], "aria-controls": "class-tab-" + pair[0],
        "aria-selected": String(selected), tabindex: selected ? "0" : "-1", className: "sa-tab", text: pair[1],
        on: {
          click: function () { selectClassTab(pair[0]); },
          keydown: function (event) {
            if (event.key === "ArrowRight" || event.key === "ArrowLeft" || event.key === "Home" || event.key === "End") {
              event.preventDefault();
              selectClassTab(state.classTab === "seats" ? "roster" : "seats");
              var next = $("class-tabbtn-" + state.classTab);
              if (next) next.focus();
            }
          }
        }
      }));
    });
    panel.appendChild(tabs);
    seatsPanel.hidden = state.classTab !== "seats";
    rosterPanel.hidden = state.classTab !== "roster";

    var seating = data.seating;
    if (!seating) {
      seatsPanel.appendChild((emptyState("좌석 배치가 아직 없습니다.", "담임 선생님이 좌석을 정하면 여기에 보입니다.")));
    } else {
      var layout = seating.layout || { rows: 0, cols: 0, blocked: [] };
      var blocked = {};
      (layout.blocked || []).forEach(function (key) { blocked[key] = true; });
      var bySeat = {};
      (seating.seats || []).forEach(function (seat) { bySeat[seat.row + "-" + seat.col] = seat; });
      var room2 = el("div", { className: "sa-room" });
      room2.appendChild(el("div", { className: "sa-desk-band", text: "교탁" }));
      var grid = el("div", { className: "sa-seats", role: "table", "aria-label": "좌석 배치(교탁 쪽이 위)" });
      grid.style.setProperty("--cols", String(Math.max(1, layout.cols || 1)));
      for (var r = 1; r <= layout.rows; r += 1) {
        var line = el("div", { role: "row", className: "sa-seat-row" });
        for (var c = 1; c <= layout.cols; c += 1) {
          var key = r + "-" + c;
          var seat = bySeat[key];
          if (blocked[key]) line.appendChild(el("div", { role: "cell", className: "sa-seat is-blocked", "aria-label": r + "줄 " + c + "번째 자리: 쓰지 않는 자리" }));
          else if (seat) line.appendChild(el("div", { role: "cell", className: "sa-seat", "aria-label": r + "줄 " + c + "번째 자리: " + seatLabel(seat) }, [
            seat.number !== "" && seat.number != null ? el("span", { className: "sa-seat-no", text: String(seat.number), "aria-hidden": "true" }) : null,
            el("span", { className: "sa-seat-name", text: seat.name || "", "aria-hidden": "true" })
          ]));
          else line.appendChild(el("div", { role: "cell", className: "sa-seat is-empty", "aria-label": r + "줄 " + c + "번째 자리: 배정 없음" }));
        }
        grid.appendChild(line);
      }
      room2.appendChild(grid);
      seatsPanel.appendChild(el("div", { className: "sa-room-wrap" }, [room2]));
      if (Array.isArray(seating.groups) && seating.groups.length) {
        var groups = el("ul", { className: "sa-groups", "aria-label": "모둠" });
        seating.groups.forEach(function (group) {
          groups.appendChild(el("li", {}, [el("strong", { text: group.name || "모둠" }), " " + (group.members || []).map(seatLabel).join(", ")]));
        });
        seatsPanel.appendChild(el("h2", { className: "sa-sub", text: "모둠" }));
        seatsPanel.appendChild(groups);
      }
    }

    if (!students.length) rosterPanel.appendChild((emptyState("이 학급에 등록된 학생이 없습니다.", null)));
    else {
      var roster = el("ol", { className: "sa-roster" });
      students.forEach(function (student) {
        roster.appendChild(el("li", {}, [
          el("span", { className: "sa-roster-no", text: student.number !== "" && student.number != null ? String(student.number) : "-" }),
          el("span", { text: student.name || "" })
        ]));
      });
      rosterPanel.appendChild(roster);
    }
    panel.appendChild(seatsPanel);
    panel.appendChild(rosterPanel);
  }

  function selectClassTab(tab) {
    state.classTab = tab;
    renderPanel("classes");
  }

  /* ------------------------------------------------------------------ stats panel */

  function renderStats() {
    var panel = $("panel-stats");
    panel.textContent = "";
    var select = el("select", { id: "period-select", on: { change: function (event) {
      var days = parseInt(event.target.value, 10);
      if (days === 7 || days === 28 || days === 90) {
        state.period = days;
        loadDashboard();
      }
    } } }, [[28, "최근 28일"], [7, "최근 7일"], [90, "최근 90일"]].map(function (pair) {
      return el("option", { value: String(pair[0]), text: pair[1], selected: state.period === pair[0] });
    }));
    panel.appendChild(el("header", { className: "sa-panel-head" }, [
      el("div", { className: "sa-title-row is-spread" }, [
        el("h1", { id: "stats-title", text: "학교 현황" }),
        el("label", { className: "sa-inline-field", "for": "period-select" }, [el("span", { text: "기간" }), select])
      ])
    ]));
    var data = state.data.dashboard;
    if (state.errors.dashboard) {
      panel.appendChild(errorState(state.errors.dashboard, loadDashboard));
      return;
    }
    if (!data) {
      panel.appendChild(loadingState("학교 현황을 불러오는 중입니다."));
      return;
    }
    var period = data.period || {};
    panel.appendChild(el("p", { className: "sa-lead", text: dateOnly(period.start) + " ~ " + dateOnly(period.end) +
      (data.generated_at ? " · " + when(data.generated_at) + " 기준" : "") }));
    var grid = el("div", { className: "sa-metrics" });
    var metrics = data.metrics || {};
    var definitions = data.definitions || {};
    METRICS.forEach(function (metric) {
      var value = formatNumber(metrics[metric.key]);
      grid.appendChild(el("div", { className: "sa-metric" }, [
        el("p", { className: "sa-metric-label", text: metric.label }),
        el("p", { className: "sa-metric-value" + (value === null ? " is-withheld" : ""), text: value === null ? "표시 안 함" : value,
          title: value === null ? WITHHELD : null }),
        definitions[metric.key] ? el("p", { className: "sa-metric-note", text: definitions[metric.key] }) : null
      ]));
    });
    panel.appendChild(grid);
    var warnings = Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : [];
    warnings.forEach(function (text) { panel.appendChild(el("p", { className: "sa-callout is-warn", text: text })); });
    panel.appendChild(renderTrend(Array.isArray(data.trend) ? data.trend : []));
    panel.appendChild(el("p", { className: "sa-callout", text: data.disclaimer || "게임 이용 기록은 출결·학습 성취·평가 결과가 아닙니다." }));
  }

  function shortDay(value) {
    var date = new Date(value);
    return isNaN(date.getTime()) ? "" : (date.getMonth() + 1) + "/" + date.getDate();
  }

  function renderTrend(trend) {
    var section = el("section", { className: "sa-section", "aria-labelledby": "trend-title" });
    section.appendChild(el("h2", { id: "trend-title", text: "주별 게시한 과제" }));
    var known = trend.length && trend.every(function (bucket) { return typeof bucket.assignments_published === "number"; });
    var total = trend.reduce(function (sum, bucket) {
      return sum + (typeof bucket.assignments_published === "number" ? bucket.assignments_published : 0);
    }, 0);
    if (!trend.length) {
      section.appendChild((emptyState("이 기간에는 표시할 주별 기록이 없습니다.", null)));
      return section;
    }
    section.appendChild(el("p", { className: "sa-note", text: known ? "이 기간에 과제를 " + total + "개 게시했습니다."
      : "게시 과제 수를 다 세지 못한 주가 있어 일부 막대를 표시하지 않습니다." }));
    if (known && total === 0) {
      section.appendChild((emptyState("이 기간에 게시한 과제가 없습니다.", "선생님이 과제를 게시하면 주별 막대가 자랍니다.")));
      return section;
    }
    var max = 1;
    trend.forEach(function (bucket) {
      if (typeof bucket.assignments_published === "number") max = Math.max(max, bucket.assignments_published);
    });
    var chart = el("div", { className: "sa-chart", "aria-hidden": "true" });
    trend.forEach(function (bucket) {
      var value = typeof bucket.assignments_published === "number" ? bucket.assignments_published : null;
      var bar = el("div", { className: "sa-chart-bar" + (value === null ? " is-withheld" : "") });
      bar.style.setProperty("--h", value === null ? "0" : String(Math.max(value ? 4 : 0, Math.round(value / max * 100))));
      chart.appendChild(el("div", { className: "sa-chart-col" }, [
        el("span", { className: "sa-chart-value", text: value === null ? "-" : String(value) }),
        bar,
        el("span", { className: "sa-chart-label", text: shortDay(bucket.start) })
      ]));
    });
    section.appendChild(chart);
    var table = el("table", { className: "sa-table is-compact" }, [
      el("thead", {}, [el("tr", {}, [el("th", { scope: "col", text: "주" }), el("th", { scope: "col", text: "게시한 과제" })])])
    ]);
    var body = el("tbody", {});
    trend.forEach(function (bucket) {
      var value = typeof bucket.assignments_published === "number" ? bucket.assignments_published : null;
      body.appendChild(el("tr", {}, [
        el("th", { scope: "row", text: dateOnly(bucket.start) + " ~ " + dateOnly(bucket.end) }),
        el("td", { text: value === null ? "표시 안 함" : value + "개" })
      ]));
    });
    table.appendChild(body);
    section.appendChild(el("details", { className: "sa-history" }, [el("summary", { text: "표로 보기" }), table]));
    return section;
  }

  /* ------------------------------------------------------------------ render dispatch */

  /* Re-rendering replaces the panel's nodes: keep keyboard focus on the same control (by id),
     or on the panel heading when the focused node is gone. */
  /* ------------------------------------------------------------------ school apps */

  /* Like the teacher's "외부 링크·앱" screen: the catalog apps a school administrator may
   * open (B21 학교 운영). The catalog is only a list, never an access decision: each app
   * re-checks the role on its own server through the ThinkGrow login. */
  function schoolAdminApps() {
    var catalog = window.THINK_GROW_APP_CATALOG;
    var apps = catalog && Array.isArray(catalog.apps) ? catalog.apps : [];
    return apps.filter(function (app) {
      return app && Array.isArray(app.eligibleRoles) && app.eligibleRoles.indexOf("school_admin") !== -1;
    });
  }

  /* A safe HTTPS entry address, or "" when the app must not link (same rule as apps.js). */
  function appEntryUrl(app) {
    if (!app || app.status !== "available" || typeof app.entryUrl !== "string") return "";
    var raw = app.entryUrl.trim();
    if (!raw || raw.length > 2048 || /[\u0000-\u001f\u007f]/.test(raw)) return "";
    var url;
    try { url = new URL(raw); } catch (error) { return ""; }
    if (url.protocol !== "https:" || !url.hostname || url.username || url.password) return "";
    return url.href;
  }

  function renderAppsSection() {
    var section = el("section", { className: "sa-section sa-apps", "aria-labelledby": "apps-title" }, [
      el("h2", { id: "apps-title", text: "학교에서 함께 쓰는 앱" }),
      el("p", { className: "sa-note", text: "앱은 새 탭에서 열립니다. 생각쑥쑥 학교 관리자 계정을 확인한 뒤 앱으로 들어가고, 이용 권한은 각 앱에서 다시 확인합니다." })
    ]);
    var list = el("div", { className: "sa-list" });
    var apps = schoolAdminApps();
    if (!apps.length) list.appendChild(emptyState("지금 열 수 있는 앱이 없습니다.", "앱이 준비되면 여기에 나타납니다."));
    apps.forEach(function (app) {
      var url = appEntryUrl(app);
      var name = app.name || "이름 없는 앱";
      var info = el("div", { className: "sa-card-info" }, [
        el("h3", { text: name }),
        app.summary ? el("p", { className: "sa-card-meta", text: app.summary }) : null
      ]);
      var action = url
        ? el("a", { className: "sa-btn is-primary", href: url, target: "_blank", rel: "noopener noreferrer",
            referrerpolicy: "no-referrer", "aria-label": name + " 새 탭에서 열기", text: "앱 열기" })
        : el("span", { className: "sa-state", text: app.status === "paused" ? "일시 중지" : "준비 중" });
      list.appendChild(card([info, el("div", { className: "sa-actions" }, [action])], { "data-app-id": String(app.id || "") }));
    });
    section.appendChild(list);
    return section;
  }

  function renderPanel(branch) {
    var panel = $("panel-" + branch);
    var active = document.activeElement;
    var inside = panel && active && active !== document.body && panel.contains(active);
    var focusId = inside ? active.id : null;
    drawPanel(branch);
    if (!inside || !panel || panel.hidden) return;
    var again = focusId ? document.getElementById(focusId) : null;
    if (!again || !panel.contains(again)) again = panel.querySelector("h1");
    if (again) {
      if (again.tagName === "H1" || again.tagName === "H2") again.setAttribute("tabindex", "-1");
      again.focus({ preventScroll: true });
    }
  }

  function drawPanel(branch) {
    if (branch === "todo") renderTodo();
    else if (branch === "sites") { renderSites(); $("panel-sites").appendChild(renderAppsSection()); }
    else if (branch === "teachers") renderTeachers();
    else if (branch === "classes") renderClasses();
    else if (branch === "stats") renderStats();
  }

  function refreshView(branches) {
    if (!state.branch) {
      renderChrome();
      buildTree();
      return;
    }
    if (!branches || branches.indexOf(state.branch) !== -1) renderPanel(state.branch);
    renderChrome();
    buildTree();
  }

  /* ------------------------------------------------------------------ loaders */

  function handleAuthError(error) {
    if (error && (error.status === 401 || error.status === 403)) {
      showLogin("로그인이 만료되었거나 권한이 없습니다. 다시 로그인해 주세요.", "error");
      return true;
    }
    return false;
  }

  function handleActionError(error) {
    if (handleAuthError(error)) return;
    if (error && (error.code === "MAINTENANCE_READ_ONLY" || error.status === 503)) {
      setMaintenance(true);
    }
    toast(error && error.message ? error.message : "처리하지 못했습니다.", "error");
  }

  async function load(key, url, branches, after) {
    state.loading[key] = true;
    try {
      state.data[key] = await request(url);
      delete state.errors[key];
      if (after) after();
    } catch (error) {
      if (handleAuthError(error)) return;
      state.errors[key] = error.message;
    } finally {
      state.loading[key] = false;
    }
    if (state.profile) refreshView(branches);
  }

  function loadDashboard() {
    return load("dashboard", ENDPOINTS.dashboard + "?days=" + encodeURIComponent(state.period), ["classes", "stats"]);
  }

  function loadTeacherRequests() {
    state.data.requests = null;
    refreshView(["todo"]);
    return load("requests", ENDPOINTS.teacherRequests + "?status=" + encodeURIComponent(state.requestStatus), ["todo"], function () {
      if (state.requestStatus === "pending") state.data.pendingRequests = state.data.requests;
      else if (state.data.requests && typeof state.data.requests.pending_count === "number") {
        state.data.pendingRequests = { pending_count: state.data.requests.pending_count };
      }
    });
  }

  function loadPendingCount() {
    if (state.requestStatus === "pending") return Promise.resolve();
    return load("pendingRequests", ENDPOINTS.teacherRequests + "?status=pending", ["todo"]);
  }

  function loadTeachers() {
    return load("teachers", ENDPOINTS.teachers, ["teachers"]);
  }

  function loadExternalHosts() {
    return load("hosts", ENDPOINTS.hosts, ["todo", "sites"]);
  }

  async function loadClassDetail(classId) {
    state.data.classDetail = { id: classId, data: null, error: null };
    refreshView(["classes"]);
    try {
      var data = await request(ENDPOINTS.classDetail + "?class_id=" + encodeURIComponent(classId));
      if (state.classId !== classId) return;
      state.data.classDetail = { id: classId, data: data, error: null };
    } catch (error) {
      if (handleAuthError(error)) return;
      state.data.classDetail = { id: classId, data: null, error: error.message };
    }
    refreshView(["classes"]);
  }

  async function loadServiceState() {
    try {
      var status = await request(ENDPOINTS.status);
      setMaintenance(!!status && status.service_state === "maintenance");
    } catch (error) {
      /* The status endpoint is optional for this page: keep the current view. */
    }
  }

  function setMaintenance(on) {
    if (state.maintenance === on) return;
    state.maintenance = on;
    $("maintenance-banner").hidden = !on;
    if (state.branch) renderPanel(state.branch);
  }

  /* ------------------------------------------------------------------ session */

  function setLoginStatus(message, kind) {
    var box = $("login-status");
    box.textContent = message || "";
    box.hidden = !message;
    box.classList.toggle("is-error", kind === "error");
    box.classList.toggle("is-ok", kind === "ok");
  }

  function showLogin(message, kind) {
    document.body.classList.remove("is-signed-in");
    state.profile = null;
    state.branch = null;
    state.classId = null;
    state.data = { dashboard: null, requests: null, pendingRequests: null, teachers: null, hosts: null, classDetail: null };
    state.errors = {};
    state.rejecting = {};
    $("login-panel").hidden = false;
    $("dashboard").hidden = true;
    $("plate").hidden = true;
    $("item-bar").hidden = true;
    $("item-backdrop").hidden = true;
    document.body.classList.remove("is-plant", "is-item");
    document.body.classList.add("is-login");
    state.expanded = null;
    $("crumb").hidden = true;
    $("bar-count").hidden = true;
    $("bar-school").hidden = true;
    $("logout-button").hidden = true;
    $("menu-button").hidden = true;
    $("menu-apps-link").hidden = true;
    $("foot-counts").textContent = "";
    $("plate-tree").textContent = "";
    Array.prototype.forEach.call(document.querySelectorAll(".sa-panel"), function (panel) { panel.textContent = ""; panel.hidden = true; });
    closeMenu();
    document.title = "학교 학습 현황 | 생각쑥쑥";
    setLoginStatus(message || "", kind);
    showLoginPlant();
  }

  async function enterDashboard(profile) {
    state.profile = profile || {};
    document.body.classList.add("is-signed-in");
    document.body.classList.remove("is-login");
    $("login-panel").hidden = true;
    $("dashboard").hidden = false;
    $("plate").hidden = false;
    $("crumb").hidden = false;
    $("logout-button").hidden = false;
    $("menu-button").hidden = false;
    $("menu-apps-link").hidden = false;
    var school = state.profile.school_name || "";
    $("bar-school").textContent = school;
    $("bar-school").hidden = !school;
    var first = parseHash();
    show(first ? first.branch : null, first ? first.classId : null, {});
    await Promise.all([loadTeacherRequests(), loadExternalHosts(), loadTeachers(), loadDashboard(), loadServiceState()]);
    if (!state.profile) return;   /* the session ended while loading: the login view is already shown */
    /* Waiting requests show as open buds on the first screen. */
    if (!state.branch && state.expanded === null && todoCount() > 0) {
      state.expanded = "todo";
      buildTree();
    }
  }

  async function checkSession() {
    loadServiceState();
    try {
      var profile = await request(ENDPOINTS.session, { method: "GET" });
      if (profile && profile.role === "school_admin") {
        await enterDashboard(profile);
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
      setLoginStatus("이메일과 비밀번호를 모두 입력해 주세요.", "error");
      (!email ? $("login-email") : $("login-password")).focus();
      return;
    }
    var submit = $("login-submit");
    submit.disabled = true;
    setLoginStatus("로그인 중입니다.", "");
    try {
      var profile = await request(ENDPOINTS.login, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ login: email, password: password })
      });
      $("login-form").reset();
      setLoginStatus("", "");
      state.loginAt = Date.now();
      await enterDashboard(profile);
    } catch (error) {
      setLoginStatus(error.message, "error");
    } finally {
      submit.disabled = false;
    }
  }

  async function handleLogout() {
    try {
      await postJson(ENDPOINTS.logout, {});
    } catch (error) {
      /* Clear the view even when the server session already expired. */
    }
    history.replaceState(null, "", window.location.pathname + window.location.search);
    showLogin("로그아웃했습니다.", "ok");
  }

  /* ------------------------------------------------------------------ phone menu */

  function closeMenu() {
    $("menu-button").setAttribute("aria-expanded", "false");
    $("bar-actions").classList.remove("is-open");
  }

  function toggleMenu() {
    var open = $("menu-button").getAttribute("aria-expanded") !== "true";
    $("menu-button").setAttribute("aria-expanded", String(open));
    $("bar-actions").classList.toggle("is-open", open);
    if (open) {
      var first = $("bar-actions").querySelector("button, a");
      if (first) first.focus();
    }
  }

  /* ------------------------------------------------------------------ start */

  document.addEventListener("DOMContentLoaded", function () {
    $("login-form").addEventListener("submit", handleLogin);
    $("logout-button").addEventListener("click", handleLogout);
    $("toast-close").addEventListener("click", closeToast);
    $("menu-button").addEventListener("click", toggleMenu);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && $("menu-button").getAttribute("aria-expanded") === "true") {
        closeMenu();
        $("menu-button").focus();
      }
    });
    document.addEventListener("click", function (event) {
      if ($("menu-button").getAttribute("aria-expanded") === "true" &&
          !event.target.closest("#bar-actions") && !event.target.closest("#menu-button")) closeMenu();
    });
    var tree = $("plate-tree");
    tree.addEventListener("keydown", onTreeKey);
    tree.addEventListener("click", onTreeClick);
    tree.addEventListener("focusin", function (event) {
      var item = event.target.closest('[role="treeitem"]');
      if (item) Array.prototype.forEach.call(tree.querySelectorAll('[role="treeitem"]'), function (other) {
        other.tabIndex = other === item ? 0 : -1;
      });
    });
    window.addEventListener("popstate", function () {
      if (!state.profile) return;
      var target = parseHash();
      if (target) show(target.branch, target.classId, { focusContent: true });
      else if (state.branch) show(null, null, { returning: true });
    });
    window.addEventListener("hashchange", function () {
      if (!state.profile) return;
      var target = parseHash();
      if (target && (target.branch !== state.branch || target.classId !== state.classId)) show(target.branch, target.classId, { focusContent: true });
      else if (!target && state.branch) show(null, null, { returning: true });
    });
    $("back-to-plant").addEventListener("click", goPlant);
    if (phoneQuery.addEventListener) phoneQuery.addEventListener("change", function () { if (state.profile) buildTree(); });
    var resizeTimer = null;
    window.addEventListener("resize", function () {
      clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(function () {
        drawPlate();
        drawLoginTwig();
      }, 120);
    });
    /* The login card grows with an error message, and fonts arrive late: keep the twig on its ring. */
    if (window.ResizeObserver) {
      var twigWatch = new ResizeObserver(function () { drawLoginTwig(); });
      twigWatch.observe($("login-panel"));
      twigWatch.observe(document.querySelector(".sa-login-body"));
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(drawLoginTwig);
    showLoginPlant();
    document.addEventListener("thinkgrow-themechange", drawPlate);
    checkSession();
  });
})();
