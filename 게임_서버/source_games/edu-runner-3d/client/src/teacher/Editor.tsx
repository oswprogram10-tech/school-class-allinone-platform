import { useRef, useState } from 'react';
import { 
  Save, Globe, Upload, Download, ArrowUp, ArrowDown, 
  Copy, Trash2, Plus, Sparkles, X, ShieldCheck, CheckCircle2, 
  AlertCircle, HelpCircle, Tag
} from 'lucide-react';
import type { Meta, QuizMap, Question, SavedMap } from '../types';
import { api, toast, uuid, csvToQuestions, downloadCsv } from '../lib';

const blankQ = (): Question => ({ id: uuid(), statement: '', correctAnswer: 'O', explanation: '' });
const blankMap = (): QuizMap => ({
  title: '', description: '', gradeLevel: '초등 3~4학년', subject: '과학', tags: [], license: 'CC-BY-NC', allowFork: true, isPublic: false, shareSlug: '',
  rules: { timeLimit: 7, speed: 'NORMAL', maxLives: 3, theme: 'DESERT', shuffle: false }, 
  questions: [
    { id: uuid(), statement: '지구는 둥근 공 모양이다.', correctAnswer: 'O', explanation: '지구는 약간 타원형에 가까운 둥근 공 모양입니다.' },
    { id: uuid(), statement: '달은 스스로 빛을 내는 천체이다.', correctAnswer: 'X', explanation: '달은 햇빛을 반사하여 밝게 보이는 것입니다.' },
    { id: uuid(), statement: '물은 100도에서 끓는다. (1기압 기준)', correctAnswer: 'O', explanation: '1기압에서 순수한 물의 끓는점은 100℃입니다.' }
  ],
});

function Select({ value, items, onChange }: { value: string; items: string[]; onChange: (v: string) => void }) {
  return (
    <select 
      className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-100 text-sm focus:border-indigo-500 focus:outline-none"
      value={value} 
      onChange={e => onChange(e.target.value)}
    >
      {items.map(x => <option key={x} value={x}>{x}</option>)}
    </select>
  );
}

const ROW = 'grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3';

