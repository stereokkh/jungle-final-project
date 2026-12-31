import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, Route, Routes, useNavigate } from 'react-router'
import { useSupport } from '../a11y/support'
import { AdminContext, messageOf, request } from './api.js'
import { Costs, VideoCosts } from './Costs.jsx'
import Dashboard from './Dashboard.jsx'
import Home from './Home.jsx'
import Reports from './Reports.jsx'
import { Button, Chips, Dialog } from './ui.jsx'
import Users from './Users.jsx'
import { Videos, Work } from './Videos.jsx'

const TOKEN = 'admin-token'
const VIEWER = './' // 시청 화면(index.html)

function Accessibility({ onClose }) {
  const { support, setTextSize, change } = useSupport()
  const onOff = (name, label) => (
    <div className="setting"><span>{label}</span><Chips label={label} value={support[name]} choices={[[false, '끄기'], [true, '켜기']]} onChange={(on) => change({ [name]: on })} /></div>
  )
  return (
    <Dialog title="접근성 설정" onClose={onClose}>
      {(close) => (
        <>
          <p>바꾸면 바로 적용되고 이 기기에 저장됩니다. 시청 화면에도 함께 적용됩니다.</p>
          <div className="setting"><span>글자 크기</span><Chips label="글자 크기" value={support.textSize} choices={[[1, '보통'], [2, '크게'], [3, '아주 크게']]} onChange={setTextSize} /></div>
          {onOff('highContrast', '고대비')}
          {onOff('lessMotion', '움직임 줄이기')}
          <div className="actions"><Button look="primary" onClick={close}>닫기</Button></div>
        </>
      )}
    </Dialog>
  )
}

function TopBar({ children }) {
  const [open, setOpen] = useState(false)
  // 바로가기는 주소(#)를 바꾸면 다른 화면으로 가서, 초점만 옮겨요.
  const skip = (event) => { event.preventDefault(); document.querySelector('main').focus() }
  return (
    <>
      <a href="#main" className="skip" onClick={skip}>본문 바로가기</a>
      <header className="top">
        <strong>Audivia 관리자</strong>
        <Button look="line" onClick={() => setOpen(true)}>접근성</Button>
        {children}
      </header>
      {open && <Accessibility onClose={() => setOpen(false)} />}
    </>
  )
}

// 로그인 화면과 "관리자가 아닐 때" 화면. 바뀌면 초점을 제목으로 옮겨요.
function Center({ title, children }) {
  const heading = useRef(null)
  const { moved } = CENTER
  useEffect(() => {
    document.title = `${title} - Audivia 관리자`
    if (moved.current) heading.current.focus()
    moved.current = true
  }, [title, moved])
  return (
    <>
      <TopBar />
      <main className="center" tabIndex={-1}><div className="card"><h1 ref={heading} tabIndex={-1}>{title}</h1>{children}</div></main>
    </>
  )
}
const CENTER = { moved: { current: false } }

function Login({ notice, onLogin }) {
  const [error, setError] = useState(notice)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const { account, password } = event.currentTarget.elements
    setBusy(true)
    setError('') // 비웠다가 넣어야 같은 오류도 다시 읽혀요
    try {
      onLogin(await request('/login', { body: { account: account.value.trim(), password: password.value } }))
    } catch (failure) {
      // 422는 아이디로 쓸 수 없는 글자를 넣은 것이에요
      setError([401, 422].includes(failure.status) ? '아이디나 비밀번호가 맞지 않습니다. 다시 확인해 주세요.' : messageOf(failure))
      setBusy(false)
      password.focus()
    }
  }

  return (
    <Center title="관리자 로그인">
      <p>운영을 맡은 사람만 들어갈 수 있습니다.</p>
      <form onSubmit={submit}>
        <label>아이디<input name="account" autoComplete="username" autoCapitalize="none" placeholder="아이디를 입력해 주세요" required aria-describedby="login-error" /></label>
        <label>비밀번호<input name="password" type="password" autoComplete="current-password" placeholder="비밀번호를 입력해 주세요" required aria-describedby="login-error" /></label>
        <p role="alert" id="login-error" className="login-error">{error}</p>
        <Button look="primary" type="submit" aria-disabled={busy}>로그인</Button>
        <a className="btn plain" href={VIEWER}>시청 화면으로 돌아가기</a>
      </form>
    </Center>
  )
}

