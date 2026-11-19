# SHOW — 학급 전시 확장: 미디어 첨부 · 교사 직접 작성 · 보관함 (2026-11-19)

온라인 전용(Firebase + Cloud Run) 학급 작품 전시실을 넓힌다. 방식 A(Opus 카드·검수, 소넷 구현).
브랜치 `task/SHOW-sonnet`(origin/main 8202a2a6에서 갈라짐), 작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-SHOW-sonnet`.

## 사용자 결정 (2026-11-19)
- 크기: **영상만 파일당 50MB**(조각 업로드). 그림·소리·문서는 **파일당 5MB**.
- 문서: **PDF·HWP·HWPX·PPTX** 모두 받는다. 앱 안 뷰어를 둔다. PDF는 이미 있는 pdf.js, HWP/HWPX는 rhwp(MIT, 0.8.7, 사용자 승인으로 받아서 넣음), PPTX는 서버의 `cloud/inquiry_pptx.py` 슬라이드 추출을 쓴다.
- 학생 미디어 답안: **복사하지 않고 원본(answerMedia)을 참조**한다. 보존 기간 정책으로 답안이 지워지면 전시에서도 "원본 답안 자료가 삭제되었습니다"로 보인다.
- 교사 직접 작성 작품의 작성자: **"선생님"**(교사·학생 화면 모두).

## 하지 않을 것
다른 반·학년·학교 공동 전시, 좋아요·순위, 공개 링크, 보호자 노출, 기존 작품 '수정' 화면(이번 범위 밖), 게임 파일·운영 데이터, 배포·푸시.

## 공유 파일 규칙 (다른 세션이 `task/X-int`에서 동시에 작업)
`essay.js`, `essay.css`, `classroom_data.py`, `backup_scope.py`, `firebase_prepare.py`는 **목록에 줄을 더하는 정도로만** 고친다. 기존 줄을 다시 쓰거나 순서를 바꾸지 않는다. `essay.js`·`essay.css`·`classroom_data.py`는 이번에 고칠 일이 없어야 한다.

---

## 1. 데이터 모양

### 1-1. `classShowcaseItems` 문서에 더하는 필드
| 필드 | 값 |
|---|---|
| `author_kind` | `"student"`(기존 문서에 필드가 없으면 student로 본다) 또는 `"teacher"` |
| `student_id` | 교사 작성이면 `None` |
| `student_name` | 교사 작성이면 `""` |
| `media` | 첨부 목록, 최대 **6개**. 항목: `{"id", "source": "upload"|"answer", "kind": "image"|"audio"|"video"|"document", "file_name", "mime_type", "byte_size", "alt_text"}` |
| `archived_from` | 보관할 때 직전 상태(`draft`/`published`/`hidden`) |
| `archived_at` | 보관 시각 |

기존 `media_urls`(클라이언트가 보낸 임의 값을 그대로 저장하던 필드)는 **더 이상 받지도 내보내지도 않는다**. 저장 payload의 `media_urls`는 무시하고, 응답에서도 뺀다(기존 문서에 남아 있어도 노출 금지).

### 1-2. 새 컬렉션 `classShowcaseMedia` (교사가 올린 파일)
문서 ID = 32자 hex `media_id`. 저장 경로는 항상 `showcase-media/{media_id}`(다른 경로 금지).
```
{id, class_id, uploaded_by (teacher app id), showcase_id (None이면 아직 작품에 안 붙음),
 kind, file_name, mime_type, extension, byte_size, sha256, storage_path, storage_generation(가능하면),
 status: "pending" | "active" | "deleted", created_at, updated_at}
