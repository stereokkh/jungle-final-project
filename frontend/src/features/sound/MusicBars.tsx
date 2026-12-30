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
    const [top, start] = [corner[1] === 't', corner[0] === 'l']
    const bars = [...node.querySelectorAll<HTMLElement>('.music-bars i')]
    function paint(now: number) {
      const box = pictureOf(element, frame)
      const floor = Math.min(box.bottom, frame.querySelector<HTMLElement>('.player-bar')?.offsetTop ?? box.bottom)
      node.style.left = `${start ? box.left + GAP : box.right - GAP}px`
      node.style.top = `${top ? box.top + GAP + ((start ? left : right) ? CARD : 0) : floor - GAP}px`
      node.style.transform = `translate(${start ? 0 : -100}%,${top ? 0 : -100}%)`
      node.querySelector<HTMLElement>('.music-name')!.hidden = now >= cue!.endMs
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
