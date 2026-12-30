import { useEffect, useRef, useState } from 'react'
import { createSavedStore } from '../shared/store'
import { addView, fetchReactions, fetchSubscription, putVote, USE_SAMPLE, type ApiReactions } from './api'
import { countOf } from './format'
import type { Vote } from './mine'
import { session } from './session'
import type { Video } from './types'
import { onFailure, useViewer } from './ViewerProvider'

// 조회수·좋아요·구독자 수(docs/interfaces/community.md). 서버에 저장해서 모두에게 같은 수가 보인다.

// 영상 하나의 좋아요. 예시 모드와 라이브(평가 API가 없다)는 이 브라우저에만 저장한다.
export function useReactions(video: Video) {
  const { votes, setVote } = useViewer()
  const token = session.use()?.token
  const [saved, setSaved] = useState<ApiReactions | null>(null)
  const turn = useRef(0) // 누른 뒤에 늦게 온 옛날 답을 버린다
  const sending = useRef(false) // 잇달아 눌러 순서가 뒤바뀌지 않게 한다
  const local = USE_SAMPLE || video.live !== null
  const { video_id: id } = video
  useEffect(() => {
    if (local) return
    const mine = ++turn.current
    fetchReactions(token, id).then((next) => { if (mine === turn.current) setSaved(next) }, onFailure)
    return () => { turn.current++ }
  }, [local, id, token])

  if (local) {
    const vote = votes[id]
    return {
      vote,
      likes: video.like_count === null ? null : video.like_count + Number(vote === 'like'),
      choose: async (next: Vote) => setVote(id, vote === next ? null : next),
    }
  }
  return {
    vote: saved?.my_vote ?? undefined,
    likes: saved && saved.like_count,
    // 같은 것을 다시 누르면 취소한다
    async choose(next: Vote) {
      if (sending.current) return
      sending.current = true
      const mine = ++turn.current
      try {
        const answer = await putVote(token, id, saved?.my_vote === next ? null : next)
        if (mine === turn.current) setSaved(answer)
      } finally {
        sending.current = false
      }
    },
  }
}

// 채널의 구독자 수를 적은 글. 여기의 구독자와 유튜브의 구독자는 다른 수라서 더하지 않고 따로 적는다.
// shortcut: 채널마다 한 번씩 받는다. 한 화면에 채널이 100개를 넘으면 목록 API가 수를 함께 주게 한다.
export function useSubscriberText(name: string, channel?: Video['channel']) {
  const { subscribed, channelIds } = useViewer()
  const token = session.use()?.token
  const [count, setCount] = useState<number | null>(null)
  const id = channel?.id ?? channelIds[name]
  const following = subscribed.includes(name)
  useEffect(() => {
    if (USE_SAMPLE || id === undefined) return
    let current = true
    fetchSubscription(token, id).then((next) => { if (current) setCount(next.subscriber_count) }, onFailure)
    return () => { current = false }
  }, [id, token, following]) // 구독을 바꾸면 다시 받는다
  if (USE_SAMPLE) return '구독자 2.43만명'
  const youtube = channel?.youtube_subscribers
  return [count !== null && `구독자 ${countOf(count)}명`, typeof youtube === 'number' && `유튜브 구독자 ${countOf(youtube)}명`].filter(Boolean).join(' · ')
}

// 조회수를 셀 때 같은 브라우저인지 보는 값. 이름이나 계정은 넣지 않는다.
const viewer = createSavedStore('audivia.viewer', { id: '' })

// 재생을 시작하면 한 번 세고, 서버가 준 수를 보여 준다. 같은 브라우저는 하루에 한 번만 세는 일은 서버가 한다.
export function useViewCount(video: Video, playing: boolean) {
  const [count, setCount] = useState(video.view_count)
  const sent = useRef(false)
  useEffect(() => {
    if (USE_SAMPLE || !playing || sent.current) return
    sent.current = true
    if (!viewer.get().id) viewer.set({ id: crypto.randomUUID() })
    addView(video.video_id, viewer.get().id).then(
      ({ view_count }) => {
        setCount(view_count)
        video.view_count = view_count // 받아 둔 목록의 영상이라, 홈으로 돌아가도 새 수가 보인다
      },
      () => { sent.current = false }, // 다시 재생할 때 센다
    )
  }, [video, playing])
  return count
}
