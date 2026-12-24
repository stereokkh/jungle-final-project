import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'

export default function LoginPage() {
  const titleRef = usePage('로그인')
  const { soon } = useApp()
  return (
    <div className="login">
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      <button type="button" className="wide-button" onClick={() => soon('구글 로그인')}>구글로 계속하기</button>
      <button type="button" className="wide-button" onClick={() => soon('SNS 로그인')}>SNS 계정으로 계속하기</button>
      <p className="sub">비밀번호를 새로 만들지 않습니다.</p>
    </div>
  )
}
