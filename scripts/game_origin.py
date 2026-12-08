"""Game-origin Hosting site (plan S1/S3): one config, two generated Firebase entries.

cloud/game_origin.json holds the app origins that may frame games and the site ids.
This module renders the game site's Hosting entry (public dir + strong CSP) into
firebase.production.json and cloud/firebase.json, so the header values are never
typed by hand. It never deploys and never contacts Firebase.

    python scripts/game_origin.py --check   # fail if a Firebase config drifted
    python scripts/game_origin.py --write   # regenerate the game site entries
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "cloud" / "game_origin.json"
PLACEHOLDER_SITE = "games-<프로젝트>"
# kind -> (Firebase config file, public dir prefix relative to that file)
TARGETS = {
    "production": (ROOT / "firebase.production.json", "dist/firebase/"),
    "local": (ROOT / "cloud" / "firebase.json", "../dist/firebase/"),
}
ORIGIN = re.compile(r"^(https?)://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?$")
SITE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
APP_CONFIG_NAME = "game-origin-config.mjs"


def load_config(path=CONFIG):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if not re.fullmatch(r"[a-z0-9-]+", str(config.get("game_public", ""))):
        raise ValueError("game_public must be a plain directory name")
    for kind in TARGETS:
        section = config.get(kind)
        if not isinstance(section, dict):
            raise ValueError(f"game origin config needs a {kind} section")
        origins = section.get("app_origins")
        if not isinstance(origins, list) or not origins:
            raise ValueError(f"{kind}.app_origins must list at least one origin")
        for origin in origins:
            match = ORIGIN.fullmatch(str(origin))
            if not match:
                raise ValueError(f"{kind}.app_origins has an invalid origin: {origin!r}")
            if kind == "production" and match.group(1) != "https":
                raise ValueError(f"production app origins must use https: {origin!r}")
        for key in ("app_site", "game_site"):
            site = str(section.get(key, ""))
            if not (SITE.fullmatch(site) or (kind == "production" and key == "game_site" and site == PLACEHOLDER_SITE)):
                raise ValueError(f"{kind}.{key} is not a Firebase site id: {site!r}")
        if section["app_site"] == section["game_site"]:
            raise ValueError(f"{kind}: the game site must differ from the app site")
        if "game_origin" in section:
            game = ORIGIN.fullmatch(str(section["game_origin"]))
            if kind != "production" or not game or game.group(1) != "https":
                raise ValueError(f"{kind}.game_origin must be a production https origin: {section['game_origin']!r}")
            if section["game_origin"] in origins:
                raise ValueError(f"{kind}.game_origin must differ from every app origin")
    return config


def game_site_ready(config):
    """False while the production game site id is still the documented placeholder."""
    return config["production"]["game_site"] != PLACEHOLDER_SITE


def production_game_origin(config):
    """The public origin of the production game site: its connected domain when configured
    (``production.game_origin``, domain plan D-2), else the Firebase default host; None while
    the site id is still the placeholder."""
    if not game_site_ready(config):
        return None
    return config["production"].get("game_origin") or f"https://{config['production']['game_site']}.web.app"


def all_app_origins(config):
    """Production first (the default way back), then local preview origins."""
    seen = []
    for kind in ("production", "local"):
        for origin in config[kind]["app_origins"]:
            if origin not in seen:
                seen.append(origin)
    return seen


def game_csp(app_origins):
    return ("sandbox allow-scripts allow-forms; default-src 'self' data: blob:; script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; connect-src 'none'; "
            f"frame-ancestors {' '.join(app_origins)}; object-src 'none'; base-uri 'none'")


def game_headers(app_origins):
    # Access-Control-Allow-Origin: the sandboxed page has an opaque ("null") origin, so the
    # game's own <script type="module" crossorigin> requests are CORS requests to this site.
    return [{"source": "**", "headers": [
        {"key": "Content-Security-Policy", "value": game_csp(app_origins)},
        {"key": "X-Content-Type-Options", "value": "nosniff"},
        {"key": "Referrer-Policy", "value": "no-referrer"},
        {"key": "Cache-Control", "value": "no-cache"},
        {"key": "Access-Control-Allow-Origin", "value": "*"},
    ]}]


CONTENT_REWRITE_SOURCE = "/api/games/*/content/**"
API_REWRITE_SOURCE = "/api/**"


def content_rewrites(app_entry):
    """The game site's only Cloud Run rewrite (production): uploaded game content.

    The ``run`` target is copied from the app site's ``/api/**`` rewrite so the service name is
    written once. Uploaded game content is served by the API under a path-embedded grant, so the
    game site can forward just that path and the sandboxed page stays on the game origin.
    """
    for rewrite in app_entry.get("rewrites") or []:
        if isinstance(rewrite, dict) and rewrite.get("source") == API_REWRITE_SOURCE and "run" in rewrite:
            return [{"source": CONTENT_REWRITE_SOURCE, "run": rewrite["run"]}]
    raise ValueError(f"The app Hosting entry has no {API_REWRITE_SOURCE} run rewrite to copy")


def game_entry(config, kind, app_entry=None):
    _, prefix = TARGETS[kind]
    section = config[kind]
    entry = {"site": section["game_site"], "public": prefix + config["game_public"],
             "ignore": ["firebase*.json", "**/.*", "**/node_modules/**"]}
    # Only the production site has a Cloud Run to forward to; the local emulators run the API separately.
    if kind == "production":
        entry["rewrites"] = content_rewrites(app_entry)
    entry["headers"] = game_headers(section["app_origins"])
    return entry


def hosting_entries(firebase_config):
    hosting = firebase_config.get("hosting")
    if isinstance(hosting, dict):
        return [hosting]
    if isinstance(hosting, list) and all(isinstance(entry, dict) for entry in hosting):
        return hosting
    raise ValueError("Firebase hosting config must be an object or a list of objects")


def _is_game_entry(entry, config):
    return entry.get("public", "").rstrip("/").endswith("/" + config["game_public"])


def app_hosting(firebase_config, config=None):
    config = config or load_config()
    entries = [entry for entry in hosting_entries(firebase_config) if not _is_game_entry(entry, config)]
    if len(entries) != 1:
        raise ValueError("Expected exactly one app Hosting entry")
    return entries[0]


def game_hosting(firebase_config, config=None):
    """The game site entry, or None before S1 is configured."""
    config = config or load_config()
    entries = [entry for entry in hosting_entries(firebase_config) if _is_game_entry(entry, config)]
    if len(entries) > 1:
        raise ValueError("More than one game Hosting entry")
    return entries[0] if entries else None


def render(firebase_config, config, kind):
    """Return a copy of a Firebase config with [app entry, generated game entry]."""
    result = dict(firebase_config)
    app = dict(app_hosting(firebase_config, config))
    app = {"site": config[kind]["app_site"], **{k: v for k, v in app.items() if k != "site"}}
    result["hosting"] = [app, game_entry(config, kind, app)]
    return result


def _compact(value, indent=0):
    """JSON in the repository's hand style: flat objects and short values on one line."""
    inline = json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    flat = all(not isinstance(child, (dict, list)) for child in children)
    if not isinstance(value, (dict, list)) or (flat and isinstance(value, dict)) or indent + len(inline) <= 100:
        return inline
    pad = " " * (indent + 2)
    if isinstance(value, dict):
        items = [pad + json.dumps(key, ensure_ascii=False) + ": " + _compact(child, indent + 2)
                 for key, child in value.items()]
        return "{\n" + ",\n".join(items) + "\n" + " " * indent + "}"
    items = [pad + _compact(child, indent + 2) for child in value]
    return "[\n" + ",\n".join(items) + "\n" + " " * indent + "]"


