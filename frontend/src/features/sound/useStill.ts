import { useSyncExternalStore } from 'react'

const query = matchMedia('(prefers-reduced-motion: reduce)')
const subscribe = (onChange: () => void) => {
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

// 컴퓨터에서 "움직임 줄이기"를 켰는지. 켰으면 자막을 움직이지 않는다.
export const useStill = () => useSyncExternalStore(subscribe, () => query.matches)
