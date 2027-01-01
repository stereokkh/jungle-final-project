import { useLayoutEffect, useRef, useState } from 'react'
import { useParams } from 'react-router'
import Modal from '../a11y/Modal'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { useMember } from '../app/useMember'
import { USE_SAMPLE } from '../data/api'
import { useSubscriberText } from '../data/community'
import { countOf } from '../data/format'
import { useMyChannel } from '../data/myChannel'
import { aboutOf, isCommenter, profileOf } from '../data/sample'
import { channelPath, type Video } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { VideoCard, VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import Shelf, { SHELF } from '../features/videos/Shelf'
import ShowMore from '../features/videos/ShowMore'
import SubscribeButton from '../features/videos/SubscribeButton'
import VideoLink from '../features/videos/VideoLink'
import VisualChannel, { type ChannelProps } from '../features/videos/VisualChannel'
import Avatar from '../shared/Avatar'
import ChipRow from '../shared/ChipRow'
import Icon from '../shared/Icon'
import { useSwap } from '../shared/motion'
import NotFoundPage from './NotFoundPage'

const TABS = ['홈', '동영상', '라이브', '재생목록']

const time = (video: Video) => Date.parse(video.published_at)
const SORTS = {
  최신순: (a: Video, b: Video) => time(b) - time(a),
  인기순: (a: Video, b: Video) => b.view_count - a.view_count,
  날짜순: (a: Video, b: Video) => time(a) - time(b),
}

export default function ChannelPage() {
  const { name = '' } = useParams()
  const { videos, status } = useVideos()
  const { support } = useSupport()
  const { signedIn, name: myName } = useViewer()
  const mine = name === '나' // 내 채널의 주소. 화면에는 계정 이름을 보여 준다
  const myChannel = useMyChannel()
  if (mine && !signedIn) return <LoginNeeded name="내 채널" icon="person" title="내 채널을 확인하세요" text="로그인하면 내 채널과 올린 영상을 볼 수 있습니다." />
  if (status === 'ready' && !videos.some((video) => video.channel.name === name) && !isCommenter(name)) return <NotFoundPage title="채널을 찾을 수 없습니다" />
  const own = videos.filter((video) => (mine ? myChannel && video.channel.id === myChannel.id : video.channel.name === name))
  const props = { name, title: mine ? myName : name, videos: own, channel: mine ? myChannel : own[0]?.channel }
  return support.visual ? <VisualChannel key={name} {...props} ready={status === 'ready'} /> : <Channel key={name} {...props} />
}

function Channel({ name, title, videos: channel, channel: info }: ChannelProps) {
  const titleRef = usePage(title)
  const [tab, setTab] = useState(TABS[0])
  const tabsRef = useRef<HTMLDivElement>(null)
  const [aboutOpen, setAboutOpen] = useState(false)
  const { status } = useVideos()
  const [sort, setSort] = useState<keyof typeof SORTS>('최신순')
  const own = channel.filter((video) => !video.live)
  const listed = channel.filter((video) => tab !== '재생목록' && (tab === '라이브') === (video.live !== null))
  const swap = useSwap(sort, useSupport().lessMotion) // 정렬 버튼은 바로 바뀌고 목록은 옅어졌다가 바뀐다
  const videos = listed.toSorted(SORTS[swap.shown])
  // 고른 탭 아래의 줄이 있을 자리. 글자 크기나 창 폭이 바뀌면 다시 잰다
  const [line, setLine] = useState({ left: 0, width: 0 })
  useLayoutEffect(() => {
    const row = tabsRef.current!
    const watcher = new ResizeObserver(() => {
      const { offsetLeft: left, offsetWidth: width } = row.querySelectorAll('button')[TABS.indexOf(tab)]
      setLine((old) => (old.left === left && old.width === width ? old : { left, width }))
    })
    for (const button of row.querySelectorAll('button')) watcher.observe(button)
    return () => watcher.disconnect()
  }, [tab])
  const about = aboutOf(name)
  const counted = useSubscriberText(name, info)
  const subscribers = USE_SAMPLE && own.length === 0 && isCommenter(name) ? `구독자 ${profileOf(name).subscribers}명` : counted

  // [모두 보기]를 누르면 그 메뉴로 옮기고, 누른 버튼이 사라지므로 초점도 메뉴로 옮긴다
  function showAll(next: string, order: keyof typeof SORTS) {
    setTab(next)
    setSort(order)
    tabsRef.current!.querySelectorAll('button')[TABS.indexOf(next)].focus()
  }
  const home = [
    { name: '지금 라이브', videos: channel.filter((video) => video.live), all: () => showAll('라이브', '최신순') },
    { name: '최근 영상', videos: own.toSorted(SORTS.최신순), all: () => showAll('동영상', '최신순') },
    { name: '인기 영상', videos: own.toSorted(SORTS.인기순), all: () => showAll('동영상', '인기순') },
  ].filter((shelf) => shelf.videos.length > 0)

  const onAir = channel.find((video) => video.live)

  return (
    <div className="channel-page">
      <div className="channel-banner" />
      <div className="channel-head">
        {/* 방송 중이면 아이콘을 눌러 바로 라이브로 간다 */}
        {onAir ? <VideoLink video={onAir} className="on-air" aria-label="지금 라이브 보기"><Avatar name={title} picture={info?.picture_url} /><small aria-hidden="true">라이브</small></VideoLink> : <Avatar name={title} picture={info?.picture_url} />}
        <div>
          <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
          <p className="sub">{subscribers && `${subscribers} · `}영상 {own.length}개</p>
          {about && (
            <button type="button" className="channel-about" aria-haspopup="dialog" onClick={() => setAboutOpen(true)}>
              <span>{about.split('\n')[0]}</span><b>...더보기</b>
            </button>
          )}
          <SubscribeButton channel={name} id={info?.id} />
        </div>
      </div>
      <div ref={tabsRef} className="channel-tabs" role="group" aria-label="채널 메뉴">
        {TABS.map((label) => <button key={label} type="button" aria-pressed={label === tab} onClick={() => setTab(label)}>{label}</button>)}
        {line.width > 0 && <span className="tab-line" aria-hidden="true" style={{ width: line.width, translate: `${line.left}px 0` }} />}
      </div>
      {tab === '동영상' && videos.length > 1 && (
        <ChipRow label="정렬">
          {(Object.keys(SORTS) as (keyof typeof SORTS)[]).map((name) => <button key={name} type="button" className="chip" aria-pressed={name === sort} onClick={() => setSort(name)}>{name}</button>)}
        </ChipRow>
      )}
      <ListStatus />
      {tab === '홈' ? (
        <div className="channel-home">
          {status === 'ready' && home.length === 0 && <p>아직 올라온 것이 없습니다.</p>}
          {home.map((shelf) => (
            <Shelf key={shelf.name} name={shelf.name} count={shelf.videos.length} onAll={shelf.all}>
              {shelf.videos.slice(0, SHELF).map((video) => <li key={video.video_id}><VideoCard video={video} own /></li>)}
            </Shelf>
          ))}
        </div>
      ) : (
        <>
          <h2 className="sr-only">{tab}</h2>
          {status === 'ready' && videos.length === 0 && <p>아직 올라온 것이 없습니다.</p>}
          <ShowMore key={tab + swap.shown} className={swap.className} videos={videos}>{(shown) => <VideoGrid videos={shown} own />}</ShowMore>
        </>
      )}
      {aboutOpen && about && (
        <About
          name={title}
          path={channelPath(name)}
          about={about}
          facts={[...(subscribers ? [subscribers] : []), `영상 ${own.length}개`, `조회수 ${countOf(own.reduce((sum, video) => sum + video.view_count, 0))}회`]}
          onClose={() => setAboutOpen(false)}
        />
      )}
    </div>
  )
}

// 채널 설명 전체와 숫자, 공유와 신고
function About({ name, path, about, facts, onClose }: { name: string; path: string; about: string; facts: string[]; onClose: () => void }) {
  const { share, soon } = useApp()
  const member = useMember()
  return (
    <Modal title={name} onClose={onClose}>
      {(close) => (
        <div className="about">
          <button type="button" className="icon-button about-close" aria-label="닫기" onClick={close}><Icon name="close" /></button>
          <h3>설명</h3>
          <p>{about}</p>
          <h3>추가 정보</h3>
          <ul role="list">{facts.map((fact) => <li key={fact}>{fact}</li>)}</ul>
          <div className="about-buttons">
            <button type="button" className="button" onClick={() => { close(); share(path) }}><Icon name="share" />채널 공유</button>
            <button type="button" className="button" onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" />채널 신고</button>
          </div>
        </div>
      )}
    </Modal>
  )
}
