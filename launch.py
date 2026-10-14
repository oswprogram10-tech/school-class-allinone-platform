"""Windows 배치 인코딩에 의존하지 않는 통합 실행기."""
import argparse
import pathlib
import runpy
import shutil
import subprocess
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parent


def main():
    if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='학급 진단 및 게임 플랫폼 실행')
    parser.add_argument('--check', action='store_true', help='서버를 시작하지 않고 실행 환경만 확인')
    args = parser.parse_args()

    if sys.version_info < (3, 9):
        print('[오류] Python 3.9 이상이 필요합니다.')
        return 1
    print(f'[확인] Python: {sys.executable}', flush=True)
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
