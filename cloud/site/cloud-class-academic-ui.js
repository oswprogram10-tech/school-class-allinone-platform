'use strict';
(() => {
  if (typeof classView !== 'function') return;
  const base = classView;
  classView = async function academicClassView(parent) {
    await base(parent);
    const room = classes.find(item => item.id === classId);
    if (!room || room.owner === false) return;
    const box = card(parent, room.name + ' · 학교급·학년·학기');
    parent.prepend(box);
    box.append(el('p', room.academic_revision ? '교사가 확인해 저장한 학년 정보입니다.' : '학년 정보 미확인 · 학교급·학년·학기를 선택하고 저장해 주세요.'));
    box.append(el('p', '대표 교사가 직접 관리합니다. 초6 진학 준비는 초6 2학기 또는 중1 1학기로 확인된 본인 학급 학생만 연결합니다. 진급하거나 학기가 바뀌면 다시 확인해 주세요.'));
    const level = field(box, '학교급', 'academicSchoolLevel', '', 'select');
    option(level, '', '선택해 주세요'); option(level, 'elementary', '초등학교'); option(level, 'middle', '중학교');
    level.value = room.school_level || '';
    const year = field(box, '학년도', 'academicYear', room.academic_year || new Date().getFullYear(), 'number');
    year.min = '2000'; year.max = '2100';
    const grade = field(box, '학년', 'academicGrade', room.grade_level || '', 'number'); grade.min = '1';
    // 중학교 is kept only for the 중1 1학기 transition roster (B22), so its grades stop at 3.
    const fitGrade = () => {
      grade.max = level.value === 'middle' ? '3' : '6';
      if (Number(grade.value) > Number(grade.max)) grade.value = '';
    };
    fitGrade();
    level.addEventListener('change', fitGrade);
    const term = field(box, '학기', 'academicTerm', '', 'select');
    option(term, '', '선택해 주세요'); option(term, '1', '1학기'); option(term, '2', '2학기'); term.value = String(room.term || '');
    box.append(button('학년 정보 저장', async () => {
      try {
        await api('class-academic-profile', {class_id: room.id, school_level: level.value,
          academic_year: Number(year.value), grade_level: Number(grade.value), term: Number(term.value),
          expected_revision: room.academic_revision || 0});
        await refresh(); await render('classes'); notice('학급의 학년 정보를 저장했습니다.');
      } catch (error) { notice(error.message); }
    }));
    // MENU-M12: term start/end dates live in the calendar's 학사 일정; nothing is copied between them.
    box.append(el('p', "학기 시작·끝 날짜는 수업 → 시간표·달력의 '학사 일정'에서 넣습니다."));
    box.append(el('p', '여기서 학기를 바꿔도 달력의 날짜는 저절로 바뀌지 않습니다.'));
    box.append(button('시간표·달력 열기', () => render('calendar'), true));
  };
})();
