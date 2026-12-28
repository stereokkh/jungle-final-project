import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { USE_SAMPLE } from './api'
import { CHANNELS, HISTORY } from './sample'
import type { Video } from './types'

type Notice = 'new' | 'dismissed' | 'read'
type ListName = 'subscribed' | 'favorites' | 'saved' | 'hidden'

type Viewer = Record<ListName, string[]> & {
  signedIn: boolean
  watched: Video[] // 최근에 본 것부터. 홈의 추천은 이 목록으로 정한다
  notice: Notice // 예시 알림 1개의 상태
  signIn: () => void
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

const LOGIN_KEY = 'audivia.sample-login'
const SIGNED_OUT: Record<ListName, string[]> = { subscribed: [], favorites: [], saved: [], hidden: [] }
const SAMPLE = !USE_SAMPLE ? SIGNED_OUT : {
  subscribed: CHANNELS.map((channel) => channel.name),
  favorites: ['집밥연구소', '소리공방'],
  saved: ['v3'],
  hidden: [] as string[], // 관심 없다고 한 영상
}

function readLogin() {
  try {
    return sessionStorage.getItem(LOGIN_KEY) === 'on'
  } catch {
    return false
  }
}

// 예시 계정의 구독, 시청 기록 등. 새로 고침하면 처음으로 돌아간다. 사용자 API(#83)가 생기면 서버에 저장한다.
export function ViewerProvider({ children }: { children: ReactNode }) {
  const [signedIn, setSignedIn] = useState(readLogin)
  const [lists, setLists] = useState(SAMPLE)
  const [watched, setWatched] = useState(HISTORY)
  const [notice, setNotice] = useState<Notice>(USE_SAMPLE ? 'new' : 'read')

  const watch = useCallback((video: Video) => setWatched((old) => [video, ...old.filter((item) => item.video_id !== video.video_id)]), [])

  const value: Viewer = useMemo(() => {
    const setLogin = (on: boolean) => {
      setSignedIn(on)
      try {
        sessionStorage.setItem(LOGIN_KEY, on ? 'on' : 'off')
      } catch {
        // 저장이 막힌 브라우저에서는 새로 고칠 때까지만 유지한다
      }
    }
    return {
      ...(signedIn ? lists : SIGNED_OUT),
      signedIn,
      watched: signedIn ? watched : [],
      notice: signedIn ? notice : 'read',
      signIn: () => setLogin(true),
      signOut: () => setLogin(false),
      watch,
      toggle: (list, id) => setLists((old) => ({ ...old, [list]: old[list].includes(id) ? old[list].filter((item) => item !== id) : [...old[list], id] })),
      setNotice,
    }
  }, [signedIn, lists, watched, notice, watch])

  return <ViewerContext value={value}>{children}</ViewerContext>
}
