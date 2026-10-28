# B08 QTI 3.0 표준 콘텐츠 내보내기 구현 조사

- **작성일:** 2026-10-27
- **상태:** **형식 수준 내보내기 구현 완료. 실제 LMS 가져오기·실행·성적 전송은 미검증**
- **선택 범위:** B08의 대안 B(표준 콘텐츠 내보내기), 형식은 QTI 3.0 단독 ZIP
- **제외:** LTI 실행·SSO·성적 전달, SCORM, H5P, Common Cartridge 패키징, 외부 LMS 계정 연결
- **검증 데이터:** 합성 문항만 사용. 실제 학생·교사 계정, 운영 Firestore, 실제 학교 자료는 사용하지 않았다.

> 이 문서는 “표준 형식으로 문항을 내보낼 수 있다”와 “특정 LMS에서 정상 동작한다”를 구분한다. 현재 구현은 전자만 해당하며, 후자는 대상 LMS·버전·테스트 환경이 확인되지 않아 주장하지 않는다.

## 1. 결정

| 항목 | 결정 |
| --- | --- |
| B08 범위 | 외부 LMS 계정 연결·실행·성적 전달이 아니라 교사 문항의 표준 형식 내보내기 |
| 형식 | QTI 3.0 단독 패키지(`imsmanifest.xml` + `assessment.xml` + item XML) |
| 문항 수 | 패키지당 1문항. 여러 문항 묶음 내보내기는 이번 범위가 아니다. |
| 지원 문항 유형 | 현재 7종(`essay`, `true_false`, `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank`) |
| LMS 호환성 표시 | 항상 `lms_import_verified: false` |
| 접근 권한 | 문제를 작성한 교사 본인만. 학생·다른 교사·비로그인 사용자 불가 |
| 결과 전달 | 없음. QTI 패키지는 채점 결과를 다시 보내지 않는다. |

QTI 3.0은 2023-12-18 Final로 공개되었고, Best Practices and Implementation Guide 3.0.1은 2024-10-01 Final이다. QTI 1.2/Common Cartridge 1.3보다 표현 범위가 넓어 연결형·배열형까지 표준 상호작용으로 옮길 수 있지만, QTI 3를 실제로 가져오는 LMS는 QTI 1.2 계열보다 적을 수 있다. 따라서 “최신 표준”과 “학교 LMS에서 바로 동작”을 같은 뜻으로 취급하지 않는다.

공식 근거:

- QTI 3.0 명세: <https://www.imsglobal.org/spec/qti/v3p0/>
- QTI 3 Beginner's Guide: <https://www.imsglobal.org/spec/qti/v3p0/guide>
- QTI 3 Best Practices and Implementation Guide: <https://www.imsglobal.org/spec/qti/v3p0/impl>
- QTI 3 예제 패키지: <https://github.com/1EdTech/qti-examples/tree/master/qtiv3-examples>
- Common Cartridge 활동 설명: <https://www.imsglobal.org/activity/common-cartridge>

## 2. 변경 전 상태

기존 온라인 교환은 표준 패키지가 아니었다.

- 문제 공유: 자체 `think-grow-package/v1`, `think-grow-problem-bundle/v1` JSON. 미리보기·해시·교사 검토 후 가져오기.
- 게임 공유: 자체 `manifest.json`이 들어간 정적 ZIP. 승인 카탈로그·서명·검토자 확인.
- CSV: 명부 가져오기와 평가/교육청용 내보내기.
- 외부 LMS 커넥터(LTI/SCORM/H5P/Common Cartridge)는 코드에서 확인되지 않았다.

## 3. 구현

### 3.1 파일

| 파일 | 변경 |
| --- | --- |
| `cloud/qti_export.py` | 신규. QTI 3.0 ZIP 생성기 |
| `cloud/learning_extensions.py` | `qti-export-info` 조회 액션, `export_qti3_package`, `qti_export_info`, 문제 소유권 헬퍼 |
| `cloud/learning_routes.py` | `GET /api/essay/qti-export?problem_id=...` 바이너리 ZIP 응답 |
| `cloud/site/cloud-learning-ui.js` | 교사 문제 공유 패널의 QTI 3.0 다운로드 버튼과 경고 표시 |
| `.dockerignore`, `scripts/firebase_deploy.py`, `tests/test_firebase_build_source.py` | Cloud Run 배포 소스 목록에 `cloud/qti_export.py` 추가 |
| `tests/test_qti_export.py` | 형식·구조·이스케이프·문항 유형별 단위 테스트 |
| `tests/test_qti_export_route.py` | ZIP 응답·권한 오류·비 GET 거부 라우트 테스트 |
| `tests/test_firebase_learning_extensions.py` | 교사 소유권·감사 기록·미검증 표시 서비스 테스트 |
| `cloud/site/online-scope.html` | 온라인 제공 범위와 미검증 한계 문구 |

