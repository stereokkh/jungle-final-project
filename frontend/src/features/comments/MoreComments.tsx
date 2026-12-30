import type { Comments } from './useComments'

// 댓글 목록 아래: 없음, 받는 중, 실패, 더 보기
export default function MoreComments({ saved }: { saved: Comments }) {
  if (saved.status === 'loading') return <p className="sub" role="status">댓글을 불러오고 있습니다.</p>
  if (saved.status === 'failed') return <p role="alert">댓글을 불러오지 못했습니다. <button type="button" className="button" onClick={saved.load}>다시 시도</button></p>
  if (saved.more) return <button type="button" className="button" onClick={saved.load}>댓글 더 보기</button>
  return saved.comments.length === 0 ? <p className="sub">아직 댓글이 없습니다.</p> : null
}
