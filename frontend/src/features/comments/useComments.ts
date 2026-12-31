import { useCallback, useEffect, useRef, useState } from 'react'
import { deleteComment, editComment, fetchComments, postComment, putCommentVote, USE_SAMPLE, type ApiComment, type ApiReply } from '../../data/api'
import { ago } from '../../data/format'
import type { Vote } from '../../data/mine'
import { COMMENTS, type Comment } from '../../data/sample'
import { session } from '../../data/session'
import { onFailure, useViewer } from '../../data/ViewerProvider'

export type CommentSort = 'popular' | 'recent'
export type Comments = {
  comments: Comment[] // sort대로 놓은 것. 방금 내가 쓴 댓글은 맨 위에 둔다
  total: number // 답글까지 더한 수
  status: 'loading' | 'ready' | 'failed'
  more: boolean // 아직 받지 않은 댓글이 있다
  load: () => void // 다음 댓글을 받거나, 실패했으면 다시 받는다
  // 저장하지 못하면 실패로 끝나고 화면은 그대로다
  vote: (comment: Comment, vote: Vote) => Promise<void> // 같은 것을 다시 누르면 취소한다
  add: (text: string) => Promise<void>
  reply: (id: string, text: string) => Promise<void>
  rewrite: (id: string, text: string) => Promise<void>
  remove: (id: string) => Promise<void>
}

const totalOf = (comments: Comment[]) => comments.reduce((sum, comment) => sum + 1 + (comment.replies?.length ?? 0), 0)
// 답글까지 살펴 하나를 바꾼다. change가 null을 돌려주면 지운다.
const edit = (comments: Comment[], id: string, change: (comment: Comment) => Comment | null): Comment[] => comments.flatMap((comment) =>
  comment.id === id ? change(comment) ?? [] : { ...comment, ...(comment.replies && { replies: edit(comment.replies, id, change) }) })

const whenOf = (at: string, edited: boolean) => ago(at) + (edited ? '(수정됨)' : '')
const fromReply = ({ id, name, text, like_count, my_vote, mine, created_at, edited_at }: ApiReply): Comment =>
  ({ id: String(id), name, text, likes: like_count, vote: my_vote, mine, when: whenOf(created_at, edited_at !== null) })
const fromComment = (comment: ApiComment): Comment => ({ ...fromReply(comment), replies: comment.replies.map(fromReply) })

type Got = Pick<Comments, 'comments' | 'total' | 'status'> & { next: number | null }
const NOTHING: Got = { comments: [], total: 0, status: 'loading', next: 1 }

// 영상 하나의 댓글(docs/interfaces/community.md)
function useServerComments(videoId: string, sort: CommentSort): Comments {
  const token = session.use()?.token
  const [got, setGot] = useState(NOTHING)
  const turn = useRef(0) // 정렬이나 계정을 바꾼 뒤에 늦게 온 답을 버린다
  const sending = useRef(false)
  const fetchPage = useCallback((page: number) => {
    const mine = ++turn.current
    setGot((old) => ({ ...old, status: 'loading' }))
    fetchComments(token, videoId, sort, page).then(({ items, total, next_page }) => {
      if (mine !== turn.current) return
      setGot((old) => {
        // 받는 사이에 댓글이 늘면 쪽이 밀려 같은 댓글이 두 번 올 수 있다
        const known = page === 1 ? [] : old.comments
        const ids = new Set(known.map(({ id }) => id))
        return { comments: [...known, ...items.map(fromComment).filter(({ id }) => !ids.has(id))], total, status: 'ready', next: next_page }
      })
    }, (error) => {
      if (mine !== turn.current) return
      onFailure(error)
      setGot((old) => ({ ...old, status: 'failed', next: page }))
    })
  }, [token, videoId, sort])
  useEffect(() => {
    fetchPage(1)
    return () => { turn.current++ }
  }, [fetchPage])

  const change = (update: (comments: Comment[]) => Comment[], more = 0) =>
    setGot((old) => ({ ...old, comments: update(old.comments), total: old.total + more }))
  const replace = (next: ApiReply) => change((list) => edit(list, String(next.id), (old) => ({ ...old, ...fromReply(next) })))
  return {
    ...got,
    more: got.next !== null && got.status === 'ready',
    load: () => { if (got.next !== null && got.status !== 'loading') fetchPage(got.next) },
    async vote(comment, vote) {
      if (sending.current) return
      sending.current = true
      try {
        replace(await putCommentVote(token, comment.id, comment.vote === vote ? null : vote))
      } finally {
        sending.current = false
      }
    },
    async add(text) {
      const saved = fromReply(await postComment(token, videoId, text))
      change((list) => [{ ...saved, replies: [] }, ...list], 1)
    },
    async reply(id, text) {
      const saved = fromReply(await postComment(token, videoId, text, id))
      change((list) => edit(list, id, (old) => ({ ...old, replies: [...(old.replies ?? []), saved] })), 1)
    },
    rewrite: async (id, text) => replace(await editComment(token, id, text)),
    async remove(id) {
      await deleteComment(token, id)
      const found = got.comments.find((comment) => comment.id === id)
      change((list) => edit(list, id, () => null), -(found ? totalOf([found]) : 1))
    },
  }
}

// 예시 모드의 댓글. 내가 쓴 것은 이 브라우저에만 저장한다.
const write = (text: string): Comment => ({ id: `my${Date.now()}`, name: '나', when: '', at: Date.now(), likes: 0, text })

function useSampleComments(videoId: string, sort: CommentSort): Comments {
  const { comments: saved, setComments, votes, setVote } = useViewer()
  const list = saved[videoId] ?? COMMENTS
  const save = async (comments: Comment[]) => setComments(videoId, comments)
  const show = (comment: Comment): Comment => ({
    ...comment,
    when: comment.at ? whenOf(new Date(comment.at).toISOString(), comment.edited ?? false) : comment.when + (comment.edited ? '(수정됨)' : ''),
    likes: comment.likes + Number(votes[comment.id] === 'like'),
    vote: votes[comment.id],
    mine: comment.name === '나',
    replies: comment.replies?.map(show),
  })
  const shown = list.map(show)
  return {
    comments: sort === 'recent' ? shown : shown.toSorted((a, b) => Number(b.mine) - Number(a.mine) || b.likes - a.likes),
    total: totalOf(list),
    status: 'ready',
    more: false,
    load: () => {},
    vote: async ({ id }, vote) => setVote(id, votes[id] === vote ? null : vote),
    add: (text) => save([write(text), ...list]),
    reply: (id, text) => save(edit(list, id, (comment) => ({ ...comment, replies: [...(comment.replies ?? []), write(text)] }))),
    rewrite: (id, text) => save(edit(list, id, (comment) => ({ ...comment, text, edited: true }))),
    remove: (id) => save(edit(list, id, () => null)),
  }
}

export const useComments = USE_SAMPLE ? useSampleComments : useServerComments
