from pathlib import Path
import collections,json,re,hashlib
ROOT=Path(__file__).resolve().parents[3];GAME=ROOT/'experiments/eduworld-3d-prototype';OUT=GAME/'assets/library/buildings/facility-expansion-20261027';RUN=ROOT/'.mece/runs/EW-FACILITY-PRODUCTION-20261027'
OUT.mkdir(parents=True,exist_ok=True);RUN.mkdir(parents=True,exist_ok=True)
old=json.loads((GAME/'assets/library/buildings/research/missing-facility-types-2026-10-27/catalog.json').read_text(encoding='utf-8'))
rows=old['types'];sources=old['sources']
sources.update({
'nasaenv':{'title':'NASA 우주환경 시험시설','url':'https://www.nasa.gov/goddard/spacecraft-test-facilities/','scope':'열진공·음향·진동 등 시험 장치의 실례'},
'jaxaenv':{'title':'JAXA 환경 시험시설','url':'https://shiken.jaxa.jp/en/facility/index.html','scope':'환경 시험장비 구분'},
'emas':{'title':'FAA 활주로 이탈 완충시설','url':'https://www.faa.gov/documentlibrary/media/advisory_circular/150_5220_22b.pdf','scope':'EMAS 고정 설비'},
'tunneldesign':{'title':'FHWA 터널 시설 설계','url':'https://www.fhwa.dot.gov/bridge/tunnel/pubs/nhi09010/tunnel_manual.pdf','scope':'구조·방재·환기 기반시설'}})

def add(field,sub,anchor,src,unit,text):
 for line in text.split(';'):
  if not line.strip():continue
  name,form=line.strip().split(':',1);n=len(rows)+1
  rows.append(dict(id=f'MF-{n:03}',field=field,subcategory=sub,name=name,function=name+'의 고유 장비와 작업 동선 지원',visualProposal=form,assetUnit=unit,scope='하나의 시설/설비/실내 모듈. 캠퍼스 배치 세트는 포함하지 않는다.',nearestExisting=anchor,difference='기존 보유 시설의 일반 기능과 구분되는 전용 장치/공간을 제작한다. 이름의 차이만으로 신규를 확정하지 않고 실제 형상을 비교한다.',status='이름·명세 대조상 미보유 후보',priority='P2',difficulty='중',crossTags=[],sourceRefs=src.split(),evidenceScope='시설군 공식자료를 바탕으로 보충한 후보; 고유 기능·형상은 제작사양과 실제 파일 비교로 추가 확인',confidence='보충 후보/제작전 검토',supplement=True))

