import { Link, useNavigate } from 'react-router'
import { usePage } from '../../a11y/usePage'
import { useVoiceCommands } from '../../app/AppContext'
import { useSubscriberText } from '../../data/community'
import { aboutOf } from '../../data/sample'
import { pathOf, type Video } from '../../data/types'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
import ListenButton from '../voice/ListenButton'
import { NumberedList } from './cards'
import { FirstChannelButton } from './FirstChannels'
import { FIVE, listOf, usePlayCommands } from './listen'
import ListStatus from './ListStatus'
import ShowMore from './ShowMore'
import SubscribeButton from './SubscribeButton'

// name은 주소의 이름, title은 화면에 보이는 이름. 내 채널만 둘이 다르다.
export type ChannelProps = { name: string; title: string; videos: Video[]; channel?: Video['channel'] | null }

// 시각 지원의 채널 화면. 모양은 일반인 화면과 같고, 메뉴를 고르지 않아도 되게 자주 쓰는 것부터 차례로 놓는다.
export default function VisualChannel({ name, title, videos: all, channel, ready }: ChannelProps & { ready: boolean }) {
  const titleRef = usePage(title)
  const navigate = useNavigate()
  const live = all.find((video) => video.live)
  const videos = all.filter((video) => !video.live).toSorted((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
  const about = aboutOf(name)
  const subscribers = useSubscriberText(name, channel)
  const plays = usePlayCommands(videos)
  useVoiceCommands([...(live ? [{ phrase: '라이브 바로 보기', run: () => { navigate(pathOf(live)) } }] : []), ...plays])
  const count = Math.min(FIVE, videos.length)
  return (
    <div className="channel-page">
      <div className="channel-banner" />
      <div className="channel-head">
        {live ? <span className="on-air" aria-hidden="true"><Avatar name={title} picture={channel?.picture_url} /><small>라이브</small></span> : <Avatar name={title} picture={channel?.picture_url} />}
        <div>
          <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
          <p className="sub">{live && '지금 라이브 중 · '}{subscribers && `${subscribers} · `}영상 {videos.length}개</p>
          <div className="channel-buttons">
            {live && <Link to={pathOf(live)} className="wide-button strong"><Icon name="live" />라이브 바로 보기</Link>}
            <SubscribeButton channel={name} id={channel?.id} />{name !== '나' && <FirstChannelButton name={name} />}
            {count > 0 && <ListenButton label={`새 영상 ${count}개 듣기`} text={() => listOf('새 영상', videos.slice(0, FIVE))} />}
          </div>
        </div>
      </div>
      <h2>영상</h2>
      <ListStatus />
      {ready && videos.length === 0 && <p>아직 올라온 영상이 없습니다.</p>}
      <ShowMore videos={videos} step={12}>{(shown) => <NumberedList videos={shown} own />}</ShowMore>
      <h2>더 알아보기</h2>
      <details><summary>라이브 다시보기</summary><p>아직 올라온 것이 없습니다.</p></details>
      <details><summary>재생목록</summary><p>아직 올라온 것이 없습니다.</p></details>
      {about && <details><summary>채널 설명</summary><p className="lines">{about}</p></details>}
    </div>
  )
}
