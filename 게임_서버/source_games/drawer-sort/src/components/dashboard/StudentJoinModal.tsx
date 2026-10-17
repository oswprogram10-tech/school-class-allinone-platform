// src/components/dashboard/StudentJoinModal.tsx
import React, { useState, useEffect } from 'react';
import QRCode from 'qrcode';
import { X, Copy, Check, RefreshCw, Maximize2, Minimize2, Play, Smartphone, Laptop } from 'lucide-react';
import { sound } from '../../utils/audio';

interface StudentJoinModalProps {
  isOpen: boolean;
  onClose: () => void;
  onStartGame: () => void;
  joinCode: string;
  onRefreshCode: () => void;
}

export const StudentJoinModal: React.FC<StudentJoinModalProps> = ({
  isOpen,
  onClose,
  onStartGame,
  joinCode,
  onRefreshCode,
}) => {
  const [qrDataUrl, setQrDataUrl] = useState<string>('');
  const [copied, setCopied] = useState<boolean>(false);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);

  // Compute join URL
  const baseUrl = typeof window !== 'undefined' ? window.location.origin : 'http://localhost:3000';
  const joinUrl = `${baseUrl}?code=${joinCode.replace(/\s+/g, '')}`;

  useEffect(() => {
    if (isOpen) {
      QRCode.toDataURL(
        joinUrl,
        {
          width: 320,
          margin: 1.5,
          color: {
            dark: '#2A1C12',
            light: '#FFFFFF',
          },
        },
        (err, url) => {
          if (!err && url) {
            setQrDataUrl(url);
          }
        }
      );
    }
  }, [isOpen, joinUrl]);

  if (!isOpen) return null;

  const handleCopyLink = () => {
    sound.playClick();
    navigator.clipboard.writeText(joinUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const toggleFullscreen = () => {
    sound.playClick();
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
      setIsFullscreen(true);
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      }
      setIsFullscreen(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 animate-fadeIn">
      <div
        className={`w-full max-w-4xl bg-[#FAF8F5] rounded-3xl border-4 border-amber-400 shadow-2xl overflow-hidden flex flex-col transition-all duration-300 ${
          isFullscreen ? 'h-[95vh] justify-between' : 'max-h-[92vh]'
        }`}
      >
        {/* Header */}
        <div className="bg-[#EFE7D8] px-8 py-5 flex items-center justify-between border-b-2 border-[#D8CEBA]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-amber-500 text-white flex items-center justify-center shadow-sm text-xl font-bold">
              📲
            </div>
            <div>
              <h2 className="text-2xl font-black text-stone-900 tracking-tight">학생 교실 참여 안내</h2>
              <p className="text-xs text-stone-600 font-bold mt-0.5">
                전자칠판이나 빔프로젝터에 띄워 학생들이 태블릿으로 바로 입장하게 하세요.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={toggleFullscreen}
              className="p-2.5 rounded-xl bg-white hover:bg-stone-100 text-stone-700 border border-stone-300 shadow-xs transition-colors"
              title={isFullscreen ? '전체화면 종료' : '칠판 전체화면 모드'}
            >
              {isFullscreen ? <Minimize2 className="w-5 h-5" /> : <Maximize2 className="w-5 h-5" />}
            </button>
            <button
              onClick={() => {
                sound.playClick();
                onClose();
              }}
              className="w-10 h-10 rounded-xl bg-stone-200 hover:bg-stone-300 flex items-center justify-center text-stone-700 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Content Body: Two-column layout (Left: PIN Code, Right: QR Code) */}
        <div className="p-8 grid grid-cols-1 md:grid-cols-2 gap-8 items-center overflow-y-auto">
          {/* Left Column: 6-Digit PIN Code */}
          <div className="flex flex-col items-center justify-center bg-white p-6 rounded-3xl border-2 border-stone-200 shadow-sm text-center">
            <span className="text-xs font-extrabold text-amber-700 bg-amber-50 px-3 py-1 rounded-full border border-amber-200 mb-3 flex items-center gap-1.5">
              <Laptop className="w-4 h-4" />
              <span>방법 1: 6자리 숫자 코드 입력</span>
            </span>

            <h3 className="text-sm font-bold text-stone-500 mb-2">교실 참여 핀 번호</h3>

            {/* Huge 6-Digit Display */}
            <div className="flex items-center gap-2.5 my-3">
              {joinCode.split('').map((char, idx) => (
                <div
                  key={idx}
                  className={`w-12 h-16 rounded-2xl flex items-center justify-center font-black text-3xl shadow-inner border-2 ${
                    char === ' ' || char === '-'
                      ? 'w-4 border-transparent text-stone-400 text-2xl'
                      : 'bg-amber-50/70 border-amber-400 text-stone-900'
                  }`}
                >
                  {char}
                </div>
              ))}
            </div>

            <p className="text-xs text-stone-500 mt-2 font-medium">
              학생 태블릿 브라우저에 표시된 코드 입력창에 위 번호를 입력하세요.
            </p>

            <button
              onClick={() => {
                sound.playClick();
                onRefreshCode();
              }}
              className="mt-5 flex items-center gap-1.5 px-4 py-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 font-bold text-xs border border-stone-300 transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>새 참여 코드 발급</span>
            </button>
          </div>

          {/* Right Column: High-Resolution QR Code */}
          <div className="flex flex-col items-center justify-center bg-white p-6 rounded-3xl border-2 border-stone-200 shadow-sm text-center">
            <span className="text-xs font-extrabold text-emerald-800 bg-emerald-50 px-3 py-1 rounded-full border border-emerald-200 mb-3 flex items-center gap-1.5">
              <Smartphone className="w-4 h-4" />
              <span>방법 2: 카메라로 QR 코드 스캔</span>
            </span>

            {/* QR Code Container */}
            <div className="w-56 h-56 bg-stone-50 p-3 rounded-2xl border-2 border-amber-300 shadow-md flex items-center justify-center my-1 relative group">
              {qrDataUrl ? (
                <img
                  src={qrDataUrl}
                  alt="Student Join QR Code"
                  className="w-full h-full object-contain rounded-xl"
                />
              ) : (
                <div className="animate-pulse text-xs text-stone-400 font-bold">QR 코드 생성 중...</div>
              )}
            </div>

            <p className="text-xs text-stone-500 mt-3 font-medium">
              태블릿 기본 카메라 앱으로 QR 코드를 비추면 즉시 접속됩니다.
            </p>

            {/* Copy Link Button */}
            <button
              onClick={handleCopyLink}
              className="mt-4 flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-900 font-bold text-xs border border-amber-300 transition-colors"
            >
              {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4 text-amber-700" />}
              <span>{copied ? '접속 주소 복사 완료!' : '접속 주소(URL) 복사하기'}</span>
            </button>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="bg-[#EFE7D8] px-8 py-4 flex items-center justify-between border-t-2 border-[#D8CEBA]">
          <div className="text-xs text-stone-600 font-bold">
            접속 링크: <span className="text-amber-800 underline ml-1">{joinUrl}</span>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => {
                sound.playClick();
                onClose();
              }}
              className="px-5 py-2.5 rounded-xl bg-white hover:bg-stone-50 text-stone-700 font-bold text-sm border border-stone-300 shadow-xs transition-colors"
            >
              닫기
            </button>

            <button
              onClick={() => {
                sound.playClick();
                onStartGame();
              }}
              className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-extrabold text-sm shadow-md active:scale-95 transition-all"
            >
              <Play className="w-4 h-4 fill-white" />
              <span>선생님 화면에서 바로 수업 시작</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
