import { flushSync } from 'react-dom'
import { announce } from '../../a11y/announce'
import { useIsMobile } from '../../app/useIsMobile'
import { still } from '../../shared/motion'
import { createSavedStore } from '../../shared/store'

// 영화관 모드. 유튜브처럼 한 번 고르면 다음 영상과 라이브에도 이어진다. 휴대폰에는 없다.
const view = createSavedStore('audivia.view', { theater: false })

export function useTheater(): [theater: boolean, toggle: () => void] {
  const mobile = useIsMobile()
  const on = view.use().theater && !mobile
  return [on, () => {
    const change = () => view.set({ theater: !on })
    // 플레이어가 커지고 줄어드는 모습을 이어 보여 준다(motion.css). 모르는 브라우저에서는 바로 바뀐다
    if (still() || !document.startViewTransition) change()
    else {
      const { classList } = document.documentElement
      classList.add('theater-moving')
      const move = document.startViewTransition(() => flushSync(change))
      move.ready.catch(() => {}) // 움직이는 동안 다시 누르면 앞의 움직임을 건너뛴다. 오류가 아니다
      void move.finished.finally(() => classList.remove('theater-moving'))
    }
    announce(on ? '기본 보기로 바꿨습니다.' : '영화관 모드로 바꿨습니다.')
  }]
}
