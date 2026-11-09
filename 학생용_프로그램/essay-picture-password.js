'use strict';
// Student picture-password settings screen. essay.js keeps the public entry
// point studentPicturePasswordView() and delegates here after the navigation
// lifecycle has settled the previous view. The screen receives only what it
// uses (API, notices, the way home and shared UI primitives) and returns
// {dispose, ready}: dispose() keeps late status/catalog responses from
// touching a view the user has already left.
function mountPicturePasswordScreen(parent, {api, notice, showError, goHome, ui}){
  const {el, button, card, renderPictureButtons} = ui;
  let disposed=false;
  const box=card(parent,'그림 비밀번호');
  const statusLine=el('p','설정 상태를 확인하는 중이에요.',{className:'muted'});
  statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
  const codeInput=el('input',null,{type:'password',autocomplete:'current-password',inputMode:'numeric',maxLength:6,className:'picture-code'});
  const codeLabel=el('label',null,{className:'picture-code-label'});codeLabel.append(el('span','현재 숫자 접속 코드 (6자리)'),codeInput);
  const grid=el('div',null,{className:'picture-catalog',role:'group',ariaLabel:'그림 비밀번호 선택'});
  const selectedLine=el('p','그림을 5개 순서대로 골라 주세요.',{className:'muted'});
  selectedLine.setAttribute('role','status');selectedLine.setAttribute('aria-live','polite');
  const saveButton=button('그림 비밀번호 저장',()=>apply('set'),true);
  const disableButton=button('그림 비밀번호 끄기',()=>apply('disable'),true);
  box.append(
    el('p','학생 ID와 함께 쓰는 선택 로그인 방법입니다. 숫자 접속 코드는 항상 그대로 사용할 수 있고, 그림을 잊거나 바꿀 때는 숫자 접속 코드로 복구합니다. 그림은 정해진 16개 목록에서만 고르며 사진·카메라·얼굴 인식은 사용하지 않습니다.',{className:'muted'}),
    statusLine,
    el('p','QR 입장 카드는 로그인 화면을 여는 데만 쓰이며, 그림 비밀번호만으로 입장하거나 제출하지 않습니다.',{className:'muted'}),
    codeLabel,grid,selectedLine,saveButton,disableButton,
    button('과제 목록으로',goHome));
  let catalog=null,sequence=[],labels=new Map(),enabled=false,length=5,busy=false;
  const summary=()=>sequence.map(id=>labels.get(id)||id).join(' → ');
  function describe(){
    if(!sequence.length)selectedLine.textContent='그림을 '+length+'개 순서대로 골라 주세요.';
    else if(sequence.length<length)selectedLine.textContent=summary()+' · '+(length-sequence.length)+'개 더 골라 주세요.';
    else selectedLine.textContent=summary()+' · 저장 버튼을 누르면 이 순서로 설정합니다.';
  }
  function sync(){
    for(const item of grid.children){
      const id=item?.dataset?.iconId;
      if(id)item.setAttribute('aria-pressed',sequence.includes(id)?'true':'false');
    }
  }
  function clearSelection(){sequence=[];sync();describe();}
  function tap(id){
    if(busy||!labels.has(id))return;
    if(sequence.length>=length){selectedLine.textContent='그림을 모두 골랐습니다. 선택을 지우고 다시 골라 주세요.';return;}
    sequence.push(id);sync();describe();
  }
  function showStatus(data){
    enabled=Boolean(data?.enabled);
    length=Number(data?.length)||5;
    statusLine.textContent=enabled
      ?'그림 비밀번호를 사용 중입니다. 그림 '+length+'개 순서 · 목록 버전 '+Number(data?.catalog_version||1)+' · 숫자 접속 코드도 계속 사용할 수 있습니다.'
      :'그림 비밀번호를 사용하지 않습니다. 숫자 접속 코드로 로그인할 수 있습니다.';
    saveButton.textContent=enabled?'그림 비밀번호 변경':'그림 비밀번호 설정';
    disableButton.disabled=!enabled;
    disableButton.hidden=!enabled;
    describe();
  }
  async function loadStatus(){
    try{const data=await api('picture-password',{action:'status'});if(!disposed)showStatus(data);}
    catch(error){if(disposed)return;statusLine.textContent='설정 상태를 확인하지 못했습니다. '+error.message;statusLine.className='error';}
  }
  async function loadCatalog(){
    try{
      const loaded=await api('picture-catalog');if(disposed)return;
      catalog=loaded;labels=new Map();
      (catalog.icons||[]).forEach(icon=>labels.set(icon.id,icon.label||icon.id));
      length=Number(catalog.length)||5;
      renderPictureButtons(grid,catalog,tap);describe();
    }catch(error){
      if(disposed)return;
      grid.replaceChildren(el('p','그림 목록을 불러오지 못했습니다. '+error.message,{className:'error'}));
    }
  }
  async function apply(action){
    if(busy)return;
    const password=(codeInput.value||'').trim();
    if(!password){showError(new Error('현재 숫자 접속 코드를 입력해 주세요.'));codeInput.focus?.();return;}
    if(action==='set'&&sequence.length!==length){showError(new Error('그림을 '+length+'개 순서대로 골라 주세요.'));return;}
    busy=true;saveButton.disabled=true;disableButton.disabled=true;
    try{
      const result=await api('picture-password',action==='set'?{action,password,sequence:sequence.slice()}:{action,password});
      codeInput.value='';clearSelection();showStatus(result);
      notice(action==='set'?'그림 비밀번호를 저장했습니다. 숫자 접속 코드 로그인도 그대로 사용할 수 있습니다.':'그림 비밀번호를 껐습니다. 숫자 접속 코드로 계속 로그인할 수 있습니다.');
    }catch(error){showError(error);}
    finally{busy=false;saveButton.disabled=false;disableButton.disabled=!enabled;}
  }
  return {dispose(){disposed=true;}, ready:Promise.all([loadStatus(),loadCatalog()])};
}
