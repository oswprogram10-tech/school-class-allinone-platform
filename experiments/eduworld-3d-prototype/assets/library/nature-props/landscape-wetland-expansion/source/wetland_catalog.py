"""Research and asset catalogue: grasses, graminoids, waterside and aquatic taxa.

Scientific names are identification keys, including common horticultural synonyms.
Game heights are art direction, never horticultural planting measurements.
"""
import re,hashlib

SOURCES={
'G':{'title':'RHS ornamental grasses selection','url':'https://www.rhs.org.uk/plants/types/grasses/ornamental/selection'},
'M':{'title':'Missouri Botanical Garden Plant Finder','url':'https://www.missouribotanicalgarden.org/PlantFinder/PlantFinderListResults.aspx?basic=0'},
'R':{'title':'RHS pond plant types','url':'https://www.rhs.org.uk/ponds/pond-plants'},
'F':{'title':'UF/IFAS aquatic plant identification cards bibliography','url':'https://apirs.plants.ifas.ufl.edu/entries/349426/'},
'O':{'title':'UF/IFAS Lake Okeechobee aquatic plant guide bibliography','url':'https://apirs.plants.ifas.ufl.edu/entries/357394/'},
'D':{'title':'Wisconsin DNR wetland ecology','url':'https://dnr.wisconsin.gov/topic/wetlands/ecology'},
'S':{'title':'UF/IFAS indexed submerged-plant research','url':'https://apirs.plants.ifas.ufl.edu/entries/342922/'},
'N':{'title':'NC State Extension Plant Toolbox','url':'https://plants.ces.ncsu.edu/'},
'T':{'title':'Tropica aquatic plant profiles','url':'https://tropica.com/en/plants/'},
}
GROUPS=['관상·초원 벼과','잔디·사구·곡류 벼과','사초·골풀·방동사니','갈대·정수식물','습지·물가 초화','부엽·부유식물','침수·수중식물']
# name | scientific | visual form | nominal game height | source class
DATA=[
'''억새|Miscanthus sinensis|plume|1.2|G
물억새|Miscanthus sacchariflorus|plume|1.3|G
큰억새|Miscanthus floridulus|plume|1.7|M
네팔억새|Miscanthus nepalensis|droop-panicle|1.0|G
자이언트미스칸투스|Miscanthus x giganteus|plume|1.9|G
칼라마그로스티스 브라키트리카|Calamagrostis brachytricha|plume|.9|G
칼라마그로스티스 아쿠티플로라|Calamagrostis x acutiflora|upright-panicle|1.1|G
칼라마그로스티스 에피게이오스|Calamagrostis epigejos|upright-panicle|1.0|M
수크령|Cenchrus alopecuroides|bottlebrush|.65|G
퍼플파운틴그라스|Cenchrus setaceus|bottlebrush|.85|G
오리엔탈파운틴그라스|Cenchrus orientalis|bottlebrush|.65|G
페더톱그라스|Cenchrus longisetus|bottlebrush|.5|G
멕시칸페더그라스|Nassella tenuissima|hair|.5|G
자이언트페더그라스|Stipa gigantea|airy|1.2|G
스티파 카필라타|Stipa capillata|awned|.7|M
스티파 페나타|Stipa pennata|awned|.6|M
아크나테룸 칼라마그로스티스|Achnatherum calamagrostis|plume|.7|G
블루오트그라스|Helictotrichon sempervirens|airy|.55|G
데샴프시아 세스피토사|Deschampsia cespitosa|airy|.8|G
웨이비헤어그라스|Avenella flexuosa|hair|.45|G
몰리니아 카이룰레아|Molinia caerulea|airy|.8|G
스위치그라스|Panicum virgatum|airy|1.0|G
비치패니컴|Panicum amarum|airy|.85|M
패니컴 콜로라툼|Panicum coloratum|airy|.9|M
리틀블루스템|Schizachyrium scoparium|raceme|.7|G
빅블루스템|Andropogon gerardii|fingers|1.2|M
브룸세지|Andropogon virginicus|raceme|.75|M
인디언그라스|Sorghastrum nutans|plume|1.1|M
블루그라마|Bouteloua gracilis|eyelash|.4|G
사이드오츠그라마|Bouteloua curtipendula|side-oats|.55|M
핑크뮬리|Muhlenbergia capillaris|pink-cloud|.7|G
디어그라스|Muhlenbergia rigens|airy|.85|M
파인뮬리|Muhlenbergia dubia|airy|.65|M
퍼플러브그라스|Eragrostis spectabilis|pink-cloud|.45|M
위핑러브그라스|Eragrostis curvula|droop-panicle|.75|G
샌드러브그라스|Eragrostis trichodes|airy|.7|M
프레리드롭시드|Sporobolus heterolepis|airy|.55|G
알칼리사카톤|Sporobolus airoides|airy|.85|M
자이언트사카톤|Sporobolus wrightii|plume|1.4|M
블루페스큐|Festuca glauca|tuft|.25|G
곰털풀|Festuca gautieri|tuft|.18|M
양김의털|Festuca ovina|tuft|.25|M
팜파스그라스|Cortaderia selloana|pampas|1.6|G
핑크팜파스|Cortaderia jubata|pampas|1.6|M
띠|Imperata cylindrica|silky-spike|.65|G
방울새풀|Briza media|quaking|.45|G
큰방울새풀|Briza maxima|quaking|.5|M
노던시로츠|Chasmanthium latifolium|flat-oats|.65|G
멜리카 우니플로라|Melica uniflora|sparse-grains|.4|G
멜리카 실리아타|Melica ciliata|silky-spike|.6|M
블루무어그라스|Sesleria caerulea|tuft|.25|G
오텀무어그라스|Sesleria autumnalis|tuft|.35|G
향기풀|Anthoxanthum odoratum|grain-spike|.4|M
큰조아재비|Phleum pratense|cylinder-spike|.65|M
메도폭스테일|Alopecurus pratensis|cylinder-spike|.6|M
오리새|Dactylis glomerata|cluster-panicle|.6|M
흰털새|Holcus lanatus|soft-panicle|.55|M
에어라 카리오필레아|Aira caryophyllea|hair|.25|M
키큰개보리|Arrhenatherum elatius|grain-panicle|.75|M
코엘레리아 마크란타|Koeleria macrantha|compact-spike|.45|M
하코네풀|Hakonechloa macra|cascade|.3|G
밀리움 에푸숨|Milium effusum|airy|.65|G
페전트테일그라스|Anemanthele lessoniana|cascade|.6|G
레몬그라스|Cymbopogon citratus|wide-tuft|.7|M
시트로넬라그라스|Cymbopogon nardus|wide-tuft|.85|M
베티베르|Chrysopogon zizanioides|upright-panicle|1.0|M''',
'''켄터키블루그라스|Poa pratensis|lawn-panicle|.14|M
러프블루그라스|Poa trivialis|lawn-panicle|.15|M
새포아풀|Poa annua|lawn-panicle|.11|M
크리핑벤트그래스|Agrostis stolonifera|lawn|.09|G
콜로니얼벤트그래스|Agrostis capillaris|lawn-panicle|.12|M
들잔디|Zoysia japonica|lawn|.08|M
금잔디|Zoysia matrella|lawn|.07|M
비단잔디형|Zoysia pacifica|lawn|.045|M
버뮤다그라스|Cynodon dactylon|fingers|.12|M
버펄로그라스|Bouteloua dactyloides|lawn|.10|M
센티피드그라스|Eremochloa ophiuroides|lawn|.09|M
세인트오거스틴그라스|Stenotaphrum secundatum|wide-lawn|.12|M
바히아그라스|Paspalum notatum|fork-spike|.22|M
시쇼어패스팔럼|Paspalum vaginatum|fork-spike|.15|M
큰참새피|Paspalum dilatatum|fingers|.4|M
물참새피|Paspalum distichum|fork-spike|.25|F
톨페스큐|Lolium arundinaceum|grain-panicle|.3|M
페레니얼라이그라스|Lolium perenne|grain-spike|.24|M
이탈리안라이그라스|Lolium multiflorum|grain-spike|.4|M
레드페스큐|Festuca rubra|tuft|.2|M
캐나다야생호밀|Elymus canadensis|awned|.75|M
블루휘트그라스|Elymus magellanicus|tuft|.25|G
라임그라스|Leymus arenarius|wide-tuft|.65|G
유럽사구풀|Ammophila arenaria|upright-panicle|.65|M
미국사구풀|Ammophila breviligulata|upright-panicle|.65|M
스무스코드그라스|Sporobolus alterniflorus|side-oats|.9|D
커먼코드그라스|Sporobolus anglicus|side-oats|.85|D
강아지풀|Setaria viridis|bottlebrush|.4|M
금강아지풀|Setaria pumila|bottlebrush|.4|M
가을강아지풀|Setaria faberi|droop-bottlebrush|.55|M
조|Setaria italica|droop-bottlebrush|.65|M
기장|Panicum miliaceum|grain-panicle|.6|M
개기장|Panicum bisulcatum|airy|.5|M
미국개기장|Panicum dichotomiflorum|airy|.6|M
위치그라스|Panicum capillare|airy|.4|M
벼|Oryza sativa|rice|.65|M
밀|Triticum aestivum|wheat|.65|M
보리|Hordeum vulgare|barley|.65|M
귀리|Avena sativa|grain-panicle|.65|M
호밀|Secale cereale|awned|.8|M
수수|Sorghum bicolor|sorghum|.95|M
옥수수|Zea mays|maize|1.2|M
사탕수수|Saccharum officinarum|cane|1.6|M
테프|Eragrostis tef|airy|.55|M
돌피|Echinochloa crus-galli|cluster-panicle|.65|M
피|Echinochloa esculenta|cluster-panicle|.65|M
바랭이|Digitaria ciliaris|fingers|.25|M
왕바랭이|Eleusine indica|fingers|.3|M''',
'''모로우사초|Carex morrowii|sedge|.28|G
오시멘시스사초|Carex oshimensis|sedge|.24|G
카렉스 코니카|Carex conica|sedge|.16|G
펜실베이니아사초|Carex pensylvanica|sedge|.18|M
카렉스 디불사|Carex divulsa|sedge|.3|M
블루세지|Carex flacca|sedge|.25|M
카렉스 락시쿨미스|Carex laxiculmis|sedge|.25|M
뉴질랜드헤어세지|Carex comans|hair-sedge|.3|G
오렌지세지|Carex testacea|hair-sedge|.35|M
레더리프세지|Carex buchananii|hair-sedge|.35|M
위핑브라운세지|Carex flagellifera|hair-sedge|.35|M
팜세지|Carex muskingumensis|palm-sedge|.5|G
그레이세지|Carex grayi|star-sedge|.5|M
터석세지|Carex elata|sedge|.6|R
위핑세지|Carex pendula|droop-sedge|.65|R
사이퍼러스세지|Carex pseudocyperus|droop-sedge|.55|R
터석사초|Carex stricta|sedge|.55|D
프린지세지|Carex crinita|droop-sedge|.6|D
폭스세지|Carex vulpinoidea|sedge|.5|M
홉세지|Carex lupulina|star-sedge|.5|D
레서폰드세지|Carex acutiformis|sedge|.65|M
그레이터폰드세지|Carex riparia|sedge|.7|M
블랙세지|Carex nigra|sedge|.35|M
카네이션세지|Carex panicea|sedge|.3|M
블래더세지|Carex vesicaria|sedge|.55|D
보틀세지|Carex rostrata|sedge|.6|D
브룸세지 카렉스|Carex scoparia|sedge|.4|M
체로키세지|Carex cherokeensis|sedge|.4|M
애팔래치안세지|Carex appalachica|hair-sedge|.25|M
아이보리세지|Carex eburnea|hair-sedge|.2|M
플랜테인세지|Carex plantaginea|wide-sedge|.3|M
대사초|Carex siderosticta|wide-sedge|.24|M
골풀|Juncus effusus|rush|.5|R
하드러시|Juncus inflexus|rush|.5|R
캘리포니아그레이러시|Juncus patens|rush|.45|M
길골풀형|Juncus tenuis|rush|.22|M
칼잎골풀|Juncus ensifolius|flat-rush|.3|M
마디골풀|Juncus articulatus|rush|.35|M
샤프플라워러시|Juncus acutiflorus|rush|.55|M
애기골풀형|Juncus bufonius|rush|.13|M
스파이니러시|Juncus acutus|rush|.7|M
시러시|Juncus maritimus|rush|.65|M
블랙니들러시|Juncus roemerianus|rush|.75|D
오크러시|Luzula sylvatica|woodrush|.35|G
스노이우드러시|Luzula nivea|white-woodrush|.4|M
털꿩의밥형|Luzula pilosa|woodrush|.25|M
루줄라 루줄로이데스|Luzula luzuloides|woodrush|.35|M
커먼코튼그라스|Eriophorum angustifolium|cotton|.45|M
터석코튼그라스|Eriophorum vaginatum|cotton|.35|M
브로드리프코튼그라스|Eriophorum latifolium|cotton|.45|M
우드클럽러시|Scirpus sylvaticus|bulrush|.65|D
울그라스|Scirpus cyperinus|bulrush|.8|D
큰고랭이형|Schoenoplectus lacustris|bulrush|.95|R
송이고랭이형|Schoenoplectus tabernaemontani|bulrush|.85|R
하드스템불러시|Schoenoplectus acutus|bulrush|1.0|D
세모고랭이형|Schoenoplectus pungens|bulrush|.65|D
캘리포니아불러시|Schoenoplectus californicus|bulrush|1.1|O
매자기형|Bolboschoenus maritimus|bulrush|.65|M
리버불러시|Bolboschoenus fluviatilis|bulrush|.85|D
파피루스|Cyperus papyrus|papyrus|1.1|N
키페루스 알테르니폴리우스|Cyperus alternifolius|umbrella|.75|M
우산방동사니|Cyperus involucratus|umbrella|.85|M
드워프파피루스|Cyperus haspan|papyrus|.4|M
키페루스 디푸수스|Cyperus diffusus|umbrella|.45|M
기름골|Cyperus esculentus|umbrella|.4|M
향부자|Cyperus rotundus|umbrella|.35|M
네모골형|Eleocharis palustris|spikerush|.5|D
쇠털골형|Eleocharis acicularis|hairgrass|.12|R
드워프헤어그라스|Eleocharis parvula|hairgrass|.07|T
올방개|Eleocharis dulcis|spikerush|.65|M
몬테비데오스파이크러시|Eleocharis montevidensis|spikerush|.45|M''',
'''갈대|Phragmites australis|reed|1.35|F
달뿌리풀|Phragmites japonicus|reed|1.25|N
남방갈대|Phragmites karka|reed|1.5|M
큰갈대|Arundo donax|giant-reed|1.8|G
줄|Zizania latifolia|rice-reed|1.1|F
북미야생벼|Zizania palustris|rice-reed|1.2|M
물패니컴|Panicum hemitomon|reed|.9|O
토피도그라스|Panicum repens|reed|.65|F
리드스위트그라스|Glyceria maxima|reed|.9|R
떠다니는스위트그라스|Glyceria fluitans|floating-grass|.35|M
갈풀|Phalaris arundinacea|reed|.8|R
히메나크네 암플렉시카울리스|Hymenachne amplexicaulis|reed|.9|O
부들|Typha orientalis|cattail|1.0|N
애기부들|Typha angustifolia|cattail|.95|R
큰부들|Typha latifolia|cattail|1.1|F
꼬마부들|Typha minima|cattail|.45|R
락스만부들|Typha laxmannii|cattail|.65|R
흑삼릉|Sparganium erectum|bur-reed|.8|M
가느다란흑삼릉형|Sparganium emersum|bur-reed|.55|D
대형흑삼릉|Sparganium eurycarpum|bur-reed|.85|F
쇠뜨기|Equisetum arvense|horsetail|.4|N
속새|Equisetum hyemale|horsetail|.75|F
물속새형|Equisetum fluviatile|horsetail|.65|D
큰속새형|Equisetum telmateia|horsetail|.9|M
쇠뜨기말|Hippuris vulgaris|mare-tail|.35|R
석창포|Acorus gramineus|sweetflag|.25|R
창포|Acorus calamus|sweetflag|.65|R
노랑꽃창포|Iris pseudacorus|water-iris|.75|R
제비붓꽃|Iris laevigata|water-iris|.55|R
버지니아붓꽃|Iris virginica|water-iris|.6|F
북미블루플래그|Iris versicolor|water-iris|.55|M
부토무스|Butomus umbellatus|flowering-rush|.65|R
물옥잠형|Monochoria korsakowii|pickerel|.4|N
물달개비|Monochoria vaginalis|pickerel|.25|N
폰테데리아|Pontederia cordata|pickerel|.65|R
폰테데리아 란세올라타|Pontederia lancifolia|pickerel|.75|M''',
'''질경이택사|Alisma plantago-aquatica|water-plantain|.65|R
택사|Alisma canaliculatum|water-plantain|.55|N
피침형택사|Alisma lanceolatum|water-plantain|.55|M
벗풀|Sagittaria sagittifolia|arrowhead|.65|R
보풀|Sagittaria aginashi|arrowhead|.6|N
브로드리프애로헤드|Sagittaria latifolia|arrowhead|.65|F
란스리프애로헤드|Sagittaria lancifolia|arrowhead|.85|O
실잎사기타리아|Sagittaria subulata|ribbon|.2|T
황금곤봉|Orontium aquaticum|golden-club|.3|R
칼라팔루스트리스|Calla palustris|bog-arum|.25|R
물파초|Lysichiton camtschatcensis|bog-arum|.5|R
서양물파초|Lysichiton americanus|bog-arum|.65|M
물칸나|Thalia dealbata|thalia|.95|R
탈리아 게니쿨라타|Thalia geniculata|thalia|1.15|M
삼백초|Saururus chinensis|lizard-tail|.45|N
북미삼백초|Saururus cernuus|lizard-tail|.4|R
조름나물|Menyanthes trifoliata|bogbean|.25|R
물망초|Myosotis scorpioides|blue-stars|.22|R
물박하|Mentha aquatica|mint|.4|R
큰바늘꽃|Epilobium hirsutum|pink-stars|.7|M
부처꽃|Lythrum salicaria|loosestrife|.75|M
동의나물|Caltha palustris|yellow-cup|.3|R
대형노랑미나리아재비|Ranunculus lingua|yellow-cup|.7|R
가는미나리아재비|Ranunculus flammula|yellow-cup|.3|R
브룩라임|Veronica beccabunga|blue-stars|.2|R
물양귀비|Hydrocleys nymphoides|water-poppy|.12|N
황금버튼|Cotula coronopifolia|gold-buttons|.18|R
메도우스위트|Filipendula ulmaria|cream-panicle|.75|M
습지아스클레피아스|Asclepias incarnata|pink-umbel|.65|M
그린애로아룸|Peltandra virginica|bog-arum|.55|N
물냉이|Nasturtium officinale|white-stars|.2|M
물미나리|Oenanthe javanica|white-umbel|.35|N
미꾸리낚시형 물여뀌|Persicaria amphibia|pink-spike|.25|M
워터스프라이트|Ceratopteris thalictroides|water-fern|.35|T
워터호손|Aponogeton distachyos|water-hawthorn|.08|R''',
'''연꽃|Nelumbo nucifera|lotus|.65|N
노랑연꽃|Nelumbo lutea|lotus|.6|F
수련|Nymphaea tetragona|waterlily|.12|R
흰수련|Nymphaea alba|waterlily|.16|R
향수련|Nymphaea odorata|waterlily|.13|O
청수련|Nymphaea caerulea|waterlily|.18|N
별수련|Nymphaea nouchali|waterlily|.15|N
열대백수련|Nymphaea lotus|waterlily|.17|N
멕시코노랑수련|Nymphaea mexicana|waterlily|.13|N
노랑개연꽃|Nuphar lutea|spatterdock|.16|F
왜개연꽃형|Nuphar japonica|spatterdock|.13|M
빅토리아수련|Victoria amazonica|victoria|.17|N
빅토리아 크루지아나|Victoria cruziana|victoria|.17|N
가시연꽃|Euryale ferox|prickly-pad|.12|N
노랑어리연꽃|Nymphoides peltata|fringed-water|.08|N
어리연꽃|Nymphoides indica|fringed-water|.07|F
바나나플랜트|Nymphoides aquatica|banana-plant|.08|O
흰꽃어리연형|Nymphoides cristata|fringed-water|.07|O
마름|Trapa natans|water-chestnut|.06|M
자라마름|Hydrocharis morsus-ranae|frogbit|.055|R
남미개구리밥|Limnobium laevigatum|frogbit|.06|N
미국개구리밥|Limnobium spongia|frogbit|.06|O
생이가래|Salvinia natans|salvinia|.035|N
미니생이가래|Salvinia minima|salvinia|.03|O
대형생이가래|Salvinia molesta|salvinia|.055|N
물개구리밥|Azolla pinnata|azolla|.035|N
아졸라 카롤리니아나|Azolla caroliniana|azolla|.03|O
좀개구리밥|Lemna minor|duckweed|.018|N
개구리밥|Spirodela polyrhiza|duckweed|.025|N
분개구리밥|Wolffia globosa|watermeal|.012|N
워터레터스|Pistia stratiotes|water-lettuce|.14|O
부레옥잠|Pontederia crassipes|water-hyacinth|.25|O
워터솔저|Stratiotes aloides|water-soldier|.16|R
순채|Brasenia schreberi|watershield|.055|N
네가래|Marsilea quadrifolia|water-clover|.08|N
유럽피막이풀|Hydrocotyle vulgaris|pennywort|.12|N
브라질페니워트|Hydrocotyle leucocephala|pennywort|.16|T''',
'''검정말|Hydrilla verticillata|whorled|.65|S
붕어마름|Ceratophyllum demersum|hornwort|.65|R
연한붕어마름|Ceratophyllum submersum|hornwort|.55|R
캐나다검정말|Elodea canadensis|whorled|.5|S
누탈검정말|Elodea nuttallii|whorled|.45|M
아나카리스|Egeria densa|whorled|.65|S
물수세미|Myriophyllum spicatum|feather-whorl|.65|R
북방물수세미|Myriophyllum sibiricum|feather-whorl|.6|S
층층물수세미|Myriophyllum verticillatum|feather-whorl|.6|R
이형물수세미|Myriophyllum heterophyllum|feather-whorl|.6|F
앵무새깃털수초|Myriophyllum aquaticum|feather-whorl|.45|F
어항마름|Cabomba caroliniana|fanwort|.55|S
붉은카봄바|Cabomba furcata|fanwort|.55|T
나사말|Vallisneria asiatica|ribbon|.65|N
미국나사말|Vallisneria americana|ribbon|.75|S
스트레이트발리스네리아|Vallisneria spiralis|ribbon|.65|T
넓은잎가래|Potamogeton amplifolius|pondweed|.65|M
일리노이가래|Potamogeton illinoensis|pondweed|.6|O
말즘|Potamogeton crispus|wavy-pondweed|.55|R
대가래|Potamogeton perfoliatus|clasp-pondweed|.6|S
민가래형|Potamogeton pusillus|fine-pondweed|.45|S
잎자루가래형|Potamogeton nodosus|pondweed|.55|M
뜬잎가래|Potamogeton natans|pondweed|.6|M
가늘잎가래형|Potamogeton gramineus|pondweed|.5|M
편평줄기가래|Potamogeton zosteriformis|fine-pondweed|.5|M
빗잎가래|Stuckenia pectinata|fine-pondweed|.55|R
큰톱말|Najas marina|naiad|.45|S
좀나자스|Najas minor|naiad|.35|M
과달루페나자스|Najas guadalupensis|naiad|.45|O
가는잎나자스|Najas flexilis|naiad|.4|M
뿔말|Zannichellia palustris|fine-pondweed|.3|S
줄말|Ruppia maritima|ribbon|.4|M
물별이끼|Callitriche stagnalis|starwort|.25|M
가을물별이끼형|Callitriche hermaphroditica|starwort|.3|R
물바이올렛|Hottonia palustris|water-violet|.35|R
매화마름류|Ranunculus aquatilis|water-crowfoot|.25|R
통발|Utricularia vulgaris|bladderwort|.4|R
남방통발형|Utricularia australis|bladderwort|.4|M
풍선통발|Utricularia inflata|float-bladderwort|.25|N
버드나무이끼|Fontinalis antipyretica|aquatic-moss|.16|R
자바모스|Taxiphyllum barbieri|aquatic-moss|.1|T
자바펀|Microsorum pteropus|java-fern|.25|T
아누비아스 바르테리|Anubias barteri|anubias|.22|T
아누비아스 아프젤리|Anubias afzelii|anubias|.35|T
아마존소드|Echinodorus grisebachii|sword-rosette|.5|T
멜론소드|Echinodorus cordifolius|sword-rosette|.5|T
크립토코리네 웬드티|Cryptocoryne wendtii|crinkled-rosette|.22|T
크립토코리네 운둘라타|Cryptocoryne undulata|crinkled-rosette|.25|T
크립토코리네 크리스파툴라|Cryptocoryne crispatula|crinkled-rosette|.45|T
아포노게톤 울바세우스|Aponogeton ulvaceus|wavy-rosette|.5|T
레이스플랜트|Aponogeton madagascariensis|lattice-rosette|.4|T
하이그로필라 폴리스페르마|Hygrophila polysperma|opposite-stem|.45|T
워터위스테리아|Hygrophila difformis|divided-stem|.5|T
루드위지아 레펜스|Ludwigia repens|red-stem|.4|T
로탈라 로툰디폴리아|Rotala rotundifolia|red-stem|.4|T
바코파 카롤리니아나|Bacopa caroliniana|opposite-stem|.35|T
리므노필라 세실리플로라|Limnophila sessiliflora|feather-whorl|.45|T
포고스테몬 스텔라투스|Pogostemon stellatus|needle-whorl|.45|T
하이그로리자|Hygroryza aristata|floating-grass|.18|T'''
]

