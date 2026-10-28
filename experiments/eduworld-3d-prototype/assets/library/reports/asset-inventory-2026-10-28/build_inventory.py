"""Refresh the existing searchable inventory from the actual runtime registry."""
from pathlib import Path
import json,subprocess,csv,collections,html,re
OUT=Path(__file__).resolve().parent
GAME=OUT.parents[3]

def main():
    assets=json.loads(subprocess.check_output(['node','-e',"process.stdout.write(JSON.stringify(require('./src/assets.js').list()))"],cwd=GAME,text=True,encoding='utf-8'))
    groups={'building':'건물','nature':'자연물','prop':'기타 소품','terrain':'지형 요소'};rows=[]
    for a in assets:
        d=a.get('dimensions')or{};p=a.get('package')or{};g=a.get('glb')or{};group=a.get('libraryGroup')or a.get('category')or a.get('type')or'기타'
        rows.append({'id':a.get('id',''),'name':a.get('name',''),'englishName':a.get('englishName',''),'group':groups.get(group,group),'subcategory':a.get('subcategory',''),'category':a.get('category',''),'width':d.get('width',''),'depth':d.get('depth',''),'height':d.get('height',''),'interiorType':a.get('interiorType',''),'path':g.get('url')or p.get('path',''),'format':p.get('format','GLB'if g else'게임 내장')})
    counts=collections.Counter(x['group']for x in rows);glbs=sum(bool(a.get('glb'))for a in assets);catalog=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'))
    with(OUT/'all-assets.csv').open('w',encoding='utf-8-sig',newline='')as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    summary={'date':'2026-10-28','selectableAssets':len(rows),'glbAssets':glbs,'builtInNonGlb':len(rows)-glbs,'groups':dict(sorted(counts.items())),'sourceGlbs':catalog['sourceGlbCount'],'generatedCatalogueRows':catalog['assetCount'],'note':'Counts are selection entries, not placed scene instances. Source GLBs include private interiors and other source files not exposed as separate selections. Legacy English family labels are merged into corresponding Korean families.'}
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    page=(OUT/'index.html').read_text(encoding='utf-8');start=page.index('const rows=');end=page.index(';const q=',start)
    page=page[:start]+'const rows='+json.dumps(rows,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+page[end:]
    start=page.index('<div id="summary">');end=page.index('<p class="small">',start)
    page=page[:start]+'<div id="summary">'+''.join(f'<div><b>{html.escape(k)}</b><br>{v:,}개</div>'for k,v in sorted(counts.items()))+'</div>'+page[end:]
    options='<select id="group"><option value="">전체 분야</option>'+''.join(f'<option>{html.escape(k)}</option>'for k in sorted(counts))+'</select>'
    page=re.sub(r'<select id="group">.*?</select>',lambda _:options,page,count=1)
    page=re.sub(r'총 [\d,]+개 선택 항목, GLB [\d,]+개',f'총 {len(rows):,}개 선택 항목, GLB {glbs:,}개',page,count=1)
    (OUT/'index.html').write_text(page,encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
