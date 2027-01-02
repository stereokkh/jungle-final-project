import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useSupport } from '../a11y/support'
import Icon from './Icon'
import { slideBy } from './motion'

// 한 줄로 놓은 카테고리 버튼. 창보다 길면 유튜브처럼 끝을 흐리게 하고 넘기는 화살표를 둔다.
// 화살표는 마우스로만 쓴다. 키보드는 Tab으로 버튼을 옮기면 저절로 넘어가고, 휴대폰은 손가락으로 민다. 시각 지원은 줄을 바꿔 모두 보여 준다.
export default function ChipRow({ label, top = false, children }: { label: string; top?: boolean; children: ReactNode }) {
  const { support } = useSupport()
  const ref = useRef<HTMLDivElement>(null)
  const [hidden, setHidden] = useState({ left: false, right: false }) // 가려진 버튼이 있는 쪽
  function measure() {
    if (!ref.current) return // 넘기는 도중에 다른 화면으로 가면 줄이 사라진 뒤에도 스크롤 알림이 온다
    const { scrollLeft, clientWidth, scrollWidth } = ref.current
    const next = { left: scrollLeft > 1, right: scrollLeft + clientWidth < scrollWidth - 1 }
    setHidden((old) => (old.left === next.left && old.right === next.right ? old : next))
  }
  useEffect(() => {
    if (support.visual) return
    const watcher = new ResizeObserver(measure)
    watcher.observe(ref.current!)
    return () => watcher.disconnect()
  }, [support.visual])
  useEffect(() => { if (!support.visual) measure() }) // 버튼이 늘거나 줄었을 때

  if (support.visual) return <div className="chips" role="group" aria-label={label}>{children}</div>
  const arrow = (side: 'left' | 'right') => hidden[side] && (
    <button type="button" tabIndex={-1} aria-hidden="true" className={`icon-button chip-arrow ${side}`} onClick={() => slideBy(ref.current!, (side === 'left' ? -1 : 1) * Math.max(120, ref.current!.clientWidth - 112))}><Icon name={side} /></button>
  )
  return (
    <div className={`chip-row${top ? ' chips-top' : ''}${hidden.left ? ' more-left' : ''}${hidden.right ? ' more-right' : ''}`}>
      {arrow('left')}
      <div ref={ref} className="chips" role="group" aria-label={label} onScroll={measure}>{children}</div>
      {arrow('right')}
    </div>
  )
}
