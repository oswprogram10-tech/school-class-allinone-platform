/*
 * ThinkGrow theme switch: a small glass switch with a dotted moon (dark screen) and sun (light screen).
 *
 * Reference: the ember-tide video of snapblocks (only its feel was used; no code was bought or copied).
 *   The dotted moon and sun are drawn here from plain SVG circles. No WebGL, no external library.
 *
 * How to use (any page that loads theme.js):
 *   1. Put the data-theme-switch attribute on the theme button:
 *        <button id="theme-toggle" class="theme-toggle" type="button" data-theme-switch>...</button>
 *   2. Load the two files:
 *        <link rel="stylesheet" href="/학생용_프로그램/theme-switch.css">
 *        <script defer src="/학생용_프로그램/theme-switch.js"></script>
 *      The script upgrades every [data-theme-switch] button once. window.ThinkGrowThemeSwitch.upgrade(button)
 *      does the same for one button that is added later.
 *   3. Size the switch with --tg-theme-switch-h on the button (default 50px; the track is 1.72 x that wide).
 *
 * The marketplace (card 8) uses this same part; keep it free of role-specific code.
 *
 * Motion: one progress value p (0 = dark screen, 1 = light screen) draws the knob, the dots, the colours and the
 * light that runs around the knob. requestAnimationFrame runs only while p is moving (700 ms), never in a loop.
 * With prefers-reduced-motion the target state is drawn at once.
 */
