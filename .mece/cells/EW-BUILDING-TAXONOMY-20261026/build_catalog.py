from pathlib import Path
from collections import Counter
import html
import json

PROJECT=Path(__file__).resolve().parents[3]
OUT=PROJECT/'experiments/eduworld-3d-prototype/assets/library/buildings/research/commercial-culture-transport-2026-10-26'
OUT.mkdir(parents=True,exist_ok=True)

# Subtypes below are editorial candidates for the game, informed by the broad
# source frameworks. They are not a verbatim regulatory schedule or official codes.
# domain | family | asset unit | visual distinction | source ids | named subtypes
DATA='''
상업·생활|신선 식재료 판매|점포 유형|개방 진열대·냉장 쇼케이스·하역문|industry,commercial|채소가게,과일가게,정육점,생선가게,해산물 전문점,쌀·잡곡가게,달걀 판매점,유제품 전문점,두부 전문점,건어물가게,견과·말린과일가게,향신료 전문점
상업·생활|식료품·생활 식품|점포 유형|선반형 매장·차양·입고 출입구|industry,commercial|동네 슈퍼마켓,편의점,식료품 전문점,유기농 식품점,수입식품점,냉동식품점,반찬가게,김치 전문점,식용유·참기름가게,차·커피 원두 판매점,벌꿀 전문점,리필 식료품점
상업·생활|한국 음식점|점포 유형|주방 배기·홀 창·포장 접수부|industry,commercial|백반집,한정식집,국밥집,설렁탕집,냉면집,칼국수집,고깃집,해물탕집,죽 전문점,김밥집,떡볶이집,도시락 전문점
상업·생활|세계 음식점|점포 유형|외부 테라스·오픈 주방·입면 장식|industry,commercial|중국요리점,일본요리점,이탈리아요리점,프랑스요리점,인도요리점,태국요리점,베트남요리점,멕시코요리점,중동요리점,지중해요리점,채식 전문식당,해산물 레스토랑
상업·생활|카페·베이커리·디저트|점포 유형|큰 쇼윈도·진열대·정원 좌석|industry,commercial|커피전문점,찻집,전통차관,베이커리,케이크 전문점,도넛가게,아이스크림가게,젤라토가게,초콜릿가게,과자 전문점,떡집,과일주스바
상업·생활|간편식·식음 영업 형태|점포 유형|주문창·회차 동선·포장 픽업문|industry,commercial|햄버거가게,피자가게,치킨가게,샌드위치가게,샐러드가게,수프 전문점,뷔페식당,구내식당,공동조리장,배달전문 주방,드라이브스루 음식점,테이크아웃 음료점
상업·생활|의류·패션·잡화|점포 유형|유리 전면·마네킹 진열·넓은 간판부|industry,commercial|일반 의류점,아동복점,스포츠의류점,정장점,한복점,빈티지 의류점,맞춤양복점,신발가게,가방가게,모자가게,액세서리가게,보석·귀금속점
상업·생활|미용·개인 서비스|점포 유형|예약 입구·반투명 창·작업 좌석|industry,commercial|미용실,이발소,네일숍,피부관리실,메이크업숍,가발 전문점,체형관리실,마사지숍,향수 전문점,화장품가게
상업·생활|생활·가정용품|점포 유형|깊은 쇼윈도·적재 진열·대형 반입문|industry,commercial|가구점,조명가게,침구가게,커튼가게,주방용품점,생활잡화점,욕실용품점,청소용품점,도자기·그릇가게,수납용품점,벽지·바닥재점,인테리어 소품점
상업·생활|전자·통신·광학|점포 유형|전자제품 진열·상담창구·작업실|industry,commercial|가전제품점,컴퓨터가게,휴대전화 판매점,카메라가게,음향기기가게,게임기 전문점,전자부품점,조립컴퓨터 전문점,스마트홈 기기점,안경점
상업·생활|취미·서적·문구|점포 유형|테마 진열·체험 테이블·작은 쇼윈도|industry,commercial|일반 서점,독립서점,헌책방,문구점,화방,악기점,음반가게,장난감가게,보드게임 판매점,모형·프라모델가게,수예재료점,수집품 전문점
상업·생활|원예·동물용품|점포 유형|식물 진열·온실형 부속부·세척 공간|industry,commercial|꽃집,분재 판매점,묘목 판매점,종자 판매점,원예용품점,정원자재점,반려동물용품점,관상어 전문점,수족관용품점,반려동물 미용실
상업·생활|수선·세탁·생활 수리|점포 유형|작업창·수리대·픽업 선반|industry,commercial|세탁소,셀프빨래방,옷수선집,구두수선집,시계수리점,휴대전화 수리점,가전수리점,열쇠·도장집,칼갈이 작업점,가구수선점,우산수리점,가방수선점
상업·생활|금융·전문 상담|점포 유형|접수 홀·상담실·보안 전면|industry,commercial|은행 지점,신용협동조합 지점,지역금융 지점,보험 상담점,증권 영업점,환전소,부동산중개사무소,세무사사무소,법률사무소,여행사
상업·생활|동네 의료·건강|독립 건물/점포 유형|무장애 진입·대기 홀·진료실 창|industry,bca|가정의학과 의원,내과 의원,소아청소년과 의원,치과의원,안과의원,이비인후과 의원,정형외과 의원,피부과의원,한의원,약국,재활치료센터,건강검진센터
상업·생활|돌봄·반려·생활 지원|독립 건물/점포 유형|차량 승하차부·안전 출입·돌봄 공간|industry,bca|어린이집,방과후 돌봄센터,노인주간보호센터,장애인주간이용센터,가족상담센터,지역 아동센터,동물병원,반려동물 호텔,반려견 유치원,가사서비스 접수소
상업·생활|숙박·방문객 체류|독립 건물|객실 반복·로비·차양·서비스 출입|hotel,industry|비즈니스호텔,도심 대형호텔,부티크호텔,리조트호텔,모텔,여관,게스트하우스,여행자 호스텔,캡슐호텔,펜션,전통가옥 숙박동,산장형 숙박동
상업·생활|대규모 판매·복합 상업|복합시설 후보|큰 아트리움·서비스 야드·다중 입구|commercial,industry|백화점,종합쇼핑몰,아웃렛센터,대형 할인마트,창고형 회원제매장,전문상가 건물,전자제품 종합상가,가구전문 쇼핑센터,생활용품 전문대형점,도심 지하상가
상업·생활|시장·집합 판매|복합시설 후보|반복 점포·아케이드 지붕·하역 공간|commercial,industry|전통시장 시장동,상설 공설시장동,농산물 도매시장동,수산물 위판장,축산물 도매시장동,화훼 도매시장동,농산물 직거래장,벼룩시장 운영동,수공예 판매시장동,푸드홀
상업·생활|업무·창업 건물|독립 건물|코어·반복 업무층·로비·회의 구역|commercial,industry|소형 사무소 건물,중층 업무빌딩,고층 오피스타워,기업 본사,공유오피스,창업보육센터,스타트업 지원센터,전문직 공동사무소,지역 비즈니스센터,기업 연수원,업무·상가 복합건물,상점주택형 상가건물
상업·생활|제작·인쇄·업무 서비스|점포 유형|작업장 전면·반입문·접수창구|industry,commercial|복사·출력점,인쇄소,간판 제작점,실사출력 작업점,사진관,상품촬영 스튜디오,영상편집 스튜디오,디자인사무소,건축설계사무소,이벤트 기획사무소
상업·생활|농어촌 생활 상업|독립 건물/점포 유형|큰 차양·저장부·작업 차량 진입|industry,commercial|농자재 판매점,농기구 수리점,사료 판매점,어구 판매점,어업용품점,지역특산품 판매장,농협 공동판매장,산지 과일 선별판매장,정미소 소매동,낚시용품점
상업·생활|대여·재사용·무인 영업|점포 유형|공유 반납창·보관함·가변 진열|industry,commercial|공구대여점,의상대여점,가전대여점,행사용품대여점,중고가구점,재사용 나눔매장,중고전자제품점,무인 식료품점,무인 문구점,공유물품 대여소
상업·생활|생활 공공·위생·지역 지원|독립 건물/부속동|안내 입구·대기·위생 구역 분리|bca,industry|우체국 영업소,행정복지센터,마을회관,종합사회복지관,공중화장실 건물,공중목욕탕,찜질방,공동세탁장,재활용품 재사용센터,장례식장,자원봉사센터,무료급식소
문화·여가|도서관·자료 열람|독립 건물/시설 내 공간|서가 채광·열람실·자료 반입|bca,culture|공공도서관,작은도서관,어린이도서관,청소년도서관,그림책도서관,점자도서관,음악도서관,전문자료도서관,디지털자료관,지역기록관
문화·여가|역사·생활 박물관|독립 건물|전시동·수장고·체험마당|museums,museum-building|종합역사박물관,고고학박물관,선사박물관,민속박물관,향토사박물관,근현대사박물관,도시생활박물관,농업박물관,어촌생활박물관,이민사박물관,복식박물관,음식문화박물관
문화·여가|과학·자연사 전시|독립 건물|큰 전시 홀·돔·체험 실험실|museums,bca|종합과학관,어린이과학관,자연사박물관,공룡박물관,지질박물관,광물박물관,기상과학관,해양과학관,우주과학관,천체투영관,시민천문대,곤충박물관
문화·여가|산업·기술·매체 박물관|독립 건물|대형 전시물 반입·긴 전시실·보존 구역|museums,industry|철도박물관,자동차박물관,항공박물관,선박박물관,통신박물관,인쇄박물관,섬유박물관,도자박물관,목재박물관,광업박물관,전력박물관,사진박물관
문화·여가|미술·디자인·전시|독립 건물/점포 유형|중립 전시벽·천창·조각 반입|bca,culture|종합미술관,현대미술관,디자인미술관,공예미술관,어린이미술관,사진전시관,소규모 화랑,대안예술공간,미디어아트 전시관,조각전시관
문화·여가|공연·음악·무대|독립 건물|객석 덩어리·무대탑·하역문·로비|bca,industry|문예회관,종합공연예술센터,콘서트홀,오페라극장,연극극장,소극장,국악공연장,무용전용극장,인형극장,어린이극장,전통연희관,실내 다목적 공연장
문화·여가|영화·영상 관람|독립 건물/시설 내 공간|차광 홀·스크린 공간·대기 로비|bca,industry|단관 영화관,멀티플렉스 영화관,독립영화관,시네마테크,대형화면 특별관,돔영상관,자동차극장 운영동,야외영화 상영관 운영동
문화·여가|방송·음악·콘텐츠 제작|독립 건물/시설 내 공간|차음 외피·촬영 높이·설비 반입|industry,bca|방송스튜디오 건물,라디오방송국,음악녹음 스튜디오,팟캐스트 스튜디오,영화촬영 스튜디오,사진예술 스튜디오,애니메이션 제작센터,게임콘텐츠 제작센터,지역미디어센터,공동 영상제작센터
문화·여가|주민·청소년 문화|독립 건물|다목적실·열린 로비·작은 공연실|culture,bca|생활문화센터,지역문화원,문화의집,청소년문화의집,청소년수련관,평생학습관,다문화교류센터,어린이문화센터,노인문화센터,주민예술회관
문화·여가|공예·체험 작업장|독립 건물/점포 유형|밝은 작업창·재료실·세척·건조부|industry,museums|도예공방,목공체험관,유리공예 공방,금속공예 공방,직조체험관,염색체험관,한지공예관,판화공방,보석공예 공방,가죽공예 공방,요리체험관,전통발효체험관
문화·여가|운동·개인 훈련|독립 건물/점포 유형|층고·기구실·보호 바닥·환기|sports,industry|피트니스센터,요가스튜디오,필라테스센터,에어로빅스튜디오,복싱체육관,태권도장,유도장,검도장,펜싱장,레슬링 훈련장,댄스스튜디오,체조훈련장
문화·여가|실내 구기·라켓 운동|독립 건물|큰 무주공간·코트 채광·관람석|sports,industry|다목적 실내체육관,실내농구장,실내배구장,배드민턴 전용관,탁구장,실내테니스장,스쿼시장,실내풋살장,실내크리켓 훈련관,실내야구 연습장
문화·여가|빙상·설상·등반|독립 건물|단열 외피·특수층고·설비실|sports,industry|빙상장,아이스하키 전용관,컬링장,실내스키장,실내스노보드 훈련장,실내암벽등반장,볼더링센터,실내산악훈련관
문화·여가|수영·물놀이|독립 건물/복합시설 후보|장스팬 지붕·수조·탈의·설비동|sports,industry|실내수영장,수영교육관,다이빙전용관,수중잠수 훈련관,수중운동센터,실내워터파크,실외수영장 관리동,어린이 물놀이장 관리동
문화·여가|경기장·야외 운동 부속|독립 건물/부속동|관람석·선수 출입·장비 반입|sports,industry|종합경기장 본관,축구장 관람석동,야구장 본관,육상경기장 운영동,럭비경기장 클럽하우스,골프클럽하우스,골프연습장 건물,승마장 실내마장,양궁장 관리동,조정경기장 보트하우스,카누경기장 운영동,테니스센터 본관
문화·여가|실내 놀이·가족 여가|독립 건물/점포 유형|큰 입구·테마 실내·대기·보호 구역|sports,industry|볼링장,당구장,다트장,보드게임카페,만화카페,키즈카페,트램펄린파크,실내놀이터,가상현실 체험관,방탈출 체험관,실내 미니골프장,아케이드 게임장
문화·여가|자연·공원 방문객 시설|독립 건물/부속동|지형 순응·관찰창·그늘·탐방 입구|sports,industry|국립공원 방문자센터,생태탐방센터,습지방문자센터,산림교육센터,자연휴양림 안내동,수목원 방문자센터,지질공원 해설센터,해안탐방 안내소,탐조관찰소,숲속 체험교실,등산 안내소,동굴방문자센터
문화·여가|동식물·환경 관람|독립 건물/복합시설 후보|온실·큰 수조·서식환경 전시|industry,museums|식물원 온실,열대식물원 온실,사막식물 온실,고산식물 온실,수생식물 온실,나비생태관,곤충생태관,수족관 전시동,동물원 교육관,야생동물 구조교육관,생물다양성 전시관,생태환경박물관
문화·여가|휴양·치유·야외 레저|독립 건물/부속동|접수·탈의·장비대여·지형 연결|sports,industry|온천휴양관,스파 웰니스센터,명상센터,산림치유센터,캠핑장 관리동,글램핑장 공용동,해수욕장 편의동,수상레저 클럽하우스,서핑클럽하우스,스키장 베이스로지
문화·여가|행사·관광·기억 공간|독립 건물/복합시설 후보|집회 홀·전시·안내·서비스 동선|commercial,culture|컨벤션센터,박람회 전시장,국제회의장,관광안내센터,지역축제 운영동,기념관,문학관,문화유산 해설관,전통예술 전수관,문화재 보존과학센터,공공 수장고,야외공연장 무대동
교통|버스·도로 여객|독립 건물/승하차 구조물|버스 회차·승강장 캐노피·매표 홀|transport,industry|시외버스터미널,고속버스터미널,도시버스 환승센터,마을버스 대기소,간선급행버스 정류장 구조물,공항버스 터미널,관광버스 여객안내동,장거리버스 휴게터미널,택시 승차장 대합동,전세버스 승하차센터
교통|버스·택시 운영 정비|독립 건물/부속동|큰 정비문·차량 통과·운영 사무|transport,industry|버스 차고동,버스 정비고,버스 세차동,버스 운전원 휴게동,버스 운행관리동,택시 차고동,택시 정비고,택시 배차사무소,버스 충전 관리동,운수회사 교육동
교통|일반·광역 철도 여객|독립 건물|선로 횡단방식·대합실·승강장 연결|rail,industry|소규모 지방역사,도시 일반철도역사,고속철도역사,광역철도 환승역사,철도 종착역사,선상역사,교상역사,선하역사,지하 철도역사 입구동,보존 철도 관광역사,철도 국경역사,복합민자역사
교통|도시철도·노면전차|독립 건물/승하차 구조물|지상·고가·지하 전환·수직 출입|rail,transport|지상 지하철역사,고가 도시철도역사,지하철 출입구 건물,도시철도 환승통로 출입동,트램 정류장 구조물,트램 환승역사,경전철역사,모노레일역사
교통|철도 정비·운영|독립 건물/부속동|다중 선로문·긴 정비베이·작업 피트|rail,transport|철도 차량정비고,기관차고,고속열차 정비동,객차정비동,철도 차량세척동,철도 신호취급소,철도 운전관제센터,철도 승무원 승무동,철도 보선장비고,철도 변전소,철도 검수동,철도 자재보관동
교통|주차·보관|독립 건물/부속동|차량 경사로·층간 통풍·출입 차로|transport,industry|자주식 주차빌딩,기계식 주차타워,지하주차장 출입동,공영주차장 관리동,환승주차장 관리동,화물차 주차장 관리동,캠핑카 보관동,대형버스 주차장 관리동,자전거 주차빌딩,오토바이 보관동
교통|도로 운영·유지|독립 건물/부속동|관제창·차고·설비실·도로 접속|transport,industry|고속도로 휴게소 본관,졸음쉼터 편의동,요금소 영업동,도로 교통관제센터,터널 통합관리동,터널 환기건물,교량 관리사무소,도로 유지보수 차고동,제설장비 보관동,도로 순찰대 운영동
교통|자동차 에너지·정비·판매|독립 건물|캐노피·정비베이·차량 진출입|transport,industry|주유소 영업동,액화석유가스 충전소 관리동,수소충전소 관리동,전기차 충전라운지,자동차 정비공장,자동차 검사소,자동차 세차장 건물,타이어 전문정비점,자동차 판매전시장,렌터카 영업소,배터리 교환소,자동차 유리수리점
교통|자전거·소형 이동|독립 건물/점포/부속동|수리대·보관랙·짧은 승하차 구간|industry,transport|자전거 판매수리점,공공자전거 운영센터,자전거 대여소 건물,자전거 여행자 지원센터,전동자전거 충전보관소,공유 이동수단 정비동,전동킥보드 관리센터,자전거 안전교육센터
교통|항공 여객·출입|독립 건물/복합시설 후보|체크인 홀·출도착 분리·탑승동|aviation,industry|국내선 여객터미널,국제선 여객터미널,소형 지역공항 터미널,일반항공 터미널,비즈니스항공 터미널,공항 위성탑승동,공항 환승터미널,헬리포트 여객동,수상비행기 터미널,공항 수하물 처리동
교통|항공 정비·관제·지원|독립 건물/부속동|초대형 격납문·시야 확보·특수 설비|aviation,industry|항공기 격납고,항공기 중정비고,항공엔진 정비동,항공관제탑,접근관제센터,공항소방대 건물,공항 지상장비 정비동,공항 제빙차 차고동,공항 연료공급 관리동,항공 기내식 조리동,공항 운항지원센터,공항 기상관측동
교통|항만·수상 여객|독립 건물/승하차 구조물|수변 높이·대합실·갱웨이·검표|port,industry|국내여객선 터미널,국제여객선 터미널,크루즈 터미널,도선장 대합실,섬마을 선착장 대합동,수상버스 터미널,수상택시 승하차동,차도선 터미널,강 유람선 터미널,항만 여객출입국동
교통|항만 운영·정비|독립 건물/부속동|해상 시야·작업동·장비 반입|port,industry|항만관제센터,항만운영사무동,도선사 대기동,예선 승무원동,선박 수리작업동,선박 기관정비동,선박 안전장비 정비동,항만 하역장비 정비동,항만 검역동,항만 세관검사동,항만 보안검색동,등대 관리동
교통|화물·물류·환적|독립 건물/복합시설 후보|하역 도크·트럭 회차·크로스도킹|industry,transport,port|도시택배 집배송센터,대형 택배 허브,철도 화물역사,철도·도로 복합물류동,공항 항공화물터미널,항만 화물검사창고,컨테이너화물 집하장 건물,보세창고,냉장물류창고,냉동물류창고,소형 도시물류거점,화물자동차터미널
교통|관광·산악 교통|독립 건물/승하차 구조물|경사 대응·케이블실·승하차 데크|industry,transport|케이블카 하부역사,케이블카 상부역사,곤돌라 환승역사,산악궤도열차 역사,강삭철도 역사,스키리프트 승하차동,관광모노레일 역사,레일바이크 출발역사
교통|통합환승·교통 지원|독립 건물/복합시설 후보|보행 환승·대기·종합 안내·관제|rail,transport,industry|철도·버스 복합환승센터,공항철도 도심터미널,항만·철도 환승센터,교통약자 이동지원센터,교통정보 안내센터,운전면허시험장 본관,자동차 운전교육센터,교통안전체험관,보행교 승강기 출입동,교통통합운영센터
'''