```
- 업로드 완료 직후 `pending`, 작품 저장에서 붙으면 `active` + `showcase_id` 기록.
- 작품에서 빠지거나 24시간 넘게 `pending`이면 정리 대상: 바이트 삭제 + `status: "deleted"`(문서는 남김, inquiryFiles와 같은 방식).

### 1-3. 새 컬렉션 `classShowcaseUploadSessions` (조각 업로드 세션, 운영용)
`{session_id, class_id, teacher_id, kind, file_name, extension, mime_type(선언값), expected_size, expected_sha256, chunk_size, total_chunks, received_chunks, status: uploading|completed|aborted, created_at}`
조각은 `showcase-media/quarantine/{session_id}/chunk_{i:05d}`에 둔다. 세션 TTL 1시간.

### 1-4. 종류·형식·크기
| kind | 확장자 / MIME | 파일당 | 검사 |
|---|---|---|---|
| image | png, jpg/jpeg, webp | 5MB | `evaluation_media.validate_media_content(content, name, mime, "image")` |
| audio | mp3, m4a, wav, ogg, webm | 5MB | `validate_media_content(..., "audio")` |
| video | mp4, webm | **50MB** | `class_materials.verify_file_signature(content, ext, "video")` |
| document | pdf, hwp, hwpx, pptx | 5MB | `verify_file_signature(content, ext, subtype)` (subtype: pdf→"pdf", hwp/hwpx→"hwp", pptx→"ppt") — 매크로·실행파일 검사 포함 |

- SVG·기타 확장자는 거부. 확장자와 선언 MIME, 실제 시그니처가 모두 맞아야 한다.
- MIME은 서버가 확장자로 정한다(클라이언트 선언값을 그대로 쓰지 않음): png→image/png, jpg/jpeg→image/jpeg, webp→image/webp, mp3→audio/mpeg, m4a→audio/mp4, wav→audio/wav, ogg→audio/ogg, webm(audio)→audio/webm, mp4→video/mp4, webm(video)→video/webm, pdf→application/pdf, hwp→application/x-hwp, hwpx→application/vnd.hancom.hwpx, pptx→application/vnd.openxmlformats-officedocument.presentationml.presentation.
- 용량 한도: 학급당 활성 첨부 합계 **200MB**, 그 학급 **담임(class owner)의 모든 학급 합계 300MB**. 학급 백업 한 번의 한도(512MB, `MAX_RUN_MEDIA_BYTES`)를 넘지 않게 하려는 것이다. 공동 담임이 올려도 owner 합계에 들어간다. 초과하면 413 `SHOWCASE_MEDIA_QUOTA`.
- 상수는 `cloud/class_showcase.py` 맨 위에 모은다.

### 1-5. 답안 미디어 참조 규칙 (source: "answer")
- 작품이 `source_version_id`(학생 작품)일 때만 쓸 수 있다. 교사 작성 작품에는 불가.
- 허용 `answerMedia.media_type`: `drawing`, `ocr_photo`, `image` → kind image / `voice_answer`, `audio` → kind audio. **`voice_feedback`은 절대 불가**(교사 비공개 피드백).
- 유효 조건: `answerMedia` 문서가 있고 `student_id == 작품 student_id`, `assignment_id == 작품 assignment_id`, 그리고 (`answerVersionMedia/{source_version_id}__{media_id}` 문서가 있거나 `answerMedia.answer_version_id == source_version_id`).
- 저장 때와 **내려줄 때마다** 다시 검사한다. 답안 미디어가 지워졌으면 404 `SHOWCASE_MEDIA_GONE`("원본 답안 자료가 삭제되었습니다.").
- 바이트 경로는 `media/{media_id}`(기존). 복사하지 않는다.

---

## 2. 서버 (`cloud/class_showcase.py` 중심)

### 2-1. 생성자와 저장소
`ClassShowcaseService(identity_service, bucket_provider=None)`. `bucket_provider()`가 None이면 `self.blobs` dict(메모리)를 쓴다(ClassMaterialsService의 `_write_bytes/_read_bytes/_delete_bytes`와 같은 모양). `learning_extensions.py`에서는 `ClassShowcaseService(identity, bucket_provider=lambda: getattr(self.materials, "bucket", None))`로 바꾼다(한 줄).
답안 미디어 바이트도 같은 bucket(`media/{id}`)에서, 테스트에서는 같은 메모리 dict에서 읽는다.

### 2-2. 권한 공통
- `_item_visible_author(class_id, doc)`: `author_kind == "teacher"`이면 True, 아니면 기존 `_active_member(class_id, student_id)`. 지금 `_active_member`/`_require_work_student`를 쓰는 곳(목록·상세·상태 변경·댓글) 모두 이 함수로 바꾼다. 교사 작성 작품이 학생 소속 검사로 숨거나 403이 나면 안 된다.
- 학생 접근: 같은 반 구성원 + `status == "published"` + 작성자 조건. `archived`·`hidden`·`draft`는 학생에게 404.
- 교사 접근: 그 반 `read`(조회), `assign`(쓰기). 기존과 같다.

### 2-3. 목록 `list_showcase_items(actor, class_id, view="active")`
- 교사: `view="active"`(기본)는 지금처럼 archived 제외. `view="archived"`는 **archived만**. 다른 값은 400.
- 학생: view 무시, published만.
- 각 항목에 `author_kind`, `author_label`(학생 이름 또는 "선생님"), `media_count`, `cover`(첫 image 첨부의 `{id, kind}` 또는 None), `archived_at`(교사 보관함만)을 더한다. 교사 항목에는 `published_at`도 그대로.
- READ 액션 `showcase-items`는 `q("view")`를 넘긴다(라우트 한 줄).

### 2-4. 상세 `get_showcase_item`
`media` 배열을 `{id, source, kind, file_name, mime_type, byte_size, alt_text}`로 내보낸다(경로·sha는 내보내지 않음). `author_kind`, `author_label` 추가. 교사는 archived도 열 수 있다(댓글 검토용). `media_urls`는 뺀다.

### 2-5. 미리보기 `preview_portfolio_work`
응답에 `media: [{id, kind, file_name, mime_type, byte_size}]`(1-5 조건을 통과한 답안 미디어)를 더한다. `source_digest` 계산에 정렬한 media id 목록을 넣는다: `json.dumps([version_id, title, content, sorted_media_ids])`.
본문(`version.body`)이 비어 있어도 허용 미디어가 1개 이상이면 통과(content_text = ""). 둘 다 없으면 400 "전시할 글이나 미디어가 없는 답안입니다." 기존 `_text(..., required)` 호출을 이 규칙에 맞게 바꾼다.

### 2-6. 저장 `save_showcase_item` (생성만 바꾼다. 수정 경로는 media·author 변경 금지 유지)
payload:
```
class_id, status, teacher_note,
author_kind: "student"(기본) | "teacher",
# student: student_id, source_version_id, source_digest  (기존. 직접 title/content 경로도 기존대로 둔다)
# teacher: title(필수, 120자), content_text(선택, 50000자; 첨부가 없으면 필수)
answer_media_ids: [..]   # student + source 일 때만, preview가 돌려준 것 중 고른 것
upload_media_ids: [..]   # 교사가 올린 pending 첨부 (두 종류 모두 가능)
```
- 합계 6개 초과 → 400. id 중복 → 400.
- `upload_media_ids`: 문서가 있고 `class_id` 같고 `status == "pending"`, `showcase_id` 없음이어야 한다. 저장 후 `active` + `showcase_id`로 갱신.
- `answer_media_ids`: 1-5 검사.
- `media` 배열 순서는 answer 먼저, upload 다음(요청 순서 유지).
- 교사 작성: `student_id=None`, `student_name=""`, `author_kind="teacher"`, `assignment_id=None`, `source_version_id=None`. `_require_work_student` 호출 금지.
- 기존 수정 경로(`showcase_id` 있음)에서 `author_kind`가 바뀌거나 학생이 바뀌면 403(기존 규칙 유지). 교사 작성 작품 수정은 title·content·note·status만.

### 2-7. 상태 변경 `update_showcase_status` — 보관·복원
- `status == "archived"`: 직전 상태를 `archived_from`, 시각을 `archived_at`에 기록.
- archived에서 나가는 요청은 `restore`뿐이다: payload `{"status": "restore"}` → 직전 상태가 `published`였으면 **`hidden`**, 아니면 `archived_from`(없으면 `draft`)으로 돌린다. 학생에게 갑자기 다시 보이지 않게 하려는 것이다.
- archived 상태에서 `restore`가 아닌 변경 → 409 `SHOWCASE_ARCHIVED`. archived가 아닌데 `restore` → 409.
- `published`로 바꿀 때 작성자 검사는 2-2 함수로.
- 응답에 실제 결과 `status` 반환.
- 감사 기록(`_audit`)은 기존처럼 남긴다.

### 2-8. 댓글
`submit_comment`의 `_require_work_student` → 2-2 함수. archived 작품에는 학생·교사 모두 댓글 불가(409). 나머지 기존 규칙 유지.

### 2-9. 업로드 (WRITE 액션 3개 + 1개)
| 액션 | payload | 동작 |
|---|---|---|
| `showcase-media-upload-start` | `class_id, file_name, size, sha256` | 교사 `assign`. 확장자로 kind·MIME·한도 결정, 크기·쿼터 검사, 파일 이름 검사(`/\\\r\n\0` 금지, `.`으로 시작 금지, 150자). 같은 교사의 24시간 넘은 pending 첨부와 만료 세션을 최대 20개 정리. 응답 `{session_id, chunk_size: 2MB, total_chunks}` |
| `showcase-media-upload-chunk` | `session_id, chunk_index, data_b64, chunk_sha256(선택)` | 세션 소유 교사만. 조각 ≤ 2MB(디코드 후), 인덱스 범위, 해시 검사 후 quarantine에 저장 |
| `showcase-media-upload-complete` | `session_id` | 모든 조각 → 합치기 → 크기·sha256 일치 → 1-4 검사 → `showcase-media/{media_id}` 저장 → `classShowcaseMedia` pending 문서 → quarantine 삭제. 응답 `{media_id, kind, file_name, mime_type, byte_size}` |
| `showcase-media-discard` | `class_id, media_id` | pending(작품에 안 붙은) 첨부를 지운다(창 닫기·빼기). active면 409 |

- 라우트 payload 상한(`cloud/learning_routes.py`): `showcase-media-upload-chunk`만 **3MB**(2MB base64 ≈ 2.7MB). 나머지 showcase 액션은 기본 512KB 그대로.
- 5MB 이하 파일도 같은 흐름(조각 1~3개)으로 올린다. 경로를 하나로 둔다.

### 2-10. 내려주기 (바이너리 GET) `/api/essay/showcase-media`
`cloud/learning_routes.py`에 `qti-export`처럼 별도 분기로 둔다(READ_ACTIONS 목록에 넣지 않는다).
query: `class_id, showcase_id, media_id`. 서비스 함수 `read_showcase_media(actor, class_id, showcase_id, media_id, range_header)`:
1. 2-2 권한(학생은 published·같은 반·작성자 조건). 작품 `media` 목록에 그 id가 없으면 404.
2. upload: `classShowcaseMedia` 문서 `class_id`·`showcase_id`·`status=="active"`·`storage_path == "showcase-media/"+id` 확인. answer: 1-5 재검사.
3. 무결성: 5MB 이하는 전체를 읽어 크기·sha256 확인 후 반환. 5MB 넘는 영상은 **Range 응답**: `class_materials._verified_storage_range`와 같은 방식(세대 고정, 세대마다 한 번 sha 검증 후 캐시, 조각 상한 **1MB**). Range 헤더가 없으면 `bytes=0-`로 보고 206을 준다. 메모리 dict 모드(테스트)에서는 bytes에서 잘라 같은 응답 모양을 준다.
4. 응답 헤더: `Content-Type`(저장 MIME), `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, `Cache-Control: private, no-store`, `Accept-Ranges: bytes`, 206이면 `Content-Range`. `Content-Disposition`: image·audio·video는 `inline`, document는 `attachment`(파일 이름 `filename*=UTF-8''…`).
5. 오류는 `handler.identity_error`.

