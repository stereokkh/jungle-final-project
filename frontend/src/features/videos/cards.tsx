import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import { useSupport } from '../../a11y/support'
import { useApp } from '../../app/AppContext'
import { hueOf, lengthOf, sentenceOf, summaryOf, viewsOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'

// 그림은 꾸밈이라 읽지 않는다(제목이 옆에 있다). 받지 못하면 숨겨서 영상마다 다른 바탕색이 보이게 한다.
const Picture = ({ video }: { video: Video }) =>
  video.thumbnail_url && <img src={video.thumbnail_url} alt="" loading="lazy" onError={(event) => { event.currentTarget.hidden = true }} />

export function Thumbnail({ video }: { video: Video }) {
  return (
    <span className="thumbnail" style={{ '--hue': hueOf(video.title) } as CSSProperties}>
      <Picture video={video} />
      {video.live ? <span className="live-mark">LIVE</span> : <span className="length">{lengthOf(video)}</span>}
    </span>
  )
}

type CardProps = { video: Video; note?: string; row?: boolean }

export function VideoCard({ video, note, row = false }: CardProps) {
  const { support } = useSupport()
  const { openVideoMenu } = useApp()
  return (
    <div className={row ? 'card card-row' : 'card'}>
      {/* 시각 지원에서는 카드 하나를 한 문장으로 읽는다 */}
      <Link to={pathOf(video)} aria-label={support.visual ? sentenceOf(video) : undefined}>
        <Thumbnail video={video} />
        <span className="card-text">
          <Avatar name={video.channel.name} />
          <span>
            <h3>{video.title}</h3>
            <span>{video.channel.name}</span>
            <span>{note ?? viewsOf(video)}</span>
          </span>
        </span>
      </Link>
      <button type="button" className="icon-button card-more" aria-label={`${video.title} 더보기`} onClick={() => openVideoMenu(video)}><Icon name="more" /></button>
    </div>
  )
}

export function VideoGrid({ videos }: { videos: Video[] }) {
  return (
    <ul role="list" className="grid">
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
            <span className="number-image" style={{ '--hue': hueOf(video.title) } as CSSProperties}><Picture video={video} /></span>
            <span className="number-text"><b>{video.title}</b><span>{notes?.[index] ?? summaryOf(video)}</span></span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
