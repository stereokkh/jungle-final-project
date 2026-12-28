import { Link, useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { withObjectParticle } from '../data/format'
import { USE_SAMPLE } from '../data/api'
import { channelsOf } from '../data/channels'
import { NEW_VIDEOS } from '../data/sample'
import { channelPath } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import ShowMore from '../features/videos/ShowMore'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'

export default function SubscriptionsPage() {
  const { signedIn } = useViewer()
  if (!signedIn) return <LoginNeeded name="구독" icon="subscriptions" title="새 영상을 놓치지 마세요" text="로그인하면 구독한 채널의 새 영상과 라이브를 모아 볼 수 있습니다." />
  return <Subscriptions />
}

function Subscriptions() {
  const titleRef = usePage('구독')
  const navigate = useNavigate()
  const { support } = useSupport()
  const { subscribed, favorites, toggle } = useViewer()
  const channels = channelsOf(subscribed)
  const { videos } = useVideos()
  const news = (USE_SAMPLE ? NEW_VIDEOS : videos).filter((video) => subscribed.includes(video.channel.name))

  useVoiceCommands(channels.slice(0, 1).map(({ name }) => ({ phrase: `${name} 열어 줘`, run: () => navigate(channelPath(name)) })))

  if (!support.visual) {
    return (
      <>
        <h1 ref={titleRef} tabIndex={-1}>구독</h1>
        <ul role="list" className="channels">
          {channels.map((channel) => (
            <li key={channel.name}>
              <Link to={channelPath(channel.name)}><Avatar name={channel.name} />{channel.name}{channel.live && <small>LIVE</small>}</Link>
            </li>
          ))}
        </ul>
        <h2>새 영상</h2>
        <ListStatus />
        {channels.length === 0 && <p>아직 구독한 채널이 없습니다.</p>}
        <ShowMore videos={news}>{(shown) => <VideoGrid videos={shown} />}</ShowMore>
      </>
    )
  }

  // 채널 이름을 먼저 읽고, 즐겨찾기한 채널을 앞에 둔다. 라이브 여부로는 순서를 바꾸지 않는다.
  const isFavorite = (name: string) => favorites.includes(name)
  const ordered = channels.toSorted((a, b) => Number(isFavorite(b.name)) - Number(isFavorite(a.name)))
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>구독한 채널 {channels.length}개</h1>
      <ul role="list" className="numbered">
        {ordered.map(({ name, news }, index) => (
          <li key={name} className="channel-row">
            <Link to={channelPath(name)} className="number-card" aria-label={`${index + 1}번. ${name}, ${isFavorite(name) ? '즐겨찾기, ' : ''}${news}`}>
              <span className="number">{index + 1}</span>
              <span className="number-text"><b>{name}</b><span>{isFavorite(name) && '즐겨찾기 · '}{news}</span></span>
            </Link>
            <button
              type="button"
              className="favorite"
              aria-pressed={isFavorite(name)}
              aria-label={`${name} 즐겨찾기`}
              onClick={() => {
                toggle('favorites', name)
                announce(`${withObjectParticle(name)} ${isFavorite(name) ? '즐겨찾기에서 뺐습니다.' : '즐겨찾기에 넣었습니다.'}`)
              }}
            >
              <Icon name="star" />즐겨찾기
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}
