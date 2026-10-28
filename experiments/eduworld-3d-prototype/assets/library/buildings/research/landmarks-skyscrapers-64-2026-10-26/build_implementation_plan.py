"""Publish a proposal only; no model, catalogue, or game mutation."""
import json,html
from pathlib import Path
from collections import Counter

HERE=Path(__file__).resolve().parent
PILOT={'SKY-01','SKY-04','SKY-13','SKY-15','TWR-01','CUL-03','HER-09','HER-10'}
SCOPE_GATE={'SKY-08','SKY-22','HER-01','HER-05','HER-07','HER-08','HER-14'}
OPEN={'TWR-01','TWR-04','TWR-08','HER-02','HER-04','HER-09','HER-10','HER-11','HER-12','INF-01','INF-02','INF-03'}
# Explicit candidate recipes; these are construction proposals, not measured geometry.
RECIPES={
'SKY': '세 갈래 단면 후퇴 적층|회전·축소 단면 연결|벌어지는 층군 적층|곡선 단면 축소·정상 틈|정사각→절삭 팔각 단면|직육면체 단계 후퇴|다단 아치 크라운|별형 단면 두 동·연결교|비대칭 삼각 판·열린 정상|통형 회전체·대각 띠|쐐기 단면·큰 프레임|삼각 절삭·대각 프레임|상단 관통 구멍 분리 조립|후퇴 층군·탑관|상자 층군 회전·외부 지지대|연속 회전 직사각 단면|대표 물결 발코니 4~6패턴|계단형 홈·테라스 조립|비대칭 큰 절삭·곡면|상하로 벌어진 사각 단면|돌출 차이가 있는 상자 적층|세 타워·상부 데크|기울어진 두 매스·연결보|활형 평면·성긴 삼각 격자',
'TWR': '네 다리·큰 가새·전망층|기둥·원반 전망층·안테나|삼각→원형 단면 전환·전망층|벌어진 다리·전망층·색 구간|기둥·크기가 다른 두 전망부|크기가 다른 구체·세 다리|허리 단면 회전·교차 구조선|벌어진 지지대·원반',
'CUL': '방향과 높이가 다른 곡면 셸|곡면 띠 매스 5~8덩어리|사각뿔·성긴 대각 격자·입구|바닥에서 지붕으로 이어지는 큰 능선|꽃잎 공통 모듈 회전 배치|타원 고리 메시·관통부|큰 불규칙 구조선·중앙 개방|상자·성긴 다각 패널|벽돌 기단·물결 유리 상부|긴 저층 매스·처마 곡선|연결된 큰 곡면 몸체·입구 틈|두께 있는 원반 교차',
'HER': '중앙 묘당·돔·네 첨탑|타원 외벽 아치·빈 경기장|열주 현관·돔 매스|열주 모듈·현존 유적 기준|큰 돔·반돔·외곽 지지체|다양한 구근 돔·큰 색무늬|주요 탑·연결 본관|수도원 탑·계단형 본체|기둥 배열·넓은 겹지붕|석조 기단·관통 아치·겹지붕|사각뿔 비례·몇 줄 석재층|층단·중앙 계단·상부 신전|기준 시점 탑군·큰 입면|중앙 다섯 탑군·기단',
'INF': '두 교탑·상판·케이블·행어|두 탑·상부 연결·닫힌 가동 상판|반복 교각·주탑·사장 케이블|외관 돔·중앙 개구부|큰 지붕 곡면·유리 정면|반복 지붕 리브·입구'}

