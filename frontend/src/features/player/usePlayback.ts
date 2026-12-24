import { useCallback, useEffect, useRef, useState } from 'react'
import { SCRIPT_RANGE } from '../../data/sample'

// 영상 없이 시간만 흐르게 하는 임시 재생기. 공통 플레이어(#75)를 만들면 이 파일을 <video>와 hls.js로 바꾼다.
// 시간은 I8처럼 ms로 다루고, time만 화면에 보여 줄 초 단위다.
// held가 참이면(마이크로 듣는 중, 질문에 답하는 중) 재생 상태는 그대로 두고 시간만 멈춘다.
export function usePlayback(durationMs: number, held: boolean) {
  // 예시 대본이 있는 곳에서 시작한다
  const [startMs] = useState(durationMs > SCRIPT_RANGE.toMs ? 288_000 : 0)
  const clock = useRef<{ ms: number; since: number | null }>({ ms: startMs, since: null }) // since는 흐르기 시작한 때
  const [time, setTime] = useState(startMs / 1000)
  const [seeks, setSeeks] = useState(0) // 이동할 때마다 는다. 멈춰 있을 때 이동해도 자막이 바뀌게 한다
  // 주소를 직접 열었을 때는 저절로 재생하지 않는다
  const [playing, setPlaying] = useState(() => navigator.userActivation?.hasBeenActive ?? false)
  const [muted, setMuted] = useState(false)
  const running = playing && !held

  const getCurrentMs = useCallback(() => {
    const { ms, since } = clock.current
    return Math.min(durationMs, since === null ? ms : ms + performance.now() - since)
  }, [durationMs])

  const seek = useCallback((ms: number) => {
    const to = Math.max(0, Math.min(durationMs, ms))
    clock.current = { ms: to, since: clock.current.since === null ? null : performance.now() }
    setTime(Math.floor(to / 1000))
    setSeeks((count) => count + 1)
  }, [durationMs])

  useEffect(() => {
    if (!running) return
    clock.current = { ms: clock.current.ms, since: performance.now() }
    let frame = requestAnimationFrame(function tick() {
      const before = clock.current.ms < SCRIPT_RANGE.toMs
      if (before && getCurrentMs() >= SCRIPT_RANGE.toMs) seek(SCRIPT_RANGE.fromMs) // 예시 대본이 끝나면 처음으로 되돌린다
      setTime(Math.floor(getCurrentMs() / 1000))
      frame = requestAnimationFrame(tick)
    })
    return () => {
      cancelAnimationFrame(frame)
      clock.current = { ms: getCurrentMs(), since: null }
    }
  }, [running, getCurrentMs, seek])

  return { time, getCurrentMs, seek, seeks, running, playing, setPlaying, muted, setMuted }
}
export type Playback = ReturnType<typeof usePlayback>