### 2-11. PPTX 슬라이드 (READ 액션) `showcase-media-slides`
query `class_id, showcase_id, media_id`. 2-10과 같은 권한·무결성 검사 후 kind document·확장자 pptx일 때만 `inquiry_pptx.extract_pptx_slides(bytes)`. 응답 `{slides: [...]}`: 슬라이드 최대 60장, 이미지 `mime`이 png/jpeg/gif/webp가 아니면 빼고, data_url 합계 12MB를 넘으면 그 뒤 이미지는 빼고 `images_truncated: true`. 추출 실패는 422 `SHOWCASE_SLIDES_UNAVAILABLE`.

### 2-12. 목록 등록 (줄 추가만)
- `learning_extensions.py`: READ_ACTIONS에 `showcase-media-slides`, WRITE_ACTIONS에 `showcase-media-upload-start`, `showcase-media-upload-chunk`, `showcase-media-upload-complete`, `showcase-media-discard`. `read()`/`write()` 분기 추가. COLLECTIONS에 `classShowcaseMedia`, `classShowcaseUploadSessions`.
- `backup_scope.py` (줄 추가만):
  - `CollectionRule("classShowcaseMedia", ((WHERE_CLASS, "class_id"),), privacy="student_work", storage=True, note="teacher-uploaded showcase attachments; copies showcase-media/{id} bytes for active rows only")`
  - `CollectionRule("classShowcaseUploadSessions", (), note="operational chunked-upload sessions; quarantine chunks are never backed up or restored")` (EXCLUDED 쪽 규칙 모양을 그 파일에서 확인해 맞춘다)
  - `KNOWN_COLLECTIONS`에 두 이름 추가, `STORAGE_PREFIXES`에 `"classShowcaseMedia": "showcase-media/"` 추가.

