'use strict';
function cloudApprovalFields(parent, setup) {
  const box=card(parent,'온라인 사용에 필요한 학교 확인');
  const info=setup.cloud, saved=setup.cloud_approvals||{};
  empty(box,'학습자료 저장 위치: '+info.storage_location+' · 인증: '+info.auth_location+' · 웹 화면 배포: '+info.hosting_location);
  empty(box,'학교에서 확인한 내용을 이 계정에 기록하세요. 입력은 기관의 실제 승인 절차를 대신하지 않습니다. 미확인·불허 상태도 저장할 수 있으며 그동안 학생 자료 이용은 제한됩니다.');
  const fields={};
  [['school_processing','이 서비스에서 학급·학생 자료를 처리하는 것'],
   ['overseas_storage','학생 자료의 미국 저장과 Firebase 인증·CDN 이용'],
   ['public_endpoint','인터넷에서 접속 가능한 서비스 이용 (자료는 앱 로그인·권한으로 보호)']].forEach(([key,label])=>{
    const input=field(box,label,key,'','select');
    [['pending','아직 확인하지 않음'],['approved','학교에서 필요한 확인·승인을 마침'],['denied','현재 허용되지 않음']].forEach(([value,text])=>option(input,value,text));
    input.value=saved[key]||'pending';fields[key]=input;
  });
  fields.approver=field(box,'학교 확인 담당자 또는 담당 역할','schoolApprover',saved.approver||'');fields.approver.maxLength=200;
  fields.reference=field(box,'확인일·승인 문서 번호 또는 확인 근거 (비밀·학생정보 제외)','schoolReference',saved.reference||'','textarea');fields.reference.maxLength=2000;
  empty(box,'서버 결제·저장 위치는 서비스 운영자가 관리합니다. 이 화면에서 입력한 개인 정책이 전체 서버 설정이나 다른 교사의 정책을 바꾸지 않습니다.');
  return ()=>Object.fromEntries(Object.entries(fields).map(([key,input])=>[key,input.value]));
}
