"""Windows 배치 인코딩에 의존하지 않는 통합 실행기."""
import argparse
import os
import pathlib
import runpy
import shutil
import subprocess
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parent

def load_config(path):
    if not path:return
    allowed={'CLASSROOM_PUBLIC_HOST','CLASSROOM_TLS_CERT','CLASSROOM_TLS_KEY','CLASSROOM_TLS_CA','ESSAY_DB_PATH','ESSAY_AI_ENABLED','OPENAI_API_KEY','OPENAI_MODEL','ESSAY_AI_DAILY_REQUESTS'}
    for line in pathlib.Path(path).read_text(encoding='utf-8-sig').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):continue
        key,sep,value=line.partition('=');key=key.strip();value=value.strip()
        if not sep or key not in allowed:raise ValueError('환경 설정 항목을 확인해 주세요. 지원하지 않는 키는 적용하지 않습니다.')
        if len(value)>=2 and value[0]==value[-1] and value[0] in {'\"',"'"}:value=value[1:-1]
        if value:os.environ.setdefault(key,value)


def main():
    if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='학급 진단 및 게임 플랫폼 실행')
    from 서버.app_version import VERSION
    parser.add_argument('--version', action='version', version='생각쑥쑥 '+VERSION)
    parser.add_argument('--check', action='store_true', help='서버를 시작하지 않고 실행 환경만 확인')
    parser.add_argument('--config', help='보호된 환경 설정 파일 경로 (API 키 내용은 출력하지 않음)')
    args = parser.parse_args()
    load_config(args.config)
    sys.path.insert(0,str(ROOT))
    from 서버 import classroom_tls
    tls_context=classroom_tls.server_context()
    if tls_context:os.environ['ESSAY_HTTPS']='1'
    print('[확인] HTTPS: '+('인증서/키 로딩 성공 (기기 신뢰 설치·실제 접속은 별도 확인)' if tls_context else '미설정 — 합성 자료 시험 전용 HTTP'),flush=True)

    if sys.version_info < (3, 9):
        print('[오류] Python 3.9 이상이 필요합니다.')
        return 1
    print(f'[확인] Python: {sys.executable}', flush=True)
    try:
        import cryptography.hazmat.primitives.asymmetric.ed25519  # noqa: F401
    except ImportError:
        print('[오류] 게임 모듈 서명 검증 라이브러리가 없습니다. 저장소 루트에서 python -m pip install -r requirements.txt 를 실행해주세요.')
        return 1
    print('[확인] Ed25519 서명 검증 라이브러리: cryptography', flush=True)
    node = shutil.which('node')
    if not node:
        print('[오류] Node.js를 찾을 수 없습니다. Node.js 18 이상 설치 후 실행창을 다시 열어주세요.')
        return 1
    version = subprocess.run([node, '--version'], capture_output=True, text=True, timeout=10)
    if version.returncode or int(version.stdout.strip().lstrip('v').split('.')[0]) < 18:
        print('[오류] Node.js 18 이상이 필요합니다.')
        return 1
    print(f'[확인] Node.js: {version.stdout.strip()}', flush=True)

    server = ROOT / '서버' / 'start_server.py'
    pico = ROOT / '교사용_프로그램' / 'pico'
    for filename in [server, ROOT / '서버' / 'classroom_security.js', pico / 'package.json']:
        if not filename.is_file():
            print(f'[오류] 필요한 파일이 없습니다: {filename}')
            return 1
    dependency = subprocess.run([node, '-e', "require('ws')"], cwd=pico, capture_output=True, timeout=10)
    if dependency.returncode:
        if args.check:
            print('[오류] 피코 파크의 ws 라이브러리가 없습니다. START.bat을 일반 실행하면 설치합니다.')
            return 1
        npm = shutil.which('npm.cmd') or shutil.which('npm')
        if not npm:
            print('[오류] npm을 찾을 수 없습니다. Node.js 설치를 확인해주세요.')
            return 1
        print('[설치] 피코 파크 ws 라이브러리를 설치합니다...', flush=True)
        result = subprocess.run([npm, 'install'], cwd=pico)
        if result.returncode:
            print('[오류] 라이브러리 설치 실패. 위의 npm 오류와 인터넷 연결을 확인해주세요.')
            return result.returncode
        dependency = subprocess.run([node, '-e', "require('ws')"], cwd=pico, capture_output=True, timeout=10)
        if dependency.returncode:
            print('[오류] 설치 후에도 ws 라이브러리를 불러올 수 없습니다.')
            return 1

    vote_dir = ROOT / '교사용_프로그램' / 'vote'
    if (vote_dir / 'package.json').is_file():
        vote_dep = subprocess.run([node, '-e', "require('socket.io'); require('express'); require('qrcode')"], cwd=vote_dir, capture_output=True, timeout=10)
        if vote_dep.returncode:
            if args.check:
                print('[오류] 익명 투표·룰렛 라이브러리가 없습니다. START.bat을 일반 실행하면 설치합니다.')
                return 1
            npm = shutil.which('npm.cmd') or shutil.which('npm')
            if not npm:
                print('[오류] npm을 찾을 수 없습니다. Node.js 설치를 확인해주세요.')
                return 1
            print('[설치] 익명 투표·룰렛 라이브러리를 설치합니다...', flush=True)
            result = subprocess.run([npm, 'install'], cwd=vote_dir)
            if result.returncode:
                print('[오류] 라이브러리 설치 실패. 위의 npm 오류와 인터넷 연결을 확인해주세요.')
                return result.returncode
            vote_dep = subprocess.run([node, '-e', "require('socket.io'); require('express'); require('qrcode')"], cwd=vote_dir, capture_output=True, timeout=10)
            if vote_dep.returncode:
                print('[오류] 설치 후에도 익명 투표·룰렛 라이브러리를 불러올 수 없습니다.')
                return 1
        sqlite_check = subprocess.run([node, '-e', "require('node:sqlite')"], capture_output=True, timeout=10)
        if sqlite_check.returncode:
            print('[오류] Node.js 내장 node:sqlite 모듈이 지원되지 않습니다. 익명 투표 기능을 위해 Node.js 22.5.0 이상이 필요합니다.')
            return 1

    # Edu Runner 3D's libraries are not in the school ZIP (Prisma needs a per-OS engine). Without them
    # the app still starts; only that game shows "준비 안 됨" (서버/game_runtime.py RUNTIME_LIBRARIES).
    runner_dir = ROOT / '교사용_프로그램' / 'edu-runner-3d'
    runner_check = "require('express'); require('qrcode'); require('socket.io'); require('socket.io-client'); require('three'); require('@prisma/client')"
    runner_later = '[안내] 에듀런 3D만 쓸 수 없고 나머지는 그대로 실행합니다. 인터넷이 되는 상태에서 START.bat을 다시 실행하면 설치합니다.'
    if (runner_dir / 'package.json').is_file():
        runner_dep = subprocess.run([node, '-e', runner_check], cwd=runner_dir, capture_output=True, timeout=15)
        if runner_dep.returncode and args.check:
            print('[안내] 에듀런 3D 라이브러리가 없습니다. START.bat을 일반 실행하면 설치합니다.')
            print(runner_later)
        elif runner_dep.returncode:
            npm = shutil.which('npm.cmd') or shutil.which('npm')
            if not npm:
                print('[안내] npm을 찾을 수 없어 에듀런 3D 라이브러리를 설치하지 못했습니다.')
                print(runner_later)
            else:
                lockfile = runner_dir / 'package-lock.json'
                install_cmd = [npm, 'ci', '--omit=dev'] if lockfile.is_file() else [npm, 'install', '--omit=dev']
                print('[설치] 에듀런 3D 서버 라이브러리를 설치합니다...', flush=True)
                result = subprocess.run(install_cmd, cwd=runner_dir)
                runner_dep = subprocess.run([node, '-e', runner_check], cwd=runner_dir, capture_output=True, timeout=15) if not result.returncode else result
                if result.returncode:
                    print('[안내] 에듀런 3D 라이브러리 설치 실패. 위의 npm 오류와 인터넷 연결을 확인해주세요.')
                    print(runner_later)
                elif runner_dep.returncode:
                    print('[안내] 설치 후에도 에듀런 3D 라이브러리를 불러올 수 없습니다.')
                    print(runner_later)
    print('[확인] 실행 환경 검사 완료.', flush=True)
    if args.check:
        return 0
    runpy.run_path(str(server), run_name='__main__')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
