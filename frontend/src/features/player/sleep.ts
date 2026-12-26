import { useEffect } from 'react'
import { createStore } from '../../shared/store'
import type { Player } from './types'

// 취침 타이머. 정한 시간이 지나거나 영상이 끝나면 멈춘다. 다음 영상으로 넘어가도 이어진다.
export const SLEEP_CHOICES = [0, 10, 15, 20, 30, 45, 60, -1].map((value) => ({ value, label: value === 0 ? '사용 안함' : value < 0 ? '영상이 끝날 때' : `${value}분` }))
export const sleep = createStore<{ minutes: number; at: number } | null>(null)
export const setSleep = (minutes: number) => sleep.set(minutes === 0 ? null : { minutes, at: Date.now() + minutes * 60_000 })
export const stopsAtEnd = () => sleep.get()?.minutes === -1

export function useSleep(player: Player, onStop: () => void) {
  const timer = sleep.use()
  useEffect(() => {
    if (!timer || timer.minutes < 0) return
    const id = setTimeout(() => {
      sleep.set(null)
      if (player.getState().paused) return
      player.pause()
      onStop()
    }, Math.max(0, timer.at - Date.now()))
    return () => clearTimeout(id)
  }, [timer, player])
  useEffect(() => player.on('ended', () => setTimeout(() => { if (stopsAtEnd()) { sleep.set(null); onStop() } })), [player])
}