EXTRA_GROUPS=['대나무','야자수','버드나무','관목','생울타리','바위','암석 군집','그루터기','쓰러진 고목']
EXTRA_NAMES=[
['왕대형 대나무','검은 줄기 대나무','황금 줄기 대나무','굵은 마디 군생죽','가는 줄기 분수형 대나무','넓은 잎 사사 군락'],
['굽은 코코넛야자','카나리아대추야자','키 큰 부채야자','털줄기 종려나무','매끈한 왕야자','다줄기 난쟁이야자'],
['긴 수양버들','넓은 수관 흰버드나무','꼬불꼬불 용버들','무늬잎 소형 버들','봄꽃 버들','낮은 자주버들'],
['둥근 회양목','넓게 핀 수국 관목','아치 가지 개나리','층층 잎 남천','낮은 원뿔 향나무','넓은 꽃 철쭉'],
['낮은 직선 생울타리','높은 직선 생울타리','ㄱ자 모서리 생울타리','T자 연결 생울타리','완만한 곡선 생울타리','통로 아치 생울타리'],
['둥근 화강암','각진 현무암','층리 사암','밝은 석회암','얇은 점판암','주상절리 바위','매끈한 강바위','밝은 석영맥 바위','이끼 낀 바위','갈라진 쌍둥이 바위','선반형 바위','해안 풍화 바위'],
['삼각 바위 군집','긴 바위 띠','큰돌과 잔돌','층층 바위 더미','현무암 기둥 군집','강가 자갈 군집','모래빛 암석 지대','이끼 바위 모임','쌍봉 바위 군집','완만한 반원 군집','편평한 징검돌 모임','낮은 너럭바위 군집'],
['낮고 넓은 절단 그루터기','높은 절단 그루터기','쌍줄기 그루터기','속 빈 그루터기','뿌리 넓은 그루터기','비스듬한 절단면','톱니처럼 부러진 밑동','곁가지 남은 밑동','작은 새순 그루터기','이끼 낀 밑동','불규칙한 고목 밑동','편평한 오래된 그루터기'],
['곧은 쓰러진 통나무','굽은 고목','Y자 갈라진 고목','속 빈 쓰러진 고목','짧은 쪼개진 통나무','긴 가지 고목','뿌리 붙은 쓰러진 나무','껍질 벗겨진 나무','이끼 덮인 쓰러진 나무','가지 두 개 남은 고목','가느다란 유목','두 토막 붙은 고목']]

