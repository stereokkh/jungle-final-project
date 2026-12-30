import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { usePage } from '../../a11y/usePage'
import { useVoiceCommands } from '../../app/AppContext'
import { USE_SAMPLE } from '../../data/api'
import { channelPath, pathOf, type Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import Avatar from '../../shared/Avatar'
import { NumberedList } from '../videos/cards'
import ListStatus from '../videos/ListStatus'
import PlaylistCards from './PlaylistCards'

const FEW = 6 // 한 칸에 보여 주는 수. 전체는 [모두 보기]에서 본다

// 시각 지원의 내 페이지: 네 칸. 칸 이름과 개수를 맨 앞의 버튼에서 먼저 읽고, 누르면 그 칸으로 간다.
export default function VisualLibrary({ unfinished, leftOf, history, later }: { unfinished: Video[]; leftOf: (video: Video) => string; history: Video[]; later: Video[] }) {
  const titleRef = usePage('내 페이지')
  const navigate = useNavigate()
  const { name: me, playlists } = useViewer()
  useVoiceCommands(unfinished.slice(0, 1).map((video) => ({ phrase: '이어서 재생', run: () => { navigate(pathOf(video)) } })))
  const videosOf = (videos: Video[]) => (videos.length > 0 ? <NumberedList videos={videos.slice(0, FEW)} /> : <p className="sub">담아 둔 영상이 없습니다.</p>)
  const parts: { name: string; count: number; path?: string; content: ReactNode }[] = [
    { name: '이어서 재생', count: unfinished.length, content: unfinished.length > 0 ? <NumberedList videos={unfinished} notes={unfinished.map(leftOf)} /> : <p className="sub">이어서 볼 영상이 없습니다.</p> },
    { name: '시청 기록', count: history.length, path: '/library/history', content: videosOf(history) },
    { name: '재생목록', count: playlists.length, content: playlists.length > 0 ? <ul role="list" className="grid"><PlaylistCards own /></ul> : <p className="sub">만든 재생목록이 없습니다.</p> },
    { name: '나중에 볼 영상', count: later.length, path: '/library/saved', content: videosOf(later) },
  ]
  return (
    <div className="me-page">
      <div className="me-head">
        <Avatar name="나" />
        <div>
          <h1 ref={titleRef} tabIndex={-1}><span className="sr-only">내 페이지, </span>{me}</h1>
          <Link to={channelPath('나')} className="button dark">채널 보기</Link>
        </div>
      </div>
      {!USE_SAMPLE && <p className="hint">구독, 재생목록, 나중에 볼 영상, 좋아요는 아직 이 브라우저에만 저장됩니다.</p>}
      <div className="chips" role="group" aria-label="바로 가기">
        {parts.map(({ name, count }, index) => <button key={name} type="button" className="chip" onClick={() => document.getElementById(`part-${index}`)!.focus()}>{name} {count}개</button>)}
      </div>
      <ListStatus />
      {parts.map(({ name, count, path, content }, index) => (
        <section key={name} className="shelf">
          <div className="shelf-head">
            <h2 id={`part-${index}`} tabIndex={-1}>{name} <small>{count}개</small></h2>
            {path && count > FEW && <Link to={path} className="button outline" aria-label={`${name} 모두 보기`}>모두 보기</Link>}
          </div>
          {content}
        </section>
      ))}
    </div>
  )
}
