import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { USE_SAMPLE } from '../data/api'
import { BROWSER_SESSION, SAMPLE_SESSION, startSession } from '../data/session'

// 버튼의 색과 글은 각 회사의 로그인 버튼 안내를 따랐다. 실제로 연결할 때 회사가 주는 그림으로 바꾼다.
// 네이버는 초록 바탕에 흰 글자의 명암비가 낮아서(약 2.2:1) 흰 바탕에 초록 표시를 썼다(네이버 안내 확인 필요).
const SERVICES: { name: string; label: string; className: string; symbol: ReactNode }[] = [
  { name: '카카오', label: '카카오 로그인', className: 'kakao', symbol: <path d="M12 4C7 4 3 7.1 3 11c0 2.5 1.7 4.7 4.2 5.9L6.3 20.3l3.9-2.5c.6.1 1.2.1 1.8.1 5 0 9-3.1 9-6.9S17 4 12 4z" fill="#000000" /> },
  { name: '네이버', label: '네이버 로그인', className: 'naver', symbol: <><rect x="2" y="2" width="20" height="20" rx="3" fill="#03c75a" /><path d="M7 7h3.3l3.4 5V7H17v10h-3.3l-3.4-5v5H7z" fill="#ffffff" /></> },
  { name: 'Google', label: 'Google 계정으로 로그인', className: 'google', symbol: (
    <>
      <path fill="#4285f4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1z" />
      <path fill="#34a853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23z" />
      <path fill="#fbbc05" d="M5.84 14.09a6.6 6.6 0 0 1 0-4.18V7.07H2.18a11 11 0 0 0 0 9.86z" />
      <path fill="#ea4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15A11 11 0 0 0 2.18 7.07l3.66 2.84C6.71 7.31 9.14 5.38 12 5.38z" />
    </>
  ) },
]

export default function LoginPage() {
  const titleRef = usePage('로그인')
  const navigate = useNavigate()
  const { state } = useLocation()
  const { toast } = useApp()

  // 로그인 API(#83)가 생기기 전까지는 누르면 예시 계정으로 들어간다
  function enter(name: string) {
    startSession(USE_SAMPLE ? SAMPLE_SESSION : BROWSER_SESSION, false)
    toast(`예시 계정으로 로그인했습니다. ${name} 연결은 준비 중입니다.`)
    navigate(state?.from ?? '/', { replace: true })
  }

  return (
    <div className="login">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      <p className="sub">쓰던 계정으로 바로 시작합니다. 비밀번호를 새로 만들지 않습니다.</p>
      <ul role="list">
        {SERVICES.map(({ name, label, className, symbol }) => (
          <li key={name}>
            <button type="button" className={`login-button ${className}`} onClick={() => enter(name)}>
              <svg viewBox="0 0 24 24" aria-hidden="true">{symbol}</svg><span>{label}</span>
            </button>
          </li>
        ))}
      </ul>
      <Link to={state?.from ?? '/'} className="login-skip">로그인하지 않고 둘러보기</Link>
      <p className="hint">시각 지원과 청각 지원은 로그인하지 않아도 모두 쓸 수 있습니다.</p>
    </div>
  )
}
