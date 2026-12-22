import { useEffect, useState } from 'react';
import Dialog from './Dialog';

const HEARD = '바다 소리 영상 찾아 줘';

/** 음성 검색 · 듣는 중(2). 들린 문장을 글자로도 보여 줘서 청각 지원 사용자도 무엇이 인식됐는지 안다. */
export default function VoiceSearchDialog({ onClose, onResult }: { onClose: () => void; onResult: (query: string) => void }) {
  const [heard, setHeard] = useState('');

  // [AI 연결] 음성 인식(STT) 결과가 들어올 자리. 지금은 한 글자씩 나타나는 가짜 문장.
  useEffect(() => {
    let n = 0;
    const id = setInterval(() => {
      n += 1;
      setHeard(HEARD.slice(0, n));
      if (n >= HEARD.length) clearInterval(id);
    }, 90);
    return () => clearInterval(id);
  }, []);

  return (
    <Dialog title="음성 검색" name="마이크" onClose={onClose} className="voice-dialog" firstFocusSelector=".voice-actions .btn.primary">
      <div className="voice-body">
        <span className="mic-circle" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <rect x="9" y="3" width="6" height="11" rx="3" />
            <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
          </svg>
        </span>
        <p className="voice-title">듣고 있어요. 말씀하세요</p>
        <p className="voice-heard" aria-live="polite">
          {heard ? `“${heard}”` : ' '}
        </p>
        <div className="voice-actions">
          <button type="button" className="btn primary" aria-label="결과" onClick={() => onResult('바다 소리')}>
            결과 보기
          </button>
          <button type="button" className="btn ghost" aria-label="취소" onClick={onClose}>
            취소 (Esc)
          </button>
        </div>
        {/* [AI 연결] 마이크 권한이 없으면 "마이크를 쓸 수 없어요. 글자로 검색해 주세요"를 소리와 글자로 알린다(Figma 2) */}
      </div>
    </Dialog>
  );
}
