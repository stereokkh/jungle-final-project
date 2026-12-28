import { Link } from 'react-router'
import type { Video } from '../../data/types'
import { pathOf } from '../../data/types'
import Icon from '../../shared/Icon'
import { Thumbnail } from '../videos/cards'
import { aroundInQueue, queue, removeFromQueue, shuffled, type Queue } from './mini'

// 시청 화면 옆에 보이는 재생목록. 끝나면 순서대로 이어서 재생한다.
export default function QueuePanel({ list, current }: { list: Queue; current: Video }) {
  const { at, next } = aroundInQueue(list, current)
  function shuffle() {
    const rest = list.videos.filter((video) => video.video_id !== current.video_id)
    queue.set({ ...list, videos: at < 0 ? shuffled(rest) : [current, ...shuffled(rest)] })
  }
  return (
    <section className="queue" aria-label={list.name}>
      <div className="queue-head">
        <div>
          <h2>{list.name}</h2>
          <p className="sub">{at >= 0 && `${at + 1} / `}{list.videos.length}{next && <> · 다음: {next.title}</>}</p>
        </div>
        <button type="button" className="icon-button" aria-label="목록 닫기" onClick={() => { queue.set(null); document.querySelector('h1')?.focus() }}><Icon name="close" /></button>
      </div>
      <div className="queue-tools">
        <button type="button" className="icon-button" aria-pressed={list.loop} aria-label="반복 재생" title="반복 재생" onClick={() => queue.set({ ...list, loop: !list.loop })}><Icon name="loop" /></button>
        <button type="button" className="icon-button" aria-label="순서 섞기" title="순서 섞기" onClick={shuffle}><Icon name="shuffle" /></button>
      </div>
      <ol role="list">
        {list.videos.map((video, index) => (
          <li key={video.video_id} className={index === at ? 'now' : undefined}>
            <Link to={pathOf(video)} aria-current={index === at || undefined}>
              <span className="queue-number" aria-hidden="true">{index === at ? '▶' : index + 1}</span>
              <Thumbnail video={video} />
              <span className="queue-text"><b>{video.title}</b><small>{video.channel.name}</small></span>
            </Link>
            <button
              type="button"
              className="icon-button"
              aria-label={`${video.title} 목록에서 빼기`}
              title="목록에서 빼기"
              onClick={(event) => {
                const row = event.currentTarget.closest('li')!
                const near = (row.nextElementSibling ?? row.previousElementSibling)?.querySelector('a')
                removeFromQueue(video.video_id)
                ;(near ?? document.querySelector('h1'))?.focus()
              }}
            >
              <Icon name="trash" />
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
