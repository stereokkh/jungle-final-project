import { useEffect, useState } from 'react'
import { SCRIPT_RANGE } from '../../data/sample'

// 영상 없이 시간만 흐르게 하는 임시 재생기. 공통 플레이어(#75)를 만들면 이 파일을 <video>와 hls.js로 바꾼다.
// held가 참이면(마이크로 듣는 중, 질문에 답하는 중) 재생 상태는 그대로 두고 시간만 멈춘다.
export function usePlayback(duration: number, held: boolean) {
  // 예시 대본이 있는 곳에서 시작한다
  const [time, setTime] = useState(duration > SCRIPT_RANGE.to ? 288 : 0)
  // 주소를 직접 열었을 때는 저절로 재생하지 않는다
  const [playing, setPlaying] = useState(() => navigator.userActivation?.hasBeenActive ?? false)
  const [muted, setMuted] = useState(false)

  useEffect(() => {
    if (!playing || held) return
    const timer = setInterval(() => {
      // 예시 대본이 끝나면 대본의 처음으로 되돌린다
      setTime((now) => (now + 1 === SCRIPT_RANGE.to ? SCRIPT_RANGE.from : Math.min(now + 1, duration)))
    }, 1000)
    return () => clearInterval(timer)
  }, [playing, held, duration])

  const seek = (to: number) => setTime(Math.max(0, Math.min(duration, to)))
  return { time, seek, playing, setPlaying, muted, setMuted }
}
export type Playback = ReturnType<typeof usePlayback>
