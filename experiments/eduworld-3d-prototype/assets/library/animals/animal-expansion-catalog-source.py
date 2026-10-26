"""Write the animal design catalogue only; never generate or alter GLB assets."""
import csv,json
from pathlib import Path

OUT=Path(__file__).resolve().parent
GROUPS=[
('농장 가축','농장·목장','ground','중형–대형','''양|sheep|둥근 털 몸통·작은 발굽·짧은 꼬리
염소|goat|각진 얼굴·뿔·짧은 털·갈라진 발굽
소|cattle|넓은 주둥이·큰 몸통·발굽·꼬리 끝 털
돼지|pig|낮고 통통한 몸통·원반 코·말린 꼬리
말|horse|긴 다리·갈기·긴 얼굴·큰 발굽
당나귀|donkey|긴 귀·짧은 갈기·가느다란 꼬리 끝 털
알파카|alpaca|작은 얼굴·긴 목·둥근 털 덩어리
라마|llama|긴 목·긴 귀·늘씬한 몸통'''),
('반려·소형 포유동물','주거·보호 시설','ground','소형–중형','''개|dog|주둥이·귀 형태·발·꼬리를 읽히게 구분
고양이|cat|삼각 귀·짧은 주둥이·긴 유연한 꼬리
토끼|rabbit|긴 귀·큰 뒷발·짧은 꼬리
햄스터|hamster|짧은 다리·둥근 몸통·볼 주변 부피
기니피그|guinea-pig|통 모양 몸통·짧은 귀·외부 꼬리 거의 없는 실루엣
친칠라|chinchilla|큰 둥근 귀·폭신한 꼬리·작은 앞발
페럿|ferret|긴 몸통·짧은 다리·둥근 귀
집쥐|house-mouse|뾰족한 주둥이·큰 귀·긴 가는 꼬리'''),
('숲·강가의 소형 포유동물','숲·강가·도시 녹지','ground','소형–중형','''다람쥐|chipmunk|등의 줄무늬·볼주머니·위로 세우는 털 꼬리
청설모|tree-squirrel|큰 털 꼬리·귀·긴 뒷발
고슴도치|hedgehog|짧은 주둥이·등의 가시 덩어리
두더지|mole|짧은 털 몸통·큰 삽 모양 앞발
너구리|raccoon-dog|둥근 몸통·짧은 다리·얼굴 주변 털
오소리|badger|낮은 몸통·긴 주둥이·튼튼한 앞발
수달|otter|매끈한 긴 몸통·점차 가늘어지는 꼬리
비버|beaver|넓고 납작한 꼬리·큰 앞니 표현'''),
('숲·초원의 발굽동물','숲·초원·산지','ground','중형–대형','''사슴|deer|갈라진 뿔·가느다란 다리·긴 목
노루|roe-deer|짧고 작은 뿔·작은 체격·엉덩이 털 면
고라니|water-deer|뿔 없는 작은 사슴형 체격·긴 귀
순록|reindeer|넓게 갈라지는 뿔·굵은 목 털
무스|moose|큰 주걱 모양 뿔·긴 다리·늘어진 주둥이
멧돼지|wild-boar|앞쪽이 높은 몸통·뻣뻣한 등털·긴 주둥이
들소|bison|큰 어깨 혹·앞쪽 긴 털·짧은 뿔
산양|goral|산악형 발굽·짧은 뿔·단단한 몸통'''),
('육식 포유동물','숲·초원·설원','ground','중형–대형','''여우|fox|큰 귀·뾰족한 주둥이·풍성한 꼬리
늑대|wolf|긴 다리·긴 주둥이·낮게 드리운 꼬리
불곰|brown-bear|큰 어깨·둥근 귀·굵은 발
북극곰|polar-bear|긴 목·작은 귀·큰 앞발
호랑이|tiger|큰 고양잇과 몸통·줄무늬·긴 꼬리
사자|lion|수사자 갈기 또는 암사자 체형을 명확히 선택
표범|leopard|탄탄한 몸통·긴 꼬리·장미형 무늬 면
치타|cheetah|가는 허리·긴 다리·작은 머리'''),
('초원·사막·고산의 대형 포유동물','초원·사막·고산','ground','대형–초대형','''코끼리|elephant|긴 코·큰 귀·기둥 같은 다리
기린|giraffe|아주 긴 목·긴 앞다리·짧은 뿔 모양 돌기
얼룩말|zebra|말형 체격·곧은 갈기·줄무늬
코뿔소|rhinoceros|육중한 몸통·두꺼운 피부 면·코의 뿔
하마|hippopotamus|매우 넓은 몸통·큰 입·짧은 다리
단봉낙타|dromedary|등의 혹 하나·긴 목·넓은 발
쌍봉낙타|bactrian-camel|등의 혹 두 개·두꺼운 목 털
야크|yak|긴 늘어진 몸털·넓은 뿔·굵은 목'''),
('특징적 몸 구조의 포유동물','숲·초원·특수 전시 구역','ground-or-perch','다양','''캥거루|kangaroo|큰 뒷다리·작은 앞발·굵은 지지 꼬리
코알라|koala|큰 둥근 귀·큰 코·나뭇가지 잡는 앞발
나무늘보|sloth|긴 팔다리·갈고리 모양 발톱·매달림 자세
아르마딜로|armadillo|등의 갑옷 띠·짧은 다리·긴 꼬리
개미핥기|anteater|긴 가는 주둥이·큰 앞발·털 꼬리
호저|porcupine|긴 등 가시·둥근 몸통
박쥐|bat|손가락 뼈를 따라 펼친 날개막·작은 몸통
원숭이|monkey|손발로 잡는 팔다리·얼굴·꼬리 유무 선택'''),
('해양 포유동물','바다·해안','water-surface-or-swim','대형–초대형','''큰돌고래|bottlenose-dolphin|긴 부리형 주둥이·등지느러미·수평 꼬리
범고래|orca|높은 등지느러미·뚜렷한 흑백 큰 색면
흰고래|beluga|둥근 이마·짧은 주둥이·매끈한 등
혹등고래|humpback-whale|긴 가슴지느러미·큰 꼬리·등의 굴곡
대왕고래|blue-whale|매우 긴 몸통·작은 등지느러미·넓은 머리
바다표범|seal|짧은 앞지느러미·길고 둥근 몸통
바다사자|sea-lion|긴 앞지느러미·들어 올린 앞몸
해달|sea-otter|등을 대고 뜬 자세·작은 귀·앞발'''),
('농장·생활권 조류','농장·주거·도시','ground-or-perch','소형–중형','''닭|chicken|볏·짧은 부리·굽은 꼬리깃
집오리|domestic-duck|넓은 납작 부리·물갈퀴·둥근 몸통
거위|goose|긴 목·넓은 부리·큰 몸통
칠면조|turkey|부채 꼬리·큰 둥근 몸통·목 주변 피부
공작|peafowl|긴 꼬리 덮깃·작은 머리 볏
비둘기|pigeon|둥근 가슴·작은 머리·짧은 부리
참새|sparrow|작은 둥근 몸·짧고 두꺼운 부리
까치|magpie|긴 꼬리·뚜렷한 흑백 색면'''),
('숲·도심의 작은 조류','숲·정원·도시 녹지','perch-or-flight','소형','''직박구리|brown-eared-bulbul|긴 꼬리·머리깃·갈색 귀 주변 면
박새|great-tit|작은 몸통·검은 머리와 가슴 무늬
동박새|white-eye|작은 몸·눈 둘레 고리·가는 부리
딱따구리|woodpecker|곧은 부리·뻣뻣한 꼬리·나무에 붙는 발
뻐꾸기|cuckoo|긴 몸통·긴 꼬리·가는 부리
찌르레기|starling|짧은 꼬리·뾰족한 부리·단단한 몸통
꾀꼬리|oriole|노란 몸 색면·검은 날개·긴 부리
까마귀|crow|굵은 부리·검은 큰 색면·긴 날개'''),
('물가·바다 조류','습지·하천·해안','shore-or-water','소형–대형','''왜가리|grey-heron|긴 목·긴 다리·창 모양 부리
백로|egret|흰 몸·가는 목·긴 다리
황새|stork|큰 몸통·곧은 긴 부리·긴 다리
두루미|crane|긴 목·긴 다리·뒤로 늘어진 깃
청둥오리|mallard|야생 오리 체형·날개 색면·물갈퀴
큰고니|whooper-swan|큰 몸통·아주 긴 목·넓은 발
갈매기|gull|긴 날개·갈고리 끝 부리·물갈퀴
도요새|shorebird|긴 부리·가는 다리·작은 몸통'''),
('맹금·열대·특수 조류','숲·초원·열대·극지','ground-perch-or-flight','다양','''타조|ostrich|큰 몸·긴 목·긴 두 다리·작은 날개
펭귄|penguin|서 있는 몸통·지느러미형 날개·짧은 다리
수리|eagle|굵은 갈고리 부리·큰 날개·굵은 발
매|falcon|뾰족한 날개·작은 머리·날렵한 몸통
올빼미|owl|얼굴 원반·큰 앞눈·짧은 부리
앵무새|parrot|굵게 굽은 부리·잡는 발·긴 꼬리 선택
큰부리새|toucan|몸에 비해 매우 큰 부리·짧은 목
홍학|flamingo|아주 긴 다리·굽은 부리·긴 목'''),
('파충류','육지·하천·바다·전시 구역','ground-or-swim','소형–대형','''바다거북|sea-turtle|납작한 등딱지·긴 앞지느러미
민물거북|freshwater-turtle|낮은 등딱지·발가락 있는 네 다리
육지거북|tortoise|높은 등딱지·기둥 같은 다리
악어|crocodile|긴 주둥이·등 비늘·굵은 꼬리
이구아나|iguana|등의 볏·긴 꼬리·턱 아래 피부
카멜레온|chameleon|둥근 눈·잡는 발·말린 꼬리
도마뱀붙이|gecko|큰 발가락 패드·큰 눈·납작한 몸
코브라|cobra|목 부분이 넓어진 몸·긴 뱀 실루엣'''),
('양서류','연못·습지·숲·관찰 수조','ground-or-swim','미소형–소형','''청개구리|tree-frog|발끝 패드·가는 팔다리·작은 몸
참개구리|pond-frog|큰 뒷다리·넓은 입·등의 선
황소개구리|bullfrog|큰 머리·굵은 몸통·큰 고막 면
두꺼비|toad|두툼한 몸·짧은 다리·울퉁불퉁한 등
맹꽁이|narrow-mouthed-toad|둥근 몸·작은 머리·짧은 다리
도롱뇽|salamander|네 다리·긴 꼬리·매끈한 몸통
영원|newt|가느다란 몸·헤엄치는 납작한 꼬리
아홀로틀|axolotl|머리 양옆 외부 아가미·네 다리·꼬리지느러미'''),
('민물 어류','하천·연못·호수·수조','swim','미소형–중형','''붕어|crucian-carp|옆으로 높은 몸통·짧은 머리·등지느러미
잉어|common-carp|긴 몸통·입가 수염·큰 비늘 면
금붕어|goldfish|관상형 몸통·부채 꼬리·품종별 지느러미 선택
메기|catfish|넓은 머리·긴 수염·길게 이어지는 몸
미꾸라지|loach|가늘고 긴 몸·작은 지느러미·입가 수염
송어|trout|유선형 몸·작은 기름지느러미·반점 면
철갑상어|sturgeon|길게 돌출한 주둥이·몸의 뼈판·비대칭 꼬리
피라미|pale-chub|작은 유선형 몸·짧은 지느러미·옆줄'''),
('바다 어류','바다·해양 관찰 수조','swim','소형–초대형','''흰동가리|clownfish|짧고 두툼한 몸·굵은 띠 무늬
나비고기|butterflyfish|옆으로 납작하고 높은 몸·작은 입
복어|pufferfish|둥근 몸·작은 지느러미·부풀림 상태 선택
쥐치|filefish|마름모 몸통·작은 입·등의 가시
만타가오리|manta-ray|넓은 삼각 가슴지느러미·납작한 몸
백상아리|great-white-shark|큰 방추형 몸·삼각 등지느러미·입
참치|tuna|굵은 방추형 몸·초승달 꼬리·작은 뒤 지느러미
해마|seahorse|말 모양 머리·세운 몸통·말린 꼬리'''),
('갑각류·연체동물','해안·바다·민물·육상','ground-or-swim','미소형–대형','''게|crab|넓은 등딱지·집게·옆으로 뻗은 다리
바닷가재|lobster|긴 갑각 몸통·큰 집게·마디 꼬리
새우|shrimp|굽은 마디 몸·긴 더듬이·부채 꼬리
따개비|barnacle|바위에 붙은 원뿔형 껍데기·열린 윗부분
문어|octopus|둥근 몸통·여덟 팔·팔 안쪽 흡반
오징어|squid|긴 몸통·옆 지느러미·팔과 긴 촉수
달팽이|snail|나선 껍데기·긴 배발·눈자루
조개|bivalve|맞물린 두 껍데기·힌지·방사형 결'''),
('그 밖의 수중 무척추동물','바다·갯벌·해양 관찰 수조','swim-or-substrate','미소형–대형','''해파리|jellyfish|우산 모양 몸·매달린 촉수
불가사리|sea-star|방사형 팔·두꺼운 중심부
성게|sea-urchin|둥근 몸·방사형 가시
해삼|sea-cucumber|길쭉한 주머니형 몸·표면 돌기
말미잘|sea-anemone|붙어 있는 기둥형 몸·윗부분 촉수 고리
산호|coral|가지형 또는 덩어리형 군체 구조
해면동물|sponge|관·구멍이 있는 붙박이 몸 구조
갯지렁이|bristle-worm|많은 마디·옆의 반복 돌기'''),
('날개·꽃 주변 관찰 곤충','풀밭·정원·숲','ground-perch-or-flight','미소형','''꿀벌|honeybee|머리·가슴·배·두 쌍 날개·다리
호박벌|bumblebee|둥글고 털 많은 몸·굵은 띠 무늬
나비|butterfly|넓은 두 쌍 날개·곤봉형 더듬이
나방|moth|몸통을 덮는 날개·굵은 몸·더듬이 형태
무당벌레|ladybird|둥근 딱지날개·작은 머리·점 무늬
사슴벌레|stag-beetle|큰 턱·딱지날개·굵은 다리
잠자리|dragonfly|긴 배·큰 눈·옆으로 펼친 두 쌍 날개
사마귀|praying-mantis|접힌 앞다리·긴 앞가슴·삼각 머리'''),
('지상·습지의 소형 관찰 생물','흙·낙엽·풀밭·습지','ground','미소형','''개미|ant|잘록한 허리·굽은 더듬이·세 부분 몸통
메뚜기|grasshopper|큰 뒷다리·굵은 몸통·접힌 날개
귀뚜라미|cricket|긴 더듬이·큰 뒷다리·짙은 몸 색면
장수풍뎅이|rhinoceros-beetle|머리 뿔·둥근 딱지날개·굵은 다리
거미|spider|두 부분 몸통·여덟 다리·더듬이 없음
전갈|scorpion|집게 다리·마디 배·위로 굽은 꼬리
지렁이|earthworm|다리 없는 긴 마디 몸·굵기 변화
노래기|millipede|원통형 마디 몸·여러 짧은 다리''')
]

