import { useEffect, useState } from 'react'
import { Outlet } from 'react-router'
import { useSupport } from '../a11y/support'
import Icon from '../shared/Icon'
import Header from './Header'
import MainNav from './MainNav'
import { useIsMobile } from './useIsMobile'

// 모든 화면의 공통 틀. 웹은 메뉴가 왼쪽, 휴대폰은 아래에 있다.
export default function AppLayout() {
  const mobile = useIsMobile()
  const { support } = useSupport()
  const [navOpen, setNavOpen] = useState(true)
  const [notice, setNotice] = useState('')

  // 아직 기능이 없는 버튼을 눌렀을 때. 기능을 만들면 그 버튼에서 onSoon을 뺀다.
  const onSoon = (name: string) => setNotice(`${name} 기능은 아직 준비 중입니다.`)
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 5000)
    return () => clearTimeout(timer)
  }, [notice])

  return (
    <div className="layout">
      <div className="skip">
        <button type="button" onClick={() => document.getElementById('visual-support')?.focus()}>접근성 설정 바로가기</button>
        <button type="button" onClick={() => document.getElementById('main')?.focus()}>본문 바로가기</button>
      </div>

      <Header mobile={mobile} navOpen={navOpen} onToggleNav={() => setNavOpen(!navOpen)} onSoon={onSoon} />

      <div className="body">
        {!mobile && navOpen && <MainNav />}
        <main id="main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>

      <div className="bottom">
        <p className="notice" role="status">{notice}</p>
        {/* 휴대폰에서 메뉴와 마이크의 위아래를 바꾸려면 아래 두 줄의 순서를 바꾼다 */}
        {mobile && <MainNav />}
        {support.visual && (
          <button type="button" className="mic-bar" onClick={() => onSoon('마이크')}>
            <Icon name="mic" /> 마이크
          </button>
        )}
      </div>
    </div>
  )
}