### 2-13. 백업 서비스 (`cloud/backup_service.py`, `cloud/backup_manifest.py`)
inquiryFiles가 들어간 모든 자리를 grep해서 classShowcaseMedia를 같은 방식으로 더한다.
- 계획: `self._where_in("classShowcaseMedia", "class_id", owned_classes)` → 전체 id(문서), `status == "active"`인 id만 media_tasks에 `{"collection": "classShowcaseMedia", ...}`. MAX_IDS_PER_SET 검사 목록에도 넣는다.
- `_read_referenced_media`의 허용 family 집합, 복원·검증의 `{"attachments", "answerMedia", "inquiryFiles"}` 집합(약 1990·2055·2220행)에 추가.
- **크기 한도**: classShowcaseMedia는 객체당 50MB까지 허용해야 한다. `backup_manifest.py`의 media 한도 계산(약 329행)과 `backup_service._read_referenced_media`의 `limit`에서 classShowcaseMedia를 `MAX_MODULE_PACKAGE_BYTES`(50MB) 쪽에 넣는다. 다른 family의 한도는 바꾸지 않는다.
- 행 문서 `byte_size`·`sha256`·`storage_path`로 기존 크기·해시·경로 검증이 그대로 동작해야 한다.

---

## 3. 화면 (`cloud/site/cloud-class-showcase-ui.js` 중심)

