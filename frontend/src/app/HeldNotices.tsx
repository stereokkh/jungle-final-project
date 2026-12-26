import { useEffect } from 'react'
import { announce } from '../a11y/announce'
import { speaking } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { useNotices } from '../data/notices'
import { nowPlaying } from '../features/player/mini'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'

// 시각 지원 화면: 보는 동안 온 알림을 모았다가, 멈추거나 다 보면 몇 개인지만 알린다
export default function HeldNotices() {
  const { support } = useSupport()
  const { held } = useNotices()
  const { openDialog } = useApp()
  const playing = nowPlaying.use()
  const busy = speaking.use() !== null
  const shown = held > 0 && !playing && support.whileWatching === 'gather'
  useEffect(() => {
    if (shown && !busy) announce(`모아 둔 알림 ${held}개가 있습니다.`)
  }, [shown, busy, held])
  if (!shown) return null
  return (
    <div className="held-notice">
      <Icon name="bell" /><b>모아 둔 알림 {held}개</b>
      <button type="button" className="button primary" onClick={() => openDialog('notices')}>알림 보기</button>
    </div>
  )
}