/* ---------- 발행 모달 (PublishModal) ---------- */
function PublishModal({ draft, meta, onClose, onPublish }: { draft: QuizMap; meta: Meta; onClose: () => void; onPublish: (d: QuizMap) => Promise<boolean> }) {
  const [f, setF] = useState({ 
    gradeLevel: draft.gradeLevel, 
    subject: draft.subject, 
    description: draft.description, 
    tags: draft.tags.join(', '), 
    license: draft.license, 
    shareSlug: draft.shareSlug || '', 
    allowFork: draft.allowFork 
  });
  const [pledge, setPledge] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    if (!pledge) return toast('저작권 서약에 동의해 주세요.');
    setSubmitting(true);
    const ok = await onPublish({ 
      ...draft, 
      ...f, 
      tags: f.tags.split(',').map(s => s.trim().replace(/^#/, '')).filter(Boolean) 
    });
    setSubmitting(false);
    if (ok) onClose();
  };

  const LIC_INFO: Record<string, string> = {
    'CC-BY': '출처만 표시하면 자유롭게 수정 및 비영리/영리 활용이 가능합니다.',
    'CC-BY-NC': '비영리 교육 목적으로만 수정 및 수업 배포를 허용합니다. (권장)',
    'CC-BY-NC-SA': '비영리 조건이며, 수정된 사본도 동일한 라이선스로 공유해야 합니다.',
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="max-h-[92vh] w-full max-w-xl overflow-auto rounded-2xl bg-slate-800 border border-slate-700 shadow-2xl p-6">
        <div className="flex items-center justify-between pb-3 mb-4 border-b border-slate-700">
          <div className="flex items-center gap-2">
            <Globe className="w-5 h-5 text-indigo-400" />
            <h2 className="text-xl font-bold text-white">교사 공유 허브에 발행</h2>
          </div>
          <button onClick={onClose} className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700">
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-xs text-slate-400 mb-4">
          전국 선생님들이 검색하고 수업에서 즉시 플레이할 수 있도록 커뮤니티 허브에 등록합니다.
        </p>

        <div className="space-y-4 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-bold text-slate-300">대상 학년군</label>
              <Select value={f.gradeLevel} items={meta.GRADES} onChange={v => setF({ ...f, gradeLevel: v })} />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-300">교과 분류</label>
              <Select value={f.subject} items={meta.SUBJECTS} onChange={v => setF({ ...f, subject: v })} />
            </div>
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300">맵 설명 및 수업 활용 팁</label>
            <textarea 
              rows={2} 
              placeholder="예: 초등 4학년 1학기 과학 단원 마무리 5분 형성평가용으로 적합합니다."
              value={f.description} 
              onChange={e => setF({ ...f, description: e.target.value })} 
            />
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300">검색 태그 (쉼표로 구분)</label>
            <div className="relative">
              <Tag className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input 
                className="pl-9 text-sm"
                placeholder="지구와달, 형성평가, 우주 (쉼표로 구분)" 
                value={f.tags} 
                onChange={e => setF({ ...f, tags: e.target.value })} 
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300">CCL 저작권 라이선스</label>
            <Select value={f.license} items={meta.LICENSES} onChange={v => setF({ ...f, license: v })} />
            <p className="text-xs text-slate-400 mt-1 flex items-center gap-1">
              <HelpCircle className="w-3.5 h-3.5 text-slate-400" />
              {LIC_INFO[f.license] || ''}
            </p>
          </div>

          <div>
            <label className="text-xs font-bold text-slate-300">단축 공유 코드 (영문/숫자/-)</label>
            <input 
              placeholder="예: SCI4-EARTH (비워둘 시 8자리 난수 자동 생성)" 
              value={f.shareSlug} 
              onChange={e => setF({ ...f, shareSlug: e.target.value.toUpperCase().replace(/[^A-Z0-9-]/g, '') })} 
            />
          </div>

          <div className="p-3 bg-slate-900/60 rounded-xl border border-slate-700/60 space-y-2">
            <label className="flex items-center gap-2 cursor-pointer text-xs text-slate-300">
              <input 
                type="checkbox" 
                className="w-4 h-4 rounded text-indigo-600" 
                checked={f.allowFork} 
                onChange={e => setF({ ...f, allowFork: e.target.checked })} 
              />
              다른 선생님이 이 맵을 복제(Fork)하여 수정할 수 있도록 허용합니다.
            </label>

            <label className="flex items-center gap-2 cursor-pointer text-xs text-amber-300 font-semibold">
              <input 
                type="checkbox" 
                className="w-4 h-4 rounded text-indigo-600" 
                checked={pledge} 
                onChange={e => setPledge(e.target.checked)} 
              />
              타인의 저작권을 침해하지 않으며 건전한 교육 콘텐츠임을 서약합니다.
            </label>
          </div>
        </div>

        <div className="flex justify-end gap-2.5 mt-6 pt-4 border-t border-slate-700">
          <button className="btn btn-sec btn-sm" onClick={onClose}>취소</button>
          <button 
            className="btn btn-sm flex items-center gap-1.5" 
            disabled={submitting} 
            onClick={submit}
          >
            <Sparkles className="w-4 h-4" /> 허브에 공개 발행
          </button>
        </div>
      </div>
    </div>
  );
}

/* ---------- 퀴즈 에디터 (QuizEditor) ---------- */
export function QuizEditor({ initial, meta }: { initial?: SavedMap; meta: Meta }) {
  const [d, setD] = useState<QuizMap>(() => (initial ? structuredClone(initial) : blankMap()));
  const [pub, setPub] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const r = d.rules;

  const setRules = (p: Partial<QuizMap['rules']>) => setD({ ...d, rules: { ...r, ...p } });
  const setQs = (qs: Question[]) => setD({ ...d, questions: qs.length ? qs : [blankQ()] });
  const patchQ = (i: number, p: Partial<Question>) => setQs(d.questions.map((q, k) => (k === i ? { ...q, ...p } : q)));
  const swap = (i: number, j: number) => {
    if (j < 0 || j >= d.questions.length) return;
    const a = [...d.questions];
    [a[i], a[j]] = [a[j], a[i]];
    setQs(a);
  };

  const persist = async (draft: QuizMap, isPublic: boolean, pledge = false): Promise<boolean> => {
    if (!draft.title.trim()) {
      toast('퀴즈 제목을 입력해 주세요.');
      return false;
    }
    if (!draft.questions.some(q => q.statement.trim())) {
      toast('최소 1개 이상의 지문을 입력해 주세요.');
      return false;
    }
    const body = { ...draft, isPublic, pledge };
    try {
      const saved = draft.id 
        ? await api<SavedMap>('/maps/' + draft.id, { method: 'PUT', body }) 
        : await api<SavedMap>('/maps', { method: 'POST', body });
      setD(saved);
      toast(isPublic ? '허브에 발행되었습니다 🎉' : '보관함에 저장되었습니다.');
      return true;
    } catch (e) {
      toast((e as Error).message);
      return false;
    }
  };

  // CSV 일괄 임포트
  const importCsv = async (f: File) => {
    try {
      const qs = csvToQuestions(await f.text());
      if (!qs.length) return toast('유효한 문항이 없습니다. 형식: 지문, O 또는 X, 해설');
      setQs(d.questions.filter(q => q.statement.trim()).concat(qs));
      toast(`${qs.length}개 문항을 성공적으로 가져왔습니다.`);
    } catch (e) {
      toast('CSV 파일을 읽는 중 오류가 발생했습니다.');
    }
  };

  // CSV 템플릿 다운로드 기능
  const downloadTemplate = () => {
    const rows = [
      ['지문', '정답(O 또는 X)', '오답시 해설'],
      ['달은 스스로 빛을 내는 발광체이다.', 'X', '달은 스스로 빛을 내지 못하고 햇빛을 반사합니다.'],
      ['지구는 타원형에 가까운 둥근 모양이다.', 'O', '지구 자전 원심력으로 인해 약간 납작한 타원체입니다.'],
      ['물은 1기압에서 100도에 끓는다.', 'O', '1기압 기준 순수한 물의 끓는점은 100℃입니다.']
    ];
    downloadCsv('OX_퀴즈_양식_템플릿.csv', rows);
    toast('CSV 양식 템플릿이 다운로드되었습니다.');
  };

  const oxBtn = (on: boolean, isO: boolean) => 
    `flex-1 cursor-pointer rounded-lg border-0 py-2.5 font-black text-sm transition-all ${
      on 
        ? (isO ? 'bg-emerald-600 text-white shadow-md shadow-emerald-700/50 scale-[1.02]' : 'bg-rose-600 text-white shadow-md shadow-rose-700/50 scale-[1.02]') 
        : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
    }`;

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-indigo-400" /> {d.id ? '퀴즈 세트 편집' : '신규 퀴즈 세트 제작'}
          </h2>
          <p className="text-sm text-slate-400">문항 지문과 O/X 정답, 3D 러닝 주행 룰을 설정합니다.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-sec flex items-center gap-1.5 text-xs" onClick={downloadTemplate} title="CSV 템플릿 다운로드">
            <Download className="w-3.5 h-3.5" /> 양식 받기
          </button>
          <button className="btn btn-sec flex items-center gap-1.5 text-xs" onClick={() => file.current?.click()}>
            <Upload className="w-3.5 h-3.5" /> CSV 가져오기
          </button>
          <button className="btn btn-sec flex items-center gap-1.5 text-xs" onClick={() => persist(d, d.isPublic)}>
            <Save className="w-3.5 h-3.5" /> 임시 저장
          </button>
          <button className="btn flex items-center gap-1.5 text-xs shadow-md shadow-indigo-600/30" onClick={() => setPub(true)}>
            <Globe className="w-3.5 h-3.5" /> 허브에 발행…
          </button>
        </div>
      </div>

      <input 
        ref={file} 
        type="file" 
        accept=".csv,.txt" 
        hidden 
        onChange={e => { 
          const f = e.target.files?.[0]; 
          if (f) importCsv(f); 
          e.target.value = ''; 
        }} 
      />

      {/* 기본 정보 및 게임 룰 설정 패널 */}
      <div className="card mb-6 border border-slate-700/80 bg-slate-800/90 shadow-lg">
        <label className="text-xs font-bold text-slate-300">퀴즈 세트 제목</label>
        <input 
          maxLength={60} 
          placeholder="예: 초등 4학년 1학기 과학 - 지구와 달 형성평가" 
          value={d.title} 
          onChange={e => setD({ ...d, title: e.target.value })} 
          className="text-base font-semibold"
        />

        <div className="mt-4 pt-4 border-t border-slate-700/70">
          <h4 className="text-xs font-bold text-indigo-300 mb-3 uppercase tracking-wider">🏃 3D 러닝 룰 커스터마이징</h4>
          <div className={ROW}>
            <div>
              <label className="text-xs text-slate-400">문항당 시간 (5~15초)</label>
              <div className="flex items-center gap-2">
                <input 
                  type="range" 
                  min={5} 
                  max={15} 
                  value={r.timeLimit} 
                  onChange={e => setRules({ timeLimit: +e.target.value })} 
                  className="flex-1 accent-indigo-500 cursor-pointer"
                />
                <span className="font-mono text-sm font-bold text-indigo-400 w-8 text-right">{r.timeLimit}초</span>
              </div>
            </div>

            <div>
              <label className="text-xs text-slate-400">시작 달리기 속도</label>
              <Select 
                value={r.speed} 
                items={['SLOW', 'NORMAL', 'FAST']} 
                onChange={v => setRules({ speed: v as typeof r.speed })} 
              />
            </div>

            <div>
              <label className="text-xs text-slate-400">하트(라이프)</label>
              <Select 
                value={String(r.maxLives)} 
                items={['0', '1', '2', '3', '4', '5']} 
                onChange={v => setRules({ maxLives: +v })} 
              />
              <span className="text-[11px] text-slate-500">{r.maxLives === 0 ? '완주 보장(무제한)' : `${r.maxLives}회 오답 시 탈락`}</span>
            </div>

            <div>
              <label className="text-xs text-slate-400">3D 트랙 테마</label>
              <Select 
                value={r.theme} 
                items={['DESERT', 'FOREST', 'SPACE']} 
                onChange={v => setRules({ theme: v as typeof r.theme })} 
              />
            </div>

            <div>
              <label className="text-xs text-slate-400">문항 셔플</label>
              <select 
                className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-100 text-sm w-full"
                value={r.shuffle ? '1' : '0'} 
                onChange={e => setRules({ shuffle: e.target.value === '1' })}
              >
                <option value="0">순서대로 출제</option>
                <option value="1">무작위 셔플 출제</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      {/* 문항 리스트 */}
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-lg font-bold flex items-center gap-2">
          <span>문항 리스트</span>
          <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-indigo-900 text-indigo-300">총 {d.questions.length}문항</span>
        </h3>
        <button 
          className="btn btn-sec btn-sm flex items-center gap-1 text-xs" 
          onClick={() => setQs([...d.questions, blankQ()])}
        >
          <Plus className="w-3.5 h-3.5" /> 문항 추가
        </button>
      </div>

      <div className="space-y-3 mb-6">
        {d.questions.map((q, i) => (
          <div 
            className="grid grid-cols-1 md:grid-cols-[40px_1fr_120px_1fr_auto] items-start gap-2.5 rounded-xl bg-slate-800/90 border border-slate-700/80 p-3 shadow-sm transition-all hover:border-slate-600" 
            key={q.id}
          >
            <div className="flex md:flex-col items-center justify-center font-bold text-slate-400 pt-2 font-mono">
              Q{i + 1}
            </div>

            <div>
              <textarea 
                rows={2} 
                placeholder="지문 (예: 달은 스스로 빛을 내는 천체이다.)" 
                value={q.statement} 
                onChange={e => patchQ(i, { statement: e.target.value })} 
                className="text-sm font-medium"
              />
            </div>

            <div className="flex gap-1.5 pt-0.5">
              <button 
                type="button"
                className={oxBtn(q.correctAnswer === 'O', true)} 
                onClick={() => patchQ(i, { correctAnswer: 'O' })}
              >
                ⭕ O
              </button>
              <button 
                type="button"
                className={oxBtn(q.correctAnswer === 'X', false)} 
                onClick={() => patchQ(i, { correctAnswer: 'X' })}
              >
                ❌ X
              </button>
            </div>

            <div>
              <textarea 
                rows={2} 
                placeholder="오답 해설 (오답 통과 시 화면 상단에 1.5초간 노출될 짧은 설명)" 
                value={q.explanation} 
                onChange={e => patchQ(i, { explanation: e.target.value })} 
                className="text-xs text-slate-300"
              />
            </div>

            <div className="flex md:flex-col gap-1 pt-1 justify-end">
              <div className="flex gap-1">
                <button 
                  className="btn btn-sec btn-sm !p-1.5" 
                  title="위로 이동" 
                  onClick={() => swap(i, i - 1)}
                  disabled={i === 0}
                >
                  <ArrowUp className="w-3.5 h-3.5" />
                </button>
                <button 
                  className="btn btn-sec btn-sm !p-1.5" 
                  title="아래로 이동" 
                  onClick={() => swap(i, i + 1)}
                  disabled={i === d.questions.length - 1}
                >
                  <ArrowDown className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex gap-1">
                <button 
                  className="btn btn-sec btn-sm !p-1.5" 
                  title="문항 복제" 
                  onClick={() => { const a = [...d.questions]; a.splice(i + 1, 0, { ...q, id: uuid() }); setQs(a); }}
                >
                  <Copy className="w-3.5 h-3.5" />
                </button>
                <button 
                  className="btn btn-bad btn-sm !p-1.5" 
                  title="삭제" 
                  onClick={() => setQs(d.questions.filter((_, k) => k !== i))}
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="flex justify-center pb-12">
        <button 
          className="btn btn-sec flex items-center gap-2 px-8 py-3" 
          onClick={() => setQs([...d.questions, blankQ()])}
        >
          <Plus className="w-5 h-5" /> 새 문항 추가하기
        </button>
      </div>

      {pub && <PublishModal draft={d} meta={meta} onClose={() => setPub(false)} onPublish={x => persist(x, true, true)} />}
    </>
  );
}
