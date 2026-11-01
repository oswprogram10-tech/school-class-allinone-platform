"""Refresh the older 192-asset index's 24 affected rows and comparison images."""
import csv,json,re
from pathlib import Path
from PIL import Image
import build_refinement as b
from publish_refinement import sheets,write

def main():
    lib=b.LIB;p=lib/'world-expansion-manifest.json';d=json.loads(p.read_text(encoding='utf-8'))
    changed={r['assetId']:r for g in ('characters','animals') for r in json.loads((lib/g/'manifest.json').read_text(encoding='utf-8'))['assets']}
    rows=[]
    for old in d['assets']:
        rows.append({**old,**changed[old['assetId']]} if old['assetId'] in changed else old)
    assert sum(r.get('refinementRevision')==b.REV for r in rows)==24
    d.update({'assets':rows,'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows),'peopleAnimalRefinementRevision':b.REV});write(p,d)
    pagepath=lib/'world-expansion-gallery.html';page=pagepath.read_text(encoding='utf-8')
    start=re.search(r'const rows\s*=\s*',page).end()
    _,end=json.JSONDecoder().raw_decode(page[start:])
    page=page[:start]+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+page[start+end:]
    if 'people-animal-refinement-r2' not in page:page=page.replace('</header>','<p id="people-animal-refinement-r2"><a href="characters/realism-refinement/gallery.html">인물·동물 전체 448개 · 2026-10-27 보강 전후·측면 검토</a></p></header>',1)
    pagepath.write_text(page,encoding='utf-8')
    csvpath=lib/'world-expansion-catalog.csv'
    with csvpath.open(encoding='utf-8-sig',newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;oldrows=list(reader)
    for r in oldrows:
        if r.get('assetId') in changed:
            current=changed[r['assetId']];values={**current,**current['dimensionsGameUnits']}
            for k in fields:
                if k in values and not isinstance(values[k],(dict,list)):r[k]=values[k]
    with csvpath.open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fields);w.writeheader();w.writerows(oldrows)
    current=[r for r in rows if r['assetId'] in changed]
    temp=b.OUT/'legacy-index-sheets';temp.mkdir(exist_ok=True)
    names=sheets(temp,current,lib,'기존 인물·동물 보강 24개')
    images=[Image.open(temp/n) for n in names];canvas=Image.new('RGB',(1600,sum(im.height for im in images)),'#f2efe7');yy=0
    for im in images:canvas.paste(im,(0,yy));yy+=im.height;im.close()
    canvas.save(lib/'world-expansion-overview-25-32.jpg',quality=92)
    master=Image.new('RGB',(1920,1000),'#f2efe7')
    for i,n in enumerate(d['overviews']):
        with Image.open(lib/n) as im:im.thumbnail((480,500));master.paste(im,(i%4*480+(480-im.width)//2,i//4*500))
    master.save(lib/'world-expansion-overview-all.jpg',quality=93)
    print('Older index and 24 affected records refreshed.')
if __name__=='__main__':main()
