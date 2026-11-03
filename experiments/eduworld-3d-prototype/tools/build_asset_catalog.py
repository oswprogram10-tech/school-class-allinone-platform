"""Index the existing GLB library for the game's searchable asset picker."""
from collections import defaultdict
import argparse,hashlib,json,re,struct,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FAMILY_LABELS={
 'animals':'동물','buildings':'건물','characters':'인물','educational-props':'교육용 소품',
 'interior-props':'실내 가구·소품','mission-props':'임무 소품','nature-props':'자연물',
 'path-modules':'길 모듈','seasonal-reward-props':'계절 보상 소품',
 'street-furniture':'거리 시설물','terrain-features':'지형 요소','theme-props':'테마 소품',
 'vehicles':'이동 수단','terrain':'지형 요소'
}

def positive_dims(value):
    if not isinstance(value,dict):return None
    dims={key:value.get(key) for key in ('width','depth','height')}
    return dims if all(isinstance(v,(int,float)) and 0.000001<=v<=500 for v in dims.values()) else None

def glb_document(path):
    with path.open('rb') as f:
        header=f.read(12)
        if len(header)!=12:raise ValueError('GLB header is truncated')
        magic,version,length=struct.unpack('<III',header)
        if magic!=0x46546C67 or version!=2 or length!=path.stat().st_size:raise ValueError('GLB v2 header invalid')
        size,kind=struct.unpack('<II',f.read(8))
        if kind!=0x4e4f534a or size>16*1024*1024:raise ValueError('GLB JSON chunk invalid')
        data=json.loads(f.read(size).decode('utf-8').rstrip(' \x00'))
        if data.get('asset',{}).get('version')!='2.0':raise ValueError('GLB asset version invalid')
        extras=data.get('asset',{}).get('extras') or {}
        return extras

def old_models():
    code="const A=require('./src/assets.js');process.stdout.write(JSON.stringify(A.list().filter(x=>x.glb&&!x.id.startsWith('model:')).map(x=>({id:x.id,url:x.glb.url}))))"
    rows=json.loads(subprocess.check_output(['node','-e',code],cwd=ROOT,text=True,encoding='utf-8'))
    paths=set();registered=set()
    for row in rows:
        relative=row['url'].replace('\\','/')
        paths.add(relative)
        file=ROOT/relative
        if file.is_file():
            sidecar=file.with_name(file.stem+'.asset.json');meta={}
            if sidecar.is_file():
                try:meta=json.loads(sidecar.read_text(encoding='utf-8-sig'))
                except (UnicodeError,json.JSONDecodeError):pass
            extra=glb_document(file)
            asset_id=meta.get('assetId') or extra.get('assetId')
            scale=meta.get('recommendedDisplayScale') or extra.get('recommendedDisplayScale') or 1
            registered.add((hashlib.sha256(file.read_bytes()).hexdigest(),asset_id,scale))
    return paths,registered

def prior_catalog_ids(path):
    if not path.is_file():return {}
    try:value=json.loads(path.read_text(encoding='utf-8-sig'))
    except (UnicodeError,json.JSONDecodeError):return {}
    fields=value.get('fields') or [];result={}
    for row in value.get('assets',[]):
        item=dict(zip(fields,row)) if isinstance(row,list) else row
        if isinstance(item,dict) and isinstance(item.get('path'),str) and isinstance(item.get('id'),str):result[item['path']]=item['id']
    return result

