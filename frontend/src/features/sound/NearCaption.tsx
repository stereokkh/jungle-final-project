import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { useSupport } from '../../a11y/support'
import { nearSpot, type Rect } from './nearSpot'
import { pictureOf } from './picture'
import type { Near } from './types'

const WIDTHS = [0.5, 0.34, 0.28, 0.22, 0.18] // 넓은 것부터 줄을 접어 보며 자리를 찾는다
const TALL = 0.4 // 화면 높이의 이만큼보다 긴 기둥이 되면 읽기 어려워 쓰지 않는다. 휴대폰에서 긴 대사가 그렇다
const WORTH = 0.05 // 더 좁게 접는 것은 이만큼 더 가까워질 때만 한다

// 말하는 사람 옆에 뜨는 대사 한 줄. 자리는 줄이 나올 때 한 번 정하고, 읽는 동안 움직이지 않게 화면 크기가 바뀔 때만 다시 정한다.
// 놓을 자리가 없으면 onFull을 부른다. 그 줄은 늘 있던 아래에 나온다.
// follows는 앞줄과 같은 사람이 이어 하는 말인지다
export default function NearCaption({ near, follows, onFull, element, children }: { near: Near; follows: boolean; onFull: () => void; element: HTMLVideoElement; children: ReactNode }) {
  const { captionBack, captionSize, captionFont } = useSupport().support
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const box = ref.current!
    const player = box.closest<HTMLElement>('.player')!
    function seat() {
      if (!player.offsetWidth || !player.offsetHeight) return // 플레이어가 숨어 있다. 다시 보이면 크기가 바뀌어 그때 자리를 잡는다
      const from = player.getBoundingClientRect()
      const picture = pictureOf(element, player)
      const floor = player.querySelector<HTMLElement>('.player-bar')?.offsetTop ?? picture.bottom
      // 음악 막대, 해설, 먼저 자리 잡은 줄과 겹치지 않게 한다
      const rectOf = (other: Element): Rect => {
        const { left, top, right, bottom } = other.getBoundingClientRect()
        return { left: left - from.left, top: top - from.top, right: right - from.left, bottom: bottom - from.top }
      }
      const lines = [...player.querySelectorAll('.near-caption')]
      const earlier = lines.slice(0, lines.indexOf(box)).map(rectOf)
      const taken = [...[...player.querySelectorAll('.music, .player-card, .caption-reset, .player-down, .options, .caption-box > span')].map(rectOf).filter((r) => r.right > r.left && r.bottom > r.top), ...earlier]
      let best: { left: number; top: number; cost: number; width: number } | null = null
      for (const width of WIDTHS) {
        box.style.maxWidth = `${width * picture.width}px`
        if (box.scrollWidth > box.clientWidth || box.offsetHeight > TALL * picture.height) continue // 낱말 하나가 이 폭보다 길거나 기둥이 된다
        const spot = nearSpot(near, box.offsetWidth, box.offsetHeight, picture, floor, taken, follows ? earlier.at(-1) : undefined)
        if (spot && (!best || spot.cost < best.cost - WORTH)) best = { ...spot, width }
      }
      if (!best) return onFull()
      box.style.maxWidth = `${best.width * picture.width}px`
      box.style.left = `${best.left}px`
      box.style.top = `${best.top}px`
    }
    seat()
    const watcher = new ResizeObserver(seat)
    watcher.observe(player)
    return () => watcher.disconnect()
  }, [near, follows, element, captionSize, captionFont])
  return <div ref={ref} className={captionBack === 0 ? 'near-caption bare' : 'near-caption'}>{children}</div>
}
