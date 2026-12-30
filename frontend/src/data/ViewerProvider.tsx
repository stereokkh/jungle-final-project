import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, deleteHistory, fetchHistory, fetchSubscriptions, putSubscription, savePosition, USE_SAMPLE } from './api'
import { mineOf, type Bell, type ListName, type Mine, type NoticeOption, type Playlist, type Vote } from './mine'
import type { Comment } from './sample'
import { endSession, expired, session } from './session'
import type { Video } from './types'
import { useVideos } from './videos'

type Changes = {
  watch: (video: Video) => void
  keepPosition: (id: string, ms: number) => void
  forget: (id?: string) => Promise<void> // 시청 기록에서 하나 또는 전부를 지운다. 서버에서 지우지 못하면 실패로 끝나고 화면도 그대로다
  toggleHistory: () => void
  toggle: (list: ListName, id: string) => void
  subscribe: (channel: string, on: boolean, id?: number) => Promise<void> // 서버에 저장하지 못하면 실패로 끝나고 화면도 그대로다
  addSearch: (words: string) => void
  setNotice: (notice: Mine['notice']) => void
  setBell: (channel: string, bell: Bell) => void
  toggleNoticeOption: (name: NoticeOption) => void
  changePlaylists: (change: (old: Playlist[]) => Playlist[]) => void
  setVote: (id: string, vote: Vote | null) => void
  setComments: (videoId: string, comments: Comment[]) => void
}
type Viewer = Mine & Changes & {
  signedIn: boolean
  historyReady: boolean // 서버의 시청 기록을 받았거나 받지 못했다. 그 전에는 보던 곳을 저장하지 않는다
  name: string // 계정 이름
  watched: Video[] // 최근에 본 것부터. 홈의 추천은 이 목록으로 정한다
}

const ViewerContext = createContext<Viewer | null>(null)

export function useViewer() {
  const value = useContext(ViewerContext)
  if (!value) throw new Error('useViewer는 ViewerProvider 안에서만 쓸 수 있다')
  return value
}

const without = <T,>(record: Record<string, T>, id: string) => Object.fromEntries(Object.entries(record).filter(([key]) => key !== id))

// 토큰이 끝났으면 로그아웃하고 알려 준다. 다른 실패는 이 브라우저에 저장한 것으로 계속 쓴다.
export function onFailure(error: unknown) {
  if (!(error instanceof ApiError && error.status === 401) || !session.get()) return
  endSession()
  expired.set(expired.get() + 1)
}

// 서버의 시청 기록을 이 브라우저의 기록과 합친다. 같은 영상이면 나중에 본 쪽을 쓴다.
function mergeHistory(old: Mine, items: Awaited<ReturnType<typeof fetchHistory>>): Mine {
  const watchedAt = { ...old.watchedAt }
  const positions = { ...old.positions }
  for (const { video: { video_id: id }, position_ms, watched_at } of items) {
    const at = Date.parse(watched_at)
    if (at <= Math.max(old.clearedAt, old.forgotten[id] ?? 0, watchedAt[id] ?? 0)) continue
    watchedAt[id] = at
    positions[id] = position_ms
  }
  return { ...old, watchedAt, positions }
}

