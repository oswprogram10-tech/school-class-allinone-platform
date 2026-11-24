"""Run only demo Firebase emulators; never authenticate or deploy to Google Cloud."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_prepare import prepare
from cloud.config import EMULATOR_HOSTS


def development_environment():
    env = {name: value for name, value in os.environ.items() if name not in {
        "GOOGLE_APPLICATION_CREDENTIALS", "FIREBASE_TOKEN", "FIREBASE_CONFIG", "FIREBASE_AUTH_EMULATOR_HOST",
        "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST", "ESSAY_DB_PATH"}}
    cache = ROOT / "tmp/firebase-runtime"
    temporary = cache / "temp"
    temporary.mkdir(parents=True, exist_ok=True)
    env.update(THINKGROW_ENV="emulator", GCLOUD_PROJECT="demo-think-grow", GOOGLE_CLOUD_PROJECT="demo-think-grow",
               PORT="5200", THINKGROW_PUBLIC_ORIGIN="http://127.0.0.1:5200", CI="1",
               FIREBASE_EMULATORS_PATH=str(cache / "emulators"), XDG_CONFIG_HOME=str(cache / "config"),
               FIREBASE_CLI_DISABLE_UPDATE_CHECK="true", PYTHONIOENCODING="utf-8",
               TEMP=str(temporary), TMP=str(temporary), TMPDIR=str(temporary))
    candidates = list((cache / "java21").glob("*/bin/java.exe")) + list((cache / "java21").glob("*/bin/java"))
    if candidates:
        env["JAVA_HOME"] = str(candidates[0].parent.parent)
        env["PATH"] = str(candidates[0].parent) + os.pathsep + env.get("PATH", "")
    return env


def firebase_cli():
    paths = [ROOT / "cloud/node_modules/firebase-tools/lib/bin/firebase.js"]
    global_command = shutil.which("firebase.cmd") or shutil.which("firebase")
    if global_command:
        paths.append(Path(global_command).parent / "node_modules/firebase-tools/lib/bin/firebase.js")
    for path in paths:
        if path.is_file():
            metadata = json.loads((path.parents[2] / "package.json").read_text(encoding="utf-8"))
            if metadata["version"] != "15.19.1":
                continue
            return [shutil.which("node") or "node", str(path)]
    raise RuntimeError("Run npm ci in cloud/ to install the pinned Firebase CLI 15.19.1")


def check(env, runtime=False):
    java = shutil.which("java", path=env["PATH"])
    if not java:
        raise RuntimeError("Java 21 or newer is required for Firestore/Storage emulators")
    result = subprocess.run([java, "-version"], env=env, capture_output=True, text=True, timeout=15)
    match = re.search(r'version "(\d+)', result.stderr + result.stdout)
    if result.returncode or not match or int(match[1]) < 21:
        raise RuntimeError("Java 21 or newer is required; the existing Java installation is not modified")
    firebase_cli()
    if runtime:
        try:
            import firebase_admin  # noqa: F401
        except ImportError as error:
            raise RuntimeError("Install the cloud API dependency with: python -m pip install -r cloud/requirements.txt") from error
    return {"project": "demo-think-grow", "java_major": int(match[1]), "firebase_cli": "15.19.1", "production_access": False}


def require_ports_available(ports=(4401, 4501, 8085, 9099, 9199, 5100, 5200)):
    """Fail safely when a required local port is unavailable; never stop another process."""
    unavailable = []
    for port in ports:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
            if exclusive is not None:
                probe.setsockopt(socket.SOL_SOCKET, exclusive, 1)
            probe.bind(("127.0.0.1", port))
        except OSError:
            unavailable.append(port)
        finally:
            probe.close()

    if unavailable:
        blocked = ", ".join(str(port) for port in unavailable)
        raise RuntimeError(
            f"Required local port(s) unavailable: {blocked}. "
            "No process or Firebase locator file was changed. Identify the owner and stop it manually only if appropriate."
        )


def require_local_loopback():
    """Fail fast when this environment cannot connect to a local TCP listener."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.settimeout(1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
                client.settimeout(1)
                client.connect(listener.getsockname())
                connection, _ = listener.accept()
                connection.close()
    except OSError as error:
        raise RuntimeError(
            f"Local TCP loopback is unavailable ({error}). Firebase emulators require localhost connections; "
            "allow local loopback for this test process and retry. No other process was changed."
        ) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "start", "test", "stage2", "stage2-browser"))
    args = parser.parse_args()
    env = development_environment()
    result = check(env, runtime=args.command != "check")
    print(json.dumps(result), flush=True)
    if args.command == "check":
        return 0
    require_ports_available()
    require_local_loopback()
    print(json.dumps(prepare(ROOT, ROOT / "dist/firebase", origin_kind="local"), ensure_ascii=False), flush=True)
    common = ["--config", str(ROOT / "cloud/firebase.json"), "--project", "demo-think-grow", "--only", "auth,firestore,storage,hosting"]
    if args.command in {"test", "stage2", "stage2-browser"}:
        # The Firebase CLI shell executes this fixed path; Python is explicitly chosen.
        worker = "online_stage2_emulator.py" if args.command.startswith("stage2") else "firebase_emulator_smoke.py"
        if args.command == "stage2-browser":
            env["THINKGROW_STAGE2_BROWSER_ONLY"] = "1"
        else:
            env.pop("THINKGROW_STAGE2_BROWSER_ONLY", None)
        smoke_args = [sys.executable, "-B", str(ROOT / "scripts" / worker)]
        smoke = subprocess.list2cmdline(smoke_args) if os.name == "nt" else shlex.join(smoke_args)
        return subprocess.call(firebase_cli() + ["emulators:exec", *common, "--non-interactive", smoke], cwd=ROOT, env=env)
    api_env = dict(env)
    api_env.update(EMULATOR_HOSTS)
    api = subprocess.Popen([sys.executable, "-B", "-m", "cloud.api_server", "--static-root", str(ROOT / "dist/firebase/hosting")], cwd=ROOT, env=api_env)
    try:
        return subprocess.call(firebase_cli() + ["emulators:start", *common, "--non-interactive"], cwd=ROOT, env=env)
    except KeyboardInterrupt:
        return 0
    finally:
        api.terminate()
        try:
            api.wait(timeout=10)
        except subprocess.TimeoutExpired:
            api.kill()
            api.wait(timeout=5)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
