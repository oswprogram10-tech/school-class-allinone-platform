# B16 범용 게임·인터랙티브 자료 시각 제작기 구현 기록 (2026-10-28)

## 1. 목적과 경계

B16은 교사가 프로그래밍 지식 없이도 시각적으로 분기형 인터랙티브 탐구 활동(방탈출·미션 카드·시나리오 탐구)을 제작하고 학급에 배정하여 수업에 활용할 수 있도록 지원하는 기능이다(E08, E12).

- **기존 문항 연계 경량형 분기 카드 제작기 (Visual Branching Card/Quest Editor)**:
  - 복잡한 3D나 무거운 외부 엔진 대신, 웹 표준 기반의 가벼운 인터랙티브 카드 덱 및 분기 흐름 저작 모델을 제공한다.
  - 카드는 상황 설명 본문, 선택지 목록, 정답/오답 분기 링크, 힌트 카드 링크, 피드백 문구로 구성된다.
- **다양한 기기 지원 및 접근성 (Cross-Device & Accessibility)**:
  - 교사용 PC는 물론 학생용 저사양 태블릿, 크롬북, 노트북 환경에서 안정적으로 동작한다.
  - 터치 조작(최소 터치 영역 확보)과 키보드 조작(Tab, Enter, 숫자 키 내비게이션)을 모두 지원한다.
- **스냅샷 격리 배정 (Snapshot Isolation on Assignment)**:
  - 학급에 퀘스트를 배정할 때(`interactive-material-assign`) 당시의 자료 상태를 불변 스냅샷(`interactiveMaterialRuns`)으로 저장한다.
  - 이후 교사가 원본 자료를 수정하거나 편집하더라도 이미 진행 중인 학생들의 풀이 및 분기 흐름이 깨지지 않는다.
- **교사 자료실 무료 사본 복제 (Free Sharing & Cloning)**:
  - 교사는 본인이 제작한 퀘스트를 교사 자료실에 무료로 공개 공유할 수 있다.
  - 다른 교사는 공유된 자료를 검색하고 **1클릭 사본 복제(Clone)**하여 본인의 교실 상황과 학생 수준에 맞게 자유롭게 수정·활용할 수 있다.
  - **유료 자료 판매, 결제, 수수료 정산, 외부 상업용 마켓플레이스는 일체 배제**한다.
- **학생 프라이버시 및 정답 은닉**:
  - 학생 화면에는 선택지의 정답 여부(`is_correct`)나 분기 대상 카드(`next_node_id`)가 사전에 노출되지 않으며, 서버의 스텝 실행 검증을 거친 뒤 다음 카드로 안전하게 이동한다.
  - 학생은 본인의 진행 상태만 열람할 수 있으며 다른 학생의 풀이 데이터는 접근할 수 없다.

---

## 2. 사용자가 확정한 범위

| 항목 | 확정 결정 |
|---|---|
| **저작기 구조** | **기존 문항 연계 경량형 분기 제작기**: 가벼운 인터랙티브 카드 덱과 분기 흐름을 시각적으로 연결하여 저사양 학생 기기에서도 끊김 없이 동작하는 경량 제작 방식 채택 |
| **제작 템플릿** | **분기형 탐구·방탈출 퀘스트**: 정답 시 다음 미션 카드로 전진하고, 오답 시 힌트/보충 카드로 우회 안내하는 방탈출·탐구 퀘스트 템플릿 제공 및 키보드·터치 접근성 보장 |
| **배정 및 공유** | **학급 과제 직접 배정 + 교사 자료실 무료 사본 복제(Clone)**: 학급 과제로 배정 시 스냅샷으로 학생 풀이를 안전하게 보호하며, 교사 자료실에서 무료 복제하여 자유롭게 수정 가능 (유료 결제/판매 완전 배제) |

---

## 3. 비교 참고 (구현 전 조사)

