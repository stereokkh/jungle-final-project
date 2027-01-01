import { useRef } from 'react'
import { announce } from '../../a11y/announce'
import { useVideos } from '../../data/videos'
import { useViewer } from '../../data/ViewerProvider'
import ChannelAvatar from '../videos/ChannelAvatar'

type Row = { id: string; name: string; channel?: string }

// 설정의 추천 관리. [채널 추천 안 함]과 [관심 없음]으로 뺀 것을 모아 두고 하나씩 되돌린다.
export default function HiddenList() {
  const { blocked, hidden, toggle } = useViewer()
  const { videos } = useVideos()
  const rows = (ids: string[]) => ids.toReversed().flatMap((id) => videos.filter((video) => video.video_id === id).map((video) => ({ id, name: video.title, channel: video.channel.name })))
  return (
    <>
      <Part title="추천하지 않는 채널" empty="추천하지 않는 채널이 없습니다. 영상의 더보기 메뉴에서 [채널 추천 안 함]을 누르면 여기에 모입니다." rows={blocked.toReversed().map((name) => ({ id: name, name }))} onUndo={(id) => toggle('blocked', id)} />
      <Part title="관심 없는 영상" empty="관심 없는 영상이 없습니다. 영상의 더보기 메뉴에서 [관심 없음]을 누르면 여기에 모입니다." rows={rows(hidden)} onUndo={(id) => toggle('hidden', id)} />
    </>
  )
}

function Part({ title, empty, rows, onUndo }: { title: string; empty: string; rows: Row[]; onUndo: (id: string) => void }) {
  const ref = useRef<HTMLElement>(null)
  function undo({ id, name }: Row, index: number) {
    onUndo(id)
    announce(`${name}, 다시 추천합니다.`)
    // 누른 줄이 사라지므로 다음 줄, 없으면 앞줄, 그것도 없으면 제목으로 초점을 옮긴다
    setTimeout(() => {
      const buttons = ref.current?.querySelectorAll('button')
      ;(buttons?.[Math.min(index, buttons.length - 1)] ?? ref.current?.querySelector('h2'))?.focus()
    }, 50)
  }
  return (
    <section ref={ref} className="settings listed">
      <div className="settings-head"><h2 tabIndex={-1}>{title}</h2></div>
      {rows.length === 0 ? <p className="hidden-list sub">{empty}</p> : (
        <ul role="list" className="hidden-list">
          {rows.map((row, index) => (
            <li key={row.id}>
              {row.channel === undefined && <ChannelAvatar name={row.name} />}
              <span>{row.name}{row.channel && <small>{row.channel}</small>}</span>
              <button type="button" className="button" aria-label={`${row.name} 다시 추천받기`} onClick={() => undo(row, index)}>다시 추천받기</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
