"""Create isolated release artifacts from explicit files, without installing or deploying."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile
from integration_patch import RUNTIME

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.4.0'
EXTRA = ['README.md','Open game.cmd','Start classroom.cmd',
         'integration/MAP_ROADMAP.md','integration/ASSET_LIBRARY_REPORT.md','integration/BULK_BUILDING_ENTRY_REPORT.md','integration/module-manifest.json','integration/registry.js','integration/thinkgrow-registration.patch',
         'integration/thinkgrow-local-gateway.patch','integration/RELEASE_CHECKLIST.md','integration/TERRAIN_CATALOG.md','integration/STAGE0_CONTRACT.md','integration/STAGE4_REPORT.md','integration/STAGE5_REPORT.md','integration/STAGE6_REPORT.md','integration/STAGE7_REPORT.md',
         'tests/README.md','tests/map.test.cjs','tests/core.test.cjs','tests/classroom.test.cjs','tests/frontend.test.cjs',
        'tests/helpers.cjs','tests/http.test.cjs','tests/load.test.cjs','tests/gateway.test.cjs','tests/terrain.test.cjs','tests/roads_and_assets.test.cjs','tests/process_lessons.test.cjs','tests/stage0_contract.test.cjs','tests/stage4.test.cjs','tests/stage5.test.cjs','tests/stage6.test.cjs','tests/stage7.test.cjs','tests/local_gateway.test.py',
         'tools/package.py','tools/integration_patch.py','tools/local_integration_patch.py','tools/check_release.py','tools/create_library_model.py','tools/build_asset_catalog.py','tools/create_pilot_interiors.py','tools/package_entry_preview.py','tests/building_entry.test.cjs','tests/bulk_building_entry.test.cjs','tests/bulk_building_entry_browser.cjs','integration/BUILDING_ENTRY_REPORT.md']


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    html = html.replace('<link rel="stylesheet" href="./styles.css">', '<style>\n'+(ROOT/'styles.css').read_text(encoding='utf-8')+'\n</style>')
    for filename in ['vendor/three.min.js','src/core.js','src/app.js']:
        source = re.sub(r'</script',r'<\/script',(ROOT/filename).read_text(encoding='utf-8'),flags=re.IGNORECASE)
        html = html.replace(f'<script src="./{filename}"></script>', '<script>\n'+source+'\n</script>')
    html = html.replace('</head>', '<!--\n'+(ROOT/'vendor/THREE_LICENSE.txt').read_text(encoding='utf-8')+'\n-->\n</head>')
    standalone = output/f'EduWorld_3D_Standalone_{VERSION}.html'
    standalone.write_text(html,encoding='utf-8')
    map_html=(ROOT/'map-lab.html').read_text(encoding='utf-8')
    map_html=map_html.replace('<link rel="stylesheet" href="classroom.css">','<style>\n'+(ROOT/'classroom.css').read_text(encoding='utf-8')+'\n</style>')
    catalog_script="""const A=require('./src/assets.js'),S=require('./src/spaces.js');const rows=A.list().filter(x=>x.id.startsWith('glb:')&&x.glb).map(x=>({id:x.id,name:x.name,englishName:x.englishName,sourceAssetId:x.sourceAssetId,interiorType:x.interiorType,libraryGroup:x.libraryGroup,subcategory:x.subcategory,category:x.category,legacyType:x.legacyType,dimensions:x.dimensions,collision:x.collision,anchor:x.anchor,rotationAxis:x.rotationAxis,entrance:x.entrance,materials:x.materials,package:x.package,license:x.license,preview:x.preview,glb:x.glb,modelScale:x.modelScale||1}));process.stdout.write(JSON.stringify({schemaVersion:1,assetCount:rows.length,assets:rows,interiorFiles:Object.values(S.PROFILES).map(p=>p.glb)}))"""
    embedded_catalog=json.loads(subprocess.check_output(['node','-e',catalog_script],cwd=ROOT,text=True,encoding='utf-8'))
    glb_files=sorted({row['glb']['url'] for row in embedded_catalog['assets']}|set(embedded_catalog['interiorFiles']))
    embedded_glb={name:base64.b64encode((ROOT/name).read_bytes()).decode('ascii') for name in glb_files}
    embedded_script='<script>window.EduWorldEmbeddedCatalog='+json.dumps(embedded_catalog,separators=(',',':'))+';window.EduWorldEmbeddedGLB='+json.dumps(embedded_glb,separators=(',',':'))+';</script>'
    map_html=map_html.replace('<script src="vendor/three.min.js"></script>',embedded_script+'<script src="vendor/three.min.js"></script>')
    for name in ['vendor/three.min.js','src/core.js','src/terrain.js','src/process.js','src/map.js','src/assets.js','src/spaces.js','src/lessons.js','src/glb-loader.js','src/interior-view.js','src/view.js','src/entry-controls.js','src/entry-editor.js','src/map-editor.js','src/api.js','src/map-lab.js']:
        source=re.sub(r'</script',r'<\/script',(ROOT/name).read_text(encoding='utf-8'),flags=re.IGNORECASE)
        map_html=map_html.replace(f'<script src="{name}"></script>','<script>\n'+source+'\n</script>')
    map_html=map_html.replace('<a class="button" href="teacher.html">교사 작업실</a>','<span class="tag">독립 지형 실험실</span>').replace('href="./"','href="#"')
    map_html=map_html.replace('모델 종류와 이름으로 게임 에셋 라이브러리를 찾아 지도에 배치할 수 있습니다.','오프라인 미리보기에는 대표 등록 모델 '+str(len(embedded_catalog['assets']))+'종과 공통 실내가 내장되어 있습니다. 전체 라이브러리는 게임 서버에서 검색할 수 있습니다.')
    map_html=map_html.replace('</head>','<!--\n'+(ROOT/'vendor/THREE_LICENSE.txt').read_text(encoding='utf-8')+'\n-->\n</head>')
    map_standalone=output/f'EduWorld_3D_Map_Lab_{VERSION}.html';map_standalone.write_text(map_html,encoding='utf-8')
    archive = output/f'EduWorld_3D_Classroom_{VERSION}.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as bundle:
        for name in sorted(set(RUNTIME+EXTRA)):
            bundle.write(ROOT/name,'eduworld-3d/'+name)
    module = output/f'EduWorld_3D_Module_UNSIGNED_{VERSION}.zip'
    with zipfile.ZipFile(module,'w',zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(ROOT/'integration/module-manifest.json','manifest.json')
        for name in RUNTIME:
            destination = name[:-4]+'.js' if name.endswith('.cjs') else name
            raw = (ROOT/name).read_bytes()
            if name.endswith('.cjs'):
                raw = raw.decode('utf-8').replace('.cjs','.js').encode('utf-8')
            bundle.writestr(destination,raw)
        bundle.writestr('README.md','# EduWorld 0.4.0 미서명 설치 준비본\n\n신뢰된 프로젝트 서명 전에는 기존 설치기가 차단해야 정상입니다. 기존 앱에 함께 준비한 로컬 게이트웨이 패치를 검토·반영한 뒤 설치합니다. 설치·배포 승인은 별도입니다.\n')
    guide = output/f'EduWorld_3D_Quick_Start_{VERSION}.md'
    guide.write_text((ROOT/'README.md').read_text(encoding='utf-8'),encoding='utf-8')
    results = [map_standalone,standalone,archive,module,guide]
    for name in ['thinkgrow-registration.patch','thinkgrow-local-gateway.patch','RELEASE_CHECKLIST.md','MAP_ROADMAP.md','STAGE0_CONTRACT.md','STAGE4_REPORT.md','STAGE5_REPORT.md','STAGE6_REPORT.md','STAGE7_REPORT.md','STAGE8_REPORT.md']:
        file=output/f'EduWorld_3D_{Path(name).stem}_{VERSION}{Path(name).suffix}'
        file.write_bytes((ROOT/'integration'/name).read_bytes());results.append(file)
    manifest=output/f'EduWorld_3D_Package_Hashes_{VERSION}.json'
    manifest.write_text(json.dumps({'version':VERSION,'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in results]},ensure_ascii=False,indent=2),encoding='utf-8')
    return results+[manifest]


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    for result in build(parser.parse_args().output.resolve()): print(result)
