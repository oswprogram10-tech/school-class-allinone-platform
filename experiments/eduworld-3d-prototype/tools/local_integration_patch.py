"""Prepare local gateway compatibility only; do not apply changes to platform files."""
import argparse
import difflib
from pathlib import Path
from integration_patch import GAME, REPO, replace_once


def changes(repo=REPO):
    result = {}
    name = '서버/game_gateway.py'
    source = (repo / name).read_text(encoding='utf-8')
    old = '            headers["X-Classroom-Proxy"] = runtime.ticket(key, role, handler.command, path)'
    new = old + '''
            if key == "eduworld-3d":
                # The existing authorization above has checked current class membership.
                # Bind the individual actor into a short-lived, instance-specific claim.
                from .game_access import actor
                import base64, hashlib, hmac
                user = actor(handler)
                token = state.get("instance_token")
                if not user or user.get("role") != role or not token or not state.get("scope"):
                    raise RuntimeErrorResponse("EduWorld는 담당 학급 계정 입장이 필요합니다.", 403)
                claim = {"game": key, "instance": state["instance"], "scope": state["scope"],
                         "role": role, "actor_id": str(user["id"]),
                         "display_name": str(user.get("display_name") or user.get("name") or role),
                         "method": handler.command, "path": path, "expires": int(time.time()) + 30}
                encoded = base64.urlsafe_b64encode(json.dumps(claim, separators=(",", ":")).encode()).decode().rstrip("=")
                headers["X-Classroom-Proxy"] = encoded + "." + hmac.new(token.encode(), encoded.encode(), hashlib.sha256).hexdigest()'''
    changed = replace_once(source, old, new)
    changed = replace_once(changed, 'connection_type = http.client.HTTPSConnection if runtime.protocol() == "https" else http.client.HTTPConnection', 'connection_type = http.client.HTTPSConnection if runtime.protocol() == "https" and key != "eduworld-3d" else http.client.HTTPConnection')
    changed = replace_once(changed, 'kwargs = {"context": runtime.client_context()} if runtime.protocol() == "https" else {}', 'kwargs = {"context": runtime.client_context()} if runtime.protocol() == "https" and key != "eduworld-3d" else {}')
    old = '            data = data.replace(b"<head>", b"<head>" + script, 1)'
    # The static branch uses a deeper indentation; target only process branch.
    changed = replace_once(changed, '\n' + old + '\n', '\n            if key != "eduworld-3d":\n    ' + old + '\n')
    result[name] = (source, changed)
    name = '서버/game_runtime.py'
    source = (repo / name).read_text(encoding='utf-8')
    old = 'req = urllib.request.Request(f"{self.protocol()}://127.0.0.1:{port}{health_path}",'
    new = 'req = urllib.request.Request(f"{\'http\' if key == \'eduworld-3d\' else self.protocol()}://127.0.0.1:{port}{health_path}",'
    result[name] = (source, replace_once(source, old, new))
    name = '서버/game_module.py'
    source = (repo / name).read_text(encoding='utf-8')
    old = 'url = f"{self.protocol_getter()}://127.0.0.1:{self.port}{health_path}"'
    new = 'url = f"{\'http\' if self.id == \'eduworld-3d\' else self.protocol_getter()}://127.0.0.1:{self.port}{health_path}"'
    result[name] = (source, replace_once(source, old, new))
    return result


def generate(destination):
    patch = ''.join(''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='a/'+name, tofile='b/'+name)) for name,(before,after) in changes().items())
    destination.write_text(patch,encoding='utf-8',newline='\n')
    return destination


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=GAME/'integration/thinkgrow-local-gateway.patch')
    print(generate(parser.parse_args().output))
