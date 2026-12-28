import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { useApp } from '../../app/AppContext'
import { useIsMobile } from '../../app/useIsMobile'
import { useMember } from '../../app/useMember'
import { countOf } from '../../data/format'
import { USE_SAMPLE } from '../../data/api'
import type { Vote } from '../../data/mine'
import type { Comment } from '../../data/sample'
import { channelPath } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
import { WithTimes } from '../videos/Description'
import ProfileCard from './ProfileCard'
import { useComments } from './useComments'

const SORTS = { popular: '인기 댓글순', recent: '최신순' }

type Times = { last: number; onSeek?: (ms: number) => void } // 댓글에 적힌 시간을 누르면 그 자리로 간다

// 시청 화면의 댓글. 휴대폰에서는 접어 두고 첫 댓글만 보여 준다.
export default function Comments({ videoId, last, onSeek }: Times & { videoId: string }) {
  const headRef = useRef<HTMLHeadingElement>(null)
  const mobile = useIsMobile()
  const { signedIn } = useViewer()
  const member = useMember()
  const saved = useComments(videoId)
  const { comments } = saved
  const [sort, setSort] = useState<keyof typeof SORTS>('popular')
  const [sorting, setSorting] = useState<HTMLElement | null>(null) // 정렬 메뉴를 연 버튼
  const [open, setOpen] = useState(false)
  const count = comments.reduce((sum, comment) => sum + 1 + (comment.replies?.length ?? 0), 0)
  // 방금 내가 쓴 댓글은 어떤 순서에서도 맨 위에 둔다
  const mine = (comment: Comment) => Number(comment.id.startsWith('my'))
  const ordered = sort === 'recent' ? comments : comments.toSorted((a, b) => mine(b) - mine(a) || b.likes - a.likes)

  const everything = comments.flatMap((comment) => [comment, ...(comment.replies ?? [])])

  function add(text: string) {
    saved.add(text)
    announce('댓글을 올렸습니다.')
  }
  function reply(id: string, text: string) {
    saved.reply(id, text)
    announce('답글을 올렸습니다.')
  }
  function rewrite(id: string, text: string) {
    saved.rewrite(id, text)
    announce('댓글을 고쳤습니다.')
  }
  function remove(id: string) {
    saved.remove(id)
    setTimeout(() => headRef.current?.focus({ preventScroll: true })) // 지운 줄에 있던 초점
    announce('댓글을 삭제했습니다.')
  }

  const list = (
    <>
      {signedIn ? <WriteForm label="댓글 추가" submit="댓글" onSubmit={add} /> : (
        // 다 쓴 뒤에 막히지 않게, 쓰기 전에 로그인을 안내한다
        <div className="write-comment">
          <Avatar name="?" />
          <button type="button" className="write-placeholder" onClick={() => member('댓글을 쓰려면', () => {})}>로그인하고 댓글 추가…</button>
        </div>
      )}
      {!USE_SAMPLE && <p className="hint">댓글은 아직 이 브라우저에만 저장되고, 나에게만 보입니다.</p>}
      {comments.length === 0 && <p className="sub">아직 댓글이 없습니다.</p>}
      <ul role="list" className="comments-list">
        {ordered.map((comment) => <Item key={comment.id} comment={comment} everything={everything} onReply={(text) => reply(comment.id, text)} onRewrite={rewrite} onRemove={remove} voteOf={saved.voteOf} onVote={saved.vote} last={last} onSeek={onSeek} />)}
      </ul>
    </>
  )

  if (mobile) {
    return (
      <section className="comments" aria-label="댓글">
        <button type="button" className="comments-teaser" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span><b>댓글</b> {count}<Icon name={open ? 'up' : 'down'} /></span>
          {!open && comments.length > 0 && <span className="comments-first"><Avatar name={ordered[0].name} /><span>{ordered[0].text}</span></span>}
        </button>
        {open && list}
      </section>
    )
  }
  return (
    <section className="comments">
      <div className="comments-head">
        <h2 ref={headRef} tabIndex={-1}>댓글 {count}개</h2>
        <button type="button" className="sort-button" aria-haspopup="dialog" onClick={(event) => setSorting(event.currentTarget)}>
          <Icon name="sort" /><span className="sr-only">댓글 </span>정렬 기준<span className="sr-only">: {SORTS[sort]}</span>
        </button>
      </div>
      {sorting && (
        <Modal title="댓글 정렬 기준" anchor={sorting} onClose={() => setSorting(null)}>
          {(close) => (
            <>
              <div className="menu">
                {(Object.keys(SORTS) as (keyof typeof SORTS)[]).map((value) => (
                  <button key={value} type="button" aria-pressed={value === sort} onClick={() => { setSort(value); announce(`${SORTS[value]}으로 보여 줍니다.`); close() }}>{SORTS[value]}</button>
                ))}
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
      {list}
    </section>
  )
}

// 줄 하나로 있다가 누르면 [취소]와 [댓글]이 나온다
function WriteForm({ label, submit, initial = '', small = false, autoFocus = false, onSubmit, onCancel }: {
  label: string
  submit: string
  initial?: string
  small?: boolean
  autoFocus?: boolean
  onSubmit: (text: string) => void
  onCancel?: () => void
}) {
  const [active, setActive] = useState(autoFocus)
  const [text, setText] = useState(initial)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  function finish() {
    setText('')
    setActive(false)
    inputRef.current?.focus()
    onCancel?.()
  }
  function send(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    onSubmit(text.trim())
    finish()
  }
  return (
    <form className={small ? 'write-comment small' : 'write-comment'} onSubmit={send}>
      <Avatar name="나" />
      <div>
        <textarea
          ref={inputRef}
          rows={1}
          autoFocus={autoFocus}
          value={text}
          aria-label={label}
          placeholder={`${label}…`}
          onFocus={() => setActive(true)}
          onChange={(event) => setText(event.target.value)}
        />
        {(active || text) && (
          <div className="write-buttons">
            <button type="button" className="button plain" onClick={finish}>취소</button>
            <button type="submit" className="button primary" disabled={!text.trim()}>{submit}</button>
          </div>
        )}
      </div>
    </form>
  )
}

type ItemProps = Times & {
  comment: Comment
  everything: Comment[]
  onReply?: (text: string) => void
  onRewrite: (id: string, text: string) => void
  onRemove: (id: string) => void
  voteOf: (id: string) => Vote | undefined
  onVote: (id: string, vote: Vote) => void
}

function Item({ comment, everything, onReply, onRewrite, onRemove, voteOf, onVote, last, onSeek }: ItemProps) {
  const member = useMember()
  const { soon } = useApp()
  const vote = voteOf(comment.id)
  const [writing, setWriting] = useState(false)
  const [open, setOpen] = useState(false)
  const [profile, setProfile] = useState<HTMLElement | null>(null) // 프로필 카드를 연 아이콘
  const [menu, setMenu] = useState<HTMLElement | null>(null)
  const [editing, setEditing] = useState(false)
  const [asking, setAsking] = useState(false)
  const me = comment.name === '나'
  const replyRef = useRef<HTMLButtonElement>(null)
  const moreRef = useRef<HTMLButtonElement>(null)
  const replies = comment.replies ?? []
  const choose = (next: Vote) => member('댓글에 반응하려면', () => onVote(comment.id, next))
  const { likes } = comment

  return (
    <li className="comment">
      {/* 유튜브처럼 아이콘은 짧은 프로필 카드를 열고, 이름은 채널 화면으로 간다 */}
      <button type="button" className="profile-button" aria-label={`${comment.name} 프로필 보기`} aria-haspopup="dialog" onClick={(event) => setProfile(event.currentTarget)}><Avatar name={comment.name} /></button>
      {profile && <ProfileCard name={comment.name} comments={everything.filter(({ name }) => name === comment.name)} anchor={profile} onClose={() => setProfile(null)} />}
      <div className="comment-body">
        <p className="comment-name"><Link to={channelPath(comment.name)}><b>{comment.name}</b></Link> <small>{comment.when}</small></p>
        {editing ? <WriteForm small autoFocus label="댓글 수정" submit="저장" initial={comment.text} onSubmit={(text) => onRewrite(comment.id, text)} onCancel={() => { setEditing(false); moreRef.current?.focus() }} /> : <p>{onSeek ? <WithTimes text={comment.text} last={last} onSeek={onSeek} /> : comment.text}</p>}
        <div className="comment-actions">
          <button type="button" className="icon-button" aria-pressed={vote === 'like'} aria-label={`좋아요 ${likes}개`} onClick={() => choose('like')}><Icon name="like" /></button>
          {likes > 0 && <small aria-hidden="true">{countOf(likes)}</small>}
          <button type="button" className="icon-button" aria-pressed={vote === 'dislike'} aria-label="싫어요" onClick={() => choose('dislike')}><Icon name="dislike" /></button>
          {onReply && <button ref={replyRef} type="button" className="button plain" aria-expanded={writing} onClick={() => member('답글을 쓰려면', () => setWriting(!writing))}>답글</button>}
          <button ref={moreRef} type="button" className="icon-button comment-more" aria-label={`${comment.name}님의 댓글 더보기`} aria-haspopup="dialog" onClick={(event) => setMenu(event.currentTarget)}><Icon name="more" /></button>
        </div>
        {menu && (
          <Modal title="댓글 더보기" anchor={menu} onClose={() => setMenu(null)}>
            {(close) => (
              <>
                <div className="menu">
                  {me ? (
                    <>
                      <button type="button" onClick={() => { close(); setEditing(true) }}><Icon name="edit" />수정</button>
                      <button type="button" onClick={() => { close(); setAsking(true) }}><Icon name="trash" />삭제</button>
                    </>
                  ) : <button type="button" onClick={() => { close(); member('신고하려면', () => soon('댓글 신고')) }}><Icon name="flag" />신고</button>}
                </div>
                <button type="button" className="button" onClick={close}>닫기</button>
              </>
            )}
          </Modal>
        )}
        {asking && (
          <Modal title="댓글을 삭제할까요?" onClose={() => setAsking(false)}>
            {(close) => (
              <>
                <p>삭제하면 되돌릴 수 없습니다.</p>
                <div className="row"><button type="button" className="button plain" onClick={close}>취소</button><button type="button" className="button plain accent" onClick={() => { close(); onRemove(comment.id) }}>삭제</button></div>
              </>
            )}
          </Modal>
        )}
        {writing && onReply && (
          <WriteForm
            small
            autoFocus
            label="답글 추가"
            submit="답글"
            onSubmit={(text) => { onReply(text); setOpen(true) }}
            onCancel={() => { setWriting(false); replyRef.current?.focus() }}
          />
        )}
        {replies.length > 0 && (
          <>
            <button type="button" className="button plain replies-button" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name={open ? 'up' : 'down'} />답글 {replies.length}개</button>
            {open && <ul role="list">{replies.map((reply) => <Item key={reply.id} comment={reply} everything={everything} onRewrite={onRewrite} onRemove={onRemove} voteOf={voteOf} onVote={onVote} last={last} onSeek={onSeek} />)}</ul>}
          </>
        )}
      </div>
    </li>
  )
}
