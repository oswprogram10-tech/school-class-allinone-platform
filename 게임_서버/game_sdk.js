/**
 * Antigravity Classroom Game SDK (game_sdk.js)
 * 교육용 게임이 교사용 대시보드 및 학급 서버와 실시간 통신하기 위한 표준 인터페이스
 */
(function(window) {
  'use strict';

  const ClassroomGame = {
    studentId: 'STD-01',
    studentName: '학생',
    currentScore: 0,
    isInitialized: false,

    /**
     * 게임 초기화
     * @param {Function} onStartCallback - 교사가 게임 시작 신호를 보냈을 때 호출될 콜백
     */
    init: function(onStartCallback) {
      const params = new URLSearchParams(window.location.search);
      this.studentId = params.get('student_id') || sessionStorage.getItem('antigravity_student_id') || 'STD-01';
      this.studentName = params.get('student_name') || sessionStorage.getItem('antigravity_student_name') || '학생';
      this.isInitialized = true;

      // 교사 제어 명령 수신 (postMessage)
      window.addEventListener('message', (event) => {
        const data = event.data;
        if (!data) return;
        if (data.type === 'CLASSROOM_GAME_START' && typeof onStartCallback === 'function') {
          onStartCallback(data);
        }
      });

      // 서버 연결 초기화 신호 전송
      this._reportStatus('CONNECTED');
      console.log(`[ClassroomGame SDK] Initialized: ${this.studentName} (${this.studentId})`);
    },

    /**
     * 실시간 점수 제출
     * @param {number} score - 획득 점수
     * @param {Object} details - 추가 세부 데이터 (정답률, 콤보 등)
     */
    submitScore: function(score, details = {}) {
      this.currentScore = score;
      const payload = {
        type: 'GAME_SCORE_SUBMIT',
        student_id: this.studentId,
        student_name: this.studentName,
        score: score,
        details: details,
        timestamp: Date.now()
      };

      // 1) 상위 창(학생 대시보드 iframe)으로 postMessage 전송
      if (window.parent && window.parent !== window) {
        window.parent.postMessage(payload, '*');
      }

      // 2) 로컬 게임 서버 API 직접 전송 (포트 8000 또는 8001)
      this._sendToApi('/api/game/score', payload);
    },

    /**
     * 게임 완료 보고
     * @param {number} finalScore - 최종 점수
     * @param {Object} summary - 결과 요약 정보
     */
    finishGame: function(finalScore, summary = {}) {
      this.currentScore = finalScore;
      const payload = {
        type: 'GAME_FINISHED',
        student_id: this.studentId,
        student_name: this.studentName,
        final_score: finalScore,
        summary: summary,
        timestamp: Date.now()
      };

      if (window.parent && window.parent !== window) {
        window.parent.postMessage(payload, '*');
      }

      this._sendToApi('/api/game/score', payload);
      this._reportStatus('FINISHED');
    },

    _reportStatus: function(status) {
      const payload = {
        type: 'GAME_PLAYER_STATUS',
        student_id: this.studentId,
        student_name: this.studentName,
        status: status,
        timestamp: Date.now()
      };
      if (window.parent && window.parent !== window) {
        window.parent.postMessage(payload, '*');
      }
    },

    _sendToApi: function(endpoint, payload) {
      fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).catch(() => {
        // 단독 실행 중이거나 포트가 다를 때 포트 8001 시도
        fetch('http://localhost:8001' + endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        }).catch(() => {});
      });
    }
  };

  window.ClassroomGame = ClassroomGame;
})(window);
