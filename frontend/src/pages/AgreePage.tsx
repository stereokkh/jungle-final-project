import { useRef, useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { ApiError, failureText, finishLogin, USE_SAMPLE } from '../data/api'
import { mineOf } from '../data/mine'
import { SAMPLE_SESSION, startSession, type Session } from '../data/session'
import { agreedWith, TERMS, type Term } from '../data/terms'

const REQUIRED = TERMS.filter((term) => term.required)
const OPTIONAL = TERMS.filter((term) => !term.required)

type Coming = { service: string; keep: boolean; from?: string }

// 처음 로그인한 사람에게만 보여 주는 약관 동의. 로그인 화면을 거치지 않고 열면 로그인 화면으로 보낸다.
// 마치면 홈으로 간다. 영상이나 라이브를 보다가 가입한 사람만 보던 영상으로 돌려보낸다.
export default function AgreePage() {
  const { state } = useLocation()
  return state?.service ? <Agree {...(state as Coming)} /> : <Navigate to="/login" replace />
}

function Agree({ service, keep, from = '/' }: Coming) {
  const titleRef = usePage('약관 동의')
  const navigate = useNavigate()
  const { toast } = useApp()
  const [agreed, setAgreed] = useState<string[]>([])
  const [checked, setChecked] = useState(false) // 한 번이라도 [동의하고 시작하기]를 눌렀는지
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  const formRef = useRef<HTMLFormElement>(null)
  const missing = REQUIRED.filter(({ id }) => !agreed.includes(id))

  function toggle(id: string) {
    setAgreed(agreed.includes(id) ? agreed.filter((item) => item !== id) : [...agreed, id])
  }
  function toggleRequired() {
    const all = missing.length > 0
    setAgreed([...agreed.filter((id) => OPTIONAL.some((term) => term.id === id)), ...(all ? REQUIRED.map(({ id }) => id) : [])])
    announce(all ? `필수 ${REQUIRED.length}개에 모두 동의했습니다.` : `필수 ${REQUIRED.length}개의 동의를 풀었습니다.`)
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (sending) return
    setChecked(true)
    if (missing.length > 0) {
      // 빠뜨린 첫 항목으로 초점을 옮긴다. 까닭은 그 항목의 설명으로 함께 읽힌다.
      requestAnimationFrame(() => formRef.current?.querySelector<HTMLElement>(`#term-${missing[0].id}`)?.focus())
      return
    }
    let next: Session = SAMPLE_SESSION
    if (USE_SAMPLE) agreedWith.set([...agreedWith.get(), service])
    else {
      setSending(true)
      setProblem('')
      try {
        const { token, expires_at, user } = await finishLogin(agreed)
        next = { account: user.account, name: user.name, token, expiresAt: expires_at }
      } catch (error) {
        setSending(false)
        setProblem(error instanceof ApiError && error.status === 401 ? '로그인을 확인하는 시간이 지났습니다. 로그인 화면에서 처음부터 다시 해 주세요.' : failureText(error))
        return
      }
    }
    const mine = mineOf(next.account)
    mine.set({ ...mine.get(), noticeOptions: { ...mine.get().noticeOptions, news: agreed.includes('news') } })
    startSession(next, keep)
    toast('가입을 마치고 로그인했습니다.')
    navigate(/^\/(watch|live)\/./.test(from) ? from : '/', { replace: true })
  }

  const row = (term: Term) => {
    const wrong = checked && term.required && !agreed.includes(term.id)
    return (
      <li key={term.id} className="term">
        <label className="check">
          <input id={`term-${term.id}`} type="checkbox" checked={agreed.includes(term.id)} aria-required={term.required} aria-invalid={wrong || undefined}
            aria-describedby={`${wrong ? `wrong-${term.id} ` : ''}short-${term.id}`} onChange={() => toggle(term.id)} />
          <span><b>{term.name}</b> <em>{term.required ? '필수' : '선택'}</em></span>
        </label>
        <p id={`short-${term.id}`}>{term.short}</p>
        {wrong && <p id={`wrong-${term.id}`} className="form-error">꼭 필요한 항목입니다. 동의해야 로그인할 수 있습니다.</p>}
        {term.details.length > 0 && (
          <details>
            <summary>{term.name} 자세히 보기</summary>
            <p className="hint">시연용 초안입니다. 실제 내용은 확정 필요입니다.</p>
            <dl>{term.details.map(({ name, text }) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
          </details>
        )}
      </li>
    )
  }

  return (
    <form ref={formRef} className="login agree" noValidate onSubmit={submit}>
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1} aria-describedby="agree-note">약관 동의</h1>
      <p id="agree-note" className="sub">{service} 계정을 확인했습니다. 필수 {REQUIRED.length}개에 동의하면 로그인이 끝납니다. {USE_SAMPLE ? '시간 제한은 없습니다.' : '1시간 안에 마쳐 주세요.'}</p>
      <label className="check check-all">
        <input type="checkbox" checked={missing.length === 0} onChange={toggleRequired} />
        <span><b>필수 {REQUIRED.length}개 모두 동의</b></span>
      </label>
      <h2>필수</h2>
      <ul role="list">{REQUIRED.map(row)}</ul>
      <h2>선택</h2>
      <p className="hint">동의하지 않아도 모든 기능을 쓸 수 있습니다.</p>
      <ul role="list">{OPTIONAL.map(row)}</ul>
      <p role="status">{sending && '가입하고 있습니다.'}</p>
      {problem && <p role="alert" className="form-error">{problem} <Link to="/login" state={{ from }}>로그인 화면으로 가기</Link></p>}
      <div className="agree-end"><button type="submit" className="button primary" aria-disabled={sending}>동의하고 시작하기</button></div>
      <Link to={from} replace className="login-skip">로그인하지 않고 계속 보기</Link>
    </form>
  )
}
