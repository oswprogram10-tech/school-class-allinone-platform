"""Shared closed low-poly plant geometry and binary readback utilities."""
import hashlib, json, math, struct
import numpy as np
from world_common import Asset, vec, norm, TAU

def tint(color,factor):
    return ''.join(f'{min(245,max(0,round(int(color[i:i+2],16)*factor))):02X}' for i in(0,2,4))

def blob(m,p,r,color,seed):
    p=vec(p);rx,ry,rz=r;n=8;grid=[]
    for k in range(1,4):
        theta=math.pi*k/4;row=[]
        for j in range(n):
            a=TAU*j/n;noise=1+.12*math.sin(j*2.7+seed)+.07*math.cos(k*2.1+j+seed)
            row.append(p+vec((rx*math.sin(theta)*math.cos(a)*noise,ry*math.cos(theta)*(1+.06*math.sin(j+seed)),rz*math.sin(theta)*math.sin(a)*noise)))
        grid.append(row)
    top=p+vec((rx*.08*math.sin(seed),ry,rz*.08*math.cos(seed)));bottom=p-vec((0,ry*.86,0))
    for j in range(n):
        q=(j+1)%n
        m.face([top,grid[0][j],grid[0][q]],tint(color,1.04),0,center=p)
        m.face([bottom,grid[-1][q],grid[-1][j]],tint(color,.96),0,center=p)
        for k in range(2):m.face([grid[k][j],grid[k+1][j],grid[k+1][q],grid[k][q]],tint(color,1+.035*math.sin(j+seed)),0,center=p)

def lance(m,a,b,w,color,thick=.009,mat=0):
    a,b=vec(a),vec(b);d=norm(b-a);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.96 else(1,0,0)))*w
    n=norm(np.cross(d,u))*thick;mid=a*.46+b*.54;ring=[a,mid+u,b,mid-u]
    for j in range(4):
        m.face([mid+n,ring[j],ring[(j+1)%4]],color,mat,center=mid-n)
        m.face([mid-n,ring[(j+1)%4],ring[j]],tint(color,.96),mat,center=mid+n)

def patch(path,extra):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl])
    doc['asset']['generator']='EduWorld Broadleaf Collection / 130 taxa x 3 structural variants'
    for meta in(doc['asset']['extras'],doc['meshes'][0]['extras']):meta.update(extra)
    for name,data in extra['anchors'].items():
        doc['scenes'][0]['nodes'].append(len(doc['nodes']))
        doc['nodes'].append({'name':name,'translation':data['position'],'extras':{'kind':data['kind']}})
    data=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode();data+=b' '*(-len(data)%4)
    tail=raw[20+jl:];path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(data)+len(tail))+struct.pack('<I4s',len(data),b'JSON')+data+tail)
    return doc['asset']['extras']

def read_mesh(path):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl]);binary=raw[28+jl:]
    def read(i):
        a=doc['accessors'][i];bv=doc['bufferViews'][a['bufferView']];w={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
        return np.frombuffer(binary,dtype={5123:'<u2',5126:'<f4'}[a['componentType']],offset=bv.get('byteOffset',0)+a.get('byteOffset',0),count=a['count']*w).reshape(-1,w)
    m=Asset(0)
    for prim in doc['meshes'][0]['primitives']:
        a=prim['attributes'];p,n,c=read(a['POSITION']),read(a['NORMAL']),read(a['COLOR_0']);ix=read(prim['indices']).reshape(-1,3)
        m.tris[prim['material']]=[(tuple(p[i]),tuple(p[j]),tuple(p[k]),tuple(n[i]),tuple(c[i])) for i,j,k in ix]
    return m,doc

def geometry_hash(m):
    return hashlib.sha256(np.array([p for k in sorted(m.tris) for t in m.tris[k] for p in t[:3]],dtype='<f4').tobytes()).hexdigest()
