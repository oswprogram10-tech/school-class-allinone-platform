"""Exact 130 broadleaf entries from the earlier user-visible list.

Species identities annotate stylized game models, not measured botanical specimens.
Some entries are varieties or hybrids; rank and original Korean names are retained.
"""
GROUPS=['국내 참나무','해외 참나무','단풍나무 A','단풍나무 B','자작나무','서어나무','오리나무','느릅나무','느티·팽나무 계열','물푸레나무','버드나무','포플러·사시나무','피나무','목련','벚나무','과수 A','과수 B','견과·열매 나무','꽃이 돋보이는 나무','관상 열매 나무','콩과 나무','상록 참나무·밤나무 계열','녹나무 계열','상록 관상수','개성 있는 낙엽수','열대·아열대 나무']
# Korean|scientific name|height in game units|crown radius|visual signature
DATA='''상수리나무|Quercus acutissima|6.2|2.5|길고 톱니 있는 잎·굵은 가지·도토리
굴참나무|Quercus variabilis|6.3|2.6|두꺼운 코르크 수피·좁은 잎·도토리
신갈나무|Quercus mongolica|5.7|2.6|넓고 둥글게 갈라진 잎·퍼지는 가지
떡갈나무|Quercus dentata|5.4|2.7|매우 큰 둥근 갈래 잎·굵은 가지
졸참나무|Quercus serrata|6.0|2.4|작은 톱니 잎·둥근 수관
화이트오크|Quercus alba|6.6|2.9|둥근 잎 갈래·넓고 묵직한 수관
레드오크|Quercus rubra|6.8|2.7|끝이 뾰족한 잎 갈래·곧은 줄기
핀오크|Quercus palustris|6.6|2.1|깊게 갈라진 잎·아래로 향하는 하부 가지
스칼렛오크|Quercus coccinea|6.0|2.3|깊은 잎 갈래·열린 가지 구조
코르크참나무|Quercus suber|5.6|2.7|두껍고 갈라진 수피·작고 두꺼운 잎
단풍나무|Acer palmatum|4.8|2.5|가늘게 갈라진 손바닥형 잎·우산형 수관
당단풍나무|Acer pseudosieboldianum|4.7|2.4|여러 갈래 잎·갈라지는 줄기
고로쇠나무|Acer pictum subsp. mono|6.2|2.5|큰 손바닥형 잎·넓은 수관
복자기|Acer triflorum|5.1|2.1|세 장의 작은 잎·벗겨지는 갈색 수피
신나무|Acer tataricum subsp. ginnala|4.1|2.2|세 갈래 잎·낮게 갈라지는 수형
중국단풍|Acer buergerianum|5.3|2.2|세 갈래의 단정한 잎·둥근 수관
설탕단풍|Acer saccharum|6.5|2.7|넓은 5갈래 잎·높은 둥근 수관
은단풍|Acer saccharinum|6.7|2.8|깊은 잎 갈래·밝은 잎 뒷면
노르웨이단풍|Acer platanoides|6.5|2.7|큰 뾰족한 잎·치밀한 수관
복장나무|Acer mandshuricum|5.7|2.2|세 장으로 나뉜 잎·가늘고 열린 가지
자작나무|Betula platyphylla|6.2|1.9|흰 수피·가는 잔가지·삼각형 잎
거제수나무|Betula costata|6.8|2.0|밝은 황갈색 수피·가로로 벗겨지는 껍질
사스래나무|Betula ermanii|5.5|2.0|회백색 수피·불규칙한 산악 수형
박달나무|Betula schmidtii|6.1|2.0|짙고 단단한 수피·작은 타원형 잎
물박달나무|Betula dahurica|5.9|2.1|갈라져 벗겨지는 수피·열린 가지
서어나무|Carpinus laxiflora|5.8|2.4|근육처럼 굴곡진 줄기·촘촘한 잎
개서어나무|Carpinus tschonoskii|6.0|2.3|회색 굴곡 줄기·정돈된 수관
까치박달|Carpinus cordata|5.4|2.3|큰 심장형 잎·늘어진 열매차례
소사나무|Carpinus turczaninovii|3.9|2.0|작은 잎·낮게 갈라지는 섬 수형
유럽서어나무|Carpinus betulus|6.3|2.5|세로로 굴곡진 줄기·치밀한 난형 수관
오리나무|Alnus japonica|6.1|2.0|곧은 줄기·작은 솔방울형 열매
물오리나무|Alnus hirsuta|5.8|2.2|둥근 잎·물가의 열린 수관
사방오리나무|Alnus firma|5.6|2.0|길쭉한 톱니 잎·가벼운 가지
두메오리나무|Alnus maximowiczii|3.4|2.0|낮은 여러 줄기·넓은 잎
좀사방오리나무|Alnus pendula|3.8|2.1|가는 가지·매달린 작은 열매차례
느릅나무|Ulmus davidiana var. japonica|6.5|2.8|위로 퍼지는 가지·넓은 그늘
참느릅나무|Ulmus parvifolia|5.7|2.6|작은 잎·얼룩지며 벗겨지는 수피
당느릅나무|Ulmus davidiana|5.8|2.4|넓은 타원형 잎·잔가지가 많은 수관
비술나무|Ulmus pumila|6.0|2.5|작은 잎·불규칙한 넓은 수관
미국느릅나무|Ulmus americana|7.1|3.0|꽃병처럼 위로 벌어지는 굵은 가지
느티나무|Zelkova serrata|6.6|3.2|낮게 갈라지는 굵은 가지·아주 넓은 그늘
팽나무|Celtis sinensis|6.2|3.0|넓게 퍼지는 수관·회색 줄기
푸조나무|Aphananthe aspera|6.8|2.8|키 큰 줄기·거친 톱니 잎
검팽나무|Celtis choseniana|5.8|2.6|굵은 가지·비대칭 타원형 잎
풍게나무|Celtis jessoensis|5.9|2.5|난형 잎·가벼운 잔가지
물푸레나무|Fraxinus rhynchophylla|6.1|2.4|깃꼴겹잎·밝은 줄기 무늬
들메나무|Fraxinus mandshurica|6.9|2.6|많은 작은 잎·곧고 큰 줄기
쇠물푸레나무|Fraxinus sieboldiana|4.0|2.0|작은 겹잎·가벼운 수관
구주물푸레나무|Fraxinus excelsior|6.8|2.7|큰 깃꼴겹잎·높게 퍼지는 가지
미국물푸레나무|Fraxinus americana|6.9|2.6|밝은 잎 뒷면·정돈된 가지
버드나무|Salix koreensis|5.5|2.4|좁은 잎·물가의 열린 가지
수양버들|Salix babylonica|5.8|3.0|길게 드리운 가지·넓은 커튼형 수관
왕버들|Salix chaenomeloides|6.7|3.0|아주 굵은 줄기·넓은 수관
능수버들|Salix pseudolasiogyne|5.7|2.9|아래로 늘어지는 가는 가지·좁은 잎
갯버들|Salix gracilistyla|2.2|1.6|물가의 여러 줄기·은빛 꽃눈
사시나무|Populus davidiana|6.5|2.1|둥근 잎·밝은 줄기·높은 수관
은사시나무|Populus x tomentiglandulosa|6.7|2.0|밝은 잎 뒷면·회백색 줄기
황철나무|Populus maximowiczii|7.0|2.2|곧은 큰 줄기·넓은 난형 잎
양버들|Populus nigra var. italica|7.1|.95|하늘로 길게 솟는 좁은 기둥형 수관
미루나무|Populus deltoides|7.0|2.5|삼각형 잎·높고 넓은 수관
피나무|Tilia amurensis|6.0|2.5|심장형 잎·부드러운 둥근 수관
찰피나무|Tilia mandshurica|6.2|2.5|큰 심장형 잎·밝은 잎 뒷면
보리자나무|Tilia miqueliana|5.7|2.3|심장형 잎·늘어진 꽃과 포엽
염주나무|Tilia megaphylla|5.9|2.4|크고 넓은 잎·높은 수관
미국피나무|Tilia americana|6.8|2.8|아주 큰 심장형 잎·넓은 그늘
목련|Magnolia kobus|4.7|2.2|가지 끝의 흰 꽃·열린 수형
백목련|Magnolia denudata|4.8|2.3|큰 흰 잔 모양 꽃·굵은 가지
자목련|Magnolia liliiflora|3.1|2.0|보라색 잔 모양 꽃·낮은 여러 줄기
일본목련|Magnolia obovata|5.6|2.2|매우 큰 잎·크림색 꽃
태산목|Magnolia grandiflora|6.0|2.4|큰 상록 잎·두꺼운 수관·흰 꽃
벚나무|Prunus serrulata var. spontanea|5.1|2.6|연분홍 꽃구름·가로 무늬 수피
산벚나무|Prunus sargentii|5.7|2.5|옅은 분홍 꽃·열린 넓은 수관
왕벚나무|Prunus x yedoensis|5.4|3.0|넓게 퍼진 가지·풍성한 연분홍 꽃
올벚나무|Prunus spachiana|4.7|2.3|작은 옅은 꽃·섬세한 가지
개벚나무|Prunus verecunda|5.4|2.4|흰 꽃·넓은 잎·갈라진 가지
사과나무|Malus domestica|3.4|2.0|낮게 벌어진 가지·붉은 사과
배나무|Pyrus pyrifolia|3.7|2.2|넓은 가지·둥근 황갈색 배
복사나무|Prunus persica|3.3|1.9|가느다란 잎·복숭아 열매
자두나무|Prunus salicina|3.5|1.9|타원형 잎·붉은 자두
살구나무|Prunus armeniaca|3.6|2.0|둥근 잎·주황색 살구
감나무|Diospyros kaki|4.4|2.3|큰 타원형 잎·주황색 감과 꽃받침
무화과나무|Ficus carica|3.2|2.2|크고 갈라진 잎·작은 무화과
대추나무|Ziziphus jujuba|3.7|1.9|작은 잎·성긴 가지·붉은 대추
석류나무|Punica granatum|2.9|1.8|가는 여러 줄기·왕관 모양 꽃받침의 열매
비파나무|Eriobotrya japonica|4.2|2.1|긴 두꺼운 잎·노란 열매송이
밤나무|Castanea crenata|5.9|2.7|긴 톱니 잎·가시 있는 밤송이
호두나무|Juglans regia|5.8|2.6|큰 깃꼴겹잎·둥근 풋호두
가래나무|Juglans mandshurica|6.3|2.6|긴 깃꼴겹잎·타원형 열매
굴피나무|Platycarya strobilacea|4.9|2.2|깃꼴겹잎·솔방울 같은 열매차례
중국굴피나무|Pterocarya stenoptera|6.1|2.8|넓은 수관·늘어진 날개 열매차례
이팝나무|Chionanthus retusus|4.9|2.5|쌀알 같은 가는 흰 꽃·넓은 수관
산딸나무|Cornus kousa|4.4|2.4|수평 가지층·네 장의 흰 포엽
때죽나무|Styrax japonicus|4.3|2.2|가지 아래로 달린 흰 종 모양 꽃
쪽동백나무|Styrax obassia|4.9|2.2|큰 둥근 잎·늘어진 흰 꽃차례
노각나무|Stewartia koreana|4.8|2.1|얼룩 수피·노란 중심의 흰 꽃
마가목|Sorbus commixta|4.5|2.0|깃꼴겹잎·붉은 열매송이
팥배나무|Sorbus alnifolia|5.4|2.3|톱니 있는 단엽·작은 붉은 열매
윤노리나무|Pourthiaea villosa|3.3|1.9|작은 타원형 잎·붉은 열매송이
모과나무|Pseudocydonia sinensis|4.1|2.0|얼룩 수피·큰 노란 모과
아그배나무|Malus sieboldii|3.8|2.1|작은 잎·작은 사과 같은 열매
회화나무|Styphnolobium japonicum|6.0|2.7|깃꼴겹잎·구슬처럼 잘록한 꼬투리
아까시나무|Robinia pseudoacacia|5.9|2.4|작은 타원형 겹잎·늘어진 흰 꽃
자귀나무|Albizia julibrissin|4.7|3.0|우산형 가지·섬세한 겹잎·분홍 꽃
주엽나무|Gleditsia japonica|5.7|2.4|작은 겹잎·긴 꼬투리·가시
조각자나무|Gleditsia sinensis|5.5|2.3|굵은 가시·큰 긴 꼬투리
가시나무|Quercus myrsinifolia|5.9|2.5|좁고 두꺼운 상록 잎·치밀한 수관
참가시나무|Quercus salicina|6.0|2.4|긴 상록 잎·높은 수관
붉가시나무|Quercus acuta|6.1|2.5|두꺼운 상록 잎·둥근 수관
종가시나무|Quercus glauca|5.8|2.5|밝은 잎 뒷면·촘촘한 수관
구실잣밤나무|Castanopsis sieboldii|6.0|2.8|큰 상록 수관·작은 견과
녹나무|Cinnamomum camphora|6.4|3.0|굵게 갈라진 줄기·둥근 상록 수관
생달나무|Cinnamomum yabunikkei|5.7|2.3|윤기 있는 타원형 잎·높은 수관
후박나무|Machilus thunbergii|5.9|2.6|두꺼운 큰 잎·둥글고 치밀한 수관
센달나무|Machilus japonica|5.6|2.3|길쭉한 잎·곧은 상록 수형
육박나무|Actinodaphne lancifolia|5.5|2.3|긴 잎·얼룩 수피·상록 수관
동백나무|Camellia japonica|3.1|1.8|두꺼운 상록 잎·붉은 꽃
애기동백나무|Camellia sasanqua|2.8|1.7|작은 상록 잎·분홍 꽃
사철나무|Euonymus japonicus|2.6|1.6|작은 상록 잎·조밀한 여러 줄기
먼나무|Ilex rotunda|4.6|2.2|둥근 상록 수관·붉은 열매송이
감탕나무|Ilex integra|4.7|2.2|두꺼운 상록 잎·붉은 열매
계수나무|Cercidiphyllum japonicum|5.8|2.4|심장형 잎·여러 개의 곧은 줄기
백합나무|Liriodendron tulipifera|7.0|2.4|끝이 잘린 듯한 4갈래 잎·곧은 줄기
칠엽수|Aesculus turbinata|6.0|2.6|손바닥형 겹잎·위로 선 흰 꽃차례
양버즘나무|Platanus x hispanica|7.0|3.0|큰 갈래 잎·얼룩 수피·둥근 열매
미국풍나무|Liquidambar styraciflua|6.4|2.3|별 모양 잎·뾰족한 둥근 열매
바오바브나무|Adansonia digitata|7.2|3.3|물병처럼 부푼 굵은 줄기·위쪽의 넓은 가지
망고나무|Mangifera indica|5.1|2.8|길고 늘어진 잎·노란 망고
아보카도나무|Persea americana|5.0|2.5|큰 타원형 잎·녹색 배 모양 열매
인도고무나무|Ficus elastica|5.9|2.7|크고 두꺼운 잎·굵은 줄기·일부 공중뿌리
자카란다|Jacaranda mimosifolia|5.7|2.9|섬세한 겹잎·보라색 꽃구름'''

