import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '../index.css';
import { 
  BookOpen, Globe, PlusCircle, LogOut, ExternalLink, 
  User, Sparkles, School
} from 'lucide-react';
import type { Meta, RoomInfo, RecoverableRoom, SavedMap, Teacher } from '../types';
import { api, toast, gamePath } from '../lib';
import { Library, Hub, type Nav } from './Maps';
import { QuizEditor } from './Editor';
import { Room } from './Room';
import { AuthForm } from './Auth';

type View = { name: 'library' } | { name: 'hub' } | { name: 'editor'; map?: SavedMap } | { name: 'room'; room: RoomInfo };
const TABS: { id: View['name']; label: string; icon: typeof BookOpen }[] = [
  { id: 'library', label: '내 보관함', icon: BookOpen },
  { id: 'hub', label: '공유 허브', icon: Globe },
  { id: 'editor', label: '퀴즈 만들기', icon: PlusCircle },
];

function Suite({ teacher, onLogout }: { teacher: Teacher; onLogout: () => void }) {
  const [view, setView] = useState<View>({ name: 'library' });
  const [meta, setMeta] = useState<Meta | null>(null);
  const [rooms, setRooms] = useState<RecoverableRoom[]>([]);
  useEffect(() => { api<Meta>('/meta').then(setMeta); }, []);
  useEffect(() => {
    let cancelled = false;
    api<RecoverableRoom[]>('/rooms').then(list => {
      if (cancelled) return;
      setRooms(list);
      const code = new URLSearchParams(location.search).get('room');
      const found = list.find(r => r.roomCode === code);
      if (found) setView({ name: 'room', room: found });
    }).catch(e => toast(e.message));
    return () => { cancelled = true; };
  }, [teacher.id, view.name]);

  const nav: Nav = {
    go: (v, arg) => {
      const url = new URL(location.href);
      if (v === 'room') url.searchParams.set('room', (arg as RoomInfo).roomCode);
      else url.searchParams.delete('room');
      history.replaceState(null, '', url);
      setView(v === 'editor' ? { name: 'editor', map: arg as SavedMap | undefined } : v === 'room' ? { name: 'room', room: arg as RoomInfo } : ({ name: v } as View));
    },
  };

  return (
    <>
      <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-4 bg-slate-900/95 backdrop-blur-md border-b border-slate-800 px-6 py-3 shadow-md">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2 cursor-pointer" onClick={() => nav.go('library')}>
            <span className="text-2xl">🏃</span>
            <div>
              <strong className="text-lg font-extrabold text-white tracking-tight">에듀런 3D</strong>
              <span className="ml-1.5 text-[11px] font-bold px-2 py-0.5 rounded-full bg-indigo-900/80 text-indigo-300 border border-indigo-700/50">
                Teacher CMS
              </span>
            </div>
          </div>

          <nav className="flex items-center gap-1">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button 
                key={id} 
                className={`flex items-center gap-1.5 cursor-pointer rounded-xl px-3.5 py-2 text-xs font-bold transition-all ${
                  view.name === id 
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30' 
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
                }`} 
                onClick={() => nav.go(id)}
              >
                <Icon className="w-4 h-4" />
                {label}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden sm:flex items-center gap-2 text-xs text-slate-300 bg-slate-800/80 border border-slate-700/60 px-3 py-1.5 rounded-xl">
            <User className="w-3.5 h-3.5 text-indigo-400" />
            <span className="font-semibold">{teacher.displayName}</span>
            {teacher.schoolName && (
              <span className="text-slate-500 text-[11px]">({teacher.schoolName})</span>
            )}
          </div>

          <button 
            className="btn btn-sec btn-sm flex items-center gap-1 text-xs text-slate-400 hover:text-rose-300" 
            onClick={onLogout}
            title="로그아웃"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden md:inline">로그아웃</span>
          </button>

          <a 
            className="btn btn-sec btn-sm no-underline flex items-center gap-1 text-xs text-emerald-400 hover:text-emerald-300 border border-emerald-900/60" 
            href={gamePath()} 
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            <span>학생 입장 화면</span>
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-[1240px] p-4 sm:p-6 pb-20">
        {view.name !== 'room' && rooms.length > 0 && (
          <section className="card mb-6" aria-label="내 수업 방">
            <h2 className="font-bold mb-3">내 수업 방으로 돌아가기</h2>
            <div className="flex flex-wrap gap-2">
              {rooms.map(room => (
                <button key={room.roomCode} className="btn btn-sec text-xs" onClick={() => nav.go('room', room)}>
                  {room.title} · {room.roomCode} · {room.status === 'FINISHED' ? '결과 보기' : room.status === 'WAITING' ? '대기실' : '관제 재개'}
                </button>
              ))}
            </div>
          </section>
        )}
        {view.name === 'library' && <Library nav={nav} />}
        {view.name === 'hub' && meta && <Hub nav={nav} meta={meta} />}
        {view.name === 'editor' && meta && <QuizEditor key={view.map?.id ?? 'new'} initial={view.map} meta={meta} />}
        {view.name === 'room' && <Room room={view.room} nav={nav} />}
      </main>
    </>
  );
}

function App() {
  const [teacher, setTeacher] = useState<Teacher | null | undefined>(undefined);
  useEffect(() => { 
    api<Teacher>('/auth/me')
      .then(setTeacher)
      .catch(() => setTeacher(null)); 
  }, []);

  if (teacher === undefined) return <p className="p-8 text-center text-muted">인증 정보를 확인하는 중…</p>;
  if (!teacher) return <AuthForm onAuthed={setTeacher} />;
  return (
    <Suite 
      teacher={teacher} 
      onLogout={async () => { 
        await api('/auth/logout', { method: 'POST' }); 
        setTeacher(null); 
      }} 
    />
  );
}

createRoot(document.getElementById('root')!).render(<App />);
