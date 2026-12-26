import { useEffect } from 'react'
import type { Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import type { Player } from './types'

const EVERY = 5000
const NEAR_END = 0.95 // 거의 다 본 영상은 처음부터 다시 본다
// 이어서 볼 곳. 저장한 위치가 영상보다 길거나 거의 끝이면 처음부터 재생한다(PR #166에서 정한 것).
export const startOf = (video: Video, ms: number | undefined) => (ms && ms > 5000 && ms < video.duration_ms * NEAR_END ? ms : 0)

// 보던 곳을 기억한다. 5초마다, 그리고 멈추거나 떠날 때.
export function useKeepPosition(video: Video, player: Player) {
  const { signedIn, keepPosition } = useViewer()
  useEffect(() => {
    if (!signedIn) return
    let started = !player.getState().paused
    const save = () => { if (started) keepPosition(video.video_id, player.getCurrentMs()) }
    const offs = [player.on('play', () => { started = true }), player.on('pause', save)]
    addEventListener('pagehide', save) // 탭을 닫거나 새로 고칠 때
    const timer = setInterval(() => { if (!player.getState().paused) save() }, EVERY)
    return () => {
      clearInterval(timer)
      removeEventListener('pagehide', save)
      offs.forEach((off) => off())
      save()
    }
  }, [signedIn, keepPosition, video, player])
}
