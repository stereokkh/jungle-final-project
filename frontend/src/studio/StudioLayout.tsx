import { Link, NavLink, Outlet } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import Icon from '../shared/Icon'

// 방송하는 사람이 쓰는 스튜디오의 틀. 시청 화면과 메뉴가 달라서 AppLayout과 따로 둔다(#170).
// 홈과 콘텐츠 화면은 다음 PR에서 메뉴에 더한다.
export default function StudioLayout() {
  return (
    <div className="layout">
      <div className="skip">
        <button type="button" onClick={() => document.getElementById('main')?.focus()}>본문 바로가기</button>
      </div>
      <header className="header">
        <Link to="/studio" className="logo" aria-label="Audivia 스튜디오 처음으로">Audivia 스튜디오</Link>
        <div className="header-actions">
          <Link to="/" className="button"><Icon name="home" />시청 화면으로</Link>
        </div>
      </header>
      <div className="body studio">
        <nav className="main-nav" aria-label="스튜디오 메뉴">
          <ul role="list">
            <li><NavLink to="/studio/live"><Icon name="live" />방송하기</NavLink></li>
          </ul>
        </nav>
        <main id="main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      <AnnounceRegion />
    </div>
  )
}