def build(destination):
    asset_root=ROOT/'assets';known_paths,registered_models=old_models();source_records=[];seen_models=set();skipped_internal=0;skipped_existing=0;skipped_duplicate=0
    prior_ids=prior_catalog_ids(asset_root/'asset-catalog.json');reserved_ids=set(prior_ids.values());assigned_ids=set()
    for file in sorted(asset_root.rglob('*.glb')):
        relative=file.relative_to(ROOT).as_posix()
        if file.is_symlink() or not file.is_file():raise ValueError('GLB must be a regular in-library file: '+relative)
        if relative.startswith('assets/interiors/'):
            skipped_internal+=1;continue
        if relative in known_paths:
            skipped_existing+=1;continue
        sidecar=file.with_name(file.stem+'.asset.json');meta={}
        if sidecar.is_file():
            try:meta=json.loads(sidecar.read_text(encoding='utf-8-sig'))
            except (UnicodeError,json.JSONDecodeError):pass
        extras=glb_document(file);asset_id=meta.get('assetId') or extras.get('assetId')
        if not isinstance(asset_id,str) or not asset_id.strip():asset_id='ew3d-'+hashlib.sha1(relative.encode()).hexdigest()[:16]
        model_scale=meta.get('recommendedDisplayScale') or extras.get('recommendedDisplayScale') or 1
        if not isinstance(model_scale,(int,float)) or not 0.05<=model_scale<=80:model_scale=1
        digest=hashlib.sha256(file.read_bytes()).hexdigest();key=(digest,asset_id,model_scale)
        if key in registered_models:
            skipped_existing+=1;continue
        if key in seen_models:
            skipped_duplicate+=1;continue
        seen_models.add(key);source_records.append((file,relative,meta,extras,asset_id,model_scale,digest))
    candidates=[]
    id_counts=__import__('collections').Counter(row[4] for row in source_records)
    known_asset_ids={row[1] for row in registered_models}
    for file,relative,meta,extra,asset_id,model_scale,digest in source_records:
        dims=positive_dims(meta.get('dimensionsGameUnits')) or positive_dims(meta.get('dimensionsGameUnitsXYZ')) or positive_dims(extra.get('nominalDimensionsGameUnits')) or positive_dims(extra.get('nominalDimensionsGameUnitsXYZ'))
        if not dims:
            bounds=extra.get('boundingBoxGameUnits',{});lo=bounds.get('min');hi=bounds.get('max')
            if isinstance(lo,list) and isinstance(hi,list) and len(lo)==3 and len(hi)==3:dims={'width':hi[0]-lo[0],'depth':hi[2]-lo[2],'height':hi[1]-lo[1]}
        if not positive_dims(dims):
            raise ValueError('GLB has no usable game-unit bounds: '+relative)
        dims={key:round(value*model_scale,6) for key,value in dims.items()}
        parts=relative.split('/')
        if relative.startswith('assets/library/') and len(parts)>3:first=parts[2]
        elif relative.startswith('assets/library/'):
            first=next((folder for prefix,folder in [('ew3d-bld-','buildings'),('ew3d-nature-','nature-props'),('ew3d-ter-','terrain-features'),('ew3d-a','animals'),('ew3d-c','characters'),('ew3d-v','vehicles'),('ew3d-interior-','interior-props'),('ew3d-prop-','educational-props')] if asset_id.startswith(prefix)),'prop')
        else:first=parts[1]
        family=FAMILY_LABELS.get(first,'기타 모델')
        name=meta.get('variantName') or meta.get('koreanName') or extra.get('koreanName') or meta.get('name') or asset_id
        if meta.get('koreanName') and meta.get('variantName') and meta['variantName'] not in meta['koreanName']:name=meta['koreanName']+' · '+meta['variantName']
        category=('building' if first=='buildings' else 'nature' if first=='nature-props' else 'terrain' if first in ('terrain','terrain-features') else 'prop')
        entrance=None
        if category=='building':
            raw_entry=meta.get('entrance') or extra.get('entrance')
            authored=isinstance(raw_entry,dict) and all(isinstance(raw_entry.get(k),(int,float)) for k in ('x','z'))
            entrance={'x':round(raw_entry['x']*model_scale,6) if authored else 0,'z':round(raw_entry['z']*model_scale,6) if authored else dims['depth']/2,
              'normalX':0,'normalZ':1,'source':'metadata' if authored else 'inferred-front'}
            if authored:
                facing=raw_entry.get('side') or raw_entry.get('facing') or '+Z'
                entrance['normalX'],entrance['normalZ']={'+X':(1,0),'-X':(-1,0),'+Z':(0,1),'-Z':(0,-1),'east':(1,0),'west':(-1,0),'south':(0,1),'north':(0,-1)}.get(facing,(0,1))
        recommendation=str(meta.get('collisionRecommendation') or extra.get('collisionRecommendation') or '')
        disabled=bool(re.search(r'non.?blocking|collision disabled|decorative plant',recommendation,re.I))
        collider_width=dims['width'];collider_depth=dims['depth']
        if re.search(r'suggested trunk cylinder',recommendation,re.I):
            collider_width=min(collider_width,max(.25,min(.9,dims['width']*.2)))
            collider_depth=min(collider_depth,max(.25,min(.9,dims['depth']*.2)))
        ident=prior_ids.get(relative)
        if not ident:
            ident='model:'+re.sub(r'[^a-z0-9_-]+','-',asset_id.lower()).strip('-')
            if not re.fullmatch(r'[a-z][a-z0-9:_-]{1,63}',ident):ident='model:'+hashlib.sha1((asset_id+'|'+relative).encode()).hexdigest()[:32]
            if ident in reserved_ids or ident in assigned_ids:ident=ident[:54]+'-'+digest[:8]
        if asset_id in known_asset_ids:
            name=str(name)+' · 대체 버전'
        elif id_counts[asset_id]>1 and ident.endswith('-'+digest[:8]):
            name=str(name)+' · 변형 '+digest[:4]
        if not re.fullmatch(r'[a-z][a-z0-9:_-]{1,63}',ident):ident='model:'+hashlib.sha1((asset_id+'|'+relative).encode()).hexdigest()[:32]
        license_value=meta.get('license') or extra.get('license') or 'internal project asset; not assigned for public redistribution'
        if isinstance(license_value,dict):license_name=license_value.get('license') or 'internal project use';author=license_value.get('author') or 'EduWorld Project'
        else:license_name=str(license_value);author=str(extra.get('author') or 'EduWorld Project')
        catalog_category=meta.get('group') or extra.get('category') or family
        legacy='building' if category=='building' else 'prop'
        spec={'id':ident,'assetId':asset_id,'name':str(name)[:100],'englishName':str(extra.get('englishName') or meta.get('englishName') or asset_id)[:100],
          'libraryGroup':family,'subcategory':str(catalog_category)[:80],'category':category,'legacyType':legacy,
          'dimensions':dims,'anchor':{'x':0,'y':0,'z':0},'rotationAxis':'y',
          'collision':{'type':'box','width':round(collider_width,6),'depth':round(collider_depth,6),'height':dims['height'],'blocking':not disabled},
          'entrance':entrance,'interiorType':meta.get('interiorType') or extra.get('interiorType'),'walkSurface':meta.get('walkSurface') or extra.get('walkSurface'),'materials':{'source':'glb-pbr-vertex-color','license':license_name,'textures':[]},
          'package':{'path':relative,'format':'glb','unitSystem':'EduWorld game units','metersPerGameUnit':None},
          'license':{'author':author,'license':license_name,'notes':'기존 GLB 및 동봉 메타데이터 기준'},
          'preview':{'color':'#84927d','icon':category},'glb':{'url':relative,'unitSystem':'EduWorld game units','metersPerGameUnit':None},
          'collisionRecommendation':recommendation,'modelScale':model_scale}
        candidates.append(spec);assigned_ids.add(ident)
    # Keep all distinct files addressable, even if source metadata reused an assetId.
    seen={}
    for spec in candidates:
        if spec['id'] in seen:
            stem=Path(spec['package']['path']).stem.lower();tail=re.sub(r'[^a-z0-9_-]+','-',stem)[:24]
            spec['id']+='-'+tail
        if spec['id'] in seen:raise ValueError('Catalog ID collision: '+spec['id'])
        seen[spec['id']]=True
    candidates.sort(key=lambda x:(x['libraryGroup'],x['name'].casefold(),x['id']))
    fields=['id','assetId','name','englishName','libraryGroup','subcategory','category','legacyType','width','depth','height','collisionWidth','collisionDepth','blocking','modelScale','path','author','license','collisionRecommendation','entranceX','entranceZ','entranceNormalX','entranceNormalZ','entranceSource','interiorType','walkSurface']
    rows=[[s['id'],s['assetId'],s['name'],s['englishName'],s['libraryGroup'],s['subcategory'],s['category'],s['legacyType'],
      s['dimensions']['width'],s['dimensions']['depth'],s['dimensions']['height'],s['collision']['width'],s['collision']['depth'],s['collision']['blocking'],s['modelScale'],s['package']['path'],s['license']['author'],s['license']['license'],s['collisionRecommendation'],
      (s['entrance'] or {}).get('x'),(s['entrance'] or {}).get('z'),(s['entrance'] or {}).get('normalX'),(s['entrance'] or {}).get('normalZ'),(s['entrance'] or {}).get('source'),s['interiorType'],s['walkSurface']] for s in candidates]
    output={'schemaVersion':1,'fields':fields,'units':'EduWorld game units','metersPerGameUnit':None,'assetCount':len(candidates),
       'sourceGlbCount':sum(1 for _ in asset_root.rglob('*.glb')),'skippedAlreadyRegistered':skipped_existing,'skippedDuplicateFiles':skipped_duplicate,
       'skippedPrivateInteriors':skipped_internal,'families':dict(sorted(__import__('collections').Counter(x['libraryGroup'] for x in candidates).items())),
       'generatedFrom':'existing GLB asset extras and optional adjacent .asset.json metadata','assets':rows}
    destination.parent.mkdir(parents=True,exist_ok=True);destination.write_text(json.dumps(output,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    return output

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=ROOT/'assets/asset-catalog.json');args=parser.parse_args()
    result=build(args.output.resolve());print(json.dumps({k:result[k] for k in ('sourceGlbCount','assetCount','skippedAlreadyRegistered','skippedDuplicateFiles','skippedPrivateInteriors','families')},ensure_ascii=False,indent=2))
