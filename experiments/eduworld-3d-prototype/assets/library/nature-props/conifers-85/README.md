# EduWorld 침엽수 85종류 × 2변형

요청한 85개 항목을 각각 2개씩 제작한 총 170개 GLB입니다. 001은 기본 수형, 002는 높이·가지 수·폭·가지 각도·배치가 달라지는 성장 수형입니다. 색상만 바꾼 변형이 아닙니다.

- 종·변종 목록은 앞서 제시한 85개 항목을 그대로 사용했습니다. 눈주목은 주목의 변종으로 별도 표시했습니다.
- 학명은 모델 식별용입니다. 한국어 유통명이나 분류 체계에 따라 동의명이 사용될 수 있습니다.
- 원점은 바닥 경계 상자 중앙입니다. 실제 줄기 심기 위치는 GLB의 `root` 빈 노드를 사용하세요.
- +Y 위, +Z 앞, 게임 단위 수치 그대로. 미터 환산 없음.
- 나무 높이는 게임용으로 압축했습니다. 식물학적 실물 크기나 성목 높이를 나타내지 않습니다.
- 기존 나무·건물과 어울리는 파스텔 불투명 PBR·선형 정점 색상입니다. 외부 이미지 텍스처 없음.
- 소나무류는 잎 다발, 전나무류는 직립 구과, 가문비류는 매달린 구과, 측백류는 비늘잎 가지, 남반구 수종은 고유한 가지 구조를 단순화했습니다.
- 낙엽성 침엽수도 두 변형 모두 잎이 있는 계절입니다. 가을·겨울 상태, 바람·성장 애니메이션, 리깅은 포함하지 않습니다.
- 낙우송은 습지에서 자란 개체로 기근을 표현했습니다.
- 권장 줄기 충돌 실린더는 JSON/GLB extras의 regions에 기록했습니다. 엔진 충돌 컴포넌트가 자동 생성되지는 않습니다.
- 미리보기는 실제 GLB를 다시 읽어 깊이 버퍼로 그렸습니다. 개별 화면 맞춤 확대이므로 키 비교에는 같은 축척 이미지를 사용하세요.
- 종별 특징을 살린 게임용 단순화 모델입니다. 식물 표본 수준의 식별 정확도를 검증한 자료는 아닙니다.

삼각형 합계 2,082,320; GLB 합계 251.44 MiB.

## 파일

`conifer-gallery.html`: 검색 가능한 오프라인 갤러리. 종별 폴더에 GLB 2개, PNG 2개, JSON 2개.

`manifest.json`, `conifer-catalog.csv`, `conifer-validation.json`, 전체/분류별 비교 이미지와 제작 소스 포함.

## 형태 참고 자료

- https://landscapeplants.oregonstate.edu/search-conifer
- https://landscapeplants.oregonstate.edu/plants/pinus-densiflora
- https://landscapeplants.oregonstate.edu/plants/taxodium-distichum
- https://arboretum.harvard.edu/collections/conifer-collection/
- https://www.kew.org/read-and-watch/wonderful-wollemi

모든 메시와 정점 색상은 작업 공간에서 생성한 독자 형상이며 참고 사이트의 이미지·모델 파일을 포함하지 않습니다.

## 재생성

`source` 폴더의 Python 소스를 프로젝트 `work`에 놓고 `python -u work/build_conifers.py` 실행. Python, NumPy, Pillow 필요.

## 목록

