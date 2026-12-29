import { useLayoutEffect, useMemo, useRef } from 'react'
import { useSupport } from '../../a11y/support'
import { followPlayer } from '../player/followPlayer'
import type { Player } from '../player/types'
import { useCues } from '../player/useCues'
import { flySpanOf, paintFly } from './motion'
import type { Cue } from './types'

// 영상에서 그림이 실제로 놓인 자리. 위아래나 옆의 검은 부분은 뺀다. 플레이어의 왼쪽 위가 (0, 0)이다.
function pictureOf(video: HTMLVideoElement, player: Element) {
  const box = video.getBoundingClientRect()
  const from = player.getBoundingClientRect()
  const scale = Math.min(box.width / (video.videoWidth || 16), box.height / (video.videoHeight || 9))
  const [width, height] = [(video.videoWidth || 16) * scale, (video.videoHeight || 9) * scale]
  return new DOMRect(box.left - from.left + (box.width - width) / 2, box.top - from.top + (box.height - height) / 2, width, height)
}

// 소리 난 물건에서 튀어나오는 글자. 한 번에 하나만 띄운다. 같은 소리가 자막에도 있어서 스크린 리더에는 숨긴다.
export default function FlyingWord({ cues, player, element }: { cues: Cue[]; player: Player; element: HTMLVideoElement }) {
  const flying = useMemo(
    () => cues.flatMap((cue) => {
      const span = flySpanOf(cue)
      return span ? [{ cue, ...span }] : []
    }),
    [cues],
  )
  const cue = useCues(player, flying).at(-1)?.cue
  const { lessMotion: still } = useSupport()
  const ref = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    if (!cue || still) return
    return followPlayer(player, (now) => {
      const node = ref.current!
      paintFly(node, cue, now, pictureOf(element, node.offsetParent!))
    })
  }, [cue, still, player, element])
  if (!cue || still) return null
  const { text } = cue.words!.find((word) => word.fly)!.fly!
  return <span key={cue.id} ref={ref} aria-hidden="true" className="flying-word">{[...text].map((letter, index) => <span key={index} className="moving-letter">{letter}</span>)}</span>
}
