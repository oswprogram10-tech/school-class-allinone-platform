"""Create the requested research table before producing its meshes."""
import csv,json
from pathlib import Path
from wetland_catalog import catalog,GROUPS,SOURCES
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'/'nature-props'/'landscape-wetland-expansion'
NOTES='''plume|가는 잎 위의 깃털 꽃차례
droop-panicle|고개 숙인 원추꽃차례
upright-panicle|곧게 선 원추꽃차례
bottlebrush|병솔형 이삭
droop-bottlebrush|휘어진 병솔형 이삭
hair|아주 가는 잎과 성긴 이삭
awned|길게 뻗은 까끄라기
airy|가지 친 성긴 꽃차례
raceme|가는 줄기 위의 작은 이삭
fingers|손가락처럼 갈라진 이삭
eyelash|가로로 누운 속눈썹형 이삭
side-oats|한쪽으로 늘어선 낟알
pink-cloud|분홍빛 가는 꽃차례 구름
tuft|낮은 잎 다발
pampas|큰 흰색·분홍색 깃털 이삭
silky-spike|부드러운 털이삭
quaking|늘어진 방울형 이삭
flat-oats|넓고 납작한 늘어진 이삭
sparse-grains|가지 끝의 드문 낟알
grain-spike|축을 따라 달린 낟알
cylinder-spike|긴 원통형 이삭
cluster-panicle|작은 덩어리가 모인 이삭
soft-panicle|부드러운 원추꽃차례
grain-panicle|분지된 낟알 꽃차례
compact-spike|짧고 조밀한 이삭
cascade|한쪽으로 흘러내리는 잎
wide-tuft|넓은 띠 잎 다발
lawn-panicle|낮은 잔디와 작은 이삭
lawn|아주 낮게 퍼지는 잔디
wide-lawn|넓은 잎과 옆으로 뻗는 줄기
fork-spike|두 갈래 이삭
rice|고개 숙인 분지형 벼 이삭
wheat|밀집한 낟알과 짧은 까끄라기
barley|매우 긴 까끄라기
sorghum|굵게 모인 수수 이삭
maize|넓은 잎·수꽃 술·이삭
cane|굵은 마디 줄기와 긴 잎
sedge|사초형 잎과 작은 갈색 이삭
hair-sedge|가는 갈색·녹색 사초 잎
palm-sedge|층층이 돌려나는 좁은 잎
star-sedge|별 모양의 가시 열매
droop-sedge|길게 늘어진 사초 이삭
wide-sedge|폭이 넓은 사초 잎
rush|원통 줄기와 옆 꽃차례
flat-rush|납작한 잎과 짙은 머리
woodrush|낮은 잎과 갈색 꽃차례
white-woodrush|작은 흰 꽃차례
cotton|흰 솜털 머리
bulrush|곧은 줄기 끝의 갈색 이삭
papyrus|방사형의 가는 꽃차례
umbrella|우산형 방사 잎
spikerush|원통형 줄기 끝의 작은 이삭
hairgrass|짧고 가는 잎
reed|마디 줄기·긴 잎·원추 이삭
giant-reed|굵은 갈대 줄기·큰 이삭
rice-reed|넓은 잎과 야생벼 이삭
floating-grass|수면에 퍼지는 풀줄기
cattail|갈색 부들 이삭과 긴 잎
bur-reed|여러 층의 가시 열매
horsetail|마디 줄기와 고리형 가지
mare-tail|가는 잎의 돌려나기
sweetflag|납작하고 긴 칼날형 잎
water-iris|칼날 잎과 처진 세 갈래 꽃
flowering-rush|분홍 산형 꽃차례
pickerel|세운 넓은 잎과 보라색 꽃대
water-plantain|뿌리 잎과 성긴 분지 꽃대
arrowhead|화살촉 잎·세 장 꽃잎
ribbon|휘고 비틀리는 띠 잎
golden-club|타원 잎·노란 곤봉 꽃차례
bog-arum|큰 잎·불염포·육수꽃차례
thalia|긴 잎자루와 큰 잎
lizard-tail|고개 숙인 흰 꽃차례
bogbean|세 갈래 잎과 흰 꽃
blue-stars|작은 파란 꽃
mint|마주나는 잎과 둥근 꽃차례
pink-stars|분홍 꽃과 곧은 줄기
loosestrife|긴 보라 꽃차례
yellow-cup|노란 잔 모양 꽃
water-poppy|둥근 뜬잎·세 장 노란 꽃잎
gold-buttons|노란 단추 모양 꽃
cream-panicle|크림색 분지 꽃차례
pink-umbel|분홍 산형 꽃차례
white-stars|작은 흰 꽃
white-umbel|작은 흰 산형 꽃차례
pink-spike|수면 잎과 분홍 이삭
water-fern|깊게 갈라지는 양치 잎
water-hawthorn|뜬잎과 두 갈래 흰 꽃차례
lotus|수면 위 방패형 잎·연꽃
waterlily|갈라진 뜬잎·여러 겹 꽃
spatterdock|뜬잎·작은 노란 잔 모양 꽃
victoria|가장자리가 솟은 큰 뜬잎
prickly-pad|가시 돋은 큰 뜬잎
fringed-water|작은 뜬잎·갈라진 꽃 가장자리
banana-plant|바나나형 저장기관과 뜬잎
water-chestnut|방사형 뜬잎·부푼 잎자루
frogbit|심장형 뜬잎·매달린 뿌리
salvinia|쌍으로 놓인 주름진 뜬잎
azolla|분지된 겹친 작은 잎
duckweed|작은 엽상체와 뿌리
watermeal|아주 작은 타원 엽상체 군락
water-lettuce|두꺼운 로제트 잎·매달린 뿌리
water-hyacinth|부푼 잎자루·보라색 꽃
water-soldier|칼날형 잎의 수면 로제트
watershield|갈라지지 않은 타원 뜬잎
water-clover|네 장으로 나뉜 잎
pennywort|둥근 방패형 잎
whorled|수중 줄기의 돌려나는 짧은 잎
hornwort|갈라지는 가는 돌려난 잎
feather-whorl|깃털형 잎의 돌려나기
fanwort|부채처럼 갈라진 마주난 잎
pondweed|수중 줄기의 타원 잎
wavy-pondweed|물결 모양 잎 가장자리
clasp-pondweed|줄기를 감싸는 넓은 잎
fine-pondweed|매우 가는 수중 잎
naiad|가는 마주난 수중 잎
starwort|별 모양 잎 배열
water-violet|깃털 잎과 수면 위 꽃대
water-crowfoot|갈라진 수중 잎·흰 꽃
bladderwort|가는 가지·작은 포충낭
float-bladderwort|방사형 부력기관·가는 가지
aquatic-moss|불규칙하게 갈라지는 이끼
java-fern|뿌리줄기에서 솟은 긴 잎
anubias|굵은 뿌리줄기·두꺼운 타원 잎
sword-rosette|뿌리 로제트와 큰 칼날형 잎
crinkled-rosette|주름진 수중 로제트 잎
wavy-rosette|큰 물결 모양 잎
lattice-rosette|실제로 구멍이 뚫린 그물 잎
opposite-stem|넓은 잎의 마주나기
divided-stem|갈라진 잎의 마주나기
red-stem|붉은 잎의 층층 배열
needle-whorl|바늘형 잎의 돌려나기'''
FORM_NOTES=dict(line.split('|') for line in NOTES.splitlines())

