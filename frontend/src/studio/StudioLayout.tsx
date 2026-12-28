import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import { useIsMobile } from '../app/useIsMobile'
import { useMedia } from '../app/useMedia'
import Icon from '../shared/Icon'

const WIDE = '(width >= 82rem)' // 시청 화면(AppLayout)과 같은 기준. 이보다 넓으면 왼쪽 메뉴를 펼쳐 둔다

const MENU = [
  { to: '/studio', icon: 'dashboard', label: '대시보드', end: true },
  { to: '/studio/upload', icon: 'upload', label: '영상 올리기', end: false },
  { to: '/studio/live', icon: 'live', label: '방송하기', end: false },
  { to: '/studio/donations', icon: 'gift', label: '후원 내역', end: false },
] as const

// 방송하는 사람이 쓰는 스튜디오의 틀. 시청 화면과 메뉴가 달라서 AppLayout과 따로 두지만,
// 머리글(top-bar)과 왼쪽 메뉴(guide, guide-mini)는 시청 화면과 같은 부품과 자리를 써서 두 화면이 한 서비스로 보이게 한다(#170).
// 그래서 메뉴 버튼 → 로고 순서와 간격, 메뉴를 펼치고 줄이는 방식도 시청 화면과 같다. 휴대폰은 시청 화면처럼 메뉴 버튼이 없다.
export default function StudioLayout() {
  const mobile = useIsMobile()
  const wide = useMedia(WIDE)
  const [choice, setChoice] = useState<boolean | null>(null) // 메뉴 버튼으로 고른 것. 고르기 전에는 화면 폭을 따른다
  const full = mobile || (choice ?? wide)
  const links = MENU.map((item) => (
    <li key={item.to}><NavLink to={item.to} end={item.end}><Icon name={item.icon} /><span>{item.label}</span></NavLink></li>
  ))
  return (
    <div className="layout">
      <div className="skip">
        <button type="button" onClick={() => document.getElementById('main')?.focus()}>본문 바로가기</button>
      </div>
      <header className="top-bar studio-bar">
        <div className="top-start">
          {!mobile && <button type="button" className="icon-button" aria-label="메뉴" aria-expanded={full} onClick={() => setChoice(!full)}><Icon name="menu" /></button>}
          <Link to="/studio" className="logo" aria-label="Audivia 스튜디오 처음으로">Audivia<span className="studio-name">스튜디오</span></Link>
        </div>
        <div className="top-actions">
          {/* 휴대폰은 시청 화면의 오른쪽 버튼들처럼 그림 버튼으로 둔다 */}
          {mobile
            ? <Link to="/" className="icon-button" aria-label="시청 화면으로"><Icon name="home" /></Link>
            : <Link to="/" className="button"><Icon name="home" />시청 화면으로</Link>}
        </div>
      </header>
      <div className="body">
        {full
          ? <nav className="guide studio-guide" aria-label="스튜디오 메뉴"><ul role="list">{links}</ul></nav>
          : <nav className="guide-mini" aria-label="스튜디오 메뉴"><ul role="list">{links}</ul></nav>}
        <main id="main" tabIndex={-1} className="studio-main">
          <Outlet />
        </main>
      </div>
      <AnnounceRegion page />
    </div>
  )
}
