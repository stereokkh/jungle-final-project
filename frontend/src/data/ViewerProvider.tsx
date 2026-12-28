import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { USE_SAMPLE } from './api'
import { CHANNELS, HISTORY } from './sample'
import type { Video } from './types'

type Notice = 'new' | 'dismissed' | 'read'
type ListName = 'subscribed' | 'favorites' | 'saved' | 'hidden'

// 로그인한 계정. token이 없으면 예시 계정이다.
export type Account = { name: string; token?: string; expiresAt?: string }
const SAMPLE_ACCOUNT: Account = { name: '예시 계정' }

type Viewer = Record<ListName, string[]> & {
  signedIn: boolean
  account: Account | null
  watched: Video[] // 최근에 본 것부터. 홈의 추천은 이 목록으로 정한다
  notice: Notice // 예시 알림 1개의 상태
  signIn: (account?: Account) => void // 계정을 주지 않으면 예시 계정으로 들어간다
  signOut: () => void
  watch: (video: Video) => void
  toggle: (list: ListName, id: string) => void
  setNotice: (notice: Notice) => void
}

const ViewerContext = createContext<Viewer | null>(null)

export function useViewer() {
  const value = useContext(ViewerContext)
  if (!value) throw new Error('useViewer는 ViewerProvider 안에서만 쓸 수 있다')
  return value
}

const LOGIN_KEY = 'audivia.login'
const SIGNED_OUT: Record<ListName, string[]> = { subscribed: [], favorites: [], saved: [], hidden: [] }
const SAMPLE = !USE_SAMPLE ? SIGNED_OUT : {
  subscribed: CHANNELS.map((channel) => channel.name),
  favorites: ['집밥연구소', '소리공방'],
  saved: ['v3'],
  hidden: [] as string[], // 관심 없다고 한 영상
}

function readLogin(): Account | null {
  try {
    const saved: Account | null = JSON.parse(localStorage.getItem(LOGIN_KEY) ?? 'null')
    return saved?.expiresAt && Date.parse(saved.expiresAt) < Date.now() ? null : saved
  } catch {
    return null
  }
}

// 로그인한 계정과 구독, 시청 기록 등. 로그인은 7일 동안 남고, 구독과 시청 기록은 새로 고침하면 처음으로 돌아간다.
export function ViewerProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState(readLogin)
  const [lists, setLists] = useState(SAMPLE)
  const [watched, setWatched] = useState(HISTORY)
  const [notice, setNotice] = useState<Notice>(USE_SAMPLE ? 'new' : 'read')

  const watch = useCallback((video: Video) => setWatched((old) => [video, ...old.filter((item) => item.video_id !== video.video_id)]), [])

  const value: Viewer = useMemo(() => {
    const signedIn = account !== null
    const setLogin = (next: Account | null) => {
      setAccount(next)
      try {
        localStorage.setItem(LOGIN_KEY, JSON.stringify(next))
      } catch {
        // 저장이 막힌 브라우저에서는 새로 고칠 때까지만 유지한다
      }
    }
    return {
      ...(signedIn ? lists : SIGNED_OUT),
      signedIn,
      account,
      watched: signedIn ? watched : [],
      notice: signedIn ? notice : 'read',
      signIn: (next = SAMPLE_ACCOUNT) => setLogin(next),
      signOut: () => setLogin(null),
      watch,
      toggle: (list, id) => setLists((old) => ({ ...old, [list]: old[list].includes(id) ? old[list].filter((item) => item !== id) : [...old[list], id] })),
      setNotice,
    }
  }, [account, lists, watched, notice, watch])

  return <ViewerContext value={value}>{children}</ViewerContext>
}