function Forbidden({ onLogin }) {
  return (
    <Center title="관리자만 볼 수 있는 화면입니다">
      <p>지금 로그인한 계정에는 관리자 권한이 없습니다. 관리자 계정으로 다시 로그인하거나 홈으로 돌아가 주세요.</p>
      <div className="actions start">
        <a className="btn primary" href={VIEWER}>홈으로</a>
        <Button onClick={onLogin}>다른 계정으로 로그인</Button>
      </div>
    </Center>
  )
}

const MENU = [
  { to: '/', name: '대시보드' },
  { to: '/costs', name: 'AI 비용' },
  { to: '/work', name: '영상 처리 현황', count: (o) => o.failed.videos, what: '실패' },
  { to: '/videos', name: '영상 관리' },
  { to: '/reports', name: '신고 관리', count: (o) => o.new_reports, what: '새 신고' },
  { to: '/users', name: '사용자 관리' },
  { to: '/status', name: '서비스 현황' },
]

function Inside({ token, onExit }) {
  const [overview, setOverview] = useState(null)
  const [overviewError, setOverviewError] = useState('')
  const moved = useRef(CENTER.moved.current) // 로그인하고 들어왔으면 제목으로 초점을 옮겨요
  const api = useCallback(async (path, options) => {
    try {
      return await request(path, { ...options, token })
    } catch (failure) {
      if (failure.status === 401) onExit(messageOf(failure))
      if (failure.status === 403 && !options?.method) onExit('', true)
      throw failure
    }
  }, [token, onExit])
  const refresh = useCallback(() => {
    api('/admin/overview').then((data) => { setOverview(data); setOverviewError('') }, (failure) => setOverviewError(messageOf(failure)))
  }, [api])
  useEffect(refresh, [refresh])
  useEffect(() => { CENTER.moved.current = true }, []) // 여기서 나가면 로그인 화면의 제목으로 초점을 옮겨요
  const value = useMemo(() => ({ api, overview, overviewError, refresh, moved }), [api, overview, overviewError, refresh])

  function logout() {
    request('/logout', { token, method: 'POST' }).catch(() => {}) // 실패해도 이 화면에서는 나가요
    onExit()
  }

  return (
    <AdminContext value={value}>
      <TopBar>
        <Button onClick={logout}>로그아웃</Button>
        <span className="me" aria-hidden="true">관</span>
      </TopBar>
      <div className="body">
        <nav className="side" aria-label="관리자 메뉴">
          {MENU.map(({ to, name, count, what }) => {
            const n = (overview && count?.(overview)) || 0
            return <NavLink key={to} to={to} end={to === '/'} onClick={refresh}>{name}{n > 0 && <b><span className="sr-only">, {what} </span>{n}</b>}</NavLink>
          })}
          <hr />
          <a className="quiet" href={VIEWER}>← 시청 화면으로</a>
        </nav>
        <main tabIndex={-1}>
          <Routes>
            <Route index element={<Home />} />
            <Route path="costs" element={<Costs />} />
            <Route path="costs/:id" element={<VideoCosts />} />
            <Route path="work" element={<Work />} />
            <Route path="videos" element={<Videos />} />
            <Route path="reports" element={<Reports />} />
            <Route path="users" element={<Users />} />
            <Route path="status" element={<Dashboard />} />
            <Route path="*" element={<Home />} />
          </Routes>
        </main>
      </div>
    </AdminContext>
  )
}

export default function App() {
  // 새로 고쳐도 로그인이 남아요. 탭을 닫으면 지워져요.
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN))
  const [forbidden, setForbidden] = useState(false)
  const [notice, setNotice] = useState('')
  const navigate = useNavigate()

  const exit = useCallback((text = '', notAdmin = false) => {
    sessionStorage.removeItem(TOKEN)
    setToken(null)
    setNotice(text)
    setForbidden(notAdmin)
  }, [])
  function enter({ token: next, user }) {
    if (!user.is_admin) {
      request('/logout', { token: next, method: 'POST' }).catch(() => {})
      return exit('', true)
    }
    sessionStorage.setItem(TOKEN, next)
    setToken(next)
  }

  if (forbidden) return <Forbidden onLogin={() => { setForbidden(false); navigate('/') }} />
  if (!token) return <Login notice={notice} onLogin={enter} />
  return <Inside token={token} onExit={exit} />
}
