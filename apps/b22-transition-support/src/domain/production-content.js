// General classroom activities. These are editable teaching examples, not a school's official guidance.
const activities = [
  {id:'b22-prepare-routine-v1', period:'ELEM_6_TERM_2', type:'checklist', title:'스스로 준비하는 연습',
    description:'선생님과 상황에 맞게 실천해 보는 생활 준비 활동입니다.',
    checklist_items:[{item_id:'plan',label:'다음 날 준비할 일을 정리했어요.'},{item_id:'materials',label:'시간표와 안내를 보고 준비물을 확인했어요.'},{item_id:'ask',label:'궁금한 점을 선생님께 물어봤어요.'}]},
  {id:'b22-prepare-questions-v1', period:'ELEM_6_TERM_2', type:'question_activity', title:'중학교 생활에 대해 질문하기',
    description:'학교에 따라 다른 내용은 담당 선생님과 학교의 실제 안내를 확인해요.',
    checklist_items:[{item_id:'question',label:'궁금한 학교생활 질문을 하나 골랐어요.'},{item_id:'source',label:'어디에서 안내를 확인할지 알아봤어요.'}]},
  {id:'b22-adapt-routine-v1', period:'MID_1_TERM_1', type:'checklist', title:'새로운 학교생활 익히기',
    description:'다른 친구와 비교하지 않고 나에게 필요한 도움과 준비를 확인해요.',
    checklist_items:[{item_id:'timetable',label:'내 시간표와 교실 이동 안내를 확인했어요.'},{item_id:'tasks',label:'준비물과 과제의 마감일을 정리했어요.'},{item_id:'help',label:'도움이 필요할 때 찾아갈 선생님을 알아봤어요.'}]},
  {id:'b22-adapt-reflection-v1', period:'MID_1_TERM_1', type:'reflection', title:'내가 해낸 작은 변화',
    description:'오늘 시도한 일을 떠올려 봐요. 이름·전화번호·건강 정보 같은 개인적인 내용은 쓰지 않아요.',
    checklist_items:[{item_id:'try',label:'새롭게 시도한 일을 한 가지 떠올렸어요.'},{item_id:'next',label:'다음에 실천할 작은 일을 정했어요.'}]}
];
const commonGuide = {id:'b22-common-v1', title:'중학교 생활 준비 · 공통 활동 안내',
  summary:'생각쑥쑥에서 제공하는 일반적인 준비 활동 예시입니다. 학교의 공식 안내가 아니며, 실제 일정·규칙·준비물은 담당 선생님과 해당 학교의 안내를 확인해 주세요.',
  sections:[{title:'미리 확인해요',items:['학교의 실제 안내를 확인할 방법을 알아봐요.','새로운 생활에 대해 궁금한 점을 선생님께 질문해요.']},
    {title:'나의 속도로 연습해요',items:['해야 할 일과 준비물을 적고 하나씩 확인해요.','어려움이 있으면 혼자 해결하려 하지 말고 담당 선생님께 도움을 요청해요.']} ]};
module.exports = {activities, commonGuide};
