import { useEffect, useState } from 'react'
import { ApiError, fetchCaptions, USE_SAMPLE } from '../../data/api'
import { SCRIPT } from '../../data/sample'
import { hasCaptions, type Video } from '../../data/types'
import type { Cue } from './types'

// empty는 만들어 봤지만 말도 낼 소리도 없는 영상이다(예: 음악만 있는 영상). 아직 만들지 않은 missing과 다르다
// credit은 "AI가 만든 자막 (검수 전)"처럼 누가 만들고 검수했는지 알리는 글이다
type Captions = { cues: Cue[]; credit?: string; status: 'loading' | 'ready' | 'empty' | 'missing' | 'failed' }

// 서버 없이 볼 때의 예시 자막. 대본에서 해설을 빼고 I3의 모양으로 바꾼다.
const SAMPLE: Cue[] = SCRIPT.flatMap((line, index) => line.cueType === 'description' ? [] : [{
  ...line,
  cueType: line.cueType,
  id: index + 1,
  speaker: line.speaker ?? null,
  text: line.cueType === 'dialogue' ? line.text : `[${line.text}]`,
}])

function start(made: boolean): Captions {
  if (!made) return { cues: [], status: 'missing' }
  return USE_SAMPLE ? { cues: SAMPLE, credit: 'AI가 만든 자막 (검수 전)', status: 'ready' } : { cues: [], status: 'loading' }
}

// 영상의 자막. 만들어 둔 자막이 있을 때만 받는다. 다른 영상으로 가면 화면을 새로 그린다(WatchPage의 key).
export function useCaptions(video: Video) {
  const made = hasCaptions(video)
  const [captions, setCaptions] = useState(() => start(made))
  // 보는 동안 자막이 다 만들어지면 그때 받는다
  const [wasMade, setWasMade] = useState(made)
  if (made !== wasMade) {
    setWasMade(made)
    setCaptions(start(made))
  }
  const loading = captions.status === 'loading'
  useEffect(() => {
    if (!loading) return
    let current = true
    fetchCaptions(video.video_id).then(
      ({ cues, credit }) => { if (current) setCaptions({ cues, credit, status: cues.length ? 'ready' : 'empty' }) },
      // 자막이 없으면 영상은 그대로 두고 자막 버튼만 끈다(I3)
      (error) => { if (current) setCaptions({ cues: [], status: error instanceof ApiError && error.status === 404 ? 'missing' : 'failed' }) },
    )
    return () => { current = false }
  }, [video.video_id, loading])
  return { ...captions, retry: () => setCaptions({ cues: [], status: 'loading' }) }
}