function changesOf(account: string | undefined, token: string | undefined, historyReady: boolean): Changes {
  const store = mineOf(account)
  const save = (changes: Partial<Mine>) => store.set({ ...store.get(), ...changes })
  // 서버의 기록이 오기 전에 저장하면 그 기록을 앞쪽 위치로 덮어쓴다
  const recording = () => account !== undefined && historyReady && store.get().historyOn
  return {
    watch({ video_id }) {
      if (recording()) save({ watchedAt: { ...store.get().watchedAt, [video_id]: Date.now() } })
    },
    keepPosition(id, ms) {
      if (!recording()) return
      save({ positions: { ...store.get().positions, [id]: ms } })
      if (token) savePosition(token, id, Math.round(ms)).catch(onFailure)
    },
    async forget(id) {
      // 로그인한 사람은 서버에서 먼저 지운다. 실패하면 이 브라우저에서도 지우지 않아, 화면과 서버가 어긋나지 않게 한다
      if (token) {
        try {
          await deleteHistory(token, id)
        } catch (error) {
          onFailure(error)
          throw error
        }
      }
      const { watchedAt, positions, forgotten } = store.get()
      if (id) save({ watchedAt: without(watchedAt, id), positions: without(positions, id), forgotten: { ...forgotten, [id]: Math.max(Date.now(), watchedAt[id] ?? 0) } })
      else save({ watchedAt: {}, positions: {}, forgotten: {}, clearedAt: Math.max(Date.now(), ...Object.values(watchedAt)) })
    },
    toggleHistory: () => save({ historyOn: !store.get().historyOn }),
    toggle(list, id) {
      const old = store.get()[list]
      save({ [list]: old.includes(id) ? old.filter((item) => item !== id) : [...old, id] })
    },
    async subscribe(channel, on, id) {
      if (!USE_SAMPLE) {
        if (!token || id === undefined) throw new Error('구독할 채널의 번호를 모른다')
        await putSubscription(token, id, on)
      }
      const { subscribed, channelIds } = store.get()
      const others = subscribed.filter((name) => name !== channel)
      save({
        subscribed: on ? [channel, ...others] : others,
        channelIds: on && id !== undefined ? { ...channelIds, [channel]: id } : without(channelIds, channel),
      })
    },
    addSearch: (words) => save({ searches: [words, ...store.get().searches.filter((item) => item !== words)].slice(0, 20) }),
    setNotice: (notice) => save({ notice }),
    setBell: (channel, bell) => save({ bells: { ...store.get().bells, [channel]: bell } }),
    toggleNoticeOption: (name) => save({ noticeOptions: { ...store.get().noticeOptions, [name]: !store.get().noticeOptions[name] } }),
    changePlaylists: (change) => save({ playlists: change(store.get().playlists) }),
    setVote: (id, vote) => save({ votes: vote ? { ...store.get().votes, [id]: vote } : without(store.get().votes, id) }),
    setComments: (videoId, comments) => save({ comments: { ...store.get().comments, [videoId]: comments } }),
  }
}

// 로그인한 사람의 구독, 시청 기록 등
export function ViewerProvider({ children }: { children: ReactNode }) {
  const { account, name = '', token } = session.use() ?? {}
  const mine = mineOf(account).use()
  const { videos } = useVideos()
  const [loaded, setLoaded] = useState<string>() // 시청 기록을 받아 본 토큰
  const historyReady = !token || loaded === token
  const changes = useMemo(() => changesOf(account, token, historyReady), [account, token, historyReady])

  useEffect(() => {
    if (!token) return
    let current = true
    fetchHistory(token).then((items) => {
      const store = mineOf(account)
      if (current) store.set(mergeHistory(store.get(), items))
    }).catch((error) => { if (current) onFailure(error) }).finally(() => { if (current) setLoaded(token) })
    return () => { current = false }
  }, [account, token])

  // 구독은 서버의 것을 쓴다. 다른 기기에서 구독한 채널도 보인다.
  useEffect(() => {
    if (!token) return
    let current = true
    fetchSubscriptions(token).then((channels) => {
      if (!current) return
      const store = mineOf(account)
      store.set({ ...store.get(), subscribed: [...new Set(channels.map(({ name }) => name))], channelIds: Object.fromEntries(channels.map(({ id, name }) => [name, id])) })
    }).catch((error) => { if (current) onFailure(error) })
    return () => { current = false }
  }, [account, token])

  const { watchedAt } = mine
  const watched = useMemo(() => videos.filter(({ video_id }) => watchedAt[video_id]).sort((a, b) => watchedAt[b.video_id] - watchedAt[a.video_id]), [videos, watchedAt])

  const value: Viewer = useMemo(() => ({ ...mine, ...changes, signedIn: account !== undefined, historyReady, name, watched }), [mine, changes, account, historyReady, name, watched])
  return <ViewerContext value={value}>{children}</ViewerContext>
}
