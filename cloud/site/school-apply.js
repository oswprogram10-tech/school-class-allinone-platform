/* School application: a school asks to use the service and names the person
 * who becomes its school administrator. Platform operators approve or reject
 * the request. Nothing is kept in browser storage.
 *
 * 2026-12-07: each field shows its own error under it (no reliance on the
 * browser's bubbles), and a sent application swaps the form for a done view so
 * the same school is not sent twice by accident.
 */
(function () {
  "use strict";

  var ENDPOINT = "/api/essay/school-applications";
  var STATUS = "/api/cloud/status";
  var FIELDS = ["school_name", "region", "applicant_name", "applicant_email"];
  var EMPTY_MESSAGES = {
    school_name: "학교 이름을 적어 주세요.",
    region: "학교가 있는 시·군·구를 적어 주세요.",
    applicant_name: "신청하는 분의 이름을 적어 주세요.",
    applicant_email: "결과를 받을 이메일 주소를 적어 주세요."
  };

  function $(id) {
    return document.getElementById(id);
  }

  function setStatus(message, kind) {
    var element = $("apply-status");
    element.textContent = message || "";
    element.hidden = !message;
    element.classList.toggle("is-error", kind === "error");
    element.classList.toggle("is-ok", kind === "ok");
  }

  function fieldError(input, message) {
    var box = $(input.id + "-error");
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
    if (!box) return;
    box.textContent = message || "";
    box.hidden = !message;
  }

  function check(form) {
    var first = null;
    FIELDS.forEach(function (name) {
      var input = form.elements[name];
      var value = String(input.value || "").trim();
      var message = "";
      if (!value) message = EMPTY_MESSAGES[name];
      else if (name === "applicant_email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) message = "이메일 주소 형식을 확인해 주세요. 예: name@school.example";
      fieldError(input, message);
      if (message && !first) first = input;
    });
    var code = form.elements.institution_code;
    var codeValue = String(code.value || "").trim();
    var codeMessage = codeValue && !/^[0-9A-Za-z\-]{1,40}$/.test(codeValue) ? "기관 코드는 영문·숫자·붙임표(-)만 쓸 수 있습니다." : "";
    fieldError(code, codeMessage);
    if (codeMessage && !first) first = code;
    return first;
  }

  function collect(form) {
    var payload = {};
    FIELDS.forEach(function (name) {
      payload[name] = String(form.elements[name].value || "").trim();
    });
    var code = String(form.elements.institution_code.value || "").trim();
    if (code) payload.institution_code = code;
    return payload;
  }

  function showDone(email) {
    $("apply-panel").hidden = true;
    $("apply-done").hidden = false;
    $("done-email").textContent = email;
    $("done-title").focus();
    drawTwig();
  }

  /* Wide screens: a twig from the school plant's stem to the ring on the open card, as on the login screen.
     Below 1024px the drawing sits above the steps and the card, and no twig is drawn. */
  var SVG_NS = "http://www.w3.org/2000/svg";
  var STEM_POINT = [318.0, 247.7];
  var wideQuery = window.matchMedia ? window.matchMedia("(min-width: 1024px)") : { matches: true };

  function svgEl(name, attrs) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }

  function drawTwig() {
    var main = $("main");
    var svg = $("apply-twig");
    var plant = $("seed-plant");
    if (!svg || !plant) return;
    svg.textContent = "";
    var card = $("apply-done").hidden ? $("apply-panel") : $("apply-done");
    var ring = card.querySelector(".sa-apply-ring");
    var box = main.getBoundingClientRect();
    var ctm = plant.getScreenCTM && plant.getScreenCTM();
    if (!wideQuery.matches || !ring || !box.width || !ctm) return;
    svg.setAttribute("viewBox", "0 0 " + box.width.toFixed(1) + " " + box.height.toFixed(1));
    var point = plant.ownerSVGElement.createSVGPoint();
    point.x = STEM_POINT[0];
    point.y = STEM_POINT[1];
    point = point.matrixTransform(ctm);
    var px = point.x - box.left;
    var py = point.y - box.top;
    var spot = ring.getBoundingClientRect();
    var rx = spot.left + spot.width / 2 - box.left;
    var ry = spot.top + spot.height / 2 - box.top;
    var twig = svgEl("path", { "class": "sa-twig sa-login-twig-line", d: "M" + px.toFixed(1) + " " + py.toFixed(1) +
      " C " + (px + (rx - px) * 0.35).toFixed(1) + " " + (py - 60).toFixed(1) + ", " + (rx - (rx - px) * 0.5).toFixed(1) + " " +
      (ry - 10).toFixed(1) + ", " + rx.toFixed(1) + " " + ry.toFixed(1) });
    svg.appendChild(twig);
    var leaf = document.querySelector("#seed-art .sa-ic-leaf");
    if (leaf && typeof twig.getTotalLength === "function") {
      var at = twig.getPointAtLength(twig.getTotalLength() * 0.42);
      var copy = leaf.cloneNode(true);
      copy.setAttribute("transform", "translate(" + at.x.toFixed(1) + " " + at.y.toFixed(1) + ") rotate(-40) scale(0.85)");
      svg.appendChild(copy);
    }
    svg.appendChild(svgEl("circle", { cx: rx.toFixed(1), cy: ry.toFixed(1), r: "6.5", "class": "sa-login-ring-dot" }));
  }

  async function submit(event) {
    event.preventDefault();
    var form = $("apply-form");
    var button = $("apply-submit");
    var invalid = check(form);
    if (invalid) {
      setStatus("빈칸이나 잘못 적은 칸이 있습니다. 칸 아래 안내를 확인해 주세요.", "error");
      invalid.focus();
      return;
    }
    var payload = collect(form);
    button.disabled = true;
    setStatus("신청을 보내는 중입니다.");
    try {
      var response = await fetch(ENDPOINT, {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Accept": "application/json", "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      var result = null;
      try {
        result = await response.json();
      } catch (error) {
        result = null;
      }
      if (!response.ok) {
        throw new Error(result && result.error ? result.error : "신청을 보내지 못했습니다. 잠시 후 다시 시도해 주세요.");
      }
      form.reset();
      setStatus("");
      showDone(payload.applicant_email);
    } catch (error) {
      setStatus(error && error.message ? error.message : "신청을 보내지 못했습니다.", "error");
    } finally {
      button.disabled = false;
    }
  }

  async function loadServiceState() {
    try {
      var response = await fetch(STATUS, { credentials: "same-origin", cache: "no-store", headers: { "Accept": "application/json" } });
      if (!response.ok) return;
      var status = await response.json();
      $("maintenance-banner").hidden = !(status && status.service_state === "maintenance");
    } catch (error) {
      /* The status is optional here: applications are accepted either way. */
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = $("apply-form");
    if (!form) return;
    form.addEventListener("submit", submit);
    form.addEventListener("input", function (event) {
      if (event.target.getAttribute("aria-invalid") === "true") fieldError(event.target, "");
    });
    loadServiceState();
    drawTwig();
    var timer = null;
    window.addEventListener("resize", function () {
      clearTimeout(timer);
      timer = window.setTimeout(drawTwig, 120);
    });
    /* Error lines make the form card longer, and fonts arrive late: keep the twig on its ring. */
    if (window.ResizeObserver) {
      var watch = new ResizeObserver(function () { drawTwig(); });
      watch.observe($("main"));
      watch.observe($("apply-panel"));
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(drawTwig);
  });
})();
