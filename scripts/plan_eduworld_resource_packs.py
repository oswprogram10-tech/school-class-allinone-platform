"""Plan bounded EduWorld resource packs without publishing, signing, or altering source assets."""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,posixpath,struct,subprocess,sys
from urllib.parse import urlsplit,unquote
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from packages.contracts.checker import ModuleCheckError,safe_relative_path
MAX_FILES=800;MAX_BYTES=32*1024*1024
TYPES={'.glb','.png','.jpg','.jpeg','.webp','.json'}
def regular(root,name,tracked):
 safe_relative_path(name,'resource path');file=root/name
 if not name.startswith('assets/') or name not in tracked or file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to((root/'assets').resolve()):
  raise ModuleCheckError('Untracked or escaping resource: '+name)
 if file.suffix.lower() not in TYPES:raise ModuleCheckError('Unsupported resource type: '+name)
 return file

def glb_dependencies(root,name,tracked):
 file=regular(root,name,tracked)
 with file.open('rb') as stream:
  header=stream.read(20)
  if len(header)!=20:raise ModuleCheckError('Truncated GLB: '+name)
  magic,version,length,size,kind=struct.unpack('<4sIIII',header)
  if magic!=b'glTF' or version!=2 or length!=file.stat().st_size or kind!=0x4e4f534a or size>4*1024*1024 or size>length-20:
   raise ModuleCheckError('Invalid GLB structure: '+name)
  model=json.loads(stream.read(size).decode('utf-8').rstrip(' \0'))
 result=set()
 for item in model.get('buffers',[])+model.get('images',[]):
  uri=item.get('uri')
  if not uri or uri.startswith('data:'):continue
  parsed=urlsplit(uri)
  if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or '\\' in uri or unquote(uri)!=uri or uri.startswith('/'):
   raise ModuleCheckError('External or encoded GLB resource: '+name)
  target=posixpath.normpath(posixpath.join(str(PurePosixPath(name).parent),uri))
  regular(root,target,tracked);result.add(target)
 return result

def plan(root,tracked,*,max_files=MAX_FILES,max_bytes=MAX_BYTES):
 root=Path(root).resolve();tracked=set(tracked)
 catalog_path='assets/asset-catalog.json';catalog=json.loads(regular(root,catalog_path,tracked).read_text(encoding='utf-8'))
 fields=catalog['fields'];column=fields.index('path')
 catalog_models={row[column] for row in catalog['assets']}
 models={name for name in tracked if name.startswith('assets/') and name.lower().endswith('.glb')}
 if not catalog_models.issubset(models):raise ModuleCheckError('Catalog references missing or untracked models')
 resources=set(models)
 for name in sorted(models):
  resources.update(glb_dependencies(root,name,tracked))
  sidecar=str(PurePosixPath(name).with_suffix('.asset.json'))
  if sidecar in tracked:resources.add(sidecar)
 packs=[];current=[];current_bytes=0;owners={}
 def flush():
  nonlocal current,current_bytes
  if not current:return
  digest=hashlib.sha256(json.dumps(current,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  pack={'id':'eduworld-resources-'+digest[:24],'content_sha256':digest,'unpacked_bytes':current_bytes,'files':current}
  packs.append(pack)
  for row in current:owners[row['path']]=pack['id']
  current=[];current_bytes=0
 for name in sorted(resources,key=lambda value:value.encode('utf-8')):
  file=regular(root,name,tracked);size=file.stat().st_size
  if size>max_bytes:raise ModuleCheckError('Individual resource exceeds pack cap: '+name)
  if current and (len(current)>=max_files or current_bytes+size>max_bytes):flush()
  digest=hashlib.sha256()
  with file.open('rb') as stream:
   for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
  current.append({'path':name,'bytes':size,'sha256':digest.hexdigest()});current_bytes+=size
 flush()
 return {'schema':'thinkgrow.resource-pack-plan/1','production_trusted':False,'installable':False,
  'asset_rights':{'source':'author-confirmed 2026-11-02','free_public_distribution':True,'open_license_assigned':False},
  'catalog_sha256':hashlib.sha256((root/catalog_path).read_bytes()).hexdigest(),
  'catalog_models':len(catalog_models),'included_models':len(models),'resource_files':len(resources),
  'unpacked_bytes':sum(pack['unpacked_bytes'] for pack in packs),'packs':packs,
  'catalog_model_packs':{name:owners[name] for name in sorted(catalog_models)},
  'pending':['Signed dependency contract and installer integration','Atomic activation and rollback','Offline asset route integration','Full browser/editor dependency acceptance']}
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 if args.output.exists():raise FileExistsError('Existing plans are never overwritten')
 base=ROOT/'experiments/eduworld-3d-prototype'
 raw=subprocess.check_output(['git','-C',str(ROOT),'ls-files','-z','--',str(base)])
 tracked=[Path(value.decode('utf-8')).relative_to(base.relative_to(ROOT)).as_posix() for value in raw.split(b'\0') if value]
 result=plan(base,tracked);args.output.parent.mkdir(parents=True,exist_ok=True)
 args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({key:result[key] for key in ('catalog_models','included_models','resource_files','unpacked_bytes','production_trusted','installable')}|{'packs':len(result['packs'])}))
if __name__=='__main__':main()
