import { useNavigate } from 'react-router'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { CONTINUE, PLAYLIST } from '../data/sample'
import { pathOf, type Video } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { NumberedList, VideoCard, VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import Icon, { type IconName } from '../shared/Icon'

export default function LibraryPage() {
  const { signedIn } = useViewer()
  if (!signedIn) return <LoginNeeded name="보관함" icon="library" title="보던 영상을 이어서 보세요" text="로그인하면 시청 기록, 재생목록, 나중에 볼 영상이 여기에 모입니다." />
  return <Library />
}

function Library() {
  const titleRef = usePage('보관함')
  const navigate = useNavigate()
  const { support } = useSupport()
  const { saved, watched } = useViewer()
  const { videos: all } = useVideos()
  useVoiceCommands(CONTINUE.slice(0, 1).map(({ video }) => ({ phrase: '1번 이어서 재생', run: () => navigate(pathOf(video)) })))

  const lists: { name: string; icon: IconName; videos: Video[] }[] = [
    { name: '시청 기록', icon: 'history', videos: watched },
    { name: '재생목록', icon: 'playlist', videos: PLAYLIST },
    { name: '나중에 볼 영상', icon: 'saved', videos: all.filter((video) => saved.includes(video.video_id)) },
  ]

  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>보관함</h1>
      <ListStatus />
      <h2>이어서 재생</h2>
      {CONTINUE.length === 0 && <p>이어서 볼 영상이 없습니다.</p>}
      {support.visual ? (
        <>
          <NumberedList videos={CONTINUE.map((item) => item.video)} notes={CONTINUE.map((item) => item.left)} />
          {lists.map(({ name, icon, videos }) => (
            <details key={name} name="library" className="list-box">
              <summary><Icon name={icon} />{name} <span>{videos.length}개</span></summary>
              {videos.length > 0 ? <NumberedList videos={videos} /> : <p>담아 둔 영상이 없습니다.</p>}
            </details>
          ))}
        </>
      ) : (
        <>
          <ul role="list" className="grid">
            {CONTINUE.map(({ video, left }) => <li key={video.video_id}><VideoCard video={video} note={left} /></li>)}
          </ul>
          {lists.map(({ name, videos }) => (
            <section key={name}>
              <h2>{name}</h2>
              {videos.length > 0 ? <VideoGrid videos={videos} /> : <p>담아 둔 영상이 없습니다.</p>}
            </section>
          ))}
        </>
      )}
    </>
  )
}