def dump(firebase_config):
    return _compact(firebase_config) + "\n"


def app_config_module(config, kind="production"):
    """Bytes of /game-origin-config.mjs for the app site (plan S2): the origin the student shell may
    frame the static games from, or null while the production game site id is still the placeholder.
    A local build (``kind="local"``, the emulator launcher) is always null: no game site runs locally,
    so games load from the app origin under the CSP sandbox header and nothing reaches production."""
    if kind not in TARGETS:
        raise ValueError(f"unknown build kind: {kind!r}")
    origin = production_game_origin(config) if kind == "production" else None
    return ("// Generated by scripts/firebase_prepare.py from cloud/game_origin.json. Do not edit.\n"
            f"export const GAME_ORIGIN = {json.dumps(origin)};\n").encode("utf-8")


def sync(write):
    config = load_config()
    drifted = []
    for kind, (path, _) in TARGETS.items():
        current = path.read_text(encoding="utf-8")
        wanted = dump(render(json.loads(current), config, kind))
        if current != wanted:
            drifted.append(path.relative_to(ROOT).as_posix())
            if write:
                path.write_text(wanted, encoding="utf-8")
    return drifted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        changed = sync(write=args.write)
    except ValueError as error:
        print(f"error: {error}")
        sys.exit(2)
    if args.write:
        print("updated: " + ", ".join(changed) if changed else "already up to date")
    elif changed:
        print("out of date (run --write): " + ", ".join(changed))
        sys.exit(1)
    else:
        print("game origin config is in sync")
    if not game_site_ready(load_config()):
        print(f"note: production game_site is still the placeholder {PLACEHOLDER_SITE}")
