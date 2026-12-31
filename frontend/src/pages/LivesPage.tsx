import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useLives } from '../data/lives'
import { useVoiceCommands } from '../app/AppContext'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import { LoadStatus } from '../features/videos/ListStatus'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import TopicHead from '../features/videos/TopicHead'
import ListenButton from '../features/voice/ListenButton'

export default function LivesPage() {
  const titleRef = usePage('라이브')
  const { support } = useSupport()
  const { data: lives, status, problem, retry } = useLives()
  const plays = usePlayCommands(lives)
  useVoiceCommands(support.visual ? plays : [])
  return (
    <>
      <TopicHead icon="live" name="라이브" titleRef={titleRef} />
      {support.visual && lives.length > 0 && <ListenButton label={`라이브 ${Math.min(FIVE, lives.length)}개 듣기`} text={() => listOf('지금 하는 라이브', lives.slice(0, FIVE))} />}
      <h2 className="list-title">지금 방송 중</h2>
      <LoadStatus name="라이브" status={status} problem={problem} onRetry={retry} />
      {lives.length > 0 ? (support.visual ? <NumberedList videos={lives} /> : <VideoGrid videos={lives} />) : status === 'ready' && <p>지금 방송 중인 라이브가 없습니다.</p>}
    </>
  )
}
