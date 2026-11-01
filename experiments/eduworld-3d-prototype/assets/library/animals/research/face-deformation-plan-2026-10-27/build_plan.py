"""Create an inspectable, explicitly authored per-animal face-design plan."""
import csv,html,json,os,re,sys
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
ANIMALS=HERE.parents[1]
GAME=ANIMALS.parents[2]
EXP=ANIMALS/'expansion-160'
MAPPING={'farmanimal':[1,2,3],'forestanimal':[11,33,25],'bird':[71,66,81],'aquaticlife':[113,97,129]}
SOURCES=[
('동물의 외형 특징과 조류 식별 요소','https://www.allaboutbirds.org/news/bird-id-skills-field-marks/'),
('박새의 얼굴 무늬 참고','https://www.allaboutbirds.org/guide/Great_Tit/id'),
('나비의 겹눈','https://www.amnh.org/exhibitions/butterflies/anatomy'),
('잠자리의 겹눈','https://www.amnh.org/explore/ology/ology-cards/141-dragonflies'),
('해파리의 종류별 감각 구조','https://ocean.si.edu/ocean-life/invertebrates/jellyfish-and-comb-jellies'),
('극피동물의 구조와 일부 불가사리의 감각점','https://ocean.si.edu/ocean-life/invertebrates/sea-stars-urchins-and-relatives')]

