# 시험용 한글 글꼴

`ThinkGrowTestHangul.ttf`는 OCR 시험(`tests/test_essay_stage4.py`, `tests/test_firebase_stage4.py`)이
합성 글자 사진을 그릴 때 쓰는 작은 글꼴입니다(약 28KB). 앱 화면에는 쓰이지 않습니다.

- 원본: 나눔고딕(NanumGothic), Copyright (c) 2010 NAVER Corporation, SIL Open Font License 1.1 — [OFL.txt](OFL.txt).
- 시험에 그리는 문장의 글자와 영문·숫자만 남긴 부분 글꼴입니다. OFL에서 부분 글꼴은 ‘수정본’이므로,
  예약된 글꼴 이름(Nanum, NanumGothic 등)을 쓰지 않고 `ThinkGrow Test Hangul`로 이름을 바꿨습니다. 저작권 표시는 그대로 둡니다.
- 다시 만들기: `pip install fonttools` 후 `python scripts/make_test_hangul_font.py <NanumGothic.ttf 경로>`.
  시험에 새 문장을 그리려면 그 문장을 스크립트의 `TEXT`에 더하고 다시 만드세요(없는 글자는 빈 네모로 그려집니다).
