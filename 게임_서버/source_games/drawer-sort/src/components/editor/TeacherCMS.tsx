// src/components/editor/TeacherCMS.tsx
import React, { useState } from 'react';
import { StageData, ContainerSlotData, ItemData } from '../../types/game';
import { X, Plus, Trash2, Download, Upload, Play, Check } from 'lucide-react';
import { sound } from '../../utils/audio';

interface TeacherCMSProps {
  isOpen: boolean;
  onClose: () => void;
  onLoadCustomStage: (stage: StageData) => void;
}

export const TeacherCMS: React.FC<TeacherCMSProps> = ({ isOpen, onClose, onLoadCustomStage }) => {
  const [title, setTitle] = useState('우리 반 맞춤형 단어 서랍');
  const [subject, setSubject] = useState<'과학' | '국어' | '수학' | '통합'>('국어');
  const [guideQuestion, setGuideQuestion] = useState('단어들의 성격을 생각하며 알맞은 서랍에 나누어 담아보세요!');
  
  // Custom containers (2 ~ 3 drawers)
  const [containers, setContainers] = useState<Array<{ id: string; label: string; tag: string }>>([
    { id: 'custom_slot_1', label: '봄 서랍', tag: 'spring' },
    { id: 'custom_slot_2', label: '여름 서랍', tag: 'summer' },
  ]);

  // Custom items (4 ~ 8 items)
  const [items, setItems] = useState<Array<{ id: string; name: string; tag: string; hint: string }>>([
    { id: 'item_1', name: '개나리', tag: 'spring', hint: '봄에 활짝 피는 노란 꽃이에요.' },
    { id: 'item_2', name: '수박', tag: 'summer', hint: '여름철 시원하게 먹는 과일이에요.' },
    { id: 'item_3', name: '진달래', tag: 'spring', hint: '봄 동산에 피어나는 분홍빛 꽃이에요.' },
    { id: 'item_4', name: '선풍기', tag: 'summer', hint: '더운 여름 시원한 바람을 쐬어요.' },
  ]);

  const [copied, setCopied] = useState(false);

  if (!isOpen) return null;

  const handleAddContainer = () => {
    if (containers.length >= 4) return;
    const newIdx = containers.length + 1;
    setContainers([
      ...containers,
      { id: `custom_slot_${crypto.randomUUID()}`, label: `서랍 ${newIdx}`, tag: `cat_${newIdx}` },
    ]);
  };

  const handleRemoveContainer = (index: number) => {
    if (containers.length <= 2) return;
    setContainers(containers.filter((_, i) => i !== index));
  };

  const handleAddItem = () => {
    if (items.length >= 10) return;
    const newIdx = items.length + 1;
    const defaultTag = containers[0]?.tag || 'cat_1';
    setItems([
      ...items,
      { id: `custom_item_${crypto.randomUUID()}`, name: `단어 ${newIdx}`, tag: defaultTag, hint: '물건의 특징입니다.' },
    ]);
  };

  const handleRemoveItem = (index: number) => {
    if (items.length <= 2) return;
    setItems(items.filter((_, i) => i !== index));
  };

  const buildStageObject = (): StageData => {
    const slotCount = containers.length;
    const spacing = 1400 / (slotCount + 1);
    const startX = 260 + spacing;

    const builtContainers: ContainerSlotData[] = containers.map((c, idx) => ({
      slot_id: c.id,
      label: c.label,
      sub_label: `분류: ${c.label}`,
      accept_tags: [c.tag],
      capacity: Math.ceil(items.length / slotCount) + 1,
      pos: [startX + idx * spacing, 800],
      width: Math.min(360, Math.floor(1200 / slotCount)),
      height: 220,
      theme: 'binder',
    }));

    const builtItems: ItemData[] = items.map((it, idx) => {
      const col = idx % 5;
      const row = Math.floor(idx / 5);
      return {
        item_id: it.id,
        name: it.name,
        tag: it.tag,
        size_value: 2,
        hint_motion: 'paper_flutter',
        hint_text: it.hint,
        init_pos: [400 + col * 280, 240 + row * 90],
        init_rotation: -8 + (idx * 5) % 16,
        custom_icon: 'word_card',
      };
    });

    return {
      stage_id: `CUSTOM_${Date.now()}`,
      chapter_id: 'CUSTOM',
      stage_title: title,
      subject,
      theme_space: '선생님이 만든 우리 반 서랍장',
      description: '제시된 기준에 맞추어 카드를 바른 서랍에 분류해 보세요.',
      guide_question: guideQuestion,
      containers: builtContainers,
      items: builtItems,
      primary_rule: {
        rule_id: 'RULE_CUSTOM_PRIMARY',
        rule_name: '맞춤형 범주 분류',
        type: 'category',
        target_property: 'tag',
        clear_message: '모든 단어 카드를 바른 서랍에 깔끔하게 분류했습니다!',
        concept_summary: '우리가 정한 기준에 맞게 사물과 낱말을 정돈할 수 있어요.',
      },
    };
  };

  const handleStartPlay = () => {
    sound.playClick();
    const stage = buildStageObject();
    onLoadCustomStage(stage);
    onClose();
  };

  const handleExportJSON = () => {
    sound.playClick();
    const stage = buildStageObject();
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(stage, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', `${title.replace(/\s+/g, '_')}_스테이지.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-fadeIn">
      <div className="w-[880px] max-h-[90vh] bg-[#FAF8F5] rounded-3xl border-4 border-amber-400 shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="bg-[#EFE7D8] px-8 py-4 flex items-center justify-between border-b-2 border-[#D8CEBA]">
          <div>
            <h2 className="text-2xl font-black text-stone-800 flex items-center gap-2">
              <span>✏️</span>
              <span>교사용 맞춤형 서랍장 빌더</span>
            </h2>
            <p className="text-xs text-stone-600 mt-0.5">
              우리 반 수업에 맞게 낱말과 서랍을 직접 입력하고 즉시 플레이하거나 파일로 저장하세요.
            </p>
          </div>
          <button
            onClick={() => {
              sound.playClick();
              onClose();
            }}
            className="w-9 h-9 rounded-full bg-stone-200 hover:bg-stone-300 flex items-center justify-center text-stone-700 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Builder Form */}
        <div className="p-8 space-y-6 overflow-y-auto">
          {/* Basic Info */}
          <div className="grid grid-cols-3 gap-4">
            <div className="col-span-2">
              <label className="block text-xs font-bold text-stone-700 mb-1">스테이지 제목</label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3.5 py-2 rounded-xl border border-stone-300 bg-white font-bold text-stone-800 text-sm focus:outline-hidden focus:ring-2 focus:ring-amber-400"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-stone-700 mb-1">과목 선택</label>
              <select
                value={subject}
                onChange={(e) => setSubject(e.target.value as any)}
                className="w-full px-3 py-2 rounded-xl border border-stone-300 bg-white font-bold text-stone-800 text-sm focus:outline-hidden focus:ring-2 focus:ring-amber-400"
              >
                <option value="국어">국어</option>
                <option value="과학">과학</option>
                <option value="수학">수학</option>
                <option value="통합">통합</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold text-stone-700 mb-1">학생 질문 및 발문 힌트</label>
            <input
              type="text"
              value={guideQuestion}
              onChange={(e) => setGuideQuestion(e.target.value)}
              className="w-full px-3.5 py-2 rounded-xl border border-stone-300 bg-white text-stone-800 text-sm focus:outline-hidden focus:ring-2 focus:ring-amber-400"
            />
          </div>

          {/* Drawers Setup */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-bold text-stone-800 flex items-center gap-1">
                <span>🗄️</span>
                <span>서랍 칸 설정 (2~4칸)</span>
              </label>
              {containers.length < 4 && (
                <button
                  onClick={handleAddContainer}
                  className="flex items-center gap-1 text-xs font-bold text-amber-700 bg-amber-100 px-2.5 py-1 rounded-lg hover:bg-amber-200"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>서랍 추가</span>
                </button>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3">
              {containers.map((cont, idx) => (
                <div
                  key={cont.id}
                  className="bg-white border border-stone-200 rounded-xl p-3 flex items-center gap-2 shadow-xs"
                >
                  <div className="w-7 h-7 rounded-lg bg-stone-100 flex items-center justify-center font-bold text-stone-600 text-xs shrink-0">
                    {idx + 1}
                  </div>
                  <input
                    type="text"
                    value={cont.label}
                    onChange={(e) => {
                      const updated = [...containers];
                      updated[idx].label = e.target.value;
                      setContainers(updated);
                    }}
                    placeholder="서랍 라벨 (예: 봄 서랍)"
                    className="flex-1 px-2.5 py-1 text-sm font-bold border border-stone-200 rounded-lg focus:outline-hidden focus:border-amber-400"
                  />
                  {containers.length > 2 && (
                    <button
                      onClick={() => handleRemoveContainer(idx)}
                      className="p-1.5 text-stone-400 hover:text-red-500 rounded-lg hover:bg-red-50"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Items Setup */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-bold text-stone-800 flex items-center gap-1">
                <span>🏷️</span>
                <span>정리할 단어 카드 목록 (최대 10개)</span>
              </label>
              {items.length < 10 && (
                <button
                  onClick={handleAddItem}
                  className="flex items-center gap-1 text-xs font-bold text-amber-700 bg-amber-100 px-2.5 py-1 rounded-lg hover:bg-amber-200"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>단어 추가</span>
                </button>
              )}
            </div>
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {items.map((it, idx) => (
                <div
                  key={it.id}
                  className="bg-white border border-stone-200 rounded-xl p-2.5 flex items-center gap-3 shadow-xs"
                >
                  <span className="text-xs font-bold text-stone-400 w-5 text-center">{idx + 1}</span>
                  <input
                    type="text"
                    value={it.name}
                    onChange={(e) => {
                      const updated = [...items];
                      updated[idx].name = e.target.value;
                      setItems(updated);
                    }}
                    placeholder="단어 이름"
                    className="w-28 px-2 py-1 text-sm font-bold border border-stone-200 rounded-lg focus:outline-hidden focus:border-amber-400"
                  />
                  <select
                    value={it.tag}
                    onChange={(e) => {
                      const updated = [...items];
                      updated[idx].tag = e.target.value;
                      setItems(updated);
                    }}
                    className="w-32 px-2 py-1 text-xs font-bold border border-stone-200 rounded-lg bg-stone-50"
                  >
                    {containers.map((c) => (
                      <option key={c.tag} value={c.tag}>
                        {c.label}에 배정
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={it.hint}
                    onChange={(e) => {
                      const updated = [...items];
                      updated[idx].hint = e.target.value;
                      setItems(updated);
                    }}
                    placeholder="관찰 힌트 (선택)"
                    className="flex-1 px-2.5 py-1 text-xs border border-stone-200 rounded-lg focus:outline-hidden focus:border-amber-400"
                  />
                  {items.length > 2 && (
                    <button
                      onClick={() => handleRemoveItem(idx)}
                      className="p-1.5 text-stone-400 hover:text-red-500 rounded-lg hover:bg-red-50"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="bg-[#EFE7D8] px-8 py-4 flex items-center justify-between border-t-2 border-[#D8CEBA]">
          <button
            onClick={handleExportJSON}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white hover:bg-stone-50 text-stone-700 font-bold text-xs border border-stone-300 shadow-xs"
          >
            <Download className="w-4 h-4 text-stone-600" />
            <span>JSON 파일 저장</span>
          </button>

          <button
            onClick={handleStartPlay}
            className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-extrabold text-sm shadow-md active:scale-95 transition-all"
          >
            <Play className="w-4 h-4 fill-white" />
            <span>이 스테이지로 수업 시작!</span>
          </button>
        </div>
      </div>
    </div>
  );
};
