from pathlib import Path
import json,re,html,collections

ROOT=Path(__file__).resolve().parents[3]
GAME=ROOT/'experiments/eduworld-3d-prototype'
OUT=GAME/'assets/library/buildings/research/missing-facility-types-2026-10-27'
OUT.mkdir(parents=True,exist_ok=True)
SOURCES={
'epa':['EPA 산업부문 분류','https://www.epa.gov/npdes/industrial-stormwater-fact-sheet-series','산업군의 실재·공정 구분 근거. 아래 세부 후보의 외형 설계는 자체 제안이다.'],
'minerals':['EPA 광물 제품 산업','https://www.epa.gov/ghgreporting/ghgrp-minerals','시멘트·유리·석회 등 광물 제품 산업 구분.'],
'doeindustry':['DOE 에너지 집약 산업','https://www.energy.gov/cmei/ito/energy-intensive-industries','금속·화학·식품·산림제품 산업 구분.'],
'port':['로테르담항 터미널 분류','https://www.portofrotterdam.com/en/logistics/storage-and-transhipment/terminals','컨테이너·건화물·액체화물·개별화물·LNG의 대표 분류.'],
'tank':['LBC Rotterdam 운영 시설','https://www.lbctt.com/location/lbc-rotterdam/','저장탱크·선석·트럭/철도 이송과 혼합·충전 시설의 실례.'],
'lng':['로테르담항 LNG','https://www.portofrotterdam.com/en/logistics/cargo/lng','LNG 저장·환적·벙커링 체계의 실례.'],
'imo':['IMO 항만 폐기물 수용시설','https://www.imo.org/en/ourwork/environment/pages/port-reception-facilities.aspx','선박 발생 폐기물의 육상 수용시설 분류 근거.'],
'hbn':['NHS 의료시설 설계 지침 목록','https://www.england.nhs.uk/estates/health-building-notes/','진료·입원·정신건강·신장·모자 등 의료시설군의 공간 구분 근거.'],
'cancer':['NHS 암 치료 시설','https://www.england.nhs.uk/publication/cancer-treatment-facilities-planning-and-design-hbn-02-01/','항암·방사선 치료 부문 구분.'],
'tissue':['NHSBT 조직은행','https://www.nhsbt.nhs.uk/tissue-and-eye-services/about-us/our-tissue-bank/','조직 기증·처리·은행 시설의 실례.'],
'doe':['DOE 공동이용 연구시설','https://science.osti.gov/User-Facilities/User-Facilities-at-a-Glance','광원·가속기·융합·나노·환경 연구시설의 유형 근거.'],
'nsf':['NSF 물리과학 연구시설','https://www.nsf.gov/mps/facilities','천문·중력파·중성미자·고자기장 시설 분류.'],
'nist':['NIST 공동이용 시설','https://www.nist.gov/user-facilities','중성자 계측·나노 가공 시설의 실례.'],
'energy':['NLR 연구시설','https://www.nlr.gov/research/partnering-facilities','태양전지·바이오에너지·수소 등 연구시설의 실례.'],
'water':['CDC 정수 과정','https://www.cdc.gov/drinking-water/about/how-water-treatment-works.html','응집·침전·여과·소독의 기능 구분.'],
'wastewater':['뉴욕 DEP 하수처리 과정','https://www.nyc.gov/site/dep/water/wastewater-treatment-process.page','하수처리·자원회수 공정의 기능 구분.'],
'watert':['EPA 정수 기술','https://www.epa.gov/sdwa/overview-drinking-water-treatment-technologies','고도처리·흡착·산화 등 처리 기술 구분.'],
'rail':['Network Rail 2026 네트워크 명세','https://www.networkrail.co.uk/wp-content/uploads/2024/11/2026-Network-Statement.pdf','철도 서비스 시설·접근 체계 참고. 개별 세부 장비 존재 증명은 별도 필요.'],
'depots':['영국 ORR 차량기지 접근 안내','https://www.orr.gov.uk/rail-guidance-compliance/network-access/station-depot/depot-access','철도 차량기지·서비스 시설의 실재 범주 근거.'],
'faa':['FAA 항행시설','https://www.faa.gov/air_traffic/publications/aim_html/chap1_section_1.html','항행 보조시설의 기술별 구분.'],
'faalights':['FAA 공항 등화 문서 목록','https://www.faa.gov/airports/resources/advisory_circulars/index.cfm/go/document.list/?appliedFacets=%7B%22subjectclass%22%3A%22150%2F5340%22%7D','공항 등화 설비군 참고.'],
'nasa':['NASA 풍동 시험 가이드','https://www.nasa.gov/wp-content/uploads/2024/08/wind-tunnel-test-guide-2024-revised-v2.pdf','풍동·추진 시험시설 구분.'],
'jaxawind':['JAXA 풍동 시설','https://www.aero.jaxa.jp/eng/facilities/windtunnel/','저속·고속·극초음속 풍동의 실례.'],
}

# group(field, subgroup, current model anchor substring, source refs, functional objective,
# scope, confidence/refinement, candidates name:distinctive proposed silhouette).
groups=[]
def G(field,sub,anchor,src,fun,scope,ref,items):
    groups.append(dict(field=field,sub=sub,anchor=anchor,src=src.split(),fun=fun,scope=scope,ref=ref,items=[x.strip().split(':',1) for x in items.split(';') if x.strip()]))

