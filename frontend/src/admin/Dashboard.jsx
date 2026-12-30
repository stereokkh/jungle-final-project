import { useCallback, useEffect, useRef, useState } from 'react'
import { announce } from '../a11y/announce'
import Chart from './Chart.jsx'
import Table from './Table.jsx'
import {
  JOBS, JOB_STATES, PARTS, amount, awsDollars, day, dayTime, dollars, megabytes, number, perMinute, percent, routeName, seconds, serviceName, time,
} from './format.js'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const TOKEN = 'admin-token'
const TARGETS = { all: '전체', main: '메인 서버', live: '라이브 서버' }
const PERIODS = { 1: '1시간', 24: '24시간', 168: '7일', 720: '30일' }
const FREE_GB = 100 // 영상 CloudFront 무료 요금제의 한 달 전송량
const MESSAGES = {
  0: '서버에 연결하지 못했습니다.',
  401: '로그인한 지 오래됐습니다. 다시 로그인해 주세요.',
  403: '관리자만 볼 수 있습니다.',
}
const messageOf = ({ status }) => MESSAGES[status] ?? '잠시 문제가 생겼습니다.'

async function request(path, options) {
  const res = await fetch(`${API}/api/v1${path}`, options).catch(() => null)
  if (!res?.ok) throw Object.assign(new Error('요청 실패'), { status: res?.status ?? 0 })
  return res.json()
}

function Login({ notice, onLogin }) {
  const [error, setError] = useState(notice)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const input = event.currentTarget.elements.password
    setBusy(true)
    setError('') // 비웠다가 넣어야 같은 오류도 다시 읽혀요
    try {
      const { token } = await request('/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account: 'admin', password: input.value }),
      })
      onLogin(token)
    } catch (failure) {
      setError(failure.status === 401 ? '비밀번호가 틀렸습니다.' : messageOf(failure))
      setBusy(false)
      input.focus()
    }
  }

  return (
    <main>
      <h1 tabIndex={-1}>서비스 현황 로그인</h1>
      <p role="alert" id="login-error">{error}</p>
      <form onSubmit={submit}>
        <input type="hidden" name="username" value="admin" autoComplete="username" />
        <label htmlFor="password">관리자 비밀번호</label>
        <input id="password" name="password" type="password" autoComplete="current-password" required aria-describedby="login-error" />
        <button aria-disabled={busy}>로그인</button>
      </form>
    </main>
  )
}

const videoGb = (aws) => (aws?.data?.traffic.video_bytesdownloaded ?? 0) / 1e9

function Card({ to, name, value, children }) {
  return (
    <a className="card" href={`#${to}`}>
      <span>{name}</span>
      <strong>{value}</strong>
      <small>{children}</small>
    </a>
  )
}

function Meter({ name, value, note }) {
  return (
    <div className="meter" data-high={value >= 80 || undefined}>
      <span>{name}</span>
      <strong>{value === null ? '모름' : `${value}%`}</strong>
      <div aria-hidden="true"><i style={{ width: `${Math.min(value ?? 0, 100)}%` }} /></div>
      {note && <small>{note}</small>}
    </div>
  )
}

