import { useState } from 'react';
import { useAppState } from '../AppState';
import { useUploaded } from '../components/AiMark';
import { useSupportFilter } from '../components/SupportFilter';
import VideoCard from '../components/VideoCard';
import { FILTERS, VIDEOS, matchFilter } from '../data/catalog';
import type { Video } from '../types';

const NAMES: Record<string, string | undefined> = { '음성 해설 제공': '해설', '자막 제공': '자막' }; // 낭독기용 짧은 이름

/** 홈(1, 1-1). 필터 칩으로 접근성 조건(음성 해설·자막·라이브)과 주제를 고른다. */
export default function HomePage({ onOpenVideo }: { onOpenVideo: (video: Video) => void }) {
  const { announce } = useAppState();
  const [filter, setFilter] = useState('all');
  const videos = VIDEOS.map(useUploaded()); // 자막 없이 올린 영상은 "자막 제공"에서 빠진다
  const { show, note } = useSupportFilter();
  const picked = videos.filter((v) => matchFilter(v, filter));
  const list = picked.filter(show);

  return (
    <section className="home" aria-label="홈">
      <h1 id="home-title" className="sr-only">
        홈 · 추천 영상
      </h1>
      <div className="chip-row" role="group" aria-label="필터">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            className={`chip ${filter === f.key ? 'on' : ''}`}
            aria-label={NAMES[f.label]}
            aria-pressed={filter === f.key}
            onClick={() => {
              setFilter(f.key);
              const n = videos.filter((v) => matchFilter(v, f.key) && show(v)).length;
              announce(`${n}개`);
            }}
          >
            {filter === f.key && <span aria-hidden="true">✓ </span>}
            {f.label}
          </button>
        ))}
      </div>
      <div className="video-grid">
        {list.map((v) => (
          <VideoCard key={v.video_id} video={v} onOpen={onOpenVideo} />
        ))}
      </div>
      {note(picked)}
      {picked.length === 0 && <p className="muted empty">이 조건에 맞는 영상이 아직 없습니다.</p>}
    </section>
  );
}