G('산업·제작','철강·주조','대장간','epa doeindustry','금속 원료를 용융·성형·압연하는 생산 공정','한정 부지 세트',False,'''고로 제철 설비:수직 고로·열풍로·원료 벨트;전기로 제강동:집진관·장스팬 용해동;연속주조동:긴 주조 라인·증기 배출 지붕;열간압연 공장:매우 긴 작업동·롤 반출문;냉간압연 공장:코일 적치장·채광 지붕;강관 제조 공장:관재 랙·직선 출하동;금속 단조 공장:높은 프레스동·소형 가열로;철 주물 공장:주형 반입문·모래 사일로;정밀 주조 공장:왁스·주형 구역이 분리된 동;표면 도금 공장:처리조동·국소 배기 덕트''')
G('산업·제작','비철·기초 소재','대장간','epa doeindustry','비철금속과 기초 산업소재를 가공하는 공정','독립 건물+부속 설비',False,'''알루미늄 제련소:반복 전해동·전력 설비;구리 정련 공장:전해동·금속판 적치;알루미늄 압출 공장:긴 압출동·빌릿 랙;동선 인발 공장:와이어 드럼·인발 라인;금속 분말 제조동:밀폐 분급탑·분말 용기;초경 공구 소결동:소결로 배기·작은 제품 출하구;금속 열처리 공장:연속로·냉각조;금속 재용해 공장:스크랩 장입구·용해로;산업용 합금 제조동:도가니 구역·재료 사일로;희토류 분리 정제동:분리 공정동·용액 탱크''')
G('산업·제작','광물·건재','한지','minerals epa','비금속 원료를 건설용 제품으로 생산하는 공정','독립 건물+부속 설비',False,'''시멘트 소성 공장:회전로·예열탑·분체 사일로;레미콘 배치 플랜트:골재 빈·배합 타워;아스팔트 혼합 플랜트:가열 드럼·역청 탱크;벽돌 소성 공장:긴 터널 가마·벽돌 적치;기와 제조 공장:성형동·기와 건조 랙;판유리 제조 공장:장대 용융동·판재 출하구;유리병 제조 공장:용융로동·병 운반 라인;석회 소성 공장:수직 소성로·석회 사일로;석고보드 제조 공장:판재 건조동·수평 출하문;석재 절단 가공장:블록 적치·대형 절단 차양''')
G('산업·제작','화학·고분자','친환경 에너지','epa doeindustry','반응·분리·성형을 통해 화학 제품을 생산하는 공정','한정 부지 세트',False,'''정유 증류 설비:분별탑·열교환기·배관랙;석유화학 분해 설비:가열로·분해탑;비료 제조 공장:반응탑·비료 포장동;산업용 가스 분리 공장:극저온 분리탑·저장탱크;수지 중합 공장:반응기동·펠릿 사일로;플라스틱 사출 공장:성형동·금형 반입문;고무 타이어 제조 공장:혼련동·타이어 적치;도료 제조 공장:배합동·안료 투입구;세제 제조 공장:혼합탱크·충전 라인;화장품 제조 공장:청정 제조동·소형 충전동''')
G('산업·제작','전자·정밀 제조','로봇','epa','전자·광학 부품을 청정 환경에서 제작하는 공정','독립 건물+부속 설비',False,'''반도체 웨이퍼 팹:무창 청정동·대형 공조층;반도체 패키징 공장:검사동·청정 출하 전실;디스플레이 패널 공장:평평한 대형 청정동;인쇄회로기판 공장:습식처리 배기·PCB 출하동;전자부품 실장 공장:조립동·부품 입고 도크;광학 렌즈 제조동:연마 구역·계측 창;광섬유 인발 공장:높은 인발탑·원료동;배터리 셀 제조 공장:건조실동·전극 반입구;배터리 팩 조립 공장:팩 검사 라인·모듈 출하구;태양광 모듈 제조 공장:패널 적층동·프레임 적치''')
G('산업·제작','기계·운송기기 제조','자동차 정비공장','epa','부품을 가공·조립하여 기계를 출하하는 생산 공정','독립 건물+부속 설비',False,'''자동차 차체 프레스 공장:높은 프레스동·코일 반입문;자동차 도장 공장:도장 부스동·필터 설비;자동차 최종조립 공장:긴 조립동·출고 캐노피;농기계 제조 공장:대형 완성기 주기장;건설기계 제조 공장:높은 조립동·중량 출하장;철도차량 제작 공장:다중 관통 선로·출하동;항공기 최종조립 공장:초대형 활주문·조립 베이;산업용 펌프 제조 공장:수압 시험동·펌프 적치;공작기계 제조 공장:기계 반출문·절삭칩 집하;풍력 블레이드 제조 공장:매우 긴 금형동·블레이드 야적''')
G('산업·제작','식품·음료 생산','유제품','epa doeindustry','식재료를 가공·살균·포장하여 식품을 생산하는 공정','독립 건물+부속 설비',False,'''곡물 제분 공장:높은 제분동·곡물 사일로;사료 배합 공장:배합탑·원료 빈;도축·육가공장:위생 구역 분리·냉장 출하;수산물 통조림 공장:증자동·캔 출하 도크;냉동식품 제조 공장:위생동·급속냉동 구역;식용유 착유 공장:압착동·유지 저장탱크;설탕 정제 공장:결정화동·당밀 탱크;전분 제조 공장:분리동·건조탑;음료 병입 공장:병 세척동·물류 캐노피;제과 제빵 대량생산 공장:오븐 배기·밀가루 사일로''')
G('산업·제작','목재·종이·섬유 생산','직조','epa','목질·섬유 원료를 산업제품으로 가공하는 공정','독립 건물+부속 설비',True,'''산업 제재소:원목 데크·톱밥 배관;합판 제조 공장:단판 적치·열압착동;목재 건조 가마동:반복 건조실 문·증기 배관;펄프 제조 공장:증해탑·회수 보일러;골판지 제조 공장:종이 롤 입고·시트 출하;산업용 종이 코팅 공장:장대 코팅동·롤 보관;면사 방적 공장:채광 지붕·면화 반입;산업용 직물 제직 공장:긴 직조동·보빈 출하;직물 염색 가공 공장:염색동·수처리 부속;봉제 의류 공장:재단동·원단 하역문''')
G('산업·제작','자원 회수·재제조','자원순환','epa','폐제품을 재료 또는 사용 가능한 제품으로 회수하는 공정','한정 부지 세트',True,'''폐전기전자 분해 공장:분해동·회수 소재 빈;폐배터리 재활용 공장:전처리동·폐액 탱크;폐타이어 파쇄 공장:타이어 야적·파쇄 차양;폐유 재정제 공장:정제탑·폐유 탱크;폐플라스틱 재생펠릿 공장:세척동·펠릿 사일로;폐유리 선별 공장:색상별 컬릿 빈;금속 스크랩 파쇄장:차폐벽·파쇄동·분류 빈;폐자동차 해체장:액체 회수동·차체 랙;재생 섬유 해체 공장:의류 압축 베일·해체동;산업기계 재제조 공장:분해 세척동·재조립 베이''')
G('산업·제작','생산 지원·특수 제작','금속공예','epa','전용 공정과 검사를 제공하는 생산 지원 기능','독립 건물+부속 설비',False,'''산업용 금형 제작소:금형 출하문·중량 이송구;산업용 3D프린팅 센터:분말 취급동·출력 셀;비파괴검사 시험동:차폐 검사 베이·대형 반입문;산업 교정 시험소:방진 기초·안정 공조동;수출 목재포장 제작소:상자 적치·열처리실;산업용 세척 공장:세정동·폐액 분리구;산업 세탁 공장:오염·청결 도크 분리;의약품 원료 합성 공장:반응동·청정 출하;의약품 무균 충전 공장:청정동·멸균 반입 전실;의료기기 조립 공장:검사동·소형 청정 출하''')

