import { useLocation, useNavigate } from 'react-router'
import { startsWithButtons, useSupport } from '../a11y/support'
import { useApp } from './AppContext'
import { useIsMobile } from './useIsMobile'

// 시각 지원을 켜고 끈다. 홈에서 켜면 고른 시작 화면으로 가고, 다른 화면에서는 보던 자리에 그대로 둔다.
export function useVisualToggle() {
  const { support, setVisual } = useSupport()
  const { openDialog } = useApp()
  const mobile = useIsMobile()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return () => {
    setVisual(!support.visual)
    if (support.visual || pathname !== '/') return
    if (startsWithButtons({ ...support, visual: true }, mobile)) navigate('/start')
    else if (support.start === 'ask') openDialog('start') // PC는 처음 켤 때 한 번만 묻는다
  }
}