기존 helper(`el`, `add`, `card`, `button`, `option`, `api`, `showError`, `notice`, `appConfirm`)만 쓴다. 스타일은 이 파일의 `<style>` 안에 더한다(essay.css 금지). 학생·교사 화면 모두 **390px 폭에서 가로 넘침 0**.

### 3-1. 공통 모달
기존 세 모달의 inline style을 `.showcase-modal`(overlay)·`.showcase-modal-box`(box: `width:100%; max-width:…; max-height:90vh; overflow-y:auto; box-sizing:border-box`)로 바꾼다. 390px에서 box padding 16px. 만들기 모달도 지금은 max-height가 없으니 반드시 넣는다. Esc·바깥 클릭 닫기는 넣지 않는다(입력 유실 방지). 모달이 닫힐 때 만든 blob URL은 모두 `URL.revokeObjectURL`.

### 3-2. 미디어 표시 `renderMediaGallery(container, ctx, media)`
- `ctx = {classId, showcaseId}`. URL: `/api/essay/showcase-media?class_id=…&showcase_id=…&media_id=…`.
- image: `<img loading="lazy" alt=alt_text||file_name>` 직접 src. 클릭하면 같은 모달 안에서 크게(새 창 금지).
- audio: `<audio controls preload="none">`. video: `<video controls preload="metadata" playsinline>` (`max-width:100%`).
- document:
  - pdf·hwp·hwpx: "보기" 버튼 → `<iframe class="showcase-doc-frame" src="/showcase-doc-viewer.html?class_id=…&showcase_id=…&media_id=…" title="문서 보기">`(높이 70vh, 폭 100%). "내려받기" 링크도 같이(`href`=media URL, `download`).
  - pptx: "보기" → `api('showcase-media-slides?…')` → 슬라이드마다 제목·문단(`textContent`만)·이미지(`img src=data_url`, mime 화이트리스트 재확인). 이전/다음 버튼 + "n / 전체". 내려받기 링크.
