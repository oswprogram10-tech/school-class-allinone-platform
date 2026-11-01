from pathlib import Path
from collections import Counter
from urllib.parse import urlencode
import html,json

PROJECT=Path(__file__).resolve().parents[3]
OUT=PROJECT/'experiments/eduworld-3d-prototype/assets/library/buildings/research/landmarks-skyscrapers-64-2026-10-26'
OUT.mkdir(parents=True,exist_ok=True)

# category | Korean | English | location | observed form | proposed game treatment
# | difficulty | priority | scope | primary reference
DATA='''
마천루·고층|부르즈 할리파|Burj Khalifa|아랍에미리트 두바이|세 갈래 평면·상승하며 물러나는 매스·긴 첨탑|3개 날개의 후퇴 순서를 강조하고 창 격자는 묶어서 표현|중|A|본체 한 동|https://www.som.com/projects/burj-khalifa/
마천루·고층|상하이 타워|Shanghai Tower|중국 상하이|둥근 몸체가 위로 갈수록 비틀리는 유리 외피|같은 단면의 회전과 점진적 축소로 실루엣 구현|상|B|본체 한 동|https://www.gensler.com/projects/shanghai-tower
마천루·고층|타이베이 101|Taipei 101|대만 타이베이|위로 벌어지는 층군의 반복·대나무 같은 수직 리듬|단계별 덩어리와 모서리 장식을 우선 표현|중|A|본체 한 동|https://www.cylee.com/project/Taipei-101
마천루·고층|롯데월드타워|Lotte World Tower|대한민국 서울|매끈하게 좁아지는 몸체·갈라진 듯한 정상부|곡선 단면을 적은 면으로 나누고 꼭대기 틈 보존|중|A|타워 본체; 몰은 별도|https://www.kpf.com/project/lotte-world-tower
마천루·고층|원 월드 트레이드 센터|One World Trade Center|미국 뉴욕|정사각 기단에서 삼각 면으로 깎인 결정형 몸체|삼각 면의 명암과 상단 안테나로 구분|하|A|본체 한 동|https://www.som.com/projects/one-world-trade-center/
마천루·고층|엠파이어 스테이트 빌딩|Empire State Building|미국 뉴욕|단계적 후퇴·강한 수직선·안테나 상단|밝은 석재 덩어리와 좁아지는 상층을 강조|하|A|본체 한 동|https://www.esbnyc.com/about/architecture-design
마천루·고층|크라이슬러 빌딩|Chrysler Building|미국 뉴욕|연속 아치형 금속 크라운·삼각 창·첨탑|크라운을 별도 조형으로 만들고 아래 매스는 단순화|중|A|본체 한 동|https://s-media.nyc.gov/agencies/lpc/lp/0992.pdf
마천루·고층|페트로나스 트윈 타워|Petronas Twin Towers|말레이시아 쿠알라룸푸르|반복되는 두 타워·중간 스카이브리지·첨탑|쌍둥이 비례와 연결 다리를 핵심으로 설계|중|B|연결된 두 타워; 제작 범위 계획|https://www.malaysia.travel/index.php/explore/petronas-twin-tower
마천루·고층|더 샤드|The Shard|영국 런던|가늘어지는 유리 파편형 매스·열린 정상부|비대칭 판 조각 몇 개로 실루엣 표현|하|A|본체 한 동|https://www.the-shard.com/about/
마천루·고층|거킨|30 St Mary Axe The Gherkin|영국 런던|가운데가 부풀고 양끝이 좁은 몸체·대각 격자|회전체 단면과 성긴 다이아몬드 격자 사용|중|A|본체 한 동|https://www.skanska.com/uk/en-gb/projects/30-st-mary-axe?epslanguage=en-GB
마천루·고층|리든홀 빌딩|The Leadenhall Building|영국 런던|한쪽으로 깎인 쐐기형 매스·외부 구조 표현|삼각 측면과 큰 구조 프레임을 강조|하|A|본체 한 동|https://rshp.com/projects/office/the-leadenhall-building/
마천루·고층|홍콩 중국은행 타워|Bank of China Tower Hong Kong|중국 홍콩|삼각 면과 대각선·높이가 다른 결정형 몸체|절삭된 매스와 흰 대각 프레임으로 차별화|중|A|본체 한 동|https://bocgroup.com/en/aboutus/corpprofile/boctower.html
마천루·고층|상하이 세계금융센터|Shanghai World Financial Center|중국 상하이|좁아지는 판형 몸체·꼭대기의 큰 관통 개구부|정상부 구멍을 실제 형상으로 열어 표현|중|A|본체 한 동|https://www.kpf.com/project/shanghai-world-financial-center
마천루·고층|진마오 타워|Jin Mao Tower|중국 상하이|탑처럼 단계적으로 물러나는 상부·반복 층군|큰 층군부터 만들고 세부 처마는 축약|중|B|본체 한 동|https://www.manntech.com/wp-content/uploads/2017/11/Case-study-Jin-Mao-Tower-Shanghai.pdf
마천루·고층|터닝 토르소|Turning Torso|스웨덴 말뫼|각도를 달리한 상자형 유닛의 수직 적층|층군별 회전 간격과 외부 지지 구조 강조|중|A|본체 한 동|https://calatrava.com/projects/turning-torso-malmoe.html
마천루·고층|카얀 타워|Cayan Tower|아랍에미리트 두바이|직사각형 층판이 연속해서 비틀리는 몸체|동일 단면 회전으로 제작하고 창은 띠로 정리|중|B|본체 한 동|https://www.cayan.net/projects/cayantower
마천루·고층|아쿠아 타워|Aqua Tower|미국 시카고|층별로 달라지는 물결형 발코니 외곽|모든 층 대신 대표 파형 몇 개를 반복·변형|상|C|본체 한 동|https://studiogang.com/wp-content/uploads/reveal-aqua-tower-lr.pdf
마천루·고층|킹 파워 마하나콘|King Power Mahanakhon|태국 방콕|직육면체에서 픽셀 띠가 파여 나간 듯한 외피|큰 계단형 홈과 돌출 테라스로 인지성 확보|중|A|타워 본체; 부속 상가는 별도|https://www.kingpowermahanakhon.co.th/about-us/mahanakhon-tower
마천루·고층|알 함라 타워|Al Hamra Tower|쿠웨이트 쿠웨이트시티|비대칭으로 깎이고 말린 듯한 몸체|큰 절삭면과 기울어진 정상부부터 구현|상|C|타워 본체; 쇼핑센터는 별도|https://www.alhamratower.com/
마천루·고층|중국존|CITIC Tower China Zun|중국 베이징|허리가 좁고 기단과 상부가 넓은 기물형 몸체|네모 단면의 폭 변화를 적은 단계로 표현|중|A|본체 한 동|https://www.kpf.com/project/citic-tower-china-zun
마천루·고층|56 레너드 스트리트|56 Leonard Street|미국 뉴욕|상자형 층이 엇갈려 돌출된 수직 적층|큰 상자들의 돌출 차이를 우선 만들기|중|A|본체 한 동|https://www.herzogdemeuron.com/projects/305-56-leonard-street/
마천루·고층|마리나 베이 샌즈|Marina Bay Sands|싱가포르|세 타워 위를 잇는 긴 스카이파크|세 지지 매스와 길게 돌출된 상부 데크 강조|중|B|연결 복합체; 단지 세트와 분리 계획|https://www.safdiearchitects.com/projects/marina-bay-sands-integrated-resort
마천루·고층|CCTV 본사|CCTV Headquarters|중국 베이징|기울어진 두 다리와 상부 캔틸레버가 만드는 루프|중앙 빈 공간을 막지 않고 고리형 몸체 구현|중|A|연결된 본사 건물 본체|https://www.oma.com/projects/cctv-headquarters
마천루·고층|더 보우|The Bow Calgary|캐나다 캘거리|초승달형 평면·대각 외부 구조|완만한 곡면과 큰 삼각 격자에 집중|중|B|본체 한 동|https://projects.vitroglazings.com/the-bow
전망·기념탑|에펠탑|Eiffel Tower|프랑스 파리|벌어진 네 다리·개방 격자·위로 좁아지는 철탑|가장 큰 가새와 전망층만 남겨 면 수 절약|중|A|탑 구조물|https://www.toureiffel.paris/en/explore/parvis
전망·기념탑|N서울타워|N Seoul Tower|대한민국 서울|가는 몸체·돌출 전망층·상부 안테나|몸체·전망층·안테나를 분리해 비례 조정|하|A|타워 본체; 산지·플라자는 별도|https://www.nseoultower.co.kr/visit/floor.asp
전망·기념탑|도쿄 스카이트리|Tokyo Skytree|일본 도쿄|삼각 기단에서 둥근 상부로 바뀌는 격자탑|단면 전환과 두 전망층의 높이 차이 강조|상|B|타워 본체; 상업단지는 별도|https://www.tokyo-skytree.jp/about/design/
전망·기념탑|도쿄타워|Tokyo Tower|일본 도쿄|붉은색과 흰색 구간·벌어진 격자 다리·전망층|에펠형과 다른 층 비례·전망층 구성으로 구별|중|B|탑 구조물; 기단 상업부 범위 지정|https://en.tokyotower.co.jp/
전망·기념탑|CN 타워|CN Tower|캐나다 토론토|긴 기둥·넓은 주 전망층·더 높은 작은 전망부|가는 몸체와 두 전망부의 크기 차이 유지|하|A|탑 구조물|https://www.cntower.ca/explore-the-tower
전망·기념탑|동방명주|Oriental Pearl Tower|중국 상하이|기둥과 크기가 다른 구형 공간의 조합|대표 구체와 세 다리의 실루엣을 강조|중|A|탑 구조물|https://english.shanghai.gov.cn/en-ScenicSpots/20231205/19a5f5184eca45728fd57a4d4c8efc61.html
전망·기념탑|광저우타워|Canton Tower|중국 광저우|허리가 좁은 비틀린 격자 외피·긴 안테나|중앙 허리와 적은 수의 교차 구조선 표현|상|C|탑 구조물|https://www.arup.com/globalassets/downloads/countries/arup-in-japan-english.pdf
전망·기념탑|스페이스 니들|Space Needle|미국 시애틀|벌어진 지지대 위의 원반형 전망부|원반과 다리의 음영·비례로 구분|하|A|탑 구조물|https://www.spaceneedle.com/history
현대 문화건축|시드니 오페라하우스|Sydney Opera House|호주 시드니|겹쳐진 흰 셸 지붕·큰 수변 기단|대표 셸의 방향과 높이를 보존하고 타일은 생략|상|B|연결 공연장 본체; 수변 부지 별도|https://www.sydneyoperahouse.com/our-story/the-spherical-solution
현대 문화건축|빌바오 구겐하임 미술관|Guggenheim Museum Bilbao|스페인 빌바오|금속 곡면 매스·불규칙한 덩어리·유리 접합부|대표 곡면 덩어리를 먼저 만들고 패널은 축약|상|C|미술관 본체; 외부 작품은 별도|https://www.guggenheim-bilbao.eus/en/the-building/the-construction
현대 문화건축|루브르 피라미드|Louvre Pyramid|프랑스 파리|유리 피라미드와 가는 격자|큰 피라미드와 지하 진입 포털을 명확하게|하|A|피라미드 출입 구조물; 궁전은 별도|https://www.louvre.fr/en/explore/the-palace/a-pyramid-for-a-symbol
현대 문화건축|헤이다르 알리예프 센터|Heydar Aliyev Centre|아제르바이잔 바쿠|광장 바닥에서 지붕으로 이어지는 흰 곡면|주요 능선과 큰 접힘을 우선하고 작은 주름 축약|상|C|센터 본체; 광장 범위 분리|https://azerbaijan.travel/heydar-aliyev-centre-baku
현대 문화건축|로터스 템플|Lotus Temple|인도 뉴델리|방사형으로 겹쳐진 흰 꽃잎 셸|꽃잎을 몇 개의 공통 모듈로 구성|상|B|예배당 본체; 부속동은 별도|https://bahaihouseofworship.in/architecture/
현대 문화건축|미래박물관|Museum of the Future|아랍에미리트 두바이|가운데가 빈 비대칭 고리·문자형 창|고리의 관통부 보존; 세밀한 문자는 간소한 패턴으로|상|B|박물관 본체; 녹지 마운드 별도|https://museumofthefuture.ae/en/the-building
현대 문화건축|베이징 국가체육장|Beijing National Stadium Bird's Nest|중국 베이징|타원형 그릇·서로 얽힌 굵은 구조 부재|큰 구조선만 남기고 내부 빈 공간 확보|상|B|경기장 본체|https://www.herzogdemeuron.com/projects/226-national-stadium/
현대 문화건축|워터 큐브|Beijing National Aquatics Center Water Cube|중국 베이징|상자형 덩어리·거품 같은 다각형 외피|단순 상자와 큰 다각 패널 몇 종류로 표현|중|A|수영장 본체|https://www.arup.com/projects/national-aquatics-center-water-cube/
현대 문화건축|엘프필하모니|Elbphilharmonie|독일 함부르크|벽돌 창고 위 유리 상부·물결 같은 지붕선|구건물과 신건물의 재질·실루엣 대비 강조|중|A|연결 공연장 본체|https://www.elbphilharmonie.de/en/the-halls
현대 문화건축|오디 도서관|Oodi Helsinki Central Library|핀란드 헬싱키|길게 휘는 목재 외피·밝은 유리 상층|하부 처마 곡선과 긴 저층 비례를 표현|중|B|도서관 본체|https://oodihelsinki.fi/en/what-is-oodi/architecture/
현대 문화건축|동대문디자인플라자|Dongdaemun Design Plaza DDP|대한민국 서울|유선형 은빛 매스·크게 감싸는 곡면|큰 매스의 연결과 입구 음영을 우선 표현|상|C|연결 본체 범위 지정; 공원 별도|https://english.seoul.go.kr/seoul-policy-archive/dongdaemun-design-plaza/
현대 문화건축|카타르 국립박물관|National Museum of Qatar|카타르 도하|사막장미를 닮은 교차 원반들의 집합|큰 원반의 교차 각도를 강조하고 개수를 축약|상|C|연결 전시동 본체; 옛 궁전 범위 별도|https://nmoq.org.qa/en/about-us/architecture/
역사·문화유산|타지마할|Taj Mahal|인도 아그라|큰 중앙 돔·대칭 본체·네 모서리 첨탑|중앙 묘당과 네 첨탑을 우선; 정원은 별도|중|A|중앙 건축군 범위 계획|https://whc.unesco.org/en/list/252
역사·문화유산|콜로세움|Colosseum|이탈리아 로마|타원형 경기장·반복 아치·일부 결손 외벽|반복 아치 모듈과 비어 있는 중앙 경기장|중|A|경기장 본체|https://colosseo.it/en/opening-times-and-tickets/
역사·문화유산|판테온|Pantheon Rome|이탈리아 로마|열주 현관·원통형 몸체·낮은 돔|현관 열주와 뒤쪽 돔의 다른 덩어리 강조|중|A|본체 한 동|https://direzionemuseiroma.cultura.gov.it/pantheon/
역사·문화유산|파르테논|Parthenon Athens|그리스 아테네|기단·둘레 열주·삼각 박공·유구 상태|현존 유적형과 복원 추정형을 별도 버전으로 구분|중|B|신전 본체; 아크로폴리스 전체 제외|https://www.theacropolismuseum.gr/sites/default/files/inline-files/EN_Body_round_02_for_Web_Final.pdf
역사·문화유산|아야 소피아|Hagia Sophia|튀르키예 이스탄불|큰 돔과 보조 돔·두꺼운 매스·미나레트|큰 돔군과 외곽 지지체를 적은 덩어리로 구성|상|B|본체와 첨탑 범위 계획|https://whc.unesco.org/en/list/356/
역사·문화유산|성 바실리 대성당|Saint Basil's Cathedral|러시아 모스크바|높이가 다른 다채로운 양파형 돔|돔의 윤곽과 큰 무늬를 우선하고 작은 장식 생략|상|B|연결 성당 본체|https://en.shm.ru/museum/hvb/
역사·문화유산|노이슈반슈타인성|Neuschwanstein Castle|독일 슈방가우|흰 성벽·원형 첨탑·엇갈린 날개동|주요 탑과 본관을 먼저 만들고 산지는 분리|상|B|본관 연결동 범위 계획|https://www.schloss.bayern.de/englisch/palace/objects/neuschw.htm
역사·문화유산|몽생미셸 수도원|Mont Saint Michel Abbey|프랑스 몽생미셸|높이 쌓인 석조 수도원·버트레스·첨탑|수도원 본체 우선; 섬마을 전체는 별도 세트|상|C|수도원 본체; 섬 전체 세트 아님|https://www.montsaintmichel.net/abbaye-mont-saint-michel.fr2023/en/Explore/The-Merveille/
역사·문화유산|경복궁 경회루|Gyeonghoeru Pavilion|대한민국 서울|돌기둥 위 열린 누각·큰 기와지붕·연못 섬|기둥 아래 개방 공간과 넓은 지붕 비례 보존|중|A|누각 본체; 연못·다리 별도|https://digital.khs.go.kr/heri/heriDetail.do?ctptNo=1111102240000&ctptUid=13898859666538200072
역사·문화유산|숭례문|Sungnyemun Gate|대한민국 서울|아치가 뚫린 석축·중층 목조 문루|아치 통로를 실제로 열고 두 겹 지붕 표현|중|A|성문 본체; 성곽 별도|https://www.heritage.go.kr/heri/cul/culSelectDetail.do?VdkVgwKey=11%2C00010000%2C11&pageNo=1_1_1_0
역사·문화유산|기자의 대피라미드|Great Pyramid of Giza|이집트 기자|거대한 사각뿔·수평 석재층의 반복|정확한 큰 비례와 일부 석재층으로 거대감 표현|하|A|대피라미드 한 기; 지구 전체 별도|https://whc.unesco.org/en/list/86/
역사·문화유산|치첸이트사 엘 카스티요|El Castillo Chichen Itza|멕시코 유카탄|계단식 피라미드·중앙 계단·정상 신전|층단과 중앙 계단을 구별해 기하학 학습용으로|중|A|엘 카스티요 한 기|https://whc.unesco.org/en/list/483/
역사·문화유산|사그라다 파밀리아|Sagrada Familia|스페인 바르셀로나|여러 첨탑·유기적 기둥·조각된 입면|주요 탑과 큰 입면 구성만 축약; 기준 시점 고정|상|C|성당 본체; 시점별 공사 외형 구분|https://sagradafamilia.org/documents/20142/1693659/SF_Booklet_04_20260227_digital_AF.pdf/6887364b-2f83-e9ae-006f-b3d08fba4428
역사·문화유산|앙코르와트|Angkor Wat|캄보디아 시엠레아프|연꽃봉오리형 중앙 탑군·회랑·기단|중앙 탑군 우선; 외곽 회랑·해자는 별도 계획|상|C|중앙 탑군 범위 계획; 유적공원 전체 제외|https://whc.unesco.org/en/list/668
교통·인프라|금문교|Golden Gate Bridge|미국 샌프란시스코|두 주탑·곡선 주케이블·반복 행어|교탑·상판·주케이블·행어를 별도 구성|중|B|교량 구조물; 도로 접속 별도|https://www.goldengate.org/exhibits/how-the-bridge-spans-the-golden-gate/
교통·인프라|타워 브리지|Tower Bridge London|영국 런던|두 석조풍 타워·상부 보행교·중앙 가동 상판|타워와 가동부를 분리; 개폐는 별도 기능|상|B|교량 연결체; 동작 구현 별도|https://www.towerbridge.org.uk/stories/engineering
교통·인프라|미요 대교|Millau Viaduct|프랑스 미요|반복되는 높은 교각·가느다란 사장교 주탑|교각 한 구간 모듈과 긴 전체형을 구분|중|B|교량 구조물; 지형·도로 연결 별도|https://www.greisch.com/en/projet/millau-viaduct/
교통·인프라|주얼 창이|Jewel Changi Airport|싱가포르|큰 유리 돔·중앙 오큘러스·실내 폭포|외관 돔과 중앙 개구부를 우선; 폭포 실내 별도|상|B|주얼 건물 본체; 공항 전체 제외|https://www.safdiearchitects.com/projects/jewel-changi-airport
교통·인프라|TWA 플라이트 센터|TWA Flight Center|미국 뉴욕|날개를 편 듯한 낮은 콘크리트 셸|큰 지붕 곡선과 유리 정면을 대조|상|B|옛 터미널 본체; 현재 호텔 부속동 제외|https://www.twahotel.com/hotel
교통·인프라|리에주 기유맹역|Liege Guillemins Station|벨기에 리에주|길게 반복되는 흰 리브·아치형 개방 지붕|리브 공통 모듈과 승강장 연결점 설계|중|B|역사 지붕·입구 범위 지정; 선로 별도|https://www.calatrava.ch/index.php/projects/guillemins-tgv-railway-station-liege.html
'''