def catalog():
    rows=[]
    for g,block in enumerate(DATA):
        for line in block.splitlines():
            name,sci,form,h,src=line.split('|');seed=int.from_bytes(hashlib.sha256(sci.encode()).digest()[:4],'little')
            rows.append({'number':len(rows)+1,'koreanName':name,'scientificName':sci,'group':GROUPS[g],
                'groupNumber':g+1,'kind':'plant','form':form,'height':float(h),'seed':seed,'variantCount':2,
                'slug':re.sub('[^a-z0-9]+','-',sci.lower()).strip('-'),'source':SOURCES[src],
                'sourceScope':'분류·생육형 참고 자료; 개별 실측·재배 적합성 검증을 뜻하지 않음',
                'placement':'water-surface' if g==5 or form in('floating-grass','water-poppy','water-hawthorn') else 'underwater-root' if g==6 else 'ground-root'})
    assert len({x['scientificName'] for x in rows})==len(rows)
    n=len(rows)
    for g,names in enumerate(EXTRA_NAMES):
        for i,name in enumerate(names):
            rows.append({'number':len(rows)+1,'koreanName':name,'scientificName':'designed landscape asset',
                'group':EXTRA_GROUPS[g],'groupNumber':8+g,'kind':'extra','form':['bamboo','palm','willow','shrub','hedge','rock','rock-cluster','stump','fallen-log'][g],
                'designIndex':i,'variantCount':1,'seed':9011+g*311+i*73,'height':1.,
                'slug':f"{['bamboo','palm','willow','shrub','hedge','rock','rock-cluster','stump','fallen-log'][g]}-{i+1:02d}",
                'placement':'ground-root','sourceScope':'게임용 독자 조형'} )
    return rows

if __name__=='__main__':
    import json
    r=catalog();print(json.dumps({'plantTypes':sum(x['kind']=='plant' for x in r),'extras':sum(x['kind']=='extra' for x in r),'assets':sum(x['variantCount'] for x in r)}))
