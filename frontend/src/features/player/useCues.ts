import { useEffect, useState } from 'react'
import { followPlayer } from './followPlayer'
import type { Player } from './types'

// lines 가운데 지금 보여 줄 줄. lines는 다시 그릴 때마다 새로 만들지 않은 것을 준다.
export function useCues<T extends { startMs: number; endMs: number }>(player: Player, lines: T[]) {
  const [cues, setCues] = useState<T[]>([])
  useEffect(() => followPlayer(player, (now) => {
    const next = lines.filter((line) => line.startMs <= now && now < line.endMs)
    setCues((old) => (old.length === next.length && old.every((line, index) => line === next[index]) ? old : next))
  }), [player, lines])
  return cues
}
