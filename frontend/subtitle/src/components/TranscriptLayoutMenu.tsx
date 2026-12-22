import { useEffect, useRef } from 'react';
import type { LayoutCommand } from '../types';

/** 컨트롤 바 ▭ 버튼 메뉴: 대본 창 위치·크기 고르기. Esc나 바깥 클릭으로 닫힌다. */
export default function TranscriptLayoutMenu({ onPick, onClose }: { onPick: (cmd: LayoutCommand, label: string) => void; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    ref.current?.querySelector('button')?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        document.querySelector<HTMLElement>('.layout-toggle')?.focus(); // 메뉴가 사라지기 전에 연 버튼으로 초점을 돌려준다
        onClose();
      }
    };
    const onDown = (e: PointerEvent) => e.target instanceof Element && !ref.current?.contains(e.target) && !e.target.closest('.layout-toggle') && onClose();
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('pointerdown', onDown);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('pointerdown', onDown);
    };
  }, [onClose]);

  const item = (label: string, cmd: LayoutCommand) => (
    <button role="menuitem" className="pill" onClick={() => onPick(cmd, label)}>
      {label}
    </button>
  );

  return (
    <div className="layout-menu" role="menu" aria-label="대본" ref={ref}>
      <strong>위치</strong>
      <div className="row">
        {item('왼쪽 위', { type: 'place', value: 'left' })}
        {item('오른쪽 위', { type: 'place', value: 'right' })}
      </div>
      <strong>크기</strong>
      <div className="row">
        {item('작게', { type: 'size', value: 'small' })}
        {item('보통', { type: 'size', value: 'medium' })}
        {item('크게', { type: 'size', value: 'large' })}
      </div>
      <div className="row between">
        {item('처음 위치로', { type: 'reset' })}
      </div>
    </div>
  );
}
