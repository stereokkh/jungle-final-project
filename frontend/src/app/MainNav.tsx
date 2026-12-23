import { NavLink } from 'react-router'
import Icon, { type IconName } from '../shared/Icon'

// 메뉴의 순서와 이름은 여기서만 바꾼다. 배치는 아직 정하지 않아 임시 순서다(확정 필요).
const LINKS: { to: string; label: string; icon: IconName }[] = [
  { to: '/', label: '홈', icon: 'home' },
  { to: '/subscriptions', label: '구독', icon: 'subscriptions' },
  { to: '/live', label: '라이브', icon: 'live' },
  { to: '/library', label: '보관함', icon: 'library' },
  { to: '/settings', label: '설정', icon: 'settings' },
]

export default function MainNav() {
  return (
    <nav className="main-nav" aria-label="주 메뉴">
      <ul role="list">
        {LINKS.map(({ to, label, icon }) => (
          <li key={to}>
            {/* NavLink는 지금 화면의 메뉴에 aria-current="page"를 붙여 준다 */}
            <NavLink to={to}><Icon name={icon} /> {label}</NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
