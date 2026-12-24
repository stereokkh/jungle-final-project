import { usePage } from '../a11y/usePage'
import { LIVES } from '../data/sample'
import { VideoGrid } from '../features/videos/cards'

export default function LivesPage() {
  const titleRef = usePage('라이브')
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>라이브</h1>
      <h2 className="sr-only">방송 목록</h2>
      <VideoGrid videos={LIVES} wide />
    </>
  )
}
