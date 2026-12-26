import { Link, useLocation } from 'react-router'
import { usePage } from '../a11y/usePage'
import Icon, { type IconName } from '../shared/Icon'

// 로그인하지 않고 구독이나 내 페이지를 열었을 때
export default function LoginNeeded({ name, icon, title, text }: { name: string; icon: IconName; title: string; text: string }) {
  const titleRef = usePage(name)
  const { pathname } = useLocation()
  return (
    <div className="login-needed">
      <Icon name={icon} />
      <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
      <p>{text}</p>
      <Link to="/login" state={{ from: pathname }} className="button outline"><Icon name="person" />로그인</Link>
    </div>
  )
}