- 답안 미디어가 지워진 경우(404)에는 그 자리만 "원본 답안 자료가 삭제되었습니다."(img onerror / fetch 실패).
- 카드 목록의 `cover`가 있으면 카드 위에 4:3 썸네일(`object-fit:cover`), `media_count > 0`이면 "첨부 n개" 표시. 이 썸네일도 같은 media URL을 쓴다.

### 3-3. 문서 뷰어 페이지 (새 파일)
`cloud/site/showcase-doc-viewer.html`, `showcase-doc-viewer.mjs`, `showcase-doc-viewer.css`. `inquiry-pdf-viewer.*`를 본떠 만든다(그 파일들은 고치지 않는다).
- HTML의 CSP meta는 inquiry-pdf-viewer.html과 같게 하되 `img-src 'self' data: blob:`.
- mjs: query 검사(세 id 모두 `^[A-Za-z0-9_-]{1,200}$`) → `fetch('/api/essay/showcase-media?…', {credentials:'same-origin', cache:'no-store', redirect:'error'})` → 스트림으로 읽으며 **5MB 상한** → content-type으로 분기:
  - `application/pdf`: inquiry 뷰어와 같은 pdf.js 설정(`isEvalSupported:false`, `enableXfa:false`, 같은 cMap·font·wasm 경로).
  - `application/x-hwp` / `application/vnd.hancom.hwpx`: `import('./vendor/rhwp/rhwp.js')`(동적 import, 한글 문서일 때만 받음) → `globalThis.measureTextWidth`를 README대로 canvas로 등록 → `await init({module_or_path: '/vendor/rhwp/rhwp_bg.wasm'})` → `new HwpDocument(bytes)` → `renderPageSvg(i)` 결과를 **`new Blob([svg], {type:'image/svg+xml'})` → `<img src=blobURL>`로만 표시**(innerHTML 금지: 문서에서 만든 SVG 안의 스크립트가 실행되지 않게). 페이지 이동 버튼·"n / 전체 쪽". pagehide에서 `doc.free()`·blob URL 해제.
  - 그 밖: "이 형식은 미리 볼 수 없습니다. 내려받아 확인해 주세요."
- 실패 문구는 inquiry 뷰어처럼 한 줄로.

### 3-4. rhwp 벤더 파일 (Opus가 이미 넣어 둠 — 고치지 말 것)
`cloud/site/vendor/rhwp/`: `rhwp.js`, `rhwp_bg.wasm`, `LICENSE.txt`, `PROVENANCE.json`. 빌드 연결(줄 추가만):
- `scripts/firebase_prepare.py`: pdfjs LICENSE를 넣는 블록 바로 아래에 같은 모양으로 `vendor/rhwp` LICENSE*.txt를 넣는 블록. (`.js`·`.wasm`은 `web_files`가 이미 실어 나르는지 확인하고, 안 실리면 원인을 보고만 한다.)
- `scripts/prepare_online_release.py`: `CONFIG_FILES`에 `"cloud/site/vendor/rhwp/PROVENANCE.json"`, `hosting_inputs`에 rhwp LICENSE 줄.
- `scripts/firebase_prepare.py`의 모듈 목록(145행 근처)은 전시 UI 하나뿐이므로 그대로. 뷰어 html/mjs/css는 cloud/site 파일이라 web_files로 실린다(빌드 시험으로 확인).

### 3-5. 교사 화면
- 상단에 보기 전환 두 개: **"전시 중"**(기본) / **"보관함"**. `role="tablist"` 버튼 두 개, 선택 상태 `aria-selected`.
- 전시 중 카드 버튼: "상세 및 댓글 검토", 공개/숨김(기존), **"보관"**(`appConfirm('이 작품을 보관함으로 옮길까요? 학생에게는 보이지 않습니다.')`).
- 보관함 카드: 상태 배지 "보관됨", 보관일, 버튼 "상세 보기", **"복원"** (복원 후 결과 상태를 알림: "숨김 상태로 복원했습니다" / "초안으로 복원했습니다"). 공개 버튼 없음.
- 배지: 기존 published/draft/hidden + archived(`showcase-badge-archived`, 회색 점선 테두리).
- 작성자 줄: `작성: ${author_label}`.

