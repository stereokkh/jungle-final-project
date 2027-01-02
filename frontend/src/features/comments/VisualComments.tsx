import { useRef, useState, type FormEvent } from 'react'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { speak } from '../../a11y/speech'
import { useApp, useVoiceCommands } from '../../app/AppContext'
import { useAttempt } from '../../app/useAttempt'
import { useMember } from '../../app/useMember'
import { countOf } from '../../data/format'
import type { Comment } from '../../data/sample'
import { useViewer } from '../../data/ViewerProvider'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
import MoreComments from './MoreComments'
import ListenButton from '../voice/ListenButton'
import { useComments } from './useComments'

// 시각 지원 화면의 댓글. 댓글 하나에 Tab이 한 번만 멈추고, 이름·내용·좋아요를 한 번에 읽는다.
// 누르면 좋아요, 답글, 신고가 큰 버튼으로 나온다. 답글은 원래 댓글 바로 뒤에 둔다.
const THREE = 3 // 한 번에 읽는 댓글의 수

// onListen은 듣기 시작할 때 부른다. 영상 소리와 겹치지 않게 멈추는 데 쓴다.
export default function VisualComments({ videoId, onListen }: { videoId: string; onListen: () => void }) {
  const { signedIn } = useViewer()
  const { soon } = useApp()
  const member = useMember()
  const attempt = useAttempt()
  const saved = useComments(videoId, 'popular')
  const { comments, total } = saved
  const [chosen, setChosen] = useState<{ comment: Comment; parent: string } | null>(null)
  const rows = comments.flatMap((comment) => [{ comment, parent: comment.id, reply: false }, ...(comment.replies ?? []).map((reply) => ({ comment: reply, parent: comment.id, reply: true }))])

  // 답글은 빼고 위에서부터 세 개를 쓴 그대로 읽는다
  const first = rows.filter(({ reply }) => !reply).slice(0, THREE).map(({ comment }) => comment)
  function readFirst() {
    onListen()
    return `댓글 ${first.length}개를 읽습니다. ${first.map(({ name, text, likes }, index) => `${index + 1}번. ${name}님. ${text} 좋아요 ${countOf(likes)}개.`).join(' ')}`
  }
  useVoiceCommands(first.length > 0 ? [{ phrase: '댓글 듣기', run: () => speak(readFirst()) }] : [])

  const add = (text: string) => attempt(saved.add(text), '댓글을 올렸습니다.')
  const answer = (text: string, parent: string) => attempt(saved.reply(parent, text), '답글을 올렸습니다.')
  async function remove(id: string) {
    if (await attempt(saved.remove(id), '댓글을 삭제했습니다.')) setTimeout(() => document.getElementById('comments-title')?.focus(), 50) // 지운 줄에 있던 초점
  }

  return (
    <section aria-labelledby="comments-title">
      <h2 id="comments-title" tabIndex={-1}>댓글 {total}개</h2>
      {first.length > 0 && <ListenButton label={`댓글 ${first.length}개 듣기`} text={readFirst} />}
      {signedIn ? <CommentForm label="댓글 쓰기" submit="올리기" onSubmit={add} /> : (
        // 다 쓴 뒤에 막히지 않게, 쓰기 전에 로그인을 안내한다
        <button type="button" className="button" onClick={() => member('댓글을 쓰려면', () => {})}>로그인하고 댓글 쓰기</button>
      )}
      <ul role="list" className="visual-comments">
        {rows.map(({ comment, parent, reply }) => (
          <li key={comment.id} className={reply ? 'reply' : undefined}>
            <button type="button" aria-haspopup="dialog" onClick={() => setChosen({ comment, parent })}>
              <Avatar name={comment.name} />
              <span>
                <b>{comment.name}{reply && '의 답글'}</b><span className="sr-only">. </span>
                <span className="comment-text">{comment.text}</span><span className="sr-only"> </span>
                <small>좋아요 {countOf(comment.likes)}개, {comment.when}{comment.vote === 'like' && ', 내가 좋아요를 누름'}</small>
              </span>
              <Icon name="more" />
            </button>
          </li>
        ))}
      </ul>
      <MoreComments saved={saved} />
      {chosen && (
        <Modal title={`${chosen.comment.name}님의 댓글`} onClose={() => setChosen(null)}>
          {(close) => {
            const { comment, parent } = chosen
            const on = comment.vote === 'like'
            return (
              <>
                <p>{comment.text}</p>
                <div className="menu">
                  <button type="button" onClick={() => { close(); member('댓글에 반응하려면', () => void attempt(saved.vote(comment, 'like'), on ? '좋아요를 취소했습니다.' : '좋아요를 눌렀습니다.')) }}><Icon name="like" />{on ? '좋아요 취소' : '좋아요'}</button>
                  {comment.mine
                    ? <button type="button" onClick={() => { close(); void remove(comment.id) }}><Icon name="trash" />삭제</button>
                    : <button type="button" onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" />신고</button>}
                </div>
                {signedIn && <CommentForm label="답글 쓰기" submit="답글 올리기" onSubmit={async (text) => { const ok = await answer(text, parent); if (ok) close(); return ok }} />}
                <button type="button" className="button" onClick={close}>닫기</button>
              </>
            )
          }}
        </Modal>
      )}
    </section>
  )
}

function CommentForm({ label, submit, onSubmit }: { label: string; submit: string; onSubmit: (text: string) => Promise<boolean> }) {
  const sending = useRef(false) // 두 번 눌러도 한 번만 보낸다
  return (
    <form
      className="write"
      onSubmit={async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault()
        const form = event.currentTarget
        const text = String(new FormData(form).get('comment')).trim()
        if (!text) return announce('쓸 말을 입력해 주세요.')
        if (sending.current) return
        sending.current = true
        const saved = await onSubmit(text)
        sending.current = false
        if (saved) form.reset() // 저장하지 못하면 쓴 글을 그대로 둔다
      }}
    >
      <input name="comment" aria-label={label} placeholder={label} maxLength={1000} autoComplete="off" />
      <button type="submit" className="button primary">{submit}</button>
    </form>
  )
}
