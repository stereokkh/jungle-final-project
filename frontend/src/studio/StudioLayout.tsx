import { Link, NavLink, Outlet } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import Icon from '../shared/Icon'

// 방송하는 사람이 쓰는 스튜디오의 틀. 시청 화면과 메뉴가 달라서 AppLayout과 따로 두지만,
// 머리글(top-bar)과 왼쪽 메뉴(guide)는 시청 화면과 같은 모양을 써서 두 화면이 한 서비스로 보이게 한다(#170).
// 홈과 콘텐츠 화면은 다음 PR에서 메뉴에 더한다.
export default function StudioLayout() {
  return (
    <div className="layout">
      <div className="skip">
        <button type="button" onClick={() => document.getElementById('main')?.focus()}>본문 바로가기</button>
      </div>
      <header className="top-bar studio-bar">
        <div className="top-start">
          <Link to="/studio" className="logo" aria-label="Audivia 스튜디오 처음으로">Audivia<span className="studio-name">스튜디오</span></Link>
        </div>
        <div className="top-actions">
          <Link to="/" className="button"><Icon name="home" />시청 화면으로</Link>
        </div>
      </header>
      <div className="body">
        <nav className="guide studio-guide" aria-label="스튜디오 메뉴">
          <ul role="list">
            <li><NavLink to="/studio/live"><Icon name="live" /><span>방송하기</span></NavLink></li>
          </ul>
        </nav>
        <main id="main" tabIndex={-1} className="studio-main">
          <Outlet />
        </main>
      </div>
      <AnnounceRegion page />
    </div>
  )
}
