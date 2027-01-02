import { useEffect, useRef, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import { useApp, type MenuOptions } from '../../app/AppContext'
import { ago, countOf, hueOf, lengthOf, sentenceOf, viewsOf } from '../../data/format'
import { channelPath, pathOf, type Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
import { glow } from './glow'
import { usePreview } from './Preview'
import VideoLink from './VideoLink'

// 그림은 꾸밈이라 읽지 않는다(제목이 옆에 있다). 받지 못하면 숨겨서 영상마다 다른 바탕색이 보이게 한다.
export const Picture = ({ video }: { video: Video }) =>
  video.thumbnail_url && <img src={video.thumbnail_url} alt="" loading="lazy" onError={(event) => { event.currentTarget.hidden = true }} />

// 보다 만 영상에는 본 만큼 막대를 그린다. silent는 카드의 링크가 번호와 길이를 이미 읽어서 그림 위의 글자를 읽지 않는 것이다.
export function Thumbnail({ video, watched: given, number, preview, silent }: { video: Video; watched?: number; number?: number; preview?: ReactNode; silent?: boolean }) {
  const { positions } = useViewer()
  const at = positions[video.video_id]
  const watched = given ?? (at && !video.live ? Math.min(1, at / video.duration_ms) : undefined)
  return (
    <span className="thumbnail" aria-hidden={silent} style={{ '--hue': hueOf(video.title) } as CSSProperties}>
      <Picture video={video} />
      {video.live ? <span className="live-mark"><Icon name="live" />라이브</span> : <span className="length">{lengthOf(video)}</span>}
      {!preview && watched !== undefined && <span className="watched" style={{ width: `${watched * 100}%` }} />}
      {preview}
      {number !== undefined && <span className="number">{number}</span>}
    </span>
  )
}

// 기본 화면의 카드에서 채널로 가는 곳. 아이콘은 이름과 같은 곳으로 가므로 마우스와 터치로만 누르고, 키보드와 스크린 리더는 이름만 쓴다.
const ChannelIcon = ({ channel: { name, picture_url } }: { channel: Video['channel'] }) => <Link to={channelPath(name)} className="channel-icon" tabIndex={-1} aria-hidden="true"><Avatar name={name} picture={picture_url} /></Link>
// 기본 화면 카드의 채널 이름. 채널은 제목 링크의 문장에 들어 있으므로, Tab이 카드마다 한 번만 멈추게 마우스와 터치로만 누른다.
const CardChannelName = ({ name }: { name: string }) => <Link to={channelPath(name)} className="channel-name" tabIndex={-1} aria-hidden="true">{name}</Link>

// 조회수와 올린 때. 눈으로는 그림과 숫자만 보이고, 스크린 리더는 "조회수 33만회"로 읽는다.
const Views = ({ video }: { video: Video }) => (video.live
  ? viewsOf(video)
  : <><span className="sr-only">조회수 {countOf(video.view_count)}회, </span><span aria-hidden="true"><Icon name="views" />{countOf(video.view_count)}</span> <span>{ago(video.published_at)}</span></>)

// 카드에 마우스를 올렸을 때의 바탕색
const glowOf = (video: Video) => ({
  style: { '--hue': hueOf(video.title) } as CSSProperties,
  onPointerEnter: (event: PointerEvent<HTMLElement>) => void glow(event.currentTarget, video.thumbnail_url),
})

type CardProps = { video: Video; note?: string; row?: boolean; watched?: number; own?: boolean; feed?: boolean; remove?: MenuOptions['remove'] } // watched: 본 만큼(0~1), own: 채널 화면이라 채널을 되풀이하지 않는다, feed: 추천이라 [관심 없음]을 누르면 그 자리에 알린다

// [더보기]는 기본 화면에서 Tab 순서에 넣지 않는다. 키보드로는 카드 링크에서 Shift+F10이나 메뉴 키로 열고, 화면 낭독기는 읽기 모드로 닿는다.
// 시각 지원 목록(NumberedList)은 큰 버튼으로 두므로 Tab 순서에 넣는다(inTabOrder).
const MoreButton = ({ video, remove, inTabOrder = false }: { video: Video; remove?: MenuOptions['remove']; inTabOrder?: boolean }) => {
  const { openVideoMenu } = useApp()
  return (
    <button
      type="button"
      tabIndex={inTabOrder ? undefined : -1}
      className="icon-button card-more"
      aria-label={`${video.title} 더보기`}
      onClick={(event) => openVideoMenu(video, event.currentTarget, { remove })}
    >
      <Icon name="more" />
    </button>
  )
}

// 카드 링크에서 Shift+F10이나 메뉴 키를 누르면 [더보기] 메뉴를 연다
function useMenuKeys(video: Video, remove?: MenuOptions['remove']) {
  const { openVideoMenu } = useApp()
  return (event: KeyboardEvent<HTMLElement>) => {
    if (event.key !== 'ContextMenu' && !(event.shiftKey && event.key === 'F10')) return
    event.preventDefault()
    openVideoMenu(video, event.currentTarget, { remove })
  }
}

// 카드 링크의 이름: 제목, 채널, 길이, 조회수를 한 문장으로 읽는다(시각 지원 목록과 같다).
// 링크 안에는 제목만 둔다. "5:58"은 "5분 58초"로 읽는 것처럼 보이는 글자와 읽는 말이 다른 것을 함께 넣으면,
// 보이는 글자를 말해서 누르는 사람이 카드를 고르지 못한다(KWCAG 6.5.3, #332). 링크는 CSS로 카드 전체로 넓힌다.
const nameOf = (video: Video, note?: string) => `${sentenceOf(video)}${note ? ` ${note}.` : ''}`

// 추천에서 뺀 영상의 자리. 바로 되돌릴 수 있다.
function Removed({ text, undo }: { text: string; undo: () => void }) {
  const ref = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const timer = setTimeout(() => ref.current?.focus(), 50) // 누른 버튼이 사라졌다
    return () => clearTimeout(timer)
  }, [])
  return <div className="card removed"><p role="status">{text}<small>설정의 추천 관리에서 언제든 되돌릴 수 있습니다.</small></p><button ref={ref} type="button" className="button" onClick={undo}>실행취소</button></div>
}

