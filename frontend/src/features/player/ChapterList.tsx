import type { CSSProperties, Ref } from 'react'
import { chapterAt, type Chapter } from '../../data/chapters'
import { clock, hueOf } from '../../data/format'
import type { Video } from '../../data/types'
import Icon from '../../shared/Icon'
import { Picture } from '../videos/cards'

// 챕터: 지금 보는 곳을 강조하고, 누르면 그 자리부터 재생한다
export default function ChapterList({ video, chapters, time, onSeek, onClose, ref }: {
  video: Video
  chapters: Chapter[]
  time: number
  onSeek: (ms: number) => void
  onClose: () => void
  ref?: Ref<HTMLElement>
}) {
  const now = chapterAt(chapters, time)
  return (
    <section ref={ref} tabIndex={-1} className="queue chapters" aria-label="챕터">
      <div className="queue-head"><h2>챕터</h2><button type="button" className="icon-button" aria-label="챕터 닫기" onClick={onClose}><Icon name="close" /></button></div>
      <ol role="list">
        {chapters.map((chapter) => (
          <li key={chapter.at} className={chapter === now ? 'now' : undefined}>
            <button type="button" aria-current={chapter === now || undefined} onClick={() => onSeek(chapter.at * 1000)}>
              <span className="thumbnail" style={{ '--hue': hueOf(video.title) } as CSSProperties}><Picture video={video} /></span>
              <span className="queue-text"><b>{chapter.title}</b><small>{clock(chapter.at)}</small></span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
