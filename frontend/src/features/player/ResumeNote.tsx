import { useEffect, useState, type MouseEvent } from 'react'
import type { Player } from './types'
import { usePlayerState } from './usePlayerState'

const SHOWN = 10_000 // 재생을 시작한 뒤 보여 주는 시간

type Props = { text: string; player: Player; onRestart: () => void; onClose: () => void }

// 보던 곳부터 이어지는 것을 알리고, 처음부터 볼 수 있게 한다. 읽는 것은 announce가 맡는다.
// 멈춰 있거나 가리키거나 초점이 있는 동안에는 사라지지 않아, 천천히 찾는 사람도 누를 수 있다(KWCAG 6.2.1).
export default function ResumeNote({ text, player, onRestart, onClose }: Props) {
  const paused = usePlayerState(player, (state) => state.paused)
  const [held, setHeld] = useState(false)
  useEffect(() => {
    if (paused || held) return
    const timer = setTimeout(onClose, SHOWN)
    return () => clearTimeout(timer)
  }, [paused, held, onClose])
  function restart(event: MouseEvent) {
    event.currentTarget.closest<HTMLElement>('.player')?.focus() // 누른 버튼이 사라지므로 플레이어로 초점을 옮긴다
    onRestart()
  }
  return (
    <div className="resume-note" onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
      <p>{text}</p>
      <button type="button" onClick={restart}>처음부터 재생</button>
    </div>
  )
}
