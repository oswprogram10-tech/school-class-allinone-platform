// src/components/dashboard/TeacherDashboard.tsx
import React, { useState } from 'react';
import { StageData } from '../../types/game';
import { StudentJoinModal } from './StudentJoinModal';
import {
  Play,
  QrCode,
  PlusCircle,
  BookOpen,
  Sparkles,
  Search,
  CheckCircle2,
  Volume2,
  VolumeX,
  Cat,
  GraduationCap,
  ChevronRight,
  ExternalLink,
} from 'lucide-react';
import { sound } from '../../utils/audio';

interface TeacherDashboardProps {
  stages: StageData[];
  onSelectStageAndPlay: (stageIndex: number) => void;
  onOpenTeacherBuilder: () => void;
  isMuted: boolean;
  onToggleMute: () => void;
}

export const TeacherDashboard: React.FC<TeacherDashboardProps> = ({
  stages,
  onSelectStageAndPlay,
  onOpenTeacherBuilder,
  isMuted,
  onToggleMute,
}) => {
  const [isJoinModalOpen, setIsJoinModalOpen] = useState(false);
  const [joinCode, setJoinCode] = useState(() => {
    // Generate random 6-digit classroom code: e.g. "482 195"
    const p1 = Math.floor(100 + Math.random() * 900);
    const p2 = Math.floor(100 + Math.random() * 900);
    return `${p1} ${p2}`;
  });

  const [activeTab, setActiveTab] = useState<'ALL' | 'SCI' | 'KOR' | 'MATH' | 'FINAL'>('ALL');

  const handleRefreshCode = () => {
    const p1 = Math.floor(100 + Math.random() * 900);
    const p2 = Math.floor(100 + Math.random() * 900);
    setJoinCode(`${p1} ${p2}`);
  };

  const filteredStages = stages.filter((stage) => {
    if (activeTab === 'ALL') return true;
    if (activeTab === 'SCI') return stage.subject === '과학';
    if (activeTab === 'KOR') return stage.subject === '국어';
    if (activeTab === 'MATH') return stage.subject === '수학';
    if (activeTab === 'FINAL') return stage.subject === '통합';
    return true;
  });

  const getSubjectBadge = (subject: string) => {
    switch (subject) {
      case '과학':
        return 'bg-emerald-100 text-emerald-800 border-emerald-300';
      case '국어':
        return 'bg-amber-100 text-amber-800 border-amber-300';
      case '수학':
        return 'bg-sky-100 text-sky-800 border-sky-300';
      default:
        return 'bg-purple-100 text-purple-800 border-purple-300';
    }
  };

  const getCurriculumCode = (stageId: string) => {
    if (stageId.startsWith('SCI')) return '[4과01-02] [4과07-01] 물질의 성질과 상태';
    if (stageId.startsWith('KOR')) return '[4국04-02] 낱말의 분류와 국어사전';
    if (stageId.startsWith('MATH')) return '[4수04-01] 다양한 변화 규칙 찾기';
    return '[통합 융합] 과학·국어·수학 단원 종합 마무리';
  };

  return (
    <div className="w-full h-full min-h-screen bg-[#F7F4EB] text-stone-900 flex flex-col overflow-y-auto select-none">
      {/* 1. Dashboard Top Header Bar */}
      <header className="bg-[#EFE7D8] border-b-2 border-[#D8CEBA] px-10 py-5 sticky top-0 z-30 shadow-xs flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-amber-600 text-white flex items-center justify-center text-2xl shadow-sm">
            🗄️
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 rounded-md text-[11px] font-black bg-amber-200 text-amber-900 border border-amber-300">
                교사용 수업 관리 센터
              </span>
              <span className="text-xs text-stone-500 font-bold">2022 개정 교육과정 연계</span>
            </div>
            <h1 className="text-2xl font-black text-stone-900 tracking-tight">
              단어와 사물의 서랍장 — 수업 대시보드
            </h1>
          </div>
        </div>

        {/* Top Actions */}
        <div className="flex items-center gap-3">
          {/* Mute button */}
          <button
            onClick={() => {
              sound.playClick();
              onToggleMute();
            }}
            className="p-3 rounded-2xl bg-white hover:bg-stone-50 text-stone-700 border-2 border-stone-300 shadow-xs transition-colors"
            title={isMuted ? '음소거 해제' : '음소거'}
          >
            {isMuted ? <VolumeX className="w-5 h-5 text-red-500" /> : <Volume2 className="w-5 h-5 text-stone-700" />}
          </button>

          {/* Teacher Stage CMS */}
          <button
            onClick={() => {
              sound.playClick();
              onOpenTeacherBuilder();
            }}
            className="flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-white hover:bg-stone-50 text-stone-800 font-bold text-sm border-2 border-stone-300 shadow-xs transition-colors"
          >
            <PlusCircle className="w-4 h-4 text-amber-600" />
            <span>나만의 서랍장 제작</span>
          </button>

          {/* Student Join Button (PROMINENT GLOW) */}
          <button
            onClick={() => {
              sound.playClick();
              setIsJoinModalOpen(true);
            }}
            className="flex items-center gap-2.5 px-6 py-2.5 rounded-2xl bg-amber-500 hover:bg-amber-600 text-white font-black text-base shadow-md hover:shadow-lg active:scale-95 transition-all ring-4 ring-amber-300/40 animate-pulse"
          >
            <QrCode className="w-5 h-5" />
            <span>학생 입장 안내 (QR / 코드)</span>
          </button>

          {/* Start Game Direct */}
          <button
            onClick={() => {
              sound.playClick();
              onSelectStageAndPlay(0);
            }}
            className="flex items-center gap-2 px-6 py-2.5 rounded-2xl bg-stone-900 hover:bg-stone-800 text-white font-extrabold text-base shadow-md active:scale-95 transition-all"
          >
            <Play className="w-4 h-4 fill-white" />
            <span>교실 전체화면 실행</span>
          </button>
        </div>
      </header>

      {/* 2. Main Dashboard Container */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-10 space-y-8">
        {/* Banner: Quick Class Room Status & Join Pin */}
        <section className="bg-gradient-to-r from-amber-500 via-yellow-500 to-amber-600 rounded-3xl p-8 text-white shadow-lg relative overflow-hidden flex flex-col md:flex-row items-center justify-between gap-6">
          <div className="space-y-2 z-10 max-w-xl">
            <div className="inline-flex items-center gap-2 bg-black/15 px-3 py-1 rounded-full text-xs font-bold text-amber-100">
              <Sparkles className="w-3.5 h-3.5 text-yellow-200" />
              <span>수업 준비 완료 • 실시간 학생 참여 가능</span>
            </div>
            <h2 className="text-3xl font-black tracking-tight drop-shadow-xs">
              학생들을 우리 반 서랍장에 초대하세요!
            </h2>
            <p className="text-amber-100 text-sm font-medium leading-relaxed">
              전자칠판에 [학생 입장 안내]를 띄우면, 학생들이 태블릿 기본 카메라로 QR코드를 스캔하거나 참여 핀 코드를 입력해 바로 분류 퍼즐 수업에 참여할 수 있습니다.
            </p>
          </div>

          {/* Pin Quick Card */}
          <div
            onClick={() => {
              sound.playClick();
              setIsJoinModalOpen(true);
            }}
            className="bg-white/95 text-stone-900 p-5 rounded-3xl shadow-xl flex flex-col items-center justify-center border-2 border-white cursor-pointer hover:scale-105 transition-transform z-10 shrink-0 w-64 text-center group"
          >
            <span className="text-[11px] font-black text-amber-700 bg-amber-100 px-3 py-0.5 rounded-full mb-1">
              오늘의 교실 참여 코드
            </span>
            <span className="text-3xl font-black tracking-widest text-stone-900 font-mono my-1">
              {joinCode}
            </span>
            <span className="text-xs font-bold text-amber-600 group-hover:underline flex items-center gap-1 mt-1">
              <QrCode className="w-3.5 h-3.5" />
              <span>QR코드 크게 띄우기</span>
            </span>
          </div>
        </section>

        {/* 3. Stage Navigation Tabs */}
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-xl font-black text-stone-900 flex items-center gap-2">
                <BookOpen className="w-5 h-5 text-amber-600" />
                <span>2022 개정 교육과정 연계 수업 단원 (총 10개 스테이지)</span>
              </h3>
              <p className="text-xs text-stone-500 font-bold mt-0.5">
                원하는 단원을 선택하여 교실 화면에서 시연하거나 학생 과제로 시작할 수 있습니다.
              </p>
            </div>

            {/* Filter Tabs */}
            <div className="flex items-center gap-1.5 bg-[#EFE7D8] p-1.5 rounded-2xl border border-[#D8CEBA]">
              {[
                { id: 'ALL', label: '전체 (10)' },
                { id: 'SCI', label: '과학 (3)' },
                { id: 'KOR', label: '국어 (3)' },
                { id: 'MATH', label: '수학 (3)' },
                { id: 'FINAL', label: '통합 파이널 (1)' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => {
                    sound.playClick();
                    setActiveTab(tab.id as any);
                  }}
                  className={`px-4 py-1.5 rounded-xl font-black text-xs transition-all ${
                    activeTab === tab.id
                      ? 'bg-amber-500 text-white shadow-xs'
                      : 'text-stone-700 hover:bg-stone-200/60'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {/* Stages Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {filteredStages.map((stage) => {
              const stageIndex = stages.findIndex((s) => s.stage_id === stage.stage_id);

              return (
                <div
                  key={stage.stage_id}
                  className="bg-white rounded-3xl border-2 border-stone-200 hover:border-amber-400 p-6 shadow-sm hover:shadow-md transition-all flex flex-col justify-between group"
                >
                  <div>
                    {/* Top Badges */}
                    <div className="flex items-center justify-between mb-3">
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-extrabold border ${getSubjectBadge(
                          stage.subject
                        )}`}
                      >
                        {stage.subject}
                      </span>
                      <span className="text-[11px] font-bold text-stone-400">
                        오브젝트 {stage.items.length}종 • 서랍 {stage.containers.length}칸
                      </span>
                    </div>

                    {/* Title */}
                    <h4 className="text-lg font-black text-stone-900 group-hover:text-amber-700 transition-colors">
                      {stage.stage_title}
                    </h4>
                    <p className="text-xs text-stone-500 font-bold mt-1 line-clamp-1">{stage.theme_space}</p>

                    {/* Curriculum tag */}
                    <div className="bg-stone-50 rounded-xl p-2.5 border border-stone-200 mt-3 space-y-1">
                      <span className="text-[10px] font-black text-amber-800 block">
                        {getCurriculumCode(stage.stage_id)}
                      </span>
                      <p className="text-xs text-stone-600 line-clamp-2 leading-relaxed">
                        {stage.description}
                      </p>
                    </div>

                    {/* Rules Summary */}
                    <div className="mt-3 space-y-1 text-xs">
                      <div className="flex items-start gap-1.5 text-stone-700">
                        <span className="font-extrabold text-amber-600 shrink-0">★1 기본:</span>
                        <span className="truncate">{stage.primary_rule.rule_name}</span>
                      </div>
                      {stage.hidden_rule && (
                        <div className="flex items-start gap-1.5 text-stone-500">
                          <span className="font-extrabold text-yellow-600 shrink-0">★2 히든:</span>
                          <span className="truncate">{stage.hidden_rule.rule_name}</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Start Button */}
                  <div className="mt-5 pt-4 border-t border-stone-100 flex items-center justify-between">
                    <span className="text-xs font-bold text-stone-400 flex items-center gap-1">
                      <span>방해 기믹:</span>
                      <Cat className="w-3.5 h-3.5 text-amber-600" />
                      <span>{stage.cat_gimmick_interval || 18}초</span>
                    </span>

                    <button
                      onClick={() => {
                        sound.playClick();
                        onSelectStageAndPlay(stageIndex);
                      }}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-extrabold text-xs shadow-xs active:scale-95 transition-all"
                    >
                      <Play className="w-3.5 h-3.5 fill-white" />
                      <span>이 스테이지 시작</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* 4. Classroom Pedagogy & Gimmick Insights */}
        <section className="bg-[#EFE7D8] border-2 border-[#D8CEBA] rounded-3xl p-6 grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-2xl bg-amber-200 text-amber-900 flex items-center justify-center shrink-0 font-bold">
              💡
            </div>
            <div>
              <h4 className="font-extrabold text-stone-900 text-sm">넌버벌(Non-verbal) 관찰 유도</h4>
              <p className="text-xs text-stone-600 mt-1 leading-relaxed">
                글자 암기가 아니라 물체를 클릭/흔들었을 때의 둔탁함, 출렁임, 부유 모션을 관찰하여 분류 기준을 스스로 추론하도록 지도하세요.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-2xl bg-emerald-200 text-emerald-900 flex items-center justify-center shrink-0 font-bold">
              🐱
            </div>
            <div>
              <h4 className="font-extrabold text-stone-900 text-sm">장난꾸러기 고양이 발 기믹</h4>
              <p className="text-xs text-stone-600 mt-1 leading-relaxed">
                15초 동안 멈춰 있거나 오답 3회 누적 시 고양이 앞발이 등장합니다. 발이 다가오기 전 탭하여 쫓아내는 상호작용으로 주의를 환기합니다.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-2xl bg-sky-200 text-sky-900 flex items-center justify-center shrink-0 font-bold">
              🌟
            </div>
            <div>
              <h4 className="font-extrabold text-stone-900 text-sm">다중 해답(Multi-Solution) 탐구</h4>
              <p className="text-xs text-stone-600 mt-1 leading-relaxed">
                기본 분류(★1)를 완료한 학생에게는 "다른 방법으로 정리해서 숨겨진 별(★2)을 찾아보자"며 심화 사고를 북돋아 주세요.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Student Join Modal */}
      <StudentJoinModal
        isOpen={isJoinModalOpen}
        onClose={() => setIsJoinModalOpen(false)}
        onStartGame={() => {
          setIsJoinModalOpen(false);
          onSelectStageAndPlay(0);
        }}
        joinCode={joinCode}
        onRefreshCode={handleRefreshCode}
      />
    </div>
  );
};
