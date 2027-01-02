import { useEffect, useState, useSyncExternalStore } from 'react'
import { ApiError, failureText, fetchVideo, fetchVideoPage, USE_SAMPLE } from './api'
import { VIDEOS } from './sample'
import type { Video } from './types'

// 공개된 영상 전체. 홈의 추천과 검색을 아직 화면에서 하므로 목록을 모두 받아 둔다(영상 정보만이고 영상은 받지 않는다).
// 검색 API(#78)와 추천이 서버에 생기면 필요한 것만 받도록 바꾼다.
type VideoList = { videos: Video[]; status: 'loading' | 'ready' | 'failed'; problem?: string } // problem은 받지 못했을 때 보여 줄 말

const AT_ONCE = 4 // 한 번에 받는 쪽의 수
const listeners = new Set<() => void>()
let list: VideoList = USE_SAMPLE ? { videos: VIDEOS, status: 'ready' } : { videos: [], status: 'loading' }
let started = USE_SAMPLE

function set(next: VideoList) {
  list = next
  for (const listener of listeners) listener()
}

export async function loadVideos() {
  if (started) return
  started = true
  set({ videos: [], status: 'loading' })
  try {
    // 받는 사이에 새 영상이 올라오면 쪽이 밀려 같은 영상이 두 번 올 수 있다
    const found = new Map<string, Video>()
    for (let first = 1, more = true; more; first += AT_ONCE) {
      const pages = await Promise.all(Array.from({ length: AT_ONCE }, (_, index) => fetchVideoPage(first + index)))
      for (const video of pages.flatMap((page) => page.videos)) found.set(video.video_id, video)
      more = pages.at(-1)!.more
    }
    set({ videos: [...found.values()], status: 'ready' })
  } catch (error) {
    started = false // 다시 시도할 수 있다
    set({ videos: [], status: 'failed', problem: failureText(error) })
  }
}

// 내가 지운 영상은 새로고침하기 전에도 홈과 검색에 나오지 않게 한다
export const dropVideo = (id: string) => set({ ...list, videos: list.videos.filter((video) => video.video_id !== id) })

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// 처음 쓰는 화면이 열릴 때 받기 시작하고, 그 뒤에는 받아 둔 것을 쓴다
export function useVideos() {
  useEffect(() => {
    if (list.status === 'loading') void loadVideos()
  }, [])
  return useSyncExternalStore(subscribe, () => list)
}

type OneVideo = { video: Video | null; status: 'loading' | 'ready' | 'missing' | 'failed'; problem?: string }

// 영상 1개. 이미 받아 둔 목록에 있으면 그것을 쓴다. 다른 영상으로 바뀌면 key로 새로 그린다.
export function useVideo(id: string) {
  const [state, setState] = useState<OneVideo>(() => {
    const video = list.videos.find((item) => item.video_id === id) ?? null
    return { video, status: video ? 'ready' : USE_SAMPLE ? 'missing' : 'loading' }
  })
  const loading = state.status === 'loading'
  useEffect(() => {
    if (!loading) return
    let current = true
    fetchVideo(id).then(
      (video) => { if (current) setState({ video, status: 'ready' }) },
      (error) => { if (current) setState({ video: null, status: error instanceof ApiError && error.status === 404 ? 'missing' : 'failed', problem: failureText(error) }) },
    )
    return () => { current = false }
  }, [id, loading])
  return { ...state, retry: () => setState({ video: null, status: 'loading' }) }
}
