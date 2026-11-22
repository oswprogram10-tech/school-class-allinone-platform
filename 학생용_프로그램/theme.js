/* ThinkGrow theme: light by default, stored per browser. */
(function () {
  "use strict";

  var KEY = "thinkgrow-theme";
  var root = document.documentElement;

  function get() {
    try {
      return localStorage.getItem(KEY) === "dark" ? "dark" : "light";
    } catch (error) {
      return "light";
    }
  }

  /* Keeps one toggle button in step with the theme. A button marked data-theme-switch (the teacher
     switch, theme-switch.js) keeps its markup: only aria-checked, title and the label text change.
     Every other button keeps the plain text button behaviour. */
  function sync(toggle, theme) {
    var dark = theme === "dark";
    var text = dark ? "밝은 화면" : "어두운 화면";
    if (toggle.hasAttribute("data-theme-switch")) {
      toggle.setAttribute("aria-checked", String(dark));
      toggle.setAttribute("title", dark ? "밝은 화면으로 바꾸기" : "어두운 화면으로 바꾸기");
      var label = toggle.querySelector(".tg-theme-switch-label");
      if (label) {
        label.textContent = text;
      }
      toggle.removeAttribute("aria-pressed");
      return;
    }
    toggle.setAttribute("aria-pressed", String(dark));
    toggle.textContent = text;
  }

  function set(theme) {
    var next = theme === "dark" ? "dark" : "light";
    root.dataset.theme = next;
    try {
      localStorage.setItem(KEY, next);
    } catch (error) {
      /* storage may be unavailable; the active theme still applies */
    }
    var toggle = document.getElementById("theme-toggle");
    if (toggle) {
      sync(toggle, next);
    }
    try {
      document.dispatchEvent(new CustomEvent("thinkgrow-themechange", { detail: { theme: next } }));
    } catch (error) {
      /* older browsers without CustomEvent: the theme is already applied */
    }
    return next;
  }

  root.dataset.theme = get();

  function bind() {
    var toggle = document.getElementById("theme-toggle");
    if (!toggle) {
      return;
    }
    toggle.addEventListener("click", function () {
      root.classList.add("theme-transition");
      set(root.dataset.theme === "dark" ? "light" : "dark");
    });
    sync(toggle, root.dataset.theme);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }

  window.ThinkGrowTheme = { get: get, set: set };
})();