def main():
    old=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    byname={x['variantName']:x for x in old}
    reference_names={'집오리':'오리','붕어':'민물고기'}
    rows=[]
    for g,(group,habitat,placement,scale,block) in enumerate(GROUPS,1):
        lines=block.splitlines();assert len(lines)==8
        for line in lines:
            name,slug,cue=line.split('|');refname=reference_names.get(name,name);ref=byname.get(refname)
            rows.append({'number':len(rows)+1,'groupNumber':g,'group':group,'koreanName':name,'slug':slug,
                'silhouetteCue':cue,'habitat':habitat,'placement':placement,'scaleClass':scale,
                'defaultRepresentation':'single-adult-static','status':'proposed-model-type','newGLBCreated':False,
                'existingReference':Path(ref['glb']).name if ref else '',
                'existingReferenceLabel':refname if ref else '',
                'existingReferenceMatch':'partial-category' if ref and name in reference_names else 'same-label' if ref else 'none'})
    assert len(rows)==160 and len({r['slug'] for r in rows})==160
    linked=[r for r in rows if r['existingReference']]
    assert len(linked)==12
    meta={'title':'EduWorld 동물 유형 확장안','groupCount':20,'modelTypeCount':160,'existingGLBCount':len(old),
        'existingReferenceRows':len(linked),'sameLabelReferenceRows':10,'partialCategoryReferenceRows':2,
        'newGLBCreated':False,'scope':'Design catalogue only; no new meshes, animations, registry entries or deployment.',
        'taxonomyPrecision':'Common animal names and morphology groups for asset production, not 160 scientifically verified distinct species. Groups are production/habitat buckets, not a formal taxonomic hierarchy.',
        'existingReferencePolicy':'A label match supplies a silhouette reference; it does not certify species-level fidelity. Existing generic duck and freshwater fish are only partial references for domestic duck and crucian carp.',
        'existingAssets':[{'name':x['variantName'],'family':x['slug'],'glb':Path(x['glb']).name} for x in old],
        'modelTypes':rows}
    stem=OUT/'animal-expansion-plan-160'
    stem.with_suffix('.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    with stem.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    text=['# EduWorld 동물 유형 확장 목록','',
        '**20 제작분류 · 160 모델 유형**입니다. 일반적으로 쓰는 동물 이름과 구별되는 몸 구조를 기준으로 정리했습니다. 이 숫자는 생물학적으로 검증한 160종을 뜻하지 않습니다. 예를 들어 개·사슴·거미·산호처럼 여러 종을 포함할 수 있는 이름이 있으므로, 실제 제작 전에 필요한 종이나 대표형을 선택합니다.','',
        '기존 에셋은 농장 동물·숲의 동물·조류·수생동물 4분류에 각 3개씩, 총 12개입니다. 이 문서는 새 제작 목록이며 GLB를 추가로 제작한 결과가 아닙니다.','',
        '## 기존 모델과의 관계','',
        '- 기존 이름: 양, 염소, 소, 토끼, 여우, 사슴, 참새, 오리, 왜가리, 민물고기, 바다거북, 게.',
        '- 10개 유형은 기존 이름을 참고할 수 있습니다. 이름이 같다는 것은 실제 종의 특징을 검수했다는 뜻이 아닙니다.',
        '- 집오리는 기존 ‘오리’, 붕어는 기존 ‘민물고기’를 일부 형태 참고로만 연결했습니다. 일반 모델이 해당 종을 이미 정확히 표현한다고 보지 않습니다.',
        '- 기존 GLB·미리보기·사양·manifest는 변경하지 않았습니다.','',
        '## 분류 요약','', '|번호|제작 분류|세부 유형|','|---|---|---|']
    for g,(group,_,_,_,_) in enumerate(GROUPS,1):
        selected=[r for r in rows if r['groupNumber']==g]
        text.append(f"|{selected[0]['number']:03d}–{selected[-1]['number']:03d}|{group}|"+' · '.join(r['koreanName'] for r in selected)+'|')
    text += ['', '## 공통 제작 규칙','',
        '1. **종·대표형 선택:** 통상명이 넓은 유형은 제작 전 대표 종·품종·성별 표현을 고릅니다. 과학 수업용 이름표가 필요하면 학명·서식지·분류는 별도로 확인합니다. 생물 이름과 단순화한 형태를 혼동하지 않게 합니다.',
        '2. **기존 풍과 일치:** 밝은 저폴리곤, 큰 색면, 절제된 표면 무늬를 사용합니다. 실제 사진 텍스처·상표·과도한 사실적 털 표현 없이 몸통·머리·다리·지느러미·꼬리의 윤곽으로 구분합니다.',
        '3. **크기:** 기존 사람 높이 약 1.8 게임 단위를 비교 기준으로 삼되 동물을 같은 높이로 맞추지 않습니다. 게임 단위를 그대로 저장합니다. 미소 생물은 실제 배치용과 확대 관찰용을 구분하고 관찰용에는 displayScale을 명시합니다. 고래·코끼리 등은 충분한 배치 공간을 확보합니다.',
        '4. **개체·군집 분리:** 기본은 성체 한 개체입니다. 물고기 떼·새 무리·개미 집단은 별도 군집 에셋으로 만들고 개체 수·간격·전체 경계를 기록합니다. 산호처럼 군체로 다루는 유형은 단일 폴립과 군체를 구분합니다.',
        '5. **발달 단계 분리:** 알·유생·새끼·성체는 단계 속성입니다. 올챙이·애벌레·병아리를 같은 종의 별도 단계 모델로 만들 수 있지만 유형·종 수를 부풀리는 데 쓰지 않습니다. 선택한 종에 실제로 해당 단계가 존재하는지 확인합니다.',
        '6. **해부 구조:** 다리·날개·지느러미·팔의 수와 붙는 위치를 먼저 확인합니다. 예를 들어 곤충과 거미, 문어와 오징어를 구별하고, 새의 부리·발과 포유동물의 발굽·발바닥을 무작위로 섞지 않습니다.',
        '7. **자세와 기준점:** +Y 위를 유지하고 기본 방향은 +Z로 기록합니다. 육상은 발바닥 접지, 앉은 동물은 실제 지지면, 물 위 개체는 수면, 수중 개체는 유영 중심, 조류는 횃대·비행 기준점을 따로 둡니다. 매달린 박쥐·나무늘보에는 부착 노드를 명시합니다.',
        '8. **변형:** 향후 각 유형을 여러 개 만들 때는 몸 비율·귀·뿔·깃·털 덩어리·자세·꼬리·날개 상태 등 실제로 가능한 차이를 사용합니다. 색만 바꾸거나 다른 종의 기관을 붙인 복제로 처리하지 않습니다.',
        '9. **표면 표현:** 밝은 부위는 실제 깊이로 가려지게 하고 무늬를 얼굴·눈·다리 식별보다 우선하지 않습니다. 털·깃·지느러미가 몸에서 떨어져 떠 보이지 않게 연결합니다.',
        '10. **게임 기능 구분:** 기본 GLB는 정적 메시입니다. 걷기·날기·헤엄·먹이·AI·소리·바퀴 없는 물리 움직임은 자동 포함하지 않습니다. 리그·애니메이션이 필요하면 관절 구조·클립·이동 방식을 별도 명세로 정합니다.',
        '11. **저장 위치:** 새 모델은 이 animals 폴더 아래 고유 유형 폴더에 GLB·미리보기·.asset.json을 함께 저장합니다. 현재 12개 원본의 파일명과 ID를 덮어쓰지 않습니다.','',
        '## 수업·월드 구성용 추가 표현','',
        '|표현 유형|만드는 방식|집계 기준|','|---|---|---|',
        '|성체 기본형|서기·앉기·쉬기·유영 등 안정적인 한 자세|160유형의 기본 단위|',
        '|새끼·어린 개체|선택한 종의 실제 비율로 머리·몸통·다리 조정|같은 유형의 발달 단계|',
        '|알·유생·번데기 등|해당 종에 존재하는 단계만 제작|같은 종의 단계 에셋|',
        '|군집|여러 실제 개체를 묶고 수량·간격 기록|개체와 별도의 배치 에셋|',
        '|둥지·굴·벌집|동물 모델과 분리해 상호작용·배치 기준점 제공|환경·생태 소품|',
        '|발자국·깃털·허물|관찰과 추론 수업에 쓰는 별도 물체|관찰 소품|',
        '|관찰용 확대 개체|형태를 보이도록 명시적으로 확대|새 종으로 세지 않음|',
        '|먹이 관계·서식처 표지|동물과 별도의 라벨·연결 표시|학습 UI·소품|','',
        '## 160유형 상세표','', '|번호|분류|유형|구분할 몸 구조|주 배치|기존 참고|','|---|---|---|---|---|---|']
    for r in rows:
        link=f"[{r['existingReferenceLabel']}]({r['existingReference']})" if r['existingReference'] else '—'
        if r['existingReferenceMatch']=='partial-category':link+=' (부분 참고)'
        text.append(f"|{r['number']:03d}|{r['group']}|{r['koreanName']}|{r['silhouetteCue']}|{r['placement']}|{link}|")
    stem.with_suffix('.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print(json.dumps({'types':len(rows),'groups':len(GROUPS),'existingGLBReferences':len(linked),'sameLabel':10,'partialReference':2,'newGLBCreated':False,'files':[str(stem.with_suffix(x)) for x in('.md','.csv','.json')]},ensure_ascii=False))

if __name__=='__main__':main()
