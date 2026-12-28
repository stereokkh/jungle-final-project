import { useEffect, useState } from 'react'
import { SCRIPT, type ScriptLine } from '../../data/sample'
import type { Player } from './types'

// 지금 보여 줄 줄. 규칙은 docs/interfaces/player.md(I8)의 "자막이 맞물리는 방법"을 따른다.
// 재생하는 동안 화면을 그릴 때마다 시각을 읽고, 멈추면 보이던 줄을 그대로 두고, 이동하면 새 시각의 줄로 바꾼다.
// 정식 자막(#81)이 생기면 그것으로 바꾼다.
export function useCues(player: Player) {
  const [cues, setCues] = useState<ScriptLine[]>([])
  useEffect(() => {
    let frame = 0
    const show = () => {
      const now = player.getCurrentMs()
      const next = SCRIPT.filter((line) => line.startMs <= now && now < line.endMs)
      setCues((old) => (old.length === next.length && old.every((line, index) => line === next[index]) ? old : next))
    }
    const follow = () => {
      cancelAnimationFrame(frame)
      show()
      if (!player.getState().paused) frame = requestAnimationFrame(follow)
    }
    follow()
    const offs = [player.on('play', follow), player.on('seek', show), player.on('pause', () => cancelAnimationFrame(frame))]
    return () => {
      cancelAnimationFrame(frame)
      offs.forEach((off) => off())
    }
  }, [player])
  return cues
}
