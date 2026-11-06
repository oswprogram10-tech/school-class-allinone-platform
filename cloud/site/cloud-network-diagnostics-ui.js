'use strict';

async function cloudNetworkDiagnosticsPanel(parent, onResult, networkNameField) {
  const box = card(parent, '학교 Wi-Fi · 실제 여러 기기 점검');
  empty(box, '브라우저는 Wi-Fi 이름(SSID)을 읽을 수 없습니다. 선생님이 실제 학교 Wi-Fi 이름을 확인해 적고, 참여 기기도 같은 학교 Wi-Fi에 연결하도록 안내하세요. 앱은 이름·학급·학생 자료를 받지 않지만, 일반 웹 요청 정보는 서비스 접속 로그에 기록될 수 있습니다. 최대 35대가 제한된 상태 확인 요청만 보냅니다.');
  empty(box, '이는 앱 로그인·문항 저장·35명 수업 전체를 인증하는 부하 시험은 아닙니다. 학교 Wi-Fi가 아닌 네트워크에서는 학교망 결과로 기록하지 마세요.');
  empty(box, '시험 결과는 이 화면의 학교망 확인란에 채워집니다. 교사 계정에 남기려면 마지막 단계에서 운영 설정을 저장하세요.');
  const wifiConfirmed = field(box, '교사와 참여 기기가 실제 학교 Wi-Fi에 연결됨을 확인했습니다.', 'networkDiagnosticWifiConfirmed', '', 'checkbox');
  const target = field(box, '이번에 함께 시험할 실제 기기 수 (2~35대)', 'networkDiagnosticTarget', 35, 'number');
  target.min = 2; target.max = 35; target.step = 1;
  const actions = el('div', null, {className:'actions'}); box.append(actions);
  const output = card(box, '점검 상태');
  empty(output, '시험을 만들면 90초 동안 QR 참여를 받고, 정해진 시각에 각 기기가 자동으로 연결 확인을 시작합니다.');
  let run = null, timer = null, closed = false, inviteBox = null;
  const storageKey='thinkgrow.networkDiagnostics';

  function saveRun(){try{if(run)sessionStorage.setItem(storageKey,JSON.stringify(run));}catch{}}
  function clearSavedRun(){try{sessionStorage.removeItem(storageKey);}catch{}}
  function renderInvite(){
    if(!run)return;
    const url=new URL('/network-diagnostic.html',location.origin);
    url.hash=new URLSearchParams({run:run.run_id,token:run.join_token}).toString();
    inviteBox=card(output,'기기 참여 QR');
    empty(inviteBox,`실제 기기에서 현재 학교 Wi-Fi에 연결한 뒤 이 QR을 스캔하세요. 참여 창은 약 90초 후 닫힙니다. 시험 시작 시각: ${new Date(run.start_at).toLocaleTimeString('ko-KR')}`);
    const qr=el('div',null,{className:'network-diagnostic-qr'});inviteBox.append(qr);
    if(typeof QRCode==='function')new QRCode(qr,{text:url.href,width:190,height:190});
    else inviteBox.append(el('a','기기 참여 링크',{href:url.href}));
    inviteBox.append(el('p','QR은 시험 참여만 허용하는 임시 주소입니다. 시험 종료 후 세션을 닫으면 참여 자료가 삭제됩니다.'));
  }

  function summarize(result) {
    const rows = result.reports.filter(item => item.reported);
    const allDone = rows.length === result.participant_count && result.participant_count > 0;
    const failures = rows.reduce((sum, row) => sum + Object.values(row.results).reduce((n, probe) => n + probe.failures, 0), 0);
    const passed = allDone && result.participant_count === result.max_devices && failures === 0;
    const avg = key => {
      const values = rows.flatMap(row => row.results[key].samples_ms);
      return values.length ? (values.reduce((a,b)=>a+b,0) / values.length).toFixed(0) + ' ms' : '—';
    };
    const summary = `실제 참여 ${result.participant_count}/${result.max_devices}대 · 결과 ${rows.length}대 · 실패 요청 ${failures}건 · 평균 응답 /health ${avg('health')}, /ready ${avg('ready')}, API ${avg('api')}`;
    return {passed, allDone, failures, summary, rows};
  }

  function renderStatus(result) {
    output.replaceChildren(el('h2','점검 상태'));
    const info = summarize(result);
    output.append(el('p', `참여 ${result.participant_count}/${result.max_devices}대 · 결과 도착 ${result.reports.filter(x=>x.reported).length}대 · 상태 ${result.state==='waiting'?'QR 참여 대기':result.state==='running'?'점검 진행 중':result.state==='complete'?'점검 완료':'종료'}`, {role:'status'}));
    output.append(el('p', `예정 시작: ${new Date(result.start_at).toLocaleTimeString('ko-KR')} · 세션 만료: ${new Date(result.expires_at).toLocaleTimeString('ko-KR')}`));
    if (result.reports.length) {
      const table = el('table');
      const head = el('tr'); ['기기','종류','결과','연결 실패 수'].forEach(value=>head.append(el('th',value)));
      const thead = el('thead'); thead.append(head); table.append(thead);
      const body = el('tbody');
      result.reports.forEach(row=>{
        const line=el('tr');
        const errors=row.reported?Object.values(row.results).reduce((n,p)=>n+p.failures,0):null;
        [String(row.device),({pc:'PC',phone:'스마트폰',chromebook:'크롬북',tablet:'태블릿',other:'기타'})[row.device_type]||'기타',row.reported?(errors===0?'통과':'확인 필요'):'결과 대기',errors===null?'—':String(errors)].forEach(value=>line.append(el('td',value)));
        body.append(line);
      });
      table.append(body); output.append(table);
    }
    if (info.allDone) {
      output.append(el('p', info.summary));
      output.append(el('p', info.passed
        ? '선택한 수의 실제 기기에서 모든 제한 점검이 응답했습니다. 35대를 선택하고 실제 35대가 모두 참여한 경우에만 이 시험의 35대 동시 연결 확인으로 기록할 수 있습니다.'
        : '시험 결과가 모두 도착했지만 목표 기기 수 미달 또는 연결 실패가 있습니다. 필요한 경우 네트워크 담당자와 확인하고 새 시험을 진행하세요.'));
      onResult?.({status:info.passed?'passed':'needs_attention', tested_devices:result.participant_count, date:new Date().toISOString().slice(0,10), notes:info.summary});
    }
    if(inviteBox)output.append(inviteBox);
  }

  const startButton = button('QR 시험 만들기', async()=>{
    const count=Number(target.value);
    if(!Number.isInteger(count)||count<2||count>35)throw Error('시험 기기 수는 2~35대여야 합니다.');
    if(!networkNameField?.value?.trim())throw Error('먼저 실제 학교 Wi-Fi 표시 이름을 입력해 주세요. 네트워크 비밀번호는 입력하지 않습니다.');
    if(!wifiConfirmed.checked)throw Error('교사와 참여 기기가 실제 학교 Wi-Fi에 연결되었는지 확인한 뒤 체크해 주세요.');
    if(!await appConfirm(`합성 연결 확인 세션을 만들까요? 실제 ${count}대의 기기만 참여할 수 있습니다. 학생 정보나 학급 기록은 사용하지 않습니다.`,{okLabel:'만들기'}))return;
    run=await api('network-test-create',{max_devices:count});
    saveRun();renderInvite();
    startButton.disabled=true;target.disabled=true;closeButton.disabled=false;
    await refresh();timer=setInterval(()=>refresh().catch(error=>{if(!closed)output.append(el('p','상태 갱신 오류: '+error.message));}),3000);
  });
  const closeButton=button('시험 종료 · 결과 삭제',async()=>{
    if(!run||closed)return;
    if(!await appConfirm('이 시험의 임시 참여·측정 결과를 삭제할까요? 교사 운영 설정과 학급 자료는 바뀌지 않습니다.',{okLabel:'삭제',danger:true}))return;
    closed=true;if(timer)clearInterval(timer);
    const deleted=await api('network-test-close',{run_id:run.run_id});
    output.replaceChildren(el('h2','점검 상태'),el('p',`시험 종료 및 임시 결과 ${deleted.deleted_reports}건 삭제 완료`));
    run=null;inviteBox=null;clearSavedRun();startButton.disabled=false;target.disabled=false;closeButton.disabled=true;
  },true);
  closeButton.disabled=true;add(actions,startButton,closeButton);

  try{
    const saved=JSON.parse(sessionStorage.getItem(storageKey)||'null');
    if(saved&&typeof saved.run_id==='string'&&typeof saved.join_token==='string'){
      run=saved;target.disabled=true;startButton.disabled=true;closeButton.disabled=false;renderInvite();
      timer=setInterval(()=>refresh().catch(error=>{if(!closed)output.append(el('p','상태 갱신 오류: '+error.message));}),3000);
      await refresh();
    }
  }catch(error){if(run)output.append(el('p','저장된 시험 상태를 불러오지 못했습니다: '+error.message));}

  async function refresh(){
    if(!run||closed)return;
    const result=await api('network-test-status?run_id='+encodeURIComponent(run.run_id));
    renderStatus(result);
    if(Date.now()>=Date.parse(result.expires_at))output.append(el('p','세션 시간이 끝났습니다. 결과를 확인한 뒤 시험 종료·결과 삭제를 눌러 주세요.'));
  }
}
