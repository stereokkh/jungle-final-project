import { useMemo, useState } from 'react'
import { hasCaptions, hasDescription, type Video } from '../../data/types'

const FOLDED_LINES = 3

// 글 속의 주소만 링크로 바꾼다. 설명은 남이 쓴 글이라 HTML로 넣지 않는다.
function withLinks(text: string) {
  return text.split(/(https?:\/\/[^\s<>"']*[^\s<>"'.,!?:;)\]}])/).map((part, index) =>
    index % 2 === 1 ? <OutLink key={index} to={part} /> : part,
  )
}
const OutLink = ({ to, children = to }: { to: string; children?: string }) => (
  <a href={to} target="_blank" rel="noreferrer nofollow" className="text-link">{children}<span className="sr-only"> (새 창)</span></a>
)

// 영상 설명. 올린 사람이 쓴 글, 출처, 해설과 자막을 붙였다는 안내를 보여 준다(I1 규칙 4).
// 긴 설명은 몇 줄만 보여 준다. 접힌 글은 그리지 않아서 보이지 않는 링크에 초점이 가지 않는다.
export default function Description({ video, foldable = false }: { video: Video; foldable?: boolean }) {
  const [open, setOpen] = useState(false)
  const lines = useMemo(() => video.description.trim().split(/\r?\n/), [video.description])
  const long = foldable && lines.length > FOLDED_LINES
  const text = useMemo(() => withLinks((long && !open ? lines.slice(0, FOLDED_LINES) : lines).join('\n')), [lines, long, open])
  const added = [hasDescription(video) && '해설', hasCaptions(video) && '자막'].filter(Boolean).join('·')
  return (
    <div className="description">
      <p>{video.description.trim() ? text : '설명이 없습니다.'}</p>
      {long && (
        <button type="button" className="text-button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? '설명 접기' : '설명 더 보기'}
        </button>
      )}
      {video.credit && (
        <p className="credit">
          <b>출처</b> {withLinks(video.credit)}
          {video.license_url && <> · <OutLink to={video.license_url}>이용 조건</OutLink></>}
          {added && ` · AI ${added} 추가`}
        </p>
      )}
    </div>
  )
}