G('해양·항만','컨테이너·일반화물','컨테이너 화물','port','선박과 육상 사이의 화물 하역·분류 지원','한정 부지 세트',True,'''안벽 컨테이너 크레인 구역:해측 캔틸레버·레일;자동화 컨테이너 야드:규칙적인 블록·자동 문형 크레인;컨테이너 수리 세척동:컨테이너 관통 베이·오수받이;냉동컨테이너 전원장:플러그 랙·점검 통로;컨테이너 계근 게이트:계근대·인식 포털;빈 컨테이너 검사장:검사 차양·분리 적치;중량물 전용 부두:강화 안벽·대형 리프팅 구역;프로젝트 화물 조립장:넓은 평탄장·임시 지지대;RoRo 자동차 하역 램프:선박 연결 경사 램프;항만 목재 하역장:목재 적치·넓은 하역 차양''')
G('해양·항만','건화물·곡물','항만 화물검사','port','건화물을 받아 저장·계량·선적하는 공정','한정 부지 세트',False,'''항만 곡물 엘리베이터:수직 사일로·선적 갤러리;석탄 하역 야드:방진벽·스태커 벨트;철광석 하역 야드:광석 더미·리클레이머 레일;항만 시멘트 터미널:분체 사일로·밀폐 배관;항만 비료 터미널:밀폐 창고·벌크 이송통로;항만 목재칩 터미널:칩 야적·대형 호퍼;항만 골재 터미널:골재 칸막이·선적 벨트;벌크 화물 샘플링동:컨베이어 분기·시험 부속동;항만 사일로 집진 설비:필터 탑·밀폐 로딩 벨로즈;건화물 선적기 부두:길게 돌출한 선적 붐''')
G('해양·항만','액체·가스','항만 운영','port tank lng','액체·가스 화물을 육해상 사이에 저장·이송하는 기능','한정 부지 세트',False,'''원유 탱크 터미널:대형 부유지붕 탱크·방유제;석유제품 탱크 터미널:여러 소형 탱크·분리 배관;LNG 수입 터미널:원통 저온 탱크·기화 설비;LPG 저장 터미널:구형 저장탱크·냉각 배관;액체화학품 터미널:재료별 탱크·독립 로딩암;식물성 유지 터미널:보온 탱크·가열 배관;항만 액체 혼합 충전동:배합 탱크·드럼 충전 베이;선박 연료 벙커링 부두:해측 로딩암·비상 차단실;항만 파이프라인 펌프동:펌프 쉘터·배관 매니폴드;선박 육상전원 공급소:전력 변환동·케이블 릴''')
G('해양·항만','조선·선박 수리','선박 수리','epa port','선체 건조·검사·상하가를 수행하는 기능','한정 부지 세트',True,'''건식 도크:직사각 함몰 수조·도크 게이트;부유식 도크 정박장:양측 벽체·접속 부교;선박 인양 슬립웨이:물속으로 이어진 경사 레일;보트 트래블리프트 상하가장:수직 인양 통로·개방 수로;선체 블록 조립동:블록 반출문·대형 크레인;선체 도장 블라스팅동:밀폐 고층 작업동·집진탑;선박 의장 부두:긴 접안면·설비 접속함;선박 프로펠러 가공동:원형 부품 적치·중량 반입문;선박 해체 작업장:차폐 처리 구역·선체 인양대;해양플랜트 제작 야드:대형 모듈 적치·해측 출하''')
G('해양·항만','어항·수산 생산','수산물 위판','port epa','어획물 처리와 수산 종자·양식을 지원하는 기능','독립 건물+부속 설비',False,'''어항 제빙 공장:얼음 저장탑·빙송 슈트;어선 급수 보급소:급수 헤더·부두 접속함;어구 건조 수선장:긴 걸이대·수선 차양;패류 정화 처리동:반복 정화 수조·해수 배관;수산 종자 부화장:부화동·유생 수조;순환여과 육상양식장:원형 사육조·여과동;해조류 종묘 배양동:배양 수조·차광 온실;어류 백신·검역 사육동:분리 수조·위생 전실;양식 사료 급이 플랫폼:사료 사일로·해상 접속 데크;활어 출하 집하장:활어 수조·수조차 하역구''')
G('해양·항만','항만 환경·안전','항만 검역','imo port','선박 폐기물 수용과 항만 방재를 수행하는 기능','독립 건물+부속 설비',True,'''선박 폐유 수용소:유수 분리 탱크·호스 스테이션;선박 오수 수용소:오수 펌프함·밀폐 수조;선박 고형폐기물 수용동:종류별 분리 도크;선박 잔류화물 수용소:밀폐 하역·세척 수거조;항만 유출유 방제기지:오일붐 랙·회수장비고;항만 소방정 지원기지:수변 차고·보트 접안;항만 위험물 긴급 격리장:방유 격벽·격리 베이;항만 방사선 검색 포털:차로 양측 검출 기둥;항만 잠수 지원동:잠수장비실·해측 작업 데크;선원 복지 회관:수변 진입·생활지원 공용동''')
G('해양·항만','수로·연안 토목','등대 관리','port','항로 수위·흐름·접안을 유지하는 기반시설','옥외 고정 설비',False,'''항만 갑문:쌍문 수로·측면 조작 데크;조석 차단 수문:다연식 게이트·수문 제어실;선박 통항 운하 리프트:선박 수조·수직 인양 구조;파제제 방파벽:긴 소파벽·정비 통로;케이슨 제작장:다수 거푸집·진수 슬립;항로 준설토 중간 처리장:탈수 구획·침전지;항만 부표 정비기지:부표 적치·인양 데크;항만 계류 돌핀:독립 말뚝 플랫폼·연결 보행교;해수 취수 펌프장:취수구·스크린동;해안 배수 펌프장:토출관·수문 접속동''')
G('해양·항만','해양 에너지·해저 연결','해양심해','port energy','해양 에너지와 해저 연결망의 육상 접점을 지원하는 기능','한정 부지 세트',False,'''해상풍력 조립 항만:터빈 부품 랙·넓은 조립장;해상풍력 운영정비기지:해측 작업선 데크·부품고;해저케이블 육양국:케이블 관로·육상 접속동;해저케이블 적재장:원형 케이블 캐러셀;해저배관 접안 기지:파이프 랙·해측 반출구;ROV 정비 시험동:수조·대형 작업문;파력발전 실증 육상부:유압 모듈동·해측 배관;조류발전 정비기지:터빈 인양대·수변 차양;해양 계측부이 조립동:부이 세로 조립 베이;해수온도차 발전 실증동:대구경 취배수관·열교환동''')

