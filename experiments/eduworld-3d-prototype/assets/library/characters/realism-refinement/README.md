# 인물·동물 전체 형태 보강 · 2026-10-27

인물 276개(사람 역할 261개, 가상 마스코트 15개), 동물 172개를 기존 GLB 경로와 assetId에 덮어 갱신합니다. 기존 게임 배치와 선택 목록의 ID를 유지합니다. 모든 원본과 당시 미리보기·사양은 프로젝트 `.mece/runs/EW-PEOPLE-ANIMALS-20261027/original-people-animals.zip`에 보존했습니다. 신규 GLB 복제본을 카탈로그에 추가하지 않습니다.

- 사람: 연령에 따른 머리 비율 조정, 얼굴의 코·입 간격, 둥근 어깨와 골반, 굵기가 변하는 팔·다리, 연결된 팔꿈치·무릎, 손바닥·네 손가락과 엄지, 둥근 신발. 모자·머리카락·안경·얼굴·높이 든 손과 기준점도 같은 변형을 따릅니다.
- 마스코트: 로봇·책·구름 등을 실제 사람으로 바꾸지 않고 고유 실루엣을 유지하며 둥근 손발과 분절 팔 연결을 개선합니다.
- 포유류: 몸 안에서 이어지는 다리 뿌리, 앞뒤 다리의 다른 관절선, 뒷다리의 무릎과 발목 굴곡, 허벅지 볼륨, 발가락·둥근 발굽과 갈라진 발굽 구분, 말류의 길고 아래로 기운 얼굴, 낮은 동물의 몸·다리 비율, 작은 눈, 주둥이·콧구멍·입선과 귀, 아래로 늘어진 말·소 꼬리.
- 조류: 굽은 목·짧은 목·긴 곧은 목의 구분, 연결된 부리와 접힌 날개, 작은 눈과 머리 무늬, 발가락 구조 유지. 왜가리·백로·백조·홍학에 곡선 목 적용.
- 파충류·양서류·수중 생물: 몸·발·목·꼬리의 연결, 유선형 머리와 꼬리지느러미, 조개의 두 패각, 달팽이의 짧은 촉각, 해파리의 속이 파인 우산과 테두리, 갑각류·두족류의 분절 연결.
- 곤충·기타 소동물: 가슴에 붙는 여섯 다리·거미의 여덟 다리 등 기존 구조 유지, 직사각형 대신 굽은 나비·나방 날개 외곽과 날개맥, 가늘어지는 연결 곡면. 원래의 작은 크기와 확대 관찰용 권장 배율을 구분합니다.

[전후·측면 갤러리](gallery.html), [448개 구조 검사](validation-report.json), [실제 게임 로더·ID·배치 검사](game-validation.json)를 참조하세요. 비교 그림은 각 모델에 자동 화면 맞춤을 적용하므로 같은 카메라 축척을 뜻하지 않습니다. 현재 그림은 실제 내보낸 GLB를 다시 읽어 렌더링한 결과입니다. 모든 모델에 정면 사선과 독립적인 측면 미리보기를 제공합니다.

## 제작과 확인

게임 루트에서 `python -X utf8 assets/library/characters/realism-refinement/source/build_refinement.py`를 실행합니다. 최초 갱신 전에 `source/prepare.py`가 원본을 보관해야 합니다. `--group characters` 또는 `--group animals`로 한 분류만 갱신하고, `--publish-only`로 이미 생성된 파일의 보고서와 갤러리만 새로 만들 수 있습니다. 카탈로그 재생성은 `python tools/build_asset_catalog.py`, 실제 게임 검사 명령은 `node assets/library/characters/realism-refinement/source/validate_game.cjs`입니다. 새 패키지를 설치하지 않고 기존 자체 메시 제작·불투명 정점색·깊이 검사 렌더러를 재사용합니다.

전체 검사 범위: glTF 버퍼·정점·인덱스·노멀·면 방향·퇴화 면, 원점·바닥·치수·단위, 불투명 재질, 해시·기존 ID·수량·고유 형상, 손과 발 기준점, 눈 앞을 가리는 예상치 못한 면, 곤충·거미·양서류·고래 등 기존 형태 계약, 실제 게임 로더와 합성 배치 저장·복원. 색이 옅다는 이유로 어두운 면 뒤로 정렬되는 방식은 사용하지 않으며 불투명 깊이 검사 방식을 유지합니다.

## 범위와 제한

현실의 큰 형태를 더 잘 읽을 수 있게 만든 밝은 저폴리곤 게임 모델입니다. 성별·연령·개체·품종과 통용명 전체를 완전하게 재현한 해부학 표본이나 실사 모델은 아닙니다. 기존 가상의 의상과 교육용 역할 소품도 유지합니다. 리그·스키닝·걷기·날기·수영·AI·물리 동작은 추가하지 않았습니다. 뼈 이름처럼 보이는 노드도 위치 기준점이며 관절 리그가 아닙니다. 모든 형태의 육안 검토는 비교 시트 수준이며 회전하는 실물 표본 검사에 해당하지 않습니다. 운영 배포와 실제 사용자 자료는 변경하지 않습니다.

## 형태 참고

아래 공식 자료의 큰 구조와 식별 특징을 참고했습니다. 그림·사진·외부 메시를 복제하지 않았으며 새 의존성이나 외부 모델 라이선스를 추가하지 않았습니다. 사람 비율은 이 게임의 성인 약 1.8 단위와 연령 구분에 맞춘 제작 판단이며 의학적 계측치가 아닙니다.

