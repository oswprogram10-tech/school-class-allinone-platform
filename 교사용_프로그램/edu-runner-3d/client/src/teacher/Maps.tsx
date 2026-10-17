import { useEffect, useState } from 'react';
import { 
  Search, BookOpen, Flame, User, Copy, Play, Rocket, 
  Trash2, Edit3, Plus, Sparkles, Tag, Check
} from 'lucide-react';
import type { SavedMap, Meta, QuizMap, RoomInfo } from '../types';
import { api, toast, gamePath } from '../lib';

export interface Nav { go: (v: 'library' | 'hub' | 'editor' | 'room', arg?: unknown) => void }

const GRID = 'grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5';

/* ---------- 맵 카드 ---------- */
export function MapCard({ m, mode, nav, onChanged }: { m: SavedMap; mode: 'mine' | 'hub'; nav: Nav; onChanged: () => void }) {
  const [copied, setCopied] = useState(false);
  const run = async (fn: () => Promise<void>) => { try { await fn(); } catch (e) { toast((e as Error).message); } };
  const forkable = m.allowFork || m.mine;

  const copySlug = () => {
    navigator.clipboard?.writeText(m.shareSlug);
    setCopied(true);
    toast(`공유 코드 #${m.shareSlug} 복사됨`);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="card flex flex-col justify-between border border-slate-700/60 bg-slate-800/90 shadow-lg transition-all hover:border-slate-500">
      <div>
        <div className="flex items-start justify-between gap-2 mb-2">
          <div className="flex flex-wrap gap-1.5">
            <span className="chip bg-indigo-900/60 text-indigo-300 font-semibold">{m.gradeLevel}</span>
            <span className="chip bg-emerald-900/60 text-emerald-300 font-semibold">{m.subject}</span>
            <span className="chip bg-slate-700 text-slate-300">{m.license}</span>
            {!m.isPublic && <span className="chip bg-amber-900/60 text-amber-300">🔒 비공개</span>}
          </div>
          <button 
            onClick={copySlug}
            title="공유 코드 복사" 
            className="flex items-center gap-1 text-xs font-mono text-slate-400 hover:text-indigo-300 px-1.5 py-0.5 rounded bg-slate-900/70 border border-slate-700/50"
          >
            {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Tag className="w-3 h-3" />}
            #{m.shareSlug}
          </button>
        </div>

        <h3 className="text-lg font-bold text-white mb-1.5 line-clamp-1">{m.title}</h3>
        <p className="text-sm text-slate-400 mb-3 line-clamp-2 min-h-[2.5rem]">
          {m.description || '단원 형성평가용 퀴즈 세트입니다.'}
        </p>

        {m.tags && m.tags.length > 0 && (
          <div className="flex flex-wrap gap-1 mb-3">
            {m.tags.map(tag => (
              <span key={tag} className="text-[11px] bg-slate-900/60 text-slate-400 px-2 py-0.5 rounded-md border border-slate-700/40">
                #{tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div>
        <div className="flex items-center justify-between border-t border-slate-700/60 pt-2.5 mb-3 text-xs text-slate-400">
          <span className="flex items-center gap-1"><BookOpen className="w-3.5 h-3.5 text-indigo-400" /> {m.questions.length}문항</span>
          <span className="flex items-center gap-1"><User className="w-3.5 h-3.5 text-slate-400" /> {m.authorName || '선생님'}</span>
          <span className="flex items-center gap-1 text-amber-400 font-medium"><Flame className="w-3.5 h-3.5 text-amber-500" /> {m.playCount}회</span>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <button 
            className="btn btn-ok btn-sm flex-1 flex items-center justify-center gap-1.5 shadow-sm"
            onClick={() => run(async () => nav.go('room', await api<RoomInfo>('/rooms', { method: 'POST', body: { mapId: m.id } })))}
          >
            <Rocket className="w-3.5 h-3.5" /> 즉시 방 만들기
          </button>
          <button 
            className="btn btn-sec btn-sm flex items-center justify-center gap-1"
            title="미리 플레이"
            onClick={() => window.open(gamePath('play.html?map=' + m.id), '_blank', 'noopener,noreferrer')}
          >
            <Play className="w-3.5 h-3.5 text-emerald-400" /> 연습
          </button>

          {mode === 'mine' ? (
            <>
              <button 
                className="btn btn-sec btn-sm flex items-center justify-center gap-1" 
                onClick={() => nav.go('editor', m)}
                title="퀴즈 수정"
              >
                <Edit3 className="w-3.5 h-3.5 text-sky-400" />
              </button>
              <button 
                className="btn btn-bad btn-sm flex items-center justify-center" 
                title="삭제"
                onClick={() => run(async () => { if (confirm('정말 삭제할까요?')) { await api('/maps/' + m.id, { method: 'DELETE' }); onChanged(); } })}
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </>
          ) : forkable && (
            <button 
              className="btn btn-sec btn-sm flex items-center justify-center gap-1 text-indigo-300"
              onClick={() => run(async () => { await api(`/maps/${m.id}/fork`, { method: 'POST' }); toast('내 보관함으로 복제(Fork)되었습니다.'); })}
            >
              <Copy className="w-3.5 h-3.5" /> 복제
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/* ---------- 내 보관함 ---------- */
export function Library({ nav }: { nav: Nav }) {
  const [list, setList] = useState<SavedMap[]>([]);
  const [loading, setLoading] = useState(true);
  const load = () => { 
    setLoading(true);
    api<SavedMap[]>('/maps?mine=1')
      .then(setList)
      .catch(e => toast(e.message))
      .finally(() => setLoading(false)); 
  };
  useEffect(load, []);

  return (
    <>
      <div className="flex items-center justify-between gap-3 mb-6">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2">
            <BookOpen className="w-6 h-6 text-indigo-400" /> 내 퀴즈 보관함
          </h2>
          <p className="text-sm text-slate-400">내가 제작하거나 허브에서 복사해 온 퀴즈 맵을 관리합니다.</p>
        </div>
        <button className="btn flex items-center gap-1.5 shadow-md shadow-indigo-600/30" onClick={() => nav.go('editor')}>
          <Plus className="w-4 h-4" /> 새 퀴즈 만들기
        </button>
      </div>

      {loading ? (
        <p className="text-muted py-8 text-center">보관함을 불러오는 중…</p>
      ) : (
        <div className={GRID}>
          {list.map(m => <MapCard key={m.id} m={m} mode="mine" nav={nav} onChanged={load} />)}
          {!list.length && (
            <div className="col-span-full card text-center py-12 border border-dashed border-slate-700">
              <Sparkles className="w-10 h-10 text-indigo-400 mx-auto mb-2 opacity-80" />
              <p className="text-slate-300 font-semibold mb-1">아직 보관 중인 퀴즈가 없습니다.</p>
              <p className="text-sm text-slate-500 mb-4">새로운 퀴즈를 직접 만들거나 공유 허브에서 다른 선생님의 맵을 가져와 보세요!</p>
              <div className="flex justify-center gap-3">
                <button className="btn btn-sm" onClick={() => nav.go('editor')}>새 퀴즈 만들기</button>
                <button className="btn btn-sec btn-sm" onClick={() => nav.go('hub')}>공유 허브 둘러보기</button>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

/* ---------- 공유 허브 ---------- */
export function Hub({ nav, meta }: { nav: Nav; meta: Meta }) {
  const [q, setQ] = useState('');
  const [sort, setSort] = useState('popular');
  const [grade, setGrade] = useState<string[]>([]);
  const [subject, setSubject] = useState<string[]>([]);
  const [list, setList] = useState<SavedMap[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    const p = new URLSearchParams({ q, sort, grade: grade.join(','), subject: subject.join(',') });
    api<SavedMap[]>('/maps?' + p)
      .then(setList)
      .catch(e => toast(e.message))
      .finally(() => setLoading(false));
  }, [q, sort, grade, subject]);

  const toggle = (arr: string[], set: (v: string[]) => void, v: string) => set(arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v]);
  const chips = (items: string[], arr: string[], set: (v: string[]) => void) => items.map(x => (
    <button 
      key={x} 
      className={'btn btn-sm m-0.5 text-xs transition-colors ' + (arr.includes(x) ? 'bg-indigo-600 text-white font-bold' : 'btn-sec text-slate-300 hover:bg-slate-700')} 
      onClick={() => toggle(arr, set, x)}
    >
      {x}
    </button>
  ));

  return (
    <>
      <div className="mb-6">
        <h2 className="text-2xl font-bold flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-amber-400" /> 전국 교사 맵 공유 허브 (Map Hub)
        </h2>
        <p className="text-sm text-slate-400">전국 선생님들이 만든 교과 형성평가 맵을 검색하고 즉시 수업에 활용하세요.</p>
      </div>

      <div className="card mb-6 border border-slate-700/70 bg-slate-800/80">
        <div className="flex flex-col md:flex-row gap-3 mb-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input 
              className="pl-9"
              placeholder="단원명, 지문 키워드, 태그 또는 공유 코드 검색…" 
              value={q} 
              onChange={e => setQ(e.target.value)} 
            />
          </div>
          <select className="!w-auto bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200" value={sort} onChange={e => setSort(e.target.value)}>
            <option value="popular">🔥 인기순 (플레이 횟수)</option>
            <option value="latest">✨ 최신 등록순</option>
          </select>
        </div>

        <div className="space-y-2 pt-2 border-t border-slate-700/60">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-semibold text-slate-400 min-w-[36px]">학년:</span>
            {chips(meta.GRADES, grade, setGrade)}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-semibold text-slate-400 min-w-[36px]">교과:</span>
            {chips(meta.SUBJECTS, subject, setSubject)}
          </div>
        </div>
      </div>

      {loading ? (
        <p className="text-muted py-8 text-center">공유 맵을 검색하는 중…</p>
      ) : (
        <div className={GRID}>
          {list.map(m => <MapCard key={m.id} m={m} mode="hub" nav={nav} onChanged={() => {}} />)}
          {!list.length && (
            <div className="col-span-full card text-center py-12">
              <Search className="w-8 h-8 text-slate-500 mx-auto mb-2" />
              <p className="text-muted">조건에 일치하는 퀴즈 맵이 없습니다.</p>
            </div>
          )}
        </div>
      )}
    </>
  );
}

export type { QuizMap };