G('의료·돌봄','응급·중환자','내과 의원','hbn','응급 처치와 고도 관찰·치료를 제공하는 진료 공간','부속동/실내 모듈',False,'''권역 응급의료센터:구급차 캐노피·응급 전용 입구;외상소생 구역:병상형 소생 베이·장비 붐;성인 중환자실:관찰 스테이션·단독 병실;소아 중환자실:보호자 전실·소아 관찰실;신생아 집중치료실:보육기 구역·모유 준비실;화상 집중치료동:격리 병실·세정 처치 구역;응급 수술부:수술실·오염/청결 동선;고압산소 치료실:압력 챔버·장비 반입 전실;병원 응급제독실:외부 샤워 동선·격리 배수;재난의료 이동병원 전개장:텐트 베이·임시 구급차 동선''')
G('의료·돌봄','영상·치료 기술','건강검진','hbn cancer','전용 장비와 차폐·관찰 공간을 사용하는 진단·치료','부속동/실내 모듈',True,'''MRI 검사부:자기 차폐실·조정실 창;CT 검사부:환형 검사장비·환자 대기실;PET 검사부:주사·안정·촬영실 분리;방사선 치료 벙커:두꺼운 벽·미로형 진입;양성자 치료동:큰 장비동·차폐 치료실;항암 주간주사실:연속 처치 의자·간호 관찰대;인공신장 투석실:반복 투석 베이·정수 부속실;심혈관 조영실:시술실·준비실·관찰창;내시경 검사부:검사실·세척실의 분리;수면검사실:침실형 검사실·관찰 부스''')
G('의료·돌봄','감염·공중보건','건강검진','hbn','감염 관리와 지역 보건 활동을 제공하는 공간','독립 건물+부속 설비',True,'''음압 격리병동:전실·독립 배기탑;감염병 선별검사동:일방향 접수·검체 전달창;결핵 전문 진료동:분리 대기·환기 처치실;검체 채취 센터:개별 채취 부스·검체 인계창;예방접종 전용센터:예진·접종·관찰 구획;보건소 건강증진동:운동 교육실·상담 입구;보건지소:소규모 처치실·지역 대기실;공중보건 검사소:시료 반입구·실험대 구역;이동건강검진차 지원기지:검진차 주차 베이·물품실;정신건강복지센터:차분한 상담 동선·작은 모임실''')
G('의료·돌봄','모자·아동','소아청소년과','hbn','산모·영유아와 아동의 치료·발달 지원 공간','부속동/실내 모듈',True,'''분만센터:분만실·산모 관찰실;조산원:가정형 분만실·산모 휴식실;산후조리원:모자실·신생아 관찰실;모유 수유 지원실:독립 수유석·세척 준비대;난임 시술센터:시술·배양실·회복 구역;어린이 재활병동:넓은 놀이형 치료 동선;아동 발달평가센터:관찰실·감각 평가 구역;소아 완화의료 쉼터:가족 병실·보호자 휴식실;어린이 병원학교:침상 접근 가능한 교실;의료적 돌봄 아동 단기쉼터:돌봄 병실·의료장비 보관''')
G('의료·돌봄','정신건강·회복','가족상담','hbn','정신건강 치료와 회복을 지원하는 안전한 생활 공간','부속동/실내 모듈',True,'''정신과 급성기 입원동:관찰 가능한 공용실·안전 중정;정신과 회복 재활주거:생활훈련 부엌·소규모 침실;중독 치료 입원동:관찰 병실·그룹치료실;섭식장애 치료실:식사지원실·상담 구역;치매 전문 병동:순환 복도·인지 단서 문;정신응급 안정실:완충 전실·관찰실;청소년 정신건강 병동:학습실·가족 면담실;산모 정신건강 입원실:모자 동반 병실·상담 공간;트라우마 회복센터:독립 상담실·휴식 정원;정신건강 주간병원:주간 활동실·돌봄 상담 입구''')
G('의료·돌봄','고령·장애·생활돌봄','노인주간','hbn','장기 생활 돌봄과 자립 지원을 제공하는 생활 공간','독립 건물+부속 설비',True,'''노인요양시설:반복 생활실·돌봄 스테이션;공동생활형 소규모 요양집:공용 거실·소수 침실;치매전담 요양시설:안전 중정·연속 회유 동선;장애인 단기거주시설:보조장비 수납·단기 생활실;장애인 자립생활 체험주택:높이조절 부엌·넓은 욕실;중증장애인 거주시설:리프트 동선·공용 돌봄실;장애인 직업재활 작업장:낮은 작업대·보조기기 보관;시각장애 생활훈련센터:점자 안내·촉각 훈련 복도;청각장애 의사소통센터:시각 알림·상담 부스;야간·긴급 돌봄 쉼터:단기 침실·야간 접수''')
G('의료·돌봄','재활·보조공학','재활치료','hbn','신체 기능 회복·생활 적응·보조기 활용을 지원','부속동/실내 모듈',True,'''수중 재활치료실:경사 입수 풀·풀 리프트;보행 분석실:직선 측정 보행로·카메라 기둥;로봇 보행 재활실:하네스 프레임·장비 레일;작업치료 생활훈련실:모형 부엌·세면·식사 구역;언어치료실:소규모 치료 부스·관찰창;심장 재활운동실:관찰 가능한 운동 베이;호흡 재활치료실:호흡 장비·운동 측정석;의지·보조기 제작소:석고 작업실·피팅 보행로;휠체어 피팅·수리센터:시승 경사로·수리 베이;운전 재활평가실:운전 시뮬레이터·승하차 훈련''')
G('의료·돌봄','의료 지원·완화돌봄','약국','hbn tissue','의료 재료·위생 지원과 말기 돌봄을 제공','독립 건물+부속 설비',True,'''혈액원 처리·공급센터:검체 입고·냉장 출하 분리;헌혈의집:채혈 의자·헌혈자 휴식실;인체조직은행:검체 전실·저온 보관;제대혈은행:저온 저장실·시료 인계창;중앙멸균공급실:오염 반입·멸균·청결 출하;병원 조제실:조제대·약품 인계창;의료세탁 지원동:오염 린넨·청결 린넨 분리;독립형 호스피스:가족 동반 병실·작은 정원;임종가족 돌봄 쉼터:가족 휴식실·조용한 출입;방문간호 지원센터:간호물품고·방문차 승하차''')

