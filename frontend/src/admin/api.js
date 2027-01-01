import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { announce } from '../a11y/announce'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const MESSAGES = {
  0: '서버에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.',
  401: '로그인한 지 오래됐습니다. 다시 로그인해 주세요.',
}
export const messageOf = ({ status, text }) => MESSAGES[status] ?? ((status < 500 || status === 503) && text ? text : '잠시 문제가 생겼습니다.')

export async function request(path, { token, method, body } = {}) {
  const res = await fetch(`${API}/api/v1${path}`, {
    method: method ?? (body ? 'POST' : 'GET'),
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    body: body && JSON.stringify(body),
  }).catch(() => null)
  const data = await res?.json().catch(() => null) // 204에는 본문이 없어요
  if (!res?.ok) throw Object.assign(new Error('요청 실패'), { status: res?.status ?? 0, text: data?.error?.message })
  return data
}

// api(주소, 설정): 로그인한 채로 부르기. overview: 메뉴의 숫자와 대시보드. refresh(): 메뉴의 숫자를 다시 받기
export const AdminContext = createContext(null)
export const useAdmin = () => useContext(AdminContext)

// 눌렀던 버튼이 사라지면 초점이 갈 곳이 없어서 화면 제목으로 보내요.
function keepFocus(change) {
  const had = document.activeElement !== document.body
  flushSync(change)
  if (had && document.activeElement === document.body) document.querySelector('h1')?.focus()
}

export function useLoad(path) {
  const { api } = useAdmin()
  const [state, setState] = useState({ data: null, error: '' })
  const [turn, setTurn] = useState(0)
  const quiet = useRef(true) // 화면을 처음 열 때는 제목을 읽어서 따로 알리지 않아요

  useEffect(() => {
    let current = true // 그사이 다른 것을 골랐으면 늦게 온 답은 버려요
    api(path).then(
      (data) => {
        if (!current) return
        keepFocus(() => setState({ data, error: '' }))
        if (!quiet.current) announce(data.items?.length === 0 ? '조건에 맞는 것이 없습니다.' : '불러왔습니다.')
        quiet.current = false
      },
      (failure) => current && setState((old) => ({ ...old, error: messageOf(failure) })),
    )
    return () => { current = false }
  }, [api, path, turn])

  const reload = useCallback((silent) => {
    quiet.current = silent === true
    setTurn((n) => n + 1)
  }, [])
  return { ...state, reload }
}

// 공개 중지, 이용 정지처럼 서버의 값을 바꾸는 버튼. 끝나면 목록과 메뉴의 숫자를 다시 받아요.
export function useAction(reload) {
  const { api, refresh } = useAdmin()
  const [error, setError] = useState('')
  const busy = useRef(false)
  async function run(calls, done) {
    if (busy.current) return false
    busy.current = true
    setError('')
    try {
      for (const [path, body] of calls) await api(path, { method: 'POST', body })
      if (done) announce(done)
      return true
    } catch (failure) {
      setError(messageOf(failure))
      return false
    } finally {
      busy.current = false
      reload(true)
      refresh()
    }
  }
  return { run, error }
}
