"""Shared original geometry and placement contracts for the 64-type collection."""
import math
import numpy as np
from build_educational_expansion import *

TAU=2*math.pi
LEAF='73A67E'; LEAF2='9CC78E'; SOIL='AC835F'; SAND='E8D5A0'; ROCK='A5ADA8'; WATER='92D3DD'; PINK='E6A2B3'


class Asset(Model):
    def __init__(self,v=0):
        super().__init__(v)
        self.anchors={}; self.regions=[]; self.notes=[]; self.features=[]

    def anchor(self,name,p,**fields):
        self.anchors[name]={'position':list(p),**fields}

    def ell(self,p,r,color,mat=0,rings=5,sides=10):
        t=Model(self.variant);t.sphere((0,0,0),1,color,mat,rings,sides)
        for triangles in t.tris.values():
            for tri in triangles:
                self.face([vec(p)+vec(q)*vec(r) for q in tri[:3]],color,mat,center=p)

    def merge(self,part,p=(0,0,0),scale=(1,1,1),yaw=0):
        a=math.radians(yaw); rot=np.array([[math.cos(a),0,math.sin(a)],[0,1,0],[-math.sin(a),0,math.cos(a)]])
        for mat,ts in part.tris.items():
            for tri in ts:
                self.add_tri(mat,*(vec(p)+rot@(vec(q)*vec(scale)) for q in tri[:3]),tri[4])

    def ring3(self,p,r,tube=.015,color=BRASS,axis='y',segments=20):
        pts=[]
        for a in np.linspace(0,TAU,segments+1):
            q=(0,r*math.cos(a),r*math.sin(a)) if axis=='x' else ((r*math.cos(a),0,r*math.sin(a)) if axis=='y' else (r*math.cos(a),r*math.sin(a),0))
            pts.append(vec(p)+q)
        self.line(pts,tube,color,1,sides=6)

    def prism_y(self,xz,y0,y1,color=PALE,mat=0):
        # Solid polygon extrusion without the old acrylic edge tubes. Ear clipping
        # preserves concave corners instead of covering their intended cutout.
        poly=[tuple(p) for p in xz]
        area=sum(poly[j][0]*poly[(j+1)%len(poly)][1]-poly[(j+1)%len(poly)][0]*poly[j][1] for j in range(len(poly)))
        if area<0:poly.reverse()
        def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        indices=list(range(len(poly)));triangles=[]
        while len(indices)>3:
            found=False
            for j,b in enumerate(indices):
                a,c=indices[j-1],indices[(j+1)%len(indices)]
                if cross(poly[a],poly[b],poly[c])<=1e-10:continue
                if any(k not in(a,b,c) and all(x>=-1e-10 for x in(cross(poly[a],poly[b],poly[k]),cross(poly[b],poly[c],poly[k]),cross(poly[c],poly[a],poly[k]))) for k in indices):continue
                triangles.append((a,b,c));indices.pop(j);found=True;break
            if not found:raise ValueError('Cannot triangulate polygon '+str(poly))
        triangles.append(tuple(indices))
        for a,b,c in triangles:
            self.face([(poly[k][0],y0,poly[k][1]) for k in(a,b,c)],color,mat)
            self.face([(poly[k][0],y1,poly[k][1]) for k in(c,b,a)],color,mat)
        for j,p in enumerate(poly):
            q=poly[(j+1)%len(poly)]
            self.face([(p[0],y0,p[1]),(p[0],y1,p[1]),(q[0],y1,q[1]),(q[0],y0,q[1])],color,mat)

    def rock(self,p,r,color=ROCK,seed=0):
        rng=np.random.default_rng(seed+41);n=7
        rings=[]
        for height,fac in ((0,.78),(.35,1),(.78,.63),(1,.28)):
            rings.append([vec(p)+vec((r[0]*fac*math.cos(TAU*j/n)*(1+rng.uniform(-.12,.12)),r[1]*height,r[2]*fac*math.sin(TAU*j/n)*(1+rng.uniform(-.12,.12)))) for j in range(n)])
        center=vec(p)+vec((0,r[1]*.45,0))
        self.face(rings[0],color,0,center=center);self.face(rings[-1],color,0,center=center)
        for k in range(3):
            for j in range(n):
                self.face([rings[k][j],rings[k][(j+1)%n],rings[k+1][(j+1)%n],rings[k+1][j]],color,0,center=center)

    def leaf(self,a,b,width=.12,color=LEAF):
        a,b=vec(a),vec(b); d=norm(b-a);ref=(0,1,0) if abs(d[1])<.9 else (1,0,0)
        u=norm(np.cross(d,ref))*width;mid=(a+b)/2
        c=mid+vec((0,.018,0));back=mid-vec((0,.012,0));edge=[a,mid+u,b,mid-u]
        for j in range(4):
            self.face([c,edge[j],edge[(j+1)%4]],color,0,center=back)
            self.face([back,edge[(j+1)%4],edge[j]],color,0,center=c)

    def flower(self,p,h=.35,color=YELLOW,petals=5):
        p=vec(p);tip=p+vec((0,h,0));self.cyl(p,tip,.014,LEAF,0,sides=6)
        self.leaf(p+vec((0,h*.4,0)),p+vec((.15,h*.6,0)),.045)
        for a in np.linspace(0,TAU,petals,endpoint=False):
            self.ell(tip+vec((.055*math.cos(a),0,.055*math.sin(a))),(.052,.024,.052),color,rings=3,sides=7)
        self.ell(tip+vec((0,.016,0)),(.035,.025,.035),ORANGE,rings=3,sides=8)

    def patch(self,w,d,height,color=LEAF,nx=8,nz=6):
        grid=[[(-w/2+w*i/nx,float(height(-w/2+w*i/nx,-d/2+d*j/nz)), -d/2+d*j/nz) for j in range(nz+1)] for i in range(nx+1)]
        for i in range(nx):
            for j in range(nz):
                self.face([grid[i][j],grid[i+1][j],grid[i+1][j+1]],color,0,center=(0,-10,0))
                self.face([grid[i][j],grid[i+1][j+1],grid[i][j+1]],color,0,center=(0,-10,0))
        perimeter=grid[0]+[grid[i][-1] for i in range(1,nx+1)]+list(reversed(grid[-1][:-1]))+[grid[i][0] for i in range(nx-1,0,-1)]
        for i,p in enumerate(perimeter):
            q=perimeter[(i+1)%len(perimeter)]
            self.face([p,q,(q[0],0,q[2]),(p[0],0,p[2])],SOIL,0,center=(0,1,0))
        self.face([(p[0],0,p[2]) for p in perimeter],SOIL,0,center=(0,1,0))

    def star(self,p,r=.15,color=YELLOW,depth=.035):
        x,y,z=p;xy=[]
        for j in range(10):
            a=math.pi/2+TAU*j/10;rad=r if j%2==0 else r*.45
            xy.append((x+rad*math.cos(a),y+rad*math.sin(a)))
        self.polygon_z(xy,z-depth/2,z+depth/2,color,2)

    def panel(self,p,size,color=PAPER,legs=True):
        self.box(p,size,color)
        if legs:
            for x in (-size[0]*.35,size[0]*.35):
                self.box((p[0]+x,p[1]-size[1]/2-.25,p[2]),(.045,.5,.045),NAVY,1)
                self.box((p[0]+x,p[1]-size[1]/2-.49,p[2]+.02),(.18,.04,.32),self.p['body'])

    def finish(self,envelope,pivot='bottom-center'):
        pts=np.array([p for ts in self.tris.values() for tri in ts for p in tri[:3]])
        lo,hi=pts.min(0),pts.max(0);dims=hi-lo
        scale=min(1.,float(np.min(vec((envelope[0],envelope[2],envelope[1]))/dims)))
        shift=vec(((lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2))
        if pivot=='mount-center': shift=vec(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,hi[2]))
        self.tris={k:[(*(tuple((vec(p)-shift)*scale) for p in t[:3]),t[3],t[4]) for t in ts] for k,ts in self.tris.items()}
        for a in self.anchors.values():a['position']=list((vec(a['position'])-shift)*scale)
        for r in self.regions:
            if 'min' in r:r['min']=list((vec(r['min'])-shift)*scale)
            if 'max' in r:r['max']=list((vec(r['max'])-shift)*scale)
        self.fit_scale=scale;self.pivot_kind=pivot


