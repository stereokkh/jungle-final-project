import { loadVideos, useVideos } from '../../data/videos'

// 영상 목록을 받는 중이거나 받지 못했을 때 목록 자리에 보인다
export default function ListStatus() {
  const { status } = useVideos()
  if (status === 'loading') return <p role="status">영상을 불러오고 있습니다.</p>
  if (status === 'failed') {
    return (
      <div role="alert" className="box">
        <p>영상 목록을 불러오지 못했습니다. 인터넷 연결을 확인하고 다시 시도해 주세요.</p>
        <button type="button" className="button primary" onClick={() => void loadVideos()}>다시 시도</button>
      </div>
    )
  }
  return null
}
