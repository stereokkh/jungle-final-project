import Retry from '../../a11y/Retry'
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
  const loading = `${withObjectParticle(name)} 불러오고 있습니다.`
  return (
    <Retry status={status} text={`${name} 목록을 불러오지 못했습니다. ${problem ?? ''}`} loading={loading} done={`${name} 목록을 불러왔습니다.`} onRetry={onRetry} className="box" look="button primary">
      {status === 'loading' && <p role="status" className={support.visual ? undefined : 'sr-only'}>{loading}</p>}
      {status === 'loading' && !support.visual && <Skeleton shape={shape} />}
    </Retry>
  )
}
