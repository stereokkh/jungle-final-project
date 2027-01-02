import type { CSSProperties } from 'react'
import { Link, useNavigate } from 'react-router'
import { useSupport } from '../../a11y/support'
import { hueOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import { useVideos } from '../../data/videos'
import { useViewer } from '../../data/ViewerProvider'
import Icon from '../../shared/Icon'
import { queue } from '../player/mini'
import { Picture } from '../videos/cards'

// 재생목록 카드. 그림이나 제목을 누르면 첫 영상부터 재생하고, [전체 재생목록 보기]는 목록 화면으로 간다.
// 시각 지원은 카드가 링크 하나이고, 누르면 번호 붙은 목록으로 간다. own은 내가 만든 목록만 놓는다.
export default function PlaylistCards({ own = false }: { own?: boolean }) {
  const { support } = useSupport()
  const { playlists, saved } = useViewer()
  const { videos: all } = useVideos()
  const navigate = useNavigate()
  const find = (ids: string[]) => ids.flatMap((id) => all.find((video) => video.video_id === id) ?? [])
  const lists = [
    ...playlists.map(({ id, name, privacy, videos }) => ({ path: `/library/playlist/${id}`, name, privacy, videos: find(videos) })),
    ...(own ? [] : [{ path: '/library/saved', name: '나중에 볼 영상', privacy: '비공개', videos: find(saved) }]),
  ]
  function play(name: string, videos: Video[]) {
    queue.set({ name, videos, loop: false })
    navigate(pathOf(videos[0]))
  }
  return lists.map(({ path, name, privacy, videos }) => {
    const face = (
      <span className="thumbnail stacked" aria-hidden={support.visual || undefined} style={{ '--hue': hueOf(name) } as CSSProperties}>
        {videos[0] && <Picture video={videos[0]} />}
        <span className="length"><Icon name="playlist" />영상 {videos.length}개</span>
      </span>
    )
    if (support.visual) return <li key={path}><div className="card playlist-card">{face}<b className="card-title"><Link to={path} aria-label={`${name}, 영상 ${videos.length}개, ${privacy} 재생목록`}>{name}</Link></b><span aria-hidden="true">{privacy} 재생목록</span></div></li>
    return (
      <li key={path}>
        <div className="card playlist-card">
          {videos.length > 0
            ? <button type="button" onClick={() => play(name, videos)}>{face}<h3>{name}</h3><span className="sr-only">, 영상 {videos.length}개, 모두 재생</span></button>
            : <Link to={path}>{face}<h3>{name}</h3></Link>}
          <span>{privacy} · 재생목록</span>
          <Link to={path} aria-label={`${name} 전체 재생목록 보기`}>전체 재생목록 보기</Link>
        </div>
      </li>
    )
  })
}
