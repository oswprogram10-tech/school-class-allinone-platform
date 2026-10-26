# EduWorld 꽃·지피식물 351종류 × 2변형

- 원 목록 361항목 전체를 원 목록 대조표에 보존했습니다. 정확히 같은 학명 10항목은 합쳐 351종류, GLB 702개입니다.
- 종·변종·교잡종·원예형·포괄적인 그룹이 섞여 있어 351개의 독립적인 생물학적 종이라는 뜻은 아닙니다.
- 원 목록의 잘못된 국명은 학명을 기준으로 수정했습니다. 기존 이름으로도 갤러리 검색이 됩니다.
- 세덤류·수선화류·장미류·습지사초 등 포괄 항목은 modeledTaxon의 대표 형태를 선택했습니다.
- 001 기본 개화·군락, 002 넓게 퍼진 비대칭 군락: 뿌리/줄기/가지/잎·꽃의 개수와 위치, 실제 크기가 달라집니다.
- 밝고 불투명한 저폴리곤 PBR·정점 색상. 외부 이미지 텍스처나 타사 메시가 없습니다.
- 원점은 바닥 경계 중앙, +Y 위, +Z 앞입니다. planting-origin과 각 root 노드가 GLB에 포함됩니다.
- 높이·폭은 기존 EduWorld 게임 단위 수치입니다. 미터 환산은 하지 않았습니다. 1.8 단위 기준 막대와 동일 축척 이미지를 제공합니다.
- 꽃은 잎보다 위쪽·바깥쪽에 배치하고 미리보기는 깊이 버퍼로 렌더링합니다. 잎에 가려지는 안쪽 면은 자연스러운 기하 가림을 따릅니다.
- 종별 형태를 단순화한 정적인 게임 장식입니다. 표본 동정 정확도·게임 실행 성능·계절/바람 애니메이션은 별도입니다.
- 물가형도 물 표면 메시를 포함하지 않습니다. 수생형은 planting-origin을 호스트 물 높이에 맞추세요.
- 권장 충돌은 기본 꺼짐이며 게임에서 필요한 상호작용 트리거를 연결합니다.

삼각형 합계 3,363,990; GLB 합계 408.92 MiB.

## 파일

종류별 폴더마다 GLB 2개, PNG 2개, 사양 JSON 2개. CSV·통합 manifest·원 목록 대조표·59개 비교 시트·동일 축척·검사 기록·제작 소스 포함.

## 재생성

`python -u work/build_flowers.py --workers 3`; Python 3 / NumPy / Pillow 필요. 소스 폴더 안 파일을 프로젝트 work에 배치합니다.

## 참고

- https://www.nature.go.kr/kpni/index.do
- https://www.rhs.org.uk/plants/search-results
- https://www.rhs.org.uk/plants/types/perennials/for-borders
- https://www.rhs.org.uk/plants/types/bulbs/planting
- https://extension.colostate.edu/resource/ground-cover-plants/
- https://extension.umd.edu/resource/groundcovers
- https://plants.ces.ncsu.edu/plants/galium-odoratum/
- 참고 자료의 사진·메시를 재배포하지 않습니다.

## 유형

