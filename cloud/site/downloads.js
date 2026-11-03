(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root.document) api.start(root.document, root.fetch.bind(root), root.location.origin);
})(typeof window === "undefined" ? globalThis : window, function () {
  "use strict";
  var platforms = { teacher: ["windows-x86_64"], student: ["windows-x86_64", "android-aarch64", "ipados"], parent: ["android-aarch64", "ios"] };
  var versionPattern = /^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$/;
  function compareVersion(a, b) {
    var x = a.split(".").map(Number), y = b.split(".").map(Number);
    for (var i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i];
    return 0;
  }
  function release(raw, origin) {
    if (!raw || raw.status !== "published" || raw.channel !== "stable") return null;
    if (!Object.hasOwn(platforms, raw.role) || !platforms[raw.role].includes(raw.platform) ||
        typeof raw.version !== "string" || !versionPattern.test(raw.version) ||
        typeof raw.url !== "string" || raw.url.length > 500 ||
        typeof raw.released_at !== "string" || !Number.isFinite(Date.parse(raw.released_at))) throw new Error("Invalid release");
    var url = new URL(raw.url, origin);
    if (url.username || url.password || url.hash || url.search) throw new Error("Download URL rejected");
    var store = raw.package_type === "app_store";
    if (store) {
      if (!["ipados", "ios"].includes(raw.platform) || url.protocol !== "https:" || url.hostname !== "apps.apple.com") throw new Error("Store URL rejected");
    } else {
      if (!["installer", "portable", "apk"].includes(raw.package_type) || url.origin !== origin ||
          !/^\/downloads\/releases\/[A-Za-z0-9][A-Za-z0-9._/-]*$/.test(url.pathname) ||
          url.pathname.split("/").some(function (s) { return s.startsWith("."); }) ||
          !Number.isSafeInteger(raw.bytes) || raw.bytes <= 0 || raw.bytes > 2 * 1024 * 1024 * 1024 ||
          typeof raw.sha256 !== "string" || !/^[a-f0-9]{64}$/.test(raw.sha256)) throw new Error("File metadata rejected");
      if (raw.platform === "windows-x86_64") {
        if (raw.package_type === "installer" && !/\.(exe|msi)$/i.test(url.pathname)) throw new Error("Installer format");
        if (raw.package_type === "portable" && !/\.(exe|zip)$/i.test(url.pathname)) throw new Error("Portable format");
        if (raw.package_type === "apk") throw new Error("Platform format");
      } else if (raw.platform === "android-aarch64") {
        if (raw.package_type !== "apk" || !/\.apk$/i.test(url.pathname)) throw new Error("Android format");
      } else throw new Error("Apple apps require store distribution");
    }
    if (raw.minimum_os != null && (typeof raw.minimum_os !== "string" || raw.minimum_os.length > 120)) throw new Error("OS description");
    return { role: raw.role, platform: raw.platform, packageType: raw.package_type,
      version: raw.version, url: url.href, bytes: store ? null : raw.bytes,
      sha256: store ? null : raw.sha256, releasedAt: raw.released_at, minimumOs: raw.minimum_os || "" };
  }
  function parseCatalog(data, origin) {
    if (!data || data.schema_version !== 1 || data.channel !== "stable" || !Array.isArray(data.releases) || data.releases.length > 64) throw new Error("Catalog format");
    if (data.publication_approved !== true) return [];
    var selected = new Map(), seen = new Set();
    data.releases.forEach(function (raw) {
      var r = release(raw, origin);
      if (!r) return;
      var key = [r.role, r.platform, r.packageType].join(":");
      var identity = key + ":" + r.version;
      if (seen.has(identity)) throw new Error("Ambiguous release");
      seen.add(identity);
      if (!selected.has(key) || compareVersion(r.version, selected.get(key).version) > 0) selected.set(key, r);
    });
    return Array.from(selected.values()).sort(function (a, b) {
      return ["installer", "apk", "app_store", "portable"].indexOf(a.packageType) - ["installer", "apk", "app_store", "portable"].indexOf(b.packageType);
    });
  }
  function node(doc, tag, className, text) {
    var n = doc.createElement(tag);
    if (className) n.className = className;
    if (text != null) n.textContent = text;
    return n;
  }
  function render(doc, releases) {
    Array.from(doc.querySelectorAll(".download-slot")).forEach(function (slot) {
      var matches = releases.filter(function (r) { return r.role === slot.dataset.role && r.platform === slot.dataset.platform; });
      if (!matches.length) return;
      var action = slot.querySelector(".download-action");
      action.replaceChildren();
      matches.forEach(function (r) {
        var item = node(doc, "div", "release-item");
        var label = { installer: "설치 프로그램 받기", portable: "무설치 파일 받기", apk: "APK 받기", app_store: "App Store에서 보기" }[r.packageType];
        var a = node(doc, "a", "pill pill-solid", label);
        a.href = r.url;
        if (r.packageType === "app_store") a.rel = "noopener";
        else a.setAttribute("download", "");
        item.append(a);
        var parts = ["v" + r.version];
        if (r.bytes != null) parts.push((r.bytes / 1000000).toFixed(1) + " MB");
        parts.push(new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", dateStyle: "medium" }).format(new Date(r.releasedAt)));
        if (r.minimumOs) parts.push(r.minimumOs);
        item.append(node(doc, "p", "release-meta", parts.join(" · ")));
        if (r.sha256) {
          var details = node(doc, "details", "release-hash");
          details.append(node(doc, "summary", "", "파일 확인 (SHA-256)"), node(doc, "code", "", r.sha256));
          item.append(details);
        }
        action.append(item);
      });
    });
    if (releases.length) {
      doc.querySelector(".download-notice strong").textContent = "정식 설치판을 다운로드할 수 있습니다.";
      doc.querySelector(".download-notice p").textContent = "역할과 운영체제에 맞는 파일을 선택하세요. 아직 배포하지 않은 기기는 준비 중으로 표시합니다.";
      doc.querySelector(".footer-note").textContent = "파일별 버전·용량과 배포 정보를 확인한 뒤 다운로드하세요.";
    }
  }
  async function start(doc, fetcher, origin) {
    var status = doc.getElementById("catalog-status");
    try {
      var response = await fetcher("/downloads/catalog.json", { credentials: "omit", cache: "no-store", redirect: "error" });
      if (!response.ok) throw new Error("Catalog unavailable");
      var releases = parseCatalog(await response.json(), origin);
      render(doc, releases);
      status.textContent = releases.length ? "공개된 정식 파일만 표시합니다." : "현재는 정식 설치판을 준비 중입니다.";
    } catch (_) {
      status.textContent = "배포 목록을 불러오지 못했습니다. 잠시 후 다시 확인해 주세요.";
    }
  }
  return { parseCatalog: parseCatalog, compareVersion: compareVersion, render: render, start: start };
});