SEARCHES=[
 'iconic skyscrapers architectural forms Burj Khalifa Shanghai Tower Taipei 101',
 'iconic landmark buildings Sydney Opera House Guggenheim Bilbao Marina Bay Sands architecture',
 'iconic observation towers Eiffel Tokyo Skytree CN Tower Canton Space Needle',
 'world heritage architecture Taj Mahal Colosseum Pantheon Parthenon Neuschwanstein Mont Saint Michel',
 'Chrysler Building landmark designation report site:s-media.nyc.gov'
]

def main():
    rows=[];counts=Counter();ids=Counter();prefixes={'마천루·고층':'SKY','전망·기념탑':'TWR','현대 문화건축':'CUL','역사·문화유산':'HER','교통·인프라':'INF'}
    for line in DATA.strip().splitlines():
        group,ko,en,place,form,proposal,difficulty,priority,scope,source=line.split('|')
        ids[group]+=1;counts[group]+=1
        query=en+' architecture exterior aerial side view'
        rows.append({'id':f'{prefixes[group]}-{ids[group]:02d}','group':group,'name':ko,'englishName':en,'location':place,'observedForm':form,
          'gameProposal':proposal,'difficulty':difficulty,'priority':priority,'modelScope':scope,'referenceUrl':source,
          'googleImages':'https://www.google.com/search?'+urlencode({'q':query,'udm':'2'}),
          'evidenceScope':'공식 설계·운영·공공 자료 및 검색에서 위치·주요 형태 확인. 제작 방법·난이도·우선순위는 게임용 판단.',
          'existingAssetStatus':'미대조','implementationStatus':'레퍼런스 조사; 신규 모델 제작 전'})
    assert len(rows)==64 and len({r['name'] for r in rows})==64
    metadata={'title':'랜드마크·마천루 64개 제작 레퍼런스','date':'2026-10-26','count':64,'counts':dict(counts),
      'selection':'거리에서 알아볼 수 있는 실루엣, 서로 다른 조형 원리, 교육적 활용, 기존 밝은 저폴리곤 풍으로 단순화할 가능성.',
      'method':'구글 일반/이미지 검색으로 형태 후보를 찾고 설계사·운영기관·공공 문화유산 자료로 교차 확인. 각 이름을 모두 구글에서 개별 검색한 목록은 아니며 범주 검색과 후보별 1차 자료를 병행했다.',
      'priorityLegend':{'A':'먼저 제작할 후보: 형태 차이가 분명하고 단순화 효율이 좋음','B':'확장 후보: 구조·배치 범위 계획 후 제작','C':'도전 후보: 복잡한 곡면·격자·장식으로 별도 조형 검토 필요'},
      'difficultyLegend':{'하':'주요 덩어리와 반복 모듈로 표현하기 쉬움','중':'절삭·반복·회전·개방 형상을 설계해야 함','상':'자유곡면·교차 셸·복잡한 격자/장식의 단순화 필요'},
      'qualifier':'추천과 난이도는 실제 건축 난이도나 제작시간 실측이 아닌 본 게임 외관 에셋 제작 기준의 정성 판단. 순위·높이·층수 경쟁으로 선정하지 않음.',
      'searchHistory':[{'query':q,'url':'https://www.google.com/search?'+urlencode({'q':q})} for q in SEARCHES],
      'references':rows}
    (OUT/'references.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    md=['# 랜드마크·마천루 제작 레퍼런스 64개','',f'조사 기준일: {metadata["date"]}','',metadata['selection'],'',metadata['method'],'',metadata['qualifier'],'',
        '| 분류 | 후보 수 |','|---|---:|']
    for group,n in counts.items():md.append(f'| {group} | {n} |')
    md+=['','## 읽는 방법','','- 형태: 자료와 외관에서 확인한 대표 특징.','- 게임 적용: 해당 특징을 밝은 저폴리곤 게임으로 옮기는 제작 제안.','- A는 우선, B는 확장, C는 도전 후보. 난이도와 추천은 별개다.','- 복합체는 한 동의 제작 범위를 먼저 정하고 여러 건물·부지를 포함한 세트는 별도 계획한다.','- 구글 이미지는 탐색 링크이며 결과 사진을 로컬 자료에 복제하거나 사용권을 부여한 것이 아니다.','- 실제 건물의 실측 복원, 현장 조사, 구조 성능 계산, 기존 에셋 보유 대조는 포함하지 않았다.','','## 전체 비교표','']
    for group in counts:
        md += [f'### {group}','','| ID | 예시·위치 | 실제 형태에서 볼 점 | 게임에서 살릴 점 | 난이도·추천 | 제작 범위 | 출처·이미지 |','|---|---|---|---|---|---|---|']
        for r in rows:
            if r['group']!=group:continue
            md.append(f'| {r["id"]} | {r["name"]}<br>{r["englishName"]}<br>{r["location"]} | {r["observedForm"]} | {r["gameProposal"]} | {r["difficulty"]} / {r["priority"]} | {r["modelScope"]} | [공식·참여기관 자료]({r["referenceUrl"]}) · [구글 이미지]({r["googleImages"]}) |')
        md.append('')
    md+=['## 제작 우선순위와 공통 규칙','','1. 우선 후보 중에서도 서로 다른 형태를 골라 작은 첫 묶음으로 만든다. 같은 회전형·격자형을 먼저 여러 개 만들 필요는 없다.','2. 창을 전부 만드는 대신 실루엣, 상부 크라운, 입구와 큰 구조선에 조형 예산을 쓴다.','3. 유리 고층도 기존 게임의 밝은 불투명 청록/회청색 재질로 맞출 수 있다. 밝은 창틀이 어두운 벽에 묻히지 않도록 위치를 분리한다.','4. 마천루는 일반 건물과 크기 비례·카메라 프레이밍을 함께 정한다. 실제 미터를 기존 게임 좌표에 그대로 대입하지 않는다. 현재는 모델 제작 전 조사 단계다.','5. 건물 실내는 공통 로비·전시/전망 공간을 먼저 연결한다. 외관 층수가 실제 다층 내부 구현을 뜻하지 않는다.','6. 격자탑·성문·콜로세움·루프 건물의 빈 공간은 막힌 상자로 대체하면 특징이 사라진다. 외관과 보행 충돌을 별도로 설계한다.','7. 교량 상판의 실제 통행, 수면 연결, 타워 전망대 이동, 엘리베이터, 개폐는 외관 모델과 별도 게임 기능이다.','8. 몽생미셸·앙코르와트·경복궁·공항은 전체 단지를 한 모델로 합치지 않고 표의 지정 범위부터 검토한다.','9. 사그라다 파밀리아처럼 기준 시점마다 외형이 달라지는 후보는 참고 사진 날짜와 제작 범위를 고정한다. 파르테논은 현존 유적형과 복원 추정형을 혼동하지 않는다.','','## 구글 검색 경로','']
    for q in metadata['searchHistory']:md.append(f'- [{q["query"]}]({q["url"]})')
    (OUT/'comparison.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    doc='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크·마천루 64개 레퍼런스</title><style>*{box-sizing:border-box}body{margin:0;background:#f2f1eb;color:#29464e;font-family:Malgun Gothic,system-ui}header,main{max-width:1600px;margin:auto;padding:26px}header{background:#fffdf6}h1{font-size:29px}p{line-height:1.8}nav{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:15px 0;position:sticky;top:0;background:#fffdf6;z-index:2}input,select{font:inherit;padding:10px;border:1px solid #b2c8bf;border-radius:7px;background:white}.badges{display:flex;gap:10px;flex-wrap:wrap}.badge{padding:10px 15px;background:#e1ebe1;border-radius:8px}table{border-collapse:collapse;background:white;width:100%;min-width:1100px}th,td{padding:14px;text-align:left;vertical-align:top;border-bottom:1px solid #dce4dd;line-height:1.75}th{background:#e0e9df}td:nth-child(2){min-width:180px}td:nth-child(3),td:nth-child(4){min-width:170px}.scroll{overflow:auto}small{color:#607b7d}a{color:#267f77}.rankA{color:#20734e;font-weight:bold}.rankB{color:#946b26}.rankC{color:#98664e}.notes{background:#fffdf6;padding:20px;border-radius:10px;margin-bottom:20px}details{margin:20px 0}summary{font-weight:bold;cursor:pointer}li{line-height:1.9}@media(max-width:600px){header,main{padding:14px}h1{font-size:23px}input{width:100%}}</style><header><h1>랜드마크·마천루 64개 제작 레퍼런스</h1><p>2026-10-26 조사 · 실루엣·조형 원리·게임 적용·제작 범위 비교</p><div class="badges">BADGES</div><p>구글 일반·이미지 검색으로 후보를 비교하고 설계사·운영기관·공공 문화유산 자료로 교차 확인했습니다. 표의 형태와 제작 제안을 구분해 읽어 주세요. 높이 순위 대신 서로 다른 실루엣과 저폴리곤 제작 효율을 기준으로 골랐습니다.</p><p><a href="comparison.md">전체 비교 문서·제작 규칙</a> · <a href="references.json" download>개별 후보 데이터</a></p><nav><input id="q" type="search" aria-label="검색" placeholder="건물명·도시·형태·ID 검색"><select id="group" aria-label="분류"><option value="">모든 분류</option>GROUPS</select><select id="priority" aria-label="추천"><option value="">모든 추천</option><option value="A">A 먼저 제작</option><option value="B">B 확장</option><option value="C">C 도전</option></select><select id="difficulty" aria-label="난이도"><option value="">모든 난이도</option><option>하</option><option>중</option><option>상</option></select><span id="count" aria-live="polite"></span></nav></header><main><div class="notes"><strong>A 먼저 제작 · B 확장 · C 도전</strong><p>추천과 난이도는 본 게임 외관 제작에 대한 정성 판단입니다. 점포·층별 내부·교량 통행·개폐 기능이 구현됐다는 뜻이 아닙니다. 기존 에셋과의 보유 대조는 아직 하지 않았습니다. 연결된 여러 동이나 단지 전체는 제작 범위를 별도 계획해야 합니다.</p></div><div class="scroll"><table><thead><tr><th>ID·분류</th><th>예시·위치</th><th>실제 형태에서 볼 점</th><th>게임에서 살릴 점</th><th>난이도·추천</th><th>제작 범위</th><th>참고</th></tr></thead><tbody id="rows"></tbody></table></div><details><summary>제작 공통 규칙</summary><ul><li>큰 덩어리·크라운·관통 개구부·지붕 실루엣을 먼저 만들고 촘촘한 창이나 격자는 축약합니다.</li><li>밝은 저폴리곤·불투명 재질을 유지하며, 일반 건물과의 크기 비례·카메라를 함께 설계합니다.</li><li>실내는 공통 로비·전시/전망 공간부터 연결합니다. 다층 내부·엘리베이터·교량 통행은 별도 기능입니다.</li><li>복합체는 모델 한 동/연결 본체 범위를 먼저 정합니다. 여러 건물의 세트는 별도 계획합니다.</li><li>구글 이미지는 탐색 링크입니다. 외부 사진·메시를 이 자료에 내려받아 넣지 않았습니다.</li></ul></details></main><script>const data=DATA;const $=s=>document.querySelector(s);function esc(v){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}function render(){const q=$('#q').value.toLowerCase(),g=$('#group').value,p=$('#priority').value,d=$('#difficulty').value;const chosen=data.filter(r=>(!g||r.group===g)&&(!p||r.priority===p)&&(!d||r.difficulty===d)&&(!q||[r.id,r.name,r.englishName,r.location,r.observedForm,r.gameProposal].join(' ').toLowerCase().includes(q)));$('#count').textContent=chosen.length+' / '+data.length+'개';$('#rows').innerHTML=chosen.map(r=>'<tr><td>'+r.id+'<br><small>'+r.group+'</small></td><td><strong>'+esc(r.name)+'</strong><br><small>'+esc(r.englishName)+'<br>'+esc(r.location)+'</small></td><td>'+esc(r.observedForm)+'</td><td>'+esc(r.gameProposal)+'</td><td>'+r.difficulty+'<br><span class="rank'+r.priority+'">'+r.priority+'</span></td><td>'+esc(r.modelScope)+'</td><td><a href="'+esc(r.referenceUrl)+'" target="_blank" rel="noopener">공식·참여기관 자료</a><br><a href="'+esc(r.googleImages)+'" target="_blank" rel="noopener">구글 이미지</a></td></tr>').join('')}for(const id of ['q','group','priority','difficulty'])$('#'+id).addEventListener(id==='q'?'input':'change',render);render();</script></html>'''
    badges=''.join(f'<span class="badge">{group} <strong>{n}</strong></span>' for group,n in counts.items())
    options=''.join(f'<option>{group}</option>' for group in counts)
    doc=doc.replace('BADGES',badges).replace('GROUPS',options).replace('DATA',json.dumps(rows,ensure_ascii=False).replace('</','<\\/'))
    (OUT/'index.html').write_text(doc,encoding='utf-8')
    (OUT/'README.md').write_text('# 랜드마크·마천루 조사\n\nindex.html: 검색·추천·난이도별 전체 비교표.\n\ncomparison.md: 64개 전체 표와 제작 규칙·구글 검색 경로.\n\nreferences.json: 각 후보의 ID·출처·제작 제안.\n\n형태 사실과 게임 적용 제안은 구분했으며, 사진이나 외부 모델을 복제해 넣지 않았습니다. 게임 에셋 제작·등록 전의 조사 자료입니다.\n',encoding='utf-8')
    print(json.dumps({'count':len(rows),'groups':dict(counts),'priority':dict(Counter(r['priority'] for r in rows)),'path':str(OUT)},ensure_ascii=False))

if __name__=='__main__':main()
