# 이메일 인증 메일 발송·재전송

2026-10-22에 교사 Hosting과 별도 관리자 Hosting에 반영했다.

## 사용하는 곳

- 직접 접속: https://schoolclassscorecheck.web.app/email-verification.html
- 교사 배움터: 로그인 화면, 자료·운영 설정, 내 운영 설정의 `이메일 인증 메일 보내기 / 재전송`.
- 관리자 로그인 화면: 같은 이름의 링크. 관리자 명부 등록 전에도 본인 Auth 계정을 확인할 수 있다.

본인 이메일·비밀번호를 화면에서 입력하고 메일 보내기를 선택한다. 받은 메일의 인증 링크를 누른 뒤 비밀번호를 다시 입력해 `인증 상태 확인`을 선택한다. 이메일 인증은 학교 가입 승인이나 관리자 권한 부여를 대신하지 않는다.

## 동작과 데이터 경계

화면은 같은 Hosting의 `/__/firebase/init.json` 공개 설정을 읽고 프로젝트 ID를 확인한다. Firebase 공식 REST API의 `signInWithPassword` → `lookup`으로 본인 UID·이메일을 확인한 뒤, 미인증 계정에만 `sendOobCode(requestType=VERIFY_EMAIL)`를 요청한다. 인증 완료 여부는 Firebase Auth에서 조회하며 앱이 `emailVerified` 값을 변경하지 않는다.

비밀번호는 요청 후 입력란에서 지우며, 비밀번호·ID 토큰을 저장소·화면·로그에 보관하지 않는다. 앱의 서버 세션 쿠키를 변경하지 않아 기존 교사 로그인은 유지된다. Firebase 요청의 쿠키 전송·리다이렉트·브라우저 응답 캐시는 사용하지 않는다. 재전송은 화면에서 1분 간격으로 제한하며 Firebase의 서버 측 발송 제한도 적용된다. 학교·학급·승인·관리자 명부에는 쓰지 않는다.

## 검증 및 배포

- 합성 응답 UI 시험 7개 통과: 발송, 재전송 제한, 인증 상태 확인, 인증 완료 계정 미발송, 잘못된 인증 정보, 공급자 제한, UID 불일치·프로젝트 불일치 차단, 동시 클릭, 기존 화면 연결 보존.
- Hosting 제한 배포 시험 4개 통과: 조회 전용 계획, 미변경 파일 해시·규칙 보존, 잘못된 업로드 주소 차단, 기준 버전 불일치·누락 차단.
- 기존 Hosting 기반 시험 13개와 기존 클라우드 화면 시험 14개 통과. 새 파일 포함·교사/학생 번들 구분도 확인했다.
- 관리자 TypeScript·Vite 운영 빌드 성공. 배포된 파일을 공개 주소에서 받아 내용이 동일함을 확인했다.
- 브라우저에서 인증 화면과 두 동작 버튼 표시를 확인했다. 실제 메일 수신·링크 클릭은 계정 사용자가 진행한다.

이번 배포는 `scripts/firebase_email_verification_release.py`로 기존 운영 Hosting의 파일 해시와 규칙을 복사하고 제한된 변경만 추가했다. Cloud Run이나 미검증 학교 가입 승인 흐름은 활성화하지 않았다. 앞으로 전체 Hosting을 빌드할 때는 `scripts/firebase_prepare.py`가 동일 기능을 포함한다.

배포·되돌리기 기준 버전은 `docs/releases/email-verification-teacher-2026-10-22.json`과 `docs/releases/email-verification-admin-2026-10-22.json`에 기록했다. 두 기록에는 토큰·비밀번호·인증 링크가 없다.
