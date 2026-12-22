import { useState } from 'react';
import { useSupportFilter } from '../components/SupportFilter';
import VideoCard from '../components/VideoCard';
import { SEARCH_RESULTS } from '../data/catalog';
import { hasTrack } from '../format';
import type { Video } from '../types';

const NAMES: Record<string, string | undefined> = { '음성 해설 제공': '해설', '자막 제공': '자막' }; // 낭독기용 짧은 이름
const OPTIONS = ['음성 해설 제공', '자막 제공', '라이브'];

/** 검색 결과(2-1). byVoice면 "음성으로 검색함"을 함께 알린다. */
export default function SearchPage({ query, byVoice, onOpenVideo }: { query: string; byVoice: boolean; onOpenVideo: (video: Video) => void }) {
  const [on, setOn] = useState<string[]>([]);
  // [백엔드 연결] 검색어(query)와 조건(on)을 서버에 보내 결과를 받는 자리. 지금은 고정 결과를 거르기만 한다.
  const found = SEARCH_RESULTS.filter(
    (v) => (!on.includes('음성 해설 제공') || hasTrack(v, 'description')) && (!on.includes('자막 제공') || hasTrack(v, 'captions')) && (!on.includes('라이브') || v.live),
  );
  const { show, note } = useSupportFilter();
  const list = found.filter(show);
  const toggle = (k: string) => setOn((xs) => (xs.includes(k) ? xs.filter((x) => x !== k) : [...xs, k]));

  return (
    <section className="search-page" aria-label="결과">
      <div className="chip-row" role="group" aria-label="필터">
        {OPTIONS.map((k) => (
          <button key={k} type="button" className={`chip ${on.includes(k) ? 'on' : ''}`} aria-label={NAMES[k]} aria-pressed={on.includes(k)} onClick={() => toggle(k)}>
            {on.includes(k) && <span aria-hidden="true">✓ </span>}
            {k}
          </button>
        ))}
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
