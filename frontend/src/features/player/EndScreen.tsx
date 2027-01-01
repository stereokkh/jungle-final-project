import { viewsOf } from '../../data/format'
import type { Video } from '../../data/types'
import { Thumbnail } from '../videos/cards'
import VideoLink from '../videos/VideoLink'

// 자동재생을 꺼 둔 채 영상이 끝나면 유튜브처럼 다음에 볼 만한 영상을 플레이어 안에 보여 준다. 빈 곳을 누르면 다시 재생한다.
export default function EndScreen({ videos }: { videos: Video[] }) {
  return (
    <div className="end-screen">
      <ul role="list" aria-label="다음에 볼 영상">
        {videos.map((video) => (
          <li key={video.video_id}>
            <VideoLink video={video}>
              <Thumbnail video={video} />
              <b>{video.title}</b>
              <small>{video.channel.name}</small>
              <small>{viewsOf(video)}</small>
            </VideoLink>
          </li>
        ))}
      </ul>
    </div>
  )
}
