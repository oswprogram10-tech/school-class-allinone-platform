import React from 'react';
import { X, BookOpen, GraduationCap, CheckCircle2, Lightbulb, Users } from 'lucide-react';

interface TeacherGuideModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const TeacherGuideModal: React.FC<TeacherGuideModalProps> = ({
  isOpen,
  onClose,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl border-4 border-indigo-200 max-w-3xl w-full p-6 relative my-auto max-h-[90vh] flex flex-col animate-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-200 mb-4 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-indigo-100 flex items-center justify-center text-indigo-700">
              <GraduationCap className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-xl font-black text-slate-800 tracking-tight">
                교사용 교육과정 연계 수업 지도안
              </h2>
              <p className="text-xs text-indigo-700 font-semibold">
                2022 개정 초등 사회과 · 실과(정보)과 융합 수업 가이드
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-all cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="overflow-y-auto pr-2 space-y-5 text-left text-xs leading-relaxed text-slate-700">
          {/* Section 1: Educational Overview */}
          <div className="bg-indigo-50/70 p-4 rounded-2xl border border-indigo-100">
            <h3 className="font-extrabold text-sm text-indigo-900 flex items-center gap-1.5 mb-2">
              <BookOpen className="w-4 h-4 text-indigo-600" />
              1. 프로그램 개발 취지 및 교육적 가치
            </h3>
            <p className="text-slate-700">
              본 시뮬레이션은 《미니 모터웨이》의 직관적인 선 긋기(Line-drawing) 방식을 초등학교 수업에 맞추어 재구성한 
              <strong> 에듀테크 시뮬레이션 교구</strong>입니다. 
              학생들은 복잡한 수식 없이 도로를 긋고 지우는 직관적 조작만으로 
              <strong> '중심지의 물류 이동', '도시 교통 체증의 원인과 해결', '그래프 최단 경로 알고리즘(A*)'</strong>을 온몸으로 체득하게 됩니다.
            </p>
          </div>

          {/* Section 2: Curriculum Standard Mapping Table */}
          <div>
            <h3 className="font-extrabold text-sm text-slate-800 flex items-center gap-1.5 mb-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              2. 2022 개정 교육과정 성취기준 연계표
            </h3>
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-left border-collapse text-[11px]">
                <thead>
                  <tr className="bg-slate-100 border-b border-slate-200 font-bold text-slate-700">
                    <th className="p-2 border-r border-slate-200">스테이지</th>
                    <th className="p-2 border-r border-slate-200">관련 교과 및 단원</th>
                    <th className="p-2">핵심 교육과정 성취기준 및 학습 요소</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  <tr>
                    <td className="p-2 font-bold text-emerald-700 border-r border-slate-200 bg-emerald-50/30">
                      Stage 1<br/>우리 동네 길 찾기
                    </td>
                    <td className="p-2 border-r border-slate-200 font-medium">
                      3학년 사회<br/>(우리 고장의 모습)
                    </td>
                    <td className="p-2 text-slate-600">
                      <strong>[4사01-01]</strong> 우리 고장의 교통수단과 중심지 시설을 파악한다.<br/>
                      • 통학버스와 소방차의 동선을 분리하여 긴급 차량 골든타임 확보 체험
                    </td>
                  </tr>
                  <tr>
                    <td className="p-2 font-bold text-amber-700 border-r border-slate-200 bg-amber-50/30">
                      Stage 2<br/>농촌에서 식탁까지
                    </td>
                    <td className="p-2 border-r border-slate-200 font-medium">
                      4학년 사회<br/>(생산과 소비/유통)
                    </td>
                    <td className="p-2 text-slate-600">
                      <strong>[4사02-02]</strong> 생산지(농장)와 중간 가공지(공장), 소비지(마트)의 상호의존 관계를 이해한다.<br/>
                      • 다리(Bridge) 인프라를 활용한 지형 극복 및 다단계 물류 체인 연결
                    </td>
                  </tr>
                  <tr>
                    <td className="p-2 font-bold text-blue-700 border-r border-slate-200 bg-blue-50/30">
                      Stage 3<br/>대도시의 출근길
                    </td>
                    <td className="p-2 border-r border-slate-200 font-medium">
                      5~6학년 사회<br/>(인구와 도시 문제)
                    </td>
                    <td className="p-2 text-slate-600">
                      <strong>[6사01-03]</strong> 대도시 인구 집중에 따른 출퇴근 교통체증 문제를 탐구한다.<br/>
                      • 회전교차로(Roundabout) 및 우회 순환도로 설계를 통한 병목(Bottleneck) 분산
                    </td>
                  </tr>
                  <tr>
                    <td className="p-2 font-bold text-teal-700 border-r border-slate-200 bg-teal-50/30">
                      Stage 4<br/>친환경 스마트 시티
                    </td>
                    <td className="p-2 border-r border-slate-200 font-medium">
                      6학년 사회 / 실과<br/>(지속가능한 발전/알고리즘)
                    </td>
                    <td className="p-2 text-slate-600">
                      <strong>[6사02-04] / [6실04-02]</strong> 탄소 배출 저감 및 최적화 알고리즘 탐구.<br/>
                      • 공회전 정체 방지, 친환경 버스 우선 통행로 및 직선 터널을 통한 온실가스 감축
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          {/* Section 3: 40-minute Class Flow Guide */}
          <div>
            <h3 className="font-extrabold text-sm text-slate-800 flex items-center gap-1.5 mb-2">
              <Users className="w-4 h-4 text-purple-600" />
              3. 40분 수업 차시 진행 모델 (수업 흐름)
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-2 text-[11px]">
              <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
                <span className="font-bold text-indigo-700 block mb-1">① 도입 (7분)</span>
                실제 출퇴근 시간 막히는 도로 사진이나 소방도로 불법 주정차 뉴스를 제시하며 학습 동기 유발.
              </div>
              <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
                <span className="font-bold text-indigo-700 block mb-1">② 개별/모둠 탐구 (18분)</span>
                태블릿/PC로 해당 스테이지 접속 후 <strong>[⏸ 멈춰서 생각하기]</strong>를 적극 활용하여 최적 도로망 설계.
              </div>
              <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
                <span className="font-bold text-indigo-700 block mb-1">③ 모둠 토의 (10분)</span>
                '학습 결과 리포트'에 나타난 <strong>병목 지점</strong>을 비교하고, 도로를 어떻게 분산했는지 짝과 설명하기.
              </div>
              <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
                <span className="font-bold text-indigo-700 block mb-1">④ 정리 및 일반화 (5분)</span>
                실제 우리 고장의 회전교차로나 버스전용차로, 외곽순환도로 사례와 연결하여 사회과 개념 정리.
              </div>
            </div>
          </div>

          {/* Section 4: Teacher Teaching Tips */}
          <div className="bg-amber-50 p-4 rounded-2xl border border-amber-200">
            <h3 className="font-extrabold text-sm text-amber-900 flex items-center gap-1.5 mb-1.5">
              <Lightbulb className="w-4 h-4 text-amber-600" />
              4. 교사용 지도 팁 (Teacher's Tip)
            </h3>
            <ul className="list-disc pl-5 space-y-1 text-slate-700 text-[11px]">
              <li>
                <strong>피지컬이 부족한 학생 지도:</strong> 아이들이 실시간으로 차가 몰리면 당황할 수 있으므로, 
                우측 상단의 <strong>[⏸ 멈춰서 생각하기]</strong> 버튼을 누르고 천천히 도로를 지우고 새로 그릴 수 있도록 안내해 주세요.
              </li>
              <li>
                <strong>시각적 혼잡도 히트맵 활용:</strong> 하단 툴바의 <strong>[🔥 혼잡도]</strong> 버튼을 켜면 
                차가 밀리는 교차로가 붉게 달아오릅니다. "어느 교차로가 왜 빨간색일까?" 질문을 던져주세요.
              </li>
              <li>
                <strong>소방차 사이렌 및 사거리:</strong> Stage 1에서는 소방차가 통학버스와 마주치면 긴급 출동이 늦어집니다. 
                도로를 교차시키지 않고 위아래로 분리하는 우회로를 칭찬해 주세요.
              </li>
            </ul>
          </div>
        </div>

        {/* Footer */}
        <div className="pt-3 border-t border-slate-200 mt-3 text-right shrink-0">
          <button
            onClick={onClose}
            className="px-5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs transition-all cursor-pointer"
          >
            확인 및 닫기
          </button>
        </div>
      </div>
    </div>
  );
};
