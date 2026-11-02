"""Assemble a signed EduWorld game candidate from checked runtime and resource artifacts.

No cloud writes or deployments. Candidate locks are separate from the published lock.
Existing candidates/lock entries are never replaced.
"""
import argparse,copy,hashlib,json,shutil,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from cloud.resource_pack_release import inspect_signed_resource_release
from cloud.server_game_package import inspect_server_package
from cloud.server_game_build import verified_image
from packages.contracts.checker import check_module,compute_content_sha256,validate_v2_semantics
from scripts.sign_game_release_windows import sign_release

def assemble(bundle,resources,validation,output,key_file):
 bundle=Path(bundle).resolve(strict=True);resources=Path(resources).resolve(strict=True)
 validation=Path(validation).resolve(strict=True);output=Path(output).resolve()
 if output.exists():raise FileExistsError('Existing game candidates are preserved')
 if not output.is_relative_to(ROOT):raise ValueError('Reviewable game candidates must stay in the repository')
 resource_manifest,_,resource_sha=inspect_signed_resource_release(resources)
 manifest=json.loads((bundle/'manifest.json').read_text(encoding='utf-8'))
 if manifest['identity']['game_id']!='eduworld-3d':raise ValueError('Unexpected runtime game')
 validate_v2_semantics(manifest,module_dir=bundle)
 result=json.loads(validation.read_text(encoding='utf-8'))
 required={'isolated_build_success','private_service_ready','anonymous_invocation_denied','gameplay_blocked_before_restore','snapshot_protocol','restore_protocol','engine_state_roundtrip','teacher_page_after_restore','wrong_class_denied','wrong_run_denied','student_teacher_access_denied','missing_gateway_context_denied','advance_fence','stale_fence_denied'}
 if not required.issubset({c.get('check') for c in result.get('checks',[]) if c.get('passed') is True}):raise ValueError('Required Cloud Run checks are missing')
 if result.get('game_id')!='eduworld-3d' or not result.get('complete') or not all(c.get('passed') is True for c in result.get('checks',[])):
  raise ValueError('Completed EduWorld cloud validation is required')
 inspection=inspect_server_package((bundle/'artifacts/cloud-source.zip').read_bytes())
 if not inspection['valid'] or not any(c.get('check')=='isolated_build_success' and c.get('package_sha256')==inspection['package_hash'] for c in result['checks']):
  raise ValueError('Validated cloud source differs from this candidate')
 build=json.loads((validation.parent/'build-result.json').read_text(encoding='utf-8'))
 image=verified_image(build,build['images'][0])
 if image!=result['image']:raise ValueError('Cloud image provenance mismatch')
 manifest['identity']['signing_key_id']=resource_manifest['identity']['signing_key_id']
 manifest['resource_packs']=copy.deepcopy(resource_manifest['resource_packs'])
 manifest['artifacts']['cloud_server']={'image':image,'digest':image.split('@')[1]}
 manifest['modes']['cloud']={'availability':'supported','verification':'verified','reason':'Isolated Cloud Run HTTP, role/class/run boundaries and checkpoint roundtrip passed with synthetic actors; real account/device acceptance is separate.'}
 manifest['modes']['classroom']={'availability':'unverified','verification':'not_run','reason':'Common Windows worker and recovery tested; final signed installation, school LAN and device acceptance remain.'}
 manifest['modes']['solo']={'availability':'unsupported','verification':'not_run','reason':'Teacher-hosted server is required.'}
 manifest['rights'].update(code_license='not-publicly-licensed',asset_licenses=[],age_rating='all_ages')
 output.mkdir(parents=True)
 for source in bundle.rglob('*'):
  if source.is_symlink():raise ValueError('Runtime candidate contains symlinks')
  if source.is_file() and source.name not in ('manifest.json','package.sig','build-report.json'):
   target=output/source.relative_to(bundle);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
 # Carry the vendored Three.js license in the separately downloadable client ZIP.
 from scripts.build_server_game_bundle import archive
 client_path=output/manifest['artifacts']['client']['path']
 with zipfile.ZipFile(client_path) as client:
  client_files={item.filename:client.read(item) for item in client.infolist() if not item.is_dir()}
 client_files['THIRD_PARTY/THREE_LICENSE.txt']=(ROOT/'experiments/eduworld-3d-prototype/vendor/THREE_LICENSE.txt').read_bytes()
 client_bytes=archive(client_files);client_path.write_bytes(client_bytes)
 manifest['artifacts']['client'].update(bytes=len(client_bytes),sha256=hashlib.sha256(client_bytes).hexdigest())
 for pack in manifest['resource_packs']['packs']:
  relative=pack['artifact']['path'];source=(resources/relative).resolve(strict=True)
  if not source.is_relative_to(resources):raise ValueError('Resource archive escaped release')
  target=output/relative
  if target.exists():raise ValueError('Resource archive collides with runtime payload')
  target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
 evidence={'format':'thinkgrow.eduworld-release-evidence/1','resource_package_sha256':resource_sha,
           'runtime_package_sha256':inspection['package_hash'],'cloud_image':image,'cloud_build_id':result['build_id'],
           'cloud_validation_sha256':hashlib.sha256(validation.read_bytes()).hexdigest(),
           'synthetic_actors':True,'production_deployed':False,
           'remaining':['Actual Firebase admission and extended reauthentication','Final signed Windows installation/LAN/device acceptance']}
 (output/'release-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
 manifest['identity']['content_sha256']=compute_content_sha256(output)
 validate_v2_semantics(manifest,module_dir=output)
 (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 signed=sign_release(key_file,output)
 lockpath=ROOT/'packages/contracts/release-lock.json';lock=json.loads(lockpath.read_text(encoding='utf-8'))
 identity=manifest['identity'];entry=identity['publisher_id']+'/'+identity['game_id']+'@'+identity['version']
 if entry in lock['entries']:raise FileExistsError('Immutable release lock entry already exists')
 lock['entries'][entry]={'path':output.relative_to(ROOT).as_posix(),'package_sha256':signed['package_digest']}
 candidate_lock=output.parent/(output.name+'.candidate-lock.json')
 with candidate_lock.open('x',encoding='utf-8') as stream:json.dump(lock,stream,ensure_ascii=False,indent=2);stream.write('\n')
 checked=check_module(output,lock=lock)
 return {'output':str(output),'candidate_lock':str(candidate_lock),'pack_count':len(manifest['resource_packs']['packs']),'contract_check':checked,'signed':True,'production_deployed':False,'classroom_verified':False}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 for name in ('bundle','resources','validation','output','key-file'):p.add_argument('--'+name,type=Path,required=True)
 a=p.parse_args();print(json.dumps(assemble(a.bundle,a.resources,a.validation,a.output,a.key_file),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
