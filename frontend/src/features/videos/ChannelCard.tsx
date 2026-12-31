import { Link } from 'react-router'
import { useSubscriberText } from '../../data/community'
import { aboutOf } from '../../data/sample'
import { channelPath } from '../../data/types'
import { useVideos } from '../../data/videos'
import ChannelAvatar from './ChannelAvatar'
import SubscribeButton from './SubscribeButton'

// 검색 결과와 [모든 구독 채널]의 채널 한 줄
export default function ChannelCard({ name }: { name: string }) {
  const { videos } = useVideos()
  const subscribers = useSubscriberText(name, videos.find((video) => video.channel.name === name)?.channel)
  const count = videos.filter((video) => video.channel.name === name && !video.live).length
  return (
    <div className="channel-card">
      <Link to={channelPath(name)}>
        <ChannelAvatar name={name} />
        <span>
          <b>{name}</b>
          <small>{subscribers && `${subscribers} · `}영상 {count}개</small>
          <small className="channel-line">{aboutOf(name)?.split('\n')[0]}</small>
        </span>
      </Link>
      <SubscribeButton channel={name} />
    </div>
  )
}
