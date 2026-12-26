import { useCallback, useSyncExternalStore } from 'react'
import type { Player, PlayerState } from './types'

// 상태가 바뀔 때마다 다시 그린다. 시각은 1초에 네 번쯤 바뀌므로, 필요한 값만 쓰는 곳은 pick으로 고른다.
// 예) const paused = usePlayerState(player, (state) => state.paused)
export function usePlayerState(player: Player): PlayerState
export function usePlayerState<T extends string | number | boolean | number[] | null>(player: Player, pick: (state: PlayerState) => T): T
export function usePlayerState(player: Player, pick: (state: PlayerState) => unknown = (state) => state) {
  const subscribe = useCallback((onChange: () => void) => player.on('change', onChange), [player])
  return useSyncExternalStore(subscribe, () => pick(player.getState()))
}
