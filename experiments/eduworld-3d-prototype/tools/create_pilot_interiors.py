"""Create walkable pilot rooms and reusable single-floor interior templates."""
from pathlib import Path
import json,math,struct,subprocess
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'assets'/'interiors'
def linear(value):
    c=int(value,16)/255
    return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
def build(profile):
    data=bytearray();views=[];accessors=[];meshes=[];nodes=[]
    def accessor(values,width,kind,minmax=False):
        raw=struct.pack('<'+'f'*len(values),*values);offset=len(data);data.extend(raw);data.extend(b'\0'*((-len(data))%4))
        view=len(views);views.append({'buffer':0,'byteOffset':offset,'byteLength':len(raw),'target':34962})
        a={'bufferView':view,'componentType':5126,'count':len(values)//width,'type':kind}
        if minmax:a.update(min=[min(values[i::width]) for i in range(width)],max=[max(values[i::width]) for i in range(width)])
        index=len(accessors);accessors.append(a);return index
    for box in profile['boxes']:
        w,h,d=box['width']/2,box['height'],box['depth']/2
        pts=[(-w,0,-d),(w,0,-d),(w,h,-d),(-w,h,-d),(-w,0,d),(w,0,d),(w,h,d),(-w,h,d)]
        pos=[];normal=[];colors=[];color=box['color'].lstrip('#');rgb=[linear(color[i:i+2]) for i in (0,2,4)]
        for q,n in [((4,5,6,7),(0,0,1)),((1,0,3,2),(0,0,-1)),((5,1,2,6),(1,0,0)),((0,4,7,3),(-1,0,0)),((7,6,2,3),(0,1,0)),((0,1,5,4),(0,-1,0))]:
            for k in (0,1,2,0,2,3):pos.extend(pts[q[k]]);normal.extend(n);colors.extend(rgb)
        attrs={'POSITION':accessor(pos,3,'VEC3',True),'NORMAL':accessor(normal,3,'VEC3'),'COLOR_0':accessor(colors,3,'VEC3')}
        meshes.append({'name':box['name'],'primitives':[{'attributes':attrs,'material':0,'mode':4}]})
        nodes.append({'name':box['name'],'mesh':len(meshes)-1,'translation':[box['x'],box['y'],box['z']],'extras':{'collision':box['solid']}})
    doc={'asset':{'version':'2.0','generator':'EduWorld original interior pilot','extras':{'profileId':profile['id'],'profileVersion':1,'unitSystem':'EduWorld game units','metersPerGameUnit':None,'frontAxis':'+Z'}},'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':meshes,
         'materials':[{'name':'Opaque bright vertex-colour finish','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'roughnessFactor':.9,'metallicFactor':0}}],
         'buffers':[{'byteLength':len(data)}],'bufferViews':views,'accessors':accessors}
    j=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    total=12+8+len(j)+8+len(data)
    out=struct.pack('<4sII',b'glTF',2,total)+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(data),b'BIN\0')+data
    OUT.mkdir(parents=True,exist_ok=True);target=ROOT/profile['glb'];target.write_bytes(out)
    target.with_suffix('.asset.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2),encoding='utf-8')
    print(profile['id'],len(out),'bytes')
if __name__=='__main__':
    raw=subprocess.check_output(['node','-e',"process.stdout.write(JSON.stringify(require('./src/spaces.js').PROFILES))"],cwd=ROOT)
    for p in json.loads(raw).values():build(p)
