import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { startsWithButtons, usedStart, useSupport } from '../a11y/support'
import { badgeOf, useNotices } from '../data/notices'
import { useViewer } from '../data/ViewerProvider'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'
import SearchForm from './SearchForm'

// 위쪽 줄. 늘 화면 위에 붙어 있다. 시각 지원 화면의 휴대폰은 검색창과 마이크를 숨기지 않고 둘째 줄에 둔다.
export default function TopBar({ mobile, supportBar, menuOpen, onToggleMenu }: {
  mobile: boolean
  supportBar: boolean // 보기 지원 줄이 보이는지. 안 보이면 접근성 버튼을 둔다
  menuOpen: boolean
  onToggleMenu: () => void
}) {
  const { openDialog } = useApp()
  const { signedIn } = useViewer()
  const { support } = useSupport()
  const { unread } = useNotices()
  const { pathname, state } = useLocation()
  const navigate = useNavigate()
  const used = usedStart.use()
  const toStart = startsWithButtons(support, mobile) || (support.visual && support.start !== 'home' && used)
  // 큰 버튼 시작 화면을 쓰는 동안에는 로고가 시작 화면으로 돌아간다. 설정 등에 들어갔다가 처음 자리로 돌아오게 하려는 것이다
  const logo = toStart
    ? <Link to="/start" className="logo" aria-label="Audivia 시작 화면">Audivia</Link>
    : <Link to="/" className="logo" aria-label="Audivia 홈">Audivia</Link>
  const canLogIn = !signedIn && !pathname.startsWith('/login') // 로그인 화면에서 또 누르면 로그인한 뒤 다시 로그인 화면으로 돌아온다
  const [searching, setSearching] = useState(state?.focusSearch === true)

  const mic = <button id="mic-button" type="button" className="icon-button filled" aria-label="마이크" data-tip={support.visual || mobile ? undefined : '마이크'} onClick={() => openDialog('mic')}><Icon name="mic" /></button>
  const notices = signedIn && (
    <button type="button" className="icon-button" data-tip={support.visual || mobile ? undefined : '알림'} onClick={(event) => openDialog('notices', event.currentTarget)}>
      <Icon name="bell" /><span className="sr-only">알림{unread > 0 && ` ${unread}개`}</span>
      {unread > 0 && <span className="dot" aria-hidden="true">{badgeOf(unread)}</span>}
    </button>
  )

  if (mobile) {
    // 검색을 누르면 위쪽 줄이 검색창으로 바뀐다. 검색 결과에서는 처음부터 검색창이다.
    const results = pathname === '/search'
    if (!support.visual && (searching || results)) {
      return (
        <header className="top-bar top-bar-search">
          <button type="button" className="icon-button" aria-label={results ? '뒤로' : '검색 닫기'} onClick={() => (results ? navigate(-1) : setSearching(false))}><Icon name="arrow" /></button>
          <SearchForm autoFocus={!results} />
          {mic}
        </header>
      )
    }
    return (
      <header className={support.visual ? 'top-bar two-rows' : 'top-bar'}>
        {logo}
        {support.visual && <div className="top-center"><SearchForm />{mic}</div>}
        <div className="top-actions">
          {!supportBar && <button type="button" className="icon-button quick" aria-label="접근성" onClick={() => openDialog('quick')}><Icon name="eye" /></button>}
          {notices}
          {support.visual
            ? signedIn && <button type="button" className="icon-button" aria-label="만들기" onClick={(event) => openDialog('create', event.currentTarget)}><Icon name="plus" /></button>
            : <button type="button" className="icon-button" aria-label="검색" onClick={() => setSearching(true)}><Icon name="search" /></button>}
          {!support.visual && pathname.startsWith('/library') && <Link to="/settings" className="icon-button" aria-label="설정"><Icon name="settings" /></Link>}
          {signedIn
            ? <button type="button" className="icon-button" aria-label="나, 내 계정" onClick={(event) => openDialog('account', event.currentTarget)}><span className="avatar me" aria-hidden="true">나</span></button>
            : canLogIn && <Link to="/login" state={{ from: pathname }} className="icon-button" aria-label="로그인"><Icon name="person" /></Link>}
        </div>
      </header>
    )
  }

  return (
    <header className="top-bar">
      <div className="top-start">
        <button type="button" className="icon-button" aria-label="메뉴" aria-expanded={menuOpen} onClick={onToggleMenu}><Icon name="menu" /></button>
        {logo}
      </div>
      <div className="top-center"><SearchForm />{mic}</div>
      <div className="top-actions">
        {!supportBar && <button type="button" className="button quick" onClick={() => openDialog('quick')}><Icon name="eye" />접근성</button>}
        {signedIn ? (
          <>
            <button type="button" className="button" onClick={(event) => openDialog('create', event.currentTarget)}><Icon name="plus" />만들기</button>
            {notices}
            <button type="button" className="icon-button" aria-label="나, 내 계정" onClick={(event) => openDialog('account', event.currentTarget)}><span className="avatar me" aria-hidden="true">나</span></button>
          </>
        ) : canLogIn && <Link to="/login" state={{ from: pathname }} className="button outline"><Icon name="person" />로그인</Link>}
      </div>
    </header>
  )
}
