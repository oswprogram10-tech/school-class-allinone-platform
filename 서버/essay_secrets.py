"""Server-only secret protection: Windows user DPAPI; AES-GCM on POSIX.

Never returns keys through public APIs or uses custom cryptographic primitives.
"""
import base64
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import stat
import subprocess
import threading
from pathlib import Path

_MASTER_LOCK=threading.Lock()


class SecretStore:
    def __init__(self, db_path):
        self.directory=Path(db_path).absolute().parent/'.essay-secrets'

    def dpapi(self, value, owner, decrypt=False):
        class Blob(ctypes.Structure):
            _fields_=[('size',ctypes.c_ulong),('data',ctypes.POINTER(ctypes.c_ubyte))]
        data=ctypes.create_string_buffer(value);entropy=ctypes.create_string_buffer(hashlib.sha256(('essay-account-v1:'+owner).encode()).digest())
        source=Blob(len(value),ctypes.cast(data,ctypes.POINTER(ctypes.c_ubyte)));extra=Blob(32,ctypes.cast(entropy,ctypes.POINTER(ctypes.c_ubyte)));out=Blob()
        crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        function=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
        function.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_ulong,ctypes.POINTER(Blob)]
        function.restype=ctypes.c_int;kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
        if not function(ctypes.byref(source),None,ctypes.byref(extra),None,None,1,ctypes.byref(out)):raise ValueError('보호된 API 키를 처리하지 못했습니다. 실행 계정과 키를 확인해 주세요.')
        try:return ctypes.string_at(out.data,out.size)
        finally:kernel.LocalFree(ctypes.cast(out.data,ctypes.c_void_p))

    def master(self, create):
        # One app process owns a DB. Concurrent first student logins must not
        # observe the newly created shared POSIX key before its write completes.
        with _MASTER_LOCK:
            return self._master_locked(create)

    def matching_id_secret(self):
        """Return a stable server-only key for per-student matching IDs."""
        if os.name != 'nt':
            return self.master(create=True)
        path=self.directory/'matching-id.key'
        owner='matching-id-map-v1'
        with _MASTER_LOCK:
            self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
            if not path.exists():
                protected=self.dpapi(secrets.token_bytes(32),owner)
                try:
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                except FileExistsError:
                    pass
                else:
                    with os.fdopen(fd,'wb') as f:
                        f.write(protected);f.flush();os.fsync(f.fileno())
            encrypted=path.read_bytes()
            return self.dpapi(encrypted,owner,True)

    def _master_locked(self, create):
        path=self.directory/'master.key'
        if create and not path.exists():
            self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'wb') as f:f.write(secrets.token_bytes(32));f.flush();os.fsync(f.fileno())
            except FileExistsError:pass
        if not path.is_file() or stat.S_IMODE(path.stat().st_mode)&0o077:raise ValueError('보호 키 파일의 존재와 접근 권한을 확인해 주세요.')
        key=path.read_bytes()
        if len(key)!=32:raise ValueError('보호 키 파일이 올바르지 않습니다.')
        return key

    def aes(self, value, owner, decrypt=False):
        node=shutil.which('node')
        if not node:raise ValueError('API 키 보호를 위해 기존 Node.js 실행 환경이 필요합니다.')
        data={'decrypt':decrypt,'key':base64.b64encode(self.master(not decrypt)).decode(),'owner':owner,'value':value}
        env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','TEMP','TMP','LANG'}}
        try:result=subprocess.run([node,str(Path(__file__).with_name('secret_cipher.js'))],input=json.dumps(data),text=True,encoding='utf-8',capture_output=True,timeout=10,env=env)
        except subprocess.TimeoutExpired:raise ValueError('API 키 보호 처리 시간이 초과되었습니다.') from None
        if result.returncode:raise ValueError('보호된 API 키를 처리하지 못했습니다. 키를 다시 입력해 주세요.')
        return result.stdout.strip()

    def encrypt(self, value, owner):
        if os.name=='nt':return 'dpapi1:'+base64.b64encode(self.dpapi(value.encode(),owner)).decode()
        return 'aesgcm1:'+self.aes(value,owner)

    def decrypt(self, value, owner):
        scheme,body=value.split(':',1)
        if scheme=='dpapi1' and os.name=='nt':return self.dpapi(base64.b64decode(body,validate=True),owner,True).decode()
        if scheme=='aesgcm1' and os.name!='nt':return self.aes(body,owner,True)
        raise ValueError('다른 운영 환경의 보호 키입니다. 교사 계정에서 API 키를 다시 입력해 주세요.')
