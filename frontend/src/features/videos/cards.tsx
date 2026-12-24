import { Link } from 'react-router'
import { useSupport } from '../../a11y/support'
import { lengthOf, sentenceOf, summaryOf, viewsOf } from '../../data/format'
import { hasCaptions, hasDescription, pathOf, type Video } from '../../data/types'

export function Thumbnail({ video }: { video: Video }) {
  return (
    <span className="thumbnail">
      {video.live && <span className="live-mark">LIVE</span>}
      <span className="length">{video.live ? viewsOf(video) : lengthOf(video)}</span>
    </span>
  )
}

export function Badge({ video }: { video: Video }) {
  if (hasDescription(video) && hasCaptions(video)) return <span className="badge">배리어프리 · 해설+자막</span>
  if (hasDescription(video)) return <span className="badge">해설</span>
  if (hasCaptions(video)) return <span className="badge plain">자막</span>
  return null
}

type CardProps = { video: Video; note?: string; row?: boolean }

export function VideoCard({ video, note, row = false }: CardProps) {
  const { support } = useSupport()
  return (
    <Link
      to={pathOf(video)}
      className={row ? 'card card-row' : 'card'}
      aria-label={support.visual ? sentenceOf(video) : undefined} // 시각 지원에서는 카드 하나를 한 문장으로 읽는다
    >
      <Thumbnail video={video} />
      <span className="card-text">
        <h3>{video.title}</h3>
        <span>{note ?? (video.live ? video.channel.name : `${video.channel.name} · ${viewsOf(video)}`)}</span>
        {!note && <Badge video={video} />}
        {!note && !row && video.live?.scene && <span className="scene"><b>지금 장면</b> {video.live.scene}</span>}
      </span>
    </Link>
  )
}

export function VideoGrid({ videos, wide = false }: { videos: Video[]; wide?: boolean }) {
  return (
    <ul role="list" className={wide ? 'grid wide' : 'grid'}>
      {videos.map((video) => <li key={video.video_id}><VideoCard video={video} /></li>)}
    </ul>
  )
}

// 시각 지원의 목록. "1번 재생"처럼 번호로 고를 수 있다.
export function NumberedList({ videos, from = 1, notes }: { videos: Video[]; from?: number; notes?: string[] }) {
  return (
    <ul role="list" className="numbered">
      {videos.map((video, index) => (
        <li key={video.video_id}>
          <Link to={pathOf(video)} className="number-card" aria-label={`${from + index}번. ${sentenceOf(video)}${notes ? ` ${notes[index]}.` : ''}`}>
            <span className="number">{from + index}</span>
            <span className="number-image" />
            <span className="number-text"><b>{video.title}</b><span>{notes?.[index] ?? summaryOf(video)}</span></span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