(function () {
  "use strict";

  var DURATION = 700;
  var DRAG_START = 4;
  var SCATTER = 6;
  var GRID = 9;
  var STEP = 3;
  var ORIGIN = 2;
  var CENTER = 14;

  /* ---- dotted pictures: computed on a 9 x 9 grid inside a 28 x 28 box ---- */
  function gridPoints() {
    var out = [];
    for (var j = 0; j < GRID; j += 1) {
      for (var i = 0; i < GRID; i += 1) {
        out.push({ x: ORIGIN + i * STEP, y: ORIGIN + j * STEP });
      }
    }
    return out;
  }

  function distance(point, cx, cy) {
    return Math.sqrt((point.x - cx) * (point.x - cx) + (point.y - cy) * (point.y - cy));
  }

  function key(point) {
    return point.x + "," + point.y;
  }

  /* Crescent: inside the big circle and outside the offset circle, plus two small sparkles. */
  function moonPoints() {
    var grid = gridPoints();
    var body = grid.filter(function (point) {
      return distance(point, CENTER, CENTER) <= 12 && distance(point, 21, 12) > 9.5;
    });
    var used = {};
    body.forEach(function (point) { used[key(point)] = true; });
    var sparkle = [{ x: 23, y: 8 }, { x: 20, y: 17 }].filter(function (point) { return !used[key(point)]; });
    return {
      body: body.map(function (point) { return { x: point.x, y: point.y, twinkle: false }; }),
      sparkle: sparkle.map(function (point) { return { x: point.x, y: point.y, twinkle: true }; })
    };
  }

  /* Sun: a 3 x 3 disc (centre distance <= 4.5) plus 8 ray dots 9 away straight and (6, 6) away diagonally. */
  function sunPoints() {
    var out = [];
    var i;
    var j;
    for (j = -1; j <= 1; j += 1) {
      for (i = -1; i <= 1; i += 1) {
        out.push({ x: CENTER + i * STEP, y: CENTER + j * STEP });
      }
    }
    [[9, 0], [-9, 0], [0, 9], [0, -9], [6, 6], [6, -6], [-6, 6], [-6, -6]].forEach(function (ray) {
      out.push({ x: CENTER + ray[0], y: CENTER + ray[1] });
    });
    return out;
  }

  function byAngle(a, b) {
    var aa = Math.atan2(a.y - CENTER, a.x - CENTER);
    var bb = Math.atan2(b.y - CENTER, b.x - CENTER);
    if (aa !== bb) {
      return aa - bb;
    }
    return distance(a, CENTER, CENTER) - distance(b, CENTER, CENTER);
  }

  /* Pairs moon dots with sun dots by index so the same dot travels between the two pictures.
     Both lists end up with the same length; the shorter one is padded with dots hidden at the centre. */
  function buildPairs() {
    var moon = moonPoints();
    var moonAll = moon.body.concat(moon.sparkle);
    var sun = sunPoints();
    var size = Math.max(moonAll.length, sun.length);
    var moonList = moon.body.slice().sort(byAngle).concat(moon.sparkle);
    var sunList = sun.slice().sort(byAngle);
    /* Hidden dots are spread evenly through the list so they do not all collapse onto the same side. */
    function pad(list) {
      var missing = size - list.length;
      var hiddenAt = {};
      for (var k = 0; k < missing; k += 1) {
        hiddenAt[Math.floor((k + 0.5) * size / missing)] = true;
      }
      var out = [];
      var real = 0;
      for (var n = 0; n < size; n += 1) {
        out.push(hiddenAt[n] ? { x: CENTER, y: CENTER, hidden: true } : list[real++]);
      }
      return out;
    }
    moonList = pad(moonList);
    sunList = pad(sunList);
    var pairs = [];
    for (var n = 0; n < size; n += 1) {
      pairs.push({
        from: moonList[n],
        to: sunList[n]
      });
    }
    return pairs;
  }

  /* ---- colours (rgba pieces, mixed by p) ---- */
  var COLOR = {
    dot: [[235, 245, 255, 0.95], [255, 170, 60, 1]],
    track: [[18, 20, 24, 0.52], [255, 248, 235, 0.22]],
    knob: [[255, 255, 255, 0.16], [255, 255, 255, 0.88]],
    glow: [[120, 200, 255, 0.75], [255, 160, 70, 0.8]],
    spin: [[120, 200, 255, 0.95], [255, 160, 70, 0.95]]
  };

  function mix(a, b, p) {
    return a + (b - a) * p;
  }

  function rgba(pair, p) {
    var from = pair[0];
    var to = pair[1];
    return "rgba(" + Math.round(mix(from[0], to[0], p)) + ", " + Math.round(mix(from[1], to[1], p)) + ", " +
      Math.round(mix(from[2], to[2], p)) + ", " + (Math.round(mix(from[3], to[3], p) * 1000) / 1000) + ")";
  }

  /* cubic-bezier(.5, 0, .2, 1) */
  function bezier(x1, y1, x2, y2) {
    function axis(t, a, b) {
      var u = 1 - t;
      return 3 * u * u * t * a + 3 * u * t * t * b + t * t * t;
    }
    return function (x) {
      if (x <= 0) { return 0; }
      if (x >= 1) { return 1; }
      var lo = 0;
      var hi = 1;
      var t = x;
      for (var i = 0; i < 24; i += 1) {
        var value = axis(t, x1, x2);
        if (Math.abs(value - x) < 0.0005) { break; }
        if (value < x) { lo = t; } else { hi = t; }
        t = (lo + hi) / 2;
      }
      return axis(t, y1, y2);
    };
  }

  var ease = bezier(0.5, 0, 0.2, 1);

  function clamp01(value) {
    return value < 0 ? 0 : value > 1 ? 1 : value;
  }

  function reducedMotion() {
    try {
      return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (error) {
      return false;
    }
  }

  function currentTheme() {
    var root = document.documentElement;
    if (root && root.dataset && root.dataset.theme) {
      return root.dataset.theme === "dark" ? "dark" : "light";
    }
    try {
      return window.ThinkGrowTheme.get() === "dark" ? "dark" : "light";
    } catch (error) {
      return "light";
    }
  }

  var SVG_NS = "http://www.w3.org/2000/svg";

  function upgrade(button) {
    if (!button || !button.dataset || button.dataset.themeSwitchReady) {
      return button;
    }
    button.dataset.themeSwitchReady = "1";

    var dark = currentTheme() === "dark";
    var labelText = dark ? "밝은 화면" : "어두운 화면";

    button.classList.add("tg-theme-switch");
    button.setAttribute("role", "switch");
    button.setAttribute("aria-checked", String(dark));
    button.setAttribute("aria-label", "어두운 화면");
    button.setAttribute("title", dark ? "밝은 화면으로 바꾸기" : "어두운 화면으로 바꾸기");
    button.removeAttribute("aria-pressed");

    var label = document.createElement("span");
    label.className = "tg-theme-switch-label";
    label.textContent = labelText;
    var track = document.createElement("span");
    track.className = "tg-theme-switch-track";
    track.setAttribute("aria-hidden", "true");
    var knob = document.createElement("span");
    knob.className = "tg-theme-switch-knob";
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "tg-theme-switch-dots");
    svg.setAttribute("viewBox", "0 0 28 28");
    var group = document.createElementNS(SVG_NS, "g");
    svg.appendChild(group);
    knob.appendChild(svg);
    track.appendChild(knob);

    while (button.firstChild) {
      button.removeChild(button.firstChild);
    }
    button.appendChild(label);
    button.appendChild(track);

    /* One random push direction per dot, fixed for the life of the switch. */
    var dots = buildPairs().map(function (pair) {
      var angle = Math.random() * Math.PI * 2;
      var circle = document.createElementNS(SVG_NS, "circle");
      circle.setAttribute("r", "1.1");
      circle.setAttribute("cx", String(pair.from.x));
      circle.setAttribute("cy", String(pair.from.y));
      if (pair.from.twinkle) {
        circle.setAttribute("class", "tg-theme-switch-twinkle");
      }
      group.appendChild(circle);
      return {
        el: circle,
        from: pair.from,
        to: pair.to,
        dx: Math.cos(angle),
        dy: Math.sin(angle),
        o0: pair.from.hidden ? 0 : 1,
        o1: pair.to.hidden ? 0 : 1
      };
    });

    var state = { p: dark ? 0 : 1, frame: 0, drag: null, suppress: false, suppressTimer: 0 };
    function render() {
      var p = clamp01(state.p);
      var motion = reducedMotion();
      var scatter = motion ? 0 : Math.sin(Math.PI * p) * SCATTER;
      var spin = motion ? 0 : Math.sin(Math.PI * p);
      var style = button.style;
      style.setProperty("--ts-p", String(Math.round(p * 1000) / 1000));
      style.setProperty("--ts-track", rgba(COLOR.track, p));
      style.setProperty("--ts-knob", rgba(COLOR.knob, p));
      style.setProperty("--ts-glow", rgba(COLOR.glow, p));
      style.setProperty("--ts-spin-color", rgba(COLOR.spin, p));
      style.setProperty("--ts-glow-y", String(Math.round((1 - 2 * p) * 1000) / 1000));
      style.setProperty("--ts-angle", Math.round(p * 360) + "deg");
      style.setProperty("--ts-spin", String(Math.round(spin * 1000) / 1000));
      group.setAttribute("fill", rgba(COLOR.dot, p));
      dots.forEach(function (dot) {
        var x = mix(dot.from.x, dot.to.x, p) + dot.dx * scatter;
        var y = mix(dot.from.y, dot.to.y, p) + dot.dy * scatter;
        dot.el.setAttribute("cx", String(Math.round(x * 100) / 100));
        dot.el.setAttribute("cy", String(Math.round(y * 100) / 100));
        dot.el.setAttribute("opacity", String(Math.round(mix(dot.o0, dot.o1, p) * 1000) / 1000));
      });
      button.setAttribute("data-ts-rest", p === 0 ? "dark" : p === 1 ? "light" : "moving");
    }

    function stop() {
      if (state.frame) {
        cancelAnimationFrame(state.frame);
        state.frame = 0;
      }
    }

    function animateTo(target) {
      stop();
      if (reducedMotion() || state.p === target) {
        state.p = target;
        render();
        return;
      }
      var start = state.p;
      var begin = 0;
      function tick(now) {
        if (!begin) { begin = now; }
        var t = clamp01((now - begin) / DURATION);
        state.p = mix(start, target, ease(t));
        if (t >= 1) {
          state.p = target;
          state.frame = 0;
          render();
          return;
        }
        render();
        state.frame = requestAnimationFrame(tick);
      }
      state.frame = requestAnimationFrame(tick);
    }

    function onThemeChange(event) {
      var theme = event && event.detail && event.detail.theme ? event.detail.theme : currentTheme();
      animateTo(theme === "dark" ? 0 : 1);
    }
    document.addEventListener("thinkgrow-themechange", onThemeChange);

    /* ---- dragging ---- */
    function travel() {
      var width = track.getBoundingClientRect().width - knob.getBoundingClientRect().width - 10;
      return width > 1 ? width : 1;
    }

    function inKnob(target) {
      return !!target && (target === knob || (knob.contains && knob.contains(target)));
    }

    button.addEventListener("pointerdown", function (event) {
      if (event.button > 0 || !inKnob(event.target)) {
        return;
      }
      stop();
      state.drag = { id: event.pointerId, x: event.clientX, p: state.p, travel: travel(), moving: false };
      try { button.setPointerCapture(event.pointerId); } catch (error) { /* capture is optional */ }
    });

    button.addEventListener("pointermove", function (event) {
      var drag = state.drag;
      if (!drag || event.pointerId !== drag.id) {
        return;
      }
      var dx = event.clientX - drag.x;
      if (!drag.moving) {
        if (Math.abs(dx) <= DRAG_START) {
          return;
        }
        drag.moving = true;
      }
      state.p = clamp01(drag.p + dx / drag.travel);
      render();
    });

    function release(event, cancelled) {
      var drag = state.drag;
      if (!drag || event.pointerId !== drag.id) {
        return;
      }
      state.drag = null;
      try { button.releasePointerCapture(event.pointerId); } catch (error) { /* already released */ }
      if (!drag.moving) {
        return;
      }
      state.suppress = true;
      clearTimeout(state.suppressTimer);
      state.suppressTimer = setTimeout(function () { state.suppress = false; }, 400);
      var now = currentTheme();
      var next = cancelled ? now : state.p >= 0.5 ? "light" : "dark";
      if (next !== now && window.ThinkGrowTheme) {
        document.documentElement.classList.add("theme-transition");
        window.ThinkGrowTheme.set(next);
        /* the themechange event runs the rest of the way */
        if (state.frame === 0 && state.p !== (next === "dark" ? 0 : 1)) {
          animateTo(next === "dark" ? 0 : 1);
        }
      } else {
        animateTo(now === "dark" ? 0 : 1);
      }
    }
    button.addEventListener("pointerup", function (event) { release(event, false); });
    button.addEventListener("pointercancel", function (event) { release(event, true); });

    /* The click that follows a drag must not toggle again. Capture phase: it runs before theme.js's click handler. */
    button.addEventListener("click", function (event) {
      if (state.suppress) {
        state.suppress = false;
        clearTimeout(state.suppressTimer);
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }, true);

    render();
    button.themeSwitch = { get progress() { return state.p; }, dots: dots.length };
    return button;
  }

  function upgradeAll() {
    var buttons = document.querySelectorAll("[data-theme-switch]");
    for (var i = 0; i < buttons.length; i += 1) {
      upgrade(buttons[i]);
    }
  }

  window.ThinkGrowThemeSwitch = { upgrade: upgrade, points: buildPairs };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", upgradeAll);
  } else {
    upgradeAll();
  }
})();
