import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { LIVES } from '../data/sample'
import { useVoiceCommands } from '../app/AppContext'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import TopicHead from '../features/videos/TopicHead'
import ListenButton from '../features/voice/ListenButton'

export default function LivesPage() {
  const titleRef = usePage('라이브')
  const { support } = useSupport()
  const plays = usePlayCommands(LIVES)
  useVoiceCommands(support.visual ? plays : [])
  return (
    <>
      <TopicHead icon="live" name="라이브" titleRef={titleRef} />
      {support.visual && LIVES.length > 0 && <ListenButton label={`라이브 ${Math.min(FIVE, LIVES.length)}개 듣기`} text={() => listOf('지금 하는 라이브', LIVES.slice(0, FIVE))} />}
      <h2 className="list-title">지금 방송 중</h2>
      {LIVES.length > 0 ? (support.visual ? <NumberedList videos={LIVES} /> : <VideoGrid videos={LIVES} />) : <p>지금 방송 중인 라이브가 없습니다.</p>}
    </>
  )
}
