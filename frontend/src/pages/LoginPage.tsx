import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { ApiError, companyLoginUrl, failureText, fetchCompanies, finishLogin, logIn, USE_SAMPLE, type Company } from '../data/api'
import { BROWSER_SESSION, readTrip, SAMPLE_SESSION, saveTrip, startSession } from '../data/session'
import { agreedWith } from '../data/terms'
import { useViewer } from '../data/ViewerProvider'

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

// 서버가 준비해 둔 체험 계정(I6). 비밀번호가 없다.
const DEMOS = [1, 2, 3, 4, 5]

export default function LoginPage() {
  const titleRef = usePage('로그인')
  const { state } = useLocation()
  const [keep, setKeep] = useState(true)
  const from: string = state?.from ?? '/'
  const [already] = useState(useViewer().signedIn)
  const [params] = useSearchParams()
  if (already) return <Navigate to={from} replace /> // 로그인한 채로 이 주소를 열었을 때
  if (params.get('result') === 'done') return <Finish />
  return (
    <div className="login">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      {USE_SAMPLE ? <SampleCompanies keep={keep} from={from} /> : <Companies keep={keep} from={from} result={params.get('result')} />}
      <label className="check">
        <input type="checkbox" checked={keep} aria-describedby="keep-note" onChange={() => setKeep(!keep)} />
        <span>이 기기에서 로그인 유지</span>
      </label>
      <p id="keep-note" className="hint">함께 쓰는 기기라면 꺼 주세요.</p>
      <Link to={from} replace className="login-skip">로그인하지 않고 계속 보기</Link>
      <p className="hint">시각 지원, 해설, 자막은 로그인하지 않아도 모두 쓸 수 있습니다.</p>
    </div>
  )
}

type Props = { keep: boolean; from: string }

// 회사 로그인을 흉내 내는 예시. 진짜로는 같은 창이 고른 회사의 화면으로 바뀌었다가 돌아온다.
// 서버가 없으므로 그 화면을 건너뛰고, 처음 온 사람만 약관 동의를 거친다.
function SampleCompanies({ keep, from }: Props) {
  const navigate = useNavigate()
  const { toast } = useApp()
  function enter(name: string) {
    if (!agreedWith.get().includes(name)) {
      toast(`시연용이라 ${name} 화면은 건너뛰었습니다.`)
      navigate('/login/agree', { replace: true, state: { service: name, keep, from } })
      return
    }
    startSession(SAMPLE_SESSION, keep)
    toast('로그인했습니다.')
    navigate(from, { replace: true })
  }
  return <CompanyButtons shown={SERVICES} onPick={({ name }) => enter(name)} />
}

