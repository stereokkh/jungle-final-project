import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { ApiError, companyLoginUrl, failureText, fetchCompanies, finishLogin, USE_SAMPLE, type Company } from '../data/api'
import { BROWSER_SESSION, SAMPLE_SESSION, startSession } from '../data/session'
import { useViewer } from '../data/ViewerProvider'
import { enterWithEmail } from '../features/account/emailAccount'
import { Field, TermsList } from '../features/account/fields'

// 버튼의 색과 글은 각 회사의 로그인 버튼 안내를 따랐다. 실제로 연결할 때 회사가 주는 그림으로 바꾼다.
// 네이버는 초록 바탕에 흰 글자의 명암비가 낮아서(약 2.2:1) 흰 바탕에 초록 표시를 썼다(네이버 안내 확인 필요).
const SERVICES: { id: Company; name: string; label: string; className: string; symbol: ReactNode }[] = [
  { id: 'kakao', name: '카카오', label: '카카오 로그인', className: 'kakao', symbol: <path d="M12 4C7 4 3 7.1 3 11c0 2.5 1.7 4.7 4.2 5.9L6.3 20.3l3.9-2.5c.6.1 1.2.1 1.8.1 5 0 9-3.1 9-6.9S17 4 12 4z" fill="#000000" /> },
  { id: 'naver', name: '네이버', label: '네이버 로그인', className: 'naver', symbol: <><rect x="2" y="2" width="20" height="20" rx="3" fill="#03c75a" /><path d="M7 7h3.3l3.4 5V7H17v10h-3.3l-3.4-5v5H7z" fill="#ffffff" /></> },
  { id: 'google', name: 'Google', label: 'Google 계정으로 로그인', className: 'google', symbol: (
    <>
      <path fill="#4285f4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1z" />
      <path fill="#34a853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23z" />
      <path fill="#fbbc05" d="M5.84 14.09a6.6 6.6 0 0 1 0-4.18V7.07H2.18a11 11 0 0 0 0 9.86z" />
      <path fill="#ea4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15A11 11 0 0 0 2.18 7.07l3.66 2.84C6.71 7.31 9.14 5.38 12 5.38z" />
    </>
  ) },
]

// 회사 화면에 다녀오면 화면이 통째로 바뀌므로 돌아갈 곳을 이 탭에 적어 둔다
const FROM_KEY = 'audivia.login-from'
function readFrom() {
  try {
    return sessionStorage.getItem(FROM_KEY) ?? '/'
  } catch {
    return '/'
  }
}

export default function LoginPage() {
  const [params] = useSearchParams()
  const [already] = useState(useViewer().signedIn)
  const result = params.get('result') // 회사에서 돌아왔을 때 서버가 붙인다: done, cancelled, failed
  if (already) return <Navigate to="/" replace />
  return result === 'done' ? <Finish /> : <Choose result={result} />
}

function Choose({ result }: { result: string | null }) {
  const titleRef = usePage('로그인')
  const navigate = useNavigate()
  const { state } = useLocation()
  const from: string = state?.from ?? (result ? readFrom() : '/')
  // 서버에 키를 넣은 회사. 하나도 없으면 예시 계정으로 들어간다.
  const [companies, setCompanies] = useState<Company[] | undefined>(USE_SAMPLE ? [] : undefined)
  const [problem, setProblem] = useState(result === 'failed' ? '로그인하지 못했습니다. 다시 시도해 주세요.' : '')
  const { toast } = useApp()

  useEffect(() => {
    if (USE_SAMPLE) return
    fetchCompanies().then(setCompanies, (error) => {
      if (error instanceof ApiError && [404, 405].includes(error.status)) setCompanies([]) // 회사 로그인이 없거나 꺼 둔 서버
      else setProblem(failureText(error))
    })
  }, [])

  function enter(id: Company, name: string) {
    if (companies?.length) {
      try {
        sessionStorage.setItem(FROM_KEY, from)
      } catch {
        // 저장이 막힌 브라우저에서는 홈으로 돌아온다
      }
      location.href = companyLoginUrl(id)
      return
    }
    startSession(USE_SAMPLE ? SAMPLE_SESSION : BROWSER_SESSION, false) // 회사 로그인이 꺼진 서버에서는 이 브라우저에만 저장하는 계정으로 들어간다
    toast(`예시 계정으로 로그인했습니다. ${name} 연결은 준비 중입니다.`)
    navigate(from, { replace: true })
  }

  return (
    <div className="login">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      <p className="sub">카카오, 네이버, Google 계정이나 이메일로 로그인합니다.</p>
      {result === 'cancelled' && <p role="status" className="box">로그인을 취소했습니다.</p>}
      {problem && <p role="alert" className="box">{problem}</p>}
      {!companies && !problem && <p role="status">로그인 방법을 불러오고 있습니다.</p>}
      <ul role="list">
        {companies && SERVICES.filter(({ id }) => companies.length === 0 || companies.includes(id)).map(({ id, name, label, className, symbol }) => (
          <li key={name}>
            <button type="button" className={`login-button ${className}`} onClick={() => enter(id, name)}>
              <svg viewBox="0 0 24 24" aria-hidden="true">{symbol}</svg><span>{label}</span>
            </button>
          </li>
        ))}
      </ul>
      <EmailLogin from={from} />
      <p className="login-more">처음이신가요? <Link to="/signup" state={{ from }} className="login-skip">이메일로 회원가입</Link></p>
      <Link to={from} className="login-skip">로그인하지 않고 둘러보기</Link>
      <p className="hint">시각 지원과 청각 지원은 로그인하지 않아도 모두 쓸 수 있습니다.</p>
    </div>
  )
}

