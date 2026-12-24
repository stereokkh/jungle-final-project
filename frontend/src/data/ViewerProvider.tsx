import { createContext, useContext, useState, type ReactNode } from 'react'
import { CHANNELS } from './sample'

type Notice = 'new' | 'dismissed' | 'read'

type Viewer = {
  subscribed: string[]
  favorites: string[]
  saved: string[]
  notice: Notice // 예시 알림 1개의 상태
  toggle: (list: 'subscribed' | 'favorites' | 'saved', id: string) => void
  setNotice: (notice: Notice) => void
}

const ViewerContext = createContext<Viewer | null>(null)

export function useViewer() {
  const value = useContext(ViewerContext)
  if (!value) throw new Error('useViewer는 ViewerProvider 안에서만 쓸 수 있다')
  return value
}

// 구독, 즐겨찾기, 나중에 볼 영상. 지금은 새로 고침하면 처음으로 돌아간다. 사용자 API(#83)가 생기면 서버에 저장한다.
export function ViewerProvider({ children }: { children: ReactNode }) {
  const [lists, setLists] = useState({
    subscribed: CHANNELS.map((channel) => channel.name),
    favorites: ['집밥연구소', '소리공방'],
    saved: ['v3'],
  })
  const [notice, setNotice] = useState<Notice>('new')

  const toggle: Viewer['toggle'] = (list, id) =>
    setLists((old) => ({
      ...old,
      [list]: old[list].includes(id) ? old[list].filter((item) => item !== id) : [...old[list], id],
    }))

  return <ViewerContext value={{ ...lists, notice, toggle, setNotice }}>{children}</ViewerContext>
}