function CompanyButtons({ shown, onPick }: { shown: typeof SERVICES; onPick: (service: typeof SERVICES[number]) => void }) {
  return (
    <>
      <p className="sub">쓰던 계정으로 바로 시작합니다. 고른 회사의 화면으로 바뀌었다가 로그인하면 돌아옵니다.</p>
      <ul role="list">
        {shown.map((service) => (
          <li key={service.id}>
            <button type="button" className={`login-button ${service.className}`} onClick={() => onPick(service)}>
              <svg viewBox="0 0 24 24" aria-hidden="true">{service.symbol}</svg><span>{service.label}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

// 서버에 키를 넣은 회사만 보여 준다. 하나도 없으면 체험 계정으로 들어간다.
function Companies({ keep, from, result }: Props & { result: string | null }) {
  const [companies, setCompanies] = useState<Company[]>()
  useEffect(() => {
    fetchCompanies().then(setCompanies, () => setCompanies([]))
  }, [])
  if (!companies) return <p role="status">로그인 방법을 불러오고 있습니다.</p>
  if (companies.length === 0) return <Demos keep={keep} from={from} />
  return (
    <>
      {result === 'cancelled' && <p role="status" className="box">로그인을 취소했습니다.</p>}
      {result === 'failed' && <p role="alert" className="form-error">로그인하지 못했습니다. 다시 시도해 주세요.</p>}
      <CompanyButtons shown={SERVICES.filter(({ id }) => companies.includes(id))} onPick={({ id, name }) => {
        saveTrip({ service: name, keep, from: result ? readTrip().from : from }) // 실패하고 돌아왔으면 처음에 보던 화면을 이어서 쓴다
        location.href = companyLoginUrl(id)
      }} />
    </>
  )
}

// 회사에서 로그인을 마치고 돌아왔을 때. 토큰을 받고 보던 화면으로 간다. 처음 온 사람은 약관 동의로 간다.
function Finish() {
  const titleRef = usePage('로그인')
  const navigate = useNavigate()
  const { toast } = useApp()
  const [problem, setProblem] = useState('')
  const started = useRef(false) // 한 번만 쓸 수 있는 확인이라 두 번 부르지 않는다

  useEffect(() => {
    if (started.current) return
    started.current = true
    const trip = readTrip()
    finishLogin([]).then(({ token, expires_at, user }) => {
      startSession({ account: user.account, name: user.name, token, expiresAt: expires_at }, trip.keep)
      toast('로그인했습니다.')
      navigate(trip.from, { replace: true })
    }, (error) => {
      if (error instanceof ApiError && error.status === 409) navigate('/login/agree', { replace: true, state: trip })
      else setProblem(error instanceof ApiError && error.status === 401 ? '로그인을 확인하는 시간이 지났습니다. 처음부터 다시 해 주세요.' : failureText(error))
    })
  }, [navigate, toast])

  return (
    <div className="login">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>로그인</h1>
      {problem ? (
        <>
          <p role="alert" className="form-error">{problem}</p>
          <Link to="/login" state={{ from: readTrip().from }} replace className="button primary">다시 로그인하기</Link>
        </>
      ) : <p role="status">로그인하고 있습니다.</p>}
    </div>
  )
}

// 회사 로그인을 켜지 않은 서버에서는 체험 계정으로 들어간다.
function Demos({ keep, from }: Props) {
  const navigate = useNavigate()
  const { toast } = useApp()
  const [entering, setEntering] = useState(false)
  const [problem, setProblem] = useState('')
  const [closed, setClosed] = useState(false) // 서버가 로그인을 꺼 둔 때(404)
  const browserRef = useRef<HTMLButtonElement>(null)

  function finish(name: string) {
    toast(`${name}으로 로그인했습니다.`)
    navigate(from, { replace: true })
  }
  async function enter(account: string) {
    if (entering) return
    setEntering(true)
    setProblem('')
    try {
      const { token, expires_at, user } = await logIn(account)
      const name = `${user.name} 계정`
      startSession({ account: user.account, name, token, expiresAt: expires_at }, keep)
      finish(name)
    } catch (error) {
      setEntering(false)
      if (error instanceof ApiError && error.status === 404) {
        setClosed(true)
        requestAnimationFrame(() => browserRef.current?.focus()) // 누른 버튼이 사라진다
      } else setProblem(failureText(error))
    }
  }

  if (closed) {
    return (
      <>
        <p id="login-closed" className="sub">지금은 서버의 로그인이 꺼져 있습니다. 대신 이 브라우저에만 저장하면서 구독, 재생목록, 시청 기록을 쓸 수 있습니다. 다른 기기에서는 보이지 않습니다.</p>
        <button ref={browserRef} type="button" className="login-button" aria-describedby="login-closed" onClick={() => { startSession(BROWSER_SESSION, keep); finish(BROWSER_SESSION.name) }}>이 브라우저에서만 쓰기</button>
      </>
    )
  }
  return (
    <>
      <p className="sub">비밀번호 없이 체험 계정 하나를 골라 들어갑니다.</p>
      <p id="demo-note" className="box">같은 체험 계정을 고른 사람끼리는 시청 기록이 함께 보입니다. 구독, 재생목록, 댓글은 이 브라우저에만 저장됩니다.</p>
      <ul role="list">
        {DEMOS.map((number) => (
          <li key={number}><button type="button" className="login-button" aria-describedby="demo-note" aria-disabled={entering} onClick={() => void enter(`demo${number}`)}>체험 계정 {number}</button></li>
        ))}
      </ul>
      <p role="status">{entering && '로그인하고 있습니다.'}</p>
      {problem && <p role="alert" className="form-error">{problem}</p>}
    </>
  )
}
