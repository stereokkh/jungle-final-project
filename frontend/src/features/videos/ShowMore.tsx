import { useRef, useState, type ReactNode } from 'react'
import { announce } from '../../a11y/announce'
import type { Video } from '../../data/types'

const STEP = 24

// 영상이 많을 때 조금씩 보여 준다. 저절로 이어지게 하면 키보드로 목록 아래에 갈 수 없어서 버튼을 둔다.
export default function ShowMore({ videos, children }: { videos: Video[]; children: (shown: Video[]) => ReactNode }) {
  const [count, setCount] = useState(STEP)
  const ref = useRef<HTMLDivElement>(null)
  const left = videos.length - count

  function more() {
    setCount(count + STEP)
    announce(`영상 ${Math.min(STEP, left)}개를 더 보여 줍니다.`)
    // 새로 나온 첫 번째 영상으로 초점을 옮긴다
    requestAnimationFrame(() => ref.current?.querySelectorAll('li')[count]?.querySelector('a')?.focus())
  }
  return (
    <div ref={ref}>
      {children(videos.slice(0, count))}
      {left > 0 && <button type="button" className="button outline show-more" onClick={more}>영상 더 보기 ({left.toLocaleString('ko-KR')}개 남음)</button>}
    </div>
  )
}
