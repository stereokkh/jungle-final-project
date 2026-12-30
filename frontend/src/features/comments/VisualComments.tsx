import { useState, type FormEvent } from 'react'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { speak } from '../../a11y/speech'
import { useApp, useVoiceCommands } from '../../app/AppContext'
import { useMember } from '../../app/useMember'
import { countOf } from '../../data/format'
import { USE_SAMPLE } from '../../data/api'
import type { Comment } from '../../data/sample'
import { useViewer } from '../../data/ViewerProvider'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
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
  const saved = useComments(videoId)
  const { comments } = saved
  const liked = (id: string) => saved.voteOf(id) === 'like'
  const [chosen, setChosen] = useState<{ comment: Comment; parent: string } | null>(null)
  const rows = comments.toSorted((a, b) => Number(b.name === '나') - Number(a.name === '나') || b.likes - a.likes)
    .flatMap((comment) => [{ comment, parent: comment.id, reply: false }, ...(comment.replies ?? []).map((reply) => ({ comment: reply, parent: comment.id, reply: true }))])

  // 답글은 빼고 위에서부터 세 개를 쓴 그대로 읽는다
  const first = rows.filter(({ reply }) => !reply).slice(0, THREE).map(({ comment }) => comment)
  function readFirst() {
    onListen()
    return `댓글 ${first.length}개를 읽습니다. ${first.map(({ name, text, likes }, index) => `${index + 1}번. ${name}님. ${text} 좋아요 ${countOf(likes)}개.`).join(' ')}`
  }
  useVoiceCommands(first.length > 0 ? [{ phrase: '댓글 듣기', run: () => speak(readFirst()) }] : [])

  function add(text: string) {
    saved.add(text)
    announce('댓글을 올렸습니다.')
  }
  function answer(text: string, parent: string) {
    saved.reply(parent, text)
    setTimeout(() => announce('답글을 올렸습니다.'), 100)
  }
  function remove(id: string) {
    saved.remove(id)
    setTimeout(() => {
      document.getElementById('comments-title')?.focus() // 지운 줄에 있던 초점
      announce('댓글을 삭제했습니다.')
    }, 100)
  }

  return (
    <section aria-labelledby="comments-title">
      <h2 id="comments-title" tabIndex={-1}>댓글 {rows.length}개</h2>
      {first.length > 0 && <ListenButton label={`댓글 ${first.length}개 듣기`} text={readFirst} />}
      {signedIn ? <CommentForm label="댓글 쓰기" submit="올리기" onSubmit={add} /> : (
        // 다 쓴 뒤에 막히지 않게, 쓰기 전에 로그인을 안내한다
        <button type="button" className="button" onClick={() => member('댓글을 쓰려면', () => {})}>로그인하고 댓글 쓰기</button>
      )}
      {!USE_SAMPLE && <p>댓글은 아직 이 브라우저에만 저장되고, 나에게만 보입니다.</p>}
      {rows.length === 0 && <p>아직 댓글이 없습니다.</p>}
      <ul role="list" className="visual-comments">
        {rows.map(({ comment, parent, reply }) => (
          <li key={comment.id} className={reply ? 'reply' : undefined}>
            <button type="button" aria-haspopup="dialog" onClick={() => setChosen({ comment, parent })}>
              <Avatar name={comment.name} />
              <span>
                <b>{comment.name}{reply && '의 답글'}</b><span className="sr-only">. </span>
                <span className="comment-text">{comment.text}</span><span className="sr-only"> </span>
                <small>좋아요 {countOf(comment.likes)}개, {comment.when}{liked(comment.id) && ', 내가 좋아요를 누름'}</small>
              </span>
              <Icon name="more" />
            </button>
          </li>
        ))}
      </ul>
      {chosen && (
        <Modal title={`${chosen.comment.name}님의 댓글`} onClose={() => setChosen(null)}>
          {(close) => {
            const { comment, parent } = chosen
            const on = liked(comment.id)
            return (
              <>
                <p>{comment.text}</p>
                <div className="menu">
                  <button type="button" onClick={() => { close(); member('댓글에 반응하려면', () => { saved.vote(comment.id, 'like'); setTimeout(() => announce(on ? '좋아요를 취소했습니다.' : '좋아요를 눌렀습니다.'), 100) }) }}><Icon name="like" />{on ? '좋아요 취소' : '좋아요'}</button>
                  {comment.name === '나'
                    ? <button type="button" onClick={() => { close(); remove(comment.id) }}><Icon name="trash" />삭제</button>
                    : <button type="button" onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" />신고</button>}
                </div>
                {signedIn && <CommentForm label="답글 쓰기" submit="답글 올리기" onSubmit={(text) => { close(); answer(text, parent) }} />}
                <button type="button" className="button" onClick={close}>닫기</button>
              </>
            )
          }}
        </Modal>
      )}
    </section>
  )
}

function CommentForm({ label, submit, onSubmit }: { label: string; submit: string; onSubmit: (text: string) => void }) {
  return (
    <form
      className="write"
      onSubmit={(event: FormEvent<HTMLFormElement>) => {
        event.preventDefault()
        const text = String(new FormData(event.currentTarget).get('comment')).trim()
        if (!text) return announce('쓸 말을 입력해 주세요.')
        event.currentTarget.reset()
        onSubmit(text)
      }}
    >
      <input name="comment" aria-label={label} placeholder={label} autoComplete="off" />
      <button type="submit" className="button primary">{submit}</button>
    </form>
  )
}
