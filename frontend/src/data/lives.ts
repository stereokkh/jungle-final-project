import { useEffect, useState } from 'react'
import { ApiError, failureText, fetchLive, fetchLives, USE_SAMPLE } from './api'
import { findVideo, LIVES } from './sample'
import type { Video } from './types'

type Status = 'loading' | 'ready' | 'missing' | 'failed'

// 화면을 열 때마다 새로 받는다. 방송은 금방 시작하고 끝나기 때문이다. 예시 모드에서는 받지 않고 first를 쓴다.
function useFetched<T>(first: T, load: () => Promise<T>) {
  const [state, setState] = useState<{ data: T; status: Status; problem?: string }>({ data: first, status: USE_SAMPLE ? 'ready' : 'loading' })
  const loading = state.status === 'loading'
  useEffect(() => {
    if (!loading) return
    let current = true
    load().then(
      (data) => { if (current) setState({ data, status: 'ready' }) },
      (error) => { if (current) setState({ data: first, status: error instanceof ApiError && error.status === 404 ? 'missing' : 'failed', problem: failureText(error) }) },
    )
    return () => { current = false }
  }, [loading])
  return { ...state, retry: () => setState({ data: first, status: 'loading' }) }
}

export const useLives = () => useFetched(LIVES, fetchLives) // 서버에 연결하면 LIVES는 빈 목록이다
// 다른 방송으로 바뀌면 key로 새로 그린다
export const useLive = (id: string) => useFetched<Video | null>(findVideo(id) ?? null, () => fetchLive(id))
