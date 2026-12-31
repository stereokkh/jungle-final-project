import { useSupport } from '../../a11y/support'
import { withObjectParticle } from '../../data/format'
import { loadVideos, useVideos } from '../../data/videos'
import Skeleton, { type Shape } from '../../shared/Skeleton'

// 영상 목록을 받는 중이거나 받지 못했을 때 목록 자리에 보인다
export default function ListStatus({ shape }: { shape?: Shape }) {
  const { status, problem } = useVideos()
  return <LoadStatus name="영상" status={status} problem={problem} onRetry={() => void loadVideos()} shape={shape} />
}

// 영상 말고 다른 목록(라이브)도 같은 모양으로 보인다
export function LoadStatus({ name, status, problem, onRetry, shape = 'grid' }: { name: string; status: string; problem?: string; onRetry: () => void; shape?: Shape }) {
  const { support } = useSupport()
  if (status === 'loading') {
    const text = `${withObjectParticle(name)} 불러오고 있습니다.`
    if (support.visual) return <p role="status">{text}</p>
    return <><p role="status" className="sr-only">{text}</p><Skeleton shape={shape} /></>
  }
  if (status === 'failed') {
    return (
      <div role="alert" className="box">
        <p>{name} 목록을 불러오지 못했습니다. {problem}</p>
        <button type="button" className="button primary" onClick={onRetry}>다시 시도</button>
      </div>
    )
  }
  return null
}
