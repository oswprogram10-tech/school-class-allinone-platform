/**
 * 투표 결과 가중치 기반 확률 룰렛 엔진
 */
class ProbabilityRoulette {
  constructor(canvasId, options = {}) {
    this.canvas = document.getElementById(canvasId);
    this.ctx = this.canvas.getContext('2d');
    this.segments = []; // { id, text, votes, weight, probability, color, startAngle, endAngle }
    this.currentRotation = 0; // 라디안
    this.isSpinning = false;
    this.onFinish = options.onFinish || null;
    this.onTick = options.onTick || null;

    // Web Audio 컨텍스트 초기화 (틱 소리 & 당첨음)
    this.audioCtx = null;
    this.lastTickIndex = -1;

    // 캔버스 크기 및 레티나 디스플레이 처리
    this.setupCanvas();
    window.addEventListener('resize', () => this.setupCanvas());
  }

  initAudio() {
    if (!this.audioCtx) {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext) {
        this.audioCtx = new AudioContext();
      }
    }
    if (this.audioCtx && this.audioCtx.state === 'suspended') {
      this.audioCtx.resume();
    }
  }

  playTickSound() {
    try {
      if (!this.audioCtx) return;
      const osc = this.audioCtx.createOscillator();
      const gain = this.audioCtx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(600, this.audioCtx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(150, this.audioCtx.currentTime + 0.04);
      gain.gain.setValueAtTime(0.15, this.audioCtx.currentTime);
      gain.gain.linearRampToValueAtTime(0.01, this.audioCtx.currentTime + 0.04);
      osc.connect(gain);
      gain.connect(this.audioCtx.destination);
      osc.start();
      osc.stop(this.audioCtx.currentTime + 0.04);
    } catch (e) {
      // 오디오 에러 무시
    }
  }

  playWinSound() {
    try {
      if (!this.audioCtx) return;
      const notes = [523.25, 659.25, 783.99, 1046.5]; // C5, E5, G5, C6
      notes.forEach((freq, i) => {
        const osc = this.audioCtx.createOscillator();
        const gain = this.audioCtx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime + i * 0.1);
        gain.gain.setValueAtTime(0.2, this.audioCtx.currentTime + i * 0.1);
        gain.gain.exponentialRampToValueAtTime(0.001, this.audioCtx.currentTime + i * 0.1 + 0.4);
        osc.connect(gain);
        gain.connect(this.audioCtx.destination);
        osc.start(this.audioCtx.currentTime + i * 0.1);
        osc.stop(this.audioCtx.currentTime + i * 0.1 + 0.4);
      });
    } catch (e) {
      // 오디오 에러 무시
    }
  }

  setupCanvas() {
    const rect = this.canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const size = Math.min(rect.width || 420, 500);
    this.canvas.width = size * dpr;
    this.canvas.height = size * dpr;
    this.ctx.resetTransform();
    this.ctx.scale(dpr, dpr);
    this.displaySize = size;
    this.draw();
  }

  /**
   * 투표 결과 데이터를 룰렛 세그먼트로 변환
   * @param {Array} options - [{ id, text, votes, color }]
   * @param {boolean} excludeZeroVotes - 0표 항목 제외 여부
   */
  setSegmentsFromPoll(options, excludeZeroVotes = true) {
    if (!options || options.length === 0) {
      this.segments = [];
      this.draw();
      return;
    }

    let filtered = options;
    if (excludeZeroVotes) {
      const withVotes = options.filter(o => o.votes > 0);
      filtered = withVotes.length > 0 ? withVotes : options; // 모두 0표면 전체 표시
    }

    const totalVotes = filtered.reduce((sum, o) => sum + o.votes, 0);
    let currentAngle = 0;

    this.segments = filtered.map((item, idx) => {
      // 득표수가 모두 0이면 균등 분할, 아니면 득표수 비율
      const weight = totalVotes > 0 ? item.votes : 1;
      const probability = totalVotes > 0 ? (item.votes / totalVotes) : (1 / filtered.length);
      const angleSpan = probability * 2 * Math.PI;

      const seg = {
        id: item.id,
        text: item.text,
        votes: item.votes,
        weight: weight,
        probability: probability,
        color: item.color || this.getColor(idx),
        startAngle: currentAngle,
        endAngle: currentAngle + angleSpan,
        angleSpan: angleSpan
      };
      currentAngle += angleSpan;
      return seg;
    });

    this.draw();
  }

  getColor(index) {
    const palette = [
      '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0',
      '#9966FF', '#FF9F40', '#F43F5E', '#10B981',
      '#8B5CF6', '#F59E0B', '#06B6D4', '#EC4899'
    ];
    return palette[index % palette.length];
  }

  /**
   * 룰렛 캔버스 렌더링
   */
  draw() {
    const size = this.displaySize;
    if (!size) return;
    const ctx = this.ctx;
    const centerX = size / 2;
    const centerY = size / 2;
    const radius = size / 2 - 18;

    ctx.clearRect(0, 0, size, size);

    if (this.segments.length === 0) {
      // 세그먼트 없을 때 안내 표시
      ctx.save();
      ctx.beginPath();
      ctx.arc(centerX, centerY, radius, 0, 2 * Math.PI);
      ctx.fillStyle = '#f1f5f9';
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = '#cbd5e1';
      ctx.stroke();

      ctx.fillStyle = '#64748b';
      ctx.font = 'bold 15px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('투표 결과 항목이 없습니다', centerX, centerY);
      ctx.restore();
      return;
    }

    // 외곽 테두리 그림자
    ctx.save();
    ctx.beginPath();
    ctx.arc(centerX, centerY, radius + 4, 0, 2 * Math.PI);
    ctx.shadowColor = 'rgba(0, 0, 0, 0.15)';
    ctx.shadowBlur = 16;
    ctx.shadowOffsetY = 6;
    ctx.fillStyle = '#ffffff';
    ctx.fill();
    ctx.restore();

    // 룰렛 회전판 그리기
    ctx.save();
    ctx.translate(centerX, centerY);
    ctx.rotate(this.currentRotation);

    this.segments.forEach((seg) => {
      // 부채꼴 채우기
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, radius, seg.startAngle, seg.endAngle);
      ctx.closePath();
      ctx.fillStyle = seg.color;
      ctx.fill();

      // 부채꼴 구분선
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = '#ffffff';
      ctx.stroke();

      // 텍스트 & 확률(%) 출력
      ctx.save();
      const midAngle = seg.startAngle + seg.angleSpan / 2;
      ctx.rotate(midAngle);

      // 너무 작은 부채꼴은 글자 축소
      const textRadius = radius * 0.65;
      const probPct = (seg.probability * 100).toFixed(1) + '%';

      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = '#ffffff';

      // 그림자 효과로 가독성 향상
      ctx.shadowColor = 'rgba(0, 0, 0, 0.4)';
      ctx.shadowBlur = 4;

      if (seg.angleSpan > 0.15) {
        // 제목
        ctx.font = 'bold 14px -apple-system, BlinkMacSystemFont, sans-serif';
        let displayText = seg.text;
        if (displayText.length > 9) displayText = displayText.slice(0, 8) + '…';
        ctx.fillText(displayText, textRadius, -8);

        // 확률 및 득표수
        ctx.font = '600 12px -apple-system, BlinkMacSystemFont, sans-serif';
        ctx.fillText(`${probPct} (${seg.votes}표)`, textRadius, 10);
      } else if (seg.angleSpan > 0.08) {
        ctx.font = 'bold 11px sans-serif';
        ctx.fillText(probPct, textRadius, 0);
      }

      ctx.restore();
    });

    // 중앙 허브 장식
    ctx.beginPath();
    ctx.arc(0, 0, 36, 0, 2 * Math.PI);
    ctx.fillStyle = '#ffffff';
    ctx.shadowColor = 'rgba(0, 0, 0, 0.2)';
    ctx.shadowBlur = 8;
    ctx.fill();

    ctx.beginPath();
    ctx.arc(0, 0, 26, 0, 2 * Math.PI);
    ctx.fillStyle = '#1e293b';
    ctx.fill();

    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 12px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('LUCKY', 0, 0);

    ctx.restore();

    // 상단 고정 포인터 (12시 방향 화살표 바늘)
    this.drawPointer(centerX, centerY - radius);
  }

  drawPointer(tipX, tipY) {
    const ctx = this.ctx;
    ctx.save();
    ctx.translate(tipX, tipY);

    // 핀 그림자
    ctx.shadowColor = 'rgba(0, 0, 0, 0.3)';
    ctx.shadowBlur = 6;
    ctx.shadowOffsetY = 2;

    // 핀 몸체 (빨간색 세련된 삼각형)
    ctx.beginPath();
    ctx.moveTo(0, 16); // 아래 뾰족한 끝 (룰렛을 가리킴)
    ctx.lineTo(-14, -12);
    ctx.lineTo(14, -12);
    ctx.closePath();
    ctx.fillStyle = '#ef4444';
    ctx.fill();

    ctx.lineWidth = 2;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();

    // 핀 상단 고정 원형 리벳
    ctx.beginPath();
    ctx.arc(0, -8, 4, 0, 2 * Math.PI);
    ctx.fillStyle = '#ffffff';
    ctx.fill();

    ctx.restore();
  }

  /**
   * 가중치 랜덤으로 당첨 항목 추첨 (수학적 가중치 확률 추첨)
   */
  pickWeightedWinner() {
    if (this.segments.length === 0) return null;

    const totalWeight = this.segments.reduce((sum, seg) => sum + seg.weight, 0);
    const random = Math.random() * totalWeight;

    let cumulative = 0;
    for (const seg of this.segments) {
      cumulative += seg.weight;
      if (random <= cumulative) {
        return seg;
      }
    }
    return this.segments[this.segments.length - 1];
  }

  /**
   * 룰렛 스핀 시작
   * @returns {Promise<Object>} 당첨된 세그먼트 정보
   */
  spin() {
    if (this.isSpinning || this.segments.length === 0) {
      return Promise.reject(new Error('이미 회전 중이거나 항목이 없습니다.'));
    }

    this.initAudio();
    this.isSpinning = true;

    // 1. 확률 기반 가중치로 당첨자 선정
    const winner = this.pickWeightedWinner();

    // 2. 12시 방향(상단 포인터)에 해당 세그먼트가 오도록 각도 역계산
    // 포인터 위치는 각도로 3*PI/2 (270도) 또는 -PI/2
    // 세그먼트의 startAngle과 endAngle 중간에 핀이 위치하도록 안전 마진(10%~90%) 부여
    const segmentSpan = winner.endAngle - winner.startAngle;
    const safeOffset = segmentSpan * (0.2 + Math.random() * 0.6); // 경계선 피해서 20%~80% 사이
    const targetSegmentAngle = winner.startAngle + safeOffset;

    // 상단 핀(12시 방향, -PI/2)과 맞추기 위한 최종 룰렛 회전각:
    // (pointerAngle - currentRotation) % 2PI == targetSegmentAngle
    // => currentRotation_final = -PI/2 - targetSegmentAngle + (추가 회전수 * 2PI)
    const pointerAngle = -Math.PI / 2;
    const baseTargetRotation = pointerAngle - targetSegmentAngle;

    // 자연스러운 회전을 위해 현재 각도에서 최소 6~9바퀴 추가 회전
    const extraSpins = (6 + Math.floor(Math.random() * 3)) * (2 * Math.PI);
    const startRotation = this.currentRotation % (2 * Math.PI);

    // 항상 정방향(시계방향)으로 회전하도록 조정
    let totalTargetRotation = startRotation + extraSpins + ((baseTargetRotation - startRotation) % (2 * Math.PI));
    if (totalTargetRotation <= startRotation + extraSpins) {
      totalTargetRotation += 2 * Math.PI;
    }

    const duration = 5200; // 5.2초 스핀
    const startTime = performance.now();
    const distance = totalTargetRotation - startRotation;

    // 이징 함수 (부드러운 감속 easeOutCubic)
    const easeOut = (t) => 1 - Math.pow(1 - t, 3.5);

    return new Promise((resolve) => {
      const animate = (currentTime) => {
        const elapsed = currentTime - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const easeProgress = easeOut(progress);

        this.currentRotation = startRotation + distance * easeProgress;
        this.draw();

        // 핀을 지나는 세그먼트 검사 -> 틱 사운드
        this.checkTickSound();

        if (progress < 1) {
          requestAnimationFrame(animate);
        } else {
          this.currentRotation = totalTargetRotation;
          this.draw();
          this.isSpinning = false;
          this.playWinSound();

          if (this.onFinish) {
            this.onFinish(winner);
          }
          resolve(winner);
        }
      };

      requestAnimationFrame(animate);
    });
  }

  checkTickSound() {
    // 현재 포인터(-PI/2) 아래에 있는 세그먼트 인덱스 계산
    const pointerAngle = -Math.PI / 2;
    const normalizedAngle = (pointerAngle - (this.currentRotation % (2 * Math.PI)) + 4 * Math.PI) % (2 * Math.PI);

    const currentIndex = this.segments.findIndex(
      (seg) => normalizedAngle >= seg.startAngle && normalizedAngle < seg.endAngle
    );

    if (currentIndex !== -1 && currentIndex !== this.lastTickIndex) {
      this.lastTickIndex = currentIndex;
      this.playTickSound();
      if (this.onTick) this.onTick(currentIndex);
    }
  }
}

window.ProbabilityRoulette = ProbabilityRoulette;