INTRO='''# 랜드마크 64개 구현 계획

2026-10-27 작성. 2026-10-26의 64개 후보 조사와 현재 게임 에셋·출입 구조를 바탕으로 한 제작 제안입니다. 이번 산출물은 계획이며 새 모델이나 게임 변경은 없습니다. 추가 건축 사실을 새로 조사한 목록은 아니며 기존 후보별 공식 자료 링크를 유지합니다.

## 목표와 제작 수량

우선 후보마다 대표 외형 1개씩, 총64개 독립 GLB를 제안합니다. 실제 랜드마크의 인지 가능한 형태를 우선하므로 색만 바꾼 A/B나 임의의 건물 비례 변형을 기본 수량에 넣지 않습니다. 정밀 복원보다는 현재 게임의 밝은 저폴리곤 풍에 맞춘 외관 에셋입니다. 필요하면 추후 현존/복원 추정형, 파손형 등 의미가 다른 버전을 별도 계획합니다.

## 진행 순서와 검토 지점

| 단계 | 범위 | 완료 때 검토할 것 |
|---|---|---|
| 준비 | 기존 보유 에셋 대조·자료 카드·범위 확정 | 이름뿐 아니라 닮은 형상/기존 ID 대조. 중복은 기존 모델 보강/재사용 여부 기록. 각 후보 정면·측면·사선 참고와 필수 특징3개·제외 범위 확정 |
| 1차 | 대표8개 | 부르즈 할리파·롯데월드타워·상하이 세계금융센터·터닝 토르소·에펠탑·루브르 피라미드·경회루·숭례문. 후퇴·테이퍼·개구부·회전·격자·피라미드·지붕·관통문을 서로 검증 |
| 2차 | 나머지 A추천23개 | 1차에서 확정한 크기·단순화·면 수 기준으로 제작. 유사한 제작 도구를 재사용하되 고유 실루엣 유지 |
| 3차 | B추천23개 | 복합체 범위 검토 후 제작. 교량3개는 우선 전시용 외관으로 검토 |
| 4차 | C추천10개 | 대표 곡면/격자 시안부터 검토한 뒤 전체 제작. 곡면을 상자로 치환해 식별 특징을 없애지 않기 |
| 통합 | 최종64개 | 갤러리·치수·게임 목록·배치·출입/제외·저장 복원·표시 부하 확인 |

1차 시안을 사용자가 검토한 뒤 나머지 제작 기준을 확정하는 방식을 제안합니다. 단계 수량은8+23+23+10=64개입니다. 제작 시간과 사용량은 1차8개 실측 후 산정합니다.

## 한 모델에 포함할 범위

기본은 본체 한 동입니다. 산·섬·수변·광장·공항 전체·궁전 전체·도시 도로를 기본 GLB에 넣지 않습니다. 건물의 정체성을 만드는 연결 부분은 포함할 수 있지만, 아래 복합체는 구성물 목록·배치 범위·충돌·출입 수를 그린 소규모 범위안을 먼저 승인받는 절차를 제안합니다.

- 페트로나스: 두 타워와 연결교. 마리나 베이 샌즈: 세 타워와 상부 데크.
- 타지마할: 중앙 묘당과 네 첨탑. 아야 소피아: 본체·첨탑 포함 범위.
- 노이슈반슈타인: 연결 본관과 주요 탑. 몽생미셸: 수도원 본체만. 앙코르와트: 중앙 탑군만.

파르테논은 현존 유적형을 기본으로 제안하며 복원 추정형은 별도입니다. 사그라다 파밀리아는 제작 시 공식 자료의 기준 날짜를 기록하고 그 시점 외형을 고정합니다. 교량은 닫힌/고정된 한 상태만 만들고, 미요 대교는 첫판 전체형 하나를 기본으로 하며 구간 모듈은 추가 산출물로 분리합니다.

## 크기와 시각 규칙

- 좌표는 기존 게임 단위 그대로, `metersPerGameUnit=null`, +Y 위·+Z 앞·바닥 중앙 원점. 실측 미터로 표시하지 않습니다.
- 현재 점포 예시는 높이 약3~4, 큰 문화 건물 예시는 약6입니다. 파일 내 단일 크기로 비교하며 게임용 성인 약1.8 단위·점포·기존 고층과 함께 축척판을 만듭니다.
- 마천루·전망탑은 우선 표시 높이24~40단위를 탐색합니다. 60단위는 넓은 랜드마크 구역의 검토 상한 후보이며 확정 규격이 아닙니다. 낮고 넓은 문화·유산 건물은 우선 긴 변12~28, 교량은36~60을 탐색합니다. 비례가 맞지 않으면 종별 크기를 조정합니다.
- **축소는 가로·세로·높이 동일 비율**로 적용합니다. 실제 건물 간 동일 실측 축척보다 개별 건물의 비례와 게임 배치를 우선하고, 실측 높이와 게임 높이는 별도 필드에 둡니다. 확인 안 된 실측값은 비웁니다.
- 각 모델의 최종 폭·깊이·높이·권장 배율·필요 부지와 돌출 범위를 기록합니다. 화면 자동 맞춤 썸네일을 크기 비교 자료로 쓰지 않습니다. 일반 도로 블록에 억지로 넣지 않고 넓은 부지를 권장합니다.
- 크림·밝은 석재·부드러운 유리색을 공통 팔레트로 쓰되 도쿄타워의 색 구간·성 바실리의 돔 등 식별 색은 보존합니다. 어두운 면은 구조 읽기에 필요한 정도로 제한합니다.
- 창·간판은 벽과 공면으로 겹치지 않게 위치를 분리하고 불투명 재질·깊이 검사를 유지합니다. 밝은 색이 반드시 앞에 보이는 정렬을 쓰지 않습니다. 유리는 1차에서 옅은 불투명 표현으로 통일합니다.
- 창 하나마다 상자를 늘리는 대신 창 띠·큰 격자를 씁니다. 관통 개구부·성문·빈 경기장·탑 아래는 실제 형상으로 열어 둡니다. 막힌 면에 검은색을 칠해 구멍처럼 표현하지 않습니다.

## 제작 방식과 성능 예산

기존 자체 메시·GLB·미리보기 도구를 재사용합니다. 후퇴 적층, 회전 단면, 타원/원반, 곡면 셸, 반복 열주·리브를 도구로 묶고 개별 설계 데이터로 비례를 조절합니다. 도구 재사용이 같은 기본 상자와 지붕의 반복을 뜻하지 않습니다.

초기 목표는 단순형3천~8천 삼각형, 곡면·복합형8천~2만 삼각형입니다. 하한은 의무가 아니며 단순 모델은 더 적어도 됩니다. 2만을 넘으면 필수 실루엣을 확인하며 구조선을 줄이거나 별도 예외를 검토합니다. 이 수치는 엔진의 검증된 제한이 아니라 1차 실측 전 제안 예산입니다. 머티리얼 수·메시 수·바이트도 함께 측정하며 런타임 병합 여부는 기존 로더 호환성을 확인합니다. 외부 이미지·메시·새 라이브러리 없이 시작합니다. 새로운 곡면 처리 기능이 필요하면 프로젝트 규칙대로 유지보수·라이선스·런타임 호환성을 조사한 뒤 채택합니다.

동일 장면의 0/1/8/16개 랜드마크를 기준 PC에서 측정해 프레임 시간·로드 시간·메모리를 기록하고 허용 동시 수량을 정합니다. 지도 저장 한도200개를 랜드마크200개 동시 표시의 성능 보장으로 해석하지 않습니다. LOD·가림 처리의 자동 지원도 확인 전에는 가정하지 않습니다.

## 출입·충돌·게임 기능

닫힌 건물은 기존 공통 단층 실내 연결을 재사용하고 지상 접근 가능한 입구1개·앞 방향·안전한 대기 위치를 제공합니다. 고층도 1차는 로비/전시실 한 공간입니다. 실내를 실제 랜드마크 내부 복원으로 표시하지 않습니다. 전망대·층간 이동·엘리베이터·실외 데크 보행은 후속 기능입니다.

열린 탑·누각·성문·유적·계단형 기념물·교량은 외관판에서 `interiorType=none`을 명시하는 방안을 제안합니다. 현재 단일 박스 충돌이 통로를 막을 수 있으므로 비차단 전시용으로 등록하고 정밀 기둥 충돌은 후속으로 분리합니다. **비차단은 바닥·상판 위 보행 지원을 뜻하지 않습니다.** 장식 상판만 있는 교량을 차량/보행 가능한 도로로 등록하지 않습니다. 별도의 통행 구현 시 높이·도로 연결·물/지형·낙하·통행 제한을 검증해야 합니다.

루브르 피라미드는 지하 출입을 지상 포털→공통 전시실 전환으로 표현합니다. 경회루와 숭례문은 열린 공간이므로 별도 실내를 생성하지 않는 기본안을 제안합니다. 피라미드·엘 카스티요는 외관만 먼저 만들고 실제 내부/계단 보행을 완료로 표시하지 않습니다. 영화·공연·철도·공항 운영 기능은 해당 건물 외관과 별개입니다.

## 저장 위치와 납품 구성

계획: 현재 조사 폴더의 `implementation-plan.md`, `implementation-plan.html`, `implementation-plan.json`.

실제 제작 시 저장할 제안 위치:

`C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/experiments/eduworld-3d-prototype/assets/library/buildings/landmarks-64/`

각 후보는 `SKY-01/ew3d-landmark-sky-01-v1.glb`처럼 원래 조사 ID와1:1 대응합니다. 같은 폴더에 `.asset.json`, 정면/측면/사선 PNG, 자료·범위 카드를 둡니다. `source/`에 제작 설정·도구, 루트에 manifest·검색/3D 갤러리·축척판·검증 결과를 둡니다. 기존 라이브러리 밖에 별도 완성본을 쌓지 않습니다.

기존 모델 보유 대조는 아직 미완료입니다. 계획 수량64는 후보 커버리지이며 대조 결과 기존 모델을 재사용하면 신규 파일 수는 줄 수 있습니다. 최종 전체 선택 수량은 등록 시 다시 계산합니다. 새 assetId는 최초 등록 후 유지하고 기존 ID와 충돌하지 않도록 확인합니다.

## 완료 기준

1. 후보64개와 납품 모델/재사용 기록1:1 대조, 범위 카드와 공식 자료 출처 제공.
2. 각 모델 필수 특징3개, 정면·측면·사선·실제 게임 카메라에서 식별 검토. 원형 구조를 훼손하는 보편적 치환 금지.
3. GLB 로드·정점·면·법선·인덱스·재질·불투명 깊이·치수·바닥 원점·좌표 단위·파일 중복 검사.
4. 핵심 개구부 실제 개방 및 카메라 각도별 확인. 밝은 창/패널 가림·공면 깜빡임 확인.
5. 닫힌 건물 출입·퇴장·다중 학생 공유·회전/축척별 입구와 장애물 거부 확인. 열린 모델은 실내 생성 제외 확인. 외관 전용과 통행 지원을 구분.
6. 게임 선택 목록·회전·배율·합성 배치·저장/복원, 기존 관련 회귀 확인. 실제 학생/교사 기록을 쓰지 않음.
7. 1차8개 실제 렌더링·표시 부하 측정 후 나머지 예산 확정. 최종64개 전체 자동 검사와 갤러리 검토, 복잡형은 개별3D 회전 검토.

## 후보별 작업표

아래 제작법·출입 방안·검토 기준은 게임용 제안입니다. 원본 자료의 사실과 구분하며 세부 치수·면 수는 1차 시안 후 확정합니다.
'''