SOURCES={
 'industry':{'title':'미국 Census 2022 NAICS 산업 분류 매뉴얼','url':'https://www.census.gov/naics/reference_files_tools/2022_NAICS_Manual.pdf','scope':'소매·수리·전문서비스·의료·숙박·식음·문화·운송 산업의 분류 틀. 아래 이름은 원문의 공식 코드와 일대일 대응하지 않음.'},
 'commercial':{'title':'URA 상업시설 안내','url':'https://www.ura.gov.sg/Corporate/Guidelines/Development-Control/Non-Residential/Commercial/Introduction','scope':'상업 용도와 독립형·포디엄/타워·연속 상가 형태의 참고.'},
 'hotel':{'title':'URA 숙박시설 안내','url':'https://www.ura.gov.sg/Corporate/Guidelines/Development-Control/Non-Residential/Hotel/Introduction','scope':'방문객 숙박시설과 부대 상업시설의 구분 참고.'},
 'bca':{'title':'싱가포르 BCA 개발 용도별 예시','url':'https://eservices.bca.gov.sg/AdvertisementLicence/SelfHelpDefinition/DevelopmentUseDefinition.html','scope':'상업·문화·공동체·체육·의료시설의 큰 범주 참고.'},
 'culture':{'title':'통계청 대전세종권 지역통계의 문화기반시설 정의','url':'https://www.kostat.go.kr/boardDownload.es?bid=5189&list_no=428959&seq=1','scope':'도서관·박물관·미술관·생활문화센터·문예회관·지방문화원·문화의집 범주 참고. 시설 수 통계는 본 조사에 인용하지 않음.'},
 'museums':{'title':'국립중앙박물관 e뮤지엄 참여관 목록','url':'https://emuseum.go.kr/m/guideUseList/museumSearchGuide','scope':'역사·생활·산업 등 다양한 주제의 실제 박물관이 존재함을 확인하는 예시.'},
 'museum-building':{'title':'국립중앙박물관 시설 개요','url':'https://www.museum.go.kr/MUSEUM/contents/M0804040000.do','scope':'전시동·수장고·교육/공연·보존시설 등 박물관 내부 기능의 참고.'},
 'sports':{'title':'URA 체육·여가시설 안내','url':'https://www.ura.gov.sg/guidelines/development-control/development-control-handbooks/non-residential/sr/','scope':'체육단지·경기장·클럽·수상레저·휴양시설의 분류 틀.'},
 'transport':{'title':'URA Master Plan 2014 범례의 교통시설 예시','url':'https://eservice.ura.gov.sg/maps/media/mp/MPUG_2014_for_map_legend.htm','scope':'주차·차고·버스터미널·도시철도차량기지·운전시험·주유 시설 예시. 과거 분류를 유형 참고로만 사용.'},
 'rail':{'title':'Network Rail 건축·역사 설계 자료','url':'https://www.networkrail.co.uk/industry-and-commercial/supply-chain/existing-suppliers/buildings-and-architecture-design-guidance/','scope':'역사 본체·출입·승강장·시설·환승을 나눠 계획하는 방식 참고.'},
 'aviation':{'title':'FAA Airport Design Challenge – Airport Buildings','url':'https://www.faa.gov/adc/7_12_module_4','scope':'여객터미널·격납고·관제탑·소방·항공지원·연료공급 건물의 구분 참고.'},
 'port':{'title':'MPA 항만 여객 승하선 지점 안내','url':'https://www.mpa.gov.sg/port-marine-ops/operations/port-infrastructure/landing-points','scope':'여객부두·페리터미널·출입국·상업 부대시설을 구분하는 예시. 항만 지원 세분류 전체를 열거한 출처는 아님.'}}

