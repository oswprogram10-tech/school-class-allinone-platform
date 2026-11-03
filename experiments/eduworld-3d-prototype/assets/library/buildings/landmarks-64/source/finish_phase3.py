"""Record measured phase-3 results after the parser and browser checks finish."""
import json,re,subprocess
import build_phase3 as p
OUT=p.OUT;RUN=p.RUN;PROJECT=p.PROJECT;GAME=p.GAME

def main():
    check=json.loads((RUN/'validation.json').read_text(encoding='utf-8'));browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'));log=(RUN/'regression.txt').read_text(encoding='utf-8-sig')
    assert check['allPassed']and browser['allPassed']and len(browser['renders'])==54 and len(browser['entryChecks'])==18
    assert re.search(r'pass 50\b',log)and re.search(r'fail 0\b',log)
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'));rows=manifest['assets'];new=[r for r in rows if r['phase']==3]
    selected=int(subprocess.check_output(['node','-e',"process.stdout.write(String(require('./src/assets.js').list().length))"],cwd=GAME,text=True))
    catalog=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'))
    summary={'allPassed':True,'phase3Count':23,'completedLandmarks':54,'remainingLandmarks':10,'newTriangles':sum(r['triangles']for r in new),'newBytes':sum(r['bytes']for r in new),'newTriangleRange':[min(r['triangles']for r in new),max(r['triangles']for r in new)],'totalTriangles':check['totalTriangles'],'totalBytes':check['totalBytes'],'generatedCatalogue':catalog['assetCount'],'selectableAssets':selected,'sourceGlbCount':catalog['sourceGlbCount'],'preservedPriorGlbs':check['priorModelsPreserved'],'stableOldIDs':check['stableOldIDs'],'parserModels':54,'placementCases':432,'browserModels':54,'newUIEntries':18,'regressionsPassed':50,'priorPavilionStairs':browser['priorPavilionStairs'],'productionDeployment':False}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    table='|ID|모델|원본 W×D×H|기본 표시 배율|삼각형|출입|\n|---|---|---:|---:|---:|---|\n'
    for r in new:
        d=r['dimensionsGameUnits'];table+=f"|{r['candidateId']}|{r['koreanName']}|{d['width']:.2f}×{d['depth']:.2f}×{d['height']:.2f}|{r['recommendedDisplayScale']}|{r['triangles']:,}|{'외관 전시'if r['interiorType']=='none'else r['interiorType']+' 공통 단층'}|\n"
    note=f'''## 3차 랜드마크23개 · 2026-10-27

사용자 ‘여기서도 다음 단계 진행’ 승인에 따라 계획의3차23개(SKY6/TWR2/CUL5/HER4/INF6)를 제작했다. 총54개이며 마지막4차10개는 남아 있다. 새23개 GLB/개별사양/설계카드와3방향PNG69개,실제게임렌더23개,3장 모아보기/원본게임축척/실제게임비교판을 제공한다.

[전체54개](gallery.html) · [3차23개 체험](phase3-entry-preview.html) · [새23개 모아보기·축척](review-phase3.html) · [기존31개·경회루 체험](phase2-entry-preview.html). 전시용 도로의 칸 수와 모델 간격을 유지하기 위해 체험 지도는 기존31개와 새23개로 나눈다. 게임 선택 목록에는54개 모두 등록되어 있다.

회전하는 둥근 삼각 단면/직사각 단면,별형 쌍탑·연결교,후퇴 층군,3탑·스카이데크,활형 평면·격자,삼각→원형 철골탑,적백 격자,방향성 셸,꽃잎,중앙이 열린 토러스,외벽 밖 철골 엮음,목재 처마,지붕 없는 열주 유적,돔/반돔/첨탑,9개 양파형 돔,연결 성채,현수/가동교 외형/사장교,천창 돔,나비형 셸,반복 곡선 리브로 구분했다. 국가체육장 격자를 외벽 밖으로 이동하고 성채 창문 좌표를 고친 뒤 재출력했다. 원본 삼각형 예산을 초과한 쌍탑·기차역은 형태를 유지하면서 불필요한 띠/리브 수를 줄였다.

복합체는 계획된 연결 본체만 포함한다. 페트로나스2탑+연결교,마리나3탑+상부데크,아야소피아 본당/반돔/부벽/4첨탑,노이슈반슈타인 연결익/주요탑이다. 주변 도시·리조트·정원·산·수변은 없다. 파르테논은 지붕 전체를 복원하지 않은 유적 해석이다. 미래박물관 무늬는 아랍어 문구를 가장하지 않은 비문자 추상 선이다. 주얼은 외피/천창이며 폭포 내부를 복원하지 않았다. TWA는 원 터미널 본체이며 호텔 부속동은 없다.

새23개 중18개는 지상에서 공통 단층 실내로 전환한다. 도쿄타워·파르테논·교량3개는 외관 전시형이다. 교량은 정적 메시로 도로 연결·통행·개폐·항해 기능을 추가하지 않았다. 모든 새 모델의walkSurface는null이고 전망대·상층·외부계단 보행은 별도다. 기존 경회루 마루/계단과 루브르 전실은 GLB 파일까지 보존했다. 전체54개는 공통실내42/외관전시12(경회루 마루1 포함)이다.

원본GLB는게임좌표값/+Y위/+Z앞/바닥중앙/meter환산null을 유지한다. 표의 치수는실제미터가아니다. 넓은 문화건축과 교량은 기본 표시 배율을 사양/카탈로그에 기록했다. 축척판은 실제 내보낸 원본GLB를 재독해 같은바닥선·배율에서 비교하며,사진은개별화면맞춤이다. 모든 재질은불투명PBR/선형정점색이고 밝은 프레임은뒤면과겹치지않게띄웠다.

새23개 {summary['newTriangles']:,}삼각형/{summary['newBytes']:,}bytes,개별 {summary['newTriangleRange'][0]:,}~{summary['newTriangleRange'][1]:,}삼각형. 전체54개 {summary['totalTriangles']:,}삼각형/{summary['totalBytes']:,}bytes. 생성카탈로그{catalog['assetCount']:,}/전체선택{selected:,}/전체GLB{catalog['sourceGlbCount']:,}이다. 도시주거134개도 최종카탈로그에 포함했다.

검증:실제게임파서54개·서로다른POSITION형상54개·면/법선/경계/정점색/불투명·중앙구멍광선·카탈로그치수/배율·회전/배율432배치·JSON복원/실내바인딩,기존GLB{check['priorModelsPreserved']:,}개와기존선택ID{check['stableOldIDs']:,}개보존. 실제Chrome54개3D모달/렌더·새18개입장/귀환/퇴장·경회루계단상승/하강/지붕복귀통과. 기존출입/수업/화면/도로합성회귀50개통과. 실제학급/물리기기/운영배포검증은아니다.

재생성:source/build_phase3.py → source/publish_phase3.py → 기존 tools/build_asset_catalog.py → source/validate_phase3.cjs → source/build_phase3_preview.py. 별도 source/browser_phase3.cjs로 화면검증. historical build_pilot.py/publish_collection.py는 과거8/31개 대상이므로 최신54개게시에는사용하지않는다. phase2_exhibit는phase<=2로명시필터해기존31개체험을유지했다. 새의존성/설치/외부메시복사/배포/커밋/실제데이터변경없음.

{table}
'''
    readme=OUT/'README.md';text=readme.read_text(encoding='utf-8');text=text.replace('# 랜드마크31개 · 1차8+2차23','# 랜드마크54개 · 1차8+2차23+3차23',1)
    text=text.replace('현재 2차까지 총31개를 제작·게임 등록했습니다. 아래8개 설명은 첫 시범의 기록이며, 최신23개와31개 체험은 다음 링크를 사용하세요. [전체31개 갤러리](gallery.html) · [새23개 모아보기·축척](review-phase2.html) · [31개 게임 체험](phase2-entry-preview.html).','현재3차까지 총54개를 제작·게임 등록했습니다. 아래1차/2차 설명과 수량은 당시 기록입니다. 최신 링크: [전체54개 갤러리](gallery.html) · [3차23개 검토판](review-phase3.html) · [3차23개 체험](phase3-entry-preview.html) · [기존31개 체험](phase2-entry-preview.html). 마지막4차10개가 남아 있습니다.')
    text=text.replace('후보마다 대표 외형1개씩 총31개이며, 나머지33개는3차·4차 대상입니다.','후보마다 대표 외형1개씩3차까지총54개이며, 나머지10개는4차대상입니다.')
    text=text.replace('[전체 모아보기](overview.jpg) · [동일 축척판](scale-lineup.png) · [게임 체험](entry-preview.html)','[전체 모아보기](overview.jpg) · [3차 축척판](review-phase3.html) · [3차 게임 체험](phase3-entry-preview.html)')
    if '## 3차 랜드마크23개'not in text:text+='\n\n'+note
    readme.write_text(text,encoding='utf-8')
    # Add actual GPU review sheets without republishing or changing the checked gallery controls.
    review=OUT/'review-phase3.html';text=review.read_text(encoding='utf-8')
    if 'phase3-game-overview-01.jpg'not in text:text=text.replace('</main>', ''.join(f'<h2>실제 게임 렌더 {i}/3</h2><img style="width:100%" src="phase3-game-overview-{i:02d}.jpg">'for i in range(1,4))+'</main>')
    review.write_text(text,encoding='utf-8')
    research=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26';progress={'date':'2026-10-27','completedCount':54,'phase1':8,'phase2':23,'phase3':23,'nextPhase4':10,'remainingCount':10,'completedIds':[r['candidateId']for r in rows],'gallery':'../../landmarks-64/gallery.html','preview':'../../landmarks-64/phase3-entry-preview.html','priorPreview':'../../landmarks-64/phase2-entry-preview.html','productionDeployment':False}
    (research/'implementation-progress.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2),encoding='utf-8')
    task=PROJECT/'.mece/cells/EW-LANDMARK-PHASE3-20261027/REPORT.md';task.write_text('# 랜드마크3차 완료 보고\n\n'+note+'\n\n증거: 전용RUN baseline.json/before-landmarks31.zip/catalog-before.json/validation.json/browser-validation.json/regression.txt/summary.json. 도시주거134개는다른셀소유라부모보존대상에서제외했고최종통합등록을확인했다. 사용자시각검토는별도다.\n',encoding='utf-8')
    notice=f'\n\n## 랜드마크3차23개 · 2026-10-27\n\nEW-LANDMARK-PHASE3-20261027: 신규23개·통합54개GLB/갤러리/원본축척/별도23개체험등록. 실제파서54·432배치·새18UI출입·기존경회루계단·회귀50통과. 기존5473GLB/5568ID보존. 총선택{selected}/생성{catalog["assetCount"]}/GLB{catalog["sourceGlbCount"]},도시134포함. 마지막4차10개남음. 교량정적/공통단층실내/실측복원아님. 셀REPORT참고. 운영배포없음.\n'
    for dest in [PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        with dest.open('a',encoding='utf-8')as f:f.write(notice)
    decisions=OUT.parent/'housing-production-decisions-2026-10-26.md'
    with decisions.open('a',encoding='utf-8')as f:f.write('\n\n## 도시 주거134종 명시 승인·완료 · 2026-10-27\n\n사용자 “Urban housing discussion에게 계획된134종을 실행해달라고”에 따라 원안40유형134종을독립GLB로제작·등록했다. 위의‘승인전논의안’은과거상태기록이다. 도시군은22+18+39+16+30+9종이다. 최종원안대응표/검색3D갤러리/축척/134바인딩육상출입체험은 urban-housing-134/에있다. 전134종파서/배치/저장복원/메모리서버출입,40대표GPU·13대표UI출입/기존22회귀통과. 공통단층실내만지원하며외관계단/발코니/상층보행미구현. 배치세트추가제작없음. 부모최종카탈로그에134종포함확인. 상세는 EW-URBAN-HOUSING-134-20261027/REPORT.md.\n')
    with (GAME/'integration/ASSET_LIBRARY_REPORT.md').open('a',encoding='utf-8')as f:f.write('\n\n도시주거134종도병행제작/검증완료. 독립40유형134종의계획대응과전체출입검증은 EW-URBAN-HOUSING-134-20261027/REPORT.md 참고. 미보유시설조사는430후보(명세상160/세분화270),기존도시등록이전스냅샷이므로제작전중복재대조필요. 조사결과는 research/missing-facility-types-2026-10-27/index.html 이며제작모델수에더하지않음.\n')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
