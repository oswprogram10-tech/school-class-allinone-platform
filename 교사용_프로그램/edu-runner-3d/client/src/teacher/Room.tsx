import { useEffect, useState } from 'react';
import { io, Socket } from 'socket.io-client';
import { 
  Users, Play, Maximize, Copy, Download, Square, 
  AlertTriangle, CheckCircle2, ChevronRight, Check, Flag, 
  Sparkles, RefreshCw, Trophy, Heart
} from 'lucide-react';
import type { RoomInfo, Snapshot, QStat } from '../types';
import { toast, downloadCsv, gameBasePath, gamePath, gameSocketPath } from '../lib';
import type { Nav } from './Maps';

const pct = (n: number, t: number) => (t ? Math.round((n / t) * 100) : 0);

/* ---------- 대기실 화면 (Host Lobby & Projection View) ---------- */
function Lobby({ s, onStart }: { s: Snapshot; onStart: () => void }) {
  const [copied, setCopied] = useState(false);
  const localJoinUrl = `${location.origin}${gameBasePath()}/?code=${s.roomCode}`;
  const url = window.ClassroomGameURL ? window.ClassroomGameURL(localJoinUrl) : localJoinUrl;

  const copyCode = () => {
    navigator.clipboard?.writeText(s.roomCode);
    setCopied(true);
    toast(`입장 코드 ${s.roomCode} 복사 완료!`);
    setTimeout(() => setCopied(false), 2000);
  };

  const copyLink = () => {
    navigator.clipboard?.writeText(url);
    toast('접속 링크가 복사되었습니다.');
  };

  return (
    <div className="max-w-4xl mx-auto text-center py-4">
      <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-900/60 border border-indigo-700/50 text-indigo-300 text-xs font-semibold mb-3">
        <Sparkles className="w-3.5 h-3.5 text-amber-400" /> 교실 대기실 투사 모드 (Beam Projection)
      </div>

      <h1 className="text-3xl font-extrabold text-white mb-2">{s.title}</h1>
      <p className="text-slate-300 text-sm mb-6">
        학생들은 스마트폰/태블릿으로 아래 QR을 스캔하거나 
        <b className="text-amber-300 mx-1 underline cursor-pointer" onClick={copyLink}>{location.host}</b> 
        접속 후 6자리 코드를 입력하세요.
      </p>

      {/* 빔프로젝터용 대형 6자리 핀코드 */}
      <div className="flex flex-col sm:flex-row items-center justify-center gap-6 my-6">
        <div className="bg-white p-3.5 rounded-2xl shadow-2xl border-4 border-slate-700">
          <img src={gamePath(`api/qr.svg?text=${encodeURIComponent(url)}`)} width={200} height={200} alt="입장 QR 코드" className="block" />
          <span className="text-[11px] text-slate-800 font-bold block mt-1">카메라로 즉시 접속</span>
        </div>

        <div className="flex flex-col items-center">
          <span className="text-xs font-bold text-slate-400 mb-1 uppercase tracking-widest">입장 코드 (6자리)</span>
          <div 
            onClick={copyCode}
            title="클릭하여 코드 복사"
            className="cursor-pointer bg-white text-neutral-900 font-mono text-5xl sm:text-6xl font-black px-7 py-3 rounded-2xl tracking-[0.2em] shadow-2xl border-4 border-indigo-500 hover:scale-105 transition-transform"
          >
            {s.roomCode}
          </div>
          <button 
            onClick={copyCode}
            className="mt-2.5 flex items-center gap-1.5 text-xs text-indigo-300 hover:text-white bg-slate-800 px-3 py-1.5 rounded-lg border border-slate-700"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? '복사 완료!' : '코드 복사하기'}
          </button>
        </div>
      </div>

      {/* 실시간 접속 학생 명단 */}
      <div className="card max-w-3xl mx-auto my-6 border border-slate-700/80 bg-slate-800/80 text-left">
        <div className="flex items-center justify-between pb-3 border-b border-slate-700/70 mb-3">
          <h3 className="text-base font-bold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-indigo-400" /> 
            현재 접속한 학생 
            <span className="text-indigo-400 font-mono">({s.studentCount}명)</span>
          </h3>
          <span className="text-xs text-slate-400">학생이 코드를 입력하면 즉시 나타납니다</span>
        </div>

        <div className="min-h-[80px] max-h-[160px] overflow-y-auto flex flex-wrap gap-2 p-1">
          {s.students.map(x => (
            <span 
              key={x.studentId} 
              className={`animate-pop px-3 py-1 rounded-full text-xs font-bold transition-all shadow-sm ${
                x.connected 
                  ? 'bg-indigo-600 text-white border border-indigo-400/30' 
                  : 'bg-slate-700 text-slate-400 border border-slate-600'
              }`}
            >
              {x.nickname}
              {!x.connected && ' (오프라인)'}
            </span>
          ))}
          {!s.students.length && (
            <p className="text-slate-500 text-xs py-4 w-full text-center">
              학생들이 대기실에 입장하기를 기다리는 중입니다…
            </p>
          )}
        </div>
      </div>

      {/* 제어 버튼 그룹 */}
      <div className="flex justify-center gap-3 mt-6">
        <button 
          className="btn btn-sec flex items-center gap-1.5" 
          onClick={() => document.documentElement.requestFullscreen?.()}
        >
          <Maximize className="w-4 h-4" /> 전체화면 (F11)
        </button>
        <button 
          className="btn btn-ok flex items-center gap-2 px-10 py-3 text-lg font-bold shadow-lg shadow-emerald-700/40" 
          onClick={onStart}
          disabled={s.studentCount === 0}
        >
          <Play className="w-5 h-5 fill-current" /> 게임 시작!
        </button>
      </div>
    </div>
  );
}