ARCH=['oak','oak','maple','maple','birch','hornbeam','alder','vase','shade','ash','willow','poplar','linden','magnolia','cherry','orchard','orchard','nut','flowering','berries','legume','evergreen','laurel','ornamental','specimen','tropical']
LEAVES=['toothed','oak-lobed','palmate','palmate','toothed','toothed','oval','toothed','toothed','compound','lance','round','heart','large-oval','toothed','oval','oval','compound','oval','oval','compound','lance','oval','oval','heart','large-oval']
BARK=['A68A70','AA9177','B29A81','AF967E','DFD5BB','ABA18B','B09D81','AA947B','A6947C','B9AB91','AA9675','CCC6AB','B5A188','B5A28D','B59B91','B59D7E','B6A17D','AB957A','B6A28B','B39B80','B49C7C','A18C72','B1A08B','B5A18A','B9A58A','B3A28E']
EVERGREEN=set([10,70,85,*range(106,121),127,128,129])

def catalog():
    result=[]
    for i,line in enumerate(DATA.splitlines(),1):
        name,latin,h,r,signature=line.split('|');g=(i-1)//5
        slug=latin.lower().replace(' x ','-x-').replace(' var. ','-var-').replace(' subsp. ','-subsp-').replace(' ','-').replace('.','')
        style=ARCH[g];leaf=LEAVES[g];bark=BARK[g]
        if i in(3,4,6):leaf='oak-rounded'
        if i in(7,8,9):leaf='oak-pointed'
        if i in(1,2,5,10):leaf='toothed'
        if i in(14,20):leaf='trifoliate'
        if i in(15,16):leaf='trident'
        if i==18:leaf='deep-palmate'
        if i==21:bark='DDDCCB'
        if i==22:bark='D5C5A4'
        if i==23:bark='D5D0BA'
        if i==24:bark='9E9687'
        if i==25:bark='B5A18A'
        if i in(28,61,62,63,64,65,80,121):leaf='heart'
        if i in(34,35,55,68,84,116,117,118):style='shrub'
        if i in(52,54):style='weeping'
        if i==53:style='veteran-willow'
        if i==59:style='columnar'
        if i in(56,57,60):leaf='triangle'
        if i in(69,70,85,129):leaf='large-oval'
        if i==78:leaf='lance'
        if i==82:leaf='fig-lobed'
        if i==86:leaf='toothed'
        if i==92:style='tiered'
        if i==96:leaf='compound'
        if i==103:style='umbrella';leaf='bipinnate'
        if i==122:style='tulip';leaf='tulip'
        if i==123:leaf='palmate-compound'
        if i==124:leaf='palmate'
        if i==125:leaf='star'
        if i==126:style='baobab';leaf='palmate-compound'
        if i==127:style='mango';leaf='lance'
        if i==128:style='avocado'
        if i==129:style='rubber'
        if i==130:style='jacaranda';leaf='bipinnate'
        leafcolor=['92B285','9AB88C','9AB795','A2BE9C','A5BF9D'][g%5]
        if i in EVERGREEN:leafcolor='87AB90'
        result.append(dict(number=i,koreanName=name,scientificName=latin,slug=slug,groupNumber=g+1,group=GROUPS[g],
            architecture=style,height=float(h),radius=float(r),leafType=leaf,barkColor=bark,leafColor=leafcolor,signature=signature,
            deciduous=i not in EVERGREEN,taxonRank='hybrid' if ' x ' in latin else 'subspecies' if 'subsp.' in latin else 'variety' if 'var.' in latin else 'species'))
    assert len(result)==130 and len({s['slug'] for s in result})==130
    assert [s['number'] for s in result]==list(range(1,131))
    return result
