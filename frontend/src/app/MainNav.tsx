import { Link, useLocation } from 'react-router'
import { useSupport } from '../a11y/support'
import { useViewer } from '../data/ViewerProvider'
import Icon, { type IconName } from '../shared/Icon'
import { useApp } from './AppContext'

// 메뉴의 순서와 이름은 여기서만 바꾼다. also는 이 메뉴에 딸린 화면이다.
const LINKS: { to: string; label: string; icon: IconName; also?: string }[] = [
  { to: '/', label: '홈', icon: 'home', also: '/search' },
  { to: '/subscriptions', label: '구독', icon: 'subscriptions', also: '/channel' },
  { to: '/live', label: '라이브', icon: 'live' },
  { to: '/library', label: '보관함', icon: 'library' },
  { to: '/settings', label: '설정', icon: 'settings' },
]

export default function MainNav({ mobile = false }: { mobile?: boolean }) {
  const { pathname } = useLocation()
  const { support } = useSupport()
  const { openDialog } = useApp()
  const { notice } = useViewer()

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
          <li><button type="button" onClick={() => openDialog('create')}><Icon name="plus" />만들기</button></li>
          <li><button type="button" onClick={() => openDialog('notices')}><Icon name="bell" />알림{notice === 'read' ? '' : ' 1개'}</button></li>
          <li><Link to="/login"><Icon name="person" />내 계정</Link></li>
        </ul>
      )}
    </nav>
  )
}
