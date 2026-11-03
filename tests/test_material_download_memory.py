import hashlib
import unittest
from cloud.class_materials import ClassMaterialsService
from cloud.identity import IdentityError
from test_class_materials import MockFirestoreDB

BLOCK=4*1024*1024

class Reader:
    def __init__(self,bucket):self.bucket=bucket;self.remaining=bucket.size
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,n):
        self.bucket.max_read=max(self.bucket.max_read,n)
        count=min(n,self.remaining);self.remaining-=count
        return self.bucket.byte*count

class Blob:
    def __init__(self,bucket,generation=None):
        self.bucket=bucket;self.generation=generation or bucket.generation;self.size=bucket.size
    def reload(self):pass
    def open(self,mode,**kwargs):
        assert mode=='rb' and kwargs['if_generation_match']==self.generation
        assert kwargs['chunk_size']==BLOCK and kwargs['raw_download']
        self.bucket.opens+=1;return Reader(self.bucket)
    def download_as_bytes(self,**kwargs):
        assert kwargs['if_generation_match']==self.generation
        count=kwargs['end']-kwargs['start']+1
        self.bucket.ranges.append(count)
        return self.bucket.byte*count

class Bucket:
    size=500*1024*1024;generation=42;byte=b'v';max_read=0;opens=0
    def __init__(self):self.ranges=[]
    def blob(self,path,**kwargs):return Blob(self,kwargs.get('generation'))

class MaterialRangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        digest=hashlib.sha256()
        for _ in range(Bucket.size//BLOCK):digest.update(b'v'*BLOCK)
        cls.sha256=digest.hexdigest()
    def setUp(self):
        self.bucket=Bucket();self.service=ClassMaterialsService(MockFirestoreDB(),self.bucket)
        self.owner={'id':'synthetic','role':'teacher'}
        self.service.db.collection('classMaterials').document('material').set({
            'owner_id':'synthetic','version':'1.0','sha256':self.sha256,'size':self.bucket.size,
            'review_status':'approved','subtype':'video','filename':'fixture.mp4','mime_type':'video/mp4'})
    def download(self,bounds):return self.service.download(self.owner,'material',range_header=bounds,bounded_range=True)
    def test_maximum_video_verifies_once_and_each_chunk_stays_bounded(self):
        self.assertEqual(self.download('bytes=0-127')['data'],b'v'*128)
        self.assertEqual(self.download('bytes=128-255')['data'],b'v'*128)
        self.assertEqual(self.bucket.opens,1)
        self.assertEqual(self.bucket.ranges,[128,128])
        self.assertEqual(self.bucket.max_read,BLOCK)
    def test_new_generation_is_reverified_and_tampering_never_returns_a_chunk(self):
        self.download('bytes=0-127')
        self.bucket.generation=43;self.bucket.byte=b'x'
        with self.assertRaises(IdentityError) as error:self.download('bytes=128-255')
        self.assertEqual(error.exception.code,'MATERIAL_FILE_TAMPERED')
        self.assertEqual(self.bucket.opens,2)
        self.assertEqual(self.bucket.ranges,[128])
    def test_excessive_and_out_of_bounds_ranges_are_rejected_before_reading(self):
        for bounds in ['bytes=0-524288',f'bytes={self.bucket.size}-','bytes=bad-1']:
            with self.assertRaises(IdentityError):self.download(bounds)
        self.assertEqual(self.bucket.opens,0)

if __name__=='__main__':unittest.main()