def main():
    refs=json.loads((HERE/'references.json').read_text(encoding='utf-8'))['references'];rows=[]
    for r in refs:
        prefix,n=r['id'].split('-');phase=1 if r['id'] in PILOT else {'A':2,'B':3,'C':4}[r['priority']]
        entry='외관 우선·실내 없음' if r['id'] in OPEN else ('지상 포털→공통 전시실' if r['id']=='CUL-03' else '지상 로비→공통 단층 실내')
        check=r['gameProposal']
        if prefix=='INF' and int(n)<=3:check+='; 통행·개폐 미지원 표기, 도로망 자동 접속 금지'
        if r['id']=='HER-04':check+='; 현존형/복원 추정형 혼용 금지'
        if r['id']=='HER-13':check+='; 외형 기준 날짜 기록'
        rows.append({**r,'phase':phase,'recipe':RECIPES[prefix].split('|')[int(n)-1],
            'scopeReviewRequired':r['id'] in SCOPE_GATE,'entryProposal':entry,'acceptanceFocus':check,
            'proposedAssetId':'ew3d-landmark-'+r['id'].lower(),
            'proposedPath':'assets/library/buildings/landmarks-64/'+r['id']+'/ew3d-landmark-'+r['id'].lower()+'-v1.glb',
            'implementationStatus':'계획·미제작','existingAssetStatus':'제작 준비 단계에서 대조 필요'})
    assert len(rows)==64 and len({r['id'] for r in rows})==64
    assert Counter(r['phase'] for r in rows)=={1:8,2:23,3:23,4:10}
    md=INTRO+'\n| ID·후보 | 단계 | 제작법 | 포함 범위·사전 검토 | 출입 기본안 | 핵심 확인 |\n|---|---|---|---|---|---|\n'
    for r in rows:
        md+='| '+ ' | '.join([r['id']+' '+r['name'],str(r['phase'])+'차',r['recipe'],r['modelScope']+(' / 범위안 승인 후' if r['scopeReviewRequired'] else ''),r['entryProposal'],r['acceptanceFocus']+f" ([자료]({r['referenceUrl']}))"])+' |\n'
    (HERE/'implementation-plan.md').write_text(md,encoding='utf-8')
    doc={'date':'2026-10-27','status':'proposal-only','count':64,'phaseCounts':dict(sorted(Counter(r['phase'] for r in rows).items())),
        'modelCountProposal':64,'variantsPerCandidate':1,'existingAssetsAudited':False,'assets':rows}
    (HERE/'implementation-plan.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    # Static reading page with an embedded complete candidate table; no network dependencies.
    import re
    def inline(s):
        s=html.escape(s)
        s=re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)',r'<a href="\2">\1</a>',s)
        s=re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',s)
        return re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
    parts=[];in_table=False
    for line in md.splitlines():
        if line.startswith('|'):
            if set(line.replace('|','').replace('-','').replace(':','').strip())==set():continue
            if not in_table:parts.append('<div class="table"><table>');in_table=True
            parts.append('<tr>'+''.join('<td>'+inline(c.strip())+'</td>' for c in line.strip('|').split('|'))+'</tr>');continue
        if in_table:parts.append('</table></div>');in_table=False
        if line.startswith('# '):parts.append('<h1>'+inline(line[2:])+'</h1>')
        elif line.startswith('## '):parts.append('<h2>'+inline(line[3:])+'</h2>')
        elif line.strip():parts.append('<p>'+inline(line)+'</p>')
    if in_table:parts.append('</table></div>')
    (HERE/'implementation-plan.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크64개 구현 계획</title><style>body{font-family:system-ui,sans-serif;background:#f5f2e9;color:#263e4a;margin:32px auto;padding:0 24px;max-width:1450px;line-height:1.8}h1,h2{color:#214e60}h2{margin-top:44px}a{color:#126b87}table{border-collapse:collapse;min-width:850px;width:100%;font-size:14px}td{border:1px solid #cbd4d0;padding:10px;vertical-align:top}tr:first-child{background:#dae7e3;font-weight:bold}.table{overflow:auto}code{overflow-wrap:anywhere}p{white-space:pre-wrap}</style><a href="index.html">← 원래64개 후보 조사</a> · <a href="implementation-plan.md">문서</a> · <a href="implementation-plan.json">계획 데이터</a>'+''.join(parts)+'</html>',encoding='utf-8')
    print(json.dumps({'candidates':len(rows),'phaseCounts':doc['phaseCounts'],'status':doc['status']},ensure_ascii=False))

if __name__=='__main__':main()
