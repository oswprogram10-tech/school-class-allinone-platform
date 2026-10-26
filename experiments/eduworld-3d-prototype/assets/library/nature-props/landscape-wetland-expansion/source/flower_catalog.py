"""All entries from the user's preceding flower/groundcover list, with an audit map.

Names are horticultural labels, not a claim that all entries are separate species.
Exact repeated taxa are merged; broad listed groups retain representative entries.
"""
import re

GROUPS = ['화단 초화','숙근 초화','구근·덩이뿌리','한국 야생화','꽃 관목','양지·암석 지피','그늘 지피','목질성 지피','잔디·사초·고사리','습지·물가']
DATA = [
'''백일홍|Zinnia elegans
코스모스|Cosmos bipinnatus
황화코스모스|Cosmos sulphureus
아프리칸메리골드|Tagetes erecta
프렌치메리골드|Tagetes patula
해바라기|Helianthus annuus
페튜니아|Petunia x atkinsiana
밀리언벨·칼리브라코아|Calibrachoa x hybrida
팬지|Viola x wittrockiana
비올라|Viola cornuta
금어초|Antirrhinum majus
아프리칸봉선화|Impatiens walleriana
뉴기니봉선화|Impatiens hawkeri
봉선화|Impatiens balsamina
사계베고니아|Begonia Semperflorens-Cultorum Group
맨드라미|Celosia argentea var cristata
촛불맨드라미|Celosia argentea var plumosa
천일홍|Gomphrena globosa
샐비어|Salvia splendens
버베나|Verbena x hybrida
스위트앨리섬|Lobularia maritima
로벨리아|Lobelia erinus
금잔화|Calendula officinalis
수레국화|Centaurea cyanus
개양귀비|Papaver rhoeas
캘리포니아양귀비|Eschscholzia californica
흑종초|Nigella damascena
델피니움 일년초|Consolida ajacis
스위트피|Lathyrus odoratus
한련화|Tropaeolum majus
채송화|Portulaca grandiflora
분꽃|Mirabilis jalapa
풍접초|Cleome hassleriana
아게라툼|Ageratum houstonianum
꽃담배|Nicotiana alata
드럼몬드플록스|Phlox drummondii
클라키아|Clarkia amoena
일년생 안개초|Gypsophila elegans
아프리칸데이지|Osteospermum ecklonis
가자니아|Gazania rigens
꽃쑥갓|Glebionis coronaria
스카비오사|Scabiosa atropurpurea
라바테라|Lavatera trimestris
꼬리맨드라미|Amaranthus caudatus
리시안셔스|Eustoma grandiflorum
토레니아|Torenia fournieri
네메시아|Nemesia strumosa
오색마삭풀·디아시아|Diascia barberae''',
'''작약|Paeonia lactiflora
달리아|Dahlia pinnata
국화|Chrysanthemum morifolium
자주천인국|Echinacea purpurea
창포천인국|Echinacea pallida
원추천인국|Rudbeckia fulgida
루드베키아|Rudbeckia hirta
큰금계국|Coreopsis lanceolata
실금계국|Coreopsis verticillata
천인국|Gaillardia aristata
샤스타데이지|Leucanthemum x superbum
헬레니움|Helenium autumnale
다년생해바라기|Helianthus x multiflorus
뉴잉글랜드아스터|Symphyotrichum novae-angliae
뉴욕아스터|Symphyotrichum novi-belgii
알프스아스터|Aster alpinus
플록스|Phlox paniculata
지면패랭이|Phlox subulata
숲플록스|Phlox divaricata
수염패랭이꽃|Dianthus barbatus
카네이션|Dianthus caryophyllus
비단패랭이꽃|Dianthus plumarius
서양톱풀|Achillea millefolium
잉글리시라벤더|Lavandula angustifolia
숙근샐비어|Salvia nemorosa
블루샐비어|Salvia farinacea
가을세이지|Salvia greggii
네페타|Nepeta x faassenii
베르가못|Monarda didyma
펜스테몬|Penstemon digitalis
델피니움|Delphinium elatum
루핀|Lupinus polyphyllus
접시꽃|Alcea rosea
디기탈리스|Digitalis purpurea
매발톱|Aquilegia vulgaris
금낭화|Lamprocapnos spectabilis
아스틸베|Astilbe chinensis
비비추|Hosta sieboldiana
붉은바위취·휴케라|Heuchera sanguinea
헬레보루스|Helleborus orientalis
프리뮬라|Primula vulgaris
일본앵초|Primula japonica
피빛쥐손이풀|Geranium sanguineum
큰쥐손이풀|Geranium macrorrhizum
초롱꽃|Campanula persicifolia
카르파티아초롱꽃|Campanula carpatica
캄파눌라|Campanula lactiflora
꼬리풀|Veronica spicata
리아트리스|Liatris spicata
도라지|Platycodon grandiflorus
미국부용|Hibiscus moscheutos
가을바람꽃|Anemone hupehensis
자주달개비|Tradescantia x andersoniana
인디고|Baptisia australis
나비꽃·버터플라이위드|Asclepias tuberosa
자주등골나물|Eupatorium purpureum
리구라리아|Ligularia dentata
산부채꽃·트리키르티스|Tricyrtis hirta
트롤리우스|Trollius chinensis
돌단풍 비슷한 잎을 가진 바위취|Bergenia cordifolia
브루네라|Brunnera macrophylla
폐나물·풀모나리아|Pulmonaria saccharata
큰뿌리큰금계국|Geum chiloense
아스트란티아|Astrantia major
알케밀라|Alchemilla mollis
터리풀|Filipendula ulmaria
에린지움|Eryngium planum
트리토마|Kniphofia uvaria
붉은로벨리아|Lobelia cardinalis
스토크시아|Stokesia laevis
도로니쿰|Doronicum orientale
큰달맞이꽃류|Oenothera spp.''',
'''튤립|Tulipa gesneriana
수선화|Narcissus spp.
히아신스|Hyacinthus orientalis
크로커스|Crocus vernus
무스카리|Muscari armeniacum
알리움|Allium giganteum
스노드롭|Galanthus nivalis
시베리아무릇|Scilla siberica
설강화|Chionodoxa luciliae
왕관패모|Fritillaria imperialis
그물무늬붓꽃|Iris reticulata
아네모네|Anemone blanda
라넌큘러스|Ranunculus asiaticus
참나리|Lilium lancifolium
백합 원예종|Lilium hybrids
글라디올러스|Gladiolus x hortulanus
프리지아|Freesia refracta
크로코스미아|Crocosmia x crocosmiiflora
칸나|Canna indica
흰꽃나도샤프란|Zephyranthes candida
아마릴리스|Amaryllis belladonna
히페아스트룸|Hippeastrum hybrids
네리네|Nerine bowdenii
콜키쿰|Colchicum autumnale
시클라멘|Cyclamen coum
여름눈꽃|Leucojum aestivum
익시아|Ixia maculata
스파락시스|Sparaxis tricolor
타이거플라워|Tigridia pavonia
오니소갈룸|Ornithogalum umbellatum
얼레지|Erythronium japonicum
카마시아|Camassia quamash
블루벨|Hyacinthoides non-scripta
코리달리스|Corydalis solida
복수초류|Eranthis hyemalis
아룸|Arum italicum
칼라|Zantedeschia aethiopica''',
'''깽깽이풀|Jeffersonia dubia
복수초|Adonis amurensis
노루귀|Hepatica asiatica
할미꽃|Pulsatilla koreana
매발톱|Aquilegia buergeriana var oxysepala
얼레지|Erythronium japonicum
꿩의바람꽃|Anemone raddeana
산괴불주머니|Corydalis speciosa
현호색|Corydalis remota
제비꽃|Viola mandshurica
고깔제비꽃|Viola rossii
앵초|Primula sieboldii
큰앵초|Primula japonica
은방울꽃|Convallaria keiskei
둥굴레|Polygonatum odoratum
도라지|Platycodon grandiflorus
초롱꽃|Campanula punctata
섬초롱꽃|Campanula takesimana
벌개미취|Aster koraiensis
쑥부쟁이|Aster yomena
구절초|Dendranthema zawadskii var latilobum
감국|Chrysanthemum indicum
산국|Chrysanthemum boreale
마타리|Patrinia scabiosifolia
뚝갈|Patrinia villosa
용담|Gentiana scabra
큰구슬붕이|Gentiana zollingeri
원추리|Hemerocallis fulva
골잎원추리|Hemerocallis dumortieri
붓꽃|Iris sanguinea
꽃창포|Iris ensata
노랑붓꽃|Iris koreana
패랭이꽃|Dianthus chinensis
술패랭이꽃|Dianthus superbus var longicalycinus
털중나리|Lilium amabile
하늘말나리|Lilium tsingtauense
솔나리|Lilium cernuum
기린초|Phedimus aizoon
섬기린초|Phedimus takesimensis
바위취|Saxifraga stolonifera
동의나물|Caltha palustris
터리풀|Filipendula glaberrima
오이풀|Sanguisorba officinalis
숫잔대|Lobelia sessilifolia
금꿩의다리|Thalictrum rochebrunianum
투구꽃|Aconitum jaluense
솜다리|Leontopodium japonicum
제비동자꽃|Lychnis wilfordii''',
'''장미|Rosa spp.
해당화|Rosa rugosa
수국|Hydrangea macrophylla
나무수국|Hydrangea paniculata
미국수국|Hydrangea arborescens
철쭉|Rhododendron schlippenbachii
산철쭉|Rhododendron yedoense var poukhanense
영산홍류|Rhododendron simsii
라일락|Syringa vulgaris
개나리|Forsythia koreana
조팝나무|Spiraea prunifolia
일본조팝나무|Spiraea japonica
병꽃나무|Weigela florida
빈도리|Deutzia crenata
고광나무|Philadelphus schrenkii
산수국류 비버넘|Viburnum carlesii
불두화·유럽불두화|Viburnum opulus cultivars
부들레야|Buddleja davidii
황매화|Kerria japonica
동백나무|Camellia japonica
치자나무|Gardenia jasminoides
서향|Daphne odora
무궁화|Hibiscus syriacus
꽃댕강나무|Abelia x grandiflora
명자나무|Chaenomeles speciosa''',
'''꽃잔디|Phlox subulata
지면플록스|Phlox stolonifera
이베리스|Iberis sempervirens
애기패랭이꽃|Dianthus deltoides
갯패랭이꽃|Armeria maritima
백리향|Thymus serpyllum
크리핑타임|Thymus praecox
사포나리아|Saponaria ocymoides
땅채송화|Sedum oryzifolium
바위솔·세덤류|Sedum spp.
땅채송화 비슷한 세덤|Sedum acre
흰세덤|Sedum album
돌나물|Sedum sarmentosum
기린초|Phedimus aizoon
바위기린초류|Phedimus spurius
송엽국|Delosperma cooperi
노랑송엽국|Delosperma nubigenum
바위알리섬|Aurinia saxatilis
산알리섬|Alyssum montanum
바위취|Arabis caucasica
아우브리에타|Aubrieta deltoidea
비단세덤|Cerastium tomentosum
산벼랑꽃|Arenaria montana
아나사이클루스|Anacyclus pyrethrum var depressus
안테나리아|Antennaria dioica
양털톱풀|Achillea tomentosa
크리핑포텐틸라|Potentilla neumanniana
회색쥐손이풀|Geranium cinereum
달마티아쥐손이풀|Geranium dalmaticum
애리조나데이지|Erigeron karvinskianus
포복꼬리풀|Veronica prostrata
마주스|Mazus reptans
별꽃잔디|Isotoma fluviatilis
레프티넬라|Leptinella squalida
디몬디아|Dymondia margaretae
디콘드라|Dichondra repens
사기나|Sagina subulata
포복안개초|Gypsophila repens
실난초|Scleranthus biflorus''',
'''아주가|Ajuga reptans
왜성맥문동|Ophiopogon japonicus
검은맥문동|Ophiopogon planiscapus
맥문동|Liriope muscari
좀맥문동|Liriope spicata
일본수호초|Pachysandra terminalis
에피메디움|Epimedium grandiflorum
노란에피메디움|Epimedium x perralchicum
라미움|Lamium maculatum
노랑꽃무늬광대나물|Lamiastrum galeobdolon
족제비고사리류|Galium odoratum
그라운드아이비|Glechoma hederacea
족도리풀|Asarum sieboldii
북미족도리풀|Asarum canadense
티아렐라|Tiarella cordifolia
풀모나리아|Pulmonaria saccharata
노랑무늬비올라|Viola labradorica
양지꽃·딸기류|Fragaria vesca
칠레딸기|Fragaria chiloensis
숲개별꽃류|Waldsteinia ternata
괭이밥류|Oxalis acetosella
오리건괭이밥|Oxalis oregana
미첼라|Mitchella repens
산수유층층나무|Cornus canadensis
윈터그린|Gaultheria procumbens
은방울꽃|Convallaria keiskei
바위취|Saxifraga stolonifera
후투티꽃·호우투이니아|Houttuynia cordata
동전초|Lysimachia nummularia
빈카|Vinca minor
큰빈카|Vinca major''',
'''담쟁이덩굴|Hedera helix
줄사철나무|Euonymus fortunei
크리핑코토네아스터|Cotoneaster dammeri
왜성코토네아스터|Cotoneaster microphyllus
수평코토네아스터|Cotoneaster horizontalis
눈향나무|Juniperus horizontalis
왜성향나무|Juniperus procumbens Nana
포복향나무|Juniperus sabina low cultivars
미크로비오타|Microbiota decussata
왜성인동|Lonicera pileata
포복로즈마리|Salvia rosmarinus prostrate
포복세아노서스|Ceanothus thyrsiflorus var repens
곰취월귤|Arctostaphylos uva-ursi
포복마호니아|Mahonia repens
낮게 퍼지는 붉은병꽃나무류|Rhus aromatica low cultivars
왜성자두|Prunus pumila var depressa
포복피토스포룸|Pittosporum tobira low cultivars
눈측백류|Thuja low cultivars
포복장미|Rosa groundcover cultivars
낮게 퍼지는 찔레류|Rubus low species
로우그로우 수마크|Rhus aromatica Gro-Low''',
'''블루페스큐|Festuca glauca
하코네풀|Hakonechloa macra
모로우사초|Carex morrowii
오시멘시스사초|Carex oshimensis
원추리사초|Carex conica
펜실베이니아사초|Carex pensylvanica
퍼지는사초|Carex divulsa
플라카사초|Carex flacca
줄사초|Carex laxiculmis
창포|Acorus gramineus
왜성골풀|Juncus low species
루줄라|Luzula sylvatica
잔디형 벤트그래스|Agrostis stolonifera
들잔디|Zoysia japonica
비단잔디|Zoysia tenuifolia
왜성대나무|Pleioblastus pygmaeus
구갑죽|Sasa veitchii
아디안툼|Adiantum pedatum
홍지네고사리|Dryopteris erythrosora
나도히초미|Polystichum polyblepharum
관중|Matteuccia struthiopteris
고비|Osmunda japonica
십자고사리|Athyrium niponicum
꼬리고사리|Asplenium scolopendrium
처녀고사리류|Thelypteris spp.''',
'''물망초류|Myosotis scorpioides
물양지꽃|Caltha palustris
물질경이류|Hydrocotyle vulgaris
병풀|Centella asiatica
습지아이리스|Iris laevigata
꽃창포|Iris ensata
물매화|Parnassia palustris
물이끼 위에 퍼지는 이끼류|Sphagnum spp.
습지사초|Carex wetland species
골풀|Juncus effusus
부들류|Typha dwarf cultivars
물칸나|Thalia dealbata
습지미나리아재비|Ranunculus repens
물수선화|Nymphoides peltata
네잎개구리밥고사리|Marsilea quadrifolia'''
]

