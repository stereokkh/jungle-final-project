import { useParams } from 'react-router'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import { TOPICS } from '../data/topics'
import { useVideos } from '../data/videos'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ShowMore from '../features/videos/ShowMore'
import TopicHead from '../features/videos/TopicHead'
import ListenButton from '../features/voice/ListenButton'

// 메뉴의 [더보기]에서 고른 주제의 영상. 방송 중인 라이브도 함께 나온다.
export default function TopicPage() {
  const name = useParams().name!
  const titleRef = usePage(name)
  const { support } = useSupport()
  const { videos: all, status } = useVideos()
  const videos = all.filter((video) => video.category === name)
  const plays = usePlayCommands(videos)
  useVoiceCommands(support.visual ? plays : [])
  return (
    <>
      <TopicHead icon={TOPICS.find((topic) => topic.name === name)?.icon ?? 'playlist'} name={name} titleRef={titleRef} />
      {support.visual && videos.length > 0 && <ListenButton label={`${name} 영상 ${Math.min(FIVE, videos.length)}개 듣기`} text={() => listOf(`${name} 영상`, videos.slice(0, FIVE))} />}
      <h2 className="sr-only">영상 목록</h2>
      <ListStatus />
      {status === 'ready' && videos.length === 0 && <p>아직 영상이 없습니다.</p>}
      <ShowMore key={name} videos={videos}>{(shown) => (support.visual ? <NumberedList videos={shown} more /> : <VideoGrid videos={shown} />)}</ShowMore>
    </>
  )
}