anchor=lambda prefix:next(x['nearestExisting'] for x in rows if x['field']==prefix)
add('의료·돌봄','특수 치료·진단 장치',anchor('의료·돌봄'),'hbn cancer','부속동/실내 모듈', '''감마나이프 치료실:반구형 조사 장치·이동 치료침대;중입자 치료실:큰 곡선 갠트리·차폐 조정창;근접방사선 치료실:방사원 후장전기·삽입 처치대;로봇 수술실:다관절 수술팔·집도의 콘솔;하이브리드 수술실:이동형 C암·수술대·천장 모니터;체외충격파 쇄석실:쇄석 쿠션 헤드·영상 처치대;안과 엑시머레이저실:레이저 헤드·눈 위치 관찰부;청각검사 방음부스:독립 방음 부스·관찰창·검사 좌석;전정기능 회전검사실:회전 의자·원통 차광 외피;뇌자도 검사실:헬멧형 검출기·자기 차폐실;뇌파 장기검사실:침상·전극 배선대·관찰 모니터;임상근전도 검사실:신호 측정대·조절 검사침대;폐기능 검사실:투명 체적측정 부스·호흡관;심폐운동 부하검사실:운동 자전거·호흡 분석기;골밀도 검사실:얇은 스캔암·수평 검사대;유방촬영 검사실:수직 압박 패널·전용 촬영기;치과 파노라마 촬영실:서서 촬영하는 회전암·턱 지지대;치과 기공실:치아 제작 작업대·소형 소결로;안과 의안 제작실:착색 세공대·시형 보관 랙;혈액 성분채집실:성분분리기·채혈 의자;혈장 교환치료실:분리장치·다중 유체 펌프;세포치료 무균 처리실:안전 작업대·배양기·통과 전실;방사성의약품 합성실:차폐 핫셀·글러브 포트;검체 기송관 터미널:수직 공압 관로·캡슐 송수신부;병원 의료가스 매니폴드실:가스 실린더 랙·분배 헤더;병원 진공 펌프실:병렬 진공펌프·공기 저장조;의료폐기물 밀폐 집하동:밀폐 수거 용기·위생 반출문;수술기구 세척실:통과형 세척기·오염 준비대;병원 수치료 허바드탱크실:나비형 치료 욕조·환자 리프트;보조견 공동훈련 치료실:낮은 장애물·핸들러 대기석''')
add('과학·환경','전용 실험·환경 기반시설',anchor('과학·환경'),'nasaenv jaxaenv nist energy','독립 건물+부속 설비', '''우주 열진공 챔버동:거대 수평 진공 원통·둥근 개방문;위성 음향시험동:높은 음향 혼·대형 시험실;우주체 충격시험동:분리 충격 프레임·가속도 계측대;전자기 적합성 차폐시험동:페라이트 벽체·회전 시험대;반사경 진공코팅동:대형 원형 코팅 챔버·반사경 운반대;극저온 액화 연구동:헬륨 액화장치·다중 보온 배관;고전압 임펄스 시험동:높은 임펄스 발생탑·절연 시험물;낙뢰 재현 시험동:전극 타워·차폐 관찰실;전력 케이블 내전압 시험동:케이블 릴·시험 변압기;변압기 성능시험동:대형 변압기 베이·절연 부싱;실물 철도차륜 시험동:롤러 시험대·장대 차량 반입문;재료 피로시험동:유압 하중 프레임·시편 랙;대형 구조 반력벽 실험동:높은 구멍 반력벽·강바닥;폭풍해일 수문 실험동:수문 모형·수위 조정 수로;선박 캐비테이션 터널동:밀폐 폐회로 수로·관찰창;빙해 선박 시험수조동:긴 냉각 수조·얼음 모형;지하 암반 연구갱도 입구동:갱구 포털·계측 지원실;심부 지하수 관측정:밀폐 관정 헤드·수위 계측함;자기 청정 관측실:비자성 소형 동·외부 센서 케이스;미세중력 낙하탑:매우 높은 수직 탑·낙하 캡슐 기단;환경 시료 소각분석실:연소 분석기·시료 처리대;미세플라스틱 분석실:여과 장치·분광 계측대;대기 에어로졸 챔버동:큰 구형 반응 챔버·샘플링 관;해양 산성화 실험동:수조별 기체 주입·실험 데크;지하수 인공함양 시험동:침투 칼럼·분배 헤더;방사성폐기물 중간저장동:두꺼운 저장 캐스크·차폐 출입;폐형광등 수은회수동:밀폐 파쇄 드럼·회수 용기;지하공동 압축공기 실증동:대형 압축기·압력 저장관;용융염 열교환 시험동:보온 용융염 루프·열교환기;CO2 지중저장 주입정:계측 정두장치·주입 배관''')
add('교통','특수 고정 교통시설',anchor('교통'),'rail depots faa tunneldesign emas','옥외 고정 설비', '''철도 고정식 융설 설비:분기기 가열관·전원함;철도 낙석 감지 포털:레일 양측 검지망·통신함;철도 축열 감지 설비:차륜 높이 적외선 센서·장비함;철도 가선 장력조정 시설:추식 장력장치·지지 마스트;철도 중성구간 표지설비:절연 가선 구간·구분 표지;철도 분기기 전동기함:전환기 케이스·레일 연결봉;철도 건널목 지장물검지 설비:대향 센서·제어함;철도 방호 울타리 출입문:격자 문틀·선로 유지보수 통로;철도 승강장 가동 발판:플랫폼 간극 판·하부 구동함;철도 수하물 승강 플랫폼:저상 적재대·수직 승강기;공항 EMAS 완충시설:반복 다공질 블록·활주로 단부;공항 폭발물 격리 보관고:방호 벽체·독립 용기 쉘터;공항 기계식 항공기 결박장치:매립 앵커 배열·점검함;공항 여객탑승교 고정부:관절형 통로·승강 지지기둥;공항 원격주기장 탑승계단고:견인 계단 랙·작업 차양;공항 항공기 세척수 회수시설:배수 홈·분리 수거조;공항 급유전 소화전 피트:매립 공급함·배관 헤더;공항 비상 전원 발전동:발전기 쉘터·연료 탱크;도로 낙석방호 터널:개방 측면 기둥·두꺼운 상부 덮개;도로 설해방지 스노셸터:곡선 덮개·개방 차로;도로 가변 차로 차단설비:머리 위 화살표·회전 차단봉;도로 차량 높이 제한 포털:기준 높이 빔·경고 표지;도로 과속방지 가상요철 시험구:규칙적 노면 패턴·계측함;버스 차고 천장 집전 레일:긴 전원 레일·차량 위치 센서;트램 모래함 보급소:작은 사일로·선로측 호스;고가철도 피난계단 탑:다층 접힌 계단·보호 난간;지하철 침수차단 판넬:입구 전면 세움판·수납 포켓;지하철 환기 샤프트 소음기:루버 타워·흡음 그리드;삭도 지주 점검 플랫폼:지주 둘레 작업 발판·사다리;경전철 정거장 스크린도어 모듈:반복 문틀·플랫폼 안전선''')

