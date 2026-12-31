import { useLayoutEffect, useMemo, useRef } from 'react'
import { useSupport } from '../../a11y/support'
import { followPlayer } from '../player/followPlayer'
import type { Player } from '../player/types'
import { useCues } from '../player/useCues'
import { barsAt } from './motion'
import { pictureOf } from './picture'
import type { Cue } from './types'

const STILL = [0.4, 0.7, 1, 0.7, 0.4] // 움직임을 줄였을 때의 멈춘 모양
const GAP = 10 // 그림의 모서리와 떨어진 거리(px)
const CARD = 60 // 위쪽 구석에 해설 카드나 단추가 있을 때 비켜 내려가는 거리(px)
const BUTTONS = '.player-down, .caption-reset, .player-pill:not(.play)' // 좁은 화면에서는 이 단추들이 구석으로 온다
const LOW = 215 // 화면이 이보다 낮으면(px) 아래 구석에서 가운데 단추와 겹쳐서 위에 둔다
const CLOSE = 4 // 그 단추와 떨어진 거리(px)

// 막대로 보여 주는 음악의 줄인지. 그런 줄은 자막 자리에 다시 내지 않는다
export const inBars = (cue: Cue, cues: Cue[]) =>
  cue.cueType === 'bgm' && cues.some((other) => other.music && other.startMs <= cue.startMs && cue.startMs < other.music.endMs)

// 음악이 흐르는 동안 영상의 구석에 떠 있는 막대. 높이는 그때의 실제 소리다. 음악의 이름은 시작할 때만 나온다.
export default function MusicBars({ cues, player, element, busy }: {
  cues: Cue[]
  player: Player
  element: HTMLVideoElement
  busy: { left: boolean; right: boolean } // 위쪽 구석에 다른 것이 있는지
}) {
  const songs = useMemo(() => cues.flatMap((cue) => (cue.music ? [{ cue, startMs: cue.startMs, endMs: cue.music.endMs }] : [])), [cues])
  const cue = useCues(player, songs)[0]?.cue
  const { lessMotion, support } = useSupport()
  const still = lessMotion || support.captionLook.amp === 0
  const ref = useRef<HTMLDivElement>(null)
  const { left, right } = busy
  useLayoutEffect(() => {
    if (!cue) return
    const node = ref.current!
    const frame = node.closest('.player')!
    const { corner } = cue.music!
    const start = corner[0] === 'l'
    const bars = [...node.querySelectorAll<HTMLElement>('.music-bars i')]
    function paint(now: number) {
      node.querySelector<HTMLElement>('.music-name')!.hidden = now >= cue!.endMs // 크기를 재기 전에 정한다
      const box = pictureOf(element, frame)
      const from = frame.getBoundingClientRect()
      const { offsetWidth: width, offsetHeight: height } = node
      const top = corner[1] === 't' || frame.clientHeight < LOW
      const floor = Math.min(box.bottom, frame.querySelector<HTMLElement>('.player-bar')?.offsetTop ?? box.bottom)
      const x = start ? box.left + GAP : box.right - GAP - width
      let y = top ? box.top + GAP + ((start ? left : right) ? CARD : 0) : floor - GAP - height
      // 단추가 숨어 있어도 비켜 둔다. 숨고 나타날 때마다 막대가 오르내리지 않게 하려는 것이다
      for (const button of frame.querySelectorAll(BUTTONS)) {
        const at = button.getBoundingClientRect()
        const [above, under] = [at.top - from.top, at.bottom - from.top]
        const meets = at.width > 0 && x < at.right - from.left && x + width > at.left - from.left && y < under && y + height > above
        if (meets) y = top ? under + CLOSE : above - CLOSE - height
      }
      node.style.left = start ? `${x}px` : 'auto'
      node.style.right = start ? 'auto' : `${from.width - x - width}px`
      node.style.top = `${y}px`
      const { heights, scale } = still ? { heights: STILL, scale: 1 } : barsAt(cue!.music!, cue!.startMs, now)
      bars.forEach((bar, index) => { bar.style.transform = `scaleY(${heights[index]})` })
      bars[0].parentElement!.style.transform = `scaleY(${scale})`
    }
    const stop = followPlayer(player, paint)
    const watcher = new ResizeObserver(() => paint(player.getCurrentMs())) // 멈춘 동안 화면 크기가 바뀔 때
    watcher.observe(frame)
    return () => {
      stop()
      watcher.disconnect()
    }
  }, [cue, still, player, element, left, right])
  if (!cue) return null
  const name = cue.text.replace(/[[\]♬♪]/g, '').trim() || '음악' // [♬ 긴장되는 음악] → 긴장되는 음악
  return (
    <div ref={ref} className="music">
      <span className="sr-only">{cue.text}</span>
      <span aria-hidden="true" className="music-name">♪ {name}</span>
      <span aria-hidden="true" className="music-bars">{STILL.map((_, index) => <i key={index} />)}</span>
    </div>
  )
}