const ROUTE_COLUMNS = [
  { name: '기능', value: (r) => routeName(r.route), show: (r) => <>{routeName(r.route)}{routeName(r.route) !== r.route && <small>{r.route}</small>}</> },
  { name: '호출', value: (r) => r.calls, show: (r) => `${number(r.calls)}번` },
  { name: '서버 오류', value: (r) => r.errors, show: (r) => (r.errors ? `${number(r.errors)}번 (${percent(r.errors, r.calls)})` : '-') },
  { name: '거절한 요청', value: (r) => r.rejected, show: (r) => (r.rejected ? `${number(r.rejected)}번` : '-') },
  { name: '응답 시간', value: (r) => r.p95_ms, show: (r) => seconds(r.p95_ms) },
]
const REASONS = { 400: '잘못된 요청', 401: '로그인 필요', 403: '권한 없음', 404: '없는 주소나 자료', 405: '잘못된 방법', 422: '잘못된 값', 500: '서버 오류', 503: '서버 준비 안 됨' }
const PROBLEM_COLUMNS = [
  { name: '기능', value: (p) => routeName(p.route) },
  { name: '종류', value: (p) => p.status, show: (p) => `${p.status} ${REASONS[p.status] ?? ''}` },
  { name: '횟수', value: (p) => p.calls, show: (p) => `${number(p.calls)}번` },
  { name: '마지막', value: (p) => p.last_at, show: (p) => dayTime(p.last_at) },
]
const AI_COLUMNS = [
  { name: '쓰는 곳', value: (a) => PARTS[a.part], show: (a) => <>{PARTS[a.part]}<small>{a.provider === 'self' ? '우리 서버' : a.provider} · {a.model}</small></> },
  { name: '비용', value: (a) => a.cost_usd, show: (a) => <>{dollars(a.cost_usd)}{a.unknown_calls > 0 && <small>모름 {number(a.unknown_calls)}번</small>}</> },
  { name: '호출', value: (a) => a.calls, show: (a) => `${number(a.calls)}번` },
  { name: '실패', value: (a) => a.failed, show: (a) => (a.failed ? `${number(a.failed)}번` : '-') },
  { name: '한 번에', value: (a) => a.cost_usd / a.calls, show: (a) => (a.cost_usd === null || a.unknown_calls ? '-' : dollars(a.cost_usd / a.calls)) },
  { name: '넣은 양', value: (a) => a.input_amount, show: (a) => amount(a.input_amount, a.unit) },
  { name: '받은 양', value: (a) => a.output_amount, show: (a) => (a.output_amount ? amount(a.output_amount, a.unit) : '-') },
]
const partCost = (video, part) => video.parts.find((p) => p.part === part)
const VIDEO_COLUMNS = [
  { name: '영상', value: (v) => v.title ?? v.video_id ?? '영상과 상관없는 호출' },
  { name: '합계', value: (v) => v.cost_usd && Number(v.cost_usd), show: (v) => <>{dollars(v.cost_usd)}<small>{number(v.calls)}번</small></> },
  ...Object.entries(PARTS).map(([part, name]) => ({
    name,
    value: (v) => Number(partCost(v, part)?.cost_usd ?? 0),
    show: (v) => (partCost(v, part) ? dollars(partCost(v, part).cost_usd) : '-'),
  })),
]
const SERVICE_COLUMNS = [
  { name: '서비스', value: (s) => serviceName(s.name) },
  { name: '이번 달', value: (s) => Number(s.usd), show: (s) => awsDollars(s.usd) },
]
const JOB_COLUMNS = [
  { name: '작업', value: (j) => JOBS[j.type] },
  { name: '상태', value: (j) => JOB_STATES[j.status] },
  { name: '개수', value: (j) => j.count, show: (j) => `${number(j.count)}개` },
]

function Aws({ aws }) {
  if (!aws?.data) {
    return (
      <p className="empty">
        {!aws ? '불러오는 중입니다.' : 'AWS 비용을 아직 받지 못했습니다. 서버에 권한이 있는지 확인해 주세요. 한 시간 뒤에 다시 시도합니다.'}
      </p>
    )
  }
  const { month_usd, credit_usd, days, services, traffic } = aws.data
  const pay = Number(month_usd) + Number(credit_usd)
  return (
    <>
      <p className="note">영상 전송량은 1시간마다, 비용은 하루에 한 번 받습니다. 비용은 {dayTime(aws.fetched_at)}에 받은 값이고, AWS가 비용을 늦게 알려 줘서 최근 하루 이틀은 적게 보일 수 있습니다.</p>
      <dl className="facts">
        <div><dt>이번 달 쓴 금액</dt><dd>{awsDollars(month_usd)}</dd></div>
        <div><dt>크레딧으로 깎인 금액</dt><dd>{awsDollars(credit_usd)}</dd></div>
        <div><dt>실제로 낼 금액</dt><dd>{awsDollars(Math.abs(pay) < 0.005 ? 0 : pay)}</dd></div>
        <div><dt>가장 많이 쓴 날</dt><dd>{(([top]) => (top ? `${awsDollars(top.usd)} (${day(top.day)})` : '-'))([...days].sort((a, b) => b.usd - a.usd))}</dd></div>
      </dl>
      <div className="meters">
        <Meter name="이번 달 영상 전송량" value={Math.round((videoGb(aws) / FREE_GB) * 100)} note={`${videoGb(aws).toFixed(1)}GB / 무료 ${FREE_GB}GB · 요청 ${number(traffic.video_requests ?? 0)}번`} />
      </div>
      <Table caption="AWS 서비스별 이번 달 비용" columns={SERVICE_COLUMNS} rows={services} empty="이번 달에 쓴 금액이 없습니다." />
    </>
  )
}