|번호|이름|학명|특징|
|---:|---|---|---|
|1|소나무|Pinus densiflora|붉은 윗줄기·2개씩 나는 잎·불규칙한 수관|
|2|곰솔|Pinus thunbergii|검은 수피·굵은 가지·단단한 2엽 다발|
|3|잣나무|Pinus koraiensis|5엽 다발·긴 원뿔형 수관·큰 구과|
|4|섬잣나무|Pinus parviflora|짧은 5엽 다발·층진 넓은 수관|
|5|백송|Pinus bungeana|밝은 얼룩 수피·3엽 다발·갈라지는 줄기|
|6|리기다소나무|Pinus rigida|3엽 다발·거친 가지·줄기의 잎눈|
|7|테다소나무|Pinus taeda|긴 3엽 다발·곧고 높은 줄기|
|8|방크스소나무|Pinus banksiana|짧은 2엽 다발·불규칙한 가지·굽은 구과|
|9|구주소나무|Pinus sylvestris|주황빛 윗수피·2엽 다발·둥근 상부 수관|
|10|스트로브잣나무|Pinus strobus|부드러운 5엽 다발·층진 가지·긴 구과|
|11|폰데로사소나무|Pinus ponderosa|긴 2~3엽 다발·큰 수피 조각|
|12|로지폴소나무|Pinus contorta|가늘고 곧은 줄기·좁은 수관·2엽 다발|
|13|제프리소나무|Pinus jeffreyi|긴 3엽 다발·넓은 가지·큰 구과|
|14|라디아타소나무|Pinus radiata|조밀하고 넓은 수관·3엽 다발|
|15|슈가파인|Pinus lambertiana|긴 수평 가지·5엽 다발·매달린 긴 구과|
|16|스톤파인|Pinus pinea|높은 줄기 위 넓고 평평한 우산형 수관|
|17|알레포소나무|Pinus halepensis|성긴 밝은 수관·가느다란 2엽 다발|
|18|카나리아소나무|Pinus canariensis|아래로 늘어지는 긴 3엽 다발|
|19|브리슬콘파인|Pinus longaeva|비틀린 고목 줄기·부분적으로 마른 가지·짧은 5엽 다발|
|20|무고소나무|Pinus mugo|낮게 퍼지는 여러 줄기·짧은 2엽 다발|
|21|전나무|Abies holophylla|곧은 줄기·규칙적인 층·직립 구과|
|22|분비나무|Abies nephrolepis|좁은 원뿔 수관·잎 뒷면의 밝은 띠|
|23|구상나무|Abies koreana|조밀한 짧은 잎·보랏빛 직립 구과|
|24|일본전나무|Abies firma|넓은 원뿔 수관·두꺼운 가지층|
|25|사할린전나무|Abies sachalinensis|가늘고 높은 수관·부드러운 납작한 잎|
|26|노르드만전나무|Abies nordmanniana|치밀하고 균형 잡힌 원뿔 수관|
|27|프레이저전나무|Abies fraseri|위로 향하는 끝가지·밝은 잎 뒷면|
|28|발삼전나무|Abies balsamea|가늘고 뾰족한 수관·수평 잎 배열|
|29|콜로라도전나무|Abies concolor|긴 은녹색 잎·넓은 가지층|
|30|노블전나무|Abies procera|층이 뚜렷한 가지·청록 잎·큰 직립 구과|
|31|가문비나무|Picea jezoensis|원뿔형 수관·아래로 달린 구과|
|32|종비나무|Picea koraiensis|가는 잔가지·조밀한 바늘잎|
|33|독일가문비나무|Picea abies|아래로 늘어진 잔가지·긴 매달린 구과|
|34|은청가문비나무|Picea pungens|은청색 뾰족한 잎·촘촘한 원뿔형|
|35|시트카가문비나무|Picea sitchensis|높은 줄기·넓은 하부 가지·회청빛 잎|
|36|흰가문비나무|Picea glauca|회녹색 잎·규칙적인 원뿔 수관|
|37|검은가문비나무|Picea mariana|가는 탑형·짧은 가지·상부 구과|
|38|세르비아가문비나무|Picea omorika|매우 좁은 수관·올라가는 가지 끝|
|39|붉은가문비나무|Picea rubens|붉은 갈색 수피·단정한 원뿔 수관|
|40|동양가문비나무|Picea orientalis|매우 짧은 잎·치밀한 가지층|
|41|일본잎갈나무|Larix kaempferi|가벼운 잎 다발·층진 가지·짧은 구과|
|42|이깔나무|Larix olgensis|성긴 수관·곧은 줄기·부드러운 잎 다발|
|43|유럽잎갈나무|Larix decidua|아래로 처진 잔가지·연녹색 잎 다발|
|44|시베리아잎갈나무|Larix sibirica|좁은 수관·짧은 잎 다발|
|45|미국잎갈나무|Larix laricina|가늘고 성긴 가지·작은 구과|
|46|히말라야시다|Cedrus deodara|아래로 처지는 수관 끝·넓은 가지층|
|47|레바논시다|Cedrus libani|굵은 수평 가지·평평한 성목 수관|
|48|아틀라스시다|Cedrus atlantica|성긴 넓은 가지층·청록색 잎 다발|
|49|키프로스시다|Cedrus brevifolia|짧은 잎 다발·넓게 퍼지는 가지|
|50|미송|Pseudotsuga menziesii|곧은 높은 줄기·3갈래 포가 있는 구과|
|51|솔송나무|Tsuga sieboldii|수평으로 퍼지고 끝이 처지는 가지|
|52|캐나다솔송나무|Tsuga canadensis|섬세한 잎·처진 수관 끝·작은 구과|
|53|서부솔송나무|Tsuga heterophylla|길게 처진 꼭대기·가벼운 잔가지|
|54|산솔송나무|Tsuga mertensiana|청록빛 잎·불규칙한 산악 수관|
|55|금송|Sciadopitys verticillata|가지 끝에 우산살처럼 모인 굵은 잎|
|56|편백|Chamaecyparis obtusa|둥근 끝의 부채형 비늘잎 가지|
|57|화백|Chamaecyparis pisifera|가느다란 부채형 잔가지·처진 끝|
|58|측백나무|Platycladus orientalis|세로로 선 부채형 가지·난형 수관|
|59|서양측백나무|Thuja occidentalis|촘촘한 부채형 잔가지·좁은 수관|
|60|나한백|Thujopsis dolabrata|넓고 두꺼운 비늘잎 가지|
|61|향나무|Juniperus chinensis|비틀린 줄기·불규칙한 비늘잎 덩어리|
|62|노간주나무|Juniperus rigida|뾰족한 잎·늘어진 끝가지|
|63|두송|Juniperus communis|낮은 여러 줄기·청록 잎·푸른 구과|
|64|연필향나무|Juniperus virginiana|좁은 기둥형 수관·붉은 갈색 줄기|
|65|록키산향나무|Juniperus scopulorum|회청색 수관·조밀한 기둥형|
|66|메타세쿼이아|Metasequoia glyptostroboides|마주나는 깃털형 잔가지·붉은 줄기|
|67|낙우송|Taxodium distichum|깃털형 잎·넓은 밑동·습지형 기근|
|68|못낙우송|Taxodium ascendens|위로 선 가는 잎가지·좁은 수관|
|69|세쿼이아|Sequoia sempervirens|키 큰 붉은 줄기·높은 수관·두꺼운 수피|
|70|자이언트세쿼이아|Sequoiadendron giganteum|매우 굵고 넓은 밑동·뾰족한 수관|
|71|주목|Taxus cuspidata|납작한 잎·넓은 수관·붉은 가종피|
|72|눈주목|Taxus cuspidata var. nana|낮게 퍼지는 줄기·주목형 잎|
|73|비자나무|Torreya nucifera|길고 끝이 뾰족한 잎·타원형 종자|
|74|개비자나무|Cephalotaxus harringtonia|두 줄로 배열된 긴 잎·낮은 수관|
|75|나한송|Podocarpus macrophyllus|긴 띠 모양 잎·불규칙한 수관|
|76|아라우카리아|Araucaria heterophylla|매우 규칙적인 수평 가지층|
|77|몽키퍼즐나무|Araucaria araucana|굵고 뱀 같은 가지·겹쳐 붙은 삼각 잎|
|78|부냐파인|Araucaria bidwillii|둥근 윗수관·두꺼운 가지·큰 구과|
|79|울레미소나무|Wollemia nobilis|길쭉한 평면 잎가지·울퉁불퉁한 수피|
|80|카우리|Agathis australis|곧고 굵은 밝은 줄기·성목의 둥근 수관|
|81|삼나무|Cryptomeria japonica|첨탑형 수관·굽은 송곳형 잎|
|82|대만삼|Taiwania cryptomerioides|높은 첨탑·늘어진 잔가지·붉은 줄기|
|83|수송|Glyptostrobus pensilis|습지형 넓은 밑동·가벼운 잎가지|
|84|금전송|Pseudolarix amabilis|넓게 퍼지는 가지·로제트형 잎 다발|
|85|칠레측백|Fitzroya cupressoides|높고 가는 줄기·비늘잎 잔가지|