G('과학·환경','천문·우주 관측','시민천문대','nsf','천문 신호를 관측하거나 우주 비행체를 지원하는 연구','한정 부지 세트',True,'''전파망원경 관측소:거대 접시·수신동;태양 관측 타워:높은 태양망원경·관측동;간섭계 망원경 배열:반복 소형 망원경·연결 통로;중력파 관측소:긴 직교 관측 팔·중앙동;중성미자 검출 관측소:검출 수조동·작업 지원동;우주전파 지상국:안테나 군·수신 처리동;위성 조립 청정동:높은 청정 홀·이송문;위성 환경시험동:진공 챔버·진동 시험 베이;우주추적 레이더 기지:레이더 면·전자장비동;로켓 엔진 시험대:수직 시험탑·차염 수로''')
G('과학·환경','입자·소재·계측','양자 컴퓨팅','doe nist','입자 빔·고성능 장비로 물질을 측정·제작하는 연구','독립 건물+부속 설비',True,'''방사광 가속기 연구소:링형 실험동·접선 빔라인;선형 가속기 실험동:직선 긴 터널·서비스동;중성자 산란 실험동:방사형 실험홀·차폐 구역;고자기장 연구동:자석 장비실·냉각 플랜트;전자현미경 센터:방진 실험실·안정 공조;나노팹 공정동:청정 베이·설비층;초고속 레이저 연구동:광학 실험실·차광 전실;정밀 길이표준 연구동:온도안정실·긴 계측로;음향 무향실동:쐐기 흡음실·분리 기초;전파 무반사 시험동:차폐실·흡수체 실험 베이''')
G('과학·환경','생명·농업 연구','식물 종자','doe','생물 자원과 농업 생산체계를 실험·보존하는 연구','독립 건물+부속 설비',True,'''유전체 분석 센터:시료 전처리·분석실;생물안전 연구동:단계별 전실·독립 공조;식물 생장조절 실험동:기후챔버·식물 반입구;식물 표현형 분석 온실:카메라 레일·계측 온실;작물 병리 연구동:격리 재배실·시료 처리실;농업 토양시험소:토양 건조실·분석실;곤충 사육 연구동:온습도 사육실·해충 방지 전실;해양 생물 배양 연구동:실험 수조·해수 처리실;미생물 발효 파일럿동:발효조·배양 지원동;유전자원 냉동보존동:저온 탱크실·시료 반입''')
G('과학·환경','지구·대기 실험','지진 관측','doe nsf nasa','지구 환경과 대기 현상을 관측·재현하는 연구','독립 건물+부속 설비',True,'''대기화학 관측탑:다층 흡입탑·분석동;대기복사 관측장:분산 계측기·작은 장비함;구름 물리 실험동:구름 챔버·수직 계측;기후환경 챔버동:대형 기후실·기계실;지반 원심모형 실험동:회전 실험실·차폐벽;대형 지진 진동대 실험동:강한 시험바닥·높은 반입문;암석 고압 실험실:압력 장비·시료 가공실;얼음 코어 보존 연구동:냉동 창고·저온 분석실;화산 가스 관측소:가스 흡입구·내후 장비함;토석류 실험 수로장:경사 수로·토사 회수조''')
G('과학·환경','상수·재이용','친환경 에너지','water watert','원수를 정수하고 저장·공급하거나 재이용하는 기능','한정 부지 세트',False,'''정수장 응집·침전지:수로·직사각 침전조;급속여과동:반복 여과 셀·세척 배관;정수장 오존 처리동:오존 발생실·접촉조;활성탄 흡착 처리동:흡착조·탄 반출구;막여과 정수동:멤브레인 랙·세정 설비;해수담수화 플랜트:압력관 랙·전처리동;배수지 관리동:매설 저수조·상부 점검구;상수도 가압장:펌프동·대구경 송수관;빗물저류·재이용동:저류조·여과 모듈;물재이용 실증 플랜트:모듈형 처리열·계측실''')
G('과학·환경','하수·폐기물 처리','자원순환','wastewater epa','오염수를 정화하고 부산물을 처리·회수하는 기능','한정 부지 세트',True,'''하수 유입 스크린동:바 스크린·협잡물 배출;하수 폭기조:다연식 개방 수조·송풍동;하수 최종침전지:원형 조·방사형 교량;하수 소화조:달걀형 탱크·가스 배관;슬러지 탈수동:탈수기동·케이크 출하;하수 자외선 소독동:수로형 소독실·전기실;폐기물 소각장:높은 굴뚝·폐기물 피트동;음식물 바이오가스 시설:밀폐 투입동·소화탱크;퇴비화 처리장:발효 베이·통기 지붕;매립지 침출수 처리장:침출수 조·가스 포집관''')
G('과학·환경','생태·환경 조사','생태탐방','doe imo','생태 자원 보존과 오염·위해요인을 조사하는 시설','독립 건물+부속 설비',True,'''야생동물 치료 재활동:진료동·분리 회복 우리;해양동물 구조 재활센터:회복 풀·인양 데크;야생조류 충돌 재활동:비행 재활망·조용한 치료실;생태 시료 장기보관동:시료 정리실·저온 저장;환경독성 시험소:시험실·수질 사육실;환경 방사능 감시소:계측 마스트·검출 실험실;토양오염 정화 실증장:토양 처리 셀·차폐 차양;대기질 측정소:흡입구 마스트·분석 캐비닛;하천 수질 자동측정소:취수관·작은 계측동;악취 분석 시험소:밀폐 채취실·분석 부스''')
G('과학·환경','에너지 연구·실증','친환경 에너지','energy doe','전력·열·연료 기술을 시험·실증하는 연구','한정 부지 세트',True,'''수소 수전해 실증동:전해조·기체 처리 설비;연료전지 시험동:시험 스택·안전 배기;배터리 안전성 시험동:격리 시험 셀·방폭 배기;태양전지 성능시험장:다양한 패널 랙·계측동;풍력 드라이브트레인 시험동:대형 구동축·중량 반입;핵융합 토카막 실험동:원형 장치홀·전원동;지열 시추 실증장:시추기 기초·열교환동;태양열 집열 실증장:반사경 열·수열 설비;마이크로그리드 실증단지:전력 모듈·계측 배전실;열에너지 저장 시험동:축열 탱크·순환 배관''')
G('과학·환경','공학 시험·환경 재현','로봇','nasa jaxawind nist','실제 환경과 구조 하중을 재현하는 공학 시험','독립 건물+부속 설비',True,'''저속 풍동 실험동:폐회로 덕트·시험구간;초음속 풍동 실험동:압축 공기동·노즐 구역;화재 내화 시험동:시험로·연기 처리탑;건축 외피 성능시험동:큰 수직 벽체 시험틀;강우 재현 실험동:살수 격자·시험 바닥;염수분무 부식시험동:밀폐 챔버·시편 반입;수리모형 실험홀:넓은 수조·관측 갤러리;해양파랑 수조동:긴 조파 수조·관측창;음향 수조 시험동:방음 수조·장비 인양구;도로포장 가속시험장:반복 하중 레일·시험 노면''')

G('교통','철도 특수 정비','철도차량 정비고','depots rail','철도 차량의 특수 정비·교환 작업을 수행','부속동/옥외 고정 설비',True,'''차륜 전삭동:선로 하부 선반 피트·검사창;대차 교환동:차체 리프팅 베이·대차 출입;차축 비파괴 검사동:검사 셀·차축 랙;철도차량 도장동:관통 선로·도장 배기;철도차량 탈선 복구기지:중량 구난장비고·대기선;철도차량 분뇨 처리소:선로변 흡입 포스트·폐수조;철도차량 모래 보급탑:모래 사일로·보급 호스;철도차량 자동검측 포털:레일 양측 센서·상부 프레임;철도차량 배터리 급속충전소:가선형 충전 구조·전원동;수소열차 연료공급소:선로변 충전 포스트·저장 설비''')
G('교통','철도 화물·궤도','철도 화물역사','rail depots','화물 편성·특수 적재와 궤도 유지 지원','옥외 고정 설비',True,'''철도 조차장 험프:완만한 분류 언덕·조작 설비;화차 중량 계근소:매립 계근 레일·계측함;곡물 화차 적재탑:상부 로딩 슈트·사일로;액체 화차 하역장:선로변 로딩암·방유 배수;자동차 철도 적재 램프:다층 접속 램프·대기선;장척 레일 용접기지:긴 레일 랙·용접동;침목 정비·교체기지:침목 적치·보선차 접속;도상 자갈 세척기지:자갈 분리동·재생 적치;철도 제설·동절기 기지:제설차 대기선·가열설비;차량전환대·턴테이블:원형 피트·중앙 회전교''')
G('교통','도로 특수 기반시설','도로 유지보수','rail','도로 시설 점검·장애 대응·유지관리를 수행','옥외 고정 설비',True,'''가동교 기계실:교량 힌지·구동 설비동;도로터널 배수 펌프실:수집조·점검 계단;도로터널 방재 피난연결부:보호문·횡갱 표지;고속도로 염수 제조소:소금 사일로·혼합 탱크;교량 케이블 점검기지:케이블 점검 장비고·작업 데크;긴급 견인차 대기기지:견인차 베이·사고차 임시구역;도로 중량 단속소:계근 차로·조정 부스;고정식 교통량 계측소:차로 센서·계측 함체;도로 방음시설 정비기지:대형 패널 랙·정비 차양;도로터널 전력 공급소:전력실·터널 케이블 접속''')
G('교통','차량·충전 특수 지원','배터리 교환소','epa energy','특수 차량과 에너지 공급 체계를 운영·지원','독립 건물+부속 설비',True,'''전기버스 상부급속충전소:팬터그래프 캐노피·충전기;화물차 메가와트 충전소:긴 트레일러 주차 베이·전력함;수소버스 차고 충전장:충전 캐노피·고압 저장설비;전기차 배터리 진단센터:차량 진단 베이·배터리 장비;전기차 화재격리 보관장:분리 방화 베이·배수조;압축천연가스 버스충전소:가스 압축동·충전 포스트;자동차 구조변경 검사동:치수 검사 베이·계측틀;이륜차 전문 검사동:좁은 검사 레인·배기 후드;자율주행차 시험관제소:계측 주차장·제어실;교통약자 특장차 정비동:차량 리프트·휠체어 승강 시험''')
G('교통','항공 항행·등화','항공 관제탑','faa faalights','비행체의 항행·착륙을 지원하는 지상 신호시설','옥외 고정 설비',False,'''VOR 항행무선소:원형 대지망·중앙 안테나;DME 거리측정소:안테나·작은 장비동;ILS 로컬라이저 안테나장:활주로 끝 선형 안테나;ILS 글라이드패스 시설:측면 안테나 탑·장비함;공항 감시레이더 기지:회전 레이더·장비동;공항 지상감시레이더 시설:작은 회전 안테나·높은 마스트;접근등 전원동:등화열 접속·소형 전력실;비행장 등화 조정동:전류조정기실·등화 케이블;원격 항공통신소:통신 마스트·전자장비동;활주로 시정관측 설비:광학 센서 쌍·계측함''')
G('교통','공항 지상 특수 운영','공항 지상장비','epa faa','항공 지상 지원의 특수 처리와 이동 장비 보관','독립 건물+부속 설비',True,'''항공기 제빙 패드:비행기 주기 면·유출수 홈;제빙액 회수 처리동:회수 탱크·처리 모듈;항공기 지상전원 장비고:전원차 충전 베이·케이블 랙;항공화물 동물검역동:격리 계류실·수의 검사 입구;항공화물 의약품 처리동:온도 구획 도크·청정 전실;항공화물 위험물 검사동:방화 검사 베이·격리 보관;ULD 항공화물 컨테이너 정비동:ULD 랙·수리 베이;공항 조류충돌 예방 장비동:관측 장비·작업차 대기;공항 활주로 마찰시험 지원동:시험차 베이·계측 준비실;항공기 소방훈련장:모형 동체·소화수 수집면''')
G('교통','특수 물류·복합 운송','대형 택배','epa rail','화물별 이송·보관 조건을 운영하는 물류 기능','독립 건물+부속 설비',True,'''의약품 저온 물류센터:차폐 도크·저온 이중 전실;위험물 전용 물류창고:방화 구획·분리 하역장;리튬배터리 전용 물류창고:분리 보관 셀·감지 설비;생체시료 운송 집하소:검체 인계창·저온 보관;벌크 분체 트럭 환적소:탱크로리 접속·분체 사일로;스왑바디 교환 터미널:지지다리 화물함·대기 베이;철도 피기백 적재장:측면·종단 적재 램프;지하 자동물류 허브:수직 화물승강구·지하 접속동;반품 회수·검수센터:반품 입고·검사·재포장 동선;대형화물 도로 중계기지:긴 주차대·중량 이송 구역''')
G('교통','도시·특수 이동 지원','공공자전거','rail depots','비일반적 이동체계의 승강·보관·점검을 지원','독립 건물+부속 설비',True,'''자전거 입체주차 자동입출고동:반입 키오스크·수직 저장;화물자전거 배송거점:긴 자전거 거치·분류 차양;지하철 자전거 승강 지원동:긴 자전거 승강기·접속 램프;경사형 엘리베이터 승강장:경사 레일·작은 플랫폼;도시 옥외 에스컬레이터 승강장:길게 이어진 지붕·계단 접속;강삭철도 구동기계실:대형 풀리·견인 케이블 접속;삭도 케이블 정비동:케이블 릴·검사 베이;삭도 캐빈 보관고:매달린 캐빈 분기 레일;모노레일 분기기 점검소:고가 점검 데크·분기 구조;산악철도 제동시험 지원동:시험선·제동 계측실''')

