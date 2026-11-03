/**
 * 『8번 골목』 (The 8th Alley) - 학생용 3D 무봉제 보행 루프 클라이언트
 * Three.js (WebGL) + Web Audio API + WebSocket
 */

(function () {
  'use strict';

  // --- 튜토리얼 퀴즈 (0번 골목 전용) ---
  const TUTORIAL_QUIZ = {
    id: 0,
    subject: "튜토리얼",
    question: "골목길에 오신 것을 환영합니다! 알림판 문제가 맞으면 앞(직진 ⬆), 틀리면 뒤(유턴 ⬇)로 걷습니다. 1번 골목으로 출발하려면 앞으로 직진하세요!",
    answer: "O",
    explanation: "0번 골목은 게임 방법을 배우는 튜토리얼입니다. 알림판의 설명이 맞을 때는 앞(직진), 틀릴 때는 뒤(유턴)로 이동합니다. 앞으로 직진하여 1번 골목으로 이동하세요!"
  };

  // --- 기본 퀴즈 데이터 (1번~8번 골목) ---
  const DEFAULT_QUIZ_DATA = [
    {
      "id": 1,
      "subject": "생활안전",
      "question": "횡단보도의 초록불이 깜빡일 때는 지금 바로 뛰어 건너야 한다.",
      "answer": "X",
      "explanation": "초록불이 깜빡일 때는 무리하게 건너지 말고, 다음 보행 신호를 안전선 뒤에서 기다려야 해요."
    },
    {
      "id": 2,
      "subject": "과학",
      "question": "식물은 햇빛을 받아 잎에서 스스로 영양분을 만든다.",
      "answer": "O",
      "explanation": "식물은 잎 속의 엽록체에서 햇빛, 물, 이산화탄소를 이용해 광합성을 하여 양분을 만듭니다."
    },
    {
      "id": 3,
      "subject": "수학",
      "question": "직사각형의 네 각의 크기의 합은 180도이다.",
      "answer": "X",
      "explanation": "직사각형의 네 각은 모두 90도(직각)이므로, 90° × 4 = 360도입니다. (180도는 삼각형의 세 각의 합)"
    },
    {
      "id": 4,
      "subject": "사회",
      "question": "소방서는 우리 고장의 안전을 지켜주는 공공기관이다.",
      "answer": "O",
      "explanation": "소방서, 경찰서, 주민센터, 보건소 등은 주민들의 생활과 안전을 돕기 위해 세워진 공공기관입니다."
    },
    {
      "id": 5,
      "subject": "환경",
      "question": "투명 페트병은 비닐 라벨을 떼지 않고 그대로 분리배출해야 한다.",
      "answer": "X",
      "explanation": "투명 페트병은 내용물을 비우고 라벨 비닐을 깨끗이 떼어낸 뒤, 압착하여 따로 배출해야 재활용이 가능합니다."
    },
    {
      "id": 6,
      "subject": "국어",
      "question": "'감기 빨리 낳으세요'와 '나으세요' 중 맞는 표현은 '나으세요'이다.",
      "answer": "O",
      "explanation": "병이나 상처가 치료되는 것은 '낫다(나으세요)'이며, 아기나 알을 몸 밖으로 내보내는 것은 '낳다'입니다."
    },
    {
      "id": 7,
      "subject": "디지털",
      "question": "온라인 게임 채팅창에 내 전화번호나 집 주소를 알려주어도 안전하다.",
      "answer": "X",
      "explanation": "이름, 전화번호, 집 주소, 학교 등 개인정보는 온라인상에서 낯선 사람에게 절대 공개하면 안 됩니다."
    },
    {
      "id": 8,
      "subject": "상식",
      "question": "대한민국 국기(태극기)의 네 모서리 괘는 '건·곤·감·리'이다.",
      "answer": "O",
      "explanation": "태극기의 네 모서리 괘는 하늘(건), 땅(곤), 달과 물(감), 해와 불(리)을 상징하는 '건·곤·감·리'입니다."
    }
  ];

  let quizList = JSON.parse(JSON.stringify(DEFAULT_QUIZ_DATA));

  // --- WebSocket 교사 서버 연동 ---
  let wsClient = null;
  let sessionId = null;
  let playerName = '익명';
  let attemptsForServer = 0;
  let isServerOnline = false;

  function checkTeacherServer() {
    const targetHost = (location.port === '8080') ? location.host : (location.hostname + ':8080');
    const url = `${location.protocol}//${targetHost}/api/status`;

    fetch(url, { method: 'GET', mode: 'cors' })
      .then(res => res.json())
      .then(data => {
        if (data && data.status === 'online') {
          isServerOnline = true;
          const dot = document.getElementById('server-status-dot');
          const pill = document.getElementById('server-status-pill');
          const txt = document.getElementById('server-status-text');
          const btn = document.getElementById('btn-enter');
          if (dot) dot.style.background = '#10b981';
          if (pill) pill.style.borderColor = '#10b981';
          if (txt) txt.textContent = `🟢 선생님 게임 서버 실행 중 (Port 8080)`;
          if (btn && btn.disabled && !sessionId) {
            btn.disabled = false;
            btn.textContent = '🚪 골목길 입장하기';
            btn.style.background = '#0984e3';
            btn.style.cursor = 'pointer';
          }
        }
      })
      .catch(() => {
        isServerOnline = false;
        const dot = document.getElementById('server-status-dot');
        const pill = document.getElementById('server-status-pill');
        const txt = document.getElementById('server-status-text');
        const btn = document.getElementById('btn-enter');
        if (dot) dot.style.background = '#e74c3c';
        if (pill) pill.style.borderColor = '#e74c3c';
        if (txt) txt.textContent = '🔴 선생님 게임 서버 미실행 (오프라인)';
        if (btn && !sessionId) {
          btn.disabled = true;
          btn.textContent = '🔒 교사가 서버를 시작할 때까지 대기 중';
          btn.style.background = '#636e72';
          btn.style.cursor = 'not-allowed';
        }
      });
  }

  function wsConnect(roomCode, name, onOk, onFail) {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const targetHost = (location.port === '8080') ? location.host : (location.hostname + ':8080');
    try {
      wsClient = new WebSocket(proto + '//' + targetHost + '/ws/student');
    } catch(e) {
      if (typeof onFail === 'function') onFail('WebSocket 연결에 실패했습니다.');
      return;
    }

    wsClient.onopen = function() {
      wsClient.send(JSON.stringify({ type: 'student_join', roomCode: roomCode, name: name }));
    };

    wsClient.onmessage = function(e) {
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }
      if (msg.type === 'join_ok') {
        sessionId = msg.sessionId;
        if (msg.quizData && msg.quizData.length > 0) {
          quizList = msg.quizData;
          if (window._game) window._game.updateQuizDisplays();
        }
        if (msg.progress && window._game) window._game.restoreProgress(msg.progress);
        if (typeof onOk === 'function') onOk();
      } else if (msg.type === 'join_error') {
        if (typeof onFail === 'function') onFail(msg.reason || '룸 코드가 올바르지 않습니다.');
      } else if (msg.type === 'quiz_update') {
        if (msg.quizData && msg.quizData.length > 0) {
          quizList = msg.quizData;
          if (window._game) window._game.updateQuizDisplays();
        }
      } else if (msg.type === 'session_ended') {
        if (document.pointerLockElement) document.exitPointerLock();
        const endModal = document.getElementById('session-ended-modal');
        if (endModal) endModal.style.display = 'flex';
      }
    };

    wsClient.onerror = function() {
      if (!sessionId && typeof onFail === 'function') {
        onFail('교사 서버(Port 8080)에 연결할 수 없습니다. 교사가 서버를 실행 중인지 확인하세요.');
      }
    };

    wsClient.onclose = function() {
      if (sessionId) {
        if (document.pointerLockElement) document.exitPointerLock();
        const endModal = document.getElementById('session-ended-modal');
        if (endModal) endModal.style.display = 'flex';
      }
    };
  }

  function wsReport(stage, status, wrongQuestion) {
    if (!wsClient || wsClient.readyState !== WebSocket.OPEN) return;
    if (window._game) window._game.sessionStatus = status || window._game.sessionStatus;
    const data = { type: 'progress_update', stage: stage, status: status, attempts: attemptsForServer };
    if (wrongQuestion !== undefined && wrongQuestion !== null) data.wrongQuestion = wrongQuestion;
    try { wsClient.send(JSON.stringify(data)); } catch(e) {}
  }

  // --- 사운드 시스템 (Web Audio API) ---
  class SoundManager {
    constructor() {
      this.ctx = null;
      this.muted = false;
      this.ambientNode = null;
    }

    init() {
      if (!this.ctx) {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        this.ctx = new AudioContext();
        this.startAmbience();
      }
    }

    toggleMute() {
      this.muted = !this.muted;
      return this.muted;
    }

    startAmbience() {
      if (!this.ctx || this.ambientNode) return;
      const bufferSize = this.ctx.sampleRate * 2;
      const noiseBuffer = this.ctx.createBuffer(1, bufferSize, this.ctx.sampleRate);
      const output = noiseBuffer.getChannelData(0);
      for (let i = 0; i < bufferSize; i++) {
        output[i] = Math.random() * 2 - 1;
      }
      const whiteNoise = this.ctx.createBufferSource();
      whiteNoise.buffer = noiseBuffer;
      whiteNoise.loop = true;

      const filter = this.ctx.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.setValueAtTime(140, this.ctx.currentTime);

      const gain = this.ctx.createGain();
      gain.gain.setValueAtTime(0.04, this.ctx.currentTime);

      whiteNoise.connect(filter);
      filter.connect(gain);
      gain.connect(this.ctx.destination);
      whiteNoise.start(0);
      this.ambientNode = gain;
    }

    playFootstep(isSprinting) {
      if (this.muted || !this.ctx) return;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = 'triangle';
      const freq = isSprinting ? 120 : 95;
      osc.frequency.setValueAtTime(freq, this.ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(30, this.ctx.currentTime + 0.08);

      gain.gain.setValueAtTime(0.12, this.ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.08);

      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start();
      osc.stop(this.ctx.currentTime + 0.09);
    }

    playCorrect() {
      if (this.muted || !this.ctx) return;
      const notes = [523.25, 659.25, 783.99]; // C5, E5, G5
      notes.forEach((freq, idx) => {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, this.ctx.currentTime + idx * 0.1);
        gain.gain.setValueAtTime(0.0, this.ctx.currentTime + idx * 0.1);
        gain.gain.linearRampToValueAtTime(0.18, this.ctx.currentTime + idx * 0.1 + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + idx * 0.1 + 0.6);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(this.ctx.currentTime + idx * 0.1);
        osc.stop(this.ctx.currentTime + idx * 0.1 + 0.65);
      });
    }

    playWrong() {
      if (this.muted || !this.ctx) return;
      [185.0, 196.0].forEach(freq => {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'sawtooth';
        osc.frequency.setValueAtTime(freq, this.ctx.currentTime);
        gain.gain.setValueAtTime(0.15, this.ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.45);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start();
        osc.stop(this.ctx.currentTime + 0.46);
      });
    }

    playWhoosh() {
      if (this.muted || !this.ctx) return;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(80, this.ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(280, this.ctx.currentTime + 0.2);
      gain.gain.setValueAtTime(0.15, this.ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.25);
      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start();
      osc.stop(this.ctx.currentTime + 0.25);
    }

    playVictory() {
      if (this.muted || !this.ctx) return;
      const fanfare = [523.25, 659.25, 783.99, 1046.50];
      fanfare.forEach((freq, idx) => {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(freq, this.ctx.currentTime + idx * 0.14);
        gain.gain.setValueAtTime(0.2, this.ctx.currentTime + idx * 0.14);
        gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + idx * 0.14 + 0.8);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(this.ctx.currentTime + idx * 0.14);
        osc.stop(this.ctx.currentTime + idx * 0.14 + 0.85);
      });
    }

    playShutter() {
      if (this.muted || !this.ctx) return;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(75, this.ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(22, this.ctx.currentTime + 0.35);
      gain.gain.setValueAtTime(0.35, this.ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.38);
      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start();
      osc.stop(this.ctx.currentTime + 0.4);

      const osc2 = this.ctx.createOscillator();
      const gain2 = this.ctx.createGain();
      osc2.type = 'triangle';
      osc2.frequency.setValueAtTime(320, this.ctx.currentTime + 0.04);
      osc2.frequency.exponentialRampToValueAtTime(140, this.ctx.currentTime + 0.5);
      gain2.gain.setValueAtTime(0.1, this.ctx.currentTime + 0.04);
      gain2.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.55);
      osc2.connect(gain2);
      gain2.connect(this.ctx.destination);
      osc2.start(this.ctx.currentTime + 0.04);
      osc2.stop(this.ctx.currentTime + 0.6);
    }
  }

  const sound = new SoundManager();

  // --- 절차적 텍스처 생성기 ---
  const TextureGenerator = {
    createBrick() {
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 512;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#6d2621';
      ctx.fillRect(0, 0, 512, 512);
      const rows = 16, cols = 8;
      const rowHeight = 512 / rows, colWidth = 512 / cols;
      for (let r = 0; r < rows; r++) {
        const offset = (r % 2 === 0) ? 0 : colWidth / 2;
        for (let c = -1; c <= cols; c++) {
          const x = c * colWidth + offset;
          const y = r * rowHeight;
          const rVar = Math.floor(135 + (Math.random() * 40 - 20));
          const gVar = Math.floor(45 + (Math.random() * 20 - 10));
          const bVar = Math.floor(38 + (Math.random() * 20 - 10));
          ctx.fillStyle = `rgb(${rVar}, ${gVar}, ${bVar})`;
          ctx.fillRect(x + 2, y + 2, colWidth - 4, rowHeight - 4);
          ctx.fillStyle = 'rgba(0,0,0,0.12)';
          if (Math.random() > 0.4) {
            ctx.fillRect(x + 4, y + 4, (colWidth - 8) * Math.random(), (rowHeight - 8) * Math.random());
          }
        }
      }
      return new THREE.CanvasTexture(canvas);
    },

    createAsphalt() {
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 512;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#22262c';
      ctx.fillRect(0, 0, 512, 512);
      for (let i = 0; i < 20000; i++) {
        const x = Math.random() * 512, y = Math.random() * 512;
        const shade = Math.floor(20 + Math.random() * 45);
        ctx.fillStyle = `rgba(${shade}, ${shade}, ${shade}, 0.5)`;
        ctx.fillRect(x, y, 1.5, 1.5);
      }
      ctx.strokeStyle = '#111417';
      ctx.lineWidth = 4;
      ctx.strokeRect(10, 10, 492, 492);
      return new THREE.CanvasTexture(canvas);
    },

    createPlasterWall() {
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 512;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#838891';
      ctx.fillRect(0, 0, 512, 512);
      for (let i = 0; i < 4000; i++) {
        const x = Math.random() * 512, y = Math.random() * 512;
        const alpha = Math.random() * 0.15;
        ctx.fillStyle = Math.random() > 0.5 ? `rgba(40,40,40,${alpha})` : `rgba(220,220,220,${alpha})`;
        ctx.fillRect(x, y, 4 + Math.random() * 8, 4 + Math.random() * 8);
      }
      return new THREE.CanvasTexture(canvas);
    },

    createSignTexture(stageNumber) {
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 256;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = stageNumber === 0 ? '#10ac84' : '#0984e3';
      ctx.fillRect(0, 0, 512, 256);
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 12;
      ctx.strokeRect(16, 16, 480, 224);
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = 'bold 42px "Malgun Gothic", sans-serif';
      ctx.fillText(stageNumber === 0 ? '우리 동네 안심 튜토리얼' : '우리 동네 안심 귀갓길', 256, 75);
      ctx.font = stageNumber === 0 ? '900 68px "Malgun Gothic", sans-serif' : '900 88px "Malgun Gothic", sans-serif';
      ctx.fillStyle = '#ffeaa7';
      ctx.fillText(stageNumber === 0 ? '튜토리얼 골목' : `${stageNumber}번 골목`, 256, 165);
      return new THREE.CanvasTexture(canvas);
    },

    createQuizBoardTexture(quiz, stageNum) {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 512;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#1e272e';
      ctx.fillRect(0, 0, 1024, 512);
      ctx.strokeStyle = stageNum === 0 ? '#10ac84' : '#f1c40f';
      ctx.lineWidth = 12;
      ctx.strokeRect(16, 16, 992, 480);
      ctx.fillStyle = stageNum === 0 ? '#10ac84' : '#d63031';
      ctx.fillRect(28, 28, 968, 80);
      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 40px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(stageNum === 0 ? `[알림판] 0번 골목 - 튜토리얼 (게임 방법)` : `[알림판] ${stageNum}번 골목 - 안전·지식 퀴즈`, 50, 68);

      ctx.fillStyle = '#0984e3';
      ctx.beginPath();
      ctx.roundRect ? ctx.roundRect(50, 130, 220, 50, 12) : ctx.fillRect(50, 130, 220, 50);
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 30px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(`과목: ${quiz.subject}`, 160, 155);

      ctx.fillStyle = '#f5f6fa';
      ctx.font = 'bold 38px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      const maxLineWidth = 900, lineHeight = 56, startX = 60;
      let startY = 210;
      const words = quiz.question.split('');
      let currentLine = '';
      for (let i = 0; i < words.length; i++) {
        const testLine = currentLine + words[i];
        const metrics = ctx.measureText(testLine);
        if (metrics.width > maxLineWidth && i > 0) {
          ctx.fillText(currentLine, startX, startY);
          currentLine = words[i];
          startY += lineHeight;
        } else {
          currentLine = testLine;
        }
      }
      ctx.fillText(currentLine, startX, startY);

      ctx.fillStyle = '#2d3436';
      ctx.fillRect(28, 410, 968, 74);
      ctx.fillStyle = '#ffeaa7';
      ctx.font = '900 32px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('[ 참 (O): 직진 ⬆ ]       |       [ 거짓 (X): 뒤로 돌기 ⬇ ]', 512, 447);

      return new THREE.CanvasTexture(canvas);
    },

    createCorridorSign(text, isGreen) {
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 128;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = isGreen ? '#20bf6b' : '#eb3b5a';
      ctx.fillRect(0, 0, 512, 128);
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 6;
      ctx.strokeRect(6, 6, 500, 116);
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = '900 42px "Malgun Gothic", sans-serif';
      ctx.fillText(text, 256, 64);
      return new THREE.CanvasTexture(canvas);
    },

    createAwning(color1, color2) {
      const canvas = document.createElement('canvas');
      canvas.width = 256; canvas.height = 256;
      const ctx = canvas.getContext('2d');
      const stripeW = 32;
      for (let x = 0; x < 256; x += stripeW * 2) {
        ctx.fillStyle = color1; ctx.fillRect(x, 0, stripeW, 256);
        ctx.fillStyle = color2; ctx.fillRect(x + stripeW, 0, stripeW, 256);
      }
      for (let y = 0; y < 256; y += 4) {
        ctx.fillStyle = 'rgba(0,0,0,0.03)'; ctx.fillRect(0, y, 256, 2);
      }
      return new THREE.CanvasTexture(canvas);
    },

    createBunsikStore() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#f5ecd7'; ctx.fillRect(0, 0, 1024, 680);
      ctx.strokeStyle = '#e0d2b4'; ctx.lineWidth = 2;
      for (let y = 0; y < 680; y += 40) ctx.strokeRect(0, y, 1024, 40);

      ctx.fillStyle = '#b71540'; ctx.fillRect(30, 24, 964, 140);
      ctx.strokeStyle = '#ffeaa7'; ctx.lineWidth = 8;
      ctx.strokeRect(36, 30, 952, 128);
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 78px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('골 목 분 식', 512, 94);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(50, 190, 420, 440);
      const warmGrad = ctx.createLinearGradient(50, 190, 50, 630);
      warmGrad.addColorStop(0, 'rgba(255, 121, 63, 0.7)');
      warmGrad.addColorStop(1, 'rgba(255, 177, 66, 0.25)');
      ctx.fillStyle = warmGrad; ctx.fillRect(55, 195, 410, 430);
      ctx.fillStyle = '#bdc3c7'; ctx.fillRect(60, 460, 400, 70);
      ctx.fillStyle = '#e74c3c'; ctx.fillRect(75, 470, 170, 50);
      ctx.fillStyle = '#f1c40f'; ctx.fillRect(265, 470, 180, 50);

      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 14;
      ctx.strokeRect(50, 190, 420, 340);
      ctx.fillStyle = 'rgba(255, 255, 255, 0.2)';
      ctx.fillRect(58, 198, 404, 80);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(500, 190, 470, 440);
      ctx.fillStyle = 'rgba(255, 220, 120, 0.35)';
      ctx.fillRect(508, 198, 454, 424);
      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 10;
      ctx.strokeRect(508, 198, 220, 424);
      ctx.strokeRect(732, 198, 224, 424);
      ctx.fillStyle = '#ecf0f1'; ctx.fillRect(748, 360, 14, 130);
      return new THREE.CanvasTexture(canvas);
    },

    createStationeryStore() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#eaf2f8'; ctx.fillRect(0, 0, 1024, 680);
      ctx.strokeStyle = '#d4e6f1'; ctx.lineWidth = 2;
      for (let y = 0; y < 680; y += 40) ctx.strokeRect(0, y, 1024, 40);

      ctx.fillStyle = '#0984e3'; ctx.fillRect(30, 24, 964, 140);
      ctx.strokeStyle = '#ffeaa7'; ctx.lineWidth = 8;
      ctx.strokeRect(36, 30, 952, 128);
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 78px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('무 지 개 문 구', 512, 94);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(50, 190, 480, 440);
      ctx.fillStyle = 'rgba(116, 185, 255, 0.3)';
      ctx.fillRect(58, 198, 464, 424);
      ctx.fillStyle = '#d2b48c';
      ctx.fillRect(70, 340, 440, 16); ctx.fillRect(70, 470, 440, 16);

      const toyColors = ['#ff7675', '#74b9ff', '#55efc4', '#ffeaa7', '#a29bfe', '#fd79a8'];
      for (let i = 0; i < 7; i++) {
        ctx.fillStyle = toyColors[i % toyColors.length];
        ctx.fillRect(85 + i * 60, 280 + (i % 2) * 15, 45, 60 - (i % 2) * 15);
      }
      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 12;
      ctx.strokeRect(50, 190, 480, 440);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(560, 190, 410, 440);
      ctx.fillStyle = 'rgba(255, 255, 255, 0.2)';
      ctx.fillRect(568, 198, 394, 424);
      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 10;
      ctx.strokeRect(568, 198, 195, 424); ctx.strokeRect(767, 198, 195, 424);
      return new THREE.CanvasTexture(canvas);
    },

    createSuperStore() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#f8f9fa'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#20bf6b'; ctx.fillRect(30, 24, 964, 140);
      ctx.strokeStyle = '#f7b731'; ctx.lineWidth = 8;
      ctx.strokeRect(36, 30, 952, 128);
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 78px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('신 흥 슈 퍼', 512, 94);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(50, 190, 924, 440);
      ctx.fillStyle = 'rgba(46, 213, 115, 0.25)'; ctx.fillRect(58, 198, 908, 424);
      const drinkColors = ['#eb3b5a', '#20bf6b', '#3867d6', '#f7b731', '#8854d0', '#2d98da'];
      for (let shelf = 0; shelf < 3; shelf++) {
        const shelfY = 270 + shelf * 100;
        ctx.fillStyle = '#ffffff'; ctx.fillRect(70, shelfY + 50, 540, 10);
        for (let col = 0; col < 11; col++) {
          ctx.fillStyle = drinkColors[(shelf * 3 + col) % drinkColors.length];
          ctx.fillRect(80 + col * 48, shelfY, 32, 50);
        }
      }
      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 10;
      ctx.strokeRect(58, 198, 290, 424); ctx.strokeRect(352, 198, 290, 424); ctx.strokeRect(646, 198, 320, 424);
      return new THREE.CanvasTexture(canvas);
    },

    createLaundryStore() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#f1f2f6'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#2c3e50'; ctx.fillRect(30, 24, 964, 140);
      ctx.strokeStyle = '#00d2d3'; ctx.lineWidth = 8;
      ctx.strokeRect(36, 30, 952, 128);
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 78px "Malgun Gothic", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('행 복 세 탁', 512, 94);

      ctx.fillStyle = '#1e272e'; ctx.fillRect(50, 190, 530, 440);
      ctx.fillStyle = 'rgba(0, 210, 211, 0.25)'; ctx.fillRect(58, 198, 514, 424);
      ctx.fillStyle = '#bdc3c7'; ctx.fillRect(70, 250, 490, 10);

      const suitColors = ['#34495e', '#2c3e50', '#7f8c8d', '#2980b9'];
      for (let s = 0; s < 6; s++) {
        const suitX = 90 + s * 78;
        ctx.fillStyle = suitColors[s % suitColors.length];
        ctx.fillRect(suitX + 8, 275, 48, 240);
      }
      ctx.strokeStyle = '#2c3e50'; ctx.lineWidth = 12;
      ctx.strokeRect(50, 190, 530, 440);
      ctx.strokeRect(618, 198, 344, 424);
      return new THREE.CanvasTexture(canvas);
    },

    createHouse1() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#8b2e2b'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#95a5a6'; ctx.fillRect(0, 230, 1024, 25);
      ctx.fillStyle = '#1b4332'; ctx.fillRect(75, 270, 305, 400);
      ctx.strokeStyle = '#2d6a4f'; ctx.lineWidth = 8; ctx.strokeRect(75, 270, 305, 400);
      ctx.fillStyle = '#1e272e'; ctx.fillRect(460, 280, 500, 360);
      ctx.fillStyle = '#ffeaa7'; ctx.fillRect(470, 290, 480, 340);
      ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 6;
      for (let bx = 495; bx <= 930; bx += 38) {
        ctx.beginPath(); ctx.moveTo(bx, 290); ctx.lineTo(bx, 630); ctx.stroke();
      }
      return new THREE.CanvasTexture(canvas);
    },

    createHouse2() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#d2d7de'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#2d3436'; ctx.fillRect(60, 265, 290, 405);
      ctx.fillStyle = '#1e272e'; ctx.fillRect(410, 275, 550, 370);
      ctx.fillStyle = '#fff4cc'; ctx.fillRect(420, 285, 530, 350);
      ctx.strokeStyle = '#dfe4ea'; ctx.lineWidth = 7;
      for (let bx = 445; bx <= 930; bx += 36) {
        ctx.beginPath(); ctx.moveTo(bx, 285); ctx.lineTo(bx, 635); ctx.stroke();
      }
      return new THREE.CanvasTexture(canvas);
    },

    createHouse3() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#934437'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#a0522d'; ctx.fillRect(65, 275, 320, 385);
      ctx.fillStyle = '#d63031'; ctx.fillRect(395, 340, 38, 55);
      ctx.fillStyle = '#1e272e'; ctx.fillRect(460, 280, 490, 360);
      ctx.fillStyle = '#fff0d4'; ctx.fillRect(470, 290, 470, 340);
      ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 5;
      for (let bx = 490; bx <= 920; bx += 40) {
        ctx.beginPath(); ctx.moveTo(bx, 290); ctx.lineTo(bx, 630); ctx.stroke();
      }
      return new THREE.CanvasTexture(canvas);
    },

    createHouse4() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024; canvas.height = 680;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#dcdde1'; ctx.fillRect(0, 0, 1024, 680);
      ctx.fillStyle = '#2f3640'; ctx.fillRect(60, 265, 310, 405);
      ctx.fillStyle = '#1e272e'; ctx.fillRect(430, 275, 530, 370);
      ctx.fillStyle = '#ffeaa7'; ctx.fillRect(440, 285, 510, 350);
      ctx.strokeStyle = '#2f3640'; ctx.lineWidth = 7;
      for (let by = 305; by <= 620; by += 28) {
        ctx.beginPath(); ctx.moveTo(440, by); ctx.lineTo(950, by); ctx.stroke();
      }
      return new THREE.CanvasTexture(canvas);
    }
  };

  // --- 8번 골목 게임 메인 클래스 ---
  class AlleyGame {
    constructor() {
      this.currentStage = 0; // 0번 = 튜토리얼
      this.attemptsCount = 0;
      this.sessionStatus = 'playing';
      this.startTime = Date.now();
      this.isLocked = false;
      this.isTransitioning = false;

      // 물리 및 카메라
      this.playerPos = new THREE.Vector3(0, 1.6, -10);
      this.playerVel = new THREE.Vector3();
      this.yaw = Math.PI; // 골목길 앞쪽(+Z)을 향해 봄
      this.pitch = 0;
      this.headBobTimer = 0;
      this.stepTimer = 0;

      this.keys = { forward: false, backward: false, left: false, right: false, sprint: false };

      // Three.js 코어
      this.scene = null;
      this.camera = null;
      this.renderer = null;

      // 텍스처 캐시
      this.textures = {};

      // 3D 메시 참조
      this.quizBoardMesh = null;
      this.stageSignMesh = null;
      this.shutterFront = null;
      this.shutterBack = null;
      this.exitLight = null;

      // 셔터 닫힘 상태
      this.shutterFrontClosed = false;
      this.shutterBackClosed = false;

      this.init();
    }

    init() {
      this.setupScene();
      this.setupTextures();
      this.buildWorld();
      this.setupControls();
      this.setupUIEvents();
      this.loadStage(0);

      this.lastTime = performance.now();
      requestAnimationFrame(this.animate.bind(this));
      window._game = this;
    }

    setupScene() {
      const container = document.getElementById('canvas-container');
      this.scene = new THREE.Scene();
      this.scene.background = new THREE.Color(0x0c0f14);
      this.scene.fog = new THREE.FogExp2(0x0c0f14, 0.018);

      this.camera = new THREE.PerspectiveCamera(72, window.innerWidth / window.innerHeight, 0.1, 200);
      this.camera.rotation.order = 'YXZ';
      this.camera.rotation.y = this.yaw;
      this.camera.position.copy(this.playerPos);

      this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
      this.renderer.setSize(window.innerWidth, window.innerHeight);
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      container.appendChild(this.renderer.domElement);

      const handleResize = () => {
        this.camera.aspect = window.innerWidth / window.innerHeight;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(window.innerWidth, window.innerHeight);
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      };
      window.addEventListener('resize', handleResize);
      window.addEventListener('orientationchange', () => setTimeout(handleResize, 120));

      const ambientLight = new THREE.AmbientLight(0x273c75, 0.85);
      this.scene.add(ambientLight);
    }

    setupTextures() {
      this.textures.brick = TextureGenerator.createBrick();
      this.textures.brick.wrapS = THREE.RepeatWrapping; this.textures.brick.wrapT = THREE.RepeatWrapping;
      this.textures.brick.repeat.set(6, 2);

      this.textures.asphalt = TextureGenerator.createAsphalt();
      this.textures.asphalt.wrapS = THREE.RepeatWrapping; this.textures.asphalt.wrapT = THREE.RepeatWrapping;
      this.textures.asphalt.repeat.set(2, 12);

      this.textures.plaster = TextureGenerator.createPlasterWall();
      this.textures.plaster.wrapS = THREE.RepeatWrapping; this.textures.plaster.wrapT = THREE.RepeatWrapping;
      this.textures.plaster.repeat.set(5, 2);

      this.textures.bunsik = TextureGenerator.createBunsikStore();
      this.textures.stationery = TextureGenerator.createStationeryStore();
      this.textures.super = TextureGenerator.createSuperStore();
      this.textures.laundry = TextureGenerator.createLaundryStore();

      this.textures.house1 = TextureGenerator.createHouse1();
      this.textures.house2 = TextureGenerator.createHouse2();
      this.textures.house3 = TextureGenerator.createHouse3();
      this.textures.house4 = TextureGenerator.createHouse4();

      this.textures.signForward = TextureGenerator.createCorridorSign('⬆ 참 (O) 직진 통로', true);
      this.textures.signBackward = TextureGenerator.createCorridorSign('⬇ 거짓 (X) 유턴 통로', true);
    }

    buildWorld() {
      const alleyGroup = new THREE.Group();
      const streetWidth = 4.4;
      const streetLength = 28; // Z = -14 to +14
      const wallH = 4.0;

      // 1. 아스팔트 바닥
      const floorGeo = new THREE.PlaneGeometry(streetWidth, streetLength);
      const floorMat = new THREE.MeshStandardMaterial({ map: this.textures.asphalt, roughness: 0.9 });
      const floor = new THREE.Mesh(floorGeo, floorMat);
      floor.rotation.x = -Math.PI / 2;
      floor.position.set(0, 0, 0);
      alleyGroup.add(floor);

      // 도로 중앙 점선
      const lineGeo = new THREE.PlaneGeometry(0.12, streetLength);
      const lineMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.45 });
      const roadLine = new THREE.Mesh(lineGeo, lineMat);
      roadLine.rotation.x = -Math.PI / 2;
      roadLine.position.set(0, 0.01, 0);
      alleyGroup.add(roadLine);

      // 2. 좌측 붉은 벽돌 담벼락
      const leftWallGeo = new THREE.BoxGeometry(0.3, wallH, streetLength);
      const leftWallMat = new THREE.MeshStandardMaterial({ map: this.textures.brick, roughness: 0.75 });
      const leftWall = new THREE.Mesh(leftWallGeo, leftWallMat);
      leftWall.position.set(-streetWidth / 2 - 0.15, wallH / 2, 0);
      alleyGroup.add(leftWall);

      // 3. 우측 시멘트/주택가 외벽
      const rightWallGeo = new THREE.BoxGeometry(0.3, wallH, streetLength);
      const rightWallMat = new THREE.MeshStandardMaterial({ map: this.textures.plaster, roughness: 0.85 });
      const rightWall = new THREE.Mesh(rightWallGeo, rightWallMat);
      rightWall.position.set(streetWidth / 2 + 0.15, wallH / 2, 0);
      alleyGroup.add(rightWall);

      // 4. 좌측 상점가 (골목분식, 무지개문구, 신흥슈퍼, 행복세탁)
      const shopMat1 = new THREE.MeshStandardMaterial({ map: this.textures.bunsik, roughness: 0.8 });
      const shop1 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), shopMat1);
      shop1.position.set(-2.18, 1.65, -9.5);
      shop1.rotation.y = Math.PI / 2;
      alleyGroup.add(shop1);

      const shopMat2 = new THREE.MeshStandardMaterial({ map: this.textures.stationery, roughness: 0.8 });
      const shop2 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), shopMat2);
      shop2.position.set(-2.18, 1.65, -4.5);
      shop2.rotation.y = Math.PI / 2;
      alleyGroup.add(shop2);

      const shopMat3 = new THREE.MeshStandardMaterial({ map: this.textures.super, roughness: 0.8 });
      const shop3 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), shopMat3);
      shop3.position.set(-2.18, 1.65, 4.5);
      shop3.rotation.y = Math.PI / 2;
      alleyGroup.add(shop3);

      const shopMat4 = new THREE.MeshStandardMaterial({ map: this.textures.laundry, roughness: 0.8 });
      const shop4 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), shopMat4);
      shop4.position.set(-2.18, 1.65, 9.5);
      shop4.rotation.y = Math.PI / 2;
      alleyGroup.add(shop4);

      // 5. 우측 주택가 (주택 1~4)
      const hMat1 = new THREE.MeshStandardMaterial({ map: this.textures.house1, roughness: 0.85, side: THREE.DoubleSide });
      const h1 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), hMat1);
      h1.position.set(2.18, 1.65, -9.5);
      h1.rotation.y = -Math.PI / 2;
      alleyGroup.add(h1);

      const hMat2 = new THREE.MeshStandardMaterial({ map: this.textures.house2, roughness: 0.85, side: THREE.DoubleSide });
      const h2 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), hMat2);
      h2.position.set(2.18, 1.65, -4.5);
      h2.rotation.y = -Math.PI / 2;
      alleyGroup.add(h2);

      const hMat3 = new THREE.MeshStandardMaterial({ map: this.textures.house3, roughness: 0.85, side: THREE.DoubleSide });
      const h3 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), hMat3);
      h3.position.set(2.18, 1.65, 4.5);
      h3.rotation.y = -Math.PI / 2;
      alleyGroup.add(h3);

      const hMat4 = new THREE.MeshStandardMaterial({ map: this.textures.house4, roughness: 0.85, side: THREE.DoubleSide });
      const h4 = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 3.3), hMat4);
      h4.position.set(2.18, 1.65, 9.5);
      h4.rotation.y = -Math.PI / 2;
      alleyGroup.add(h4);

      // 6. 중앙 퀴즈 게시판 3D 메시 & 골목 표지판 (Z = 0)
      const quiz = TUTORIAL_QUIZ;
      const boardTex = TextureGenerator.createQuizBoardTexture(quiz, 0);
      this.quizBoardMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(3.6, 1.8),
        new THREE.MeshBasicMaterial({ map: boardTex, side: THREE.DoubleSide })
      );
      this.quizBoardMesh.position.set(-2.15, 1.85, 0);
      this.quizBoardMesh.rotation.y = Math.PI / 2;
      alleyGroup.add(this.quizBoardMesh);

      const signTex = TextureGenerator.createSignTexture(0);
      this.stageSignMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(1.6, 0.8),
        new THREE.MeshBasicMaterial({ map: signTex, side: THREE.DoubleSide })
      );
      this.stageSignMesh.position.set(-2.14, 3.15, 0);
      this.stageSignMesh.rotation.y = Math.PI / 2;
      alleyGroup.add(this.stageSignMesh);

      // 퀴즈 전용 조명
      const spot = new THREE.SpotLight(0xfffae6, 2.2, 9, Math.PI / 4, 0.3);
      spot.position.set(-0.2, 3.2, 0);
      spot.target = this.quizBoardMesh;
      alleyGroup.add(spot);

      // 7. 가로등 3개
      this.addStreetLamp(alleyGroup, -1.65, -7);
      this.addStreetLamp(alleyGroup, 1.65, 0);
      this.addStreetLamp(alleyGroup, -1.65, 7);

      // 8. 전방 직진 연결 통로 (참/O 출구 통로, Z = +14 ~ +26)
      this.buildForwardCorridor(alleyGroup);

      // 9. 후방 유턴 연결 통로 (거짓/X 출구 통로, Z = -14 ~ -26)
      this.buildBackwardCorridor(alleyGroup);

      this.scene.add(alleyGroup);
    }

    addStreetLamp(parent, x, z) {
      const pole = new THREE.Mesh(
        new THREE.CylinderGeometry(0.1, 0.12, 5.5, 12),
        new THREE.MeshStandardMaterial({ color: 0x57606f, roughness: 0.8 })
      );
      pole.position.set(x, 2.75, z);
      parent.add(pole);

      const lampHead = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 8, 8),
        new THREE.MeshBasicMaterial({ color: 0xffea79 })
      );
      lampHead.position.set(x > 0 ? x - 0.3 : x + 0.3, 5.2, z);
      parent.add(lampHead);

      const light = new THREE.PointLight(0xfff1c5, 1.3, 14);
      light.position.set(x > 0 ? x - 0.3 : x + 0.3, 5.0, z);
      parent.add(light);
    }

    buildForwardCorridor(parent) {
      const corridorW = 4.4, corridorL = 12, wallH = 4.0;
      const zMid = 20;
      const cMat = new THREE.MeshStandardMaterial({ color: 0x474e54, roughness: 0.95 });

      const fl = new THREE.Mesh(new THREE.PlaneGeometry(corridorW, corridorL), cMat);
      fl.rotation.x = -Math.PI / 2; fl.position.set(0, 0, zMid); parent.add(fl);
      const ce = new THREE.Mesh(new THREE.PlaneGeometry(corridorW, corridorL), cMat);
      ce.rotation.x = Math.PI / 2; ce.position.set(0, 3.6, zMid); parent.add(ce);

      const wL = new THREE.Mesh(new THREE.BoxGeometry(0.3, wallH, corridorL), cMat);
      wL.position.set(-corridorW / 2 - 0.15, wallH / 2, zMid); parent.add(wL);
      const wR = new THREE.Mesh(new THREE.BoxGeometry(0.3, wallH, corridorL), cMat);
      wR.position.set(corridorW / 2 + 0.15, wallH / 2, zMid); parent.add(wR);

      const signMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(2.4, 0.6),
        new THREE.MeshBasicMaterial({ map: this.textures.signForward })
      );
      signMesh.position.set(0, 3.2, 14.1);
      parent.add(signMesh);

      const cLight = new THREE.PointLight(0xffb142, 1.2, 12);
      cLight.position.set(0, 3.2, zMid);
      parent.add(cLight);

      this.exitLight = cLight;

      const shutterMat = new THREE.MeshStandardMaterial({ color: 0x636e72, metalness: 0.7, roughness: 0.4 });
      this.shutterFront = new THREE.Mesh(new THREE.BoxGeometry(corridorW + 0.2, 3.6, 0.2), shutterMat);
      this.shutterFront.position.set(0, 5.5, 16.0);
      parent.add(this.shutterFront);
    }

    buildBackwardCorridor(parent) {
      const corridorW = 4.4, corridorL = 12, wallH = 4.0;
      const zMid = -20;
      const cMat = new THREE.MeshStandardMaterial({ color: 0x3d4449, roughness: 0.95 });

      const fl = new THREE.Mesh(new THREE.PlaneGeometry(corridorW, corridorL), cMat);
      fl.rotation.x = -Math.PI / 2; fl.position.set(0, 0, zMid); parent.add(fl);
      const ce = new THREE.Mesh(new THREE.PlaneGeometry(corridorW, corridorL), cMat);
      ce.rotation.x = Math.PI / 2; ce.position.set(0, 3.6, zMid); parent.add(ce);

      const wL = new THREE.Mesh(new THREE.BoxGeometry(0.3, wallH, corridorL), cMat);
      wL.position.set(-corridorW / 2 - 0.15, wallH / 2, zMid); parent.add(wL);
      const wR = new THREE.Mesh(new THREE.BoxGeometry(0.3, wallH, corridorL), cMat);
      wR.position.set(corridorW / 2 + 0.15, wallH / 2, zMid); parent.add(wR);

      const signMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(2.4, 0.6),
        new THREE.MeshBasicMaterial({ map: this.textures.signBackward })
      );
      signMesh.position.set(0, 3.2, -14.1);
      signMesh.rotation.y = Math.PI;
      parent.add(signMesh);

      const cLight = new THREE.PointLight(0xff9f43, 1.2, 12);
      cLight.position.set(0, 3.2, zMid);
      parent.add(cLight);

      const shutterMat = new THREE.MeshStandardMaterial({ color: 0x636e72, metalness: 0.7, roughness: 0.4 });
      this.shutterBack = new THREE.Mesh(new THREE.BoxGeometry(corridorW + 0.2, 3.6, 0.2), shutterMat);
      this.shutterBack.position.set(0, 5.5, -16.0);
      parent.add(this.shutterBack);
    }

    loadStage(stageNum) {
      this.currentStage = stageNum;

      const hudStageNum = document.getElementById('hud-stage-num');
      const hudStageMax = document.getElementById('hud-stage-max');
      const hudProgress = document.getElementById('hud-progress-fill');

      if (stageNum === 0) {
        if (hudStageNum) hudStageNum.innerText = '튜토리얼';
        if (hudStageMax) hudStageMax.innerText = '';
        if (hudProgress) hudProgress.style.width = '0%';
      } else {
        if (hudStageNum) hudStageNum.innerText = Math.min(stageNum, 8);
        if (hudStageMax) hudStageMax.innerText = '/ 8';
        if (hudProgress) hudProgress.style.width = `${(Math.min(stageNum, 8) / 8) * 100}%`;
      }

      // 0번은 튜토리얼 퀴즈, 1~8번은 기본 8문항 매핑
      const quiz = (stageNum === 0) ? TUTORIAL_QUIZ : quizList[(stageNum - 1) % quizList.length];
      if (this.quizBoardMesh) {
        this.quizBoardMesh.material.map = TextureGenerator.createQuizBoardTexture(quiz, stageNum);
        this.quizBoardMesh.material.needsUpdate = true;
      }
      if (this.stageSignMesh) {
        this.stageSignMesh.material.map = TextureGenerator.createSignTexture(stageNum);
        this.stageSignMesh.material.needsUpdate = true;
      }

      // 셔터 상태 초기화 (열림)
      if (this.shutterFront) this.shutterFront.position.y = 5.5;
      if (this.shutterBack) this.shutterBack.position.y = 5.5;
      this.shutterFrontClosed = false;
      this.shutterBackClosed = false;

      // 8번 골목인 경우 출구 조명 밝기 강화
      if (stageNum === 8 && this.exitLight) {
        this.exitLight.intensity = 3.5;
        this.exitLight.color.setHex(0xffea79);
      }
    }

    updateQuizDisplays() {
      this.loadStage(this.currentStage);
    }

    restoreProgress(progress) {
      if (!progress || typeof progress !== 'object') return false;
      const stage = Number(progress.stage);
      const attempts = Number(progress.attempts);
      const validStatuses = ['playing', 'wrong', 'finished'];
      if (!Number.isInteger(stage) || stage < 0 || stage > 8) return false;

      this.sessionStatus = validStatuses.includes(progress.status) ? progress.status : 'playing';
      this.currentStage = stage;
      this.attemptsCount = Number.isInteger(attempts) && attempts >= 0 ? attempts : 0;
      attemptsForServer = this.attemptsCount;
      this.playerPos.set(0, 1.6, -10);
      this.playerVel.set(0, 0, 0);
      this.yaw = Math.PI;
      this.pitch = 0;
      this.isTransitioning = false;
      this.loadStage(stage);

      if (this.sessionStatus === 'finished') {
        const stats = document.getElementById('victory-stats');
        const victory = document.getElementById('victory-screen');
        if (stats) stats.innerText = `총 재도전 횟수: ${this.attemptsCount}회 | 이전 완료 기록`;
        if (victory) victory.style.display = 'flex';
      }
      return true;
    }

    setupControls() {
      const blocker = document.getElementById('blocker');
      const startBtn = document.getElementById('start-btn');

      startBtn.addEventListener('click', () => {
        sound.init();
        document.body.requestPointerLock();
      });

      document.addEventListener('pointerlockchange', () => {
        if (document.pointerLockElement === document.body) {
          this.isLocked = true;
          blocker.style.opacity = '0';
          blocker.style.pointerEvents = 'none';
        } else {
          this.isLocked = false;
          const modalOpen = document.getElementById('explanation-modal').style.display === 'flex' ||
                            document.getElementById('victory-screen').style.display === 'flex';
          if (!modalOpen) {
            blocker.style.opacity = '1';
            blocker.style.pointerEvents = 'auto';
            startBtn.innerText = '계속 플레이하기 (클릭)';
          }
        }
      });

      document.addEventListener('mousemove', (e) => {
        if (!this.isLocked) return;
        const sensitivity = 0.0022;
        this.yaw -= e.movementX * sensitivity;
        this.pitch -= e.movementY * sensitivity;
        this.pitch = Math.max(-Math.PI / 2.3, Math.min(Math.PI / 2.3, this.pitch));
      });

      window.addEventListener('keydown', (e) => {
        switch (e.code) {
          case 'KeyW': case 'ArrowUp': this.keys.forward = true; break;
          case 'KeyS': case 'ArrowDown': this.keys.backward = true; break;
          case 'KeyA': case 'ArrowLeft': this.keys.left = true; break;
          case 'KeyD': case 'ArrowRight': this.keys.right = true; break;
          case 'ShiftLeft': case 'ShiftRight': this.keys.sprint = true; break;
        }
      });

      window.addEventListener('keyup', (e) => {
        switch (e.code) {
          case 'KeyW': case 'ArrowUp': this.keys.forward = false; break;
          case 'KeyS': case 'ArrowDown': this.keys.backward = false; break;
          case 'KeyA': case 'ArrowLeft': this.keys.left = false; break;
          case 'KeyD': case 'ArrowRight': this.keys.right = false; break;
          case 'ShiftLeft': case 'ShiftRight': this.keys.sprint = false; break;
        }
      });

      // 모바일 & 태블릿 터치 컨트롤러 바인딩
      this.setupTouchControls();
    }

    setupTouchControls() {
      const isTouch = ('ontouchstart' in window) || (navigator.maxTouchPoints > 0) || (window.innerWidth < 1024);
      const touchContainer = document.getElementById('touch-controls');
      if (!touchContainer) return;

      if (isTouch) {
        touchContainer.style.display = 'flex';
        const guideBar = document.getElementById('guide-bar');
        if (guideBar) {
          guideBar.innerHTML = '<div><span class="key-tag">터치 패드</span> 이동 & 회전</div>';
        }
      }

      const bindTouchBtn = (elemId, keyProp) => {
        const btn = document.getElementById(elemId);
        if (!btn) return;
        const startAction = (e) => {
          if (e.cancelable) e.preventDefault();
          this.keys[keyProp] = true;
          btn.classList.add('pressed');
        };
        const endAction = (e) => {
          if (e.cancelable) e.preventDefault();
          this.keys[keyProp] = false;
          btn.classList.remove('pressed');
        };
        btn.addEventListener('touchstart', startAction, { passive: false });
        btn.addEventListener('touchend', endAction, { passive: false });
        btn.addEventListener('touchcancel', endAction, { passive: false });
        btn.addEventListener('mousedown', startAction);
        btn.addEventListener('mouseup', endAction);
        btn.addEventListener('mouseleave', endAction);
      };

      bindTouchBtn('btn-touch-up', 'forward');
      bindTouchBtn('btn-touch-down', 'backward');
      bindTouchBtn('btn-touch-left', 'left');
      bindTouchBtn('btn-touch-right', 'right');
      bindTouchBtn('btn-touch-forward', 'forward');

      // U턴 버튼: 180도 즉시 회전 (yaw + PI)
      const uTurnBtn = document.getElementById('btn-touch-uturn');
      if (uTurnBtn) {
        const doUTurn = (e) => {
          if (e.cancelable) e.preventDefault();
          this.yaw += Math.PI;
          uTurnBtn.classList.add('pressed');
          setTimeout(() => uTurnBtn.classList.remove('pressed'), 200);
        };
        uTurnBtn.addEventListener('touchstart', doUTurn, { passive: false });
        uTurnBtn.addEventListener('click', doUTurn);
      }

      // 화면 상단/중앙 터치 드래그로 시선 회전 (Touch Look)
      let lastTouchX = 0;
      let lastTouchY = 0;
      let isTouchingLook = false;

      window.addEventListener('touchstart', (e) => {
        if (e.target.closest('#touch-controls') || e.target.closest('.hud-btn') || e.target.closest('#lobby-box') || e.target.closest('.modal-content')) return;
        if (e.touches && e.touches.length > 0) {
          isTouchingLook = true;
          lastTouchX = e.touches[0].clientX;
          lastTouchY = e.touches[0].clientY;
        }
      }, { passive: true });

      window.addEventListener('touchmove', (e) => {
        if (!isTouchingLook || !e.touches || e.touches.length === 0) return;
        const touch = e.touches[0];
        const dx = touch.clientX - lastTouchX;
        const dy = touch.clientY - lastTouchY;
        lastTouchX = touch.clientX;
        lastTouchY = touch.clientY;

        const touchSensitivity = 0.0035;
        this.yaw -= dx * touchSensitivity;
        this.pitch -= dy * touchSensitivity;
        this.pitch = Math.max(-Math.PI / 2.3, Math.min(Math.PI / 2.3, this.pitch));
      }, { passive: true });

      window.addEventListener('touchend', () => {
        isTouchingLook = false;
      }, { passive: true });
    }

    setupUIEvents() {
      const soundBtn = document.getElementById('btn-sound');
      const soundIcon = document.getElementById('sound-icon');
      soundBtn.addEventListener('click', () => {
        const isMuted = sound.toggleMute();
        soundIcon.innerText = isMuted ? '🔇' : '🔊';
      });

      document.getElementById('modal-retry-btn').addEventListener('click', () => {
        document.getElementById('explanation-modal').style.display = 'none';
        this.resetAfterMistake();
        document.body.requestPointerLock();
      });

      document.getElementById('victory-restart-btn').addEventListener('click', () => {
        document.getElementById('victory-screen').style.display = 'none';
        // 승리 후 재도전 시에도 튜토리얼을 건너뛰고 1번 골목부터 재시작
        this.currentStage = 1;
        this.resetAfterMistake();
        this.startTime = Date.now();
        this.attemptsCount = 0;
        attemptsForServer = 0;
        document.body.requestPointerLock();
      });

      // URL 파라미터 및 세션 스토리지 학생 정보 자동 입력
      const urlParams = new URLSearchParams(window.location.search);
      const paramName = urlParams.get('name') || sessionStorage.getItem('antigravity_student_name') || '';
      const paramCode = urlParams.get('room') || urlParams.get('code') || '';
      if (paramName) document.getElementById('input-name').value = paramName;
      if (paramCode) document.getElementById('input-roomcode').value = paramCode;

      // 교사 서버 상태 지속 감지 (1.8초 주기)
      checkTeacherServer();
      setInterval(checkTeacherServer, 1800);

      document.getElementById('btn-enter').addEventListener('click', () => {
        const name = document.getElementById('input-name').value.trim();
        const roomCode = document.getElementById('input-roomcode').value.trim();
        const errEl = document.getElementById('lobby-error');
        const enterBtn = document.getElementById('btn-enter');

        if (!isServerOnline) {
          errEl.textContent = '선생님이 게임 서버를 열기 전까지는 혼자서 게임을 할 수 없습니다.';
          errEl.style.display = 'block';
          return;
        }

        if (!name) {
          errEl.textContent = '이름을 입력해주세요.';
          errEl.style.display = 'block';
          return;
        }

        if (!roomCode) {
          errEl.textContent = '선생님 화면의 4자리 룸 코드를 입력해야 입장할 수 있습니다.';
          errEl.style.display = 'block';
          return;
        }

        errEl.style.display = 'none';
        enterBtn.disabled = true;
        enterBtn.textContent = '⏳ 선생님 서버 승인 대기 중...';

        playerName = name;
        document.getElementById('hud-player-name').textContent = '👤 ' + name;

        // 서버 인증 후 join_ok가 도착했을 때만 게임 화면 개방!
        wsConnect(roomCode, name, () => {
          // 입장 성공
          document.getElementById('lobby-modal').style.display = 'none';
          document.getElementById('blocker').style.display = 'flex';
        }, (failReason) => {
          // 입장 실패
          errEl.textContent = '입장 실패: ' + failReason;
          errEl.style.display = 'block';
          enterBtn.disabled = false;
          enterBtn.textContent = '다시 시도하기';
        });
      });

      document.getElementById('input-roomcode').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') document.getElementById('btn-enter').click();
      });
    }

    // 통로 진입 판정 (물리적 연속 보행 루프)
    checkCorridorTransition() {
      if (this.isTransitioning) return;
      const k = this.currentStage;
      const quiz = (k === 0) ? TUTORIAL_QUIZ : quizList[(k - 1) % quizList.length];
      const correctAns = quiz.answer.toUpperCase();

      // 1. 전방 직진 통로(O) 진입 판정 (Z >= 18)
      if (this.playerPos.z >= 18.0) {
        if (correctAns === 'O') {
          // 정답: 셔터가 뒤에서 닫히고, 걸어서 다음 골목으로 이동
          this.isTransitioning = true;
          sound.playCorrect();
          sound.playShutter();
          this.shutterFrontClosed = true;
          if (this.shutterFront) this.shutterFront.position.y = 1.8; // 셔터 닫힘

          // 8번 골목을 통과한 경우 -> 승리 화면
          if (k >= 8) {
            wsReport(8, 'finished', null);
            this.triggerVictory();
            return;
          }

          // 통로를 계속 걸어가는 동안 다음 골목으로 매끄럽게 전환
          setTimeout(() => {
            this.loadStage(k + 1);
            wsReport(k + 1, 'playing', null);
            // 통로를 통과하여 다음 골목 입구(Z = -10)에서 자연스럽게 걸어나옴
            this.playerPos.z = -10.0;
            // 이전 골목으로 돌아가지 못하도록 후방 셔터 닫힌 상태 유지
            if (this.shutterBack) this.shutterBack.position.y = 1.8;
            this.shutterBackClosed = true;
            this.isTransitioning = false;
          }, 600);
        } else {
          // 오답: 앞의 셔터가 닫히며 차단되고 오답 해설창 노출
          this.isTransitioning = true;
          if (this.shutterFront) this.shutterFront.position.y = 1.8;
          this.triggerWrongAnswer(quiz, 'O', '직진 (O 선택)');
        }
      }

      // 2. 후방 유턴 통로(X) 진입 판정 (Z <= -18)
      else if (this.playerPos.z <= -18.0) {
        if (correctAns === 'X') {
          // 정답: 셔터가 뒤에서 닫히고, 걸어서 다음 골목으로 이동
          this.isTransitioning = true;
          sound.playCorrect();
          sound.playShutter();
          this.shutterBackClosed = true;
          if (this.shutterBack) this.shutterBack.position.y = 1.8; // 셔터 닫힘

          // 8번 골목을 통과한 경우 -> 승리 화면
          if (k >= 8) {
            wsReport(8, 'finished', null);
            this.triggerVictory();
            return;
          }

          // 통로를 계속 걸어가는 동안 다음 골목으로 매끄럽게 전환
          setTimeout(() => {
            this.loadStage(k + 1);
            wsReport(k + 1, 'playing', null);
            // 통로를 통과하여 다음 골목 입구(Z = -10)에서 앞(+Z)을 향해 걸어나옴
            this.playerPos.z = -10.0;
            this.yaw = Math.PI; // 다음 골목길 앞쪽(+Z)을 바라봄
            // 이전 골목으로 돌아가지 못하도록 후방 셔터 닫힘 상태 유지
            if (this.shutterBack) this.shutterBack.position.y = 1.8;
            this.shutterBackClosed = true;
            this.isTransitioning = false;
          }, 600);
        } else {
          // 오답: 앞의 셔터가 닫히며 차단되고 오답 해설창 노출
          this.isTransitioning = true;
          if (this.shutterBack) this.shutterBack.position.y = 1.8;
          this.triggerWrongAnswer(quiz, 'X', '유턴 (X 선택)');
        }
      }
    }

    triggerWrongAnswer(quiz, userChoice, choiceText) {
      sound.playWrong();
      this.attemptsCount++;
      attemptsForServer++;

      // 만약 튜토리얼(0번)에서 틀렸다면 0번 유지, 1번 이후에서 틀렸다면 1번 골목으로 리셋됨을 보고
      const resetStage = (this.currentStage === 0) ? 0 : 1;
      wsReport(resetStage, 'wrong', this.currentStage);

      if (document.pointerLockElement) document.exitPointerLock();

      const modal = document.getElementById('explanation-modal');
      document.getElementById('modal-question-text').innerText = `"${quiz.question}"`;
      document.getElementById('modal-user-choice').innerText = choiceText;
      document.getElementById('modal-correct-choice').innerText = quiz.answer === 'O' ? '직진 (O)' : '유턴 (X)';
      document.getElementById('modal-explanation-text').innerText = quiz.explanation;

      const retryBtn = document.getElementById('modal-retry-btn');
      if (this.currentStage === 0) {
        retryBtn.innerText = '튜토리얼 다시 확인하기';
      } else {
        retryBtn.innerText = '1번 골목에서 다시 시작하기';
      }

      modal.style.display = 'flex';
      this.isTransitioning = false;
    }

    resetAfterMistake() {
      // 0번(튜토리얼)은 처음 실행할 때만 진입!
      // 문제를 틀리면 1번 골목으로 되돌아감!
      const targetStage = (this.currentStage === 0) ? 0 : 1;

      const fadeOverlay = document.getElementById('fade-overlay');
      fadeOverlay.style.opacity = '1';
      sound.playWhoosh();

      setTimeout(() => {
        this.loadStage(targetStage);
        this.playerPos.set(0, 1.6, -10);
        this.playerVel.set(0, 0, 0);
        this.yaw = Math.PI;
        this.pitch = 0;
        wsReport(targetStage, 'playing', null);

        setTimeout(() => {
          fadeOverlay.style.opacity = '0';
          this.isTransitioning = false;
        }, 200);
      }, 250);
    }

    triggerVictory() {
      sound.playVictory();
      const elapsedSec = Math.floor((Date.now() - this.startTime) / 1000);
      const minutes = String(Math.floor(elapsedSec / 60)).padStart(2, '0');
      const seconds = String(elapsedSec % 60).padStart(2, '0');

      if (document.pointerLockElement) document.exitPointerLock();

      const victoryScreen = document.getElementById('victory-screen');
      document.getElementById('victory-stats').innerText = `총 재도전 횟수: ${this.attemptsCount}회 | 탈출 소요 시간: ${minutes}분 ${seconds}초`;
      victoryScreen.style.display = 'flex';
      this.isTransitioning = false;
    }

    updatePlayerPhysics(delta) {
      if (!this.isLocked || !sessionId) return;

      this.camera.rotation.order = 'YXZ';
      this.camera.rotation.y = this.yaw;
      this.camera.rotation.x = this.pitch;

      const forward = new THREE.Vector3();
      this.camera.getWorldDirection(forward);
      forward.y = 0; forward.normalize();

      const up = new THREE.Vector3(0, 1, 0);
      const right = new THREE.Vector3().crossVectors(forward, up).normalize();

      const moveDir = new THREE.Vector3();
      if (this.keys.forward) moveDir.add(forward);
      if (this.keys.backward) moveDir.sub(forward);
      if (this.keys.right) moveDir.add(right);
      if (this.keys.left) moveDir.sub(right);

      const isMoving = moveDir.lengthSq() > 0;
      const isSprinting = this.keys.sprint && this.keys.forward;
      const targetSpeed = isSprinting ? 6.5 : 3.8;

      if (isMoving) {
        moveDir.normalize();
        this.playerVel.x = THREE.MathUtils.lerp(this.playerVel.x, moveDir.x * targetSpeed, delta * 9.0);
        this.playerVel.z = THREE.MathUtils.lerp(this.playerVel.z, moveDir.z * targetSpeed, delta * 9.0);

        const stepRate = isSprinting ? 14 : 9.5;
        this.headBobTimer += delta * stepRate;
        this.stepTimer += delta * (isSprinting ? 3.6 : 2.4);
        if (this.stepTimer > 1.0) {
          sound.playFootstep(isSprinting);
          this.stepTimer = 0;
        }
      } else {
        this.playerVel.x = THREE.MathUtils.lerp(this.playerVel.x, 0, delta * 12.0);
        this.playerVel.z = THREE.MathUtils.lerp(this.playerVel.z, 0, delta * 12.0);
        this.headBobTimer = 0;
      }

      this.playerPos.x += this.playerVel.x * delta;
      this.playerPos.z += this.playerVel.z * delta;

      // ── 지능형 충돌 및 이동 제한 ─────────────────────────────────
      // 1. 좌우 벽면 제한
      this.playerPos.x = Math.max(-1.45, Math.min(1.45, this.playerPos.x));

      // 2. 닫힌 셔터에 의한 역주행 차단
      if (this.shutterBackClosed && this.playerPos.z < -15.5) {
        this.playerPos.z = -15.5;
      }
      if (this.shutterFrontClosed && this.playerPos.z > 15.5) {
        this.playerPos.z = 15.5;
      }

      // 전체 Z 이동 한계 (통로 깊이까지 보행 가능)
      this.playerPos.z = Math.max(-24.0, Math.min(24.0, this.playerPos.z));

      // 3. 통로를 걸어서 다음 스테이지로 진입 감지
      this.checkCorridorTransition();

      // 카메라 반영
      this.camera.position.x = this.playerPos.x + Math.cos(this.headBobTimer * 0.5) * 0.02;
      this.camera.position.y = this.playerPos.y + Math.sin(this.headBobTimer) * 0.04;
      this.camera.position.z = this.playerPos.z;
    }

    animate(now) {
      requestAnimationFrame(this.animate.bind(this));
      const delta = Math.min((now - this.lastTime) / 1000, 0.1);
      this.lastTime = now;
      this.updatePlayerPhysics(delta);
      this.renderer.render(this.scene, this.camera);
    }
  }

  window.addEventListener('DOMContentLoaded', () => {
    new AlleyGame();
  });

})();
