# -*- coding: utf-8 -*-
p='experiments/eduworld-3d-prototype/src/map-editor.js'
s=open(p,encoding='utf-8').read()

# 1. HTML: seafloor tool option, depth input, cave view buttons + cross-section canvas
old='<option value="section">지층 단면 보기</option><option value="process">과정 보기</option>'
new='<option value="section">지층 단면 보기</option><option value="process">과정 보기</option><option value="seafloor-spot">해저 수심 지점</option><option value="seafloor-spot-delete">해저 수심 지점 삭제</option>'
assert old in s, 'tool option'
s=s.replace(old,new,1)

old2='<div class="row"><button type="button" data-map="zoom-in">확대 +</button><button type="button" data-map="zoom-out">축소 −</button></div><p data-map="preview-error" class="fineprint" hidden></p></div>'
new2='<div class="row"><button type="button" data-map="zoom-in">확대 +</button><button type="button" data-map="zoom-out">축소 −</button></div><div class="row wrap"><button type="button" data-map="cave-view" hidden>지하 시점 열기</button><button type="button" data-map="cave-prev" hidden>이전 관찰점</button><button type="button" data-map="cave-next" hidden>다음 관찰점</button><button type="button" data-map="cave-exit" hidden>표면 시점으로 복귀</button><span data-map="cave-hint" class="fineprint" hidden></span></div><canvas data-map="cave-section" width="600" height="150" aria-label="동굴 단면 미리보기" hidden></canvas><p data-map="preview-error" class="fineprint" hidden></p></div>'
assert old2 in s, 'preview buttons'
s=s.replace(old2,new2,1)

old3='<label>프롭 회전 °<input data-map="rotation" type="number" min="0" max="360" step="15" value="0"></label>'
new3='<label>해저 수심 (단위)<input data-map="seafloor-depth" type="number" min="1" max="40" step="0.5" value="18"></label><label>프롭 회전 °<input data-map="rotation" type="number" min="0" max="360" step="15" value="0"></label>'
assert old3 in s, 'depth input'
s=s.replace(old3,new3,1)

# 2. constructor wiring: cave buttons + seafloor depth label
old4="   for(const [id,label]of Object.entries({width:'가로 칸 수',depth:'세로 칸 수',shape:'땅 모양',terrain:'지형 프리셋',relief:'높이 모양',elevation:'고저차 강도',layout:'길 구성',tool:'편집 도구',brush:'붓 크기','river-width':'도로/선 폭','process-kind':'과정 종류','process-step':'진행 단계',rotation:'프롭 회전',scale:'프롭 크기',x:'배치 X',z:'배치 Z'}))this.$(id).setAttribute('aria-label',label);"
new4="   for(const [id,label]of Object.entries({width:'가로 칸 수',depth:'세로 칸 수',shape:'땅 모양',terrain:'지형 프리셋',relief:'높이 모양',elevation:'고저차 강도',layout:'길 구성',tool:'편집 도구',brush:'붓 크기','river-width':'도로/선 폭','seafloor-depth':'해저 수심','process-kind':'과정 종류','process-step':'진행 단계',rotation:'프롭 회전',scale:'프롭 크기',x:'배치 X',z:'배치 Z'}))this.$(id).setAttribute('aria-label',label);"
assert old4 in s, 'aria labels'
s=s.replace(old4,new4,1)

old5="   for(const id of ['layer-sea','layer-cave'])this.$(id).addEventListener('change',()=>{this.draw();this.render();});"
new5="""   for(const id of ['layer-sea','layer-cave'])this.$(id).addEventListener('change',()=>{this.draw();this.render();});
   this.$('cave-view').addEventListener('click',safe(()=>{this.previewViewMode=this.previewViewMode==='cave'?'surface':'cave';this.caveStation=0;this.updateCaveButtons();this.render();}));
   this.$('cave-exit').addEventListener('click',safe(()=>{this.previewViewMode='surface';this.updateCaveButtons();this.render();}));
   this.$('cave-prev').addEventListener('click',safe(()=>{if(this.view)this.view.setCaveStation((this.caveStation||0)-1);this.caveStation=this.view?this.view.caveStation:0;this.drawCaveSection();this.updateCaveButtons();}));
   this.$('cave-next').addEventListener('click',safe(()=>{if(this.view)this.view.setCaveStation((this.caveStation||0)+1);this.caveStation=this.view?this.view.caveStation:0;this.drawCaveSection();this.updateCaveButtons();}));"""
assert old5 in s, 'cave listeners'
s=s.replace(old5,new5,1)

open(p,'w',encoding='utf-8').write(s)
print('editor html ok')
