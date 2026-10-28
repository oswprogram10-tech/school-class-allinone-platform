"""Rebind all current portals and rebuild the four offline exhibits in sequence."""
import subprocess,sys
from refine_doors import OUT,GAME
code=r'''
const fs=require('node:fs'),out='assets/library/buildings/landmarks-64';
const L=require('./src/lessons.js'),S=require('./src/spaces.js');
for(const phase of[2,3,4])require('./'+out+'/source/phase'+phase+'_exhibit.cjs').build();
let lesson=JSON.parse(fs.readFileSync(out+'/pilot-lesson.json','utf8'));delete lesson.interiors;delete lesson.interiorsVersion;
lesson=L.validate(lesson);const batch=S.connectAll(lesson,L.worldFor(lesson));if(batch.failed.length)throw Error(JSON.stringify(batch.failed));
lesson.interiors=batch.interiors;lesson.interiorsVersion=1;lesson=L.validate(lesson);fs.writeFileSync(out+'/pilot-lesson.json',JSON.stringify(lesson,null,2));
'''
subprocess.run(['node','-e',code],cwd=GAME,check=True)
for name in('build_game_preview.py','build_phase2_preview.py','build_phase3_preview.py','build_phase4_preview.py'):
    subprocess.run([sys.executable,'-X','utf8',str(OUT/'source'/name)],check=True)
subprocess.run([sys.executable,'-X','utf8',str(GAME/'assets/library/reports/asset-inventory-2026-10-28/build_inventory.py')],check=True)
