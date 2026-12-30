import { useVideos } from '../../data/videos'
import Avatar from '../../shared/Avatar'

// 이름만 아는 채널의 그림을 그 채널의 영상에서 찾는다. 댓글과 채팅을 쓴 사람은 채널과 이름이 같을 수 있어서 Avatar를 쓴다.
export default function ChannelAvatar({ name }: { name: string }) {
  const { videos } = useVideos()
  return <Avatar name={name} picture={videos.find((video) => video.channel.name === name)?.channel.picture_url} />
}
