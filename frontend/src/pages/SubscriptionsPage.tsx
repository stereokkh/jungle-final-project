import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { useIsMobile } from '../app/useIsMobile'
import { USE_SAMPLE } from '../data/api'
import { channelsOf } from '../data/channels'
import { NEW_VIDEOS } from '../data/sample'
import { channelPath } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import ChannelCard from '../features/videos/ChannelCard'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import { FirstChannelsDialog, useFirstChannels } from '../features/videos/FirstChannels'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ListStatus from '../features/videos/ListStatus'
import ShowMore from '../features/videos/ShowMore'
import ListenButton from '../features/voice/ListenButton'
import ChannelAvatar from '../features/videos/ChannelAvatar'
import Icon from '../shared/Icon'

export default function SubscriptionsPage() {
  const { signedIn } = useViewer()
  if (!signedIn) return <LoginNeeded name="구독" icon="subscriptions" title="새 영상을 놓치지 마세요" text="로그인하면 구독한 채널의 새 영상과 라이브를 모아 볼 수 있습니다." />
  return <Subscriptions />
}

// 구독한 채널을 모두 보고, 채널마다 알림을 바꾸거나 구독을 취소하는 화면
export function AllChannelsPage() {
  const { signedIn } = useViewer()
  if (!signedIn) return <LoginNeeded name="모든 구독 채널" icon="subscriptions" title="새 영상을 놓치지 마세요" text="로그인하면 구독한 채널을 모아 볼 수 있습니다." />
  return <AllChannels />
}

function AllChannels() {
  const titleRef = usePage('모든 구독 채널')
  const { subscribed } = useViewer()
  const [names] = useState(subscribed) // 취소한 채널도 다시 구독할 수 있게, 떠날 때까지 남겨 둔다
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="list-title">모든 구독 채널</h1>
      {names.length === 0 && <p>아직 구독한 채널이 없습니다.</p>}
      <ul role="list" className="channel-list">{channelsOf(names).map(({ name }) => <li key={name}><ChannelCard name={name} /></li>)}</ul>
    </>
  )
}

function Subscriptions() {
  const titleRef = usePage('구독')
  const navigate = useNavigate()
  const { support } = useSupport()
  const { subscribed, hidden } = useViewer()
  const { isFirst } = useFirstChannels()
  const [choosing, setChoosing] = useState(false)
  const channels = channelsOf(subscribed)
  const { videos } = useVideos()
  const news = (USE_SAMPLE ? NEW_VIDEOS : videos).filter((video) => subscribed.includes(video.channel.name) && !hidden.includes(video.video_id))

  const newest = news.toSorted((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
  const mobile = useIsMobile()

  const plays = usePlayCommands(newest)
  useVoiceCommands([
    ...(support.visual ? plays : []),
    ...channels.map(({ name }, index) => ({ phrase: `${name} 열어 줘`, quiet: index > 0, run: () => { navigate(channelPath(name)) } })),
  ])

  if (!support.visual) {
    return (
      <>
        {/* 웹은 구독 채널이 왼쪽 메뉴에 있어서 새 영상만 보여 준다. 휴대폰은 위쪽에 채널 줄을 두고 옆으로 밀어 넘긴다. */}
        {mobile && channels.length > 0 && (
          <ul role="list" className="channels" aria-label="구독한 채널">
            {channels.map((channel) => (
              <li key={channel.name}>
                <Link to={channelPath(channel.name)} className={channel.live ? 'on-air' : undefined}>
                  <ChannelAvatar name={channel.name} /><span>{channel.name}</span>{channel.live && <small>라이브</small>}
                </Link>
              </li>
            ))}
          </ul>
        )}
        <div className="page-head">
          <h1 ref={titleRef} tabIndex={-1} className="list-title">구독</h1>
          {channels.length > 0 && <Link to="/subscriptions/channels" className="button plain accent">모든 구독 채널</Link>}
        </div>
        <h2 className="sr-only">새 영상</h2>
        <ListStatus />
        {channels.length === 0 && <p>아직 구독한 채널이 없습니다.</p>}
        <ShowMore videos={newest}>{(shown) => <VideoGrid videos={shown} />}</ShowMore>
      </>
    )
  }

  // 채널 이름을 먼저 읽고, 먼저 듣기로 한 채널을 앞에 둔다. 라이브 여부로는 순서를 바꾸지 않는다.
  const ordered = channels.toSorted((a, b) => Number(isFirst(b.name)) - Number(isFirst(a.name)))
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="list-title">구독</h1>
      {newest.length > 0 && <ListenButton label={`새 영상 ${Math.min(FIVE, newest.length)}개 듣기`} text={() => listOf('새 영상', newest.slice(0, FIVE))} />}
      <h2>구독한 채널 {channels.length}개</h2>
      {channels.length === 0 && <p>아직 구독한 채널이 없습니다.</p>}
      <ul role="list" className="channel-rows">
        {ordered.map(({ name, news }) => (
          <li key={name}>
            <Link to={channelPath(name)} className="channel-row" aria-label={`${name}, ${news}${isFirst(name) ? ', 먼저 듣는 채널' : ''}`}>
              <ChannelAvatar name={name} />
              <span><b>{name}</b><small>{news}{isFirst(name) && ' · 먼저 듣는 채널'}</small></span>
            </Link>
          </li>
        ))}
      </ul>
      {channels.length > 0 && <button type="button" className="wide-button" onClick={() => setChoosing(true)}><Icon name="star" />먼저 들을 채널 고르기</button>}
      <h2>새 영상</h2>
      <ListStatus />
      <ShowMore videos={newest} step={12}>{(shown) => <NumberedList videos={shown} more />}</ShowMore>
      {choosing && <FirstChannelsDialog names={channels.map(({ name }) => name)} onClose={() => setChoosing(false)} />}
    </>
  )
}
