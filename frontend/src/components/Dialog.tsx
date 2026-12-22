import { useEffect, useRef, type ReactNode } from 'react';

interface Props {
  title: string;
  name?: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  firstFocusSelector?: string;
  className?: string;
}

/** name은 낭독기가 읽을 짧은 이름(없으면 제목).
 *  대화 상자 공통 틀: 닫기 버튼, 배경 클릭, Esc 모두로 닫힌다. 열리면 첫 초점 요소로 이동. */
export default function Dialog({ title, name = title, subtitle, onClose, children, firstFocusSelector, className = '' }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const prev = document.activeElement;
    const first = firstFocusSelector && ref.current?.querySelector<HTMLElement>(firstFocusSelector);
    (first || ref.current)?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      if (prev instanceof HTMLElement) prev.focus(); // 닫히면 연 버튼으로 초점을 돌려준다
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`dialog ${className}`} role="dialog" aria-modal="true" aria-label={name} ref={ref} tabIndex={-1}>
        <header className="dialog-head">
          <div>
            <h2>{title}</h2>
            {subtitle && <p className="muted">{subtitle}</p>}
          </div>
          <button className="btn ghost" aria-label="닫기" onClick={onClose}>
            닫기 Esc
          </button>
        </header>
        <div className="dialog-body">{children}</div>
      </div>
    </div>
  );
}