# Each original request label remains in source-list-map.json, including corrections.
CORRECTIONS={
'Phlox subulata':'꽃잔디','Leontopodium japonicum':'왜솜다리',
'Diascia barberae':'디아시아', 'Echinacea pallida':'에키네시아 팔리다',
'Geranium macrorrhizum':'게라늄 마크로리줌','Campanula persicifolia':'복숭아잎초롱꽃',
'Tricyrtis hirta':'트리키르티스 히르타','Bergenia cordifolia':'베르게니아',
'Pulmonaria saccharata':'풀모나리아 사카라타','Geum chiloense':'칠레뱀무',
'Filipendula ulmaria':'메도스위트','Chionodoxa luciliae':'키오노독사 루실리아이',
'Viburnum carlesii':'분꽃나무','Armeria maritima':'아르메리아 마리티마',
'Arabis caucasica':'아라비스 카우카시카','Cerastium tomentosum':'세라스티움 토멘토숨',
'Erigeron karvinskianus':'에리게론 카르빈스키아누스','Scleranthus biflorus':'스클레란투스 비플로루스',
'Galium odoratum':'스위트우드러프','Viola labradorica':'비올라 라브라도리카',
'Fragaria vesca':'유럽산딸기','Waldsteinia ternata':'발트슈타이니아 테르나타',
'Cornus canadensis':'풀산딸나무','Houttuynia cordata':'약모밀·어성초',
'Hedera helix':'서양송악·잉글리시아이비','Juniperus horizontalis':'융니페루스 호리존탈리스',
'Arctostaphylos uva-ursi':'베어베리','Rhus aromatica low cultivars':'향기옻나무 저성형',
'Rhus aromatica Gro-Low':'향기옻나무 그로로우','Carex conica':'카렉스 코니카',
'Acorus gramineus':'석창포','Sasa veitchii':'사사 베이치이',
'Matteuccia struthiopteris':'타조고사리','Athyrium niponicum':'일본개고사리',
'Asplenium scolopendrium':'골고사리','Hydrocotyle vulgaris':'유럽피막이풀',
'Nymphoides peltata':'노랑어리연꽃','Marsilea quadrifolia':'네가래',
'Celosia argentea var cristata':'맨드라미 볏형','Celosia argentea var plumosa':'깃털맨드라미',
}
REPRESENTATIVES={
'Oenothera spp.':('Oenothera glazioviana','큰달맞이꽃류 대표형'),
'Narcissus spp.':('Narcissus pseudonarcissus','수선화류 대표형'),
'Lilium hybrids':('Lilium Asiatic hybrid group','아시아틱 백합 원예군'),
'Hippeastrum hybrids':('Hippeastrum hybrid group','히페아스트룸 원예군'),
'Rosa spp.':('Rosa Hybrid Tea Group','장미 원예군'),
'Viburnum opulus cultivars':('Viburnum opulus Roseum','유럽불두화 원예형'),
'Sedum spp.':('Sedum sexangulare','세덤류 대표형'),
'Thuja low cultivars':('Thuja occidentalis low cultivar','서양측백 저성형'),
'Rubus low species':('Rubus calycinoides','루부스 칼리키노이데스'),
'Juncus low species':('Juncus tenuis','골풀류 저성 대표형'),
'Thelypteris spp.':('Thelypteris palustris','처녀고사리류 대표형'),
'Sphagnum spp.':('Sphagnum palustre','물이끼류 대표형'),
'Carex wetland species':('Carex elata','습지사초 대표형'),
'Typha dwarf cultivars':('Typha minima','왜성부들 대표형'),
}
GENERIC_NOTES={
'Juniperus sabina low cultivars':'저성 포복 원예형', 'Salvia rosmarinus prostrate':'포복 원예형',
'Rhus aromatica low cultivars':'저성 원예형; Gro-Low 항목과 별도로 보존',
'Pittosporum tobira low cultivars':'난쟁이 돈나무 원예형', 'Rosa groundcover cultivars':'지피 장미 원예형',
}

