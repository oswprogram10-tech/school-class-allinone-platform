/* 생각쑥쑥 공개 홈페이지 동작.
   로그인·세션·자료 조회는 기존 앱이 담당하며 이 페이지는 어떤 API도 호출하지 않는다. */
(function () {
  "use strict";

  var docEl = document.documentElement;
  docEl.classList.add("js");

  var reduceMotion = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : { matches: false };

  /* ---------- 머리글 배경 ---------- */
  var header = document.getElementById("site-header");
  function updateHeader() {
    if (header) header.classList.toggle("scrolled", window.scrollY > 8);
  }
  window.addEventListener("scroll", updateHeader, { passive: true });
  updateHeader();

  /* ---------- 등장 효과(1회) ---------- */
  var revealables = [].slice.call(document.querySelectorAll("[data-reveal], [data-reveal-card]"));
  function revealNow(el) { el.classList.add("is-revealed"); }

  if (reduceMotion.matches || !("IntersectionObserver" in window)) {
    revealables.forEach(revealNow);
  } else {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        revealNow(entry.target);
        observer.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
    revealables.forEach(function (el) { observer.observe(el); });
  }

  /* ---------- 모바일 메뉴 ---------- */
  var toggle = document.querySelector(".menu-toggle");
  var menu = document.getElementById("mobile-menu");
  if (toggle && menu) {
    var setMenu = function (open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      menu.hidden = !open;
    };
    setMenu(false);
    toggle.addEventListener("click", function () {
      var open = toggle.getAttribute("aria-expanded") === "true";
      setMenu(!open);
    });
    menu.addEventListener("click", function (event) {
      if (event.target.closest("a")) setMenu(false);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || menu.hidden) return;
      setMenu(false);
      toggle.focus();
    });
  }

  /* ---------- 기능 탭 ---------- */
  var tabList = document.querySelector('.tab-list');
  var compactTabs = window.matchMedia('(max-width: 767px)');
  function updateTabOrientation() {
    if (tabList) tabList.setAttribute('aria-orientation', compactTabs.matches ? 'horizontal' : 'vertical');
  }
  updateTabOrientation();
  compactTabs.addEventListener('change', updateTabOrientation);
  var tabs = [].slice.call(document.querySelectorAll('.tab-list [role="tab"]'));
  function selectTab(tab, focus) {
    tabs.forEach(function (item) {
      var selected = item === tab;
      item.setAttribute("aria-selected", selected ? "true" : "false");
      item.tabIndex = selected ? 0 : -1;
      var panel = document.getElementById(item.getAttribute("aria-controls"));
      if (panel) panel.hidden = !selected;
    });
    if (focus) tab.focus();
  }
  tabs.forEach(function (tab, index) {
    tab.addEventListener("click", function () { selectTab(tab, false); });
    tab.addEventListener("keydown", function (event) {
      var target = null;
      if (event.key === "ArrowDown" || event.key === "ArrowRight") {
        target = tabs[(index + 1) % tabs.length];
      } else if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
        target = tabs[(index - 1 + tabs.length) % tabs.length];
      } else if (event.key === "Home") {
        target = tabs[0];
      } else if (event.key === "End") {
        target = tabs[tabs.length - 1];
      }
      if (target) {
        event.preventDefault();
        selectTab(target, true);
      }
    });
  });
})();
