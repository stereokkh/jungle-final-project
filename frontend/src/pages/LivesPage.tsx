import { usePage } from '../a11y/usePage'
import { LIVES } from '../data/sample'
import { VideoGrid } from '../features/videos/cards'

export default function LivesPage() {
  const titleRef = usePage('라이브')
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>라이브</h1>
      <h2 className="sr-only">방송 목록</h2>
      {LIVES.length > 0 ? <VideoGrid videos={LIVES} /> : <p>지금 방송 중인 라이브가 없습니다.</p>}
    </>
  )
}