SOURCES.update({
'hatchery':['미국 FWS 국립 수산부화장 목록','https://www.fws.gov/locations?location_type=National+Fish+Hatchery','수산 종자·부화 시설의 실례.'],
'shore':['로테르담항 육상전원','https://www.portofrotterdam.com/en/port-future/energy-transition/ongoing-projects/shore-power-rotterdam','선박 육상전원 설비의 실례.'],
'drydock':['OSHA 조선·수리 도크 공정','https://www.osha.gov/ship-building-repair/dry-docking','건식·부유 도크와 선박 상하가 공정의 실례.'],
'lathe':['Network Rail 차륜 전삭 시설','https://www.networkrailmediacentre.co.uk/news/gbp-8-9-million-pound-wheel-lathe-now-in-full-operation-at-allerton-depot','차량기지의 전용 차륜 전삭 시설 실례.'],
'tunnel':['FHWA 도로터널 시설 명세','https://www.fhwa.dot.gov/bridge/inspection/tunnel/snti/hif15006.pdf','배수·펌핑 등 터널 기반설비 구분.'],
'weigh':['FHWA 차량 계근시설','https://ops.fhwa.dot.gov/publications/fhwahop09051/sec02.htm','고정·원격 차량 중량 확인시설의 실례.'],
'care':['미국 HHS 시설 기반 돌봄','https://www.hhs.gov/guidance/document/facility-based-care','생활 지원·전문 간호·장기 의료 돌봄 시설의 구분.']})
extra={'어항·수산 생산':['hatchery'],'액체·가스':['shore'],'조선·선박 수리':['drydock'],'철도 특수 정비':['lathe'],'도로 특수 기반시설':['tunnel','weigh'],'고령·장애·생활돌봄':['care']}
for g in groups:g['src']+=extra.get(g['sub'],[])
manifest_inventory=[]
for rel in ['commercial-culture-transport-650x2','regional-housing-62','rural-climate-terrain-60','landmarks-64']:
    p=GAME/'assets/library/buildings'/rel/'manifest.json'
    doc=json.loads(p.read_text(encoding='utf-8'))
    manifest_inventory.append({'path':p.relative_to(GAME).as_posix(),'count':doc.get('count'),'assetRows':len(doc.get('assets',[])),'title':doc.get('title')})
cat=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'))
assets=[dict(zip(cat['fields'],x)) for x in cat['assets']]
buildings=[a for a in assets if a['category']=='building']
prior=json.loads((GAME/'assets/library/buildings/research/commercial-culture-transport-2026-10-26/catalog.json').read_text(encoding='utf-8'))
def norm(s): return re.sub(r'[^a-z0-9가-힣]','',s.lower())
def base(s): return re.split(r'\s*[·—–]\s*(?:A|B|기본형|확장형)',s)[0]
oldnames={norm(x['name']):x for x in prior['types']}
rows=[]; excluded=[]; anchors=[]
for gi,g in enumerate(groups,1):
    near=next((a for a in buildings if norm(g['anchor']) in norm(a['name'])),None)
    if not near: raise ValueError(('anchor missing',g['anchor']))
    assert (GAME/near['path']).is_file(),near['path']
    anchors.append({'group':g['sub'],'name':near['name'],'assetId':near['assetId'],'path':near['path']})
    for name,shape in g['items']:
        if norm(name) in oldnames:
            excluded.append({'name':name,'reason':'기존650 후보와 정규화 이름 일치','existing':oldnames[norm(name)]['id']});continue
        # Existing general workshops can support specialized variants; healthcare is often an interior subdivision.
        status='기존 모델의 세분화·보강 후보' if g['ref'] else '이름·명세 대조상 미보유 후보'
        tags=[]
        if g['field']=='의료·돌봄' and any(w in name for w in ['주거','요양집','체험주택','거주시설']): tags.append('도시 주거 별도 미제작 계획과 중복 가능')
        if any(w in name for w in ['수소','배터리','전력','충전','풍력','발전']): tags.append('에너지')
        if any(w in name for w in ['항공','공항','철도','차량','화물','교통']): tags.append('교통 교차')
        if any(w in name for w in ['해양','선박','항만','해수']): tags.append('해양 교차')
        priority='P1' if (not g['ref'] and any(w in name for w in ['공장','정수','소각','도크','사일로','터미널','관측소'])) else 'P2' if (not g['ref'] or '의료' in g['field']) else 'P3'
        unit=g['scope']
        if name in ['재난의료 이동병원 전개장']:unit='한정 부지 세트'
        difficulty='상' if any(w in shape for w in ['크레인','회전','링형','초대형','케이블','압력','방사','배관','분류','다연식']) or unit=='한정 부지 세트' else '중'
        functional=f"{name.replace('·','/')}에 필요한 {g['fun']}"
        difference=f"보유 명세의 ‘{base(near['name'])}’와 비교해 {shape}의 전용 구성은 명시되지 않았다. " + ('동일 기능군의 전용 구역·설비를 분리하는 보강안이며 완전히 새로운 건물 유형으로 합산하면 안 된다.' if g['ref'] else '별도 공정·장치와 배치 단위를 가진 후보로 분류했다. 메시를 직접 대조하면 일부가 이미 표현되어 있을 수 있다.')
        rows.append(dict(id=f'MF-{len(rows)+1:03}',field=g['field'],subcategory=g['sub'],name=name,function=functional,visualProposal=shape,assetUnit=unit,scope=('단일 주동과 최소 부속설비. 캠퍼스·대규모 단지 확장은 별도 계획.' if unit.startswith('독립') else '실내 입실 기능과 연동할 부속 구역. 독립 외관을 억지로 만들지 않음.' if unit.startswith('부속동/실내') else '정해진 부지 경계와 고정 설비만. 차량·선박·크레인 애니메이션·실제 운영 기능은 별도 작업.'),nearestExisting=dict(name=near['name'],id=near['id'],assetId=near['assetId'],path=near['path']),difference=difference,status=status,priority=priority,difficulty=difficulty,crossTags=tags,sourceRefs=g['src'],evidenceScope='공식 자료의 시설군·공정 분류를 바탕으로 자체 세분화한 제작 후보. 개별 후보의 특정 실존 부지·규격까지 검증한 목록은 아님.',confidence='명세 대조 C / 시설군 근거 B'))

