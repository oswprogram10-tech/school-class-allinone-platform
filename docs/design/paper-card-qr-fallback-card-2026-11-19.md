# 카드 QR — 종이 카드 스캔에 QR 대체 인식 넣기 (2026-11-19)

## 목표
학교 Windows PC의 Chrome·Edge, Firefox, Safari에는 브라우저 `BarcodeDetector`가 없습니다. 그래서 종이 카드 스캔(`교사용_프로그램/paper-card-scan.html`)의 카메라·이미지 인식이 꺼집니다.
이 카드는 그런 브라우저에서 앱에 넣어 둔 대체 라이브러리로 QR을 읽게 합니다. 브라우저 기능이 있으면 지금처럼 그것을 씁니다.

## 이미 넣어 둔 것 (Opus, 커밋 24bee763)
- `교사용_프로그램/vendor/barcode-detector/`
  - `polyfill.js`: barcode-detector 3.2.3 IIFE. 실행하면 `window.BarcodeDetector`가 **없을 때만** 등록하고, `window.BarcodeDetectionAPI.prepareZXingModule`을 둡니다.
  - `zxing_reader.wasm`: zxing-wasm 3.1.6. sha256이 polyfill 안의 `ZXING_WASM_SHA256`과 같습니다.
  - `LICENSE-*.txt`, `PROVENANCE.json`(버전, 출처, sha256)
- `.gitattributes`: `교사용_프로그램/vendor/** -text`. 줄바꿈 변환으로 해시가 달라지는 것을 막습니다.
- 라이브러리 설명서 원문(참고용, 저장소 밖): `C:\Users\oswtv\AppData\Local\Temp\claude\88321c46fce1e8dc\94321ff2-9903-4ab4-b499-71f0956c248f\scratchpad\qrlib-dl\bd\package\README.md`. 같은 폴더의 `zw\package\README.md`에 'Configuring .wasm Serving'이 있습니다.

## 구현 결정
1. **필요할 때만 불러오기** (`교사용_프로그램/paper-card-scan.js`)
   - `ensureQrDetector()`를 새로 만듭니다. `Promise<BarcodeDetector 생성자 | null>`를 돌려줍니다.
     - `typeof BarcodeDetector === 'function'`이면 그것을 씁니다(브라우저 기능).
     - 아니면 `<script src="vendor/barcode-detector/polyfill.js">`를 한 번만 붙이고 로드를 기다립니다. 경로는 html 기준 상대 경로입니다.
     - 그다음 바로 아래를 부릅니다:
       ```js
       BarcodeDetectionAPI.prepareZXingModule({ overrides: { locateFile: (path, prefix) =>
         path.endsWith('.wasm') ? new URL('vendor/barcode-detector/zxing_reader.wasm', location.href).href : prefix + path } })
       ```
       반드시 첫 `new BarcodeDetector`나 `detect` 전에 부릅니다. 기본값은 jsDelivr CDN이므로, 이것을 빼면 외부로 요청이 나갑니다.
     - 로드 실패나 오류가 나면 `null`을 돌려줍니다. 이때는 수동 입력 안내를 보입니다.
   - 카메라(348행 근처)와 이미지 파일(401행 근처) 두 경로 모두 `typeof BarcodeDetector` 검사 대신 `await ensureQrDetector()`를 씁니다. `formats:['qr_code']`는 그대로입니다.
   - 화면을 열 때(724행 근처) 미리 불러오지 않습니다. 첫 인식 버튼을 누를 때 불러옵니다.
     - 처음 안내 문구: "카메라 또는 이미지 파일로 카드 QR을 읽을 수 있습니다. 읽지 못하면 카드 번호를 직접 입력해 주세요."
     - 버튼은 켜 둡니다.
     - 대체 라이브러리를 불러오는 동안 상태줄에 "QR 인식 준비 중…"을 보입니다. 실패하면 "이 기기에서 QR 인식을 준비하지 못했습니다. 카드 번호를 직접 입력해 주세요."를 보입니다.
   - 'BarcodeDetector'라는 개발 용어는 화면 문구에서 지웁니다.
2. **제공 경로**
   - LAN: `서버/start_server.py`(또는 정적 파일 허용 목록이 있는 곳)가 `교사용_프로그램/vendor/barcode-detector/` 아래 두 파일을 제공하는지 확인합니다. 안 하면 더합니다. `.wasm`은 `Content-Type: application/wasm`으로 줍니다. 아니면 라이브러리가 느린 방식으로 바꿔 받는데, 그래도 되는지 확인합니다.
   - 온라인: `scripts/firebase_prepare.py`가 `교사용_프로그램/`을 복사할 때 `vendor/`가 빠지지 않는지 확인합니다. 빠지면 포함시킵니다.
     - `cloud/firebase.json`의 CSP에 `script-src`나 `connect-src` 제한이 걸리는 경로가 있는지 확인합니다. 지금 기본 경로에는 `frame-ancestors`, `object-src`, `base-uri`만 있습니다.
     - wasm 제공에 필요한 헤더가 있으면 더합니다.
3. **바꾸지 않는 것**: 서버 API, 카드 형식, `paper-card-scan-core.js`의 뜻, 수동 입력 흐름. vendor 파일 내용은 고치지 않습니다.

## 시험
- `tests/test_paper_card_scan.js`
  - 브라우저 기능이 있으면 polyfill을 불러오지 않는다.
  - 없으면 script를 한 번만 붙이고, `prepareZXingModule`을 detect보다 먼저 부르며, wasm 경로가 같은 출처이다.
  - 로드 실패면 수동 입력 안내가 나온다.
- 새 Python 시험 `tests/test_vendor_barcode_detector.py`
  - `PROVENANCE.json`의 파일별 바이트 수와 sha256이 실제 파일과 같다.
  - polyfill 안의 `ZXING_WASM_SHA256` 값이 wasm sha256과 같다.
  - 온라인 빌드 목록(`firebase_prepare`가 만드는 hosting 파일 목록 함수가 있으면 그것)에 두 파일이 들어간다.
- Playwright 브라우저 시험 `tests/run_paper_card_qr_fallback.js`(합성 데이터, 격리된 `tests/device_server.py` 방식)
  - 페이지를 열기 전에 `delete window.BarcodeDetector`로 브라우저 기능을 지웁니다(`addInitScript`).
  - `교사용_프로그램/qrcode.min.js`로 카드와 같은 형식의 QR PNG를 만들어 이미지 파일 경로로 넣습니다. 내용이 맞게 읽히는지 확인합니다.
  - 모든 요청을 기록해서 같은 출처 밖으로 나간 요청이 0개인지 확인합니다. 특히 jsdelivr로 나간 요청이 없어야 합니다.
  - 디스크가 느리면 `TEST_FIXTURE_DIRECTORY`를 C: 쪽으로 줍니다.
- 기존 시험: `tests/test_firebase_build_source.py`, `test_build_patch_anchors.py`, `test_firebase_foundation.py`, `test_essay_assets.py`, 그리고 `test_essay_extensions.py`·`test_firebase_learning_extensions.py`의 종이 카드 관련 부분.

## 완료 조건
- 브라우저 기능이 없는 Chromium에서 이미지 QR이 읽힌다(Playwright).
- 외부 요청이 0개다.
- 브라우저 기능이 있는 경로는 이전과 같다.
