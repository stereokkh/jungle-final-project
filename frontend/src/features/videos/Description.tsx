import { useMemo, useState, type ReactNode } from 'react'
import { secondsOf } from '../../data/chapters'
import { hasCaptions, hasDescription, type Video } from '../../data/types'

const FOLDED_LINES = 3
const FOLDED_LETTERS = 180

// 글 속의 시간(1:23)을 누르면 그 자리부터 재생한다
export function WithTimes({ text, last, onSeek }: { text: string; last: number; onSeek: (ms: number) => void }) {
  return text.split(/((?<![\d:])(?:\d{1,2}:)?\d{1,2}:[0-5]\d(?![\d:]))/).map((part, index) => (
    index % 2 === 1 && secondsOf(part) < last
      ? <button key={index} type="button" className="time-link" onClick={() => onSeek(secondsOf(part) * 1000)}>{part}<span className="sr-only">부터 재생</span></button>
      : part
  ))
}

// 글 속의 주소와 시간만 누를 수 있게 바꾼다. 설명은 남이 쓴 글이라 HTML로 넣지 않는다.
function withLinks(text: string, last = 0, onSeek?: (ms: number) => void) {
  return text.split(/(https?:\/\/[^\s<>"']*[^\s<>"'.,!?:;)\]}])/).map((part, index) =>
    index % 2 === 1 ? <OutLink key={index} to={part} /> : onSeek ? <WithTimes key={index} text={part} last={last} onSeek={onSeek} /> : part,
  )
}
const OutLink = ({ to, children = to }: { to: string; children?: string }) => (
  <a href={to} target="_blank" rel="noreferrer nofollow" className="text-link">{children}<span className="sr-only"> (새 창)</span></a>
)

const shorten = (text: string) => (text.length > FOLDED_LETTERS ? `${text.slice(0, FOLDED_LETTERS).trimEnd()}…` : text)

// 영상 설명. 올린 사람이 쓴 글, 출처, 해설과 자막을 붙였다는 안내를 보여 준다(I1 규칙 4).
// 긴 설명은 몇 줄만 보여 준다. 접힌 글은 그리지 않아서 보이지 않는 링크에 초점이 가지 않는다.
// 출처는 펼쳤을 때만 보인다. 접을 수 있는 설명은 출처가 있으면 짧아도 [더보기]를 둔다.
export default function Description({ video, foldable = false, heading, footer, onSeek }: {
  video: Video
  foldable?: boolean
  heading?: string // 조회수와 올린 때
  onSeek?: (ms: number) => void
  footer?: ReactNode // 펼쳤을 때 맨 아래에 놓는 것
}) {
  const added = [hasDescription(video) && '해설', hasCaptions(video) && '자막'].filter(Boolean).join('·')
  const [open, setOpen] = useState(false)
  const lines = useMemo(() => video.description.trim().split(/\r?\n/), [video.description])
  const long = foldable && (lines.length > FOLDED_LINES || lines.join('').length > FOLDED_LETTERS || Boolean(footer) || Boolean(video.credit) || Boolean(added))
  const text = useMemo(() => withLinks(long && !open ? shorten(lines.slice(0, FOLDED_LINES).join('\n')) : lines.join('\n'), video.duration_ms / 1000, onSeek), [lines, long, open, video.duration_ms, onSeek])
  return (
    <div
      className={foldable ? `description box${long && !open ? ' folded' : ''}` : 'description'}
      // 접혀 있을 때는 상자 아무 데나 눌러도 펼쳐진다. 키보드로는 [더보기]를 쓴다.
      onClick={long && !open ? (event) => { if (!(event.target as HTMLElement).closest('a, button')) setOpen(true) } : undefined}
    >
      {heading && <b>{heading}</b>}
      <p>{video.description.trim() ? text : '설명이 없습니다.'}</p>
      {(open || !long) && video.credit && (
        <p className="credit">
          <b>출처</b> {withLinks(video.credit)}
          {video.license_url && <> · <OutLink to={video.license_url}>이용 조건</OutLink></>}
          {added && ` · AI ${added} 추가`}
        </p>
      )}
      {(open || !long) && added && <p className="made-by"><b>{added}</b> {video.reviewed_at ? 'AI가 만들고 크리에이터가 검수했습니다.' : 'AI가 만들었습니다. 틀린 곳이 있을 수 있습니다.'}</p>}
      {(open || !long) && footer}
      {long && (
        <button type="button" className="text-button" aria-expanded={open} aria-label={open ? '설명 간략히 보기' : '설명 더보기'} onClick={() => setOpen(!open)}>
          {open ? '간략히' : '더보기'}
        </button>
      )}
    </div>
  )
}