### 3-6. '새 전시 작품' 모달
상단 방식 선택(라디오 두 개): **"학생 작품 선택"**(기본, 기존 흐름) / **"직접 작성"**.
- 학생 작품 선택: 기존 흐름 + 작품 목록 필터에서 `excerpt` 조건을 뺀다(미디어만 있는 답안도 보이게). 미리보기 응답의 `media`를 체크박스 목록(기본 모두 체크, 이미지면 작은 썸네일 `/api/essay/media-download?id=…`)으로 보여 준다. 학생·작품을 바꾸면 체크 목록 초기화.
- 직접 작성: 제목 input(`name=showcaseTitle`, maxlength 120), 본문 textarea(`name=showcaseBody`, rows 6).
- 두 방식 공통 "파일 첨부" 영역: `<input type=file multiple accept=".png,.jpg,.jpeg,.webp,.mp3,.m4a,.wav,.ogg,.webm,.mp4,.pdf,.hwp,.hwpx,.pptx" name=showcaseFiles>` + 안내 "그림·소리·문서는 5MB, 영상은 50MB까지, 작품당 6개". 고르면 확장자·크기를 먼저 화면에서 검사하고, 파일마다 줄을 만들어 진행률("올리는 중 3/12")을 보여 주며 순서대로 올린다(sha256은 `crypto.subtle.digest`로 전체·조각 계산, 2MB 조각). 실패한 파일은 그 줄에 오류 표시. 줄마다 "빼기"(pending이면 `showcase-media-discard`).
- 저장 중엔 저장 버튼 비활성, 업로드 진행 중이면 저장 불가 안내.
- "취소"로 닫으면 올려 둔 pending 첨부를 모두 `showcase-media-discard`(실패는 무시 — 24시간 뒤 서버가 정리).
- 저장 payload: 2-6 그대로. 성공 후 목록 새로고침.

### 3-7. 학생 화면
목록 카드에 썸네일·첨부 수·작성자(`author_label`). 상세 모달에 `renderMediaGallery`. 댓글 흐름은 그대로.

---

## 4. 시험 (합성 데이터만, 실서버 스크립트 금지)

### 4-1. `tests/test_class_showcase.py`에 추가 (기존 시험은 모두 통과 유지)
1. 교사 작성 작품: student_id 없이 저장 → 교사 목록·학생 목록(published)에 보이고 `author_label == "선생님"`, 학생 상세·댓글 가능.
2. 교사 작성 작품은 제목 없으면 400, 본문·첨부 모두 없으면 400.
3. 업로드 흐름: start→chunk(2개)→complete로 PNG·MP4(5MB 넘는 합성 바이트, `ftyp` 시그니처)·PDF 업로드, 저장 시 active 전환, `media` 순서.
4. 거부: SVG, 확장자·시그니처 불일치, 이미지 5MB 초과, 영상 50MB 초과(start 단계), 7개째 첨부, 다른 반의 pending 첨부, 이미 active인 첨부 재사용, 다른 교사 세션의 chunk/complete.
5. 쿼터: 학급 200MB·owner 300MB 초과 시 413(상수를 패치해서 작게 시험).
6. 답안 미디어: drawing·voice_answer 허용, voice_feedback 거부, 다른 학생·다른 버전 미디어 거부, preview `media`·digest에 반영(미디어 목록 바뀌면 409).
7. 내려주기: 같은 반 학생은 published 작품 첨부만 200, hidden/draft/archived → 404, 다른 반 학생 403, 작품에 없는 media_id 404, 답안 미디어 삭제 후 404 `SHOWCASE_MEDIA_GONE`, sha 불일치(메모리 바이트 변조) 409.
8. Range: 6MB 영상에 `bytes=0-` → 206·1MB·Content-Range, 범위 밖 416.
9. 보관: archived 시 교사 기본 목록에서 빠지고 `view=archived`에만, 학생 목록·상세 404, restore → published였던 건 hidden, draft였던 건 draft. archived에서 publish 시도 409. archived 작품 댓글 409.
10. `media_urls` payload는 저장·응답 어디에도 나오지 않음.
11. PPTX 슬라이드: 합성 PPTX(zipfile로 최소 slide1.xml) → slides 반환, svg 이미지 제외.
12. 디스패처: 새 READ/WRITE 액션이 `LearningExtensionsService.read/write`로 연결.

