import { useState } from 'react';
import { GraduationCap, Mail, Lock, User, School, ArrowRight, ArrowLeft } from 'lucide-react';
import type { Teacher } from '../types';
import { api, toast, gamePath } from '../lib';

/* ---------- 교사 로그인 / 회원가입 (AuthForm) ---------- */
export function AuthForm({ onAuthed }: { onAuthed: (t: Teacher) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [f, setF] = useState({ email: '', password: '', displayName: '', schoolName: '' });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api<Teacher>('/auth/' + mode, { method: 'POST', body: f });
      toast(`${res.displayName} 선생님, 환영합니다!`);
      onAuthed(res);
    } catch (err) {
      toast((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[radial-gradient(circle_at_30%_20%,#312e81,#0f172a_60%)] p-4">
      <form className="card w-full max-w-md border border-slate-700/80 bg-slate-800/90 shadow-2xl p-7" onSubmit={submit}>
        <div className="text-center mb-6">
          <div className="w-12 h-12 bg-indigo-600/30 border border-indigo-500/50 rounded-2xl flex items-center justify-center mx-auto mb-3 text-indigo-400">
            <GraduationCap className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-extrabold text-white">
            에듀런 3D 교사용 {mode === 'login' ? '로그인' : '회원가입'}
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            퀴즈 세트 제작, 공유 허브 발행 및 실시간 수업 관제를 시작하세요.
          </p>
        </div>

        <div className="space-y-3.5 text-left text-sm">
          <div>
            <label className="text-xs font-semibold text-slate-300">이메일 계정</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input 
                type="email" 
                required 
                autoComplete="email" 
                placeholder="teacher@school.kr" 
                value={f.email} 
                onChange={set('email')} 
                className="pl-9 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-300">
              비밀번호 {mode === 'register' && '(8자 이상)'}
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input 
                type="password" 
                required 
                minLength={mode === 'register' ? 8 : undefined} 
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'} 
                placeholder="비밀번호" 
                value={f.password} 
                onChange={set('password')} 
                className="pl-9 text-sm"
              />
            </div>
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="text-xs font-semibold text-slate-300">교사 표시 이름</label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input 
                    required 
                    maxLength={20} 
                    placeholder="예: 홍길동 선생님" 
                    value={f.displayName} 
                    onChange={set('displayName')} 
                    className="pl-9 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300">소속 학교 (선택)</label>
                <div className="relative">
                  <School className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input 
                    maxLength={40} 
                    placeholder="예: 서울초등학교" 
                    value={f.schoolName} 
                    onChange={set('schoolName')} 
                    className="pl-9 text-sm"
                  />
                </div>
              </div>
            </>
          )}
        </div>

        <button 
          className="btn w-full mt-6 py-3 flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/30" 
          disabled={busy}
        >
          {busy ? '처리 중…' : (mode === 'login' ? '로그인' : '회원가입 완료')}
          <ArrowRight className="w-4 h-4" />
        </button>

        <div className="mt-5 text-center text-xs text-slate-400">
          {mode === 'login' ? '아직 계정이 없으신가요? ' : '이미 계정이 있으신가요? '}
          <button 
            type="button"
            className="text-indigo-400 font-bold hover:underline ml-1" 
            onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
          >
            {mode === 'login' ? '새 계정 만들기' : '기존 계정으로 로그인'}
          </button>
        </div>

        <div className="mt-4 pt-4 border-t border-slate-700/60 text-center">
          <a href={gamePath()} className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-300">
            <ArrowLeft className="w-3.5 h-3.5" /> 학생 입장 화면으로 이동
          </a>
        </div>
      </form>
    </div>
  );
}
