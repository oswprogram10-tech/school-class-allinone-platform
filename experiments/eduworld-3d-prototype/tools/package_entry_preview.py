"""Create offline entry previews from the production profiles and catalogue."""
from pathlib import Path
import argparse,base64,json,re,subprocess
ROOT=Path(__file__).resolve().parents[1]
CATALOG_SCRIPT=r"""
const S=require('./src/spaces.js'),A=require('./src/assets.js'),L=require('./src/lessons.js'),M=require('./src/map.js');
let lesson;
if(process.argv[1]==='templates'){
 lesson=L.defaultLesson();lesson.title='공통 실내 12종 체험 지도';lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.assets=[];lesson.features=[];
 const spots=[];for(let z=-90;z<=90;z+=12)for(let x=-90;x<=90;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
 for(const p of Object.values(S.PROFILES).filter(p=>p.templateType)){
  const spec=A.list().find(x=>x.glb&&S.profileForAsset(x)?.id===p.id);if(!spec)throw Error('TEMPLATE_EXAMPLE_MISSING:'+p.id);
  let placed=false;for(const point of spots){const asset={id:'example-'+p.templateType,assetId:spec.id,type:'building',...point,rotation:0,scale:.6};
   try{const next=L.validate({...lesson,assets:[...lesson.assets,asset]});next.interiorsVersion=1;next.interiors=S.connect(next,L.worldFor(next),asset.id,p.id);lesson=L.validate(next);placed=true;break;}catch(e){if(!/ASSET|INTERIOR/.test(e.message))throw e;}}
  if(!placed)throw Error('TEMPLATE_EXAMPLE_PLACEMENT:'+p.id);
 }
}else lesson=S.pilot(L.defaultLesson(),L.validate);
const files=[...new Set([...lesson.interiors.bindings.flatMap(b=>[S.PROFILES[b.profileId].glb,A.get(lesson.assets.find(a=>a.id===b.instanceId).assetId).glb.url]),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
const assets=A.list().filter(x=>x.glb&&files.includes(x.glb.url));
process.stdout.write(JSON.stringify({files,assets,lesson}));
"""
def build(output,templates=False):
    output.mkdir(parents=True,exist_ok=True)
    result=json.loads(subprocess.check_output(['node','-e',CATALOG_SCRIPT,'templates' if templates else 'pilot'],cwd=ROOT))
    files=result['files'];embedded={name:base64.b64encode((ROOT/name).read_bytes()).decode() for name in files}
    page=(ROOT/'map-lab.html').read_text(encoding='utf-8')
    page=page.replace('<link rel="stylesheet" href="classroom.css">','<style>'+(ROOT/'classroom.css').read_text(encoding='utf-8')+'</style>')
    catalog={'schemaVersion':1,'assetCount':len(result['assets']),'assets':result['assets']}
    script='window.EduEntryLesson='+json.dumps(result['lesson'],separators=(',',':'))+';window.EduWorldEmbeddedCatalog='+json.dumps(catalog,separators=(',',':'))+';window.EduWorldEmbeddedGLB='+json.dumps(embedded,separators=(',',':'))+';'
    page=page.replace('<script src="vendor/three.min.js"></script>','<script>'+script.replace('</script',r'<\/script')+'</script><script src="vendor/three.min.js"></script>')
    def inline(match):
        source=(ROOT/match.group(1)).read_text(encoding='utf-8');source=re.sub(r'</script',r'<\/script',source,flags=re.I)
        return '<script>'+source+'</script>'
    page=re.sub(r'<script src="([^"]+)"></script>',inline,page)
    count=12 if templates else 3
    page=page.replace('<a class="button" href="teacher.html">교사 작업실</a>','<span class="tag">실내 출입 '+str(count)+'종 체험</span>').replace('href="./"','href="#"')
    page=page.replace('모델 종류와 이름으로 게임 에셋 라이브러리를 찾아 지도에 배치할 수 있습니다.','건물 출입에서 건물을 고르고 선택 입구에서 체험을 눌러 보세요. 이 미리보기에는 '+str(count)+'종의 건물과 실내가 내장되어 있습니다.')
    suffix='Templates' if templates else 'Pilot';target=output/('EduWorld_Building_Entry_'+suffix+'.html');target.write_text(page,encoding='utf-8')
    manifest='entry-templates-manifest.json' if templates else 'entry-preview-manifest.json'
    (output/manifest).write_text(json.dumps({'purpose':'local review only','models':files,'lesson':result['lesson'],'productionDeployed':False},ensure_ascii=False,indent=2),encoding='utf-8')
    print(target)
    return target
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--templates',action='store_true');args=parser.parse_args();build(args.output.resolve(),args.templates)