export function VideoCard({ video, note, row = false, watched, own = false, feed = false, remove }: CardProps) {
  const { hidden, blocked, toggle } = useViewer()
  const menuKeys = useMenuKeys(video, remove)
  const { preview, hover } = usePreview(video)
  if (row) return <ResultCard video={video} remove={remove} />
  if (feed && hidden.includes(video.video_id)) return <Removed text="이 영상을 추천하지 않습니다." undo={() => toggle('hidden', video.video_id)} />
  if (feed && blocked.includes(video.channel.name)) return <Removed text={`${video.channel.name} 채널을 추천하지 않습니다.`} undo={() => toggle('blocked', video.channel.name)} />
  const { style, onPointerEnter } = glowOf(video)
  // 제목 링크가 카드 전체로 넓어져 있어서, 채널과 [더보기]가 아닌 곳은 어디를 눌러도 영상이 열린다
  return (
    <div className="card glow" style={style} onPointerEnter={(event) => { onPointerEnter(event); hover.onPointerEnter(event) }} onPointerLeave={hover.onPointerLeave}>
      <div className="card-main">
        <Thumbnail video={video} watched={watched} preview={preview} />
        <div className="card-text">
          {!own && <ChannelIcon channel={video.channel} />}
          <span>
            <h3><VideoLink video={video} aria-label={nameOf(video, note)} onKeyDown={menuKeys}>{video.title}</VideoLink></h3>
            {!own && <span className="card-channel"><CardChannelName name={video.channel.name} /></span>}
            <span className="views">{note ?? <Views video={video} />}</span>
          </span>
        </div>
      </div>
      <MoreButton video={video} remove={remove} />
    </div>
  )
}

