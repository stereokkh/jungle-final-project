import { useEffect, useLayoutEffect, useRef, type KeyboardEvent, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { announce } from '../../a11y/announce'

export type Spot = { x: number; y: number } // 자막 가운데의 자리. 플레이어 전체를 1로 본다

const STEP = 20 // 화살표를 한 번 누를 때 옮기는 거리(px)
const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }

// 가운데 자리를 플레이어 안으로 들인다. 아래로는 버튼을 덮지 않는 데까지만 간다
const keep = (at: number, size: number, end: number) => Math.max(size / 2, Math.min(end - size / 2, at))
const floorOf = (player: Element) => player.querySelector<HTMLElement>('.player-bar')!.offsetTop

// 옮긴 자막을 원래 자리로 되돌리는 버튼. 재생바에 두면 전체 화면 버튼이 밖으로 밀려나서 영상 위쪽에 둔다
export function ResetSpot({ onReset }: { onReset: () => void }) {
  function reset(event: MouseEvent) {
    // 누른 버튼이 사라지므로 초점을 자막으로 옮긴다
    event.currentTarget.closest('.player')!.querySelector<HTMLElement>('.caption-box')!.focus()
    onReset()
    announce('자막을 원래 자리로 옮겼습니다.')
  }
  return <button type="button" className="player-text caption-reset" onClick={reset}>자막 자리 되돌리기</button>
}

// 끌거나 화살표로 옮길 수 있는 자막. spot이 null이면 원래 자리다.
// 줄이 없는 동안에도 남겨 두어 키보드로 고른 것이 풀리지 않는다.
export default function CaptionBox({ spot, onMove, children }: { spot: Spot | null; onMove: (spot: Spot) => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const grab = useRef<[number, number] | null>(null) // 자막 가운데에서 잡은 곳까지의 거리

  // 줄이 길어지거나 화면 크기가 바뀌어도 플레이어 밖으로 나가지 않게 한다
  function seat() {
    const box = ref.current
    if (!box) return // 자막을 끈 순간에 화면 크기가 바뀌면 이미 사라진 뒤다
    const player = box.closest('.player')!
    if (!spot) {
      box.style.left = box.style.top = ''
      return
    }
    box.style.left = `${keep(spot.x * player.clientWidth, box.offsetWidth, player.clientWidth)}px`
    box.style.top = `${keep(spot.y * player.clientHeight, box.offsetHeight, floorOf(player))}px`
  }
  useLayoutEffect(seat)
  const seatRef = useRef(seat)
  useLayoutEffect(() => { seatRef.current = seat })
  useEffect(() => {
    const watcher = new ResizeObserver(() => seatRef.current())
    watcher.observe(ref.current!.closest('.player')!)
    watcher.observe(ref.current!) // 긴 자막은 글자를 줄이므로(useFitCaptions) 줄어든 크기로 자리를 다시 잡는다
    return () => watcher.disconnect()
  }, [])

  // 지금 보이는 가운데 자리(px)
  function center() {
    const box = ref.current!.getBoundingClientRect()
    const player = ref.current!.closest('.player')!.getBoundingClientRect()
    return { x: box.left - player.left + box.width / 2, y: box.top - player.top + box.height / 2, box, player }
  }
  function moveTo(x: number, y: number) {
    const { box, player } = center()
    const floor = floorOf(ref.current!.closest('.player')!)
    onMove({ x: keep(x, box.width, player.width) / player.width, y: keep(y, box.height, floor) / player.height })
  }

  function down(event: PointerEvent) {
    if (event.button) return
    const { x, y } = center()
    grab.current = [x - event.clientX, y - event.clientY]
    ref.current!.setPointerCapture(event.pointerId)
  }
  function drag(event: PointerEvent) {
    if (grab.current) moveTo(event.clientX + grab.current[0], event.clientY + grab.current[1])
  }
  const drop = () => { grab.current = null }
  function key(event: KeyboardEvent) {
    const way = ARROWS[event.key]
    if (!way || event.ctrlKey || event.altKey || event.metaKey) return
    event.preventDefault()
    event.stopPropagation() // 플레이어의 화살표 단축키(이동, 음량)가 함께 눌리지 않게 한다
    const { x, y } = center()
    moveTo(x + way[0] * STEP, y + way[1] * STEP)
  }

  return (
    <div
      ref={ref}
      className={spot ? 'caption-box moved' : 'caption-box'}
      role="group"
      aria-label="자막"
      tabIndex={0}
      onPointerDown={down}
      onPointerMove={drag}
      onPointerUp={drop}
      onPointerCancel={drop}
      onKeyDown={key}
    >
      {children}
    </div>
  )
}
