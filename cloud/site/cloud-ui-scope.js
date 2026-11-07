'use strict';
// Cloud only: load cloud-learning-ui.js after the LAN modules, then this file.
window.THINK_GROW_CLOUD = true;
const pictureLogin=document.getElementById('picture-login');
if(pictureLogin&&document.body?.dataset?.role==='student')pictureLogin.hidden=false;
if(typeof initClassSignin==='function'){try{initClassSignin();}catch(error){console.warn('class sign-in unavailable',error);}}
operationsView=async function(parent,groups){
 if(typeof CloudLearningUI!=='undefined')return CloudLearningUI.operationsView(parent,groups);
 const box=card(parent,'온라인 학습 도구를 불러오지 못했습니다.');
 box.append(el('p','화면을 새로고침해 주세요. 계속되면 담당자에게 문의해 주세요.'));
};
studentPrivacyView=async function(parent){
 if(typeof CloudLearningUI!=='undefined')return CloudLearningUI.studentPrivacyView(parent);
 const box=card(parent,'개인정보 안내');
 box.append(el('p','요청 화면을 불러오지 못했습니다. 선생님에게 문의해 주세요.'));
 box.append(button('과제 목록',()=>render(),true));
};
