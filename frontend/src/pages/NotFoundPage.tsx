import { Link } from 'react-router'
import { usePage } from '../a11y/usePage'

export default function NotFoundPage({ title = '없는 화면', text = '주소가 바뀌었거나 지워졌습니다.' }: { title?: string; text?: string }) {
  const titleRef = usePage(title)
  return (
    <div className="page">
      <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
      <p>{text}</p>
      <p><Link to="/" className="button primary">홈으로 이동</Link></p>
    </div>
  )
}
