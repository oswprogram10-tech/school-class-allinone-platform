/* School application: a school asks to use the service and names the person
 * who becomes its school administrator. Platform operators approve or reject
 * the request. Nothing is kept in browser storage.
 */
(function () {
  "use strict";

  var ENDPOINT = "/api/essay/school-applications";
  var FIELDS = ["school_name", "region", "applicant_name", "applicant_email"];

  function $(id) {
    return document.getElementById(id);
  }

  function setStatus(message, kind) {
    var element = $("apply-status");
    element.textContent = message || "";
    element.classList.toggle("is-error", kind === "error");
    element.classList.toggle("is-ok", kind === "ok");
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

  async function submit(event) {
    event.preventDefault();
    var form = $("apply-form");
    var button = $("apply-submit");
    if (!form.reportValidity()) return;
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
      setStatus("신청을 받았습니다. 운영자가 확인한 뒤 " + payload.applicant_email + " 주소로 결과를 알려 드립니다.", "ok");
    } catch (error) {
      setStatus(error && error.message ? error.message : "신청을 보내지 못했습니다.", "error");
    } finally {
      button.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = $("apply-form");
    if (form) form.addEventListener("submit", submit);
  });
})();