/* ---------- 성적표 내보내기 ---------- */
function exportSheet(s: Snapshot) {
  const rows: (string | number)[][] = [
    ['순위', '닉네임', '획득 점수', '정답수', '총 문항수', '남은 라이프', '상태']
  ];
  const sorted = [...s.students].sort((a, b) => b.score - a.score);
  sorted.forEach((x, i) => {
    rows.push([
      i + 1,
      x.nickname,
      x.score,
      x.correct,
      s.total,
      x.lives,
      x.eliminated ? '탈락' : x.finished ? '완주' : s.status === 'FINISHED' ? '수업 종료(미완주)' : '진행 중'
    ]);
  });

  rows.push([]);
  rows.push(['문항 번호', '지문', '정답률(%)', '정답수', '응답자수']);
  s.stats.forEach(x => {
    rows.push([
      `Q${x.index + 1}`,
      x.statement,
      x.rate ?? '-',
      x.correct,
      x.answered
    ]);
  });

  downloadCsv(`에듀런_수업성적표_${s.roomCode}.csv`, rows);
  toast('성적표 CSV 파일이 다운로드되었습니다.');
}

/* ---------- 실시간 관제 및 결과 대시보드 (Live Monitor & Report) ---------- */
function Dashboard({ s, onEnd, nav }: { s: Snapshot; onEnd: () => void; nav: Nav }) {
  const c = s.count, t = s.studentCount || 1;
  const sortedStudents = [...s.students].sort((a, b) => b.score - a.score);

  // 40% 이상 오답률(=정답률 60% 미만) 취약 개념
  const weakQuestions = s.stats.filter(st => st.answered >= 1 && st.rate !== null && st.rate < 60);

  // 각 문항 게이트별 머물고 있는 학생 수 집계 (트랙 진행 게이지용)
  const gateDistribution: Record<number, number> = {};
  s.students.forEach(st => {
    if (s.status === 'RUNNING' && !st.finished && !st.eliminated) {
      gateDistribution[st.qIndex] = (gateDistribution[st.qIndex] || 0) + 1;
    }
  });

  return (
    <div className="space-y-5">
      {/* 상단 헤더 & 컨트롤 */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-700/80">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className={`chip text-xs font-bold ${s.status === 'RUNNING' ? 'bg-emerald-900 text-emerald-300' : 'bg-slate-700 text-slate-300'}`}>
              {s.status === 'RUNNING' ? '● 실시간 레이스 중' : '■ 수업 종료됨'}
            </span>
            <span className="font-mono text-xs text-slate-400">룸 코드: #{s.roomCode}</span>
          </div>
          <h2 className="text-2xl font-bold text-white flex items-center gap-2">
            <Trophy className="w-6 h-6 text-amber-400" /> {s.title}
          </h2>
        </div>

        <div className="flex items-center gap-2">
          {s.status === 'RUNNING' ? (
            <button className="btn btn-bad flex items-center gap-1.5 text-xs" onClick={() => confirm('수업을 종료하고 결과를 마감할까요?') && onEnd()}>
              <Square className="w-3.5 h-3.5" /> 게임 강제 종료
            </button>
          ) : (
            <button className="btn btn-sec flex items-center gap-1.5 text-xs" onClick={() => nav.go('library')}>
              내 보관함으로
            </button>
          )}
          <button className="btn btn-sec flex items-center gap-1.5 text-xs" onClick={() => exportSheet(s)}>
            <Download className="w-3.5 h-3.5" /> 성적표 다운로드 (Excel)
          </button>
        </div>
      </div>

      {/* 실시간 생존 / 완주 현황 통계 바 */}
      <div className="card border border-slate-700/80 bg-slate-800/90 p-4">
        <h4 className="text-xs font-bold text-slate-400 mb-2 uppercase tracking-wider">실시간 학생 완주 / 러닝 현황</h4>
        <div className="flex h-5 overflow-hidden rounded-lg bg-slate-900 mb-2">
          <div className="bg-emerald-500 transition-all duration-300" style={{ width: `${pct(c.finished, t)}%` }} title={`완주: ${c.finished}명`} />
          <div className="bg-indigo-500 transition-all duration-300" style={{ width: `${pct(c.racing, t)}%` }} title={`레이스 중: ${c.racing}명`} />
          <div className="bg-rose-500 transition-all duration-300" style={{ width: `${pct(c.eliminated, t)}%` }} title={`탈락: ${c.eliminated}명`} />
          <div className="bg-slate-500 transition-all duration-300" style={{ width: `${pct(c.stopped, t)}%` }} title={`미완주 종료: ${c.stopped}명`} />
        </div>
        <div className="flex flex-wrap items-center justify-between text-xs text-slate-300 font-medium">
          <span className="flex items-center gap-1.5 text-emerald-400"><CheckCircle2 className="w-3.5 h-3.5" /> 완주: <b>{c.finished}명 ({pct(c.finished, t)}%)</b></span>
          <span className="flex items-center gap-1.5 text-indigo-400"><Play className="w-3.5 h-3.5" /> 달리는 중: <b>{c.racing}명 ({pct(c.racing, t)}%)</b></span>
          <span className="flex items-center gap-1.5 text-rose-400"><AlertTriangle className="w-3.5 h-3.5" /> 탈락: <b>{c.eliminated}명 ({pct(c.eliminated, t)}%)</b></span>
          {c.stopped > 0 && <span className="text-slate-300">미완주 종료: <b>{c.stopped}명</b></span>}
          <span className="text-slate-400">총 참여: <b>{s.studentCount}명</b></span>
        </div>
      </div>

      {/* 기획서 명세 4.3: 실시간 트랙 진행 게이지 (Track Progress Gauge) */}
      <div className="card border border-slate-700/80 bg-slate-800/90 p-4">
        <h4 className="text-xs font-bold text-slate-400 mb-3 uppercase tracking-wider">실시간 트랙 위치 게이지</h4>
        <div className="flex items-center justify-between gap-1 overflow-x-auto pb-2">
          <div className="flex flex-col items-center text-center min-w-[50px]">
            <span className="text-[11px] font-bold text-slate-400">출발 (S)</span>
            <div className="w-7 h-7 rounded-full bg-slate-700 text-slate-200 flex items-center justify-center text-xs font-mono font-bold my-1">
              {gateDistribution[0] || 0}
            </div>
            <span className="text-[10px] text-slate-500">대기/스타트</span>
          </div>

          {Array.from({ length: s.total }).map((_, idx) => (
            <div key={idx} className="flex-1 flex items-center min-w-[60px]">
              <div className="flex-1 h-1 bg-slate-700 relative">
                {gateDistribution[idx] > 0 && (
                  <div className="absolute -top-1.5 left-1/2 -translate-x-1/2 w-4 h-4 rounded-full bg-indigo-500 animate-ping opacity-75" />
                )}
              </div>
              <div className="flex flex-col items-center text-center">
                <span className="text-[10px] text-slate-400">Q{idx + 1}</span>
                <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-mono font-bold my-1 border ${
                  (gateDistribution[idx] || 0) > 0 
                    ? 'bg-indigo-600 border-indigo-400 text-white' 
                    : 'bg-slate-800 border-slate-700 text-slate-500'
                }`}>
                  {gateDistribution[idx] || 0}
                </div>
                <span className="text-[10px] text-slate-500">게이트</span>
              </div>
            </div>
          ))}

          <div className="flex-1 h-1 bg-slate-700" />

          <div className="flex flex-col items-center text-center min-w-[50px]">
            <span className="text-[11px] font-bold text-emerald-400 flex items-center gap-0.5">
              <Flag className="w-3 h-3" /> GOAL
            </span>
            <div className="w-7 h-7 rounded-full bg-emerald-700 border border-emerald-500 text-white flex items-center justify-center text-xs font-mono font-bold my-1">
              {c.finished}
            </div>
            <span className="text-[10px] text-emerald-400 font-bold">완주</span>
          </div>
        </div>
      </div>

      {/* 기획서 명세 4.3: 취약 개념 자동 브리핑 경고 카드 */}
      {weakQuestions.length > 0 && (
        <div className="rounded-xl border border-rose-800/80 bg-rose-950/60 p-4 shadow-lg text-rose-200">
          <div className="flex items-center gap-2 font-bold text-sm text-rose-300 mb-2">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            ⚠️ 취약 개념 브리핑 (정답률 60% 미만 문항 감지)
          </div>
          <div className="space-y-1.5 text-xs">
            {weakQuestions.map(w => (
              <div key={w.index} className="flex items-start gap-2 bg-rose-900/30 p-2 rounded-lg border border-rose-800/40">
                <span className="font-bold text-rose-400 shrink-0">Q{w.index + 1} (정답률 {w.rate}%):</span>
                <span>{w.statement}</span>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-rose-400/80 mt-2">
            💡 수업 마무리 시 위 문항의 핵심 개념을 재안내하여 학생들의 결손을 보완하세요.
          </p>
        </div>
      )}

      {/* 문항별 정답률 통계 & 학생별 순위 그리드 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* 문항별 정답률 통계 바 */}
        <div className="card border border-slate-700/80 bg-slate-800/90">
          <h3 className="text-base font-bold text-white mb-3 flex items-center justify-between">
            <span>문항별 실시간 정답률</span>
            <span className="text-xs text-slate-400 font-normal">정답률 60% 미만은 붉은색 표시</span>
          </h3>

          <div className="space-y-3 max-h-[360px] overflow-y-auto pr-1">
            {s.stats.map(x => (
              <div key={x.index} className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-700/50">
                <div className="flex items-start justify-between gap-2 text-xs mb-1.5">
                  <span className="font-semibold text-slate-200 line-clamp-1">
                    Q{x.index + 1}. {x.statement}
                  </span>
                  <span className={`font-mono font-bold shrink-0 ${x.rate !== null && x.rate < 60 ? 'text-rose-400' : 'text-emerald-400'}`}>
                    {x.rate === null ? '응답 대기' : `${x.rate}% (${x.correct}/${x.answered}명)`}
                  </span>
                </div>
                <div className="bar bg-slate-800 h-2">
                  <i 
                    className={`h-full ${x.rate !== null && x.rate < 60 ? 'bg-rose-500' : 'bg-emerald-500'}`} 
                    style={{ width: `${x.rate || 0}%` }} 
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 실시간 학생 현황 테이블 */}
        <div className="card border border-slate-700/80 bg-slate-800/90">
          <h3 className="text-base font-bold text-white mb-3 flex items-center justify-between">
            <span>실시간 학생 랭킹 & 현황</span>
            <span className="text-xs text-slate-400 font-normal">점수순 정렬</span>
          </h3>

          <div className="max-h-[360px] overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-[11px] text-slate-400 border-b border-slate-700/80 uppercase">
                <tr>
                  <th className="py-2 px-1">닉네임</th>
                  <th className="py-2 px-1">진행도</th>
                  <th className="py-2 px-1 text-center">정답</th>
                  <th className="py-2 px-1 text-center">하트</th>
                  <th className="py-2 px-1 text-right">점수</th>
                  <th className="py-2 px-1 text-center">상태</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-700/50">
                {sortedStudents.map(st => (
                  <tr key={st.studentId} className="hover:bg-slate-700/30">
                    <td className="py-2 px-1 font-semibold text-slate-200">
                      {st.nickname}
                      {!st.connected && <span className="text-[10px] text-slate-500 ml-1">📴</span>}
                    </td>
                    <td className="py-2 px-1 w-24">
                      <div className="bar bg-slate-900 h-2">
                        <i style={{ width: `${pct(st.qIndex, s.total)}%` }} />
                      </div>
                    </td>
                    <td className="py-2 px-1 text-center font-mono">{st.correct}/{s.total}</td>
                    <td className="py-2 px-1 text-center font-mono text-rose-400">{st.lives}❤</td>
                    <td className="py-2 px-1 text-right font-mono font-bold text-amber-400">{st.score}</td>
                    <td className="py-2 px-1 text-center">
                      {st.eliminated ? (
                        <span className="text-rose-400 font-bold">탈락</span>
                      ) : st.finished ? (
                        <span className="text-emerald-400 font-bold">완주</span>
                      ) : (
                        <span className="text-indigo-400">{s.status === 'FINISHED' ? '수업 종료(미완주)' : '러닝 중'}</span>
                      )}
                    </td>
                  </tr>
                ))}
                {!sortedStudents.length && (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-500">접속한 학생이 없습니다.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---------- 룸 컴포넌트 래퍼 ---------- */
export function Room({ room, nav }: { room: RoomInfo; nav: Nav }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [sock, setSock] = useState<Socket | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setSnap(null);
    setError('');
    const s = io({ path: gameSocketPath() });
    const join = () => s.emit('host:join', room, (res: { error?: string; snapshot?: Snapshot }) => {
      if (res.error) setError(res.error);
      else { setError(''); setSnap(res.snapshot!); }
    });
    s.on('connect', join);
    s.on('dashboard:update', (x: Snapshot) => setSnap(x));
    s.on('room:closed', () => setError('수업 방이 만료되었습니다.'));
    setSock(s);
    return () => { s.disconnect(); };
  }, [room.roomCode, room.hostToken]);

  if (error) return <div className="card"><p>{error}</p><button className="btn mt-3" onClick={() => nav.go('library')}>내 보관함으로</button></div>;
  if (!snap || !sock) return <p className="text-muted text-center py-12">관제 서버에 연결하는 중…</p>;

  const emit = (ev: string) => sock.emit(ev, room, (r: { error?: string }) => r?.error && toast(r.error));

  return snap.status === 'WAITING' 
    ? <Lobby s={snap} onStart={() => emit('game:start_signal')} /> 
    : <Dashboard s={snap} onEnd={() => emit('game:end')} nav={nav} />;
}
