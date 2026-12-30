import { Link } from 'react-router'
import { USE_SAMPLE } from '../../data/api'
import { aboutOf } from '../../data/sample'
import { channelPath } from '../../data/types'
import { useVideos } from '../../data/videos'
import Avatar from '../../shared/Avatar'
import SubscribeButton from './SubscribeButton'

// 검색 결과와 [모든 구독 채널]의 채널 한 줄
export default function ChannelCard({ name }: { name: string }) {
  const { videos } = useVideos()
  const count = videos.filter((video) => video.channel.name === name && !video.live).length
  return (
    <div className="channel-card">
      <Link to={channelPath(name)}>
        <Avatar name={name} />
        <span>
          <b>{name}</b>
          <small>{USE_SAMPLE && '구독자 2.43만명 · '}영상 {count}개</small>
          <small className="channel-line">{aboutOf(name)?.split('\n')[0]}</small>
        </span>
      </Link>
      <SubscribeButton channel={name} />
    </div>
  )
}
