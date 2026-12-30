import { Link, useNavigate, useParams } from 'react-router'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { USE_SAMPLE } from '../data/api'
import { spokenTime } from '../data/format'
import { PLAYLIST } from '../data/sample'
import { channelPath, type Video } from '../data/types'
import { useVideos } from '../data/videos'
import type { Playlist } from '../data/mine'
import { useViewer } from '../data/ViewerProvider'
import HistoryPage from '../features/library/HistoryPage'
import PlaylistCards from '../features/library/PlaylistCards'
import PlaylistView from '../features/library/PlaylistView'
import VisualLibrary from '../features/library/VisualLibrary'
import { startOf } from '../features/player/useKeepPosition'
import { NumberedList, VideoCard } from '../features/videos/cards'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ListStatus from '../features/videos/ListStatus'
import Shelf, { SHELF } from '../features/videos/Shelf'
import ShowMore from '../features/videos/ShowMore'
import ListenButton from '../features/voice/ListenButton'
import Avatar from '../shared/Avatar'
import type { IconName } from '../shared/Icon'
import NotFoundPage from './NotFoundPage'

export default function LibraryPage() {
  const { signedIn } = useViewer()
  const { support } = useSupport()
  if (!signedIn) return <LoginNeeded name="내 페이지" icon="library" title="보던 영상을 이어서 보세요" text="로그인하면 시청 기록, 재생목록, 나중에 볼 영상이 여기에 모입니다." />
  return support.visual ? <Visual /> : <Library />
}

function useLists(): { name: string; icon: IconName; path: string; videos: Video[] }[] {
  const { saved, watched } = useViewer()
  const { videos: all } = useVideos()
  return [
    { name: '시청 기록', icon: 'history', path: '/library/history', videos: watched },
    { name: '재생목록', icon: 'playlist', path: '/library/playlist', videos: PLAYLIST },
    { name: '나중에 볼 영상', icon: 'saved', path: '/library/saved', videos: all.filter((video) => saved.includes(video.video_id)) },
  ]
}

function Visual() {
  const { positions } = useViewer()
  const [history, , later] = useLists().map(({ videos }) => videos)
  return <VisualLibrary history={history} later={later} unfinished={history.filter((video) => startOf(video, positions[video.video_id]) > 0)} leftOf={(video) => leftOf(video, positions[video.video_id])} />
}

function Library() {
  const titleRef = usePage('내 페이지')
  const { name, positions, playlists } = useViewer()
  const lists = useLists()
  const history = lists[0].videos
  const later = lists[2].videos
  const unfinished = history.filter((video) => startOf(video, positions[video.video_id]) > 0)

  return (
    <div className="me-page">
      <div className="me-head">
        <Avatar name="나" />
        <div>
          <h1 ref={titleRef} tabIndex={-1}><span className="sr-only">내 페이지, </span>{name}</h1>
          <Link to={channelPath('나')} className="button dark">채널 보기</Link>
        </div>
      </div>
      {!USE_SAMPLE && <p className="hint">구독, 재생목록, 나중에 볼 영상, 좋아요는 아직 이 브라우저에만 저장됩니다.</p>}
      <ListStatus />
      <Shelf name="시청 기록" path="/library/history" count={history.length}>
        {history.slice(0, SHELF).map((video) => <li key={video.video_id}><VideoCard video={video} /></li>)}
      </Shelf>
      {unfinished.length > 0 && (
        <Shelf name="이어서 재생" count={unfinished.length}>
          {unfinished.slice(0, SHELF).map((video) => <li key={video.video_id}><VideoCard video={video} note={leftOf(video, positions[video.video_id])} /></li>)}
        </Shelf>
      )}
      <Shelf name="재생목록" path="/library/playlist" count={playlists.length + 1}>
        <PlaylistCards />
      </Shelf>
      <Shelf name="나중에 볼 영상" path="/library/saved" count={later.length}>
        {later.slice(0, SHELF).map((video) => <li key={video.video_id}><VideoCard video={video} /></li>)}
      </Shelf>
    </div>
  )
}

const leftOf = (video: Video, ms: number) => `${spokenTime(Math.floor(ms / 1000))}부터 · ${Math.max(1, Math.round((video.duration_ms - ms) / 60_000))}분 남음`

// 내 페이지의 한 칸을 모두 보는 화면
export function LibraryListPage() {
  const { signedIn } = useViewer()
  const { support } = useSupport()
  const { list = '' } = useParams()
  const lists = useLists()
  const found = lists.find(({ path }) => path === `/library/${list}`)
  if (!found) return <NotFoundPage />
  if (!signedIn) return <LoginNeeded name={found.name} icon={found.icon} title="보던 영상을 이어서 보세요" text="로그인하면 시청 기록, 재생목록, 나중에 볼 영상이 여기에 모입니다." />
  if (list === 'playlist') return <Playlists />
  if (support.visual) return <OneList key={list} name={found.name} videos={found.videos} />
  return list === 'history' ? <HistoryPage videos={found.videos} /> : <SavedPage videos={found.videos} />
}

// 시각 지원에서 시청 기록, 나중에 볼 영상, 재생목록 하나를 보는 화면
function OneList({ name, videos }: { name: string; videos: Video[] }) {
  const titleRef = usePage(name)
  const plays = usePlayCommands(videos)
  useVoiceCommands(plays)
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>{name} <small className="title-note">영상 {videos.length}개</small></h1>
      {videos.length > 0 && <ListenButton label={`${Math.min(FIVE, videos.length)}개 듣기`} text={() => listOf(`${name} 영상`, videos.slice(0, FIVE))} />}
      <h2 className="sr-only">영상 목록</h2>
      <ListStatus />
      {videos.length === 0 && <p>담아 둔 영상이 없습니다.</p>}
      <ShowMore videos={videos} step={12}>{(shown) => <NumberedList videos={shown} more />}</ShowMore>
    </>
  )
}

function Playlists() {
  const titleRef = usePage('재생목록')
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="list-title">재생목록</h1>
      <h2 className="sr-only">내 재생목록</h2>
      <ul role="list" className="grid"><PlaylistCards /></ul>
    </>
  )
}

function SavedPage({ videos }: { videos: Video[] }) {
  const { toggle } = useViewer()
  return <PlaylistView name="나중에 볼 영상" note="비공개" videos={videos} onRemove={(video) => toggle('saved', video.video_id)} />
}

export function PlaylistPage() {
  const { id } = useParams()
  const { signedIn, playlists, changePlaylists } = useViewer()
  const { videos: all } = useVideos()
  const navigate = useNavigate()
  const { support } = useSupport()
  const list = playlists.find((item) => item.id === id)
  if (!signedIn) return <LoginNeeded name="재생목록" icon="playlist" title="좋아하는 영상을 모아 보세요" text="로그인하면 재생목록을 만들 수 있습니다." />
  if (!list) return <NotFoundPage title="재생목록을 찾을 수 없습니다" />
  const videos = list.videos.flatMap((video) => all.find((item) => item.video_id === video) ?? [])
  if (support.visual) return <OneList key={id} name={list.name} videos={videos} />
  const change = (changes: Partial<Playlist>) => changePlaylists((old) => old.map((item) => (item.id === id ? { ...item, ...changes } : item)))
  return (
    <PlaylistView
      key={id}
      name={list.name}
      note={list.privacy}
      videos={videos}
      onRemove={(video) => change({ videos: list.videos.filter((item) => item !== video.video_id) })}
      onRename={(name) => change({ name })}
      onDelete={() => { navigate('/library/playlist'); changePlaylists((old) => old.filter((item) => item.id !== id)) }}
    />
  )
}