### 4-2. 라우트 시험
`cloud/learning_routes.py` 바이너리 분기: 가짜 handler로 헤더(CSP sandbox, nosniff, no-store, disposition inline/attachment, 206 Content-Range) 검사. 기존 라우트 시험 파일이 있으면 거기에, 없으면 `tests/test_class_showcase.py` 안에.

### 4-3. 백업 시험
`tests/test_firebase_backup_media.py`(또는 inquiryFiles 백업 시험이 있는 파일)를 본떠: active classShowcaseMedia 바이트가 백업에 들어가고 pending/deleted는 바이트 없이 문서만, 6MB 영상 객체가 한도 검사를 통과, 50MB 넘으면 거부. `backup_scope.validate_coverage()` 통과(새 컬렉션 literal 포함).

### 4-4. 브라우저 시험
- `tests/run_b17_b19_browser.js`의 합성 fixture를 본떠 새 파일 `tests/run_showcase_media_browser.js`(Playwright, 합성 api·합성 바이트). 교사: 직접 작성 + PNG 첨부 업로드(가짜 api가 start/chunk/complete 응답) → 저장 payload 검사, 보관 → 보관함 → 복원, 학생 작품 선택에서 답안 미디어 체크 해제가 payload에 반영. 학생: 첨부 있는 상세에서 img·video·문서 "보기" 버튼 노출.
- **390px**: 교사·학생 각각 `viewport {width:390,height:844}`에서 목록, 만들기 모달(직접 작성·첨부 줄 3개), 상세 모달을 열고 `document.documentElement.scrollWidth <= 390`, 모달 box `scrollWidth <= clientWidth`.
- 뷰어: fixture 서버(`tests/browser_fixture_server.js`가 쓸 만하면)로 `showcase-doc-viewer.html`을 열어 합성 PDF 1쪽이 canvas에 그려지는지(`data-rendered=true`). 한글은 저장소에 합성 HWPX를 만들기 어려우면 rhwp 초기화(`init`)와 "형식 오류" 처리만 확인하고, 그 사실을 보고한다.
- 기존 `tests/run_b17_b19_browser.js`·`tests/test_firebase_cloud_ui.js`의 전시 부분이 바뀐 화면에 맞게 계속 통과해야 한다(필요하면 기대값만 고친다).

### 4-5. 돌릴 명령 (작업 폴더에서)
```
python -B -m unittest discover -s tests -p "test_class_showcase.py"
python -B -m unittest discover -s tests -p "test_firebase_backup*.py"
python -B -m unittest discover -s tests -p "test_backup*.py"
python -B -m unittest discover -s tests -p "test_firebase_build_source.py"
python -B -m unittest discover -s tests -p "test_firebase_foundation.py"
node --test tests/test_firebase_cloud_ui.js
node tests/run_b17_b19_browser.js
node tests/run_showcase_media_browser.js
```
전체 CI는 돌리지 않는다(사용자가 말할 때만).

## 5. 완료 조건
- 4장 시험 통과, 390px 넘침 0, `graphify update .` 실행(그래프 파일은 커밋하지 않음).
- 커밋은 `task/SHOW-sonnet`에만. 푸시·main 병합·브랜치 전환 금지.
- 공유 파일 diff가 "줄 추가"뿐인지 스스로 확인하고 보고.

## 6. 따로 볼 것 (이번 범위 밖, 보고만)
- inquiryFiles는 파일당 20MB까지 받지만 백업 객체 한도는 5MB라 5MB 넘는 탐구 파일이 있으면 백업이 실패할 수 있다(기존 문제).
