// 학생용 페이지 클라이언트 로직
document.addEventListener('DOMContentLoaded', () => {
  const socket = io({ path: '/vote/socket.io' });

  let verifiedCode = null;
  let currentPoll = null;
  let selectedOptionIds = new Set();

  // DOM 요소들
  const pinCard = document.getElementById('pinCard');
  const inputPinCode = document.getElementById('inputPinCode');
  const btnVerifyPin = document.getElementById('btnVerifyPin');
  const pinErrorMessage = document.getElementById('pinErrorMessage');

  const voteCard = document.getElementById('voteCard');
  const voterPollTitle = document.getElementById('voterPollTitle');
  const voterPollDesc = document.getElementById('voterPollDesc');
  const closedNotice = document.getElementById('closedNotice');
  const choicesList = document.getElementById('choicesList');
  const btnSubmitVote = document.getElementById('btnSubmitVote');

  const completedCard = document.getElementById('completedCard');
  const studentConnStatus = document.getElementById('studentConnStatus');

  // 소켓 연결 상태
  socket.on('connect', () => {
    studentConnStatus.style.background = '#ecfdf5';
    studentConnStatus.style.color = '#065f46';
    if (verifiedCode) {
      socket.emit('voter:join', { joinCode: verifiedCode });
    }
  });

  socket.on('disconnect', () => {
    studentConnStatus.style.background = '#fef2f2';
    studentConnStatus.style.color = '#991b1b';
  });

  // 익명 토큰
  function getVoterToken(pollId) {
    let token = localStorage.getItem(`voter_token_${pollId}`);
    if (!token) {
      token = 'student_' + Math.random().toString(36).substring(2) + Date.now().toString(36);
      localStorage.setItem(`voter_token_${pollId}`, token);
    }
    return token;
  }

  function hasVoted(pollId) {
    return localStorage.getItem(`has_voted_${pollId}`) === 'true';
  }

  function setVoted(pollId) {
    localStorage.setItem(`has_voted_${pollId}`, 'true');
  }

  // 초기 진입: URL에 ?code= 가 있는지 확인 (QR코드 스캔의 경우)
  const urlParams = new URLSearchParams(window.location.search);
  const codeParam = urlParams.get('code');

  if (codeParam && codeParam.trim().length === 6) {
    verifyAndEnter(codeParam.trim());
  } else {
    // 직접 URL을 입력하고 들어온 경우 -> 6자리 PIN 입력창 표시
    showPinCard();
  }

  function showPinCard() {
    pinCard.style.display = 'block';
    voteCard.style.display = 'none';
    completedCard.style.display = 'none';
    inputPinCode.focus();
  }

  // 6자리 입력 검증 함수
  async function verifyAndEnter(code) {
    pinErrorMessage.style.display = 'none';
    btnVerifyPin.disabled = true;
    btnVerifyPin.textContent = '확인 중...';

    try {
      const res = await fetch('/vote/api/verify-code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code })
      });
      const data = await res.json();

      if (data.success) {
        verifiedCode = code;
        socket.emit('voter:join', { joinCode: code });
        handlePollData(data.poll);
      } else {
        showPinError(data.message || '코드가 올바르지 않습니다.');
      }
    } catch (e) {
      showPinError('서버에 연결할 수 없습니다. 다시 시도해주세요.');
    } finally {
      btnVerifyPin.disabled = false;
      btnVerifyPin.textContent = '입장하기';
    }
  }

  function showPinError(msg) {
    showPinCard();
    pinErrorMessage.textContent = msg;
    pinErrorMessage.style.display = 'block';
    inputPinCode.value = '';
    inputPinCode.focus();
  }

  // [입장하기] 버튼 클릭
  btnVerifyPin.addEventListener('click', () => {
    const code = inputPinCode.value.trim();
    if (code.length !== 6) {
      showPinError('6자리 숫자를 정확히 입력해주세요.');
      return;
    }
    verifyAndEnter(code);
  });

  // 엔터 키 지원
  inputPinCode.addEventListener('keyup', (e) => {
    if (e.key === 'Enter') {
      btnVerifyPin.click();
    }
  });

  // 투표 데이터 수신 및 렌더링
  function handlePollData(poll) {
    currentPoll = poll;

    // 이미 투표 완료한 학생인지 체크
    if (hasVoted(poll.id)) {
      showCompletedCard();
      return;
    }

    pinCard.style.display = 'none';
    completedCard.style.display = 'none';
    voteCard.style.display = 'block';

    voterPollTitle.textContent = poll.title;
    voterPollDesc.textContent = poll.description || (poll.allowMultiple ? '복수 선택 가능' : '1개 항목을 선택해주세요');

    if (poll.status === 'closed') {
      closedNotice.style.display = 'block';
      btnSubmitVote.disabled = true;
    } else {
      closedNotice.style.display = 'none';
      checkSubmitButtonState();
    }

    renderChoices(poll);
  }

  // 실시간 투표 갱신 수신 (소켓)
  socket.on('poll:state', (poll) => {
    if (verifiedCode) {
      handlePollData(poll);
    }
  });

  socket.on('poll:updated', (poll) => {
    if (verifiedCode && poll.showResultsToStudents) {
      handlePollData(poll);
    }
  });

  socket.on('poll:closed', (poll) => {
    if (verifiedCode) {
      closedNotice.style.display = 'block';
      btnSubmitVote.disabled = true;
    }
  });

  socket.on('poll:reopened', (poll) => {
    if (verifiedCode) {
      closedNotice.style.display = 'none';
      checkSubmitButtonState();
    }
  });

  function renderChoices(poll) {
    choicesList.innerHTML = '';
    selectedOptionIds.clear();
    btnSubmitVote.disabled = true;

    poll.options.forEach((opt) => {
      const item = document.createElement('div');
      item.className = 'vote-choice-item';
      item.dataset.id = opt.id;
      item.innerHTML = `
        <div class="vote-choice-radio"></div>
        <div class="vote-choice-text">${escapeHtml(opt.text)}</div>
      `;

      item.addEventListener('click', () => {
        if (poll.status === 'closed') return;

        if (poll.allowMultiple) {
          if (selectedOptionIds.has(opt.id)) {
            selectedOptionIds.delete(opt.id);
            item.classList.remove('selected');
          } else {
            selectedOptionIds.add(opt.id);
            item.classList.add('selected');
          }
        } else {
          choicesList.querySelectorAll('.vote-choice-item').forEach(el => el.classList.remove('selected'));
          selectedOptionIds.clear();
          selectedOptionIds.add(opt.id);
          item.classList.add('selected');
        }

        checkSubmitButtonState();
      });

      choicesList.appendChild(item);
    });
  }

  function checkSubmitButtonState() {
    if (!currentPoll || currentPoll.status === 'closed') {
      btnSubmitVote.disabled = true;
      return;
    }
    btnSubmitVote.disabled = selectedOptionIds.size === 0;
  }

  // 투표 제출
  btnSubmitVote.addEventListener('click', () => {
    if (!currentPoll || currentPoll.status === 'closed' || selectedOptionIds.size === 0) return;

    btnSubmitVote.disabled = true;
    btnSubmitVote.textContent = '익명 투표 전송 중...';

    const token = getVoterToken(currentPoll.id);

    socket.emit('voter:submit', {
      token,
      joinCode: verifiedCode,
      selectedOptionIds: Array.from(selectedOptionIds)
    }, (res) => {
      if (res && res.success) {
        setVoted(currentPoll.id);
        showCompletedCard();
      } else {
        alert(res?.message || '투표 제출 중 문제가 발생했습니다.');
        btnSubmitVote.disabled = false;
        btnSubmitVote.textContent = '익명 투표 제출하기';
      }
    });
  });

  function showCompletedCard() {
    pinCard.style.display = 'none';
    voteCard.style.display = 'none';
    completedCard.style.display = 'block';
  }

  function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/[&<>'"]/g,
      tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag)
    );
  }
});
