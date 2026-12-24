import { Link, useLocation } from 'react-router'
import { useSupport } from '../a11y/support'
import { useViewer } from '../data/ViewerProvider'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'
import SearchForm from './SearchForm'

export default function Header({ mobile, navOpen, onToggleNav }: { mobile: boolean; navOpen: boolean; onToggleNav: () => void }) {
  const { support } = useSupport()
  const { openDialog } = useApp()
  const { notice, signedIn } = useViewer()
  const { pathname } = useLocation()
  const unread = notice !== 'read'

  // 시각 지원을 켜면 마이크는 화면 아래로, 나머지는 웹에서 왼쪽 메뉴로 옮긴다(MainNav)
  const mic = !support.visual && (
    <button type="button" className="icon-button filled" aria-label="마이크" onClick={() => openDialog('mic')}>
      <Icon name="mic" />
    </button>
  )
  const notices = (
    <button type="button" className="icon-button" aria-label={unread ? '알림 1개' : '알림'} onClick={() => openDialog('notices')}>
      <Icon name="bell" />
      {unread && <span className="dot" />}
    </button>
  )
  const account = <button type="button" className="icon-button avatar-button" aria-label="나, 내 계정" onClick={() => openDialog('account')}>나</button>
  const login = <Link to="/login" state={{ from: pathname }} className="button outline"><Icon name="person" />로그인</Link>

  if (mobile) {
    const searchable = pathname === '/' || pathname === '/search' // 검색창이 본문에 있는 화면
    return (
      <header className="header">
        <Link to="/" className="logo" aria-label="Audivia 홈">Audivia</Link>
        <div className="header-actions">
          {!support.visual && !searchable && (
            <Link to="/" state={{ focusSearch: true }} className="icon-button" aria-label="검색"><Icon name="search" /></Link>
          )}
          {mic}
          {pathname !== '/' && (
            <button type="button" className="icon-button" aria-label="접근성" onClick={() => openDialog('quick')}><Icon name="eye" /></button>
          )}
          {signedIn ? (
            <>
              <button type="button" className="icon-button" aria-label="만들기" onClick={() => openDialog('create')}><Icon name="plus" /></button>
              {notices}
              {account}
            </>
          ) : login}
        </div>
      </header>
    )
  }

  return (
    <header className="header">
      <button type="button" className="icon-button" aria-label="메뉴" aria-expanded={navOpen} onClick={onToggleNav}>
        <Icon name="menu" />
      </button>
      <Link to="/" className="logo" aria-label="Audivia 홈">Audivia</Link>
      <SearchForm />
      {!support.visual && (
        <div className="header-actions">
          {mic}
          <button type="button" className="button" onClick={() => openDialog('quick')}><Icon name="eye" />접근성</button>
          {signedIn ? (
            <>
              <button type="button" className="button" onClick={() => openDialog('create')}><Icon name="plus" />만들기</button>
              {notices}
              {account}
            </>
          ) : login}
        </div>
      )}
    </header>
  )
}
