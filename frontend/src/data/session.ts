import { createStore } from '../shared/store'

// 로그인한 계정. token이 없으면 서버 없이 이 브라우저에만 저장하는 계정이다.
export type Session = { account: string; name: string; token?: string; expiresAt?: string }
export const SAMPLE_SESSION: Session = { account: 'sample', name: '예시 계정' }
export const BROWSER_SESSION: Session = { account: 'browser', name: '내 계정' } // 서버의 로그인이 꺼져 있을 때

const KEY = 'audivia.session'

// 회사 화면에 다녀오는 동안 기억할 것. 화면이 통째로 바뀌어서 이 탭에 적어 둔다.
export type Trip = { service: string; keep: boolean; from: string }
const TRIP = 'audivia.login-trip'

export function saveTrip(trip: Trip) {
  try {
    sessionStorage.setItem(TRIP, JSON.stringify(trip))
  } catch {
    // 저장이 막혔으면 돌아와서 처음 값(유지하지 않음, 홈)을 쓴다
  }
}

export function readTrip(): Trip {
  try {
    const text = sessionStorage.getItem(TRIP)
    if (text) return JSON.parse(text)
  } catch {
    // 아래의 처음 값을 쓴다
  }
  return { service: '회사', keep: false, from: '/' }
}

function read(): Session | null {
  try {
    const text = sessionStorage.getItem(KEY) ?? localStorage.getItem(KEY)
    const saved: Session | null = text && JSON.parse(text)
    return saved?.expiresAt && Date.parse(saved.expiresAt) < Date.now() ? null : saved
  } catch {
    return null
  }
}

export const session = createStore(read())
// 로그인한 채로 쓰다가 토큰이 끝난 횟수. 바뀌면 AppLayout이 알려 준다.
export const expired = createStore(0)

// keep이면 브라우저를 닫아도 로그인을 유지한다
export function startSession(next: Session, keep: boolean) {
  endSession()
  session.set(next)
  try {
    (keep ? localStorage : sessionStorage).setItem(KEY, JSON.stringify(next))
  } catch {
    // 저장이 막힌 브라우저에서는 새로 고칠 때까지만 유지한다
  }
}

export function endSession() {
  session.set(null)
  try {
    sessionStorage.removeItem(KEY)
    localStorage.removeItem(KEY)
  } catch {
    // 저장한 것이 없다
  }
}
