'use strict';
const searchParams = new URLSearchParams(window.location.search);
const hashParams = new URLSearchParams(window.location.hash.startsWith('#') ? window.location.hash.slice(1) : window.location.hash);
const targetActivityId = searchParams.get('activity_id') || hashParams.get('activity_id');
const targetGameId = searchParams.get('game_id') || searchParams.get('game') || hashParams.get('game_id') || hashParams.get('game');
const engines = new Set(['alley8', 'donut', 'pico', 'edu-runner-3d']);

async function enterGame(game, verifiedLaunch, message) {
  const gameId = game.id || game.game_id;
  const isEngine = engines.has(gameId) || game.runtime_type === 'engine';

  // 1. Resolve class_id
  let classId = (verifiedLaunch && verifiedLaunch.class_id) || game.class_id;
  if (!classId) {
    try {
      const sRes = await fetch('/api/essay/session', { cache: 'no-store' });
      if (sRes.ok) {
        const sData = await sRes.json();
        classId = sData.class_id;
      }
    } catch (_) {}
  }

  // 2. Resolve room_code
  let roomCode = (verifiedLaunch && verifiedLaunch.room_code) || '';
  if (!roomCode && (classId || isEngine)) {
    const input = window.prompt('선생님이 안내한 4자리 게임 방 코드를 입력하세요:');
    if (!input) return;
    roomCode = input.trim();
    if (!/^[0-9]{4}$/.test(roomCode)) {
      alert('방 코드는 4자리 숫자여야 합니다.');
      return;
    }
  }

  // 3. Authenticate room join
  let joinedCloud = false;
  let isLocalLanFallback = false;
  if (classId && roomCode) {
    try {
      const joinRes = await fetch(`/api/games/${encodeURIComponent(gameId)}/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ class_id: classId, room_code: roomCode }),
      });
      let joinData = {};
      try { joinData = await joinRes.json(); } catch (_) {}

      if (joinRes.status === 404 && !joinData.code) {
        // Pure local LAN server (no Cloud join API): proceed gracefully to local path
        isLocalLanFallback = true;
      } else if (!joinRes.ok) {
        const errMsg = joinData.error || '게임 방 참여에 실패했습니다.';
        alert(`⚠️ 게임 입장 실패: ${errMsg}`);
        if (message) {
          message.textContent = `⚠️ 게임 입장 실패: ${errMsg}`;
          message.style.color = '#dc2626';
        }
        return;
      } else {
        joinedCloud = true;
      }
    } catch (netErr) {
      const errMsg = '게임 서버와 연결할 수 없습니다. 네트워크 상태를 확인하세요.';
      alert(`⚠️ 게임 입장 실패: ${errMsg}`);
      if (message) {
        message.textContent = `⚠️ 게임 입장 실패: ${errMsg}`;
        message.style.color = '#dc2626';
      }
      return;
    }
  }

  // 4. Engine admission ticket
  if (isEngine) {
    if (!classId) {
      alert('엔진 게임 입장을 위한 학급 정보를 확인하지 못했습니다.');
      return;
    }
    try {
      const ticketRes = await fetch(`/api/games/${encodeURIComponent(gameId)}/engine-ticket`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ class_id: classId }),
      });
      let ticketData = {};
      try { ticketData = await ticketRes.json(); } catch (_) {}

      if (!ticketRes.ok) {
        const errMsg = ticketData.error || '게임 엔진 입장권 발급에 실패했습니다.';
        alert(`⚠️ 입장권 발급 실패: ${errMsg}`);
        if (message) {
          message.textContent = `⚠️ 입장권 발급 실패: ${errMsg}`;
          message.style.color = '#dc2626';
        }
        return;
      }

      const url = new URL(ticketData.launch_url, window.location.origin);
      if (url.protocol !== 'https:' && !(window.location.hostname === '127.0.0.1' && url.hostname === '127.0.0.1')) {
        alert('안전한 게임 실행 주소가 아닙니다.');
        return;
      }

      const native = new URLSearchParams();
      if (verifiedLaunch && verifiedLaunch.group_name) {
        native.set('group', verifiedLaunch.group_name);
      }
      if (roomCode) {
        native.set('code', roomCode);
        native.set('room', roomCode);
      }

      const form = document.createElement('form');
      form.method = 'POST';
      form.action = url.href;
      for (const [name, val] of Object.entries({
        token: ticketData.token,
        native_query: native.toString(),
      })) {
        const input = document.createElement('input');
        input.type = 'hidden';
        input.name = name;
        input.value = val;
        form.append(input);
      }
      document.body.append(form);
      form.submit();
      return;
    } catch (ticketErr) {
      alert(`⚠️ 엔진 실행 오류: ${ticketErr.message}`);
      return;
    }
  }

  // 4b. Server game admission ticket
  if (game.runtime_type === 'server') {
    if (!classId) {
      alert('서버형 게임 입장을 위한 학급 정보를 확인하지 못했습니다.');
      return;
    }
    try {
      const ticketRes = await fetch('/api/games/server-sessions/ticket', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ game_id: gameId, class_id: classId, room_code: roomCode, version: game.version }),
      });
      let ticketData = {};
      try { ticketData = await ticketRes.json(); } catch (_) {}
      if (!ticketRes.ok || !ticketData.ticket) {
        const errMsg = ticketData.error || '서버형 게임 입장권 발급에 실패했습니다.';
        alert(`⚠️ 입장권 발급 실패: ${errMsg}`);
        if (message) {
          message.textContent = `⚠️ 입장권 발급 실패: ${errMsg}`;
          message.style.color = '#dc2626';
        }
        return;
      }
      // Same one-time handoff as the QR entry (cloud/site/game-entry.js): the ticket goes through
      // sessionStorage, never the address bar; game-server-entry.html reads only this key.
      try {
        sessionStorage.setItem('thinkgrow.serverGameTicket', JSON.stringify({ticket: ticketData.ticket, game_id: gameId, class_id: classId}));
      } catch (_) {
        alert('⚠️ 브라우저 저장소를 사용할 수 없어 게임 입장권을 전달하지 못했습니다.');
        return;
      }
      window.location.replace('/game-server-entry.html');
      return;
    } catch (serverErr) {
      alert(`⚠️ 서버형 게임 실행 오류: ${serverErr.message}`);
      return;
    }
  }

  // 5. Standard navigation
  if (classId && !joinedCloud && !isLocalLanFallback) {
    const errMsg = '학급 게임 룸에 입장하지 못했습니다. 다시 시도해 주세요.';
    alert(`⚠️ 게임 입장 실패: ${errMsg}`);
    if (message) {
      message.textContent = `⚠️ 게임 입장 실패: ${errMsg}`;
      message.style.color = '#dc2626';
    }
    return;
  }

  if (game.path) {
    window.location.href = game.path;
  }
}

async function loadClassGames() {
  const list = document.getElementById('classGames'), message = document.getElementById('gameMessage');
  list.replaceChildren();

  let verifiedLaunch = null;
  let verificationError = null;

  // 1. If activity_id is provided, verify on server before trusting query params
  if (targetActivityId) {
    try {
      const q = new URLSearchParams({ activity_id: targetActivityId });
      if (targetGameId) q.set('game_id', targetGameId);
      const vRes = await fetch(`/api/inquiry/game-launch?${q.toString()}`, { cache: 'no-store' });
      const vData = await vRes.json();
      if (!vRes.ok) {
        throw new Error(vData.error || '모둠 미션 연계 검증에 실패했습니다.');
      }
      verifiedLaunch = vData;
    } catch (err) {
      verificationError = err.message;
    }
  }

  // 2. Fetch participation list of active games
  try {
    const response = await fetch('/api/games/participation', { cache: 'no-store' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '게임 목록을 불러오지 못했습니다.');

    const activeGameId = verifiedLaunch ? verifiedLaunch.game_id : targetGameId;
    let matchedGame = false;

    for (const game of (data.games || [])) {
      const card = document.createElement('p');
      const link = document.createElement('a');

      const isTarget = activeGameId && !verificationError && (
        game.id === activeGameId ||
        (game.game_id && game.game_id === activeGameId) ||
        (game.path && game.path.includes(activeGameId))
      );

      if (isTarget) {
        matchedGame = true;
        card.style.border = '2px solid #1E6B4B';
        card.style.background = '#f0fdf4';
        card.style.borderRadius = '8px';
        card.style.padding = '8px 12px';
      }

      link.href = game.path || '#';
      link.addEventListener('click', (e) => {
        e.preventDefault();
        enterGame(game, verifiedLaunch, message);
      });
      const groupLabel = verifiedLaunch ? `[${verifiedLaunch.group_name || '우리 모둠'} 협력 미션] ` : '';
      link.textContent = (isTarget ? `🌟 ${groupLabel}` : '') + game.title + ' · ' + game.mode;
      if (isTarget) {
        link.style.fontWeight = 'bold';
        link.style.color = '#1E6B4B';
      }
      card.append(link);
      if (isTarget && verifiedLaunch?.room_code) {
        const rcSpan = document.createElement('span');
        rcSpan.style.cssText = 'font-size:12px;color:#166534;margin-left:8px;font-weight:normal;';
        rcSpan.textContent = `(방 코드: ${verifiedLaunch.room_code})`;
        card.append(rcSpan);
      }
      list.append(card);
    }

    if (verificationError) {
      message.textContent = `⚠️ 탐구실 모둠 연계 실패: ${verificationError}`;
      message.style.color = '#dc2626';
      message.style.fontWeight = 'bold';
    } else if (verifiedLaunch) {
      if (matchedGame) {
        message.textContent = `🎯 [${verifiedLaunch.group_name || '우리 모둠'}] 모둠 연계 게임이 확인되었습니다. (${verifiedLaunch.room_notice || '학급 공용 게임 방에 모둠으로 협력 참여'})`;
        message.style.color = '#1E6B4B';
        message.style.fontWeight = 'bold';
      } else {
        message.textContent = `⚠️ 선생님이 아직 [${verifiedLaunch.game_title || verifiedLaunch.game_id}] 게임 방을 열지 않았습니다. 선생님이 게임을 시작하면 새로고침하세요.`;
        message.style.color = '#d97706';
        message.style.fontWeight = 'bold';
      }
    } else {
      message.textContent = data.games?.length ? '참여할 게임을 선택하세요.' : '지금 참여 가능한 게임이 없습니다. 선생님께 확인하세요.';
      message.style.color = '';
      message.style.fontWeight = 'normal';
    }
  } catch (error) {
    message.textContent = error.message || '게임 목록을 확인하지 못했습니다.';
    message.style.color = '#dc2626';
  }
}

document.getElementById('refreshGames').addEventListener('click', loadClassGames);
loadClassGames();
