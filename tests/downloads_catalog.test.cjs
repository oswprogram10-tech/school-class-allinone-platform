const test = require("node:test");
const assert = require("node:assert/strict");
const {parseCatalog, start} = require("../cloud/site/downloads.js");
const origin = "https://schoolclassscorecheck.web.app";
const release = () => ({status:"published", channel:"stable", role:"teacher", platform:"windows-x86_64", version:"1.0.0", package_type:"installer", url:"/downloads/releases/teacher-1.0.0-setup.exe", bytes:1048576, sha256:"a".repeat(64), released_at:"2026-11-03T00:00:00Z"});
const catalog = (...releases) => ({schema_version:1, channel:"stable", publication_approved:true, releases});
test("current catalog cannot expose a development file", () => {
  const current = require("../cloud/site/downloads/catalog.json");
  assert.deepEqual(parseCatalog(current, origin), []);
  assert.deepEqual(parseCatalog({...catalog(release()), publication_approved:false}, origin), []);
});
test("draft and preview releases are never displayed", () => {
  assert.deepEqual(parseCatalog(catalog({...release(), status:"draft"}, {...release(), channel:"preview"}), origin), []);
});
test("latest stable version is selected numerically", () => {
  const result = parseCatalog(catalog({...release(), version:"1.9.0"}, {...release(), version:"1.10.0"}), origin);
  assert.equal(result.length, 1); assert.equal(result[0].version, "1.10.0");
  assert.throws(() => parseCatalog(catalog(release(), release()), origin));
});
test("untrusted destinations and invalid package metadata fail closed", () => {
  const cases = [
    {url:"https://evil.example/setup.exe"}, {url:"javascript:alert(1)"},
    {url:"/downloads/releases/../../setup.exe"}, {url:"/downloads/releases/%2e%2e/setup.exe"},
    {url:"/downloads/releases/setup.exe?token=secret"}, {sha256:"bad"}, {bytes:0},
    {platform:"android-aarch64"}, {package_type:"app_store"}, {version:"1.0.0-beta"}
  ];
  for (const patch of cases) assert.throws(() => parseCatalog(catalog({...release(), ...patch}), origin), JSON.stringify(patch));
});
test("Apple links require an official App Store destination", () => {
  const apple = {...release(), role:"parent", platform:"ios", package_type:"app_store", url:"https://apps.apple.com/kr/app/id123"};
  assert.equal(parseCatalog(catalog(apple), origin)[0].packageType, "app_store");
  assert.throws(() => parseCatalog(catalog({...apple, url:"https://apps.apple.com.evil.example/app"}), origin));
});
test("fetch failure leaves the preparing markup untouched", async () => {
  const status = {}; const doc = {getElementById: () => status, querySelectorAll: () => {throw Error("must not render");}};
  await start(doc, async () => {throw Error("offline");}, origin);
  assert.match(status.textContent, /불러오지 못했습니다/);
});
