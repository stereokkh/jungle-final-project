import { agoText, durationText, viewText } from '../format';
import type { Video } from '../types';

interface Props {
  video: Video;
  onOpen: (video: Video) => void;
  layout?: 'grid' | 'list';
  showChannel?: boolean;
}

/** 영상 카드. 카드 전체가 버튼 하나라서 Tab 한 번에 한 영상씩 넘어가고, Enter로 연다.
 *  layout: 'grid'(홈·채널) | 'list'(검색 결과) */
export default function VideoCard({ video, onOpen, layout = 'grid', showChannel = true }: Props) {
  const v = video;
  // 낭독기는 제목만 읽는다. 채널·조회수·날짜·길이는 화면에만 보인다. 라이브는 제목에 그 말이 없을 때만 붙인다
  const label = v.live && !v.title.includes('라이브') ? `라이브, ${v.title}` : v.title;

  const meta = [viewText(v.view_count), agoText(v.published_at)].filter(Boolean).join(' · ');
  const duration = durationText(v.duration_ms); // 공개 전이면 비어 있다

  return (
    <button type="button" className={`video-card ${layout}`} onClick={() => onOpen(v)} aria-label={label}>
      <span className={`thumb tone-${v.tone || 'sky'}`} aria-hidden="true">
        {v.label && <span className="thumb-label">{v.label}</span>}
        {v.live ? (
          <span className="thumb-live">
            <b>LIVE</b> {v.viewers}
          </span>
        ) : (
          duration && <span className="thumb-time">{duration}</span>
        )}
      </span>
      <span className="card-body" aria-hidden="true">
        {layout === 'grid' && showChannel && <span className="card-avatar">{v.channel.name.slice(0, 1)}</span>}
        <span className="card-copy">
          <strong>{v.title}</strong>
          {layout === 'list' && <span className="card-meta">{v.live ? v.viewers : meta}</span>}
          {showChannel && (
            <span className="card-channel">
              {layout === 'list' && <span className="card-avatar small">{v.channel.name.slice(0, 1)}</span>}
              {v.channel.name}
            </span>
          )}
          {layout === 'grid' && !v.live && <span className="card-meta">{meta}</span>}
          {layout === 'list' && v.description && <span className="card-desc">{v.description}</span>}
        </span>
      </span>
    </button>
  );
}