def catalog():
    rows=[]; lookup={}; source=[]
    for gi,block in enumerate(DATA):
        for local,line in enumerate(block.splitlines(),1):
            original,scientific=line.split('|');key=scientific.lower()
            if key not in lookup:
                number=len(rows)+1; rep=REPRESENTATIVES.get(scientific)
                name=CORRECTIONS.get(scientific,original)
                if rep:name=rep[1]
                slug=re.sub('[^a-z0-9]+','-',scientific.lower()).strip('-')
                r={'number':number,'koreanName':name,'scientificName':scientific,
                   'modeledTaxon':rep[0] if rep else scientific,'slug':slug,
                   'groupNumber':gi+1,'group':GROUPS[gi],'groups':[GROUPS[gi]],
                   'taxonRank':'representative-group' if rep else 'horticultural-form' if scientific in GENERIC_NOTES or any(x in scientific for x in ['Group','cultivar','hybrid','Nana','Gro-Low','prostrate']) else 'listed-taxon',
                   'scopeNote': '원 목록의 포괄 항목을 대표 형태로 제작' if rep else GENERIC_NOTES.get(scientific,''),
                   'sourceLabels':[original]}
                rows.append(r);lookup[key]=r
            r=lookup[key]
            if GROUPS[gi] not in r['groups']:r['groups'].append(GROUPS[gi])
            if original not in r['sourceLabels']:r['sourceLabels'].append(original)
            source.append({'sourceGroup':GROUPS[gi],'sourcePosition':local,'sourceName':original,
                'sourceScientificName':scientific,'catalogNumber':r['number'],'normalizedName':r['koreanName'],
                'modeledTaxon':r['modeledTaxon'],'nameCorrected':original!=r['koreanName']})
    assert len({r['slug'] for r in rows})==len(rows)
    return rows,source

if __name__=='__main__':
    import json
    rows,source=catalog()
    print(json.dumps({'sourceEntries':len(source),'uniqueTypes':len(rows),'models':2*len(rows),'correctedLabels':sum(r['nameCorrected'] for r in source)},ensure_ascii=False))
