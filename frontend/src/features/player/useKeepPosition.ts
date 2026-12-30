import { useEffect, useRef } from 'react'
import type { Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import type { Player } from './types'

const EVERY = 5000
const NEAR_END = 0.95 // 거의 다 본 영상은 처음부터 다시 본다
// 이어서 볼 곳. 저장한 위치가 영상보다 길거나 거의 끝이면 처음부터 재생한다(PR #166에서 정한 것).
export const startOf = (video: Video, ms: number | undefined) => (ms && ms > 5000 && ms < video.duration_ms * NEAR_END ? ms : 0)

// 보던 곳을 기억한다. 5초마다, 그리고 멈추거나 떠날 때.
export function useKeepPosition(video: Video, player: Player) {
  const { signedIn, historyReady, positions, keepPosition } = useViewer()
  const early = useRef(false) // 서버의 시청 기록이 오기 전에 재생했다
  useEffect(() => {
    if (!signedIn) return
    let started = !player.getState().paused
    // 기록이 늦게 와서 앞에서부터 보고 있으면, 전에 보던 곳을 지날 때까지 그 기록을 덮어쓰지 않는다
    const last = historyReady && early.current ? startOf(video, positions[video.video_id]) : 0
    let keepFrom = last > player.getCurrentMs() ? last : 0
    const save = () => {
      const ms = player.getCurrentMs()
      if (!started || ms < keepFrom) return
      keepFrom = 0
      keepPosition(video.video_id, ms)
    }
    const offs = [player.on('play', () => { started = true }), player.on('pause', save)]
    addEventListener('pagehide', save) // 탭을 닫거나 새로 고칠 때
    const timer = setInterval(() => { if (!player.getState().paused) save() }, EVERY)
    return () => {
      clearInterval(timer)
      removeEventListener('pagehide', save)
      offs.forEach((off) => off())
      save()
      early.current = !historyReady && started
    }
  }, [signedIn, historyReady, keepPosition, video, player]) // positions는 기록이 온 때의 값만 쓴다
}