### 3.2 API

- `GET /api/essay/qti-export-info?problem_id=...`
  - JSON 메타데이터만 반환한다. ZIP 바이트, 문항 본문, 정답 키는 반환하지 않는다.
  - `format`, `format_version`, `lms_import_verified: false`, `source_question_type`, `exported_question_type`, `filename`, `sha256`, `warnings`.
- `GET /api/essay/qti-export?problem_id=...`
  - `application/zip`과 `Content-Disposition: attachment`로 반환한다.
  - `Cache-Control: private, no-store`, `X-ThinkGrow-LMS-Import-Verified: false`.
  - 세션 쿠키를 확인하고 문제 작성자 교사만 허용한다. 다운로드 시 감사 로그 `problem_qti_export`를 남긴다.

### 3.3 패키지 구조

```text
imsmanifest.xml          # QTI Package 3.0.0, item/test resource와 dependency
assessment.xml           # qti-assessment-test, qti-test-part, qti-assessment-section
items/item-1.xml         # qti-assessment-item
export-report.json       # 형식·문항 유형·경고·lms_import_verified=false
```

- manifest는 `imsqti_item_xmlv3p0`와 `imsqti_test_xmlv3p0` resource를 선언하고 test가 item을 dependency로 참조한다.
- item은 `qti-response-declaration` → `qti-outcome-declaration` → `qti-item-body` → `qti-response-processing` 순서를 지킨다.
- 모든 XML은 ElementTree로 생성한다. 본문·보기·평가 기준의 `<`, `>`, `&`는 텍스트로 이스케이프되며 HTML/스크립트로 실행되지 않는다.
- ZIP 엔트리는 고정 시각과 0600 속성을 사용한다. 내보내기 시각은 report에만 기록한다.

## 4. 문항 유형별 매핑

| 플랫폼 유형 | QTI 3 표현 | 채점 |
| --- | --- | --- |
| `essay` | `qti-extended-text-interaction` | 자동 채점 없음. 교사가 직접 채점 |
| `true_false` | `qti-choice-interaction`의 참/거짓 두 선택지 | `map_response`, 정답에 `max_score` 매핑 |
| `multiple_choice` | `qti-choice-interaction` 단일 선택 | `map_response`, 정답 보기에 `max_score` 매핑 |
| `matching` | `qti-match-interaction` + 양쪽 `qti-simple-match-set` | `directedPair` 정답, 쌍당 `points_per_pair` 부분 점수 매핑 |
| `ordering` | `qti-order-interaction` | 전체 순서가 정확히 같을 때만 `max_score`, 아니면 0 |
| `short_answer` | `qti-text-entry-interaction` | 기준 정답·허용 답안을 문자열 매핑 |
| `fill_in_blank` | 빈칸별 `qti-text-entry-interaction` | 빈칸별 문자열 매핑 후 `qti-sum(qti-map-response...)` |

공통:

- 서술형·평가 기준·예시 답안·해설은 `qti-rubric-block view="scorer"`에 넣는다. 학생에게 보이는 영역이 아니다.
- 배열형·연결형은 화면 표시 순서를 미리 섞어, `shuffle`을 무시하는 도구에서도 정답 순서가 그대로 노출되지 않게 한다.
- 선택지·연결 항목의 원본 ID는 QTI 식별자(`OPT_1`, `L1`, `R1`, `ORD_1`, `BLANK_1`)로 바꾼다.
- 잘못된 설정(보기 부족, 정답 ID 불일치, 빈칸 없음 등)은 예외로 중단하지 않고 서술형으로 대체하며 경고에 기록한다.

## 5. 손실·제외 항목

다음은 패키지에 포함하지 않거나 LMS마다 해석이 달라질 수 있다. 내보내기 경고와 `export-report.json`에 명시한다.

