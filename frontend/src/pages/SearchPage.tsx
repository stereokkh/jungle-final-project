import { useState } from 'react';
import { useSupportFilter } from '../components/SupportFilter';
import VideoCard from '../components/VideoCard';
import { SEARCH_RESULTS } from '../data/catalog';
import type { Video } from '../types';

/** 검색 결과(2-1). 켠 지원으로 먼저 거르고, 칩으로 라이브를 고른다. byVoice면 "음성으로 검색함"을 함께 알린다. */
export default function SearchPage({ query, byVoice, onOpenVideo }: { query: string; byVoice: boolean; onOpenVideo: (video: Video) => void }) {
  const [live, setLive] = useState(false);
  // [백엔드 연결] 검색어(query)와 조건(live)을 서버에 보내 결과를 받는 자리. 지금은 고정 결과를 거르기만 한다.
  const found = SEARCH_RESULTS.filter((v) => !live || v.live);
  const { show, note } = useSupportFilter();
  const list = found.filter(show);

  return (
    <section className="search-page" aria-label="결과">
      <div className="chip-row" role="group" aria-label="필터">
        <button type="button" className={`chip ${live ? 'on' : ''}`} data-label="라이브" aria-pressed={live} onClick={() => setLive(!live)}>
          {live && <span aria-hidden="true">✓ </span>}
          라이브
        </button>
        <button type="button" className="chip" disabled>
          업로드 날짜 ▾
        </button>
        <button type="button" className="chip" disabled>
          길이 ▾
        </button>
      </div>
      <h1 id="search-title" className="search-summary" aria-live="polite">
        “{query}” 검색 결과
        <span>
          {list.length}개{byVoice && ' · 음성으로 검색함'}
        </span>
      </h1>
      <div className="result-list">
        {list.map((v) => (
          <VideoCard key={v.video_id} video={v} layout="list" onOpen={onOpenVideo} />
        ))}
      </div>
      {note(found)}
    </section>
  );
}