|번호|이름|원 학명/원예군|제작 대상|
|---:|---|---|---|
|1|백일홍|Zinnia elegans|Zinnia elegans|
|2|코스모스|Cosmos bipinnatus|Cosmos bipinnatus|
|3|황화코스모스|Cosmos sulphureus|Cosmos sulphureus|
|4|아프리칸메리골드|Tagetes erecta|Tagetes erecta|
|5|프렌치메리골드|Tagetes patula|Tagetes patula|
|6|해바라기|Helianthus annuus|Helianthus annuus|
|7|페튜니아|Petunia x atkinsiana|Petunia x atkinsiana|
|8|밀리언벨·칼리브라코아|Calibrachoa x hybrida|Calibrachoa x hybrida|
|9|팬지|Viola x wittrockiana|Viola x wittrockiana|
|10|비올라|Viola cornuta|Viola cornuta|
|11|금어초|Antirrhinum majus|Antirrhinum majus|
|12|아프리칸봉선화|Impatiens walleriana|Impatiens walleriana|
|13|뉴기니봉선화|Impatiens hawkeri|Impatiens hawkeri|
|14|봉선화|Impatiens balsamina|Impatiens balsamina|
|15|사계베고니아|Begonia Semperflorens-Cultorum Group|Begonia Semperflorens-Cultorum Group|
|16|맨드라미 볏형|Celosia argentea var cristata|Celosia argentea var cristata|
|17|깃털맨드라미|Celosia argentea var plumosa|Celosia argentea var plumosa|
|18|천일홍|Gomphrena globosa|Gomphrena globosa|
|19|샐비어|Salvia splendens|Salvia splendens|
|20|버베나|Verbena x hybrida|Verbena x hybrida|
|21|스위트앨리섬|Lobularia maritima|Lobularia maritima|
|22|로벨리아|Lobelia erinus|Lobelia erinus|
|23|금잔화|Calendula officinalis|Calendula officinalis|
|24|수레국화|Centaurea cyanus|Centaurea cyanus|
|25|개양귀비|Papaver rhoeas|Papaver rhoeas|
|26|캘리포니아양귀비|Eschscholzia californica|Eschscholzia californica|
|27|흑종초|Nigella damascena|Nigella damascena|
|28|델피니움 일년초|Consolida ajacis|Consolida ajacis|
|29|스위트피|Lathyrus odoratus|Lathyrus odoratus|
|30|한련화|Tropaeolum majus|Tropaeolum majus|
|31|채송화|Portulaca grandiflora|Portulaca grandiflora|
|32|분꽃|Mirabilis jalapa|Mirabilis jalapa|
|33|풍접초|Cleome hassleriana|Cleome hassleriana|
|34|아게라툼|Ageratum houstonianum|Ageratum houstonianum|
|35|꽃담배|Nicotiana alata|Nicotiana alata|
|36|드럼몬드플록스|Phlox drummondii|Phlox drummondii|
|37|클라키아|Clarkia amoena|Clarkia amoena|
|38|일년생 안개초|Gypsophila elegans|Gypsophila elegans|
|39|아프리칸데이지|Osteospermum ecklonis|Osteospermum ecklonis|
|40|가자니아|Gazania rigens|Gazania rigens|
|41|꽃쑥갓|Glebionis coronaria|Glebionis coronaria|
|42|스카비오사|Scabiosa atropurpurea|Scabiosa atropurpurea|
|43|라바테라|Lavatera trimestris|Lavatera trimestris|
|44|꼬리맨드라미|Amaranthus caudatus|Amaranthus caudatus|
|45|리시안셔스|Eustoma grandiflorum|Eustoma grandiflorum|
|46|토레니아|Torenia fournieri|Torenia fournieri|
|47|네메시아|Nemesia strumosa|Nemesia strumosa|
|48|디아시아|Diascia barberae|Diascia barberae|
|49|작약|Paeonia lactiflora|Paeonia lactiflora|
|50|달리아|Dahlia pinnata|Dahlia pinnata|
|51|국화|Chrysanthemum morifolium|Chrysanthemum morifolium|
|52|자주천인국|Echinacea purpurea|Echinacea purpurea|
|53|에키네시아 팔리다|Echinacea pallida|Echinacea pallida|
|54|원추천인국|Rudbeckia fulgida|Rudbeckia fulgida|
|55|루드베키아|Rudbeckia hirta|Rudbeckia hirta|
|56|큰금계국|Coreopsis lanceolata|Coreopsis lanceolata|
|57|실금계국|Coreopsis verticillata|Coreopsis verticillata|
|58|천인국|Gaillardia aristata|Gaillardia aristata|
|59|샤스타데이지|Leucanthemum x superbum|Leucanthemum x superbum|
|60|헬레니움|Helenium autumnale|Helenium autumnale|
|61|다년생해바라기|Helianthus x multiflorus|Helianthus x multiflorus|
|62|뉴잉글랜드아스터|Symphyotrichum novae-angliae|Symphyotrichum novae-angliae|
|63|뉴욕아스터|Symphyotrichum novi-belgii|Symphyotrichum novi-belgii|
|64|알프스아스터|Aster alpinus|Aster alpinus|
|65|플록스|Phlox paniculata|Phlox paniculata|
|66|꽃잔디|Phlox subulata|Phlox subulata|
|67|숲플록스|Phlox divaricata|Phlox divaricata|
|68|수염패랭이꽃|Dianthus barbatus|Dianthus barbatus|
|69|카네이션|Dianthus caryophyllus|Dianthus caryophyllus|
|70|비단패랭이꽃|Dianthus plumarius|Dianthus plumarius|
|71|서양톱풀|Achillea millefolium|Achillea millefolium|
|72|잉글리시라벤더|Lavandula angustifolia|Lavandula angustifolia|
|73|숙근샐비어|Salvia nemorosa|Salvia nemorosa|
|74|블루샐비어|Salvia farinacea|Salvia farinacea|
|75|가을세이지|Salvia greggii|Salvia greggii|
|76|네페타|Nepeta x faassenii|Nepeta x faassenii|
|77|베르가못|Monarda didyma|Monarda didyma|
|78|펜스테몬|Penstemon digitalis|Penstemon digitalis|
|79|델피니움|Delphinium elatum|Delphinium elatum|
|80|루핀|Lupinus polyphyllus|Lupinus polyphyllus|
|81|접시꽃|Alcea rosea|Alcea rosea|
|82|디기탈리스|Digitalis purpurea|Digitalis purpurea|
|83|매발톱|Aquilegia vulgaris|Aquilegia vulgaris|
|84|금낭화|Lamprocapnos spectabilis|Lamprocapnos spectabilis|
|85|아스틸베|Astilbe chinensis|Astilbe chinensis|
|86|비비추|Hosta sieboldiana|Hosta sieboldiana|
|87|붉은바위취·휴케라|Heuchera sanguinea|Heuchera sanguinea|
|88|헬레보루스|Helleborus orientalis|Helleborus orientalis|
|89|프리뮬라|Primula vulgaris|Primula vulgaris|
|90|일본앵초|Primula japonica|Primula japonica|
|91|피빛쥐손이풀|Geranium sanguineum|Geranium sanguineum|
|92|게라늄 마크로리줌|Geranium macrorrhizum|Geranium macrorrhizum|
|93|복숭아잎초롱꽃|Campanula persicifolia|Campanula persicifolia|
|94|카르파티아초롱꽃|Campanula carpatica|Campanula carpatica|
|95|캄파눌라|Campanula lactiflora|Campanula lactiflora|
|96|꼬리풀|Veronica spicata|Veronica spicata|
|97|리아트리스|Liatris spicata|Liatris spicata|
|98|도라지|Platycodon grandiflorus|Platycodon grandiflorus|
|99|미국부용|Hibiscus moscheutos|Hibiscus moscheutos|
|100|가을바람꽃|Anemone hupehensis|Anemone hupehensis|
|101|자주달개비|Tradescantia x andersoniana|Tradescantia x andersoniana|
|102|인디고|Baptisia australis|Baptisia australis|
|103|나비꽃·버터플라이위드|Asclepias tuberosa|Asclepias tuberosa|
|104|자주등골나물|Eupatorium purpureum|Eupatorium purpureum|
|105|리구라리아|Ligularia dentata|Ligularia dentata|
|106|트리키르티스 히르타|Tricyrtis hirta|Tricyrtis hirta|
|107|트롤리우스|Trollius chinensis|Trollius chinensis|
|108|베르게니아|Bergenia cordifolia|Bergenia cordifolia|
|109|브루네라|Brunnera macrophylla|Brunnera macrophylla|
|110|풀모나리아 사카라타|Pulmonaria saccharata|Pulmonaria saccharata|
|111|칠레뱀무|Geum chiloense|Geum chiloense|
|112|아스트란티아|Astrantia major|Astrantia major|
|113|알케밀라|Alchemilla mollis|Alchemilla mollis|
|114|메도스위트|Filipendula ulmaria|Filipendula ulmaria|
|115|에린지움|Eryngium planum|Eryngium planum|
|116|트리토마|Kniphofia uvaria|Kniphofia uvaria|
|117|붉은로벨리아|Lobelia cardinalis|Lobelia cardinalis|
|118|스토크시아|Stokesia laevis|Stokesia laevis|
|119|도로니쿰|Doronicum orientale|Doronicum orientale|
|120|큰달맞이꽃류 대표형|Oenothera spp.|Oenothera glazioviana|
|121|튤립|Tulipa gesneriana|Tulipa gesneriana|
|122|수선화류 대표형|Narcissus spp.|Narcissus pseudonarcissus|
|123|히아신스|Hyacinthus orientalis|Hyacinthus orientalis|
|124|크로커스|Crocus vernus|Crocus vernus|
|125|무스카리|Muscari armeniacum|Muscari armeniacum|
|126|알리움|Allium giganteum|Allium giganteum|
|127|스노드롭|Galanthus nivalis|Galanthus nivalis|
|128|시베리아무릇|Scilla siberica|Scilla siberica|
|129|키오노독사 루실리아이|Chionodoxa luciliae|Chionodoxa luciliae|
|130|왕관패모|Fritillaria imperialis|Fritillaria imperialis|
|131|그물무늬붓꽃|Iris reticulata|Iris reticulata|
|132|아네모네|Anemone blanda|Anemone blanda|
|133|라넌큘러스|Ranunculus asiaticus|Ranunculus asiaticus|
|134|참나리|Lilium lancifolium|Lilium lancifolium|
|135|아시아틱 백합 원예군|Lilium hybrids|Lilium Asiatic hybrid group|
|136|글라디올러스|Gladiolus x hortulanus|Gladiolus x hortulanus|
|137|프리지아|Freesia refracta|Freesia refracta|
|138|크로코스미아|Crocosmia x crocosmiiflora|Crocosmia x crocosmiiflora|
|139|칸나|Canna indica|Canna indica|
|140|흰꽃나도샤프란|Zephyranthes candida|Zephyranthes candida|
|141|아마릴리스|Amaryllis belladonna|Amaryllis belladonna|
|142|히페아스트룸 원예군|Hippeastrum hybrids|Hippeastrum hybrid group|
|143|네리네|Nerine bowdenii|Nerine bowdenii|
|144|콜키쿰|Colchicum autumnale|Colchicum autumnale|
|145|시클라멘|Cyclamen coum|Cyclamen coum|
|146|여름눈꽃|Leucojum aestivum|Leucojum aestivum|
|147|익시아|Ixia maculata|Ixia maculata|
|148|스파락시스|Sparaxis tricolor|Sparaxis tricolor|
|149|타이거플라워|Tigridia pavonia|Tigridia pavonia|
|150|오니소갈룸|Ornithogalum umbellatum|Ornithogalum umbellatum|
|151|얼레지|Erythronium japonicum|Erythronium japonicum|
|152|카마시아|Camassia quamash|Camassia quamash|
|153|블루벨|Hyacinthoides non-scripta|Hyacinthoides non-scripta|
|154|코리달리스|Corydalis solida|Corydalis solida|
|155|복수초류|Eranthis hyemalis|Eranthis hyemalis|
|156|아룸|Arum italicum|Arum italicum|
|157|칼라|Zantedeschia aethiopica|Zantedeschia aethiopica|
|158|깽깽이풀|Jeffersonia dubia|Jeffersonia dubia|
|159|복수초|Adonis amurensis|Adonis amurensis|
|160|노루귀|Hepatica asiatica|Hepatica asiatica|
|161|할미꽃|Pulsatilla koreana|Pulsatilla koreana|
|162|매발톱|Aquilegia buergeriana var oxysepala|Aquilegia buergeriana var oxysepala|
|163|꿩의바람꽃|Anemone raddeana|Anemone raddeana|
|164|산괴불주머니|Corydalis speciosa|Corydalis speciosa|
|165|현호색|Corydalis remota|Corydalis remota|
|166|제비꽃|Viola mandshurica|Viola mandshurica|
|167|고깔제비꽃|Viola rossii|Viola rossii|
|168|앵초|Primula sieboldii|Primula sieboldii|
|169|은방울꽃|Convallaria keiskei|Convallaria keiskei|
|170|둥굴레|Polygonatum odoratum|Polygonatum odoratum|
|171|초롱꽃|Campanula punctata|Campanula punctata|
|172|섬초롱꽃|Campanula takesimana|Campanula takesimana|
|173|벌개미취|Aster koraiensis|Aster koraiensis|
|174|쑥부쟁이|Aster yomena|Aster yomena|
|175|구절초|Dendranthema zawadskii var latilobum|Dendranthema zawadskii var latilobum|
|176|감국|Chrysanthemum indicum|Chrysanthemum indicum|
|177|산국|Chrysanthemum boreale|Chrysanthemum boreale|
|178|마타리|Patrinia scabiosifolia|Patrinia scabiosifolia|
|179|뚝갈|Patrinia villosa|Patrinia villosa|
|180|용담|Gentiana scabra|Gentiana scabra|
|181|큰구슬붕이|Gentiana zollingeri|Gentiana zollingeri|
|182|원추리|Hemerocallis fulva|Hemerocallis fulva|
|183|골잎원추리|Hemerocallis dumortieri|Hemerocallis dumortieri|
|184|붓꽃|Iris sanguinea|Iris sanguinea|
|185|꽃창포|Iris ensata|Iris ensata|
|186|노랑붓꽃|Iris koreana|Iris koreana|
|187|패랭이꽃|Dianthus chinensis|Dianthus chinensis|
|188|술패랭이꽃|Dianthus superbus var longicalycinus|Dianthus superbus var longicalycinus|
|189|털중나리|Lilium amabile|Lilium amabile|
|190|하늘말나리|Lilium tsingtauense|Lilium tsingtauense|
|191|솔나리|Lilium cernuum|Lilium cernuum|
|192|기린초|Phedimus aizoon|Phedimus aizoon|
|193|섬기린초|Phedimus takesimensis|Phedimus takesimensis|
|194|바위취|Saxifraga stolonifera|Saxifraga stolonifera|
|195|동의나물|Caltha palustris|Caltha palustris|
|196|터리풀|Filipendula glaberrima|Filipendula glaberrima|
|197|오이풀|Sanguisorba officinalis|Sanguisorba officinalis|
|198|숫잔대|Lobelia sessilifolia|Lobelia sessilifolia|
|199|금꿩의다리|Thalictrum rochebrunianum|Thalictrum rochebrunianum|
|200|투구꽃|Aconitum jaluense|Aconitum jaluense|
|201|왜솜다리|Leontopodium japonicum|Leontopodium japonicum|
|202|제비동자꽃|Lychnis wilfordii|Lychnis wilfordii|
|203|장미 원예군|Rosa spp.|Rosa Hybrid Tea Group|
|204|해당화|Rosa rugosa|Rosa rugosa|
|205|수국|Hydrangea macrophylla|Hydrangea macrophylla|
|206|나무수국|Hydrangea paniculata|Hydrangea paniculata|
|207|미국수국|Hydrangea arborescens|Hydrangea arborescens|
|208|철쭉|Rhododendron schlippenbachii|Rhododendron schlippenbachii|
|209|산철쭉|Rhododendron yedoense var poukhanense|Rhododendron yedoense var poukhanense|
|210|영산홍류|Rhododendron simsii|Rhododendron simsii|
|211|라일락|Syringa vulgaris|Syringa vulgaris|
|212|개나리|Forsythia koreana|Forsythia koreana|
|213|조팝나무|Spiraea prunifolia|Spiraea prunifolia|
|214|일본조팝나무|Spiraea japonica|Spiraea japonica|
|215|병꽃나무|Weigela florida|Weigela florida|
|216|빈도리|Deutzia crenata|Deutzia crenata|
|217|고광나무|Philadelphus schrenkii|Philadelphus schrenkii|
|218|분꽃나무|Viburnum carlesii|Viburnum carlesii|
|219|유럽불두화 원예형|Viburnum opulus cultivars|Viburnum opulus Roseum|
|220|부들레야|Buddleja davidii|Buddleja davidii|
|221|황매화|Kerria japonica|Kerria japonica|
|222|동백나무|Camellia japonica|Camellia japonica|
|223|치자나무|Gardenia jasminoides|Gardenia jasminoides|
|224|서향|Daphne odora|Daphne odora|
|225|무궁화|Hibiscus syriacus|Hibiscus syriacus|
|226|꽃댕강나무|Abelia x grandiflora|Abelia x grandiflora|
|227|명자나무|Chaenomeles speciosa|Chaenomeles speciosa|
|228|지면플록스|Phlox stolonifera|Phlox stolonifera|
|229|이베리스|Iberis sempervirens|Iberis sempervirens|
|230|애기패랭이꽃|Dianthus deltoides|Dianthus deltoides|
|231|아르메리아 마리티마|Armeria maritima|Armeria maritima|
|232|백리향|Thymus serpyllum|Thymus serpyllum|
|233|크리핑타임|Thymus praecox|Thymus praecox|
|234|사포나리아|Saponaria ocymoides|Saponaria ocymoides|
|235|땅채송화|Sedum oryzifolium|Sedum oryzifolium|
|236|세덤류 대표형|Sedum spp.|Sedum sexangulare|
|237|땅채송화 비슷한 세덤|Sedum acre|Sedum acre|
|238|흰세덤|Sedum album|Sedum album|
|239|돌나물|Sedum sarmentosum|Sedum sarmentosum|
|240|바위기린초류|Phedimus spurius|Phedimus spurius|
|241|송엽국|Delosperma cooperi|Delosperma cooperi|
|242|노랑송엽국|Delosperma nubigenum|Delosperma nubigenum|
|243|바위알리섬|Aurinia saxatilis|Aurinia saxatilis|
|244|산알리섬|Alyssum montanum|Alyssum montanum|
|245|아라비스 카우카시카|Arabis caucasica|Arabis caucasica|
|246|아우브리에타|Aubrieta deltoidea|Aubrieta deltoidea|
|247|세라스티움 토멘토숨|Cerastium tomentosum|Cerastium tomentosum|
|248|산벼랑꽃|Arenaria montana|Arenaria montana|
|249|아나사이클루스|Anacyclus pyrethrum var depressus|Anacyclus pyrethrum var depressus|
|250|안테나리아|Antennaria dioica|Antennaria dioica|
|251|양털톱풀|Achillea tomentosa|Achillea tomentosa|
|252|크리핑포텐틸라|Potentilla neumanniana|Potentilla neumanniana|
|253|회색쥐손이풀|Geranium cinereum|Geranium cinereum|
|254|달마티아쥐손이풀|Geranium dalmaticum|Geranium dalmaticum|
|255|에리게론 카르빈스키아누스|Erigeron karvinskianus|Erigeron karvinskianus|
|256|포복꼬리풀|Veronica prostrata|Veronica prostrata|
|257|마주스|Mazus reptans|Mazus reptans|
|258|별꽃잔디|Isotoma fluviatilis|Isotoma fluviatilis|
|259|레프티넬라|Leptinella squalida|Leptinella squalida|
|260|디몬디아|Dymondia margaretae|Dymondia margaretae|
|261|디콘드라|Dichondra repens|Dichondra repens|
|262|사기나|Sagina subulata|Sagina subulata|
|263|포복안개초|Gypsophila repens|Gypsophila repens|
|264|스클레란투스 비플로루스|Scleranthus biflorus|Scleranthus biflorus|
|265|아주가|Ajuga reptans|Ajuga reptans|
|266|왜성맥문동|Ophiopogon japonicus|Ophiopogon japonicus|
|267|검은맥문동|Ophiopogon planiscapus|Ophiopogon planiscapus|
|268|맥문동|Liriope muscari|Liriope muscari|
|269|좀맥문동|Liriope spicata|Liriope spicata|
|270|일본수호초|Pachysandra terminalis|Pachysandra terminalis|
|271|에피메디움|Epimedium grandiflorum|Epimedium grandiflorum|
|272|노란에피메디움|Epimedium x perralchicum|Epimedium x perralchicum|
|273|라미움|Lamium maculatum|Lamium maculatum|
|274|노랑꽃무늬광대나물|Lamiastrum galeobdolon|Lamiastrum galeobdolon|
|275|스위트우드러프|Galium odoratum|Galium odoratum|
|276|그라운드아이비|Glechoma hederacea|Glechoma hederacea|
|277|족도리풀|Asarum sieboldii|Asarum sieboldii|
|278|북미족도리풀|Asarum canadense|Asarum canadense|
|279|티아렐라|Tiarella cordifolia|Tiarella cordifolia|
|280|비올라 라브라도리카|Viola labradorica|Viola labradorica|
|281|유럽산딸기|Fragaria vesca|Fragaria vesca|
|282|칠레딸기|Fragaria chiloensis|Fragaria chiloensis|
|283|발트슈타이니아 테르나타|Waldsteinia ternata|Waldsteinia ternata|
|284|괭이밥류|Oxalis acetosella|Oxalis acetosella|
|285|오리건괭이밥|Oxalis oregana|Oxalis oregana|
|286|미첼라|Mitchella repens|Mitchella repens|
|287|풀산딸나무|Cornus canadensis|Cornus canadensis|
|288|윈터그린|Gaultheria procumbens|Gaultheria procumbens|
|289|약모밀·어성초|Houttuynia cordata|Houttuynia cordata|
|290|동전초|Lysimachia nummularia|Lysimachia nummularia|
|291|빈카|Vinca minor|Vinca minor|
|292|큰빈카|Vinca major|Vinca major|
|293|서양송악·잉글리시아이비|Hedera helix|Hedera helix|
|294|줄사철나무|Euonymus fortunei|Euonymus fortunei|
|295|크리핑코토네아스터|Cotoneaster dammeri|Cotoneaster dammeri|
|296|왜성코토네아스터|Cotoneaster microphyllus|Cotoneaster microphyllus|
|297|수평코토네아스터|Cotoneaster horizontalis|Cotoneaster horizontalis|
|298|융니페루스 호리존탈리스|Juniperus horizontalis|Juniperus horizontalis|
|299|왜성향나무|Juniperus procumbens Nana|Juniperus procumbens Nana|
|300|포복향나무|Juniperus sabina low cultivars|Juniperus sabina low cultivars|
|301|미크로비오타|Microbiota decussata|Microbiota decussata|
|302|왜성인동|Lonicera pileata|Lonicera pileata|
|303|포복로즈마리|Salvia rosmarinus prostrate|Salvia rosmarinus prostrate|
|304|포복세아노서스|Ceanothus thyrsiflorus var repens|Ceanothus thyrsiflorus var repens|
|305|베어베리|Arctostaphylos uva-ursi|Arctostaphylos uva-ursi|
|306|포복마호니아|Mahonia repens|Mahonia repens|
|307|향기옻나무 저성형|Rhus aromatica low cultivars|Rhus aromatica low cultivars|
|308|왜성자두|Prunus pumila var depressa|Prunus pumila var depressa|
|309|포복피토스포룸|Pittosporum tobira low cultivars|Pittosporum tobira low cultivars|
|310|서양측백 저성형|Thuja low cultivars|Thuja occidentalis low cultivar|
|311|포복장미|Rosa groundcover cultivars|Rosa groundcover cultivars|
|312|루부스 칼리키노이데스|Rubus low species|Rubus calycinoides|
|313|향기옻나무 그로로우|Rhus aromatica Gro-Low|Rhus aromatica Gro-Low|
|314|블루페스큐|Festuca glauca|Festuca glauca|
|315|하코네풀|Hakonechloa macra|Hakonechloa macra|
|316|모로우사초|Carex morrowii|Carex morrowii|
|317|오시멘시스사초|Carex oshimensis|Carex oshimensis|
|318|카렉스 코니카|Carex conica|Carex conica|
|319|펜실베이니아사초|Carex pensylvanica|Carex pensylvanica|
|320|퍼지는사초|Carex divulsa|Carex divulsa|
|321|플라카사초|Carex flacca|Carex flacca|
|322|줄사초|Carex laxiculmis|Carex laxiculmis|
|323|석창포|Acorus gramineus|Acorus gramineus|
|324|골풀류 저성 대표형|Juncus low species|Juncus tenuis|
|325|루줄라|Luzula sylvatica|Luzula sylvatica|
|326|잔디형 벤트그래스|Agrostis stolonifera|Agrostis stolonifera|
|327|들잔디|Zoysia japonica|Zoysia japonica|
|328|비단잔디|Zoysia tenuifolia|Zoysia tenuifolia|
|329|왜성대나무|Pleioblastus pygmaeus|Pleioblastus pygmaeus|
|330|사사 베이치이|Sasa veitchii|Sasa veitchii|
|331|아디안툼|Adiantum pedatum|Adiantum pedatum|
|332|홍지네고사리|Dryopteris erythrosora|Dryopteris erythrosora|
|333|나도히초미|Polystichum polyblepharum|Polystichum polyblepharum|
|334|타조고사리|Matteuccia struthiopteris|Matteuccia struthiopteris|
|335|고비|Osmunda japonica|Osmunda japonica|
|336|일본개고사리|Athyrium niponicum|Athyrium niponicum|
|337|골고사리|Asplenium scolopendrium|Asplenium scolopendrium|
|338|처녀고사리류 대표형|Thelypteris spp.|Thelypteris palustris|
|339|물망초류|Myosotis scorpioides|Myosotis scorpioides|
|340|유럽피막이풀|Hydrocotyle vulgaris|Hydrocotyle vulgaris|
|341|병풀|Centella asiatica|Centella asiatica|
|342|습지아이리스|Iris laevigata|Iris laevigata|
|343|물매화|Parnassia palustris|Parnassia palustris|
|344|물이끼류 대표형|Sphagnum spp.|Sphagnum palustre|
|345|습지사초 대표형|Carex wetland species|Carex elata|
|346|골풀|Juncus effusus|Juncus effusus|
|347|왜성부들 대표형|Typha dwarf cultivars|Typha minima|
|348|물칸나|Thalia dealbata|Thalia dealbata|
|349|습지미나리아재비|Ranunculus repens|Ranunculus repens|
|350|노랑어리연꽃|Nymphoides peltata|Nymphoides peltata|
|351|네가래|Marsilea quadrifolia|Marsilea quadrifolia|
