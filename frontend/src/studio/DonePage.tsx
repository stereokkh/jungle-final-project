import { Navigate, useLocation, useParams } from 'react-router'
import { VIDEOS } from './sample'

// 게시 완료(Figma v0.7 6-3). Figma처럼 대시보드로 돌아가 맨 위에 「게시했습니다」를 보인다(DashboardPage).
// 예전 주소(/studio/done/:id)로 와도 같은 화면을 보이려고 남겨 둔다.
export default function DonePage() {
  const { id = 'new' } = useParams()
  const { state } = useLocation()
  const title = (state?.title as string | undefined) ?? VIDEOS.find((video) => video.id === id)?.title ?? '새 영상'
  return <Navigate to="/studio" replace state={{ published: { id, title, review: state?.review !== false } }} />
}