- [Australian Museum: 곤충의 몸·다리](https://australian.museum/learn/animals/insects/)
- [NC State: 곤충 가슴과 날개](https://genent.cals.ncsu.edu/bug-bytes/thorax/)
- [Cornell Lab: 박새류 형태 참고](https://www.allaboutbirds.org/guide/Great_Tit/id) — 한국 박새의 종 동정 자료로 간주하지 않음.
- [Missouri Department of Conservation: 왜가리류 목과 다리](https://mdc.mo.gov/discover-nature/field-guide/great-blue-heron) — 한국 왜가리의 정확한 종·치수 인증이 아닌 근연 체형 참고.
- [Smithsonian National Zoo: 말류](https://www.nationalzoo.si.edu/animals/przewalskis-horse)
- [Smithsonian National Zoo: 사자](https://www.nationalzoo.si.edu/animals/lion)
- [Smithsonian National Zoo: 치타](https://nationalzoo.si.edu/animals/cheetah)


## 동물 다리 자세 재수정 · 2026-10-27

직전의 공통 관절 굴곡이 과했던 문제를 종류별 자세로 수정했습니다. 기존 57개 GLB를 같은 경로·ID로 갱신하고 다른 모델 391개는 파일 해시까지 보존했습니다. [직전/수정 후 57개 비교](stance-gallery.html) · [대표 6개 측면 비교](stance-before-after.jpg) · [관절 지지축·접지 검사](stance-validation.json).

발굽동물 25개는 거의 곧은 지지축, 코끼리·코뿔소·하마 3개는 기둥형 지지, 개·고양이류 9개는 완만한 관절선, 토끼·다람쥐류 5개는 접힌 뒷다리로 구분합니다. 낮은 소형 포유류 7개, 긴 낮은 몸 2개, 발바닥 지지 포유류 6개도 별도 규칙을 사용합니다. 앞발은 어깨 아래, 뒷발은 골반 아래에 두는 것이 기본이며 접힌 자세의 뒷발만 앞으로 놓습니다. 관절이 모두 꺾이는 S자 공통 규칙을 제거했습니다. 조류·양서류·파충류·곤충·해양 동물에 새 규칙을 일괄 적용하지 않습니다.

재생성은 `python -X utf8 assets/library/characters/realism-refinement/source/fix_animal_stance.py`로 57개만 실행할 수 있습니다. 첫 실행 때 직전 57개를 `.mece/runs/EW-ANIMAL-STANCE-20261027/before-stance-correction.zip`에 보관합니다. 이후 기존 통합 게시·카탈로그 갱신 절차를 사용하며 `publish_stance.py`로 직전 자세 비교를 갱신합니다. 측정 기준은 제작용 관절 노드의 지지선 편차와 접지이며 해부학적 실측 규격이 아닙니다.

참고: [University of Minnesota 대동물 뒷다리](https://pressbooks.umn.edu/largeanimalanatomy/chapter/pelvic-limb/), [NC State 앞다리 해부학](https://ncstate.pressbooks.pub/unit2musculoskeletal/chapter/lab-6-ungulate-tl-highlights/), [개 체형과 기능 연구](https://pmc.ncbi.nlm.nih.gov/articles/PMC7606876/), [Taiping Zoo 토끼](https://zootaiping.gov.my/en/animal/157/details). 사진·외부 모델을 복제하지 않고 자체 메시 도구를 재사용했습니다.


## 동물 얼굴 데포르메 적용 · 2026-10-27

승인한 160유형·기존12개, 총172개 계획을 같은 GLB 경로·선택 ID에 적용했습니다. 종별 눈 크기·방향·작은 반사광, 고양이 세로 동공, 올빼미 안면판, 개구리 돌출 눈, 곤충 겹눈을 구분하고 얼굴 무늬와 주둥이를 정리했습니다. 해파리·조개 등에는 임의의 사람 얼굴을 추가하지 않고 윤곽·표면을 다듬었습니다. 앞서 수정한 다리 자세와 인물276개 파일은 보존했습니다.

[172개 직전/적용 후 비교](face-gallery.html) · [대표10개 얼굴 확대](face-before-after.jpg) · [전체 검사](face-validation.json) · [실제 게임35표본](game-render-overview.jpg). 비교는 자동 화면 맞춤이며 동일 축척이 아닙니다. 정적 저폴리곤 스타일을 유지합니다.

재생성은 게임 루트에서 `python -X utf8 assets/library/characters/realism-refinement/source/apply_animal_faces.py`, 비교 게시 갱신은 같은 source 폴더의 `publish_animal_faces.py`를 사용합니다. 직전172개는 `.mece/runs/EW-ANIMAL-FACE-APPLY-20261027/before-cute-faces.zip`에 보존했습니다. 얼굴 크기 변화로 생기는 바닥 중앙 재정렬을 제외한 상대 다리 위치를 검사했습니다. 324개 눈 기준점의 외향 광선 가림 검사, 계획 대응, 전체448개 게임 로드·합성 배치와 회귀10개를 통과했습니다. 새 눈 노드가 없는13개는 표현 범위에 관한 수치이며 생물학적으로 눈이 없다는 뜻이 아닙니다.
