import { useState } from 'react';
import { useAppState } from '../AppState';
import VideoCard from '../components/VideoCard';
import { CHANNEL } from '../data/catalog';
import type { Video } from '../types';

const TABS = ['홈', '동영상', '라이브', '재생목록', '정보'];

/** 채널(4). 오른쪽 "이 채널의 접근성" 상자가 이 서비스만의 칸이다. */
export default function ChannelPage({ onOpenVideo }: { onOpenVideo: (video: Video) => void }) {
  const [tab, setTab] = useState('동영상');
  const { library, toggleIn } = useAppState();
  const c = CHANNEL;
  const subscribed = library.subs.includes(c.id);
  // 내 채널이라 지원 모드로 거르지 않는다. 거르면 올린 사람이 자기 영상을 못 찾는다
  const list = tab === '라이브' ? c.videos.filter((v) => v.live) : c.videos;

  return (
    <section className="channel-page" aria-labelledby="channel-title">
      <div className="channel-banner" aria-hidden="true">
        <strong>매주 화·금 저녁 7시, 새 집밥 영상</strong>
      </div>
      <div className="channel-head">
        <span className="channel-big-avatar" aria-hidden="true">
          {c.name.slice(0, 1)}
        </span>
        <div className="channel-info">
          <h1 id="channel-title">{c.name}</h1>
          <p className="muted">
            {c.handle} · {c.subscribers} · {c.videoCount}
          </p>
          <p>{c.intro}</p>
          <button
            type="button"
            className={`subscribe ${subscribed ? 'done' : ''}`}
            aria-pressed={subscribed}
            aria-label="구독"
            onClick={() => toggleIn('subs', c.id)}
          >
            {subscribed ? '구독 중' : '구독'}
          </button>
        </div>
      </div>
      <div className="channel-tabs" role="tablist" aria-label="메뉴">
        {TABS.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      <div className="video-grid" role="tabpanel" aria-label={tab}>
        {list.map((v) => (
          <VideoCard key={v.video_id} video={v} onOpen={onOpenVideo} />
        ))}
      </div>
    </section>
  );
}
