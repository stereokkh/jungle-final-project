import { ago } from '../../data/format'
import type { Vote } from '../../data/mine'
import { COMMENTS, type Comment } from '../../data/sample'
import { useViewer } from '../../data/ViewerProvider'

const write = (text: string): Comment => ({ id: `my${Date.now()}`, name: '나', when: '', at: Date.now(), likes: 0, text })
const whenOf = ({ at, when, edited }: Comment) => (at ? ago(new Date(at).toISOString()) : when) + (edited ? '(수정됨)' : '')

// 영상 하나의 댓글. 댓글 API(#95)가 생기기 전까지 내가 쓴 것만 이 브라우저에 저장한다. API가 생기면 이 파일만 바꾼다.
export function useComments(videoId: string) {
  const { comments: saved, setComments, votes, setVote } = useViewer()
  const list = saved[videoId] ?? COMMENTS
  const save = (comments: Comment[]) => setComments(videoId, comments)
  // 답글까지 살펴 하나를 바꾼다. change가 null을 돌려주면 지운다.
  const edit = (comments: Comment[], id: string, change: (comment: Comment) => Comment | null): Comment[] => comments.flatMap((comment) =>
    comment.id === id ? change(comment) ?? [] : { ...comment, ...(comment.replies && { replies: edit(comment.replies, id, change) }) })
  const show = (comment: Comment): Comment => ({ ...comment, when: whenOf(comment), likes: comment.likes + Number(votes[comment.id] === 'like'), replies: comment.replies?.map(show) })

  return {
    comments: list.map(show),
    voteOf: (id: string): Vote | undefined => votes[id],
    // 같은 것을 다시 누르면 취소한다
    vote: (id: string, vote: Vote) => setVote(id, votes[id] === vote ? null : vote),
    add: (text: string) => save([write(text), ...list]),
    reply: (id: string, text: string) => save(edit(list, id, (comment) => ({ ...comment, replies: [...(comment.replies ?? []), write(text)] }))),
    rewrite: (id: string, text: string) => save(edit(list, id, (comment) => ({ ...comment, text, edited: true }))),
    remove: (id: string) => save(edit(list, id, () => null)),
  }
}
