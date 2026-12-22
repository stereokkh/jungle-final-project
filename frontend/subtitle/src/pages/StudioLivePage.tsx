import { useState, type SubmitEvent } from 'react';
import { useAppState } from '../AppState';
import StudioNav from '../components/StudioNav';
import HintInput from '../components/HintInput';
import { STUDIO_LIVE } from '../data/catalog';
import type { ChatMessage, NavTarget } from '../types';

/** 방송 중 · 라이브 관리(6-5). 방송인이 자막 지연·장면 해설 상태를 한 화면에서 본다. */
export default function StudioLivePage({ onNav, reviewCount }: { onNav: (to: NavTarget) => void; reviewCount: number }) {
  const { announce } = useAppState();
  const s = STUDIO_LIVE;
  const [chat, setChat] = useState<ChatMessage[]>(s.chat);
  const [draft, setDraft] = useState('');
  const [onAir, setOnAir] = useState(true);

  const send = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!draft.trim()) return;
    // [백엔드 연결] 방송인 답변 전송. 시청자 화면에는 "방송인" 표시로 보인다.
    setChat((c) => [...c, { who: '방송인', text: draft.trim(), host: true }]);
    setDraft('');
    announce('답변을 보냈습니다.');
  };

  return (
    <div className="studio">
      <StudioNav current="studio-live" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main studio-live">
        <div className="row between">
          <h1>
            {onAir && <span className="live-chip">LIVE</span>} {s.title} · {onAir ? `${s.elapsed} 진행 중` : '방송 종료'}
          </h1>
          <button
            type="button"
            className={`btn ${onAir ? 'danger' : 'primary'}`}
            onClick={() => {
              setOnAir((v) => !v);
              announce(onAir ? '방송을 끝냈습니다.' : '방송을 다시 시작했습니다.');
            }}
          >
            {onAir ? '방송 끝내기' : '다시 시작'}
          </button>
        </div>

        <div className="studio-live-grid">
          <div>
            {/* [백엔드 연결] 실제 송출 영상(방송 소프트웨어 미리보기)이 들어올 자리 */}
            <div className={`send-screen ${onAir ? '' : 'off'}`} aria-label={onAir ? '송출 중인 화면' : '방송 종료'}>
              {onAir ? (
                <span className="on-air">
                  <i aria-hidden="true" />
                  송출 중 · 1080p
                </span>
              ) : (
                '방송이 끝났습니다'
              )}
            </div>
            <dl className="live-stats">
              <div>
                <dt>시청자</dt>
                <dd>{s.viewers}</dd>
              </div>
              <div>
                <dt>자막 지연</dt>
                <dd>{s.delay}</dd>
              </div>
              <div>
                <dt>장면 해설</dt>
                <dd>{s.ad}</dd>
              </div>
              <div>
                <dt>후원</dt>
                <dd>{s.donations}</dd>
              </div>
            </dl>
            {/* [AI 연결] 실시간 장면 해설이 새로 나오면 이 칸을 바꾼다 */}
            <div className="last-ad" role="status">
              <strong>방금 나간 장면 해설</strong>
              <p>{s.lastAd}</p>
            </div>
          </div>

          <aside className="chat studio-chat" aria-label="채팅">
            <h3>채팅</h3>
            <ul>
              {chat.map((m, k) => (
                <li key={k} className={m.donate ? 'donate' : m.host ? 'host' : ''}>
                  <span className="muted small">{m.who}</span>
                  <span>{m.text}</span>
                </li>
              ))}
            </ul>
            <form className="row" onSubmit={send}>
              <HintInput hint="답변" value={draft} onChange={setDraft} />
              <button className="btn primary" type="submit">
                보내기
              </button>
            </form>
          </aside>
        </div>
      </section>
    </div>
  );
}
