import { useRef } from 'react'
import Retry, { titleBefore } from '../../a11y/Retry'
import type { Comments } from './useComments'

const listOf = (button: HTMLElement) => button.closest('section')?.querySelector('.comments-list, .visual-comments')

// 댓글 목록 아래: 없음, 받는 중, 실패, 더 보기
export default function MoreComments({ saved }: { saved: Comments }) {
  const before = useRef(0) // 누르기 전에 보이던 줄 수
  // 더 받았으면 새로 나온 첫 댓글로 초점을 옮긴다. 처음 받은 것이면 댓글 제목으로 간다
  const added = (button: HTMLElement) => (before.current > 0 ? listOf(button)?.children[before.current]?.querySelector<HTMLElement>('a, button') : undefined)
  return (
    <Retry
      className="retry-line"
      status={saved.status}
      text="댓글을 불러오지 못했습니다."
      loading="댓글을 불러오고 있습니다."
      done="댓글을 불러왔습니다."
      more={saved.more ? '댓글 더 보기' : undefined}
      onRetry={(button) => { before.current = listOf(button)?.children.length ?? 0; saved.load() }}
      goTo={(button) => added(button) ?? titleBefore(button)}
    >
      {saved.status === 'loading' ? <p className="sub" role="status">댓글을 불러오고 있습니다.</p>
        : saved.comments.length === 0 && <p className="sub">아직 댓글이 없습니다.</p>}
    </Retry>
  )
}
