import { announce } from '../../a11y/announce'
import { useIsMobile } from '../../app/useIsMobile'
import { createSavedStore } from '../../shared/store'

// 영화관 모드. 유튜브처럼 한 번 고르면 다음 영상과 라이브에도 이어진다. 휴대폰에는 없다.
const view = createSavedStore('audivia.view', { theater: false })

export function useTheater(): [theater: boolean, toggle: () => void] {
  const mobile = useIsMobile()
  const on = view.use().theater && !mobile
  return [on, () => {
    view.set({ theater: !on })
    announce(on ? '기본 보기로 바꿨습니다.' : '영화관 모드로 바꿨습니다.')
  }]
}