sources.update({
'cavotec':{'title':'Cavotec 자동 계류장치','url':'https://www.portal.cavotec.com/en/your-applications/ports-maritime/automated-mooring','scope':'흡착식 자동 계류 장치의 실례'},
'trelleborg':{'title':'Trelleborg 접안·계류 시설','url':'https://www.trelleborg.com/en/marine-and-infrastructure/products-solutions-and-services','scope':'방현재·접안/계류 계측장치의 실례'},
'survitec':{'title':'Survitec 해양 생존장비 훈련','url':'https://survitecgroup.com/training/lifesaving-equipment-crew-training','scope':'생존정·해상대피·소방 훈련 장비군'},
'seasim':{'title':'Wärtsilä 해양 훈련 시뮬레이터','url':'https://www.wartsila.com/marine/products/simulation-and-training','scope':'항해·기관·연료이송 훈련 시설군'},
'noaa':{'title':'NOAA 조위 관측소','url':'https://oceanservice.noaa.gov/facts/tide_monitor.html','scope':'조위 관측 고정시설 실례'},
'hf':{'title':'NOAA HF 레이더','url':'https://ioos.noaa.gov/data/access-ioos-data/','scope':'해류 계측용 연안 전파시설 실례'},
'seabin':{'title':'Seabin 해양 쓰레기 포집','url':'https://seabin.io/','scope':'수면 쓰레기 포집 장치 실례'},
'clock':{'title':'NIST 원자분수 시계','url':'https://www.nist.gov/pml/time-and-frequency-division/time-realization/cesium-fountain-atomic-clocks','scope':'원자시계 계측시설 실례'},
'nbl':{'title':'NASA 중성부력 훈련시설','url':'https://www.nasa.gov/johnson/neutral-buoyancy-laboratory/','scope':'우주 유영훈련용 고정 수조 실례'},
'tms':{'title':'Mayo Clinic TMS 장치','url':'https://www.mayoclinic.org/tests-procedures/transcranial-magnetic-stimulation/about/pac-20384625','scope':'코일·좌석형 치료 장치의 실례; 치료 안내를 제공하는 문서가 아님'}})
add('해양·항만','독립 접안·훈련·관측 장치',anchor('해양·항만'),'cavotec trelleborg survitec seasim noaa hf seabin','옥외 고정 설비', '''흡착식 자동계류 장치:관절형 진공 패드·유압 기단;레이저 접안 보조 포스트:양측 거리 센서·접안 표시판;장력계측 계선주:이중 뿔 계선주·하중 센서함;공기식 항만 방현재 거치대:타이어형 방현재·체인 거치틀;선박 육상 통신 접속함:데이터 케이블 릴·분리 접속 캐비닛;선원 승선 갱웨이 장치:경사 보행교·회전 기단·보호 난간;해상 생존 점프훈련 탑:계단 탑·상부 점프 데크;구명정 진수훈련 데빗:쌍 인양암·구명정 모형 거치대;해상대피 슬라이드 훈련장:높은 출발대·긴 탈출 슬라이드;선박 손상제어 훈련 모형실:분할 선체 격실·배관 누수 모형;선박 화재진압 훈련 모형:금속 갑판·선실 외형·소화 배관;선박 비상탈출 수직훈련 탑:좁은 탈출 통로·수직 사다리;연안 해류 HF레이더 기지:교차형 전파 안테나·분리 계측함;항만 조위 관측정:부두측 정수정·눈금 관측대;연안 파랑 계측 포스트:물가 측정 암·압력 계측함;해양 헬리덱 생존훈련 플랫폼:원형 안전 데크·해상 탈출 계단;수면 기름회수 스키머 거치대:회수 드럼·유수 분리 헤더;항만 수면 쓰레기 포집통:수면 흡입통·부두 고정암;수중 선체세척 로봇 지원틀:해측 인양틀·브러시 헤드;해양 파력 PTO 시험 스키드:유압 왕복 실린더·축압기''')
add('과학·환경','독립 정밀계측·우주훈련 장치',anchor('과학·환경'),'clock nbl nasaenv nist jaxawind','독립 건물+부속 설비', '''원자분수 시계 연구동:높은 원자 비행관·자기 차폐통;광격자 시계 연구동:평면 광학 테이블·레이저 경로·진공 셀;중성부력 우주훈련 수조동:넓은 훈련 풀·잠수 지지구조;인체 원심가속 훈련동:긴 회전암·끝단 탑승 캡슐;위성 레이저 추적소:열린 관측 돔·상향 광학 망원경;집속이온빔 시료제작동:직교 전자·이온 컬럼·시료 스테이지;핵자기공명 분광 연구동:높은 극저온 자석·상부 시료 투입관;절대중력계 교정실:수직 낙하 진공관·방진 기초;충격파관 실험동:길고 가는 압력관·단계별 확장부;인공태양 일사 실험동:다중 고광도 램프·고정 조사대''')
add('의료·돌봄','독립 신경자극 치료 장치',anchor('의료·돌봄'),'tms','부속동/실내 모듈', '''경두개자기자극 치료실:환자 좌석·관절식 자극 코일·장비 카트''')
assert len(rows)==551
cat=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'));existing=[a for x in cat['assets'] if 'facility-expansion-20261027' not in (a:=dict(zip(cat['fields'],x)))['path']]
def norm(s):return re.sub('[^가-힣a-z0-9]','',s.lower())
ids=set();mapping=[]
family={'산업·제작':'industry','해양·항만':'marine','의료·돌봄':'healthcare','과학·환경':'science','교통':'transport'}
for r in rows:
 r['supplement']=r.get('supplement',False);r['proposedAssetId']='ew3d-fac-'+r['id'].lower()+'-v1';r['fieldSlug']=family[r['field']]
 r['productionState']='별도 배치세트 계획·승인 대기' if r['assetUnit']=='한정 부지 세트' else '독립 모델 제작 승인 범위'
 r['catalogueCategory']='building' if r['assetUnit'].startswith('독립') else 'interior-module' if r['assetUnit']=='부속동/실내 모듈' else 'outdoor-equipment'
 folder='buildings' if r['catalogueCategory']=='building' else 'interior-props' if r['catalogueCategory']=='interior-module' else 'street-furniture'
 r['plannedPath']=f"assets/library/{folder}/facility-expansion-20261027/{r['fieldSlug']}/{r['proposedAssetId']}.glb"
 r['exactExistingNameMatches']=[{'name':a['name'],'id':a['id'],'path':a['path']} for a in existing if norm(a['name']).split('a기본형')[0]==norm(r['name'])]
 if any(w in r['name'] for w in ['요양집','체험주택','거주시설','재활주거']):
  r['crossTags']+=['도시주거134 제작 후 재대조 필요'];r['urbanOverlapReview']='주거 외관 자체를 새 유형으로 주장하지 않는다. 돌봄/치료/생활훈련 전용 구역의 모듈 또는 보강 동으로 제작.'
 assert r['proposedAssetId'] not in ids;ids.add(r['proposedAssetId'])
 mapping.append({k:r[k] for k in ['id','name','field','status','assetUnit','supplement','proposedAssetId','plannedPath','productionState','catalogueCategory']})
