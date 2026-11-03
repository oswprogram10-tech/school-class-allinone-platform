# 설치형 역할 API 연결과 배포

2026-11-03. 설치형 앱의 교사 채점·학부모 소식·정적 게임 계약을 전용 오프라인 API에 연결했다.

- `offline_roles.py`: 기기 서명·현재 epoch·역할·권한을 검증하고 선택한 교사 제출물, 승인된 학부모 자료, 게임 패키지를 앱/계정/기기에 결속해 서명한다.
- 교사 채점은 현재 제출 판본과 채점 revision을 트랜잭션에서 비교하고 `offlineGradingOperations` 장부와 같이 커밋한다. 재전송은 같은 결과를 반환하고 새 채점은 항상 비공개다. 기존 웹 채점·공개도 revision을 갱신한다.
- 학부모 메시지는 기존 승인 연결·연결 차수 검사와 현재 기기 epoch를 재사용한다. 동일 요청의 메시지와 알림은 한 번만 생성한다. 보고서·공지·생활 요약은 기존 공개/철회 검사 결과만 준비한다.
- 게임은 기존 마켓플레이스의 게시·승인·접근·ZIP 해시 검사를 거친다. 정적 `offline.solo=true`, `host_api=1` 패키지만 내보낸다. 학생은 현재 등록 수업에 교사가 명시적으로 배정한 판본만 준비하며 다른 수업의 게임을 선택하지 못한다. 기존 게임 전부의 오프라인 호환이나 서버형 로컬 실행을 완료로 표시하지 않는다.
- 기기 자격·발급 제한·수신 중복 장부·게임 배정 권한은 교사 백업 복원으로 되살리지 않도록 범위에서 제외했다.

합성 오프라인 서버 검사 40개와 학부모 관련 회귀 검사 63개를 통과했다. 실제 사용자 자료를 조회·수정하는 검수는 하지 않았다. 앱 UI·코어·Windows/Android 빌드 근거와 SDK/패키지 제한은 [설치형 저장소의 연결 기록](https://github.com/oswprogram10-tech/thinkgrow-offline-app/blob/main/docs/role-domains-and-games-2026-11-03.md)을 따른다.

## 배포

- 프로젝트: `schoolclassscorecheck`, 전용 서비스: `thinkgrow-offline-api`.
- 준비 소스 SHA-256: `76cb9104e7dbc2a1735e4d1403587b0fa78442ba0104f8b0b788ad02af7fcfc6`.
- 활성 리비전: `thinkgrow-offline-api-00004-2s6`, Hosting version: `9724477542d92928`.
- 메인 API는 `think-grow-api-00058-976`을 유지했다. 별도 API의 소스·이미지만 갱신하고 Hosting의 `/api/offline/**` 경로를 확인했다.
- 발급키는 기존 Secret Manager 참조와 설치판의 고정 공개 메타데이터를 재사용했다. 업데이트에는 개인 발급키 파일을 열 필요가 없다. bootstrap의 별도 키 준비 경계는 유지한다.
- 공개 capabilities에서 `role_workspace_enabled=true`, `offline_game_host_api=1`을 확인했다. 서명 없는 역할 요청은 `403 OFFLINE_DEVICE_PROOF_REJECTED`로 차단된다.
- 다운로드 catalog는 `publication_approved=false`, `releases=[]`다. 앱 설치 파일은 공개하지 않았다.

상태 기록은 `cloud/offline-deployment-state.json`이다. 기존 통합 브랜치의 다른 미커밋 작업은 이 기능 커밋에 포함하지 않는다.