- 첨부 파일, 이미지·음성·영상, 성취기준 연결, 학습 흐름·비계, 수업 템플릿 연결.
- 표시용 힌트. QTI 3 상호작용 내부에 안전하게 배치할 수 없는 경우가 있어 제외한다.
- 서식 있는 HTML. 본문은 줄바꿈과 문단만 유지하는 일반 텍스트로 취급한다.
- 문항별 보기 피드백, 오답별 피드백, 부분 점수 규칙 중 플랫폼 고유 규칙.
- 배열형의 부분 점수. 플랫폼은 전체 순서 일치만 정답으로 본다.
- 단답형·빈칸형의 공백·대소문자·유니코드 정규화. LMS의 문자열 비교 방식에 따라 결과가 달라질 수 있다.
- `qti-rubric-block`의 `view`를 무시하거나 학생에게 노출하는 LMS에서의 안전성. 가져온 뒤 공개 범위를 직접 확인해야 한다.
- 문항 묶음, 시험 전체, 시간 제한, 기회 횟수, 숙달도, 성적부 연동.
- 디지털 서명, 패키지 암호화, 저작권 관리(DRM). ZIP에는 정답이 포함되므로 교사가 파일을 안전하게 보관해야 한다.

## 6. 검증

실행한 검증:

- `tests/test_qti_export.py`: 7종 패키지 구조, manifest/test/item 네임스페이스, 정답·매핑, 배열형 정확 일치 채점, 빈칸별 선언·합산, 스크립트 이스케이프, 잘못된 설정 대체, rubric block `view=scorer`, 힌트 손실 경고.
- `tests/test_qti_export_route.py`: ZIP·첨부 헤더·미검증 헤더, 비 GET 거부, 권한 오류, 미인증 오류.
- `tests/test_firebase_learning_extensions.py`: 교사 소유권, 다른 교사 403, 없는 문제 404, ZIP 생성, 감사 로그, `lms_import_verified=false`.
- 기존 `test_question_package_sharing.py` 13개, `test_firebase_learning_extensions.py` 58개, `test_firebase_build_source.py` 4개 통과.
- `node --check cloud/site/cloud-learning-ui.js`, `python -m py_compile` 통과.

검증하지 않은 것:

- 실제 LMS에 ZIP을 가져오기, 문항 표시, 채점, 성적부 반영.
- QTI 3 XSD 전체 검증. 공식 XSD가 18MB라 이번 도구 환경에서 직접 내려받아 스키마 검증하지 않았다. XML well-formedness와 네임스페이스 구조만 확인했다.
- 실제 학교 네트워크·기기·브라우저에서의 다운로드와 한글 표시.
- LTI/SCORM/H5P/Common Cartridge 호환성.

## 7. 실제 LMS 검증 절차(후속)

실제 도입 전에 대상 LMS와 버전, 테스트 학급·샌드박스를 사람이 확인한 뒤 다음을 수행한다.

1. 합성 문항 7종을 각각 내보내고 대상 LMS의 가져오기 화면에서 ZIP을 선택한다.
2. 문항 유형, 한글 본문, 선택지 순서, 정답, 배점, 부분 점수, 빈칸 위치를 확인한다.
3. 학생 미리보기에서 정답·해설·rubric block이 노출되지 않는지 확인한다.
4. 제출·채점 후 성적이 의도한 점수로 계산되는지 확인한다.
5. 실패 항목은 `export-report.json` 경고와 함께 기록하고, 지원 범위를 좁히거나 해당 유형을 제외한다.
6. 검증 결과가 나오기 전에는 `lms_import_verified`를 true로 바꾸지 않는다.

## 8. 남은 결정

- 대상 LMS가 정해지면 QTI 3 지원 여부와 버전을 확인하고, 필요하면 Common Cartridge 1.3 + QTI 1.2.1 또는 LMS 전용 형식을 추가 비교한다.
- 여러 문항·시험 단위 내보내기가 필요하면 패키지당 1문항 구조를 확장해야 한다.
- 성적 전달이 필요하면 QTI 내보내기와 별도로 LTI Advantage(AGS) 또는 LMS API 범위를 검토해야 한다.
- 첨부·성취기준·비계를 보존하려면 QTI 메타데이터와 파일 자원 설계를 추가해야 한다.