def build():
    groups=[];rows=[];seen=set();counters=Counter()
    for line in DATA.strip().splitlines():
        domain,family,unit,visual,source,names=line.split('|')
        prefix={'상업·생활':'C','문화·여가':'L','교통':'T'}[domain];counters[prefix]+=1
        gid=f'{prefix}{counters[prefix]:02d}';group={'id':gid,'domain':domain,'family':family,'unit':unit,'visual':visual,'sources':source.split(','),'count':0}
        for i,name in enumerate(names.split(','),1):
            assert name not in seen, name;seen.add(name)
            ident=f'{gid}-{i:02d}'
            note='실제 시설 유형을 바탕으로 작성한 게임 제작 후보. 독립 외관 수를 의미하지 않음.'
            if unit=='점포 유형':note='같은 상가 외피를 재사용하고 진열·입면·간판·내부 배치로 구분할 수 있음.'
            elif '복합시설' in unit:note='외관 한 동과 전체 단지/세트 범위를 구분. 복수 건물 세트는 별도 계획 필요.'
            elif '구조물' in unit or '부속동' in unit:note='건물 본체와 부속동·캐노피·출입 구조물 여부를 제작 전 확정.'
            rows.append({'id':ident,'domain':domain,'groupId':gid,'family':family,'name':name,'assetUnit':unit,'visualFocus':visual,'sourceRefs':source.split(','),'classification':'게임 제작용 편집 분류','productionNote':note,'existingAssetStatus':'미대조'})
            group['count']+=1
        groups.append(group)
    counts=Counter(r['domain'] for r in rows)
    info={'title':'상업·생활 / 문화·여가 / 교통 건물 제작 후보 분류','date':'2026-10-26','totalTypes':len(rows),'totalGroups':len(groups),'counts':dict(counts),
          'scope':'건물·점포·부속동·승하차 구조물·복합시설의 용도 후보. 공식 법정 분류나 고유 외관 모델 개수가 아님.',
          'method':'공식 분류·시설 안내의 큰 틀을 참고하고 현실 시설을 게임 제작 관점에서 직접 세분화. 출처는 범주별 참고이며 각 항목의 개별 현존 건물·실측·건축 허가를 검증한 목록이 아님.',
          'notIncluded':'주거, 대규모 공장/발전·상하수도, 군사, 종교시설은 별도 분류 대상. 차량·활주로·레일·도로 자체는 건물 목록에서 제외. 기존 보유 모델과의 일치 여부는 미조사.',
          'groups':groups,'types':rows,'sources':SOURCES}
    (OUT/'catalog.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    md=[f'# {info["title"]}', '', f'조사 기준일: {info["date"]} · {len(groups)}개 중분류 · {len(rows)}개 세부 후보', '',info['scope'],'',info['method'],'',
        '| 대분류 | 중분류 수 | 세부 후보 수 |','|---|---:|---:|']
    for domain,n in counts.items():md.append(f'| {domain} | {sum(g["domain"]==domain for g in groups)} | {n} |')
    md+=['','## 분류·중복 처리 규칙','','- 분류는 주된 이용 목적을 따른다. 박물관 안 카페는 박물관의 별도 건물 유형으로 중복 계산하지 않는다.','- 점포 용도 차이와 건물 형상 차이를 구분한다. 품목·메뉴·전시 주제 차이가 독립 외관 차이를 뜻하지 않는다.','- 도서관은 문화, 의료·복지 접점은 생활, 자동차·자전거 판매/수리는 교통으로 배정했다. 전시용 철도박물관은 문화, 실제 역사 운영은 교통이다.','- 건물·점포·부속동·구조물·복합시설 후보를 함께 포함하되 제작 단위를 표시했다. 같은 기능의 단관/멀티플렉스, 지상/고가/지하 등은 공간·구조 차이가 있어 세분화했다.','- 복합시설 후보는 전체 단지를 한 모델에 합치라는 뜻이 아니다. 단일 완성 건물을 기본으로 삼고 세트는 따로 계획한다.','- 외형 조형 포인트는 본 게임을 위한 제안이며 모든 실제 시설의 필수 구성으로 해석하지 않는다.','- 보유 모델 여부는 이번 목록과 대조하지 않았다. 전체 종의 최댓값이 아니라 후속 확장이 가능한 제작 후보 목록이다.','',f'별도 범위: {info["notIncluded"]}','', '## 중분류별 전체 목록','','| 분류 ID | 대분류 | 중분류 | 수 | 전체 세부 유형 | 외형에서 구분할 점 |','|---|---|---|---:|---|---|']
    for g in groups:
        names=' · '.join(r['name'] for r in rows if r['groupId']==g['id'])
        md.append(f'| {g["id"]} | {g["domain"]} | {g["family"]} | {g["count"]} | {names} | {g["visual"]} |')
    md+=['','## 개별 제작 ID 표','','| ID | 대분류 | 중분류 | 세부 유형 | 에셋 단위 | 제작 유의점 | 참고 출처 |','|---|---|---|---|---|---|---|']
    for r in rows:md.append(f'| {r["id"]} | {r["domain"]} | {r["family"]} | {r["name"]} | {r["assetUnit"]} | {r["productionNote"]} | '+', '.join(f'[{s}](#{s})' for s in r['sourceRefs'])+' |')
    md+=['','## 외형 바리에이션을 만드는 기준','','| 축 | 선택지 | 적용 원칙 |','|---|---|---|','| 규모 | 소형 동네형 / 중형 지역형 / 대형 거점형 | 기능·입구·지붕 구성이 달라질 때 별도 모델 |','| 대지 | 독립형 / 연속 상가형 / 모퉁이형 / 깊은 대지형 / 중정형 | 단순 회전 복제는 바리에이션으로 세지 않기 |','| 구조 | 박공 / 모임 / 평지붕 / 아치·장스팬 / 돔 / 쉘 | 기능에 맞는 실루엣 채택 |','| 시대 | 전통 / 근대 / 현대 / 재생 건축 | 창 비례·마감·입구·구조가 함께 달라지게 제작 |','| 환경 | 도시 / 교외 / 농촌 / 산악 / 해안 | 접지·차양·적설·침수 대응을 기능 지원과 구분 |','| 운영 | 공용 / 전용 / 복합 / 무인 / 시간대별 | 간판만 바꾸는 경우 공통 외피와 별도 소품으로 관리 |','| 교통 구조 | 지상 / 고가 / 지하 / 수변 / 선상·교상 | 선로·도로·수면 연결점과 보행 높이 별도 설계 |','', '## 제작 공통 규칙','','1. 기존 모델과 같은 밝은 저폴리곤·불투명 재질을 사용하고 밝은 창/창틀을 벽 앞쪽에 둔다.','2. 기존 게임 단위·축척과 출입구 높이를 기록한다. 건물마다 화면에 맞춰 확대된 썸네일을 실제 크기로 착각하지 않는다.','3. 완성 건물 한 동을 기본 단위로 삼고 단지·거리·시장 세트는 별도 계획한다.','4. 출입구 위치·방향·문 앞 대기 여유·도로/보행 연결을 확보한다. 실내는 기능별 공통 템플릿을 우선 재사용한다.','5. 물건 구매, 진료, 공연, 차량 탑승 등은 모델 외형과 별도의 게임 기능이다. 구현 상태를 메타데이터에 표시한다.','6. 역사·터미널은 승객 동선과 차량/물류 동선을 구분한다. 지하·고가·수상 연결은 현재 기능이 지원하는지 별도 확인한다.','7. 업종별 소매점은 공통 상가 외피에 진열·캐노피·서비스 출입을 조합하고, 장스팬 공연장·역사·격납고 등은 독립 실루엣을 만든다.','', '## 조사 출처','']
    for key,s in SOURCES.items():md += [f'<a id="{key}"></a>',f'- [{s["title"]}]({s["url"]}) — {s["scope"]}']
    (OUT/'classification.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    overview=[]
    for g in groups:
        names=' · '.join(r['name'] for r in rows if r['groupId']==g['id'])
        overview.append(f'<tr data-domain="{g["domain"]}"><td>{g["id"]}</td><td>{html.escape(g["family"])}</td><td>{g["count"]}</td><td>{html.escape(names)}</td><td>{html.escape(g["visual"])}</td></tr>')
    data=json.dumps(rows,ensure_ascii=False).replace('</','<\\/')
    doc='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>상업·생활 / 문화·여가 / 교통 건물 분류</title><style>*{box-sizing:border-box}body{margin:0;background:#f3f2ed;color:#253f47;font-family:Malgun Gothic,system-ui}header,main{max-width:1500px;margin:auto;padding:25px}header{background:#fffdf7}h1{font-size:27px}p{line-height:1.8}input,select,button{font:inherit;padding:10px;border:1px solid #b5c9bd;border-radius:6px;background:white}nav{display:flex;flex-wrap:wrap;gap:10px;align-items:center;position:sticky;top:0;background:#fffdf7;padding:15px 0;z-index:1}table{width:100%;border-collapse:collapse;background:white}td,th{padding:13px;text-align:left;border-bottom:1px solid #d9e1da;vertical-align:top;line-height:1.8}thead{background:#e1e9df}td:first-child{white-space:nowrap}.scroll{overflow:auto}a{color:#207c75}.badges{display:flex;flex-wrap:wrap;gap:12px}.badge{padding:12px 18px;background:#e3eee4;border-radius:8px}small{color:#607976}details{margin:20px 0}summary{cursor:pointer;font-size:19px;font-weight:bold}td:nth-child(3){min-width:130px}a[download]{margin-right:12px}@media(max-width:650px){header,main{padding:14px}table{min-width:850px}h1{font-size:23px}input{max-width:100%}}</style><header><h1>상업·생활 · 문화·여가 · 교통 건물 분류</h1><p>DATE · GROUPS개 중분류 · TOTAL개 세부 제작 후보</p><div class="badges">BADGES</div><p>공식 산업·시설 분류와 운영기관 안내를 참고해 직접 세분화한 게임 제작용 목록입니다. 점포·부속동·구조물·복합시설을 포함하므로 세부 후보 수가 서로 다른 건물 외관의 수를 뜻하지 않습니다. 기존 보유 모델 여부는 아직 대조하지 않았습니다.</p><p><a href="classification.md">전체 조사 문서</a> · <a href="catalog.json" download>개별 ID·분류 자료</a> · <a href="#sources">참고 출처</a></p><nav><input id="q" type="search" placeholder="이름·용도·분류·형태 검색" aria-label="검색"><select id="domain" aria-label="대분류"><option value="">모든 대분류</option><option>상업·생활</option><option>문화·여가</option><option>교통</option></select><select id="family" aria-label="중분류"><option value="">모든 중분류</option>OPTIONS</select><span id="count" aria-live="polite"></span></nav></header><main><details><summary>전체 중분류 한눈에 보기</summary><div class="scroll"><table><thead><tr><th>ID</th><th>중분류</th><th>수</th><th>전체 유형</th><th>조형 포인트</th></tr></thead><tbody>OVERVIEW</tbody></table></div></details><div class="scroll"><table><thead><tr><th>ID</th><th>대분류</th><th>중분류</th><th>세부 유형</th><th>에셋 단위</th><th>외형 포인트</th><th>제작 시 구분</th><th>참고</th></tr></thead><tbody id="body"></tbody></table></div><details><summary>외형 바리에이션과 제작 규칙</summary><p>규모(동네·지역·거점), 대지(독립·연속·모퉁이·중정), 지붕/구조(박공·평지붕·장스팬·돔), 시대(전통·근대·현대·재생), 환경(도시·농촌·산악·해안), 교통 높이(지상·고가·지하·수변)를 조합합니다. 단순 색 변경·회전은 구조 바리에이션으로 세지 않습니다.</p><p>기존 밝은 저폴리곤·불투명 재질과 게임 단위를 유지하고, 한 동을 기본으로 입구·도로 연결·실내 유형을 기록합니다. 구매·진료·공연·탑승 기능은 외형과 별도입니다. 세트는 별도 계획으로 관리합니다.</p></details><section id="sources"><h2>조사 출처와 적용 범위</h2><p>출처는 범주별 참고 자료입니다. 모든 항목의 실제 건물이나 실측 도면을 개별 조사한 목록은 아닙니다. 현재 법정 용도·허가 기준을 제시하지 않습니다.</p>SOURCES</section></main><script>const rows=DATA,sources=SRC;const $=s=>document.querySelector(s);function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}function render(){const q=$('#q').value.trim().toLowerCase(),domain=$('#domain').value,family=$('#family').value;const chosen=rows.filter(r=>(!domain||r.domain===domain)&&(!family||r.groupId===family)&&(!q||[r.id,r.name,r.domain,r.family,r.assetUnit,r.visualFocus].join(' ').toLowerCase().includes(q)));$('#count').textContent=chosen.length+' / '+rows.length+'개';$('#body').innerHTML=chosen.map(r=>'<tr><td>'+r.id+'</td><td>'+r.domain+'</td><td>'+esc(r.family)+'</td><td><strong>'+esc(r.name)+'</strong></td><td>'+esc(r.assetUnit)+'</td><td>'+esc(r.visualFocus)+'</td><td><small>'+esc(r.productionNote)+'</small></td><td>'+r.sourceRefs.map(s=>'<a target="_blank" rel="noopener" href="'+sources[s].url+'">'+esc(s)+'</a>').join(' · ')+'</td></tr>').join('')}$('#q').oninput=render;$('#domain').onchange=()=>{$('#family').value='';for(const option of $('#family').options)option.hidden=!!option.dataset.domain&&!!$('#domain').value&&option.dataset.domain!==$('#domain').value;render()};$('#family').onchange=render;render();</script></html>'''
    badges=''.join(f'<span class="badge">{d} <strong>{n}</strong>종</span>' for d,n in counts.items())
    options=''.join(f'<option value="{g["id"]}" data-domain="{g["domain"]}">{g["id"]} {g["family"]} ({g["count"]})</option>' for g in groups)
    refs=''.join(f'<p><a href="{s["url"]}" target="_blank" rel="noopener">{html.escape(s["title"])}</a><br><small>{html.escape(s["scope"])}</small></p>' for s in SOURCES.values())
    for key,value in [('DATE',info['date']),('GROUPS',str(len(groups))),('TOTAL',str(len(rows))),('BADGES',badges),('OPTIONS',options),('OVERVIEW',''.join(overview)),('SOURCES',refs),('DATA',data),('SRC',json.dumps(SOURCES,ensure_ascii=False))]:doc=doc.replace(key,value)
    (OUT/'index.html').write_text(doc,encoding='utf-8')
    (OUT/'README.md').write_text('# 건물 용도 조사 자료\n\n`index.html`: 검색·분류 가능한 전체 표.\n\n`classification.md`: 중분류별 모든 이름, 개별 ID 표, 외형 바리에이션과 제작 규칙, 출처.\n\n`catalog.json`: 후속 제작에 사용할 안정적인 ID와 분류 데이터.\n\n게임 코드·에셋 카탈로그를 바꾸거나 새 모델을 제작한 작업이 아닙니다. 수치는 이번 조사에서 직접 세분화한 용도 후보 수입니다.\n',encoding='utf-8')
    print(json.dumps({'groups':len(groups),'total':len(rows),'counts':dict(counts),'path':str(OUT)},ensure_ascii=False))

if __name__=='__main__':build()
