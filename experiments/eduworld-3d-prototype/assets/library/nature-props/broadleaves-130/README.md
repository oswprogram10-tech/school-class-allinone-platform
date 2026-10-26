# EduWorld 활엽수 130종류 × 3변형

앞서 제안한 130개 이름을 각각 3개씩, 총 390개 독립 GLB로 제작했습니다. 원래 순서와 종·변종·교잡종 이름을 보존했습니다.

- 001 기본 수형, 002 넓어진 성장 수형, 003 갈라진 줄기·비대칭 수형. 실제 가지망·수관·줄기가 달라지며 색상 교체만 한 변형이 아닙니다.
- 종별 실루엣과 잎·수피·일부 꽃/열매를 강조한 게임용 단순화 모델입니다. 표본 수준의 동정 정확도를 검증한 모델은 아닙니다.
- 높이와 폭은 게임용으로 압축했습니다. 실물 성목 높이나 특정 미터 환산을 뜻하지 않습니다.
- +Y 위, +Z 앞. 원점은 바닥 경계 상자 중앙이며 실제 줄기 심기 위치는 root 빈 노드입니다.
- 밝은 불투명 PBR·선형 정점 색상. 밝은 잎·꽃은 수관 바깥에 배치했습니다. 외부 이미지 텍스처나 타사 메시 없음.
- 꽃나무는 개화 연출, 과수는 결실 연출을 선택했습니다. 모든 수종이 같은 날짜의 생태 상태를 뜻하지 않습니다. presentationPhase를 참고하세요.
- 서어나무의 굴곡, 자작나무의 밝은 수피, 버들의 늘어진 가지, 양버들의 좁은 수관, 바오바브의 부푼 줄기를 구조로 표현했습니다.
- 권장 줄기 충돌 실린더는 regions에 기록했습니다. 게임 물리 컴포넌트·바람·성장·계절·상호작용은 호스트에서 연결해야 합니다.
- 실제 GLB를 다시 읽어 미리보기를 그렸습니다. 미리보기는 각자 화면에 맞춘 확대이며 동일 축척 이미지를 별도로 제공합니다.

삼각형 합계 1,618,428; GLB 합계 197.26 MiB.

## 파일

종별 폴더마다 GLB 3개, PNG 3개, JSON 3개. 갤러리·CSV·통합 manifest·검사 기록·26개 분류 비교 시트·제작 소스 포함.

## 재생성

`source` 파일들을 Python 프로젝트의 work 폴더에 놓고 `python -u work/build_broadleaves.py --workers 3` 실행. Python 3, NumPy, Pillow 필요.

## 형태 참고

- https://landscapeplants.oregonstate.edu/
- https://extension.usu.edu/treebrowser/catalog/index-type-broadleaf
- https://landscapeplants.oregonstate.edu/plants/magnolia-grandiflora
- https://pza.sanbi.org/adansonia-digitata

참고 사이트의 이미지나 모델을 재배포하지 않습니다. 형상과 정점 색상은 작업 공간에서 생성했습니다.

## 유형 목록