// 검색 결과 한 줄: 큰 그림 옆에 제목, 조회수, 채널, 설명
function ResultCard({ video, remove }: { video: Video; remove?: MenuOptions['remove'] }) {
  const menuKeys = useMenuKeys(video, remove)
  const { preview, hover } = usePreview(video)
  return (
    <div className="card result" {...hover}>
      <div className="card-main">
        <Thumbnail video={video} preview={preview} />
        <div className="result-text">
          <h3><VideoLink video={video} aria-label={nameOf(video)} onKeyDown={menuKeys}>{video.title}</VideoLink></h3>
          <span className="views"><Views video={video} /></span>
          <span className="result-channel"><ChannelIcon channel={video.channel} /><CardChannelName name={video.channel.name} /></span>
          <span className="result-about">{video.description}</span>
        </div>
      </div>
      <MoreButton video={video} remove={remove} />
    </div>
  )
}

// 시청 화면 옆의 작은 카드. 유튜브처럼 채널 이름을 눌러도 영상이 열린다.
export function CompactCard({ video }: { video: Video }) {
  const menuKeys = useMenuKeys(video)
  return (
    <div className="card compact glow" {...glowOf(video)}>
      <div className="card-main">
        <Thumbnail video={video} silent />
        <div className="compact-text">
          <h3><VideoLink video={video} aria-label={nameOf(video)} onKeyDown={menuKeys}>{video.title}</VideoLink></h3>
          <span aria-hidden="true">{video.channel.name}</span>
          <span className="views" aria-hidden="true"><Views video={video} /></span>
        </div>
      </div>
      <MoreButton video={video} />
    </div>
  )
}

export function VideoGrid({ videos, own, feed }: { videos: Video[]; own?: boolean; feed?: boolean }) {
  return (
    <ul role="list" className="grid">
      {videos.map((video) => <li key={video.video_id}><VideoCard video={video} own={own} feed={feed} /></li>)}
    </ul>
  )
}

// 시각 지원의 목록. 일반인 화면과 같은 카드에 번호를 붙여서 "1번 재생"처럼 고를 수 있다.
// 카드 하나에 Tab이 한 번만 멈추도록 링크는 하나이고, 번호부터 조회수까지 한 문장으로 읽는다. 나머지 글자는 링크가 이미 읽으므로 화면 낭독기에는 숨긴다.
// rows는 검색 결과처럼 한 줄에 하나씩 놓고, own은 채널 화면이라 채널을 되풀이하지 않는다. more는 [나중에 볼 영상], [관심 없음] 같은 메뉴를 함께 둔다.
export function NumberedList({ videos, from = 1, notes, more = false, rows = false, own = false }: { videos: Video[]; from?: number; notes?: string[]; more?: boolean; rows?: boolean; own?: boolean }) {
  return (
    <ul role="list" className={rows ? 'numbered rows' : 'numbered grid'}>
      {videos.map((video, index) => (
        <li key={video.video_id} className={rows ? 'card result' : 'card glow'} {...(!rows && glowOf(video))}>
          <div className="card-main">
            <Thumbnail video={video} number={from + index} silent />
            <span className={rows ? 'result-text' : 'card-text'}>
              {!rows && !own && <Avatar name={video.channel.name} picture={video.channel.picture_url} />}
              <span>
                <b className="card-title"><Link to={pathOf(video)} aria-label={`${from + index}번. ${sentenceOf(video)}${notes ? ` ${notes[index]}.` : ''}`}>{video.title}</Link></b>
                {!own && <span aria-hidden="true">{rows && <Avatar name={video.channel.name} picture={video.channel.picture_url} />}{video.channel.name}</span>}
                <span className="views" aria-hidden="true">{notes?.[index] ?? <Views video={video} />}</span>
              </span>
            </span>
          </div>
          {more && <MoreButton video={video} inTabOrder />}
        </li>
      ))}
    </ul>
  )
}
