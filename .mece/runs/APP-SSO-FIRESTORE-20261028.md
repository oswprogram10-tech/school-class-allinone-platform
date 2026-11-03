# APP-SSO-FIRESTORE-20261028 검증 기록

모든 검증은 로컬·합성 자료만 사용했다. Firebase/GCP/Cloud Run에는 연결하지 않았다.

| 확인 | 실행 | 결과 |
|---|---|---|
| B21 앱 단위·HTTP 회귀 | `npm test` (`apps/b21-school-operations`) | 54 통과, 0 실패 |
| B22 앱 단위·HTTP 회귀 | `npm test` (`apps/b22-transition-support`) | 36 통과, 0 실패 |
| ThinkGrow OIDC 역할·쿠키 정책 | `python -m unittest discover -s tests -p test_oidc_provider.py` | 4 통과, 0 실패 |
| 앱 런처·카탈로그 | `node --test tests/test_app_launcher.js` | 27개 시나리오 통과(테스트 파일 1 pass, 0 실패) |
| JS 문법 | `node --check`로 B21/B22 OIDC·신규 테스트·카탈로그·런처 테스트 모듈 검사 | 통과 |
| Python 문법 | `ast.parse`로 `cloud/oidc_provider.py`, `tests/test_oidc_provider.py` 검사 | 통과 |
| 공백 오류 | `git diff --check` 범위 검사 | 오류 없음. CRLF 변환 안내만 출력 |

B21 테스트에는 합성 Firestore fake로 식단 슬롯 이동과 삭제·감사 원자성을 확인하는 2개 테스트가 포함된다. B22 테스트에는 OIDC 앱 세션/인증 흐름 해시와 전용 DB adapter fake 검증이 포함된다. 이번 변경으로 B21·B22에 각각 7개씩 OIDC 합성 흐름 테스트를 추가해 start의 PKCE S256·state·nonce·정확한 redirect URI, callback의 백채널 교환, 역할 경계, 잘못된 callback, 만료/재사용 flow, 앱 전용 로그아웃을 확인했다. B21 `teacher`는 `OIDC_ROLE_NOT_ALLOWED`, B22 `school_admin`은 `OIDC_ROLE_NOT_ALLOWED`로 거부된다. OIDC 실제 리디렉션, Firebase 세션, Cloud IAM·TTL, named DB 네트워크 연결은 검증하지 않았다.

이번 최종 실행은 추가 sandbox 권한 없이 로컬에서 직접 수행했고 B21 54/54, B22 36/36, ThinkGrow OIDC 4/4, 앱 런처 27개 시나리오가 통과했다. localhost HTTP와 임시 파일을 사용하는 기존 테스트도 환경 오류 없이 완료됐다. 이 실행은 Firebase/GCP/Cloud Run에 연결하지 않았다.

앱 목록 안내 수정 후 `node --test tests/test_app_launcher.js`를 재실행해 27개 합성 시나리오가 통과했고, 수정 파일 `cloud/site/apps.html`, `cloud/site/apps.js`, `tests/test_app_launcher.js`의 `git diff --check`가 통과했다. Hosting 파일 준비·배포는 실행하지 않았다.
