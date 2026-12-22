import { useEffect, useRef, useState } from 'react';
import { NOTIFICATIONS } from '../data/catalog';
import type { NotificationItem } from '../types';

/**
 * 알림 메뉴(유튜브식): 종 버튼 → 오른쪽 위에 내려오는 목록.
 * 화면 모양만 있다. [백엔드 연결] 목록·읽음 처리는 서버에서 받아 와야 한다.
 * 닫기: 종 버튼 다시 누르기, Esc, 바깥 클릭. 닫히면 초점은 종 버튼으로 돌아간다.
 */
export default function NotificationMenu({ onOpenItem }: { onOpenItem?: (item: NotificationItem) => void }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState(NOTIFICATIONS);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const unread = items.filter((n) => n.unread).length;

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false);
        btn.current?.focus();
      }
    };
    const onDown = (e: MouseEvent) => {
      if (!(e.target instanceof Node) || !wrap.current?.contains(e.target)) setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open]);

  const openItem = (n: NotificationItem) => {
    setItems((list) => list.map((x) => (x.id === n.id ? { ...x, unread: false } : x)));
    setOpen(false);
    onOpenItem?.(n);
  };

  return (
    <div className="notif-wrap" ref={wrap}>
      <button
        ref={btn}
        type="button"
        className="notif-button"
        aria-label="알림"
        onClick={() => setOpen((v) => !v)}
      >
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <path
            fill="currentColor"
            d="M12 22a2.5 2.5 0 0 0 2.45-2h-4.9A2.5 2.5 0 0 0 12 22Zm7-6V11a7 7 0 0 0-5.5-6.84V3.5a1.5 1.5 0 0 0-3 0v.66A7 7 0 0 0 5 11v5l-2 2v1h18v-1l-2-2Zm-2 1H7v-6a5 5 0 0 1 10 0v6Z"
          />
        </svg>
        {unread > 0 && (
          <span className="notif-count" aria-hidden="true">
            {unread}
          </span>
        )}
      </button>

      {open && (
        <section id="notif-panel" className="notif-panel" aria-label="알림">
          <header className="notif-head">
            <h2>알림</h2>
            <button
              type="button"
              className="notif-read-all"
              aria-label="읽음"
              disabled={!unread}
              onClick={() => setItems((list) => list.map((x) => ({ ...x, unread: false })))}
            >
              모두 읽음
            </button>
          </header>
          <ul>
            {items.map((n) => (
              <li key={n.id}>
                <button type="button" className={`notif-item ${n.unread ? 'unread' : ''}`} onClick={() => openItem(n)}>
                  <span className="notif-dot" aria-hidden="true" />
                  <span className="notif-avatar" aria-hidden="true">
                    {n.channel.slice(0, 1)}
                  </span>
                  <span className="notif-copy">
                    <span className="notif-text">
                      {n.unread && <span className="sr-only">새, </span>}
                      {n.text}
                    </span>
                    <span className="notif-time" aria-hidden="true">{n.time}</span>
                  </span>
                  <span className={`notif-thumb thumb tone-${n.tone}`} aria-hidden="true">
                    {n.live && <b>LIVE</b>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
