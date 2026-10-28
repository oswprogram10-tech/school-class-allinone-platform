"""Publish measured completion records for the final ten landmark assets."""
import json,re,math,subprocess
from PIL import Image,ImageDraw
import build_phase4 as p
OUT=p.OUT;RUN=p.RUN;PROJECT=p.PROJECT;GAME=p.GAME;b=p.b

def main():
    validation=json.loads((RUN/'validation.json').read_text(encoding='utf-8'));browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'));log=(RUN/'regression.txt').read_text(encoding='utf-8-sig')
    assert validation['allPassed']and browser['allPassed']and len(browser['renders'])==64 and len(browser['entryChecks'])==10
    assert re.search(r'pass 50\b',log)and re.search(r'fail 0\b',log)
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'));rows=manifest['assets'];new=[r for r in rows if r['phase']==4];assert len(rows)==64 and len(new)==10
    for k in range(2):
        subset=new[k*8:(k+1)*8];im=Image.new('RGB',(1800,70+470*math.ceil(len(subset)/4)),'#f0ede4');d=ImageDraw.Draw(im);d.text((22,16),f'실제 게임 렌더 · 최종4차 · {k+1}/2',font=b.font(28),fill='#344b54')
        for j,r in enumerate(subset):
            x=j%4*450;y=70+j//4*470
            with Image.open(OUT/r['candidateId']/'game-render.png')as pic:pic.thumbnail((440,385));im.paste(pic,(x+(450-pic.width)//2,y))
            d.text((x+12,y+390),r['koreanName'],font=b.font(21),fill='#344b54');d.text((x+12,y+425),f"{r['candidateId']} · {r['triangles']:,}면",font=b.font(16),fill='#617579')
        im.save(OUT/f'phase4-game-overview-{k+1:02d}.jpg',quality=94)
    review=OUT/'review-phase4.html';text=review.read_text(encoding='utf-8')
    if 'phase4-game-overview-01.jpg'not in text:text=text.replace('</main>', ''.join(f'<h2>실제 게임 렌더 {i}/2</h2><img style="width:100%" src="phase4-game-overview-{i:02d}.jpg">'for i in(1,2))+'</main>')
    review.write_text(text,encoding='utf-8')
    inventory=json.loads((GAME/'assets/library/reports/asset-inventory-2026-10-28/summary.json').read_text(encoding='utf-8'))
    summary={'allPassed':True,'completedLandmarks':64,'remainingLandmarks':0,'phaseCounts':manifest['completedPhaseCounts'],'newModels':10,'newTriangles':sum(r['triangles']for r in new),'newBytes':sum(r['bytes']for r in new),'triangleRange':[min(r['triangles']for r in new),max(r['triangles']for r in new)],'totalTriangles':validation['totalTriangles'],'totalBytes':validation['totalBytes'],'preservedGLBs':validation['priorModelsPreserved'],'preservedCatalogueIDs':validation['stableOldIDs'],'parserModels':64,'placementCases':512,'interiors':52,'openStructures':12,'browserModels':64,'lastPhaseUIEntries':10,'regressions':50,'priorPavilionStairs':browser['priorPavilionStairs'],'inventory':inventory,'productionDeployment':False,'userVisualReview':'pending'}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    table='|ID|모델|원본 W×D×H|기본 표시 배율|삼각형|실내|\n|---|---|---:|---:|---:|---|\n'
    for r in new:
        d=r['dimensionsGameUnits'];table+=f"|{r['candidateId']}|{r['koreanName']}|{d['width']:.2f}×{d['depth']:.2f}×{d['height']:.2f}|{r['recommendedDisplayScale']}|{r['triangles']:,}|공통 {r['interiorType']} 단층|\n"
    note=f'''## 최종4차10개 · 64개 전체 제작 완료 · 2026-10-28

사용자 ‘마지막 단계까지 진행’ 승인에 따라 SKY-17/19,TWR-07,CUL-02/04/11/12,HER-08/13/14를 추가했다. 1차8+2차23+3차23+4차10=64개 모두 제작·게임 등록했으며 미제작 후보0개다. 각 후보 대표형1개다. 사용자 최종 시각 검토는 아직 대기다.

[전체64개 검색·3D](gallery.html) · [마지막10개 검토·축척](review-phase4.html) · [마지막10개 게임 출입](phase4-entry-preview.html) · [3차23개 체험](phase3-entry-preview.html) · [기존31개·경회루](phase2-entry-preview.html). 3개 체험지도에 나누어 제공하며 선택목록에는64개 모두 등록되어 있다.

새10개는6패턴 물결 발코니,큰 비대칭 절삭과 경사진 크라운,허리가 좁은 교차격자/안테나,연결된 금속 곡면 덩어리,바닥에서 지붕으로 이어지는 흰 능선,유선형 연결본체와 이음선,두께 있는 교차원반,층단형 수도원·교회·부벽,18개 주요탑 계획형,중앙5탑·기단을 각각 살렸다. 초기 검토에서 앙코르 기단의 겹친 면을높이차로분리하고,DDP선무늬를외피밖으로띄웠으며,몽생미셸창/부벽과빌바오곡면매스를보강했다. 모든10개는독자생성메시로기존모델복제가아니다.

범위:몽생미셸은연결수도원/주요탑/부벽만,앙코르는중앙5탑/연결기단/내부회랑만,DDP는연결전시본체만. 섬마을/유적공원/해자/주변광장은없다. 빌바오외부작품/알함라쇼핑몰/카타르옛궁전도별도다. 사그라다는2026-02 공식설계자료의18탑구성을기준으로한게임해석으로2026-10실제준공상태복원이아니다. 각모델DESIGN.md 및 RUN/reference-review.json에자료/범위를남겼다.

10개모두지상출입에서기존office/culture공통단층실내로전환한다. 새로운외관계단/상층/전망대/발코니보행은구현하지않았다. 기존경회루계단/마루/지붕걷기와루브르전실은GLB해시까지보존했다. 전체64개는실내전환52개/외관전시12개(경회루보행1개포함)다. 교량3개는정적전시로통행/개폐기능은없다.

파일:계획의기존 assets/library/buildings/landmarks-64/<후보ID>/ 경로에GLB/asset.json/DESIGN/3방향PNG/실제게임렌더를저장했다. 원본게임좌표값/+Y위/+Z앞/바닥중앙/metersPerGameUnit=null과밝은불투명PBR/선형정점색체계를유지했다. 카드치수는실제미터가아니다. 원본GLB재독축척판과개별화면맞춤이미지를구분한다. 카타르는기본표시배율0.86을명시했다.

새10개 {summary['newTriangles']:,}삼각형/{summary['newBytes']:,}bytes,개별 {summary['triangleRange'][0]:,}~{summary['triangleRange'][1]:,}삼각형. 전체64개 {summary['totalTriangles']:,}삼각형/{summary['totalBytes']:,}bytes. 전체선택 {inventory['selectableAssets']:,}개(GLB{inventory['glbAssets']:,}+내장5),생성카탈로그{inventory['generatedCatalogueRows']:,}행,원본GLB{inventory['sourceGlbs']:,}개다. 전체에셋검색표/CSV도최신수량으로갱신했다. 과거영문분류building/nature/terrain을대응하는한글분류에합산했다.

검증:실제게임파서64개·64개형상고유성·면/법선/경계/치수/정점색/불투명·열린구조광선·512배치/회전/축척·JSON복원/실내연결통과. 기존GLB6060개와생성ID6021개보존. 실제Chrome64개3D모달/64개GPU렌더,새10개입장/귀환/퇴장,경회루상승/하강/지붕복귀통과. 기존출입/수업/화면/도로회귀50개통과. 합성자료/메모리·임시저장소/로컬서버만사용했다. 실제학급/학교기기/운영배포시험은아니다.

재생성:source/build_phase4.py → source/publish_phase4.py → 기존 tools/build_asset_catalog.py → source/validate_phase4.cjs → source/build_phase4_preview.py. source/browser_phase4.cjs는별도합성화면검증. source/build_phase3.py의공통내보내기만계획phase에따라메타데이터를기록하도록확장했으며기존54개를재생성하지않았다. 과거8/31/54개전용게시도구로최신64개갤러리를덮어쓰지않는다. 새의존성/설치/배포/커밋/실제데이터변경없음.

{table}
'''
    readme=OUT/'README.md';text=readme.read_text(encoding='utf-8');lines=text.split('\n',1);text='# 랜드마크64개 · 전체 계획 제작 완료\n\n현재64개모두게임에등록했습니다. 아래1~3차수량은당시기록입니다. [전체64개](gallery.html) · [최종10개검토](review-phase4.html) · [최종10개체험](phase4-entry-preview.html).\n\n'+lines[1]
    text=text.replace('현재3차까지 총54개를 제작·게임 등록했습니다. 아래1차/2차 설명과 수량은 당시 기록입니다. 최신 링크: [전체54개 갤러리](gallery.html) · [3차23개 검토판](review-phase3.html) · [3차23개 체험](phase3-entry-preview.html) · [기존31개 체험](phase2-entry-preview.html). 마지막4차10개가 남아 있습니다.','1~3차진행기록:54개. 최신현황은최종4차절과전체64개갤러리를참조하세요.')
    text=text.replace('후보마다 대표 외형1개씩3차까지총54개이며, 나머지10개는4차대상입니다.','후보마다 대표 외형1개씩4차까지총64개를완료했습니다.')
    if '## 최종4차10개'not in text:text+='\n\n'+note
    readme.write_text(text,encoding='utf-8')
    research=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26';progress={'date':'2026-10-28','completedCount':64,'phase1':8,'phase2':23,'phase3':23,'phase4':10,'remainingCount':0,'completedIds':[x['candidateId']for x in rows],'gallery':'../../landmarks-64/gallery.html','preview':'../../landmarks-64/phase4-entry-preview.html','productionDeployment':False,'reviewStatus':'user visual review pending'}
    (research/'implementation-progress.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2),encoding='utf-8')
    plan=research/'implementation-plan.json';d=json.loads(plan.read_text(encoding='utf-8'));byid={x['candidateId']:x for x in rows}
    for a in d['assets']:
        a['implementationStatus']='제작·게임등록완료 · 사용자시각검토대기';a['completedAssetId']=byid[a['id']]['assetId'];a['completedPath']='assets/library/buildings/landmarks-64/'+byid[a['id']]['glb']
    d['completion']={'date':'2026-10-28','count':64,'remaining':0,'source':'landmarks-64/manifest.json','functionScope':'static exteriors; 52 shared single-floor interiors; retained pavilion walk surface'}
    plan.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    md=research/'implementation-plan.md';t=md.read_text(encoding='utf-8');mark='## 제작 완료 현황 · 2026-10-28'
    if mark not in t:t=t.split('\n',1)[0]+'\n\n'+mark+'\n\n1차8/2차23/3차23/4차10,총64개제작·게임등록완료. 이하문서는원래제안기록입니다. [전체64개갤러리](../../landmarks-64/gallery.html) · [최종10개체험](../../landmarks-64/phase4-entry-preview.html). 공통단층실내52/외관전시12이며상층이동은별도기능입니다.\n'+t.split('\n',1)[1]
    md.write_text(t,encoding='utf-8')
    planhtml=research/'implementation-plan.html';t=planhtml.read_text(encoding='utf-8')
    if 'data-completion="64"'not in t:t=t.replace('<h1>랜드마크 64개 구현 계획</h1>','<h1>랜드마크 64개 구현 계획</h1><p data-completion="64"><strong>2026-10-28:64개모두제작·게임등록완료.</strong> 이하문서는원래제안기록입니다. <a href="../../landmarks-64/gallery.html">완성64개갤러리</a> · <a href="../../landmarks-64/phase4-entry-preview.html">최종10개게임체험</a>. 단층실내52개/외관전시12개이며상층이동은별도기능입니다.</p>')
    planhtml.write_text(t,encoding='utf-8')
    (PROJECT/'.mece/cells/EW-LANDMARK-PHASE4-20261028/REPORT.md').write_text('# 랜드마크 최종4차 완료 보고\n\n'+note+'\n\n증거:전용RUN baseline.json/before-landmarks54.zip/catalog-before.json/existing-assets-audit.json/reference-review.json/validation.json/browser-validation.json/regression.txt/summary.json.\n',encoding='utf-8')
    notice=f'\n\n## 랜드마크 최종4차·64개 완료 · 2026-10-28\n\nEW-LANDMARK-PHASE4-20261028:마지막10개독립GLB/설계/3뷰/게임렌더/검토·축척/10개체험제작. 64/64제작·등록완료,사용자시각검토대기. 전체파서64/512배치/새10UI출입/경회루보행/기존50회귀통과,기존6060GLB/6021ID보존. 전체선택6049(GLB6044+내장5),생성6031,원본GLB6070. 공통단층52/외관전시12,교량정적. 상층이동/실측복원/운영배포없음. 셀REPORT와RUNsummary참고.\n'
    for dest in [PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        with dest.open('a',encoding='utf-8')as f:f.write(notice)
    print(json.dumps({k:v for k,v in summary.items()if k!='inventory'},ensure_ascii=False))

if __name__=='__main__':main()
