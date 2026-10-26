/* Public home page verification with bundled Playwright + local Chrome.
   Synthetic data only; runs against the local static preview server. */
"use strict";
const path = require("path");
const fs = require("fs");
const { chromium } = require("C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright");

const BASE = "http://127.0.0.1:8797";
const OUT = path.join(__dirname, "screens");
fs.mkdirSync(OUT, { recursive: true });

const results = [];
function record(step, ok, detail) {
  results.push({ step, ok, detail: detail || "" });
  console.log((ok ? "PASS" : "FAIL") + " - " + step + (detail ? " :: " + detail : ""));
}

async function noHorizontalScroll(page, label) {
  const over = await page.evaluate(() => {
    const doc = document.scrollingElement;
    return { scrollW: doc.scrollWidth, innerW: window.innerWidth };
  });
  record("no-horizontal-scroll " + label, over.scrollW <= over.innerW + 1,
    "scrollWidth=" + over.scrollW + " innerWidth=" + over.innerW);
}

async function shot(page, name, fullPage) {
  if (fullPage) await scrollThroughPage(page);
  await page.screenshot({ path: path.join(OUT, name), fullPage: !!fullPage });
  console.log("saved " + name);
}

/* Scroll in user-sized steps so IntersectionObserver reveals fire like a real read. */
async function scrollThroughPage(page) {
  await page.evaluate(async () => {
    const step = Math.round(window.innerHeight * 0.7);
    for (let y = 0; y <= document.body.scrollHeight; y += step) {
      window.scrollTo({ top: y, behavior: "instant" });
      await new Promise((r) => setTimeout(r, 180));
    }
    window.scrollTo({ top: 0, behavior: "instant" });
  });
  await page.waitForTimeout(700);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });

  /* ---------- 1. Desktop viewports: hero render + full page ---------- */
  for (const vp of [
    { name: "1440x900", width: 1440, height: 900 },
    { name: "1280x800", width: 1280, height: 800 },
    { name: "1024x768", width: 1024, height: 768 },
  ]) {
    const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1400); // entrance animation settles within ~1s
    const hero = await page.evaluate(() => ({
      title: document.getElementById("hero-title")?.textContent.replace(/\s+/g, " ").trim(),
      buttons: [...document.querySelectorAll(".hero .hero-actions a")].map((a) => a.textContent.trim()),
      revealed: document.getElementById("hero-title")?.classList.contains("is-revealed"),
      opacity: getComputedStyle(document.getElementById("hero-title")).opacity,
    }));
    record("hero " + vp.name, hero.title.startsWith("수업의 순간을 모아,") && hero.buttons.length === 2 && hero.opacity === "1",
      JSON.stringify(hero));
    await noHorizontalScroll(page, vp.name);
    await shot(page, "home-" + vp.name + "-hero.png", false);
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(900);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(300);
    await shot(page, "home-" + vp.name + "-full.png", true);
    await page.close();
  }

  /* ---------- 2. Tablet 768x1024 ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 768, height: 1024 } });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1400);
    const cards = await page.evaluate(() => {
      const stage = document.querySelector(".hero-stage");
      const rects = [...stage.querySelectorAll(".hero-card")].map((c) => c.getBoundingClientRect());
      return rects.map((r) => ({ x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width) }));
    });
    const twoColumns = cards.length === 4
      && cards[0].x === cards[2].x && cards[1].x === cards[3].x
      && cards[0].x !== cards[1].x
      && cards[2].y > cards[0].y && cards[3].y > cards[1].y;
    record("tablet hero cards 2x2 (768)", twoColumns, JSON.stringify(cards));
    await noHorizontalScroll(page, "768x1024");
    await shot(page, "home-768x1024-full.png", true);
    await page.close();
  }

  /* ---------- 3. Phone 390x844: layout, menu, buttons ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1400);
    await noHorizontalScroll(page, "390x844");

    // Student login reachable without opening the menu
    const studentLink = page.locator('.header-actions a.header-student');
    record("phone header student link visible", await studentLink.isVisible(),
      "href=" + await studentLink.getAttribute("href"));
    const stacked = await page.evaluate(() => {
      const acts = document.querySelectorAll(".hero-actions .pill");
      const a = acts[0].getBoundingClientRect(), b = acts[1].getBoundingClientRect();
      return b.y > a.y + a.height - 2;
    });
    record("phone hero buttons stacked", stacked);

    await shot(page, "home-390x844-hero.png", false);
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(900);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(300);
    await shot(page, "home-390x844-full.png", true);

    // Mobile menu open/close with Escape + focus return
    const toggle = page.locator(".menu-toggle");
    await toggle.click();
    const menuVisible = await page.evaluate(() => {
      const m = document.getElementById("mobile-menu");
      return !m.hidden && m.querySelector("a[href='/교사용_프로그램/essay.html']") !== null;
    });
    record("phone menu opens with teacher link", menuVisible);
    await shot(page, "home-390x844-menu-open.png", false);
    await page.keyboard.press("Escape");
    const menuClosed = await page.evaluate(() => document.getElementById("mobile-menu").hidden);
    const focusBack = await page.evaluate(() => document.activeElement?.classList.contains("menu-toggle"));
    record("phone menu Escape closes + focus returns", menuClosed && focusBack);
    await page.close();
  }

  /* ---------- 4. Feature tabs: click + keyboard ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.goto(BASE + "/#features", { waitUntil: "networkidle" });
    await page.waitForTimeout(1200);
    await shot(page, "home-1440x900-features.png", false);

    await page.click("#tab-assign");
    await page.waitForTimeout(320);
    const afterClick = await page.evaluate(() => ({
      assign: !document.getElementById("panel-assign").hidden,
      classPanel: document.getElementById("panel-class").hidden,
      heading: document.querySelector("#panel-assign h3")?.textContent,
    }));
    record("tab click switches panel", afterClick.assign && afterClick.classPanel && afterClick.heading === "과제·평가",
      JSON.stringify(afterClick));
    await shot(page, "home-1440x900-tab-assign.png", false);

    // keyboard: focus active tab, ArrowRight -> 활동·게임
    await page.focus("#tab-assign");
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(320);
    const afterKey = await page.evaluate(() => ({
      selected: document.activeElement?.id,
      activityVisible: !document.getElementById("panel-activity").hidden,
    }));
    record("tab keyboard ArrowRight", afterKey.selected === "tab-activity" && afterKey.activityVisible,
      JSON.stringify(afterKey));
    await page.keyboard.press("End");
    await page.waitForTimeout(320);
    const growthVisible = await page.evaluate(() => !document.getElementById("panel-growth").hidden);
    record("tab keyboard End selects 성장 기록", growthVisible);
    await shot(page, "home-1440x900-tab-growth.png", false);

    // anchor navigation
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.click('.main-nav a[href="#guide"]');
    await page.waitForTimeout(900);
    const guideVisible = await page.evaluate(() => {
      const r = document.getElementById("guide").getBoundingClientRect();
      return r.top >= -50 && r.top < window.innerHeight;
    });
    record("anchor navigation to #guide", guideVisible);

    // hero buttons link to the existing apps
    const hrefs = await page.evaluate(() =>
      [...document.querySelectorAll(".hero-actions a")].map((a) => a.getAttribute("href")));
    record("hero links", hrefs[0] === "/교사용_프로그램/essay.html" && hrefs[1] === "/학생용_프로그램/essay.html",
      hrefs.join(" , "));
    await page.close();
  }

  /* ---------- 5. Reduced motion ---------- */
  {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    const heroState = await page.evaluate(() => {
      const el = document.getElementById("hero-title");
      return { opacity: getComputedStyle(el).opacity, transform: getComputedStyle(el).transform };
    });
    record("reduced-motion shows content immediately", heroState.opacity === "1" && heroState.transform === "none",
      JSON.stringify(heroState));
    await shot(page, "home-1440x900-reduced-motion.png", false);
    await page.close();
  }

  /* ---------- 6. No-JS: content readable, links present ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, javaScriptEnabled: false });
    await page.goto(BASE + "/", { waitUntil: "load" });
    const heroState = await page.evaluate(() => {
      const el = document.getElementById("hero-title");
      return { opacity: getComputedStyle(el).opacity };
    });
    record("no-JS content visible", heroState.opacity === "1", JSON.stringify(heroState));
    await page.close();
  }

  /* ---------- 7. 200% zoom equivalent (640x400) ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 640, height: 400 } });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1200);
    const studentVisible = await page.locator(".header-student").isVisible();
    const toggleVisible = await page.locator(".menu-toggle").isVisible();
    record("200%-zoom header controls reachable", studentVisible && toggleVisible);
    await noHorizontalScroll(page, "640x400");
    await shot(page, "home-640x400-zoom200.png", false);
    await page.close();
  }

  /* ---------- 8. Teacher login page renders (synthetic session -> 401) ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.addInitScript(() => {
      const realFetch = window.fetch;
      window.fetch = async (input, init) => {
        const url = typeof input === "string" ? input : input.url;
        if (url.includes("/api/essay/session")) {
          return new Response(JSON.stringify({ error: "로그인이 필요합니다." }),
            { status: 401, headers: { "Content-Type": "application/json" } });
        }
        return realFetch(input, init);
      };
    });
    await page.goto(BASE + "/교사용_프로그램/essay.html", { waitUntil: "networkidle" });
    await page.waitForTimeout(800);
    const login = await page.evaluate(() => ({
      authVisible: !document.getElementById("auth").hidden,
      loginForm: !!document.getElementById("login-form"),
      emailField: !!document.querySelector('#login-form input[name="login"][type="email"]'),
      signupUi: !!document.getElementById("cloud-signup-ui"),
    }));
    record("teacher login screen renders", login.authVisible && login.loginForm && login.emailField && login.signupUi,
      JSON.stringify(login));
    await shot(page, "teacher-login-1440x900.png", false);
    await page.close();
  }

  /* ---------- 9. Student login + relogin popup flow (synthetic responses) ---------- */
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    let assignmentCalls = 0;
    await page.addInitScript(() => {
      const realFetch = window.fetch;
      window.__syntheticCount = 0;
      window.fetch = async (input, init) => {
        const url = typeof input === "string" ? input : input.url;
        const m = url.match(/\/api\/essay\/([^/?]+)/);
        const api = m ? decodeURIComponent(m[1]) : null;
        if (api === "session") {
          return new Response(JSON.stringify({ error: "로그인이 필요합니다." }),
            { status: 401, headers: { "Content-Type": "application/json" } });
        }
        if (api === "login") {
          return new Response(JSON.stringify({ id: "synthetic-1", name: "합성 예시 학생", role: "student" }),
            { status: 200, headers: { "Content-Type": "application/json" } });
        }
        if (api && api !== "logout") {
          window.__syntheticCount += 1;
          return new Response(JSON.stringify({ error: "로그인 상태가 만료되었습니다. 다시 로그인해 주세요." }),
            { status: 401, headers: { "Content-Type": "application/json" } });
        }
        return realFetch(input, init);
      };
    });
    await page.goto(BASE + "/학생용_프로그램/essay.html", { waitUntil: "networkidle" });
    await page.waitForTimeout(800);
    const loginVisible = await page.evaluate(() => !document.getElementById("auth").hidden);
    record("student login screen renders", loginVisible);
    await shot(page, "student-login-1440x900.png", false);

    // synthetic login -> first data call 401 -> relogin flow (login view + notice + focus)
    await page.fill('#login-form input[name="login"]', "12");
    await page.fill('#login-form input[name="password"]', "123456");
    await page.click('#login-form button[type="submit"], #login-form button:not([disabled])');
    await page.waitForTimeout(1200);
    const popup = await page.evaluate(() => {
      const dialog = document.getElementById("app-notice-dialog");
      return {
        dialogOpen: !!dialog && dialog.open,
        dialogTitle: document.getElementById("app-notice-title")?.textContent.trim(),
        dialogMessage: document.getElementById("app-notice-message")?.textContent.trim(),
        authVisible: !document.getElementById("auth").hidden,
        loginFormVisible: !document.getElementById("login-form").closest("section,#auth,[hidden]")?.hidden && !!document.getElementById("login-form"),
      };
    });
    record("student relogin popup after synthetic 401",
      popup.dialogOpen && popup.dialogTitle === "로그인이 필요합니다" && (popup.dialogMessage || "").includes("만료") && popup.authVisible,
      JSON.stringify(popup));
    await shot(page, "student-relogin-popup-1440x900.png", false);
    await page.close();
  }

  await browser.close();

  const failed = results.filter((r) => !r.ok);
  console.log("\n== summary: " + (results.length - failed.length) + "/" + results.length + " passed ==");
  if (failed.length) {
    failed.forEach((f) => console.log("FAILED: " + f.step + " :: " + f.detail));
    process.exit(1);
  }
})().catch((error) => { console.error(error); process.exit(1); });
