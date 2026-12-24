import { useSyncExternalStore } from 'react'

const query = window.matchMedia('(width <= 48rem)') // styles.css의 휴대폰 기준과 같은 값

function subscribe(onChange: () => void) {
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

// 휴대폰에서는 놓이는 순서가 다르다. CSS로 자리만 바꾸면 Tab 순서가 보이는 순서와 어긋나서 코드에서 순서를 바꾼다.
export const useIsMobile = () => useSyncExternalStore(subscribe, () => query.matches)
