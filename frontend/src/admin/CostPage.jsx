import { useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const PARTS = { description: '음성 해설', sound: '소리 자막', voice: '음성 인식', search: '검색' }
const MESSAGES = { 0: '서버에 연결하지 못했습니다.', 401: '다시 로그인해 주세요.', 403: '관리자만 볼 수 있습니다.' }

async function request(path, options) {
  const res = await fetch(`${API}/api/v1${path}`, options).catch(() => null)
  if (!res?.ok) throw Object.assign(new Error('요청 실패'), { status: res?.status ?? 0 })
  return res.json()
}

const messageOf = ({ status }) => MESSAGES[status] ?? '잠시 문제가 생겼습니다. 다시 시도해 주세요.'

function dollars(cost) {
  if (cost === null) return '모름'
  const amount = Number(cost)
  return amount > 0 && amount < 0.0001 ? '$0.0001 미만' : `$${amount.toFixed(4)}`
}

function Cost({ sum }) {
  if (!sum?.calls) return '-'
  return (
    <>
      {dollars(sum.cost_usd)}
      <small>
        {sum.calls}번{sum.unknown_calls > 0 && `, 금액 모름 ${sum.unknown_calls}번`}
      </small>
    </>
  )
}

function Row({ name, sum, parts }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      {Object.keys(PARTS).map((part) => (
        <td key={part}><Cost sum={parts.find((p) => p.part === part)} /></td>
      ))}
      <td><Cost sum={sum} /></td>
    </tr>
  )
}

export default function CostPage() {
  // 토큰은 화면에만 둬요. 새로 고치면 다시 로그인해요.
  const [token, setToken] = useState(null)
  const [page, setPage] = useState(1)
  const [costs, setCosts] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(work) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (failure) {
      if (failure.status === 401) setToken(null)
      setError(failure.text ?? messageOf(failure))
    }
    setBusy(false)
  }

  async function load(nextPage, useToken = token) {
    const headers = { Authorization: `Bearer ${useToken}` }
    setCosts(await request(`/admin/costs?page=${nextPage}`, { headers }))
    setPage(nextPage)
  }

  function login(event) {
    event.preventDefault()
    const password = new FormData(event.currentTarget).get('password')
    run(async () => {
      const result = await request('/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account: 'admin', password }),
      }).catch((failure) => {
        if (failure.status === 401) failure.text = '비밀번호가 틀렸습니다.'
        throw failure
      })
      await load(1, result.token)
      setToken(result.token)
    })
  }

  return (
    <main>
      <h1>AI 비용</h1>
      <p role="alert">{error}</p>
      {!token ? (
        <form onSubmit={login}>
          <input type="hidden" name="username" value="admin" autoComplete="username" />
          <label htmlFor="password">관리자 비밀번호</label>
          <input id="password" name="password" type="password" autoComplete="current-password" required />
          <button disabled={busy}>로그인</button>
        </form>
      ) : (
        <>
          <div className="scroll" role="region" aria-label="비용 표" tabIndex={0}>
            <table>
              <caption>영상별·파트별 합계 (USD). 금액을 모르는 호출은 합계에 들어 있지 않아요.</caption>
              <thead>
                <tr>
                  <th scope="col">영상</th>
                  {Object.values(PARTS).map((name) => <th scope="col" key={name}>{name}</th>)}
                  <th scope="col">합계</th>
                </tr>
              </thead>
              <tbody>
                <Row name="전체" sum={costs.total} parts={costs.parts} />
                {costs.items.map((item) => (
                  <Row key={item.video_id ?? ''} name={item.title ?? item.video_id ?? '영상 없음'} sum={item} parts={item.parts} />
                ))}
              </tbody>
            </table>
          </div>
          <nav aria-label="쪽 이동">
            <button disabled={busy || page === 1} onClick={() => run(() => load(page - 1))}>이전</button>
            <span role="status">{page}쪽</span>
            <button disabled={busy || !costs.next_page} onClick={() => run(() => load(costs.next_page))}>다음</button>
            <button disabled={busy} onClick={() => run(() => load(page))}>새로 고침</button>
          </nav>
        </>
      )}
    </main>
  )
}
