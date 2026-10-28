"""Publish the 64-model collection and separate phase-4 review sheets."""
import json,base64,sys,html
import publish_collection as old
OUT=old.OUT

def card(r,modal=False):
    text=old.card(r,modal)
    if r['phase']>=3:text=text.replace('1차·입구 보강',str(r['phase'])+'차 신규')
    if r.get('recommendedDisplayScale',1)!=1:text=text.replace('<p>외관 전시형',f'<p>기본 표시 배율 {r["recommendedDisplayScale"]} · 외관 전시형').replace('<p>공통 실내 연결',f'<p>기본 표시 배율 {r["recommendedDisplayScale"]} · 공통 실내 연결')
    return text

def publish():
    rows=[json.loads((OUT/cid/('ew3d-landmark-'+cid.lower()+'-v1.asset.json')).read_text(encoding='utf-8'))|{'phase':1}for cid in old.b.IDS]
    rows+=json.loads((OUT/'phase2-manifest.json').read_text(encoding='utf-8'))['assets']
    rows+=json.loads((OUT/'phase3-manifest.json').read_text(encoding='utf-8'))['assets']
    new=json.loads((OUT/'phase4-manifest.json').read_text(encoding='utf-8'))['assets'];rows+=new
    assert len(rows)==64 and len({r['assetId']for r in rows})==64
    (OUT/'manifest.json').write_text(json.dumps({'title':'랜드마크64개 · 전체계획완료','count':64,'plannedCandidates':64,'completedPhaseCounts':{'1':8,'2':23,'3':23,'4':10},'remainingCandidates':0,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    sys.path.insert(0,str(OUT.parent/'commercial-culture-transport-650x2/source'));from build_collection import STYLE,VIEWER
    start=f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크64개</title><style>{STYLE}[hidden]{{display:none!important}}</style>'
    header='''<header><h1>랜드마크 · 64개</h1><p>1차8 + 2차23 + 3차23 + 4차10. 계획한64개 모델의 제작·게임 등록을 완료했습니다.</p><p><a href="phase4-entry-preview.html">마지막10개 게임 체험</a> · <a href="review-phase4.html">마지막10개 검토·축척</a> · <a href="phase3-entry-preview.html">3차23개 체험</a> · <a href="phase2-entry-preview.html">기존31개·경회루 계단</a> · <a href="README.md">제작·기능 범위</a></p><p>공통 단층 실내52개, 외관 전시12개(경회루 마루1 포함). 교량은 정적 전시입니다. 사그라다는2026-02공식 설계의18탑계획형을 바탕으로 하며 현재 공사상태의 복원이 아닙니다. 개별 사진은 화면맞춤, 축척판은 원본 게임단위 기준입니다.</p><nav><input id="q" aria-label="검색" placeholder="이름·영문·후보ID 검색"><select id="phase" aria-label="제작 단계"><option value="">전체 단계</option><option value="4">4차 신규10개</option><option value="3">3차23개</option><option value="2">2차23개</option><option value="1">1차8개</option></select><select id="group" aria-label="분류"><option value="">전체 분류</option><option value="sky">마천루</option><option value="twr">전망탑</option><option value="cul">문화 건축</option><option value="her">역사 건축</option><option value="inf">교량·교통 건축</option></select><span id="count">64개</span></nav></header>'''
    controls='''<script>const $=s=>document.querySelector(s);function filter(){let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!a.dataset.name.toLowerCase().includes($('#q').value.toLowerCase())||($('#phase').value&&a.dataset.phase!==$('#phase').value)||($('#group').value&&a.dataset.group!==$('#group').value);if(!a.hidden)n++});$('#count').textContent=n+'개'}$('#q').oninput=$('#phase').onchange=$('#group').onchange=filter;filter();</script>'''
    (OUT/'gallery.html').write_text(start+header+'<main>'+''.join(card(r)for r in rows)+'</main>'+controls+'</html>',encoding='utf-8')
    for group in('sky','twr','cul','her','inf'):
        subset=[r for r in rows if r['candidateId'].lower().startswith(group+'-')]
        embedded=[{'assetId':r['assetId'],'name':r['koreanName'],'variant':str(r['phase'])+'차','embedded':base64.b64encode((OUT/r['glb']).read_bytes()).decode()}for r in subset]
        viewer=VIEWER.replace('../../../../../','../../../../').replace('MODELS',json.dumps(embedded,ensure_ascii=False))
        page=start+'<header><h1>랜드마크 3D 보기</h1><p><a href="gallery.html">전체64개로 돌아가기</a> · 드래그 회전 · 휠 확대</p></header><main>'+''.join(card(r,True)for r in subset)+'</main><dialog id="viewer"><div class="viewerbar"><strong id="title"></strong><button id="close">닫기</button></div><p id="hint"></p><canvas id="canvas"></canvas></dialog>'+viewer+'</html>'
        (OUT/(group+'-gallery.html')).write_text(page,encoding='utf-8')
    review=start+'<header><h1>4차 신규10개 · 모아보기·동일 축척</h1><a href="gallery.html">전체64개 보기</a><p>원본 GLB 게임 좌표의 동일 축척입니다. 넓은 건물은 게임에 배치할 때 별도의 기본 표시 배율을 적용합니다. 카드의 좌표 치수와 실제 미터 치수는 다릅니다. 복합체는 계획된 본체만, 교량은 정적 외관만 제공합니다.</p></header><main style="display:block">'
    for i in range(2):
        subset=new[i*8:(i+1)*8];image=f'phase4-overview-{i+1:02d}.jpg';scale=f'phase4-scale-{i+1:02d}.png';old.overview(subset,image,f'랜드마크 4차 · {i+1}/2');old.scale_sheet(subset,scale)
        review+=f'<h2>{i+1}/2 · 개별 화면 맞춤</h2><img style="width:100%" src="{image}"><h2>원본 게임 좌표 같은 축척</h2><img style="width:100%" src="{scale}">'
    if all((OUT/f'phase4-game-overview-{i:02d}.jpg').is_file()for i in(1,2)):
        review+=''.join(f'<h2>실제 게임 렌더 {i}/2</h2><img style="width:100%" src="phase4-game-overview-{i:02d}.jpg">'for i in(1,2))
    (OUT/'review-phase4.html').write_text(review+'</main></html>',encoding='utf-8');old.overview(rows,'overview.jpg','랜드마크64개 · 전체계획완료')
    print('Published 64 models / five self-contained 3D galleries / phase4 review',flush=True)

if __name__=='__main__':publish()