def research():
    OUT.mkdir(parents=True,exist_ok=True);plants=[r for r in catalog() if r['kind']=='plant']
    old_manifest=json.loads((ROOT/'outputs/nature-props/flowers-groundcovers/manifest.json').read_text(encoding='utf-8'))
    old={r['scientificName'].lower() for r in old_manifest['assets']}
    for r in plants:
        r['visualSignature']=FORM_NOTES[r['form']]
        r['alreadyInFlowerCollection']=r['scientificName'].lower() in old
    counts={g:sum(r['group']==g for r in plants) for g in GROUPS}
    lines=['# 풀·갈대·수생식물 조사 및 제작 대상 표','',f"{len(plants)}개 분류군·원예 식별명 × 2변형. 기존 종류와 겹치는 항목도 새 군락으로 추가합니다.",'',
        '벼과·사초과·골풀과, 정수식물, 습지초화, 부엽/부유식물, 침수식물, 수생 이끼·양치류를 포함합니다. 전 세계의 완전한 목록이 아닌 여러 환경의 게임 장면을 위한 폭넓은 제작 목록입니다.',
        '자료에서 쓰이는 과거 유통 학명·원예 교잡명이 포함됩니다. 국명이 불명확한 해외 식물은 학명 음역 또는 일반명에 형을 붙였습니다. 높이는 실측 미터가 아닌 게임용 계획값입니다.',
        '출처 열은 분류·생육형의 조사 참고 자료입니다. 각 식물을 실측하거나 표본 수준으로 동정한 기록 또는 실물 식재 권장을 뜻하지 않습니다.','',
        '|분류|종류 수|GLB 수|','|---|---:|---:|']
    lines += [f'|{g}|{n}|{n*2}|' for g,n in counts.items()]
    lines += ['','|번호|이름|학명/식별명|분류|모델 특징|계획 높이(게임 단위)|형태 참고|','|---:|---|---|---|---|---:|---|']
    lines += [f"|{r['number']:03d}|{r['koreanName']}|{r['scientificName']}|{r['group']}|{r['visualSignature']}|{r['height']}|[{r['source']['title']}]({r['source']['url']})|" for r in plants]
    (OUT/'plant-research-table.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    fields=['number','koreanName','scientificName','group','visualSignature','height','placement','alreadyInFlowerCollection','sourceTitle','sourceURL']
    with (OUT/'plant-research-table.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in plants:w.writerow({**{k:r[k] for k in fields if k in r},'sourceTitle':r['source']['title'],'sourceURL':r['source']['url']})
    (OUT/'research-catalog.json').write_text(json.dumps(plants,ensure_ascii=False,indent=2),encoding='utf-8')
    return plants,counts

if __name__=='__main__':
    p,c=research();print(json.dumps({'plantTypes':len(p),'groups':c,'plannedNaturalAssets':len(p)*2+78},ensure_ascii=True))
