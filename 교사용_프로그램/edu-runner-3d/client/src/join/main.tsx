import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import '../index.css';
import { gamePath } from '../lib';
import { Sparkles, KeyRound, User, ArrowRight, GraduationCap } from 'lucide-react';

function Join() {
  const p = new URLSearchParams(location.search);
  const [code, setCode] = useState((p.get('code') || '').toUpperCase());
  const [nick, setNick] = useState(localStorage.getItem('er_nick') || '');
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

  const go = async () => {
    const c = code.trim().toUpperCase();
    if (c.length !== 6) return setErr('선생님이 알려주신 방 코드 6자리를 입력하세요.');
    if (!nick.trim()) return setErr('수업에서 사용할 닉네임을 입력하세요.');
    setErr('');
    setLoading(true);
    try {
      const r = await fetch('/api/rooms/' + c);
      if (!r.ok) {
        setLoading(false);
        return setErr('존재하지 않거나 이미 종료된 방 코드입니다.');
      }
      localStorage.setItem('er_nick', nick.trim());
      location.href = gamePath(`play.html?room=${c}&nick=${encodeURIComponent(nick.trim())}`);
    } catch {
      setLoading(false);
      setErr('서버와 통신할 수 없습니다.');
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[radial-gradient(circle_at_30%_20%,#312e81,#0f172a_60%)] p-4">
      <div className="card w-full max-w-md text-center border border-slate-700/80 bg-slate-800/90 shadow-2xl p-7">
        <div className="w-14 h-14 bg-indigo-600/30 border border-indigo-500/50 rounded-2xl flex items-center justify-center mx-auto mb-3 text-3xl">
          🏃
        </div>
        <h1 className="text-3xl font-black text-white tracking-tight">에듀런 3D</h1>
        <p className="text-sm text-slate-400 mt-1 mb-6">
          신나게 달리며 푸는 3D OX 퀴즈 러너 · 로그인 없이 바로 입장
        </p>

        <div className="space-y-4 text-left">
          <div>
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <KeyRound className="w-3.5 h-3.5 text-indigo-400" />
              수업 룸 코드 (6자리)
            </label>
            <input 
              className="!text-center !text-3xl font-mono font-extrabold uppercase tracking-[0.25em] bg-slate-900 border-2 border-indigo-500/60 text-white rounded-xl py-3 focus:border-indigo-400 focus:outline-none" 
              maxLength={6} 
              placeholder="A7K9M2" 
              autoComplete="off" 
              value={code}
              onChange={e => setCode(e.target.value.toUpperCase())} 
              onKeyDown={e => e.key === 'Enter' && go()} 
            />
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <User className="w-3.5 h-3.5 text-indigo-400" />
              내 닉네임
            </label>
            <input 
              maxLength={10} 
              placeholder="예: 김민수 (최대 10자)" 
              value={nick}
              onChange={e => setNick(e.target.value)} 
              onKeyDown={e => e.key === 'Enter' && go()} 
              className="bg-slate-900 text-sm font-semibold py-2.5"
            />
          </div>
        </div>

        <p className="min-h-[1.5em] text-xs font-semibold text-rose-400 mt-3">{err}</p>

        <button 
          className="btn w-full text-base py-3 flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/40" 
          onClick={go}
          disabled={loading}
        >
          {loading ? '입장하는 중…' : '3D 트랙으로 입장하기'}
          <ArrowRight className="w-4 h-4" />
        </button>

        <div className="my-5 border-t border-slate-700/60" />

        <a 
          href={gamePath('teacher.html')} 
          className="btn btn-sec flex items-center justify-center gap-2 no-underline text-xs text-slate-300 hover:text-white py-2.5"
        >
          <GraduationCap className="w-4 h-4 text-indigo-400" />
          교사용 관리자 페이지 (CMS)
        </a>
      </div>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<Join />);