def tree(m,v,x=0,z=0,height=4,kind='broadleaf'):
    if kind=='conifer':
        m.cyl((x,0,z),(x,height*.9,z),.11,WOOD,0,sides=8)
        for k in range(3+v%2):
            y=height*(.20+k*.18);dx=(.17*k if v==2 else 0)
            m.cyl((x+dx,y,z),(x+dx+.10*(v==2),min(height,y+height*.40),z),height*(.28-k*.045),LEAF if k%2==0 else LEAF2,0,sides=9,r1=.01)
            if v==2:m.beam((x,y+.10,z),(x+dx,y+.12,z),.07,color=WOOD,mat=0)
    else:
        m.cyl((x,0,z),(x,height*.67,z),.14 if height<4 else .18,WOOD,0,sides=8,r1=.085)
        for j,(dx,dy,dz) in enumerate(((-.65,.7,0),(.6,.73,.2),(0,.87,-.3),(0,.64,.5))):
            target=(x+dx*height*.38,dy*height,z+dz*height*.38)
            m.beam((x,height*.40,z),target,.10,color=WOOD,mat=0)
            m.ell(target,(height*(.22 if v!=1 else .30),height*.22,height*.22),LEAF if j%2 else LEAF2)


def cup(m,p,r=.12,h=.20,color=PAPER,handle=False):
    # Open vessel: outer wall, inner wall, lip and bottom, no cap across the mouth.
    x,y,z=p;n=12;wall=min(.018,r*.18)
    for j in range(n):
        a,b=TAU*j/n,TAU*(j+1)/n
        def q(t,rad,yy):return(x+rad*math.cos(t),yy,z+rad*math.sin(t))
        m.face([q(a,r,y),q(b,r,y),q(b,r,y+h),q(a,r,y+h)],color,0,center=(x,y+h/2,z))
        m.face([q(a,r-wall,y+.02),q(b,r-wall,y+.02),q(b,r-wall,y+h),q(a,r-wall,y+h)],color,0)
        m.face([q(a,r,y+h),q(b,r,y+h),q(b,r-wall,y+h),q(a,r-wall,y+h)],color,0,center=(x,y-1,z))
    m.cyl((x,y,z),(x,y+.02,z),r,color,0,sides=n)
    if handle:m.line([(x+r*.9,y+h*.8,z),(x+r*1.65,y+h*.85,z),(x+r*1.65,y+h*.25,z),(x+r*.9,y+h*.2,z)],wall,color,0,sides=6)


def crate(m,p,w=.6,d=.45,h=.4,v=0):
    x,y,z=p;m.box((x,y+.025,z),(w,.05,d),WOOD)
    for xx in (-w/2+.025,w/2-.025):
        for zz in(-d/2+.025,d/2-.025):m.box((x+xx,y+h/2,z+zz),(.05,h,.05),WOOD)
    for k in range(3):
        yy=y+.10+k*(h-.12)/3
        for zz in(-d/2,d/2):m.box((x,yy,z+zz),(w,.065,.025),WOOD)
        for xx in(-w/2,w/2):m.box((x+xx,yy,z),(.025,.065,d),WOOD)
    if v==1:m.box((x,y+h,z),(w+.03,.05,d+.03),PAPER)
    if v==2:
        for xx in(-w*.35,w*.35):m.line([(x+xx,y+h-.05,z-d/2),(x+xx,y+h+.18,z),(x+xx,y+h-.05,z+d/2)],.018,BRASS,1)
