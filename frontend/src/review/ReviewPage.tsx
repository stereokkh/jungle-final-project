import { useState, type FormEvent } from 'react'
import { fetchTrack, fetchTracks, login, RequestError, type Track, type TrackItem } from './api'
import Editor from './Editor'

const MESSAGES: Record<number, string> = {
  0: '서버에 연결하지 못했습니다.',
  401: '다시 로그인해 주세요.',
  403: '관리자만 쓸 수 있습니다.',
  409: '그사이 다른 곳에서 자막을 고쳤습니다. 목록에서 다시 열어 주세요.',
}

type List = { items: TrackItem[]; page: number; next: number | null }

export default function ReviewPage() {
  // 토큰은 화면에만 둔다. 새로 고치면 다시 로그인한다.
  const [token, setToken] = useState<string | null>(null)
  const [list, setList] = useState<List | null>(null)
  const [track, setTrack] = useState<Track | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [expired, setExpired] = useState(false) // 보는 중에 로그인이 풀렸다. 고치던 것을 두고 로그인 칸만 더 낸다

  // 성공했는지 돌려준다
  async function run(work: () => Promise<void>, messages: Record<number, string> = {}) {
    setBusy(true)
    setError('')
    try {
      await work()
      return true
    } catch (failure) {
      const status = failure instanceof RequestError ? failure.status : -1
      if (status === 401 && token) setExpired(true)
      setError(messages[status] ?? MESSAGES[status] ?? '잠시 문제가 생겼습니다. 다시 시도해 주세요.')
      return false
    } finally {
      setBusy(false)
    }
  }
  async function load(useToken: string, page: number) {
    const { items, next_page } = await fetchTracks(useToken, page)
    setList({ items, page, next: next_page })
    setTrack(null)
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const password = String(new FormData(event.currentTarget).get('password'))
    void run(async () => {
      const next = await login(password)
      if (!token) await load(next, 1)
      setToken(next)
      setExpired(false)
    }, { 401: '비밀번호가 틀렸습니다.' })
  }

  const loginForm = (
    <form onSubmit={submit}>
      <input type="hidden" name="username" value="admin" autoComplete="username" />
      <label htmlFor="password">관리자 비밀번호</label>
      <input id="password" name="password" type="password" autoComplete="current-password" required />
      <button disabled={busy}>로그인</button>
    </form>
  )

  return (
    <main>
      <h1>자막 검수</h1>
      <p role="alert">{error}</p>
      {(!token || expired) && loginForm}
      {token && list && (track ? (
        <Editor
          key={track.trackId}
          track={track}
          token={token}
          busy={busy}
          run={run}
          onSaved={setTrack}
          onClose={() => void run(() => load(token, list.page))}
        />
      ) : (
        <>
          <ul className="tracks">
            {list.items.map((item) => (
              <li key={item.trackId}>
                <button type="button" disabled={busy} onClick={() => void run(async () => setTrack(await fetchTrack(token, item.trackId)))}>{item.title}</button>
                <span>{item.lines}줄 · {item.reviewed ? '검수함' : '검수 전'}</span>
              </li>
            ))}
          </ul>
          {!list.items.length && <p>자막이 있는 영상이 없습니다.</p>}
          <nav aria-label="쪽 이동">
            <button type="button" disabled={busy || list.page === 1} onClick={() => void run(() => load(token, list.page - 1))}>이전</button>
            <span role="status">{list.page}쪽</span>
            <button type="button" disabled={busy || !list.next} onClick={() => void run(() => load(token, list.next!))}>다음</button>
          </nav>
        </>
      ))}
    </main>
  )
}
