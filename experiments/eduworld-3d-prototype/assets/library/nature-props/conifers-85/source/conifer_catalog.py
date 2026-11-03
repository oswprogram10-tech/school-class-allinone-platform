"""The exact 85 named conifer entries approved in chat, with visual profiles.

Profiles are stylized game authoring choices, not measured botanical specimens.
Height/radius are EduWorld game units. Same species variants retain leaf type.
"""
GROUPS=['익숙한 소나무류','도입 소나무류','북미 소나무류','개성 있는 소나무류','동아시아 전나무류','해외 전나무류','가문비나무류 A','가문비나무류 B','잎갈나무류','시다·미송류','솔송·금송류','편백·측백류','향나무류','거대목·습지 침엽수','주목·비자·나한송류','남반구 침엽수','그 밖의 침엽수']
# Korean|scientific|architecture|height|radius|clear trunk fraction|foliage|bark|signature
DATA='''소나무|Pinus densiflora|pine|5.6|2.05|.36|88AD83|B98468|붉은 윗줄기·2개씩 나는 잎·불규칙한 수관
곰솔|Pinus thunbergii|pine|5.3|2.25|.28|709C80|827B70|검은 수피·굵은 가지·단단한 2엽 다발
잣나무|Pinus koraiensis|softpine|6.3|1.85|.22|81ACA0|9A8872|5엽 다발·긴 원뿔형 수관·큰 구과
섬잣나무|Pinus parviflora|softpine|5.1|2.05|.30|99BBB0|A2917B|짧은 5엽 다발·층진 넓은 수관
백송|Pinus bungeana|pine|5.0|1.85|.31|91AE86|D5CDB7|밝은 얼룩 수피·3엽 다발·갈라지는 줄기
리기다소나무|Pinus rigida|pine|5.5|1.8|.27|8CA876|9C8265|3엽 다발·거친 가지·줄기의 잎눈
테다소나무|Pinus taeda|longpine|6.7|1.9|.42|8DAD7E|A58A6F|긴 3엽 다발·곧고 높은 줄기
방크스소나무|Pinus banksiana|pine|4.8|1.7|.30|98AE85|A48E76|짧은 2엽 다발·불규칙한 가지·굽은 구과
구주소나무|Pinus sylvestris|pine|5.9|2.0|.40|9BB6A6|C9906D|주황빛 윗수피·2엽 다발·둥근 상부 수관
스트로브잣나무|Pinus strobus|softpine|6.5|1.95|.23|9CBAB2|A0917A|부드러운 5엽 다발·층진 가지·긴 구과
폰데로사소나무|Pinus ponderosa|longpine|7.1|2.05|.43|A0B580|B18B64|긴 2~3엽 다발·큰 수피 조각
로지폴소나무|Pinus contorta|narrowpine|6.8|1.3|.36|8DAA85|A88C71|가늘고 곧은 줄기·좁은 수관·2엽 다발
제프리소나무|Pinus jeffreyi|longpine|6.9|2.15|.35|9CB392|AD8B70|긴 3엽 다발·넓은 가지·큰 구과
라디아타소나무|Pinus radiata|pine|6.2|2.35|.31|8FB27C|A08B72|조밀하고 넓은 수관·3엽 다발
슈가파인|Pinus lambertiana|softpine|8.0|2.4|.33|94B7A0|AD927A|긴 수평 가지·5엽 다발·매달린 긴 구과
스톤파인|Pinus pinea|umbrella|5.5|2.75|.55|98B47D|BA9573|높은 줄기 위 넓고 평평한 우산형 수관
알레포소나무|Pinus halepensis|pine|5.1|2.1|.38|AFBC86|B69C80|성긴 밝은 수관·가느다란 2엽 다발
카나리아소나무|Pinus canariensis|longpine|6.8|2.1|.32|9FB889|B59A79|아래로 늘어지는 긴 3엽 다발
브리슬콘파인|Pinus longaeva|ancient|3.9|1.9|.22|9DAD86|C1A585|비틀린 고목 줄기·부분적으로 마른 가지·짧은 5엽 다발
무고소나무|Pinus mugo|shrubpine|2.1|2.0|.09|8CA77B|A79174|낮게 퍼지는 여러 줄기·짧은 2엽 다발
전나무|Abies holophylla|fir|6.8|1.8|.13|87A998|A18E7B|곧은 줄기·규칙적인 층·직립 구과
분비나무|Abies nephrolepis|fir|5.8|1.6|.15|91B4A4|AA9F8D|좁은 원뿔 수관·잎 뒷면의 밝은 띠
구상나무|Abies koreana|fir|4.7|1.7|.13|9FBEB0|AF9B89|조밀한 짧은 잎·보랏빛 직립 구과
일본전나무|Abies firma|fir|6.2|2.05|.17|86AD8B|A7937D|넓은 원뿔 수관·두꺼운 가지층
사할린전나무|Abies sachalinensis|fir|6.3|1.55|.14|91B6A8|B3A28F|가늘고 높은 수관·부드러운 납작한 잎
노르드만전나무|Abies nordmanniana|fir|6.2|2.0|.10|84A992|A89B8A|치밀하고 균형 잡힌 원뿔 수관
프레이저전나무|Abies fraseri|fir|5.3|1.55|.13|99B9AA|B0A18E|위로 향하는 끝가지·밝은 잎 뒷면
발삼전나무|Abies balsamea|fir|5.7|1.5|.13|8FB19D|AB9E8F|가늘고 뾰족한 수관·수평 잎 배열
콜로라도전나무|Abies concolor|fir|6.1|1.95|.14|B0C8BD|B2A490|긴 은녹색 잎·넓은 가지층
노블전나무|Abies procera|fir|6.7|1.85|.17|A7C2BA|AA9886|층이 뚜렷한 가지·청록 잎·큰 직립 구과
가문비나무|Picea jezoensis|spruce|6.4|1.85|.13|89AC9F|A18B75|원뿔형 수관·아래로 달린 구과
종비나무|Picea koraiensis|spruce|5.9|1.75|.15|87AA92|AB9278|가는 잔가지·조밀한 바늘잎
독일가문비나무|Picea abies|weepspruce|6.9|2.15|.12|87AB8C|B19A7B|아래로 늘어진 잔가지·긴 매달린 구과
은청가문비나무|Picea pungens|spruce|5.5|1.95|.10|A8C7CC|AF9A85|은청색 뾰족한 잎·촘촘한 원뿔형
시트카가문비나무|Picea sitchensis|spruce|7.5|2.25|.21|91B6AE|A79076|높은 줄기·넓은 하부 가지·회청빛 잎
흰가문비나무|Picea glauca|spruce|5.9|1.7|.13|A7C0AD|B09C85|회녹색 잎·규칙적인 원뿔 수관
검은가문비나무|Picea mariana|narrowspruce|5.7|1.15|.19|7FA396|AA9782|가는 탑형·짧은 가지·상부 구과
세르비아가문비나무|Picea omorika|narrowspruce|6.5|1.2|.15|93B9B0|A58E7A|매우 좁은 수관·올라가는 가지 끝
붉은가문비나무|Picea rubens|spruce|6.2|1.8|.16|90AB83|B18B74|붉은 갈색 수피·단정한 원뿔 수관
동양가문비나무|Picea orientalis|spruce|6.1|1.75|.12|81A68A|AC947C|매우 짧은 잎·치밀한 가지층
일본잎갈나무|Larix kaempferi|larch|6.1|1.9|.21|B0C891|B3A084|가벼운 잎 다발·층진 가지·짧은 구과
이깔나무|Larix olgensis|larch|6.3|1.7|.24|A7C58E|B19B7E|성긴 수관·곧은 줄기·부드러운 잎 다발
유럽잎갈나무|Larix decidua|larch|6.4|1.85|.20|B1C992|B39A7B|아래로 처진 잔가지·연녹색 잎 다발
시베리아잎갈나무|Larix sibirica|larch|5.9|1.65|.21|AEC58B|B39B7E|좁은 수관·짧은 잎 다발
미국잎갈나무|Larix laricina|larch|5.4|1.5|.19|A9C58D|AB927D|가늘고 성긴 가지·작은 구과
히말라야시다|Cedrus deodara|cedar|6.3|2.65|.16|A0BBA7|B29A80|아래로 처지는 수관 끝·넓은 가지층
레바논시다|Cedrus libani|flatcedar|5.6|2.85|.32|8EAC95|AD957B|굵은 수평 가지·평평한 성목 수관
아틀라스시다|Cedrus atlantica|cedar|6.0|2.4|.20|A4BFB7|AF977D|성긴 넓은 가지층·청록색 잎 다발
키프로스시다|Cedrus brevifolia|flatcedar|5.0|2.35|.28|9DB6A1|B39B80|짧은 잎 다발·넓게 퍼지는 가지
미송|Pseudotsuga menziesii|douglas|7.4|2.05|.23|94B39D|B69C7B|곧은 높은 줄기·3갈래 포가 있는 구과
솔송나무|Tsuga sieboldii|hemlock|5.8|2.0|.19|9BBCA3|B19A7D|수평으로 퍼지고 끝이 처지는 가지
캐나다솔송나무|Tsuga canadensis|hemlock|6.0|2.2|.15|A0BDA0|B09A80|섬세한 잎·처진 수관 끝·작은 구과
서부솔송나무|Tsuga heterophylla|hemlock|7.1|2.1|.20|9EBDA6|AD967D|길게 처진 꼭대기·가벼운 잔가지
산솔송나무|Tsuga mertensiana|hemlock|5.2|1.65|.16|ACBFB4|AA947F|청록빛 잎·불규칙한 산악 수관
금송|Sciadopitys verticillata|umbrellaneedles|4.8|1.75|.17|9FB582|B69B7A|가지 끝에 우산살처럼 모인 굵은 잎
편백|Chamaecyparis obtusa|fan|5.8|1.8|.12|9AB794|B69A7C|둥근 끝의 부채형 비늘잎 가지
화백|Chamaecyparis pisifera|fan|6.0|1.7|.15|A9C2B0|BA9D7B|가느다란 부채형 잔가지·처진 끝
측백나무|Platycladus orientalis|uprightfan|4.6|1.8|.08|A6BB8B|B79A77|세로로 선 부채형 가지·난형 수관
서양측백나무|Thuja occidentalis|fan|5.0|1.55|.08|A6BF96|B49A7D|촘촘한 부채형 잔가지·좁은 수관
나한백|Thujopsis dolabrata|fan|5.0|1.95|.10|9BB898|B99C7D|넓고 두꺼운 비늘잎 가지
향나무|Juniperus chinensis|juniper|4.3|1.9|.16|9AB5A4|B99D7D|비틀린 줄기·불규칙한 비늘잎 덩어리
노간주나무|Juniperus rigida|juniper|4.2|1.55|.18|A6B18A|B69B7B|뾰족한 잎·늘어진 끝가지
두송|Juniperus communis|shrubjuniper|2.8|1.4|.08|A3B9A4|B49A7C|낮은 여러 줄기·청록 잎·푸른 구과
연필향나무|Juniperus virginiana|columnjuniper|5.5|1.3|.12|9AB4A0|B59479|좁은 기둥형 수관·붉은 갈색 줄기
록키산향나무|Juniperus scopulorum|columnjuniper|5.0|1.2|.12|ACBEC0|B6997C|회청색 수관·조밀한 기둥형
메타세쿼이아|Metasequoia glyptostroboides|metasequoia|8.0|2.15|.18|AEC895|BC9477|마주나는 깃털형 잔가지·붉은 줄기
낙우송|Taxodium distichum|swamp|7.4|2.35|.18|B1C694|BA9B7B|깃털형 잎·넓은 밑동·습지형 기근
못낙우송|Taxodium ascendens|pondcypress|6.8|1.5|.19|A9BE8B|B59B7C|위로 선 가는 잎가지·좁은 수관
세쿼이아|Sequoia sempervirens|redwood|10.0|2.45|.26|9EB5A0|BE967D|키 큰 붉은 줄기·높은 수관·두꺼운 수피
자이언트세쿼이아|Sequoiadendron giganteum|giant|10.5|2.7|.17|A2BAA1|C69C7E|매우 굵고 넓은 밑동·뾰족한 수관
주목|Taxus cuspidata|yew|4.2|2.0|.15|8FA995|B68E77|납작한 잎·넓은 수관·붉은 가종피
눈주목|Taxus cuspidata var. nana|shrubyew|1.8|1.85|.08|9BB29B|B8977E|낮게 퍼지는 줄기·주목형 잎
비자나무|Torreya nucifera|torreya|4.7|2.0|.20|94AC8E|B39A7F|길고 끝이 뾰족한 잎·타원형 종자
개비자나무|Cephalotaxus harringtonia|cephalotaxus|2.9|1.8|.13|A2B79A|B59B7F|두 줄로 배열된 긴 잎·낮은 수관
나한송|Podocarpus macrophyllus|podocarp|4.3|1.75|.22|9EB499|B69D82|긴 띠 모양 잎·불규칙한 수관
아라우카리아|Araucaria heterophylla|norfolk|6.7|2.2|.18|A0B99D|B9A387|매우 규칙적인 수평 가지층
몽키퍼즐나무|Araucaria araucana|monkey|5.4|2.35|.21|A7B69A|B4A38D|굵고 뱀 같은 가지·겹쳐 붙은 삼각 잎
부냐파인|Araucaria bidwillii|bunya|6.2|2.35|.23|94AC8C|B7A083|둥근 윗수관·두꺼운 가지·큰 구과
울레미소나무|Wollemia nobilis|wollemi|6.2|1.8|.20|ACC1A2|B29A83|길쭉한 평면 잎가지·울퉁불퉁한 수피
카우리|Agathis australis|kauri|7.6|2.8|.48|A9BD9D|BEB29C|곧고 굵은 밝은 줄기·성목의 둥근 수관
삼나무|Cryptomeria japonica|cryptomeria|7.0|1.8|.13|98B29A|BF987A|첨탑형 수관·굽은 송곳형 잎
대만삼|Taiwania cryptomerioides|taiwania|8.2|2.15|.19|9FB9A7|C09B80|높은 첨탑·늘어진 잔가지·붉은 줄기
수송|Glyptostrobus pensilis|glypto|6.0|1.9|.17|B1C69B|B99C81|습지형 넓은 밑동·가벼운 잎가지
금전송|Pseudolarix amabilis|goldenlarch|5.7|2.25|.23|B7CC91|B59C80|넓게 퍼지는 가지·로제트형 잎 다발
칠레측백|Fitzroya cupressoides|fitzroya|8.0|1.95|.21|9EBBB0|C09D81|높고 가는 줄기·비늘잎 잔가지'''

DECIDUOUS={'larch','metasequoia','swamp','pondcypress','glypto','goldenlarch'}

def catalog():
    result=[]
    for i,line in enumerate(DATA.splitlines(),1):
        name,latin,style,h,r,clear,leaf,bark,feature=line.split('|')
        slug=latin.lower().replace(' var. ','-var-').replace(' ','-').replace('.','')
        result.append(dict(number=i,koreanName=name,scientificName=latin,slug=slug,
            groupNumber=(i-1)//5+1,group=GROUPS[(i-1)//5],architecture=style,
            height=float(h),radius=float(r),clear=float(clear),leafColor=leaf,barkColor=bark,
            signature=feature,deciduous=style in DECIDUOUS,
            taxonRank='variety' if 'var.' in latin else 'species'))
    assert len(result)==85 and len({r['slug'] for r in result})==85
    return result
