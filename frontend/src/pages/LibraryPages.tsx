import { useState } from 'react';
import { useAppState, type Library } from '../AppState';
import { useSupportFilter } from '../components/SupportFilter';
import VideoCard from '../components/VideoCard';
import { findVideo, VIDEOS } from '../data/catalog';
import { agoText } from '../format';
import type { Video } from '../types';

interface PageProps {
  onOpenVideo: (video: Video) => void;
}
interface Row {
  video: Video;
  note?: string;
}

const toRows = (ids: string[]): Row[] => ids.map(findVideo).filter((v) => v !== undefined).map((video) => ({ video }));

/** 영상 줄과 "빼기" 버튼. 빼고 나면 초점이 사라지지 않게 다음 줄의 빼기로, 없으면 제목으로 옮긴다 */
function RemovableList({ rows, empty, onOpenVideo, onRemove }: PageProps & { rows: Row[]; empty: string; onRemove: (id: string) => void }) {
  const { announce } = useAppState();
  const remove = (id: string, k: number) => {
    onRemove(id);
    announce('뺐습니다.');
    setTimeout(() => {
      const buttons = document.querySelectorAll<HTMLElement>('.saved-list .remove');
      (buttons[Math.min(k, buttons.length - 1)] ?? document.getElementById('list-title'))?.focus();
    }, 0);
  };
  if (rows.length === 0) return <p className="muted empty">{empty}</p>;
  return (
    <ul className="saved-list">
      {rows.map(({ video, note }, k) => (
        <li key={video.video_id}>
          <VideoCard video={video} layout="list" onOpen={onOpenVideo} />
          <div className="saved-side">
            {note && <span className="muted small">{note}</span>}
            <button type="button" className="btn ghost remove" aria-label={`빼기, ${video.title}`} onClick={() => remove(video.video_id, k)}>
              빼기
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** 구독: 구독한 채널의 영상을 새것부터 보여 준다. 채널을 고르면 그 채널만 남고, 구독을 끊을 수 있다. */
export function SubscriptionsPage({ onOpenVideo }: PageProps) {
  const { library, toggleIn } = useAppState();
  const { show, note } = useSupportFilter();
  const [picked, setPicked] = useState<number | null>(null);
  const channels = [...new Map(VIDEOS.map((v) => [v.channel.id, v.channel])).values()].filter((c) => library.subs.includes(c.id));
  const current = channels.find((c) => c.id === picked);
  const videos = VIDEOS.filter((v) => (current ? v.channel.id === current.id : library.subs.includes(v.channel.id)))
    // 라이브를 맨 앞에, 나머지는 새것부터
    .sort((a, b) => Number(b.live ?? false) - Number(a.live ?? false) || (b.published_at ?? '').localeCompare(a.published_at ?? ''));

  return (
    <section className="home" aria-labelledby="list-title">
      <h1 id="list-title" className="list-title" tabIndex={-1}>
        구독
      </h1>
      {channels.length > 0 && (
        <div className="chip-row" role="group" aria-label="채널">
          <button type="button" className={`chip ${current ? '' : 'on'}`} data-label="전체" aria-pressed={!current} onClick={() => setPicked(null)}>
            {!current && <span aria-hidden="true">✓ </span>}
            전체
          </button>
          {channels.map((c) => (
            <button key={c.id} type="button" className={`chip ${current === c ? 'on' : ''}`} data-label={c.name} aria-pressed={current === c} onClick={() => setPicked(c.id)}>
              {current === c && <span aria-hidden="true">✓ </span>}
              {c.name}
            </button>
          ))}
          {current && (
            <button
              type="button"
              className="btn outline"
              onClick={() => {
                toggleIn('subs', current.id);
                setPicked(null);
                document.getElementById('list-title')?.focus();
              }}
            >
              구독 취소
            </button>
          )}
        </div>
      )}
      <div className="video-grid">
        {videos.filter(show).map((v) => (
          <VideoCard key={v.video_id} video={v} onOpen={onOpenVideo} />
        ))}
      </div>
      {note(videos)}
      {channels.length === 0 && <p className="muted empty">구독한 채널이 없습니다. 영상 아래 “구독” 버튼을 누르면 여기에 모입니다.</p>}
    </section>
  );
}

const SHELVES: { key: 'saved' | 'liked'; t: string; empty: string }[] = [
  { key: 'saved', t: '저장한 영상', empty: '저장한 영상이 없습니다. 영상 아래 “보관함에 저장”을 누르면 여기에 모입니다.' },
  { key: 'liked', t: '좋아요한 영상', empty: '좋아요를 누른 영상이 없습니다.' },
];

/** 보관함: 저장한 영상과 좋아요한 영상 */
export function SavedPage({ onOpenVideo }: PageProps) {
  const { library, toggleIn } = useAppState();
  const [shelf, setShelf] = useState(SHELVES[0]);
  return (
    <section className="home" aria-labelledby="list-title">
      <h1 id="list-title" className="list-title" tabIndex={-1}>
        보관함
      </h1>
      <div className="chip-row" role="group" aria-label="목록">
        {SHELVES.map((x) => (
          <button key={x.key} type="button" className={`chip ${shelf === x ? 'on' : ''}`} data-label={`${x.t} ${library[x.key].length}`} aria-pressed={shelf === x} onClick={() => setShelf(x)}>
            {shelf === x && <span aria-hidden="true">✓ </span>}
            {x.t} {library[x.key].length}
          </button>
        ))}
      </div>
      <RemovableList rows={toRows(library[shelf.key])} empty={shelf.empty} onOpenVideo={onOpenVideo} onRemove={(id) => toggleIn(shelf.key, id)} />
    </section>
  );
}

/** 시청 기록: 최근에 본 것부터. 전체 지우기는 바로 되돌릴 수 있다. */
export function HistoryPage({ onOpenVideo }: PageProps) {
  const { library, updateLibrary, announce } = useAppState();
  const [cleared, setCleared] = useState<Library['history'] | null>(null);
  const rows = library.history.flatMap((h) => {
    const video = findVideo(h.id);
    return video ? [{ video, note: `${agoText(h.at)} 봄` }] : [];
  });
  return (
    <section className="home" aria-labelledby="list-title">
      <div className="row between">
        <h1 id="list-title" className="list-title" tabIndex={-1}>
          시청 기록
        </h1>
        {/* 같은 버튼이 "전체 지우기"와 "되돌리기"를 오간다. 그래서 눌러도 초점이 그대로 남는다 */}
        {(rows.length > 0 || cleared) && (
          <button
            type="button"
            className="btn ghost"
            onClick={() => {
              const undo = rows.length === 0 && cleared;
              setCleared(undo ? null : library.history);
              updateLibrary({ history: undo || [] });
              announce(undo ? '되돌렸습니다.' : '기록을 지웠습니다.');
            }}
          >
            {rows.length > 0 ? '전체 지우기' : '되돌리기'}
          </button>
        )}
      </div>
      {!library.keepHistory && <p className="muted">기록 저장이 꺼져 있습니다. 설정에서 켤 수 있습니다.</p>}
      <RemovableList
        rows={rows}
        empty="본 영상이 없습니다."
        onOpenVideo={onOpenVideo}
        onRemove={(id) => updateLibrary({ history: library.history.filter((h) => h.id !== id) })}
      />
    </section>
  );
}
