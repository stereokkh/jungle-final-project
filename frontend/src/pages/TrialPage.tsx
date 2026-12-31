import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { failureText, logOut } from '../data/api'
import { session, startSession } from '../data/session'
import { enterTrial, TRIALS } from '../features/account/idAccount'

// 가입하지 않고 체험 계정으로 시작하는 화면(#100). 안내장이나 QR 코드에서 바로 열 수 있게 주소(/trial)가 따로 있다.
// 체험 계정은 여러 사람이 함께 쓴다. 무엇이 함께 보이는지 시작하기 전에 알린다(docs/interfaces/search.md의 로그인).
export default function TrialPage() {
  const titleRef = usePage('체험 계정으로 시작')
  const navigate = useNavigate()
  const { state } = useLocation()
  const from: string = state?.from ?? '/'
  const { toast } = useApp()
  const now = session.use()
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')

  async function start(number: number) {
    if (sending) return
    setSending(true)
    setProblem('')
    try {
      const next = await enterTrial(number)
      if (now?.token) logOut(now.token).catch(() => {}) // 쓰던 계정은 이 기기에서 로그아웃한다
      startSession(next, false) // 여럿이 쓰는 기기일 수 있어서 탭을 닫으면 로그아웃한다
      toast(`체험 계정으로 시작했습니다. 계정 이름은 ${next.name}입니다.`)
      navigate(from, { replace: true })
    } catch (error) {
      setSending(false)
      setProblem(`체험 계정으로 시작하지 못했습니다. ${failureText(error)}`)
    }
  }

  return (
    <div className="login trial">
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>체험 계정으로 시작</h1>
      <p className="sub">가입하지 않고 바로 써 볼 수 있습니다.</p>
      <ul role="list" className="trial-notes">
        <li>체험 계정 {TRIALS.length}개를 여러 사람이 함께 씁니다. 같은 계정을 쓰는 사람끼리 시청 기록, 구독, 좋아요가 함께 보입니다.</li>
        <li>댓글과 채팅은 모두에게 보입니다. 이름이나 연락처는 적지 마세요.</li>
        <li>영상 올리기와 방송은 할 수 없습니다. 이 탭을 닫으면 로그아웃됩니다.</li>
      </ul>
      {now && <p className="box">지금 로그인한 계정은 {now.name}입니다. 시작하면 로그아웃하고 체험 계정으로 바꿉니다.</p>}
      {problem && <p role="alert" className="box">{problem}</p>}
      {/* 한 계정에 몰리지 않게 하나를 골라 준다 */}
      <button type="button" className="button primary trial-start" aria-disabled={sending || undefined} onClick={() => void start(TRIALS[Math.floor(Math.random() * TRIALS.length)])}>{sending ? '시작하는 중' : '바로 시작'}</button>
      <h2 id="trial-number">안내받은 번호가 있으면 골라 주세요</h2>
      <div className="trial-numbers" role="group" aria-labelledby="trial-number">
        {TRIALS.map((number) => <button key={number} type="button" className="button outline" aria-disabled={sending || undefined} onClick={() => void start(number)}>체험 {number}</button>)}
      </div>
      <p className="login-more">내 계정을 만들려면 <Link to="/signup" state={{ from }} className="login-skip">아이디로 회원가입</Link></p>
    </div>
  )
}
