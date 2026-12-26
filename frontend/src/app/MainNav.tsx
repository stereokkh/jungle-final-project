import { Link, useLocation } from 'react-router'
import { useSupport } from '../a11y/support'
import { channelsOf } from '../data/channels'
import { channelPath } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import Avatar from '../shared/Avatar'
import Icon, { type IconName } from '../shared/Icon'
import { useApp } from './AppContext'

// 메뉴의 순서와 이름은 여기서만 바꾼다. also는 이 메뉴에 딸린 화면이다.
const LINKS: { to: string; label: string; icon: IconName; also?: string }[] = [
  { to: '/', label: '홈', icon: 'home', also: '/search' },
  { to: '/live', label: '라이브', icon: 'live' },
  { to: '/subscriptions', label: '구독', icon: 'subscriptions', also: '/channel' },
  { to: '/library', label: '보관함', icon: 'library' },
  { to: '/settings', label: '설정', icon: 'settings' },
]

export default function MainNav({ mobile = false }: { mobile?: boolean }) {
  const { pathname } = useLocation()
  const { support } = useSupport()
  const { openDialog, soon } = useApp()
  const { notice, signedIn, subscribed } = useViewer()

  return (
    <nav className={mobile ? 'tabs' : 'main-nav'} aria-label="주 메뉴">
      <ul role="list">
        {LINKS.map(({ to, label, icon, also }) => {
          const current = pathname === to || (also !== undefined && pathname.startsWith(also))
          return (
            <li key={to}>
              <Link to={to} aria-current={current ? 'page' : undefined}><Icon name={icon} />{label}</Link>
            </li>
          )
        })}
      </ul>
      {!mobile && support.visual && (
        <ul role="list" className="main-nav-extra">
          <li><button type="button" onClick={() => openDialog('quick')}><Icon name="eye" />접근성</button></li>
          {signedIn ? (
            <>
              <li><button type="button" onClick={() => openDialog('create')}><Icon name="plus" />만들기</button></li>
              <li><button type="button" onClick={() => openDialog('notices')}><Icon name="bell" />알림{notice === 'read' ? '' : ' 1개'}</button></li>
              <li><button type="button" onClick={() => openDialog('account')}><Icon name="person" />내 계정</button></li>
            </>
          ) : (
            <li><Link to="/login" state={{ from: pathname }}><Icon name="person" />로그인</Link></li>
          )}
        </ul>
      )}
      {!mobile && !support.visual && subscribed.length > 0 && (
        <section className="nav-channels" aria-label="구독한 채널">
          <h2>구독한 채널</h2>
          <ul role="list">
            {channelsOf(subscribed).map(({ name, live }) => (
              <li key={name}><Link to={channelPath(name)}><Avatar name={name} />{name}{live && <small>LIVE</small>}</Link></li>
            ))}
          </ul>
        </section>
      )}
      {!mobile && (
        <div className="nav-foot">
          {['이용약관', '개인정보처리방침', '접근성 안내'].map((name) => <button key={name} type="button" onClick={() => soon(name)}>{name}</button>)}
        </div>
      )}
    </nav>
  )
}
