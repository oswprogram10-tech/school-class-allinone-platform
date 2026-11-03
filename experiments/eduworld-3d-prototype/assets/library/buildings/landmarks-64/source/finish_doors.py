"""Record the final attached-door assets after actual parser and browser checks."""
import json,re,math,html
from PIL import Image,ImageDraw
from refine_doors import OUT,RUN,PROJECT,GAME,b

def image_sheet(rows,file,title,image_key):
    im=Image.new('RGB',(1800,70+470*math.ceil(len(rows)/4)),'#f0ede4');d=ImageDraw.Draw(im);d.text((20,15),title,font=b.font(28),fill='#344b54')
    for i,row in enumerate(rows):
        x=i%4*450;y=70+i//4*470
        with Image.open(OUT/row['candidateId']/image_key)as pic:pic.thumbnail((440,385));im.paste(pic,(x+(450-pic.width)//2,y))
        d.text((x+12,y+390),row['koreanName'],font=b.font(21),fill='#344b54');d.text((x+12,y+425),row['candidateId'],font=b.font(16),fill='#617579')
    im.save(OUT/file,quality=93)

def main():
    validation=json.loads((RUN/'validation.json').read_text(encoding='utf-8'));contact=json.loads((RUN/'contact-validation.json').read_text(encoding='utf-8'));browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'));regression=(RUN/'regression.txt').read_text(encoding='utf-8-sig')
    compatibility=json.loads((RUN/'prior-map-reconnection.json').read_text(encoding='utf-8'))
    assert all(x['allPassed']for x in(validation,contact,browser,compatibility));assert len(browser['entryChecks'])==52 and len(browser['renders'])==64
    assert re.search(r'pass 50\b',regression)and re.search(r'fail 0\b',regression)
    rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets'];target=[x for x in rows if x.get('entryDesign')];assert len(target)==51
    for i in range(7):image_sheet(target[i*8:(i+1)*8],f'door-game-overview-{i+1:02d}.jpg',f'실제 게임 입구 렌더 · {i+1}/7','entry-game-render.png')
    for phase in(2,3,4):
        subset=[x for x in rows if x['phase']==phase]
        for i in range(math.ceil(len(subset)/8)):image_sheet(subset[i*8:(i+1)*8],f'phase{phase}-game-overview-{i+1:02d}.jpg',f'실제 게임 렌더 · {phase}차 · 개별 출입구 적용','game-render.png')
    review=OUT/'door-review.html';s=review.read_text(encoding='utf-8')
    s=re.sub(r'<article data-search="([A-Z]{3}-\d\d) ',r'<article id="\1" data-search="\1 ',s)
    for row in target:
        cid=row['candidateId'];needle=f'<a href="{cid}/entry-closeup.png">입구 확대</a>'
        if f'href="{cid}/entry-game-render.png"'not in s:s=s.replace(needle,needle+f' · <a href="{cid}/entry-game-render.png">실제 게임 입구</a>')
    review.write_text(s,encoding='utf-8')
    summary={'allPassed':True,'models':64,'redesignedIndividualDoors':51,'retainedLouvreVestibule':1,'openLandmarksPreserved':12,'contacts':contact['contacts'],'unblockedDoorFaceSamples':contact['unblockedDoorFaceSamples'],'preservedNonEntryBodyTriangles':contact['unchangedBodyTriangles'],'contactErrorMax':contact['maxExportedContactError'],'placementCases':512,'UIEntryReturnExitChecks':52,'actualGLBRenders':64,'actualDoorRenders':51,'regressionsPassed':50,'unrelatedGLBsPreserved':validation['priorModelsPreserved'],'protectedLandmarkGLBsPreserved':13,'catalogueIDsPreserved':6031,'catalogueCount':6031,'selectableAssets':6049,'totalTriangles':validation['totalTriangles'],'totalBytes':validation['totalBytes'],'pavilionStairs':browser['priorPavilionStairs'],'productionDeployment':False,'userVisualReview':'pending'}
    summary['priorSyntheticMapReconnectChecks']=4
    summary['priorMapLimitation']='Previously saved landmark-entry paths require explicit reconnection; personal saved data was not read or modified.'
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    table='|후보|건물|개별 설계|\n|---|---|---|\n'
    for row in target:table+=f"|{row['candidateId']}|{row['koreanName']}|{row['entryDesign']['description']}|\n"
    note=f'''## 랜드마크 개별 출입구 보강 · 2026-10-28

사용자 요청에 따라 전체64개를 점검하고 공통 임시문51개를 개별 출입구로 교체했습니다. 루브르는 이미 피라미드에 연결된 유리 전실이 있어 보존했습니다. 별도 실내가 없는12개도 보존했으며, 경회루의 계단·마루·지붕 걷기와 숭례문의 열린 문을 유지했습니다.

[52개 출입구 전후 비교·확대](door-review.html) · [전체64개3D](gallery.html) · [개별 설계표 CSV](entry-designs.csv)

문을 바닥판이나 전체 바운딩박스의 앞쪽에 맞추던 배치를 없앴습니다. 실제 본체 면에 닿는 문틀·전실을 만들고 출입 지점도 함께 옮겼습니다. 고층 유리문·아르데코 금속 입구·벽돌 아치·목재문·석조 첨두 아치·리브·곡선 캐노피·원반 캐노피 등으로 건물의 재료와 윤곽을 이어갔습니다. 역사건축의 문은 게임용 양식 해석이며 실측 원형 복원이 아닙니다.

리든홀은 새 로비 상부를 본체 아래층에 연결했고, 리에주역은 지붕까지 이어지는 유리 전실과 흰 리브를 만들었습니다. 카타르 박물관은 원반이 문 앞을 가리지 않게 전실을 본체에서 앞으로 이어냈습니다. 노이슈반슈타인은 오른쪽 본관에 문을 붙이고, 기존 뜰의 연결되지 않은 빈 아치 장식만 제거했습니다. 몽생미셸 문은 부벽보다 앞에 두어 가림을 없앴습니다.

보강 전 실제 GLB와 대조해 출입구를 제외한 본체 {contact['unchangedBodyTriangles']:,}개 삼각형의 좌표가 일치함을 확인했습니다. 새 문틀 안에 기존 본체 면의 접촉점 {contact['contacts']}곳이 들어가며, 내보낸 실제 파일과의 최대 오차는 {contact['maxExportedContactError']:.8f}게임단위입니다. 문 면의7×7 표본, 총{contact['unblockedDoorFaceSamples']:,}곳에서 본체가 문을 가리지 않았습니다. 모형 높이도 유지했습니다.

전체64개 실제 게임파서·512가지 회전/배율 배치·52개 출입 연결과 저장 복원, 브라우저64개3D 보기/렌더·51개 입구 확대 렌더·52개 입장/귀환/퇴장, 경회루 계단 상승/하강/지붕 복귀가 통과했습니다. 기존 출입·수업·화면·도로 검사50개도 통과했습니다. 다른GLB6,006개와 보존대상 랜드마크13개, 기존 생성ID6,031개를 보존했습니다.

기존 파일 경로와ID에 반영했으며 갤러리·3방향 이미지·전후비교·입구확대·설계표·원본축척판·실제 게임렌더와8/31/23/10개 체험본을 갱신했습니다. 전체 선택 수는6,049개로 같습니다. 실내는 기존 공통 단층 공간이고, 새 상층·외관계단 보행은 추가하지 않았습니다. 운영 배포나 실제 학급 데이터 변경은 없습니다.

이전에 저장한 랜드마크 맵의 통로 좌표는 옛 문 위치를 가리킬 수 있습니다. 이번8/31/23/10개 체험맵은 모두 재연결했습니다. 이전 합성맵4개도 재연결 후 유효함을 확인했습니다. 별도 내보낸 맵은 source/reconnect_landmark_entries.cjs에 입력 파일과 새로운 출력 파일을 지정해 최신 출입 위치로 재연결할 수 있습니다. 원본 파일은 덮어쓰지 않습니다. 개인 저장 자료는 열거나 바꾸지 않았습니다.

재생성 순서: source/refine_doors.py → source/publish_doors.py → 기존 tools/build_asset_catalog.py → source/validate_doors.cjs 및 source/audit_door_contacts.py → source/rebuild_door_previews.py. 최종 화면 검증은 source/browser_doors.cjs, 기록 정리는 source/finish_doors.py입니다. 과거1~4차 생성/게시 도구는 출입구 보강 이전 형식을 만들 수 있으므로 최신 결과에는 이 순서를 사용합니다. 자체 House/메시/GLB/파서/갤러리 체계를 재사용했으며 새 의존성은 없습니다.

{table}
'''
    readme=OUT/'README.md';text=readme.read_text(encoding='utf-8');first,rest=text.split('\n',1)
    if '현재 출입구51개를'not in text:text=first+'\n\n현재 출입구51개를 개별 디자인으로 교체·부착했습니다. 루브르의 연결된 유리 전실까지 총52개 출입구를 점검했습니다. [전후비교·확대](door-review.html) · [전체64개3D](gallery.html). 아래1~4차 수량과 이미지는 당시 제작 기록입니다.\n'+rest
    if '## 랜드마크 개별 출입구 보강'not in text:text+='\n\n'+note
    readme.write_text(text,encoding='utf-8')
    report=PROJECT/'.mece/cells/EW-LANDMARK-DOORS-20261028/REPORT.md';report.write_text('# 랜드마크 개별 출입구 보강 완료\n\n'+note+'\n\n증거는 전용RUN의 baseline.json, before-landmarks64.zip, catalog-before.json, entry-designs.json, validation.json, contact-validation.json, browser-validation.json, regression.txt, summary.json입니다. 합성 자료·임시 저장소·로컬 서버만 사용했습니다. 사용자 최종 시각 검토는 대기 상태입니다.\n',encoding='utf-8')
    research=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26';progress=research/'implementation-progress.json';data=json.loads(progress.read_text(encoding='utf-8'));data['entryRefinement']={'date':'2026-10-28','redesigned':51,'retainedAttachedVestibule':1,'review':'../../landmarks-64/door-review.html','status':'implemented; user visual review pending'};progress.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    notice=f'\n\n## 랜드마크 개별 출입구 보강 · 2026-10-28\n\nEW-LANDMARK-DOORS-20261028: 공통문51개를 본체에 부착한 개별 디자인으로 교체. 루브르 전실1/열린12개 보존. 본체352488삼각형 원본일치(구 단독출입 아치 제외), 접촉점{contact["contacts"]}/문면2499표본 통과. 전체64파서·512배치·52UI출입·64렌더/51입구렌더·경회루보행·기존50검사 통과. 다른6006GLB+보존13/기존6031ID 보존. 선택6049 유지. 갤러리/설계표/확대/전후비교/체험본 갱신. 공통단층실내, 실측복원·상층보행·운영배포 없음. 셀REPORT와RUNsummary 참고.\n'
    for dest in[PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        with dest.open('a',encoding='utf-8')as f:f.write(notice)
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