| 참고 프로젝트/서비스 | 확인 내용 | 생각쑥쑥 적용 / 배제 |
|---|---|---|
| [Twine (harlowe / sugarcube)](https://twinery.org/) | 비선형 분기 스토리텔링 오픈소스. 노드 간 텍스트 링크 기반 분기. | 경량 카드 기반 분기 그래프 및 힌트 우회 패턴 적용. 복잡한 매크로 문법 배제. |
| [H5P Branching Scenario](https://h5p.org/branching-scenario) | 상황 제시 후 학생 선택에 따라 다른 비디오/퀴즈로 분기하는 구조. | 상황 설명 본문 + 선택지별 분기 및 개별 피드백 패턴 적용. 외부 H5P 라이브러리 의존 없이 자체 경량 구현. |
| Genially & 방탈출 템플릿 | 교실 수업용 퀴즈 방탈출. 오답 시 힌트 제시 후 재도전 유도. | 정답 시 미션 완료 전진, 오답 시 힌트 카드 우회 라우팅 패턴 적용. |

---

## 4. 데이터 모델

| 컬렉션 | 문서 ID | 내용 |
|---|---|---|
| `interactiveMaterials` | `{material_id}` | 교사 제작 인터랙티브 자료 원본. 교사 ID, 제목, 교과, 학년군, 설명, 시작 카드 ID, 카드 목록(`nodes`), 공유 여부(`is_shared`), 공유 일시, revision |
| `interactiveMaterialRuns` | `{class_id}__{material_id}` | 학급 배정 실행 스냅샷. 학급 ID, 자료 ID, 교사 ID, 배정 당시 자료 전체 스냅샷(`snapshot`), 상태(`active`/`closed`) |
| `interactiveStudentProgress` | `{class_id}__{material_id}__{student_id}` | 학생별 퀘스트 진행 상태. 학급 ID, 자료 ID, 학생 ID, 현재 카드 ID, 방문 카드 목록, 시도 횟수, 상태(`in_progress`/`completed`), 완료 일시 |

### 불변식 (Invariants)
1. **그래프 무결성 불변식**: `start_node_id`는 반드시 카드 목록에 존재해야 하며(`INVALID_START_NODE`), 각 선택지의 `next_node_id`와 카드의 `hint_node_id`는 유효한 카드 ID를 가리켜야 한다(`INVALID_NODE_LINK`).
2. **스냅샷 불변식**: 배정된 `interactiveMaterialRuns`의 `snapshot`은 원본 `interactiveMaterials` 문서가 추후 수정되거나 삭제되더라도 영향을 받지 않는다.
3. **낙관적 락(Concurrency) 불변식**: 자료 수정 시 `expected_revision`이 저장된 버전과 다르면 `409 INTERACTIVE_REVISION_CONFLICT`를 반환하여 덮어쓰기를 방지한다.
4. **무료 공유 불변식**: 공유되지 않은 자료는 타 교사가 복제할 수 없으며(`403 CLONE_NOT_ALLOWED`), 복제 시 원본 소유권이 이전되지 않고 새로운 독립 문서(revision 0)로 생성된다.
5. **정답 은닉 불변식**: 학생 조회 API(`interactive-material-play`) 응답에는 선택지의 `is_correct`와 `next_node_id`가 제외되어 제공된다.

---

## 5. API와 권한

| 액션 | HTTP | 역할/권한 | 설명 |
|---|---|---|---|
| `interactive-materials` | GET | 교사 (`read`) | 본인이 작성한 인터랙티브 퀘스트 목록 조회 |
| `interactive-material-detail` | GET | 교사 (`read`) | 인터랙티브 퀘스트 원본 상세 및 카드 분기 그래프 조회 |
| `interactive-materials-shared` | GET | 교사 (`read`) | 교사 자료실에 무료 공유된 퀘스트 목록 검색·조회 |
| `interactive-material-play` | GET | 교사 / 학생 (소속 학급) | 배정된 퀘스트 진행 상태 조회 (교사: 학급 전체 진행표, 학생: 현재 카드 및 방문 기록) |
| `interactive-material-save` | POST | 교사 (`assign`) | 인터랙티브 퀘스트 생성 또는 수정 (낙관적 락 적용) |
| `interactive-material-clone` | POST | 교사 (`assign`) | 공유된 퀘스트를 내 자료실로 1클릭 사본 복제 (무료) |
| `interactive-material-share` | POST | 교사 (`publish`) | 본인 자료의 교사 자료실 공개 공유/취소 설정 |
| `interactive-material-assign` | POST | 교사 (`assign`) | 학급에 퀘스트 배정 및 불변 스냅샷 생성 |
| `interactive-material-step` | POST | 학생 (소속 학급) | 학생의 선택지 풀이 제출, 정답/힌트 분기 판정 및 진행 갱신 |

---

## 6. 검증 결과

`tests/test_interactive_materials.py`를 작성하여 10개 검증 시나리오를 실행하였다:

```powershell
$env:PYTHONPATH='.'; python -B tests/test_interactive_materials.py
..........
----------------------------------------------------------------------
Ran 10 tests in 0.007s

OK
```

- **저작 및 무결성 검증**: 시작 카드 누락(`INVALID_START_NODE`), 끊어진 카드 연결(`INVALID_NODE_LINK`), 빈 카드 목록 검증 통과.
- **동시성 제어 검증**: 개정 번호 불일치 시 `409 INTERACTIVE_REVISION_CONFLICT` 방어 통과.
- **무료 공유 및 복제 검증**: 비공개 자료 복제 차단(`CLONE_NOT_ALLOWED`), 공유 후 사본 복제 시 새 ID와 독립 revision 0 생성 확인.
- **스냅샷 격리 검증**: 배정 후 원본 수정 시에도 진행 중인 퀘스트 스냅샷 유지 확인.
- **학생 분기 및 정답 은닉 검증**: 오답 시 힌트 카드 우회, 정답 시 최종 미션 전진, 학생 응답에 정답 플래그 미노출, 종료 카드 도달 시 `completed` 상태 확인.
- **학생 프라이버시 검증**: 비소속 학생 접근 차단, 학생의 교사 저작 권한 차단 확인.
- **디스패처 통합 검증**: `LearningExtensionsService`의 4개 조회 액션 및 5개 저장 액션 연동 확인.

### 통합 회귀 테스트 결과
- `tests/test_adaptive_diagnostics.py` (B14): 14/14 통과
- `tests/test_ai_tutoring.py` (B15): 13/13 통과
- `tests/test_interactive_materials.py` (B16): 10/10 통과
- `tests/test_firebase_learning_extensions.py`: 58/58 통과
- `tests/test_firebase_backup_modules.py`: 24/24 통과

---

## 7. 미완료 사항 및 운영상 제한

1. **외부 유료 마켓플레이스 및 상업용 결제 미지원**: 교사 간 공유는 전액 무료 사본 복제(Clone)로만 동작하며, 결제·정산·유료 라이선스는 지원하지 않는다.
2. **외부 LMS 연동 배제**: LTI 연동 없이 생각쑥쑥 내부 학급 배정(`interactiveMaterialRuns`) 흐름으로만 동작한다.
3. **카드 수 제한**: 1개 자료당 최대 30개 카드, 카드당 최대 6개 선택지로 제한하여 저사양 학생 기기에서의 렌더링 부하를 방지한다.
