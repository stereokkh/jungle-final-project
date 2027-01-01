import { useEffect, useMemo, useState } from 'react'
import { failureText, fetchSearch, USE_SAMPLE } from './api'
import { VIDEOS } from './sample'
import type { Video } from './types'

export const LONGEST_QUERY = 200 // 검색 API가 받는 글자 수(I6)

// 예시 영상에서는 제목, 채널, 분류, 태그에서 낱말을 찾는다. 모든 낱말이 맞는 영상이 없으면 첫 낱말로 찾는다.
function searchSample(query: string): Video[] {
  const words = query.toLowerCase().split(/\s+/)
  const has = (video: Video, word: string) => `${video.title} ${video.channel.name} ${video.category} ${video.tags?.join(' ') ?? ''}`.toLowerCase().includes(word)
  const exact = VIDEOS.filter((video) => words.every((word) => has(video, word)))
  return exact.length > 0 ? exact : VIDEOS.filter((video) => has(video, words[0]))
}

type Search = { results: Video[]; status: 'loading' | 'ready' | 'failed'; problem: string }

// 검색 결과. 검색어가 바뀌면 key로 새로 그린다. 실패해도 저절로 다시 보내지 않는다(I9).
export function useSearch(query: string) {
  const here = USE_SAMPLE || !query
  const [state, setState] = useState<Search>({ results: [], status: here ? 'ready' : 'loading', problem: '' })
  const loading = state.status === 'loading'
  useEffect(() => {
    if (!loading) return
    let current = true
    fetchSearch(query.slice(0, LONGEST_QUERY)).then(
      (results) => { if (current) setState({ results, status: 'ready', problem: '' }) },
      (error) => { if (current) setState({ results: [], status: 'failed', problem: failureText(error) }) },
    )
    return () => { current = false }
  }, [query, loading])
  const found = useMemo(() => (USE_SAMPLE && query ? searchSample(query) : state.results), [query, state.results])
  return { ...state, results: found, retry: () => setState({ results: [], status: 'loading', problem: '' }) }
}
