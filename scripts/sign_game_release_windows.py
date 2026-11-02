"""Publisher-only Ed25519 signing using Windows current-user DPAPI storage.

No private material is printed, shipped, or saved in plaintext. The key container
must live outside the checkout. Existing containers and signatures are preserved.
"""
import argparse, base64, ctypes, importlib, json, os, secrets, sys
from ctypes import wintypes
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
crypto=importlib.import_module('서버.game_crypto')
FORMAT='thinkgrow.windows-dpapi-ed25519/1'

class Blob(ctypes.Structure):
    _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]

def dpapi(data, *, decrypt=False):
    if os.name!='nt':raise RuntimeError('Signing storage requires Windows')
    api=ctypes.WinDLL('crypt32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    memory=ctypes.create_string_buffer(data)
    source=Blob(len(data),ctypes.cast(memory,ctypes.POINTER(ctypes.c_ubyte)))
    target=Blob()
    function=api.CryptUnprotectData if decrypt else api.CryptProtectData
    function.restype=wintypes.BOOL
    second=ctypes.c_void_p if decrypt else wintypes.LPCWSTR
    function.argtypes=[ctypes.POINTER(Blob),second,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    if not function(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(target.pbData,target.cbData)
    finally:
        if decrypt and target.pbData:ctypes.memset(target.pbData,0,target.cbData)
        kernel.LocalFree(target.pbData)

def key_path(path):
    path=Path(path).resolve()
    if path.is_relative_to(ROOT):raise ValueError('Signing keys must be outside the checkout')
    return path

def initialize(path,key_id):
    path=key_path(path)
    if not key_id or not key_id.isascii():raise ValueError('A non-empty ASCII key ID is required')
    seed=secrets.token_bytes(32)
    doc={'format':FORMAT,'key_id':key_id,'public_key':crypto.ed25519_publickey(seed).hex(),
         'protected_seed':base64.b64encode(dpapi(seed)).decode('ascii')}
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:json.dump(doc,stream,indent=2)
    return {'key_path':str(path),'key_id':key_id,'public_key':doc['public_key'],'protection':'Windows current-user DPAPI'}

def load(path):
    path=key_path(path)
    if path.is_symlink() or path.stat().st_size>16384:raise ValueError('Invalid signing container')
    doc=json.loads(path.read_text(encoding='utf-8'))
    if doc.get('format')!=FORMAT:raise ValueError('Unknown signing container')
    seed=dpapi(base64.b64decode(doc['protected_seed'],validate=True),decrypt=True)
    if len(seed)!=32 or crypto.ed25519_publickey(seed).hex()!=doc['public_key']:
        raise ValueError('Signing container public key mismatch')
    return doc,seed

def sign_release(path,module_dir,*,trusted_keys=None):
    from packages.contracts.checker import compute_content_sha256,validate_v2_semantics
    root=Path(module_dir).resolve(strict=True)
    if (root/'package.sig').exists():raise FileExistsError('Existing package.sig is preserved')
    manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    validate_v2_semantics(manifest,module_dir=root)
    if compute_content_sha256(root)!=manifest['identity']['content_sha256']:raise ValueError('Payload digest mismatch')
    doc,seed=load(path)
    keys=dict(crypto.TRUSTED_SIGNING_KEYS) if trusted_keys is None else trusted_keys
    if manifest['identity']['signing_key_id']!=doc['key_id'] or keys.get(doc['key_id'])!=doc['public_key']:
        raise ValueError('Signer must match the trusted manifest identity')
    digest=crypto.compute_package_digest(root)
    signature={'key_id':doc['key_id'],'public_key':doc['public_key'],
               'signature':crypto.ed25519_sign(digest,seed).hex(),'package_digest':digest.hex()}
    with (root/'package.sig').open('x',encoding='utf-8') as stream:json.dump(signature,stream,indent=2)
    valid,reason=crypto.verify_package_signature(root,trusted_keys=keys)
    if not valid:raise ValueError('Signature verification failed: '+reason)
    return {'signed':True,'key_id':doc['key_id'],'package_digest':digest.hex(),'release_id':manifest['identity']['release_id']}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--key-file',type=Path,required=True)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--init',action='store_true');group.add_argument('--sign',type=Path)
    parser.add_argument('--key-id')
    args=parser.parse_args()
    if args.init and not args.key_id:parser.error('--init requires --key-id')
    result=initialize(args.key_file,args.key_id) if args.init else sign_release(args.key_file,args.sign)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
