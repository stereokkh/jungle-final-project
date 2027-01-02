import { useLocation, useNavigate } from 'react-router'
import { startsWithButtons, useSupport } from '../a11y/support'
import { useApp } from './AppContext'
import { useIsMobile } from './useIsMobile'

// 시각 지원을 켜고 끈다. 홈에서 켜면 고른 시작 화면으로 가고, 다른 화면에서는 보던 자리에 그대로 둔다.
// PC에서 시작 화면을 아직 고르지 않았으면 어느 화면에서 켜든(보기 지원 줄, 빠른 설정) 처음 한 번 묻는다. 한 번 고르면 다시 묻지 않는다.
export function useVisualToggle() {
  const { support, setVisual } = useSupport()
  const { openDialog } = useApp()
  const mobile = useIsMobile()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return () => {
    const asks = !support.visual && support.start === 'ask' && !mobile
    setVisual(!support.visual, { told: asks })
    if (support.visual) return
    if (asks) openDialog('start') // PC는 처음 켤 때 한 번만 묻는다(휴대폰은 큰 버튼으로 시작한다)
    else if (pathname === '/' && startsWithButtons({ ...support, visual: true }, mobile)) navigate('/start')
  }
}