// 이메일로 가입한 사람의 로그인(#248). 어느 칸이 틀렸는지 알려 주지 않는다. 가입한 이메일인지 남이 알 수 없게 하려는 것이다.
function EmailLogin({ from }: { from: string }) {
  const navigate = useNavigate()
  const { toast } = useApp()
  const [problem, setProblem] = useState('')
  const [empty, setEmpty] = useState<'email' | 'password' | null>(null)
  const [sending, setSending] = useState(false)
  const emailRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sending) return
    const email = emailRef.current!.value.trim()
    const password = passwordRef.current!.value
    setProblem('')
    if (!email || !password) {
      setEmpty(email ? 'password' : 'email')
      return (email ? passwordRef : emailRef).current?.focus()
    }
    setEmpty(null)
    setSending(true)
    try {
      const session = await enterWithEmail(email, password)
      startSession(session, true)
      toast(`로그인했습니다. ${session.name}님, 반갑습니다.`)
      navigate(from, { replace: true })
    } catch (error) {
      setSending(false)
      const status = error instanceof ApiError ? error.status : 0
      setProblem(status === 401
        ? '이메일 또는 비밀번호가 맞지 않습니다.'
        : [404, 405].includes(status) ? '아직 이메일로 로그인할 수 없습니다. 카카오, 네이버, Google 계정으로 로그인해 주세요.' : failureText(error))
      passwordRef.current?.focus()
    }
  }

  return (
    <form className="email-login" noValidate onSubmit={submit} aria-labelledby="email-login-title">
      <h2 id="email-login-title" className="divider">또는 이메일로 로그인</h2>
      <Field ref={emailRef} id="login-email" label="이메일" type="email" autoComplete="email" inputMode="email" error={empty === 'email' ? '이메일을 입력해 주세요.' : undefined} onChange={() => setEmpty(null)} />
      <Field ref={passwordRef} id="login-password" label="비밀번호" type="password" autoComplete="current-password" error={empty === 'password' ? '비밀번호를 입력해 주세요.' : undefined} onChange={() => setEmpty(null)} />
      {problem && <p role="alert" className="box">{problem}</p>}
      <button type="submit" className="button primary" aria-disabled={sending || undefined}>{sending ? '로그인하는 중' : '이메일로 로그인'}</button>
    </form>
  )
}

// 회사에서 로그인을 마치고 돌아왔을 때. 토큰을 받고 보던 화면으로 간다. 처음 온 사람은 약관 동의를 먼저 받는다.
function Finish() {
  const titleRef = usePage('로그인')
  const navigate = useNavigate()
  const { toast } = useApp()
  const [step, setStep] = useState<'wait' | 'agree'>('wait')
  const [problem, setProblem] = useState('')
  const sending = useRef(false) // 한 번만 쓸 수 있는 확인이라 두 번 보내지 않는다

  async function finish(agreed: string[]) {
    if (sending.current) return
    sending.current = true
    setProblem('')
    try {
      const { token, expires_at, user } = await finishLogin(agreed)
      startSession({ account: user.account, name: user.name, token, expiresAt: expires_at }, true) // 로그인은 토큰이 끝날 때(7일)까지 남는다
      toast('로그인했습니다.')
      navigate(readFrom(), { replace: true })
    } catch (error) {
      sending.current = false
      const status = error instanceof ApiError ? error.status : 0
      if (status === 409) setStep('agree')
      else setProblem(status === 401 ? '로그인을 확인하는 시간이 지났습니다. 처음부터 다시 해 주세요.' : failureText(error))
    }
  }
  useEffect(() => { void finish([]) }, [])

  if (step === 'agree') return <Agree problem={problem} onAgree={(agreed) => void finish(agreed)} />
  return (
    <div className="login">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      {problem ? <p role="alert" className="box">{problem}</p> : <p role="status">로그인하고 있습니다.</p>}
      {problem && <Link to="/login" state={{ from: readFrom() }} replace className="login-skip">다시 로그인하기</Link>}
    </div>
  )
}

function Agree({ problem, onAgree }: { problem: string; onAgree: (agreed: string[]) => void }) {
  const titleRef = usePage('약관 동의')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onAgree(new FormData(event.currentTarget).getAll('agreed') as string[])
  }
  // 필수 항목을 빠뜨리면 브라우저가 그 항목으로 초점을 옮기고 알려 준다(required)
  return (
    <form className="login agree" onSubmit={submit}>
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>약관 동의</h1>
      <p className="sub">처음 오셨습니다. 필수 항목에 동의하면 로그인이 끝납니다. 1시간 안에 마쳐 주세요.</p>
      <TermsList />
      {problem && <p role="alert" className="box">{problem}</p>}
      <button type="submit" className="button primary">동의하고 시작하기</button>
      <Link to={readFrom()} replace className="login-skip">로그인하지 않고 둘러보기</Link>
    </form>
  )
}