names=[norm(x['name']) for x in rows]
assert len(set(names))==len(names),'candidate duplicate'
counts=collections.Counter(x['field'] for x in rows)
states=collections.Counter(x['status'] for x in rows)
units=collections.Counter(x['assetUnit'] for x in rows)
data=dict(title='산업·제작 / 해양·항만 / 의료·돌봄 / 과학·환경 / 교통 추가 제작 후보',date='2026-10-27',total=len(rows),counts=dict(counts),statuses=dict(states),assetUnits=dict(units),inventorySnapshot=dict(catalogueRows=len(assets),catalogueBuildings=len(buildings),priorCandidates=len(prior['types']),allGlbCountReportedByParent=5473,selectableCountReportedByParent=5447),method=['생성 카탈로그 실제 경로와 기존650 세부 후보의 이름·명세를 대조','그룹마다 가까운 기존 모델을 실제 경로로 연결; 근접 모델은 대표 비교물이지 유일한 유사 모델이라는 의미가 아님','정규화 완전일치는 후보에서 제외; 동의어·기능 포함 관계는 별도 검토와 보강 구분','전체 메시와 모든 부속 설비를 육안 검증하지 않았으므로 절대 미보유 판정 아님','도시주거 최대134종 계획은 미제작 계획으로 취급'],limitations=['건물 목록1554개와 생성 카탈로그5434행을 중심으로 조사. 수동 등록 모델과 소품 안의 작은 설비는 추가 시각 검토 필요','출처는 시설군의 실재와 기능 분류를 뒷받침한다. 모든 세부 후보마다 별도 실존 부지·도면을 확인했다는 뜻은 아니다','식별 외형은 게임 제작을 위한 제안이며 시설의 법적·안전 설계 지침이 아니다','동일 병원의 여러 부서를 독립 건물 수로 세지 않는다. 실내 모듈은 출입·실내 제작 범위와 별도 연동','움직이는 장비·애니메이션·하역·치료·생산 시뮬레이션 기능은 현재 모델 목록과 분리'],excludedExactMatches=excluded,representativeComparisons=anchors,sources={k:dict(title=v[0],url=v[1],scope=v[2]) for k,v in SOURCES.items()},types=rows)
data['collectionManifests']=manifest_inventory
data['comparisonMetadata']=[]
for n in {a['path']:a for a in anchors}.values():
    p=(GAME/n['path']).with_suffix('.asset.json')
    if p.exists():
        meta=json.loads(p.read_text(encoding='utf-8'))
        data['comparisonMetadata'].append({'path':p.relative_to(GAME).as_posix(),'fieldsRead':list(meta.keys())})