function Server({ name, now }) {
  if (!now?.running) {
    return (
      <div className="server">
        <h3>{name} <small>⚫ {now ? `꺼져 있음 · 마지막 신호 ${dayTime(now.at)}` : '기록이 없습니다'}</small></h3>
        {name === TARGETS.live && <p className="empty">방송할 때만 켭니다. 꺼져 있으면 메인 서버가 방송을 받습니다.</p>}
      </div>
    )
  }
  return (
    <div className="server">
      <h3>{name} <small>🟢 켜져 있음</small></h3>
      <div className="meters">
        <Meter name="CPU" value={now.cpu} />
        <Meter name="메모리" value={now.memory} />
        <Meter name="디스크" value={now.disk} />
      </div>
      <dl className="facts">
        <div><dt>받는 방송</dt><dd>{number(now.broadcasts)}개</dd></div>
        <div><dt>1분 동안 보낸 양</dt><dd>{megabytes(now.sent_bytes)}</dd></div>
        <div><dt>서버를 켠 시각</dt><dd>{dayTime(now.booted_at)}</dd></div>
      </dl>
    </div>
  )
}

export default function Dashboard() {
  // 새로 고쳐도 로그인이 남아요. 탭을 닫으면 지워져요.
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN))
  const [hours, setHours] = useState(24)
  const [target, setTarget] = useState('all')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [aws, setAws] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [auto, setAuto] = useState(true)
  const latest = useRef(0)
  const opened = useRef(false)

  const logout = useCallback((notice = '') => {
    sessionStorage.removeItem(TOKEN)
    setToken(null)
    setData(null)
    setAws(null)
    setError(notice)
  }, [])

  // 직접 부른 것만 소리로 알려요. 30초마다 받는 것까지 읽으면 다른 말을 끊어요.
  const load = useCallback(async (quiet) => {
    const mine = ++latest.current
    const get = (path) => request(path, { headers: { Authorization: `Bearer ${token}` } })
    setBusy(true)
    if (!quiet) {
      setError('')
      announce('불러오는 중입니다.')
    }
    // AWS는 느릴 수 있어서 기다리지 않아요.
    get('/admin/aws').then(setAws, () => {})
    try {
      const stats = await get(`/admin/stats?hours=${hours}`)
      // 표와 카드의 숫자가 맞도록 같은 시각부터 세요.
      const costs = await get(`/admin/costs?size=10&page=${page}&since=${encodeURIComponent(stats.since)}`)
      if (mine !== latest.current) return // 그사이 기간을 바꿨으면 늦게 온 답은 버려요
      setData({ ...stats, costs, hours })
      setError('')
      if (!quiet) announce('현황을 불러왔습니다.')
    } catch (failure) {
      if (mine !== latest.current) return
      if (failure.status === 401) logout(messageOf(failure))
      else setError(messageOf(failure))
    }
    setBusy(false)
  }, [token, hours, page, logout])

  useEffect(() => {
    if (token) load()
  }, [token, load])

  useEffect(() => {
    if (!token || !auto) return
    // 보고 있을 때만 30초마다 새로 받아요.
    const timer = setInterval(() => document.hidden || load(true), 30_000)
    return () => clearInterval(timer)
  }, [token, auto, load])

  // 로그인하거나 로그아웃하면 누른 버튼이 사라져서, 초점을 새 화면의 제목으로 옮겨요.
  useEffect(() => {
    document.title = `서비스 현황${token ? '' : ' 로그인'} - 관리자`
    if (opened.current) document.querySelector('h1').focus()
    opened.current = true
  }, [token])

  if (!token) {
    return <Login notice={error} onLogin={(next) => { sessionStorage.setItem(TOKEN, next); setError(''); setToken(next) }} />
  }

  const problems = data?.problems.filter((p) => target === 'all' || p.server === target)
  const aiCost = data?.costs.total
  const { api, servers } = data ?? {}
  const now = servers?.[target]
  const [all, main, live] = Object.keys(TARGETS).map((key) => key === target)

  return (
    <main>
      <header>
        <h1 tabIndex={-1}>서비스 현황</h1>
        <button className="plain" onClick={() => logout()}>로그아웃</button>
      </header>
      <div className="toolbar">
        <div className="choices" role="group" aria-label="볼 서버">
          {Object.entries(TARGETS).map(([value, name]) => (
            <button key={value} aria-pressed={target === value} onClick={() => setTarget(value)}>{name}</button>
          ))}
        </div>
        <div className="choices" role="group" aria-label="기간">
          {Object.entries(PERIODS).map(([value, name]) => (
            <button key={value} aria-pressed={hours === Number(value)} onClick={() => { setHours(Number(value)); setPage(1) }}>{name}</button>
          ))}
        </div>
        <button className="plain" onClick={() => load()}>새로 고침</button>
        <div className="choices">
          <button aria-pressed={auto} onClick={() => setAuto(!auto)}>30초마다 자동</button>
        </div>
        {data && <small>{busy && data.hours !== hours ? '불러오는 중입니다.' : `${time(data.now, true)} 기준`}</small>}
      </div>
      <p role="alert">{error && `${error}${data ? ` 아래는 ${time(data.now, true)}에 받은 값입니다.` : ''}`}</p>
      {!data ? !error && <p>불러오는 중입니다.</p> : (
        <div className="content">
          <section className="state" data-bad={problems.length > 0 || undefined} aria-label="지금 상태">
            <strong>{problems.length ? `⚠ 확인할 것 ${problems.length}개` : '✓ 문제가 없습니다'}</strong>
            {problems.length > 0 && <ul>{problems.map(({ text, to }) => <li key={text}>{text} <a href={`#${to}`}>자세히 보기</a></li>)}</ul>}
          </section>

          <div className="cards">
            {!live && (
              <>
                <Card to="api" name="API 호출" value={`${number(api.calls)}번`}>
                  평균 1분에 {perMinute(api.calls, data.hours * 60)}
                  {api.peak && <><br />가장 바쁠 때 1분에 {perMinute(api.peak.calls, 5)} ({dayTime(api.peak.at)})</>}
                </Card>
                <Card to="errors" name="서버 오류" value={`${number(api.errors)}번`}>전체 호출의 {percent(api.errors, api.calls)}</Card>
                <Card to="api" name="응답 시간" value={seconds(api.p95_ms)}>{api.calls ? '요청 100개 중 95개가 이 안에 끝남' : '호출이 없습니다'}</Card>
              </>
            )}
            {all ? (
              <>
                <Card to="ai" name="AI 비용" value={aiCost.calls ? dollars(aiCost.cost_usd) : '$0.00'}>
                  AI 호출 {number(aiCost.calls)}번{aiCost.unknown_calls > 0 && `, 금액 모름 ${number(aiCost.unknown_calls)}번`}
                </Card>
                <Card to="aws" name="AWS 비용 (이번 달)" value={aws?.data ? awsDollars(aws.data.month_usd) : '-'}>
                  {aws?.data ? `크레딧 ${awsDollars(aws.data.credit_usd)}` : '아직 받지 못했습니다'}
                </Card>
                <Card to="server" name="서버" value={`${Object.values(servers).filter((s) => s.running).length}대 켜짐`}>
                  {['main', 'live'].map((key) => (
                    <span key={key}>{servers[key]?.running ? `🟢 ${TARGETS[key]} CPU ${servers[key].cpu}% · 메모리 ${servers[key].memory}%` : `⚫ ${TARGETS[key]} 꺼짐`}<br /></span>
                  ))}
                </Card>
              </>
            ) : (
              <>
                <Card to="server" name="상태" value={now?.running ? '🟢 켜짐' : '⚫ 꺼짐'}>{now ? `마지막 신호 ${dayTime(now.at)}` : '기록이 없습니다'}</Card>
                <Card to="server" name="받는 방송" value={now?.running ? `${number(now.broadcasts)}개` : '-'}>지금 방송 중인 수</Card>
                <Card to="server" name="CPU" value={now?.running ? `${now.cpu}%` : '-'}>{now?.running && `메모리 ${now.memory}% · 디스크 ${now.disk}%`}</Card>
              </>
            )}
          </div>

          <section aria-labelledby="trend">
            <h2 id="trend">추이</h2>
            <Chart
              key={target}
              target={target}
              hours={data.hours}
              series={all ? data.series : data.server_series[target].map((bar, i) => ({ ...data.series[i], ...bar }))}
            />
          </section>

          {!live && (
            <section id="api" tabIndex={-1} aria-labelledby="api-title">
              <h2 id="api-title">기능별 API 호출</h2>
              <p className="note">응답 시간은 요청 100개 가운데 95개가 끝난 시간입니다. 관리자 화면과 상태 확인은 세지 않습니다.</p>
              <Table caption="기능별 API 호출" columns={ROUTE_COLUMNS} rows={data.routes} empty="이 기간에는 호출이 없습니다." />
            </section>
          )}

          {!live && (
            <section id="errors" tabIndex={-1} aria-labelledby="errors-title">
              <h2 id="errors-title">오류와 거절한 요청</h2>
              <p className="note">500번대는 서버 문제이고, 400번대는 로그인이 안 됐거나 없는 주소를 부른 경우입니다.</p>
              <Table caption="오류와 거절한 요청" columns={PROBLEM_COLUMNS} rows={data.errors} empty="오류가 없습니다." />
            </section>
          )}

          {all && (
            <section id="ai" tabIndex={-1} aria-labelledby="ai-title">
              <h2 id="ai-title">AI 호출과 비용</h2>
              <Table caption="쓰는 곳과 모델별 AI 비용" columns={AI_COLUMNS} rows={data.ai} empty="이 기간에는 AI 호출이 없습니다." />
              {data.costs.items.length > 0 && (
                <>
                  <h3>영상별 비용</h3>
                  <Table caption="영상별 AI 비용" columns={VIDEO_COLUMNS} rows={data.costs.items} />
                  {(page > 1 || data.costs.next_page) && (
                    <nav aria-label="영상별 비용 쪽 이동">
                      <button className="plain" aria-disabled={page === 1} onClick={() => setPage(Math.max(1, page - 1))}>이전</button>
                      <span role="status">{page}쪽</span>
                      <button className="plain" aria-disabled={!data.costs.next_page} onClick={() => setPage(data.costs.next_page ?? page)}>다음</button>
                    </nav>
                  )}
                </>
              )}
            </section>
          )}

          {all && (
            <section id="aws" tabIndex={-1} aria-labelledby="aws-title">
              <h2 id="aws-title">AWS 비용과 전송량</h2>
              <Aws aws={aws} />
            </section>
          )}

          <section id="server" tabIndex={-1} aria-labelledby="server-title">
            <h2 id="server-title">서버{!live && '와 AI 작업'}</h2>
            <p className="note">지금 상태입니다. 위에서 고른 기간과 상관없습니다.</p>
            {!live && <Server name={TARGETS.main} now={servers.main} />}
            {!main && <Server name={TARGETS.live} now={servers.live} />}
            {!live && (
              <>
                <h3>API와 AI 작업</h3>
                <dl className="facts">
                  <div><dt>API가 켜진 시각</dt><dd>{dayTime(api.started_at)}</dd></div>
                  <div><dt>DB 연결 시간</dt><dd>{seconds(api.db_ms)}</dd></div>
                </dl>
                <Table caption="AI 작업 개수" columns={JOB_COLUMNS} rows={data.jobs} empty="등록한 AI 작업이 없습니다." />
              </>
            )}
          </section>
        </div>
      )}
    </main>
  )
}