summary={f:{'originalNew':sum(x['field']==f and not x['supplement'] and x['status'].startswith('이름') for x in rows),'refinements':sum(x['field']==f and x['status'].startswith('기존') for x in rows),'supplementNew':sum(x['field']==f and x['supplement'] for x in rows),'setApprovalPending':sum(x['field']==f and x['assetUnit']=='한정 부지 세트' for x in rows),'readyModels':sum(x['field']==f and x['assetUnit']!='한정 부지 세트' for x in rows)} for f in family}
plan={'title':'시설 유형 원안430 + 신규 보충121 대응 계획','date':'2026-10-27','originalUserInstruction':'분야당 신규40개씩 신규 모델, 세분화까지 표에 따라 제작','interpretation':'원안430 전체 보존 + 최초90 보충 + 세트승인과 무관하게 분야당 실제 신규40개를 확보하는 추가31개. 세트121개는 별도 범위 승인 대기. 당장 독립모델430개 제작.','count':551,'readyCount':430,'setApprovalPending':121,'fields':summary,'sources':sources,'types':rows}
(OUT/'production-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'original-plan-mapping.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
if not (RUN/'preservation-baseline.json').exists():
 files=[{'path':p.relative_to(GAME).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (GAME/'assets').rglob('*.glb') if 'facility-expansion-20261027' not in p.parts]
 (RUN/'preservation-baseline.json').write_text(json.dumps({'files':files,'catalog':cat},ensure_ascii=False),encoding='utf-8')
table='# 원안 대응·제작 계획\n\n'+plan['interpretation']+'\n\n|분야|원안 신규|세분화|신규 보충|세트 승인대기|우선 독립모델|\n|---|---:|---:|---:|---:|---:|\n'
for f,c in summary.items():table+='|'+f+'|'+'|'.join(str(c[k]) for k in ['originalNew','refinements','supplementNew','setApprovalPending','readyModels'])+'|\n'
table+='\n## 배치 세트 승인용 구성안\n\n각 행은 하나의 배치 세트 계획이다. 아직 GLB로 제작하지 않는다. 제시 구성은 고정 설비와 주동의 범위이며 움직이는 장비·차량·선박·생산/하역 기능을 포함하지 않는다. 승인 전에는 주동들을 바닥판에 합쳐 한 건물로 우회하지 않는다.\n\n|원안|분야·유형|제안 구성·식별형|별도 승인 범위|\n|---|---|---|---|\n'
for r in rows:
 if r['assetUnit']=='한정 부지 세트':table+=f"|{r['id']}|{r['field']} / {r['name']}|{r['visualProposal']}|최소 기능 구역 1세트. 모델별 구체 치수와 연결 여부를 계획 단계에서 제시 후 승인. 실제 작동 제외.|\n"
(OUT/'production-plan.md').write_text(table,encoding='utf-8')
print(json.dumps({'total':551,'ready':430,'pendingSets':121,'fields':summary},ensure_ascii=True,indent=2))
