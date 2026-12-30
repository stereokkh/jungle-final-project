import { useLayoutEffect, useMemo, useRef } from 'react'
import { useSupport } from '../../a11y/support'
import { followPlayer } from '../player/followPlayer'
import type { Player } from '../player/types'
import { useCues } from '../player/useCues'
import { flyScaleOf, flySpanOf, paintFly, SOUND_COLOR, TINT } from './motion'
import { pictureOf } from './picture'
import type { Cue } from './types'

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
  const { lessMotion: still, support } = useSupport()
  const ref = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    if (!cue || still) return
    return followPlayer(player, (now) => {
      const node = ref.current!
      paintFly(node, cue, now, pictureOf(element, node.offsetParent!))
    })
  }, [cue, still, player, element])
  if (!cue || still) return null
  const { effect, fly } = cue.words!.find((word) => word.effect && word.fly)!
  const { text } = fly!
  const color = support.highContrast ? undefined : TINT[effect!] ?? SOUND_COLOR
  return <span key={cue.id} ref={ref} aria-hidden="true" className="flying-word" style={{ color, fontSize: `calc(var(--caption-size) * ${flyScaleOf(cue)})` }}>{[...text].map((letter, index) => <span key={index} className="moving-letter">{letter}</span>)}</span>
}