|번호|이름|학명|특징|
|---:|---|---|---|
|1|상수리나무|Quercus acutissima|길고 톱니 있는 잎·굵은 가지·도토리|
|2|굴참나무|Quercus variabilis|두꺼운 코르크 수피·좁은 잎·도토리|
|3|신갈나무|Quercus mongolica|넓고 둥글게 갈라진 잎·퍼지는 가지|
|4|떡갈나무|Quercus dentata|매우 큰 둥근 갈래 잎·굵은 가지|
|5|졸참나무|Quercus serrata|작은 톱니 잎·둥근 수관|
|6|화이트오크|Quercus alba|둥근 잎 갈래·넓고 묵직한 수관|
|7|레드오크|Quercus rubra|끝이 뾰족한 잎 갈래·곧은 줄기|
|8|핀오크|Quercus palustris|깊게 갈라진 잎·아래로 향하는 하부 가지|
|9|스칼렛오크|Quercus coccinea|깊은 잎 갈래·열린 가지 구조|
|10|코르크참나무|Quercus suber|두껍고 갈라진 수피·작고 두꺼운 잎|
|11|단풍나무|Acer palmatum|가늘게 갈라진 손바닥형 잎·우산형 수관|
|12|당단풍나무|Acer pseudosieboldianum|여러 갈래 잎·갈라지는 줄기|
|13|고로쇠나무|Acer pictum subsp. mono|큰 손바닥형 잎·넓은 수관|
|14|복자기|Acer triflorum|세 장의 작은 잎·벗겨지는 갈색 수피|
|15|신나무|Acer tataricum subsp. ginnala|세 갈래 잎·낮게 갈라지는 수형|
|16|중국단풍|Acer buergerianum|세 갈래의 단정한 잎·둥근 수관|
|17|설탕단풍|Acer saccharum|넓은 5갈래 잎·높은 둥근 수관|
|18|은단풍|Acer saccharinum|깊은 잎 갈래·밝은 잎 뒷면|
|19|노르웨이단풍|Acer platanoides|큰 뾰족한 잎·치밀한 수관|
|20|복장나무|Acer mandshuricum|세 장으로 나뉜 잎·가늘고 열린 가지|
|21|자작나무|Betula platyphylla|흰 수피·가는 잔가지·삼각형 잎|
|22|거제수나무|Betula costata|밝은 황갈색 수피·가로로 벗겨지는 껍질|
|23|사스래나무|Betula ermanii|회백색 수피·불규칙한 산악 수형|
|24|박달나무|Betula schmidtii|짙고 단단한 수피·작은 타원형 잎|
|25|물박달나무|Betula dahurica|갈라져 벗겨지는 수피·열린 가지|
|26|서어나무|Carpinus laxiflora|근육처럼 굴곡진 줄기·촘촘한 잎|
|27|개서어나무|Carpinus tschonoskii|회색 굴곡 줄기·정돈된 수관|
|28|까치박달|Carpinus cordata|큰 심장형 잎·늘어진 열매차례|
|29|소사나무|Carpinus turczaninovii|작은 잎·낮게 갈라지는 섬 수형|
|30|유럽서어나무|Carpinus betulus|세로로 굴곡진 줄기·치밀한 난형 수관|
|31|오리나무|Alnus japonica|곧은 줄기·작은 솔방울형 열매|
|32|물오리나무|Alnus hirsuta|둥근 잎·물가의 열린 수관|
|33|사방오리나무|Alnus firma|길쭉한 톱니 잎·가벼운 가지|
|34|두메오리나무|Alnus maximowiczii|낮은 여러 줄기·넓은 잎|
|35|좀사방오리나무|Alnus pendula|가는 가지·매달린 작은 열매차례|
|36|느릅나무|Ulmus davidiana var. japonica|위로 퍼지는 가지·넓은 그늘|
|37|참느릅나무|Ulmus parvifolia|작은 잎·얼룩지며 벗겨지는 수피|
|38|당느릅나무|Ulmus davidiana|넓은 타원형 잎·잔가지가 많은 수관|
|39|비술나무|Ulmus pumila|작은 잎·불규칙한 넓은 수관|
|40|미국느릅나무|Ulmus americana|꽃병처럼 위로 벌어지는 굵은 가지|
|41|느티나무|Zelkova serrata|낮게 갈라지는 굵은 가지·아주 넓은 그늘|
|42|팽나무|Celtis sinensis|넓게 퍼지는 수관·회색 줄기|
|43|푸조나무|Aphananthe aspera|키 큰 줄기·거친 톱니 잎|
|44|검팽나무|Celtis choseniana|굵은 가지·비대칭 타원형 잎|
|45|풍게나무|Celtis jessoensis|난형 잎·가벼운 잔가지|
|46|물푸레나무|Fraxinus rhynchophylla|깃꼴겹잎·밝은 줄기 무늬|
|47|들메나무|Fraxinus mandshurica|많은 작은 잎·곧고 큰 줄기|
|48|쇠물푸레나무|Fraxinus sieboldiana|작은 겹잎·가벼운 수관|
|49|구주물푸레나무|Fraxinus excelsior|큰 깃꼴겹잎·높게 퍼지는 가지|
|50|미국물푸레나무|Fraxinus americana|밝은 잎 뒷면·정돈된 가지|
|51|버드나무|Salix koreensis|좁은 잎·물가의 열린 가지|
|52|수양버들|Salix babylonica|길게 드리운 가지·넓은 커튼형 수관|
|53|왕버들|Salix chaenomeloides|아주 굵은 줄기·넓은 수관|
|54|능수버들|Salix pseudolasiogyne|아래로 늘어지는 가는 가지·좁은 잎|
|55|갯버들|Salix gracilistyla|물가의 여러 줄기·은빛 꽃눈|
|56|사시나무|Populus davidiana|둥근 잎·밝은 줄기·높은 수관|
|57|은사시나무|Populus x tomentiglandulosa|밝은 잎 뒷면·회백색 줄기|
|58|황철나무|Populus maximowiczii|곧은 큰 줄기·넓은 난형 잎|
|59|양버들|Populus nigra var. italica|하늘로 길게 솟는 좁은 기둥형 수관|
|60|미루나무|Populus deltoides|삼각형 잎·높고 넓은 수관|
|61|피나무|Tilia amurensis|심장형 잎·부드러운 둥근 수관|
|62|찰피나무|Tilia mandshurica|큰 심장형 잎·밝은 잎 뒷면|
|63|보리자나무|Tilia miqueliana|심장형 잎·늘어진 꽃과 포엽|
|64|염주나무|Tilia megaphylla|크고 넓은 잎·높은 수관|
|65|미국피나무|Tilia americana|아주 큰 심장형 잎·넓은 그늘|
|66|목련|Magnolia kobus|가지 끝의 흰 꽃·열린 수형|
|67|백목련|Magnolia denudata|큰 흰 잔 모양 꽃·굵은 가지|
|68|자목련|Magnolia liliiflora|보라색 잔 모양 꽃·낮은 여러 줄기|
|69|일본목련|Magnolia obovata|매우 큰 잎·크림색 꽃|
|70|태산목|Magnolia grandiflora|큰 상록 잎·두꺼운 수관·흰 꽃|
|71|벚나무|Prunus serrulata var. spontanea|연분홍 꽃구름·가로 무늬 수피|
|72|산벚나무|Prunus sargentii|옅은 분홍 꽃·열린 넓은 수관|
|73|왕벚나무|Prunus x yedoensis|넓게 퍼진 가지·풍성한 연분홍 꽃|
|74|올벚나무|Prunus spachiana|작은 옅은 꽃·섬세한 가지|
|75|개벚나무|Prunus verecunda|흰 꽃·넓은 잎·갈라진 가지|
|76|사과나무|Malus domestica|낮게 벌어진 가지·붉은 사과|
|77|배나무|Pyrus pyrifolia|넓은 가지·둥근 황갈색 배|
|78|복사나무|Prunus persica|가느다란 잎·복숭아 열매|
|79|자두나무|Prunus salicina|타원형 잎·붉은 자두|
|80|살구나무|Prunus armeniaca|둥근 잎·주황색 살구|
|81|감나무|Diospyros kaki|큰 타원형 잎·주황색 감과 꽃받침|
|82|무화과나무|Ficus carica|크고 갈라진 잎·작은 무화과|
|83|대추나무|Ziziphus jujuba|작은 잎·성긴 가지·붉은 대추|
|84|석류나무|Punica granatum|가는 여러 줄기·왕관 모양 꽃받침의 열매|
|85|비파나무|Eriobotrya japonica|긴 두꺼운 잎·노란 열매송이|
|86|밤나무|Castanea crenata|긴 톱니 잎·가시 있는 밤송이|
|87|호두나무|Juglans regia|큰 깃꼴겹잎·둥근 풋호두|
|88|가래나무|Juglans mandshurica|긴 깃꼴겹잎·타원형 열매|
|89|굴피나무|Platycarya strobilacea|깃꼴겹잎·솔방울 같은 열매차례|
|90|중국굴피나무|Pterocarya stenoptera|넓은 수관·늘어진 날개 열매차례|
|91|이팝나무|Chionanthus retusus|쌀알 같은 가는 흰 꽃·넓은 수관|
|92|산딸나무|Cornus kousa|수평 가지층·네 장의 흰 포엽|
|93|때죽나무|Styrax japonicus|가지 아래로 달린 흰 종 모양 꽃|
|94|쪽동백나무|Styrax obassia|큰 둥근 잎·늘어진 흰 꽃차례|
|95|노각나무|Stewartia koreana|얼룩 수피·노란 중심의 흰 꽃|
|96|마가목|Sorbus commixta|깃꼴겹잎·붉은 열매송이|
|97|팥배나무|Sorbus alnifolia|톱니 있는 단엽·작은 붉은 열매|
|98|윤노리나무|Pourthiaea villosa|작은 타원형 잎·붉은 열매송이|
|99|모과나무|Pseudocydonia sinensis|얼룩 수피·큰 노란 모과|
|100|아그배나무|Malus sieboldii|작은 잎·작은 사과 같은 열매|
|101|회화나무|Styphnolobium japonicum|깃꼴겹잎·구슬처럼 잘록한 꼬투리|
|102|아까시나무|Robinia pseudoacacia|작은 타원형 겹잎·늘어진 흰 꽃|
|103|자귀나무|Albizia julibrissin|우산형 가지·섬세한 겹잎·분홍 꽃|
|104|주엽나무|Gleditsia japonica|작은 겹잎·긴 꼬투리·가시|
|105|조각자나무|Gleditsia sinensis|굵은 가시·큰 긴 꼬투리|
|106|가시나무|Quercus myrsinifolia|좁고 두꺼운 상록 잎·치밀한 수관|
|107|참가시나무|Quercus salicina|긴 상록 잎·높은 수관|
|108|붉가시나무|Quercus acuta|두꺼운 상록 잎·둥근 수관|
|109|종가시나무|Quercus glauca|밝은 잎 뒷면·촘촘한 수관|
|110|구실잣밤나무|Castanopsis sieboldii|큰 상록 수관·작은 견과|
|111|녹나무|Cinnamomum camphora|굵게 갈라진 줄기·둥근 상록 수관|
|112|생달나무|Cinnamomum yabunikkei|윤기 있는 타원형 잎·높은 수관|
|113|후박나무|Machilus thunbergii|두꺼운 큰 잎·둥글고 치밀한 수관|
|114|센달나무|Machilus japonica|길쭉한 잎·곧은 상록 수형|
|115|육박나무|Actinodaphne lancifolia|긴 잎·얼룩 수피·상록 수관|
|116|동백나무|Camellia japonica|두꺼운 상록 잎·붉은 꽃|
|117|애기동백나무|Camellia sasanqua|작은 상록 잎·분홍 꽃|
|118|사철나무|Euonymus japonicus|작은 상록 잎·조밀한 여러 줄기|
|119|먼나무|Ilex rotunda|둥근 상록 수관·붉은 열매송이|
|120|감탕나무|Ilex integra|두꺼운 상록 잎·붉은 열매|
|121|계수나무|Cercidiphyllum japonicum|심장형 잎·여러 개의 곧은 줄기|
|122|백합나무|Liriodendron tulipifera|끝이 잘린 듯한 4갈래 잎·곧은 줄기|
|123|칠엽수|Aesculus turbinata|손바닥형 겹잎·위로 선 흰 꽃차례|
|124|양버즘나무|Platanus x hispanica|큰 갈래 잎·얼룩 수피·둥근 열매|
|125|미국풍나무|Liquidambar styraciflua|별 모양 잎·뾰족한 둥근 열매|
|126|바오바브나무|Adansonia digitata|물병처럼 부푼 굵은 줄기·위쪽의 넓은 가지|
|127|망고나무|Mangifera indica|길고 늘어진 잎·노란 망고|
|128|아보카도나무|Persea americana|큰 타원형 잎·녹색 배 모양 열매|
|129|인도고무나무|Ficus elastica|크고 두꺼운 잎·굵은 줄기·일부 공중뿌리|
|130|자카란다|Jacaranda mimosifolia|섬세한 겹잎·보라색 꽃구름|