(OUT/'catalog.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

intro=f'''# 다섯 분야 추가 제작 후보 조사\n\n조사일: 2026-10-27. 총 **{len(rows)}개 후보**. 이 중 **{states['이름·명세 대조상 미보유 후보']}개는 이름·명세 대조상 미보유 후보**, **{states['기존 모델의 세분화·보강 후보']}개는 기존 모델을 세분화·보강하는 후보**이다. 모두가 신규 독립 건물이라는 의미는 아니다.\n\n카탈로그 {len(assets)}행·건물 {len(buildings)}개, 기존650 세부 후보와 대조했다. 대표 비교물은 실제 파일 존재를 확인했다. 전체 GLB5473/게임선택5447은 부모 작업의 통합 집계이며 본 조사에서 전수 재집계한 수가 아니다.\n\n## 분야별 수량\n\n| 분야 | 전체 후보 | 명세상 미보유 | 세분화·보강 |\n|---|---:|---:|---:|\n'''
for f,n in counts.items():intro+=f"|{f}|{n}|{sum(x['field']==f and x['status'].startswith('이름') for x in rows)}|{sum(x['field']==f and x['status'].startswith('기존') for x in rows)}|\n"
intro+='\n## 판단 방법과 한계\n\n'+''.join('- '+x+'\n' for x in data['method']+data['limitations'])
intro+='\n## 제작 단위\n\n'+''.join(f'- {k}: {v}개\n' for k,v in units.items())+'\nP1은 외형 차이가 큰 우선 후보, P2는 유용한 확장, P3는 보유 기능의 전문화이다. 난이도는 로우폴리 정적 모델의 상대 난이도이며 실제 기능 구현 난이도가 아니다.\n\n'
intro+='## 기존 유형으로 제외·경계 처리한 예시\n\n|보유 유형|대조 근거|처리|\n|---|---|---|\n|일반 의원·검진·재활센터|C15-01~12|일반 명칭 재생산 제외, 전용 치료실은 보강으로 분리|\n|어린이·노인·장애인 주간돌봄|C16-01~06|단순 동의어 제외, 입원·거주·야간 지원은 보강 후보|\n|철도 정비·관제·변전소|T05-01~12|차륜·대차·보급 등 전용 공정만 보강 후보|\n|공항 터미널·정비·관제탑|T10/T11|일반 건물 제외, 항행 장치·지상 특수시설만 추가|\n|해운 여객·항만 지원·물류|T12/T13/T14|여객터미널·보세/냉동창고 재제안 제외|\n|재활용센터·일반 연구소·종자은행|기존 original GLB|전문 공정·분리된 설비는 보강으로 분류|\n|도시주거 공동생활·고령자 주택 계획|housing-production-decisions-2026-10-26.md|미제작 계획과 중복 가능 태그, 기제작 취급하지 않음|\n'
if excluded:intro+='\n자동 완전일치 제외: '+', '.join(x['name'] for x in excluded)+'\n'
md=intro
for field in counts:
    md+=f'\n## {field}\n\n|ID·중분류·유형|기능|식별 외형(제작 제안)|제작 단위·범위|가까운 실제 보유 모델|차이·판정|우선·난도|출처|\n|---|---|---|---|---|---|---|---|\n'
    for x in rows:
        if x['field']!=field:continue
        n=x['nearestExisting'];p=(GAME/n['path']).as_posix()
        cols=[x['id']+' / '+x['subcategory']+' / **'+x['name']+'**',x['function'],x['visualProposal'],x['assetUnit']+'<br>'+x['scope'],f"[{n['name']}]({p})<br>{n['assetId']}<br>{n['path']}",x['status']+'<br>'+x['difference']+('<br>'+', '.join(x['crossTags']) if x['crossTags'] else ''),x['priority']+' / '+x['difficulty'],' · '.join(f"[{SOURCES[s][0]}]({SOURCES[s][1]})" for s in x['sourceRefs'])]
        md+='|'+'|'.join(c.replace('|','/') for c in cols)+'|\n'
md+='\n## 출처와 근거 범위\n\n'+''.join(f"- [{v[0]}]({v[1]}): {v[2]}\n" for v in SOURCES.values())+'\n각 행의 기능·조형 설명은 자체 분류·제작 제안이다. 출처는 해당 시설군의 실재를 확인하기 위한 참고이며, 개별 행의 외관 규격을 일괄 보증하지 않는다.\n'
(OUT/'report.md').write_text(md,encoding='utf-8')
payload=json.dumps(data,ensure_ascii=False).replace('</','<\\/')
page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>다섯 분야 추가 시설 후보</title><style>body{margin:24px;font:15px/1.6 system-ui;color:#182a37;background:#f5f7fa}h1{font-size:25px}a{color:#14578d}header,nav{background:white;border-radius:10px;padding:18px;margin-bottom:16px}input,select{font:inherit;padding:8px;max-width:95%;margin:4px}table{border-collapse:collapse;width:100%;background:white}td,th{text-align:left;vertical-align:top;border:1px solid #d9e1e7;padding:10px}th{position:sticky;top:0;background:#e8eff4}td:nth-child(1){min-width:200px}td:nth-child(3){min-width:240px}td:nth-child(4){min-width:250px}.wrap{overflow:auto}.muted{color:#526779;font-size:13px}.tag{display:inline-block;border-radius:4px;background:#e6eef6;padding:1px 5px;margin:2px}button{font:inherit;padding:8px}#count{font-weight:bold}@media(max-width:700px){body{margin:10px}h1{font-size:21px}}</style><header><h1>산업·항만·돌봄·과학·교통: 추가 제작 후보</h1><p id="summary"></p><p><strong>미보유 확정 목록이 아닙니다.</strong> 이름·명세 대조 후보와 기존 유형의 세분화·보강안을 분리했습니다. 식별 외형은 게임 제작 제안입니다. 실내 모듈·옥외 설비·부지 세트를 독립 건물로 일괄 제작하지 않습니다.</p><p><a href="report.md">전체 상세 보고서</a> · <a href="catalog.json">구조화 데이터</a></p><details><summary>조사 방법·한계·출처</summary><ul id="limits"></ul><ul id="sources"></ul></details></header><nav><input id="query" placeholder="유형·기능·기존 모델 검색" aria-label="검색"><select id="field"><option value="">모든 분야</option></select><select id="status"><option value="">모든 판단</option></select><select id="unit"><option value="">모든 제작 단위</option></select><select id="priority"><option value="">모든 우선순위</option><option>P1</option><option>P2</option><option>P3</option></select><button id="reset">초기화</button><p id="count"></p></nav><div class="wrap"><table><thead><tr><th>유형·중분류</th><th>기능·식별 외형</th><th>단위·범위·판정</th><th>기존 비교물·차이</th><th>우선·난도·출처</th></tr></thead><tbody id="rows"></tbody></table></div><script id="data" type="application/json">PAYLOAD</script><script>
const d=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function options(id,values){for(const v of values){const o=document.createElement('option');o.value=v;o.textContent=v;$(id).append(o)}}
options('field',Object.keys(d.counts));options('status',Object.keys(d.statuses));options('unit',Object.keys(d.assetUnits));
$('summary').textContent=`총 ${d.total}개 후보 · `+Object.entries(d.counts).map(([k,v])=>`${k} ${v}`).join(' / ')+` · 2026-10-27`;
$('limits').innerHTML=[...d.method,...d.limitations].map(s=>'<li>'+esc(s)+'</li>').join('');$('sources').innerHTML=Object.values(d.sources).map(s=>`<li><a href="${esc(s.url)}">${esc(s.title)}</a> — ${esc(s.scope)}</li>`).join('');
function render(){let q=$('query').value.toLowerCase();let list=d.types.filter(x=>(!q||JSON.stringify(x).toLowerCase().includes(q))&&['field','status','priority'].every(k=>!$(k).value||x[k]===$(k).value)&&(!$('unit').value||x.assetUnit===$('unit').value));$('count').textContent=`표시 ${list.length} / 전체 ${d.total}개`;$('rows').innerHTML=list.map(x=>{let n=x.nearestExisting;return `<tr><td><b>${esc(x.id)} ${esc(x.name)}</b><div>${esc(x.field)} / ${esc(x.subcategory)}</div>${x.crossTags.map(t=>'<span class="tag">'+esc(t)+'</span>').join('')}</td><td>${esc(x.function)}<hr><b>제작 제안</b><br>${esc(x.visualProposal)}</td><td><b>${esc(x.assetUnit)}</b><p>${esc(x.scope)}</p><span class="tag">${esc(x.status)}</span><p class="muted">${esc(x.evidenceScope)}</p></td><td><a href="../../../../../${esc(n.path)}">${esc(n.name)}</a><div class="muted">${esc(n.assetId)}<br>${esc(n.path)}</div><p>${esc(x.difference)}</p></td><td><b>${esc(x.priority)} · 난도 ${esc(x.difficulty)}</b><p>${x.sourceRefs.map(s=>'<a href="'+esc(d.sources[s].url)+'">'+esc(d.sources[s].title)+'</a>').join('<br>')}</p><small>${esc(x.confidence)}</small></td></tr>`}).join('')}
for(const id of ['query','field','status','unit','priority'])$(id).addEventListener('input',render);$('reset').onclick=()=>{for(const id of ['query','field','status','unit','priority'])$(id).value='';render()};render();</script></html>'''.replace('PAYLOAD',payload)
(OUT/'index.html').write_text(page,encoding='utf-8')
log=dict(total=len(rows),counts=dict(counts),statuses=dict(states),exactExcluded=excluded,allNearestPathsExist=all((GAME/x['nearestExisting']['path']).is_file() for x in rows),uniqueCandidateNames=len(set(names)),sourceCount=len(SOURCES),groups=len(groups),htmlEmbeddedDataMatches=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',page,re.S).group(1))==data,allRequiredValues=all(all(x.get(k) for k in ['name','function','visualProposal','assetUnit','scope','nearestExisting','difference','status','priority','difficulty','sourceRefs']) for x in rows))
run=ROOT/'.mece/runs/EW-MISSING-FACILITIES-20261027';run.mkdir(parents=True,exist_ok=True)
(run/'document-check.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(log,ensure_ascii=True,indent=2))
