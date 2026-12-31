import { useEffect, useRef, useState, type ReactNode } from 'react'
import { announce } from '../../a11y/announce'
import { useSupport } from '../../a11y/support'
import type { Video } from '../../data/types'

const STEP = 24 // 한 줄에 1, 2, 3, 4개 가운데 어느 것이 놓여도 마지막 줄이 꽉 찬다

// 영상이 많을 때 조금씩 보여 준다. 기본 화면은 아래로 내리면 저절로 이어진다.
// 시각 지원에서는 목록이 어디서 끝나는지 알 수 있고 그 아래로 갈 수 있게 버튼을 둔다.
export default function ShowMore({ videos, step = STEP, first = step, className, children }: { videos: Video[]; step?: number; first?: number; className?: string; children: (shown: Video[]) => ReactNode }) {
  const { support } = useSupport()
  const [count, setCount] = useState(first) // first는 처음에 보여 줄 수. 뒤로 왔을 때 보던 만큼 다시 보여 준다
  const ref = useRef<HTMLDivElement>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const left = videos.length - count
  const auto = !support.visual

  useEffect(() => {
    if (!auto || left <= 0) return
    // 끝에 닿기 전에 미리 이어 붙여 기다리지 않게 한다. 한 번 보인 뒤에도 자리가 남으면 이어서 더 붙인다.
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) setCount((old) => old + step)
    }, { rootMargin: '800px 0px' })
    observer.observe(endRef.current!)
    return () => observer.disconnect()
  }, [auto, left, step])

  function more() {
    setCount(count + step)
    announce(`영상 ${Math.min(step, left)}개를 더 보여 줍니다.`)
    // 새로 나온 첫 번째 영상으로 초점을 옮긴다
    requestAnimationFrame(() => ref.current?.querySelectorAll('li')[count]?.querySelector('a')?.focus())
  }
  return (
    <div ref={ref} className={className}>
      {children(videos.slice(0, count))}
      {left > 0 && (auto
        ? <div ref={endRef} className="load-more" />
        : <button type="button" className="button outline show-more" onClick={more}>영상 더 보기 ({left.toLocaleString('ko-KR')}개 남음)</button>)}
    </div>
  )
}
