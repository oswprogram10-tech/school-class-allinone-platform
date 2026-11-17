'use strict';
// Game-origin copy of the in-memory localStorage shim (plan S1/S3).
// A sandboxed game page has an opaque origin, so the real localStorage throws.
// Served as /thinkgrow-storage-shim.js because the game origin blocks inline scripts;
// it is loaded as a classic script before the game's module scripts run.
(function () {
  var values = new Map();
  var storage = {
    getItem: function (key) { return values.has(String(key)) ? values.get(String(key)) : null; },
    setItem: function (key, value) { values.set(String(key), String(value)); },
    removeItem: function (key) { values.delete(String(key)); },
    clear: function () { values.clear(); },
    key: function (index) { var keys = Array.from(values.keys()); return index in keys ? keys[index] : null; }
  };
  Object.defineProperty(storage, 'length', { get: function () { return values.size; } });
  Object.defineProperty(window, 'localStorage', { configurable: true, value: storage });
})();