def main():
    status_path=HERE/'application-status.json'
    application=json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else None
    raw=[line.rstrip('\n').split('\t') for line in (HERE/'face-plan.tsv').read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len(raw)==160 and all(len(r)==4 for r in raw)
    proposals={int(r[0]):{'face':r[1],'identity':r[2],'caution':r[3]} for r in raw}
    assert set(proposals)==set(range(1,161))
    manifest=json.loads((EXP/'manifest.json').read_text(encoding='utf-8'))
    legacy=json.loads((ANIMALS/'manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['assets'])==160 and len(legacy['assets'])==12
    rows=[]
    def make(r,kind,n,preview,glb):
        assert preview.is_file() and glb.is_file(),(preview,glb)
        return {'number':n,'modelName':r['koreanName'] if kind=='확장 160유형' else r['variantName'],
            'displayName':r['koreanName'] if kind=='확장 160유형' else r['koreanName']+' · '+r['variantName'],
            'kind':kind,'group':r.get('group','기존 동물') if kind=='확장 160유형' else '기존 동물 12개',
            'assetId':r['assetId'],'preview':Path(os.path.relpath(preview,HERE)).as_posix(),
            'glb':Path(os.path.relpath(glb,HERE)).as_posix(),**proposals[n]}
    for r in manifest['assets']:
        n=r['number'];rows.append(make(r,'확장 160유형',n,EXP/r['preview'],EXP/r['glb']))
    for r in legacy['assets']:
        n=MAPPING[r['slug']][r['variant']-1]
        row=make(r,'기존 모델',n,ANIMALS.parent/r['preview'],ANIMALS.parent/r['glb'])
        row['identity']+='; 기존 모델의 색·크기와 개별 ID를 유지'
        row['caution']+='; 대응 유형을 참고하되 별도 파일로 작업'
        rows.append(row)
    assert len(rows)==172 and len({r['assetId'] for r in rows})==172
    assert all(len(r['face'])>=10 and len(r['identity'])>=10 and len(r['caution'])>=10 for r in rows)
    intro='''# 동물 얼굴 데포르메 계획 · 160유형 / 172개 모델

현재 라이브러리의 160유형과 기존 모델 12개 각각에 적용할 계획입니다. **아직 모델을 수정하지 않은 검토안**입니다. 기존 12개는 해당 동물의 원칙을 참고하되 서로 다른 파일과 선택 ID를 가진 독립 모델로 계획했습니다. 현재 미리보기는 수정 전 모습입니다.

## 공통 제작 기준

1. 몸통, 기존 종별 다리 자세, 상대 크기, 바닥 접점, 앞 방향과 기존 선택 ID를 유지합니다. 귀나 주둥이는 종을 알아보는 범위에서만 조금 조정합니다.
2. 눈이 있는 동물은 기존 눈을 우선 기준으로 **소폭** 키우고 눈가·볼의 모서리를 부드럽게 합니다. 10~30% 확대는 포유류의 첫 시안에서만 시험할 범위이며 모든 동물에 일괄 적용하는 수치가 아닙니다. 곤충의 겹눈, 조류의 옆눈, 동물마다 다른 눈의 위치를 유지합니다.
3. 밝은 털·깃과 눈·코가 겹치지 않게 명도 차이를 주고, 반사점은 작게 둡니다. 기존 불투명 재질과 깊이 검사를 유지해 밝은 세부가 어두운 면 뒤로 잘못 가려지지 않게 합니다.
4. 눈·입이 명확하지 않거나 생물군에 따라 구조가 다른 항목은 사람 얼굴을 만들지 않습니다. 해파리·불가사리·조개·산호·해면 등은 표면과 윤곽을 친근하게 정리하고, 종마다 다른 감각 구조는 근거 확인 후 표현합니다.
5. 포식자의 특징도 알아볼 수 있게 유지하며, 웃는 입·큰 흰자·속눈썹·홍조를 모든 종에 복제하지 않습니다. 연령·품종·아종이 정해지지 않은 통용명은 하나의 대표형으로 다룹니다.
6. 실제 적용할 때는 먼저 말·소·개·고양이·토끼·올빼미·개구리·나비·문어·해파리의 전후/정면/측면 시안을 비교한 뒤, 유형별로 적용하고 전체 파일을 재검증합니다. 눈의 노출·겹침, 정면과 측면, 눈의 좌우 위치, 작은 화면의 가독성, 밝은 색의 가림을 확인합니다.
7. 기존 게임 ID와 모델 경로를 보존하고 얼굴 편집으로 실제 경계나 접촉 기준이 달라질 경우 사양과 게임 카탈로그를 다시 계산합니다. 표정 애니메이션·리그·AI는 이번 계획의 대상이 아닙니다.

계획의 인상·크기 조정은 게임 디자인 제안입니다. 공식 참고자료는 대표적인 해부 구조와 종 식별 기준을 확인하는 데 사용했으며 172개 모든 개체의 세부 정확성을 인증하는 자료는 아닙니다. 다른 자료의 사진이나 모델을 복제하지 않습니다.

'''
    sources='## 형태 참고 자료\n\n'+'\n'.join('- ['+t+']('+u+')' for t,u in SOURCES)+'\n\n'
    lines=[intro,sources,'## 동물별 계획\n\n']
    for group in dict.fromkeys(r['group'] for r in rows):
        entries=[r for r in rows if r['group']==group]
        lines.append('### '+group+'\n\n| 번호 / 동물 | 눈·얼굴 | 구별할 특징 | 주의할 점 |\n|---|---|---|---|\n')
        for r in entries:
            ident=(str(r['number']).zfill(3) if r['kind']=='확장 160유형' else '기존 '+r['modelName']+' → '+str(r['number']).zfill(3))
            cells=[ident+' '+r['modelName'],r['face'],r['identity'],r['caution']]
            lines.append('| '+' | '.join(x.replace('|','\\|').replace('\n',' ') for x in cells)+' |\n')
        lines.append('\n')
    lines.append('## 기존 모델의 대응 관계\n\n기존 12개는 같은 유형의 계획을 적용하는 별도 에셋입니다. 표시 번호는 참고할 확장 유형의 번호이며 같은 파일이라는 뜻은 아닙니다.\n\n')
    lines.extend('- '+r['displayName']+' → '+str(r['number']).zfill(3)+' · `'+r['assetId']+'`\n' for r in rows if r['kind']=='기존 모델')
    document=''.join(lines)
    if application:
        document=document.replace('**아직 모델을 수정하지 않은 검토안**입니다.','**172개 적용 완료** 상태의 유형별 제작 기준입니다.').replace('현재 미리보기는 수정 전 모습입니다.','현재 미리보기는 적용 후 모습입니다. [직전/적용 후 비교]('+application['comparison']+')에서 비교할 수 있습니다.')
    (HERE/'plan.md').write_text(document,encoding='utf-8')
    (HERE/'plan.json').write_text(json.dumps({'status':'applied' if application else 'proposal-only','application':application,'types':160,'assets':172,'rules':'plan.md','assetsPlan':rows,'sources':[{'title':t,'url':u} for t,u in SOURCES]},ensure_ascii=False,indent=2),encoding='utf-8')
    with (HERE/'plan.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['number','modelName','displayName','kind','group','assetId','face','identity','caution','preview','glb']);w.writeheader();w.writerows(rows)
    groups=list(dict.fromkeys(r['group'] for r in rows));page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>동물별 얼굴 데포르메 계획</title><style>body{font:15px Malgun Gothic,system-ui;background:#f5f3ed;color:#26394a;margin:0}header{padding:25px 4vw;background:#fffaf1}h1{font-size:26px}p{line-height:1.7;max-width:1100px}input,select{padding:11px;border:1px solid #b8c9c2;border-radius:8px;background:white;margin:4px}main{padding:18px 4vw;overflow-x:auto}table{width:100%;min-width:960px;border-collapse:collapse;background:white}th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid #e1e8e4;line-height:1.55}th{background:#e4eee8}td:first-child{width:155px}img{width:140px;border-radius:7px}small{color:#667d80}a{color:#247b7c}details{max-width:1100px;margin:12px 0}li{margin:8px 0}</style><header><h1>동물마다 다른 귀여운 얼굴 계획</h1><p><strong>계획안 · 모델 변경 전</strong>　160유형과 기존 모델 12개, 총 172개 대응<br>몸과 종별 다리 자세를 유지하며 눈·얼굴을 소폭 부드럽게 합니다. 눈·입이 없거나 구조가 다른 생물은 사람 얼굴을 임의로 추가하지 않습니다. 표의 이미지는 현재 모습입니다.</p><details><summary>공통 기준과 확인 순서</summary><ol><li>종을 구별하는 귀·코·주둥이·부리·겹눈과 눈 위치를 먼저 유지합니다. 포유류의 눈 10~30% 확대는 시험 범위일 뿐 전체 일괄 적용값이 아닙니다.</li><li>밝은 눈가가 어두운 부분에 가려지지 않도록 불투명 재질·깊이 검사와 명도 차이를 유지합니다.</li><li>몸과 다리 자세·상대 크기·선택 ID를 유지하고, 바뀐 경계는 사양과 게임 카탈로그에 반영합니다.</li><li>대표 10개 시안의 정면·측면과 작은 화면을 확인한 뒤 전체에 적용합니다. 이 페이지는 작업을 진행하기 전의 계획입니다.</li></ol></details><details><summary>자료와 한계</summary><p>공식 기관 자료는 구조·식별 특징을 참고한 것이며 전체 172개 모델의 종별 정확성 인증이 아닙니다. 통용명은 대표형입니다. 아래 항목별 변화는 디자인 제안입니다.</p>__SOURCES__</details><p><a href="plan.md">전체 계획 문서</a> · <a href="plan.csv">전체 표 CSV</a> · <a href="../../expansion-160/gallery.html">현재 동물 갤러리</a></p><input id="q" placeholder="동물 이름·특징·에셋 ID 검색"><select id="group"><option value="all">모든 분류</option>__GROUPS__</select><select id="kind"><option value="all">모든 모델</option><option>확장 160유형</option><option>기존 모델</option></select><strong id="count"></strong></header><main><table><thead><tr><th>현재 모습 / 모델</th><th>눈·얼굴</th><th>구별할 특징</th><th>주의할 점</th></tr></thead><tbody id="rows"></tbody></table></main><script>const data=__DATA__,el=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){const q=el('#q').value.trim().toLowerCase(),g=el('#group').value,k=el('#kind').value,items=data.filter(r=>(g==='all'||r.group===g)&&(k==='all'||r.kind===k)&&[r.number,r.displayName,r.face,r.identity,r.caution,r.assetId].join(' ').toLowerCase().includes(q));el('#count').textContent=items.length+'개';el('#rows').innerHTML=items.map(r=>`<tr><td><a href="${esc(r.preview)}"><img loading="lazy" src="${esc(r.preview)}" alt="현재 ${esc(r.displayName)} 모습"></a><br><strong>${esc(r.displayName)}</strong><br><small>${esc(r.kind)} · ${String(r.number).padStart(3,'0')}<br>${esc(r.assetId)}</small></td><td>${esc(r.face)}</td><td>${esc(r.identity)}</td><td>${esc(r.caution)}</td></tr>`).join('')}el('#q').oninput=show;el('#group').onchange=show;el('#kind').onchange=show;show();</script></html>'''
    page=page.replace('__DATA__',json.dumps(rows,ensure_ascii=False,separators=(',',':'))).replace('__GROUPS__',''.join('<option>'+html.escape(g)+'</option>' for g in groups)).replace('__SOURCES__','<ul>'+''.join('<li><a href="'+u+'">'+html.escape(t)+'</a></li>' for t,u in SOURCES)+'</ul>')
    if application:
        page=page.replace('계획안 · 모델 변경 전','172개 적용 완료 · 유형별 기준').replace('이 페이지는 작업을 진행하기 전의 계획입니다.','대표 시안 확인 뒤 전체 적용을 완료했습니다. 이 표는 적용 기준입니다.')
        page=page.replace('</header>','<p><a href="'+application['comparison']+'">직전 / 적용 후 얼굴 비교 갤러리</a></p></header>',1)
    (HERE/'index.html').write_text(page,encoding='utf-8')
    print(json.dumps({'types':160,'legacy':12,'assets':len(rows),'groups':len(groups),'allPreviewsAndModelsExist':True},ensure_ascii=False))
if __name__=='__main__':main()
