import React from 'react';
import type { StageData, StageResultStats } from '../types/game';
import { 
  Trophy, 
  AlertTriangle, 
  RotateCcw, 
  ArrowRight, 
  MapPin, 
  HelpCircle 
} from 'lucide-react';

interface LearningReportModalProps {
  isOpen: boolean;
  result: StageResultStats | null;
  stage: StageData;
  onRetry: () => void;
  onNextStage?: () => void;
  hasNextStage: boolean;
  onSelectStageList: () => void;
}

export const LearningReportModal: React.FC<LearningReportModalProps> = ({
  isOpen,
  result,
  stage,
  onRetry,
  onNextStage,
  hasNextStage,
  onSelectStageList,
}) => {
  if (!isOpen || !result) return null;

  const isSuccess = result.isSuccess;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/65 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl border-4 max-w-xl w-full p-6 text-center relative my-auto animate-in zoom-in-95 duration-200">
        {/* Result Status Banner */}
        <div className="mb-4">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-full mb-3 shadow-md">
            {isSuccess ? (
              <div className="w-16 h-16 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600">
                <Trophy className="w-9 h-9" />
              </div>
            ) : (
              <div className="w-16 h-16 rounded-full bg-red-100 flex items-center justify-center text-red-600">
                <AlertTriangle className="w-9 h-9 animate-bounce" />
              </div>
            )}
          </div>

          <span className="inline-block text-xs font-black uppercase tracking-wider px-3 py-1 rounded-full mb-1 bg-slate-100 text-slate-700">
            {stage.grade_tag} 학습 결과 보고서
          </span>

          <h2 className={`text-2xl font-black tracking-tight ${isSuccess ? 'text-emerald-700' : 'text-red-700'}`}>
            {isSuccess ? '🎉 고장 연결망 설계 미션 성공!' : '🚨 교통 마비 발생! 길이 막혔어요'}
          </h2>

          <p className="text-xs text-slate-600 mt-1">
            {isSuccess 
              ? '주민들의 이동과 물류 수송 목표를 안전하고 효율적으로 달성했습니다!' 
              : '수요가 누적되어 차량 통행이 정체되었습니다. 도로 설계를 보완해 볼까요?'}
          </p>
        </div>

        {/* Key Stats Cards */}
        <div className="grid grid-cols-3 gap-3 mb-5">
          <div className="bg-slate-50 border border-slate-200 p-3 rounded-2xl">
            <span className="text-[11px] font-bold text-slate-500 block mb-0.5">총 수송 완료</span>
            <span className="text-lg font-black text-slate-800">
              {result.score} <span className="text-xs font-normal text-slate-500">/ {result.targetScore}회</span>
            </span>
          </div>

          <div className="bg-slate-50 border border-slate-200 p-3 rounded-2xl">
            <span className="text-[11px] font-bold text-slate-500 block mb-0.5">도시 운영 기간</span>
            <span className="text-lg font-black text-slate-800">
              {result.inGameDays} <span className="text-xs font-normal text-slate-500">일차</span>
            </span>
          </div>

          <div className="bg-slate-50 border border-slate-200 p-3 rounded-2xl">
            <span className="text-[11px] font-bold text-slate-500 block mb-0.5">달성률</span>
            <span className="text-lg font-black text-emerald-600">
              {Math.min(100, Math.round((result.score / result.targetScore) * 100))}%
            </span>
          </div>
        </div>

        {/* Bottleneck Feedback Analysis */}
        <div className="bg-amber-50 border-2 border-amber-300 rounded-2xl p-4 text-left mb-4">
          <div className="flex items-center gap-1.5 text-xs font-black text-amber-800 mb-1">
            <MapPin className="w-4 h-4 text-amber-600" />
            <span>시각적 병목(Bottleneck) 분석 리포트</span>
          </div>
          <p className="text-xs text-slate-700 leading-relaxed">
            이번 시뮬레이션에서 가장 차가 많이 밀렸던 곳은{' '}
            <strong className="text-amber-900 bg-amber-200/80 px-1.5 py-0.5 rounded">
              [{result.bottleneckName}]
            </strong>
            이었어요!
          </p>
          <p className="text-[11px] text-slate-600 mt-1">
            💡 교차로에 회전교차로나 우회 도로를 만들면 차들이 멈추지 않고 분산될 수 있습니다.
          </p>
        </div>

        {/* Inquiry & Discussion Questions (수업 연계 토의 질문) */}
        <div className="bg-indigo-50 border-2 border-indigo-200 rounded-2xl p-4 text-left mb-5">
          <div className="flex items-center gap-1.5 text-xs font-black text-indigo-900 mb-2">
            <HelpCircle className="w-4 h-4 text-indigo-600" />
            <span>💡 수업 시간 모둠 토의 질문 (함께 이야기해 보아요)</span>
          </div>

          <div className="space-y-3">
            {stage.discussion_prompts.map((item, idx) => (
              <div key={idx} className="bg-white/80 p-3 rounded-xl border border-indigo-100">
                <p className="text-xs font-bold text-slate-800 mb-1">
                  Q{idx + 1}. {item.question}
                </p>
                <p className="text-[11px] text-indigo-700 leading-relaxed">
                  ✏️ <strong>학습 해설:</strong> {item.explanation}
                </p>
              </div>
            ))}
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center justify-center gap-3">
          <button
            onClick={onRetry}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-2xl bg-amber-500 hover:bg-amber-600 text-white font-extrabold text-sm shadow-md transition-all cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" />
            <span>다시 고쳐서 해보기</span>
          </button>

          {isSuccess && hasNextStage && (
            <button
              onClick={onNextStage}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-2xl bg-emerald-600 hover:bg-emerald-700 text-white font-extrabold text-sm shadow-md transition-all cursor-pointer"
            >
              <span>다음 스테이지로</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          )}

          <button
            onClick={onSelectStageList}
            className="px-4 py-3 rounded-2xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-extrabold text-sm transition-all cursor-pointer"
          >
            목록으로
          </button>
        </div>
      </div>
    </div>
  );
};
